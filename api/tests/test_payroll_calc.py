"""Unit test of the payslip calculation (no database or server needed):

    python tests/test_payroll_calc.py
"""
import sys
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace as NS
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.payroll import (  # noqa: E402
    build_payslip_data, compute_amounts, monthly_structure, professional_tax_maharashtra as pt, prorate,
)


def month_data(statuses: dict, joined=None, comps=None):
    """build_payslip_data for November 2025 (30 days, in the past) with fake rows instead of the database."""
    user = NS(id="u1", joined_on=joined)
    comps = comps or [NS(id="c1", effective_from=date(2025, 4, 1), annual_ctc=1_200_000, components={})]
    cs = NS(timezone="Asia/Calcutta")
    return build_payslip_data(None, cs, user, comps, {("u1", date(2025, 11, d)): st for d, st in statuses.items()}, 2025, 11)


def check_days():
    every = {d: "P" for d in range(1, 31)}
    r = month_data(every)
    assert r["payable_days"] == 30 and r["lop_days"] == 0
    assert r["base_earnings"] == {"Basic": 40000, "HRA": 20000, "Special allowance": 40000}
    assert r["full_month_gross"] == 100000

    # Absent and unpaid leave are LOP; paid leave, holidays and week-offs are paid.
    r = month_data(every | {3: "A", 4: "UL", 5: "PL", 6: "H", 8: "WO"})
    assert r["lop_days"] == 2 and r["payable_days"] == 28
    c = r["day_counts"]
    assert (c["absent"], c["unpaid_leave"], c["paid_leave"], c["holidays"], c["week_offs"], c["present"]) == (1, 1, 1, 1, 1, 25)
    assert r["base_earnings"]["Basic"] == 37333  # 40,000 x 28/30

    # A day with no attendance row is absent.
    assert month_data({d: "P" for d in range(2, 31)})["lop_days"] == 1

    # Joined on the 11th: the first 10 days are LOP.
    r = month_data(every, joined=date(2025, 11, 11))
    assert r["day_counts"]["not_joined"] == 10 and r["payable_days"] == 20

    # Salary revised from the 16th: half the month at each salary, and ESI eligibility uses the new one.
    comps = [NS(id="old", effective_from=date(2025, 4, 1), annual_ctc=1_200_000, components={}),
             NS(id="new", effective_from=date(2025, 11, 16), annual_ctc=2_400_000, components={})]
    r = month_data(every, comps=comps)
    assert r["base_earnings"]["Basic"] == 60000 and r["annual_ctc"] == 2_400_000 and r["full_month_gross"] == 200000

    # No salary that started by the end of the month: no payslip.
    assert month_data(every, comps=[NS(id="x", effective_from=date(2025, 12, 1), annual_ctc=1, components={})]) is None


def main():
    # CTC components that aren't paid monthly (employer PF, bonus) are left out of the monthly salary.
    s = monthly_structure(1_200_000, {"Basic": 480000, "HRA": 240000, "Special allowance": 360000,
                                      "Provident fund": 57600, "Performance bonus": 62400})
    assert set(s) == {"Basic", "HRA", "Special allowance"}
    assert s["Basic"] == 40000 and s["HRA"] == 20000 and s["Special allowance"] == 30000
    # No breakdown: 40 / 20 / 40 split of CTC / 12.
    assert monthly_structure(1_200_000, {}) == {"Basic": 40000, "HRA": 20000, "Special allowance": 40000}

    # Full month: all of it.
    full = prorate([(s, 30)], 30)
    assert full == {"Basic": 40000, "HRA": 20000, "Special allowance": 30000}
    # 2 LOP days in a 30-day month: 28/30 of each component.
    part = prorate([(s, 28)], 30)
    assert part == {"Basic": D(37333), "HRA": D(18667), "Special allowance": D(28000)}
    # Revision on the 16th of a 30-day month: 15 days at each salary.
    new = {k: v * 2 for k, v in s.items()}
    assert prorate([(s, 15), (new, 15)], 30)["Basic"] == 60000

    # Gross 90,000 in December: PF capped at 1,800, PT 200, no ESI, TDS as entered.
    r = compute_amounts(full, 90000, "Male", 12, [], 5000)
    assert r["gross"] == 90000
    assert r["deductions"] == {"Provident fund": 1800, "Professional tax": 200, "TDS": 5000}
    assert r["total_deductions"] == 7000 and r["net"] == 83000
    # February PT is 300.
    assert compute_amounts(full, 90000, "Male", 2, [], 0)["deductions"]["Professional tax"] == 300

    # Adjustments: a bonus is added to gross (and PT/ESI base), a loan recovery to deductions.
    r = compute_amounts(full, 90000, "Female", 12, [{"name": "Diwali bonus", "kind": "earning", "amount": 10000},
                                                    {"name": "Loan recovery", "kind": "deduction", "amount": 2500}], 0)
    assert r["earnings"]["Diwali bonus"] == 10000 and r["gross"] == 100000
    assert r["deductions"]["Loan recovery"] == 2500 and r["net"] == 100000 - 1800 - 200 - 2500

    # Low salary: PF on actual Basic, ESI 0.75% rounded up, women under 25,000 pay no PT.
    low = {"Basic": D(8000), "HRA": D(4000), "Special allowance": D(6000)}
    r = compute_amounts(low, 18000, "Female", 12, [], 0)
    assert r["deductions"] == {"Provident fund": 960, "ESI": 135}
    assert r["net"] == 18000 - 960 - 135
    r = compute_amounts(low, 18000, "Male", 12, [], 0)
    assert r["deductions"]["Professional tax"] == 200
    # ESI eligibility is by the full month's salary, so LOP doesn't make a 30,000 earner eligible.
    assert "ESI" not in compute_amounts(low, 30000, "Male", 12, [], 0)["deductions"]

    # Maharashtra PT slabs.
    assert pt(D(7500), "Male", 5) == 0
    assert pt(D(7501), "Male", 5) == 175
    assert pt(D(10000), "Male", 2) == 175
    assert pt(D(10001), "Male", 5) == 200
    assert pt(D(25000), "Female", 5) == 0
    assert pt(D(25001), "Female", 2) == 300
    assert pt(D(0), "Male", 5) == 0

    # Whole month LOP: nothing paid, nothing deducted.
    r = compute_amounts(prorate([(s, 0)], 30), 90000, "Male", 12, [], 0)
    assert r["gross"] == 0 and r["deductions"] == {} and r["net"] == 0
    check_days()
    print("payroll calculation OK")


if __name__ == "__main__":
    main()
