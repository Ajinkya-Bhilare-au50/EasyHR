"""Unit test of the Present rule (no database or server needed):

    python tests/test_present_rule.py
"""
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.attendance import is_present  # noqa: E402

RULE_FROM = date(2026, 12, 1)


def main():
    cs = SimpleNamespace(min_present_hours=Decimal("8.50"), present_rule_from=RULE_FROM)
    day = date(2026, 12, 2)
    assert is_present(cs, day, True, 8.5)
    assert is_present(cs, day, True, 10)
    assert not is_present(cs, day, True, 8.49)
    assert not is_present(cs, day, True, 0)  # checked in but never checked out
    assert not is_present(cs, day, False, 0)
    assert not is_present(cs, RULE_FROM, True, 8.0)  # the rule applies from its first day

    # Days before the rule started keep the old rule: any check-in is Present.
    assert is_present(cs, date(2026, 11, 30), True, 1.0)
    assert not is_present(cs, date(2026, 11, 30), False, 0)

    # No start date (companies created after the change): the rule always applies.
    assert not is_present(SimpleNamespace(min_present_hours=Decimal("8.50"), present_rule_from=None), date(2020, 1, 1), True, 8)

    # The threshold is the company's setting.
    assert is_present(SimpleNamespace(min_present_hours=Decimal("4.00"), present_rule_from=None), day, True, 4)
    print("present rule OK")


if __name__ == "__main__":
    main()
