"""Payroll: turn a month's attendance and an employee's salary into a payslip.

How the total is worked out
1. Each day of the month is payable or loss-of-pay (LOP). Present, paid leave, holidays and week-offs
   are paid. Absent days, unpaid leave (a leave type with is_paid = False) and days before the
   employee joined are LOP. Days after today (payroll run before month end) are paid.
2. Earned salary = each monthly component x payable days / days in month (calendar-day method).
   A salary revision part-way through the month is applied from its effective date.
3. HR adds one-off earnings (bonus, arrears) and deductions (loan recovery), and enters TDS.
4. Statutory deductions: employee PF, Maharashtra Professional Tax, employee ESI.
5. Net pay = gross - deductions, in whole rupees.

The amount functions at the bottom are pure (no database) so tests can call them directly.
"""

import calendar
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AttendanceDay, CompanySettings, Compensation, LeaveRequest, LeaveType, User
from .attendance import local_today, non_work_statuses

ZERO = Decimal(0)
PF_RATE = Decimal("0.12")
PF_WAGE_CAP = Decimal(15000)  # employee PF is 12% of Basic, with Basic counted up to this
ESI_RATE = Decimal("0.0075")
ESI_WAGE_LIMIT = Decimal(21000)  # ESI applies when the full monthly gross is at most this

# CTC components that are not part of the monthly salary: the employer's PF and gratuity are paid
# into funds, and a yearly bonus is paid as a one-off adjustment in the month it is given.
_NOT_MONTHLY = ("provident", "gratuity", "bonus", "employer")


def rupees(v) -> Decimal:
    return Decimal(v).quantize(Decimal(1), ROUND_HALF_UP)


def is_monthly_component(name: str) -> bool:
    n = name.strip().lower()
    return n != "pf" and not any(k in n for k in _NOT_MONTHLY)


def monthly_structure(annual_ctc, components: dict | None) -> dict[str, Decimal]:
    """Monthly amount of each salary component paid in the payslip. Without a component breakdown
    the CTC is split 40% Basic, 20% HRA, 40% Special allowance."""
    monthly = {k: Decimal(str(v)) / 12 for k, v in (components or {}).items() if is_monthly_component(k)}
    if not any(monthly.values()):
        m = Decimal(str(annual_ctc)) / 12
        monthly = {"Basic": m * Decimal("0.4"), "HRA": m * Decimal("0.2"), "Special allowance": m * Decimal("0.4")}
    return monthly


def professional_tax_maharashtra(gross: Decimal, gender: str | None, month: int) -> Decimal:
    """Maharashtra PT per month. Women earning up to 25,000 a month pay nothing; men are exempt up
    to 7,500 and pay 175 up to 10,000. Above that, 200 a month and 300 in February (2,500 a year)."""
    if gross <= 0:
        return ZERO
    if (gender or "").strip().lower() == "female":
        if gross <= 25000:
            return ZERO
    else:
        if gross <= 7500:
            return ZERO
        if gross <= 10000:
            return Decimal(175)
    return Decimal(300) if month == 2 else Decimal(200)


def prorate(segments: list[tuple[dict[str, Decimal], int]], days_in_month: int) -> dict[str, Decimal]:
    """Earned salary. Each segment is (monthly structure, payable days paid at that structure)."""
    out: dict[str, Decimal] = {}
    for structure, days in segments:
        for name, amount in structure.items():
            out[name] = out.get(name, ZERO) + amount * days / days_in_month
    return {k: rupees(v) for k, v in out.items()}


def compute_amounts(base_earnings: dict, full_month_gross, gender: str | None, month: int,
                    adjustments: list[dict], tds) -> dict:
    """Earnings, deductions and net pay from the earned salary plus HR's adjustments and TDS."""
    earnings = {k: rupees(v) for k, v in base_earnings.items()}
    for a in adjustments:
        if a["kind"] == "earning":
            earnings[a["name"]] = earnings.get(a["name"], ZERO) + rupees(a["amount"])
    gross = sum(earnings.values(), ZERO)

    basic = sum((v for k, v in base_earnings.items() if "basic" in k.lower()), ZERO)
    deductions: dict[str, Decimal] = {}
    pf = rupees(min(Decimal(basic), PF_WAGE_CAP) * PF_RATE)
    if pf:
        deductions["Provident fund"] = pf
    pt = professional_tax_maharashtra(gross, gender, month)
    if pt:
        deductions["Professional tax"] = pt
    if gross > 0 and Decimal(str(full_month_gross)) <= ESI_WAGE_LIMIT:
        deductions["ESI"] = (gross * ESI_RATE).quantize(Decimal(1), ROUND_CEILING)  # ESIC rounds up
    if rupees(tds):
        deductions["TDS"] = rupees(tds)
    for a in adjustments:
        if a["kind"] == "deduction":
            deductions[a["name"]] = deductions.get(a["name"], ZERO) + rupees(a["amount"])

    total = sum(deductions.values(), ZERO)
    return {"earnings": earnings, "deductions": deductions, "gross": gross, "total_deductions": total,
            "net": gross - total}


# --------------------------------------------------------------------------- reading the month


def month_bounds(year: int, month: int) -> tuple[date, date, int]:
    dim = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, dim), dim


def day_statuses(db: Session, cs: CompanySettings, user_ids: list, year: int, month: int) -> dict:
    """{(user_id, date): status} for the month. P comes from attendance; every other day is worked out
    again from leave, holidays and week-offs, so a holiday added after the day still counts. Leave is
    split into PL (paid) and UL (unpaid)."""
    start, end, _ = month_bounds(year, month)
    out = non_work_statuses(db, cs, user_ids, start, end)
    present = db.execute(select(AttendanceDay.user_id, AttendanceDay.date).where(
        AttendanceDay.user_id.in_(user_ids), AttendanceDay.date >= start, AttendanceDay.date <= end,
        AttendanceDay.status == "P")).all()
    unpaid = set()
    for uid, f, t in db.execute(select(LeaveRequest.user_id, LeaveRequest.from_date, LeaveRequest.to_date)
                                .join(LeaveType, LeaveRequest.leave_type_id == LeaveType.id).where(
            LeaveRequest.user_id.in_(user_ids), LeaveRequest.status == "approved", LeaveType.is_paid.is_(False),
            LeaveRequest.from_date <= end, LeaveRequest.to_date >= start)).all():
        d = max(f, start)
        while d <= min(t, end):
            unpaid.add((uid, d))
            d += timedelta(days=1)
    for key, status in out.items():
        if status == "L":
            out[key] = "UL" if key in unpaid else "PL"
    for key in present:
        out[tuple(key)] = "P"
    return out


def build_payslip_data(db: Session, cs: CompanySettings, user: User, comps: list[Compensation],
                       statuses: dict, year: int, month: int) -> dict | None:
    """Days and earned salary for one employee, or None when they have no salary for this month."""
    start, end, dim = month_bounds(year, month)
    comps = sorted((c for c in comps if c.effective_from <= end), key=lambda c: c.effective_from)
    if not comps:
        return None
    today = local_today(cs)
    counts = {k: 0 for k in ("present", "paid_leave", "unpaid_leave", "holidays", "week_offs", "absent",
                             "not_joined", "upcoming")}
    names = {"P": "present", "PL": "paid_leave", "UL": "unpaid_leave", "H": "holidays", "WO": "week_offs",
             "A": "absent"}
    days_per_comp: dict = {}
    lop = 0
    d = start
    while d <= end:
        if user.joined_on and d < user.joined_on:
            kind = "not_joined"
        elif d > today:
            kind = "upcoming"
        else:
            kind = names[statuses.get((user.id, d), "A")]
        counts[kind] += 1
        if kind in ("absent", "unpaid_leave", "not_joined"):
            lop += 1
        else:
            comp = next((c for c in reversed(comps) if c.effective_from <= d), None)
            if comp:
                days_per_comp[comp.id] = days_per_comp.get(comp.id, 0) + 1
        d += timedelta(days=1)

    current = comps[-1]
    by_id = {c.id: c for c in comps}
    segments = [(monthly_structure(by_id[cid].annual_ctc, by_id[cid].components), n) for cid, n in days_per_comp.items()]
    full = monthly_structure(current.annual_ctc, current.components)
    return {
        "annual_ctc": Decimal(str(current.annual_ctc)),
        "days_in_month": dim,
        "payable_days": dim - lop,
        "lop_days": lop,
        "day_counts": counts,
        "base_earnings": prorate(segments, dim),
        "full_month_gross": rupees(sum(full.values(), ZERO)),
    }
