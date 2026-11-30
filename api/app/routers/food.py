"""Food calendar: the morning and evening snacks a company serves each day.

Every signed-in employee sees their own company's calendar (the session's tenant filter scopes every
query). Editing needs the food.manage permission.
"""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..audit import audit
from ..common import CamelModel, company_settings
from ..db import get_db
from ..deps import Ctx, get_ctx, require
from ..models import FoodMenu
from ..services.attendance import local_today

router = APIRouter(prefix="/api/food", tags=["food calendar"])

MAX_DAYS = 62


def _menu(m: FoodMenu) -> dict:
    return {"date": m.date, "morning": m.morning, "evening": m.evening}


def _clean(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


@router.get("")
def food_calendar(from_: date | None = Query(None, alias="from"), to: date | None = None,
                  ctx: Ctx = Depends(get_ctx), db: Session = Depends(get_db)):
    """Menus between from and to (default: the current month), plus today's date in the company zone."""
    cid = ctx.cid  # a company user; the master console has no food calendar
    today = local_today(company_settings(db, cid))
    from_ = from_ or today.replace(day=1)
    to = to or (from_.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    if from_ > to or (to - from_).days >= MAX_DAYS:
        raise HTTPException(400, f"Choose a range of up to {MAX_DAYS} days")
    menus = db.scalars(select(FoodMenu).where(FoodMenu.date >= from_, FoodMenu.date <= to).order_by(FoodMenu.date))
    return {"from": from_, "to": to, "today": today, "can_edit": ctx.can("food.manage"),
            "items": [_menu(m) for m in menus]}


class MenuIn(CamelModel):
    morning: str | None = Field(None, max_length=300)
    evening: str | None = Field(None, max_length=300)


@router.put("/{day}")
def set_menu(day: date, body: MenuIn, ctx: Ctx = Depends(require("food.manage")), db: Session = Depends(get_db)):
    """Set one day's snacks. Leaving both empty removes the day."""
    morning, evening = _clean(body.morning), _clean(body.evening)
    m = db.scalar(select(FoodMenu).where(FoodMenu.date == day))
    old = _menu(m) if m else None
    if not morning and not evening:
        if m:
            db.delete(m)
    else:
        if not m:
            m = FoodMenu(company_id=ctx.cid, date=day)
            db.add(m)
        m.morning, m.evening = morning, evening
    new = {"date": day, "morning": morning, "evening": evening} if (morning or evening) else None
    if old != new:
        audit(db, company_id=ctx.cid, actor_id=ctx.user.id, action="food.updated", entity="food_menu", old=old, new=new)
    db.commit()
    return new or {"date": day, "morning": None, "evening": None}
