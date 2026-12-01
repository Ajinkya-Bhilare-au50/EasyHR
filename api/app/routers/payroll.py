"""Payroll and payslips.

HR (payroll.manage) runs payroll for a month once it is locked, so attendance and leave can no longer
change. That creates a draft payslip for every active employee with a salary. HR can add one-off
earnings or deductions and enter TDS on a draft, then finalizes the month, which issues the payslips:
employees are notified and can see them. Finalized payslips can't be edited.

The calculation is in app/services/payroll.py.
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import audit, notify
from ..common import CamelModel, company_settings
from ..db import get_db
from ..deps import Ctx, get_ctx, require
from ..models import Compensation, PayrollLock, Payslip, User
from ..services.payroll import build_payslip_data, compute_amounts, day_statuses

router = APIRouter(prefix="/api", tags=["payroll"])
payroll_perm = require("payroll.manage")

MONTHS = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]


def _num(v) -> float:
    return float(v or 0)


def _amounts(d: dict) -> dict:
    return {k: _num(v) for k, v in d.items()}


def _summary(p: Payslip) -> dict:
    return {"id": p.id, "user_id": p.user_id, "year": p.year, "month": p.month, "status": p.status,
            "employee": p.employee, "payable_days": _num(p.payable_days), "lop_days": _num(p.lop_days),
            "gross": _num(p.gross), "total_deductions": _num(p.total_deductions), "net": _num(p.net),
            "tds": _num(p.tds), "adjustments": p.adjustments}


def _detail(p: Payslip) -> dict:
    return _summary(p) | {
        "annual_ctc": _num(p.annual_ctc), "days_in_month": p.days_in_month, "day_counts": p.day_counts,
        "earnings": p.earnings, "deductions": p.deductions, "finalized_at": p.finalized_at,
        "month_name": MONTHS[p.month],
    }


def _apply_amounts(p: Payslip) -> None:
    r = compute_amounts(p.base_earnings, p.full_month_gross, (p.employee or {}).get("gender"), p.month,
                        p.adjustments or [], p.tds or 0)
    p.earnings, p.deductions = _amounts(r["earnings"]), _amounts(r["deductions"])
    p.gross, p.total_deductions, p.net = r["gross"], r["total_deductions"], r["net"]


def _employee_snapshot(u: User) -> dict:
    other = u.other_details or {}
    return {"name": u.name, "employee_code": u.employee_code, "designation": u.designation,
            "department": u.department, "gender": u.gender, "joined_on": u.joined_on.isoformat() if u.joined_on else None,
            "pan": other.get("PAN"), "bank": other.get("Bank")}


def _check_month(year: int, month: int) -> None:
    if not 1 <= month <= 12 or not 2000 <= year <= 2100:
        raise HTTPException(400, "Invalid month")


def _is_locked(db: Session, year: int, month: int) -> bool:
    return db.scalar(select(PayrollLock.id).where(PayrollLock.year == year, PayrollLock.month == month)) is not None


def _month_slips(db: Session, year: int, month: int) -> list[Payslip]:
    return list(db.scalars(select(Payslip).where(Payslip.year == year, Payslip.month == month)))


@router.get("/payroll/{year}/{month}")
def payroll_month(year: int, month: int, ctx: Ctx = Depends(payroll_perm), db: Session = Depends(get_db)):
    """Payslips for a month with totals, plus whether the month is locked and finalized."""
    _check_month(year, month)
    slips = sorted(_month_slips(db, year, month), key=lambda p: (p.employee or {}).get("name") or "")
    return {
        "year": year, "month": month, "month_name": MONTHS[month], "locked": _is_locked(db, year, month),
        "status": "none" if not slips else "final" if all(p.status == "final" for p in slips) else "draft",
        "totals": {k: sum(_num(getattr(p, k)) for p in slips) for k in ("gross", "total_deductions", "net", "tds")},
        "items": [_summary(p) for p in slips],
    }


@router.post("/payroll/{year}/{month}/run")
def run_payroll(year: int, month: int, ctx: Ctx = Depends(payroll_perm), db: Session = Depends(get_db)):
    """Create or refresh the draft payslips for a locked month. HR's adjustments and TDS on existing
    drafts are kept; a new payslip starts with the TDS from the employee's last issued payslip."""
    _check_month(year, month)
    if not _is_locked(db, year, month):
        raise HTTPException(409, "Lock attendance for this month (Settings → Payroll lock) before running payroll")
    existing = {p.user_id: p for p in _month_slips(db, year, month)}
    if any(p.status == "final" for p in existing.values()):
        raise HTTPException(409, "Payslips for this month have already been issued")

    cs = company_settings(db, ctx.cid)
    users = list(db.scalars(select(User).where(User.status == "active")))
    comps: dict = {}
    for c in db.scalars(select(Compensation).where(Compensation.user_id.in_([u.id for u in users]))):
        comps.setdefault(c.user_id, []).append(c)
    statuses = day_statuses(db, cs, [u.id for u in users], year, month)

    created, skipped = 0, []
    seen = set()
    for u in users:
        data = build_payslip_data(db, cs, u, comps.get(u.id, []), statuses, year, month)
        if data is None:
            skipped.append({"name": u.name, "employee_code": u.employee_code, "reason": "No salary set"})
            continue
        seen.add(u.id)
        p = existing.get(u.id)
        if not p:
            last = db.scalar(select(Payslip).where(Payslip.user_id == u.id, Payslip.status == "final")
                             .order_by(Payslip.year.desc(), Payslip.month.desc()).limit(1))
            p = Payslip(company_id=ctx.cid, user_id=u.id, year=year, month=month, adjustments=[],
                        tds=last.tds if last else 0)
            db.add(p)
            created += 1
        p.employee = _employee_snapshot(u)
        p.annual_ctc, p.days_in_month = data["annual_ctc"], data["days_in_month"]
        p.payable_days, p.lop_days, p.day_counts = data["payable_days"], data["lop_days"], data["day_counts"]
        p.base_earnings = _amounts(data["base_earnings"])
        p.full_month_gross = data["full_month_gross"]
        _apply_amounts(p)
    for uid, p in existing.items():  # employee left or salary removed since the last run
        if uid not in seen:
            db.delete(p)

    audit(db, company_id=ctx.cid, actor_id=ctx.user.id, action="payroll.run", entity="payroll",
          new={"year": year, "month": month, "payslips": len(seen)})
    db.commit()
    return payroll_month(year, month, ctx, db) | {"created": created, "skipped": skipped}


class AdjustmentIn(CamelModel):
    name: str = Field(min_length=1, max_length=60)
    kind: Literal["earning", "deduction"]
    amount: Decimal = Field(gt=0, le=10_000_000)


class PayslipEditIn(CamelModel):
    adjustments: list[AdjustmentIn] = Field(default_factory=list, max_length=20)
    tds: Decimal = Field(default=Decimal(0), ge=0, le=10_000_000)


_RESERVED = {"provident fund", "professional tax", "esi", "tds"}


@router.patch("/payroll/payslips/{pid}")
def edit_payslip(pid: uuid.UUID, body: PayslipEditIn, ctx: Ctx = Depends(payroll_perm), db: Session = Depends(get_db)):
    """Set a draft payslip's one-off earnings and deductions and its TDS."""
    p = db.scalar(select(Payslip).where(Payslip.id == pid))
    if not p:
        raise HTTPException(404, "Payslip not found")
    if p.status != "draft":
        raise HTTPException(409, "This payslip has been issued and can't be changed")
    adjustments = []
    for a in body.adjustments:
        name = " ".join(a.name.split())
        if name.lower() in _RESERVED:
            raise HTTPException(400, f'"{name}" is calculated automatically. Use another name.')
        adjustments.append({"name": name, "kind": a.kind, "amount": float(a.amount)})
    old = {"adjustments": p.adjustments, "tds": _num(p.tds), "net": _num(p.net)}
    p.adjustments, p.tds = adjustments, body.tds
    _apply_amounts(p)
    if p.net < 0:
        raise HTTPException(400, "Deductions can't be more than the gross pay")
    audit(db, company_id=ctx.cid, actor_id=ctx.user.id, action="payslip.edited", entity="payslip", entity_id=p.id,
          old=old, new={"adjustments": adjustments, "tds": _num(p.tds), "net": _num(p.net)})
    db.commit()
    return _detail(p) | {"company": ctx.company.name if ctx.company else None}


@router.post("/payroll/{year}/{month}/finalize")
def finalize(year: int, month: int, ctx: Ctx = Depends(payroll_perm), db: Session = Depends(get_db)):
    """Issue the month's payslips. Employees are notified and can then see them."""
    _check_month(year, month)
    drafts = [p for p in _month_slips(db, year, month) if p.status == "draft"]
    if not drafts:
        raise HTTPException(409, "There are no draft payslips to issue. Run payroll first.")
    now = datetime.now(timezone.utc)
    for p in drafts:
        p.status, p.finalized_at, p.finalized_by = "final", now, ctx.user.id
        notify(db, company_id=ctx.cid, user_id=p.user_id, kind="success",
               title=f"Payslip for {MONTHS[month]} {year}", body="Your payslip is ready to view.",
               link=f"/payslips?id={p.id}")
    audit(db, company_id=ctx.cid, actor_id=ctx.user.id, action="payroll.finalized", entity="payroll",
          new={"year": year, "month": month, "payslips": len(drafts)})
    db.commit()
    return payroll_month(year, month, ctx, db)


@router.get("/payslips/me")
def my_payslips(ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    """The signed-in employee's issued payslips, newest first."""
    rows = db.scalars(select(Payslip).where(Payslip.user_id == ctx.user.id, Payslip.status == "final")
                      .order_by(Payslip.year.desc(), Payslip.month.desc()))
    return {"items": [_summary(p) | {"month_name": MONTHS[p.month]} for p in rows]}


@router.get("/payslips/{pid}")
def get_payslip(pid: uuid.UUID, ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    """One payslip in full. Employees see their own issued payslips; payroll admins see all."""
    p = db.scalar(select(Payslip).where(Payslip.id == pid))
    if not p or not (ctx.can("payroll.manage") or (p.user_id == ctx.user.id and p.status == "final")):
        raise HTTPException(404, "Payslip not found")
    return _detail(p) | {"company": ctx.company.name if ctx.company else None}
