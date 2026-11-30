"""Food calendar regression test. Run against a seeded DB with the API on :8000:

    python tests/test_food.py

Checks that each company sees only its own snacks, that only food managers can edit them, and that
clearing a day removes it. Uses a date in 2030 and clears it again afterwards.
"""
from test_tenant_isolation import call, login, two_companies

DAY = "2030-01-15"
RANGE = "/food?from=2030-01-01&to=2030-01-31"


def menu_on(s, day=DAY):
    status, r = call(s, "GET", RANGE)
    assert status == 200, (status, r)
    return next((m for m in r["items"] if m["date"] == day), None)


def main():
    alphabet_hr, globex = two_companies()
    employee = login("alphabet-inc", "2140", "Password@123")  # Arjun: Employee role only
    try:
        assert call(alphabet_hr, "GET", RANGE)[1]["canEdit"] is True
        assert call(employee, "GET", RANGE)[1]["canEdit"] is False

        status, r = call(alphabet_hr, "PUT", f"/food/{DAY}", {"morning": "  Poha, masala chai ", "evening": "Samosa"})
        assert status == 200 and r["morning"] == "Poha, masala chai", (status, r)
        assert call(globex, "PUT", f"/food/{DAY}", {"morning": "Bagels", "evening": None})[0] == 200

        # Each company sees its own menu for the same day, and employees can read it.
        assert menu_on(employee) == {"date": DAY, "morning": "Poha, masala chai", "evening": "Samosa"}
        assert menu_on(globex) == {"date": DAY, "morning": "Bagels", "evening": None}

        # Only food managers can edit.
        assert call(employee, "PUT", f"/food/{DAY}", {"morning": "Cake"})[0] == 403
        assert menu_on(alphabet_hr)["morning"] == "Poha, masala chai"

        # Validation.
        assert call(alphabet_hr, "PUT", f"/food/{DAY}", {"morning": "x" * 301})[0] == 422
        assert call(alphabet_hr, "GET", "/food?from=2030-01-01&to=2030-04-01")[0] == 400
        assert call(alphabet_hr, "GET", "/food?from=2030-02-01&to=2030-01-01")[0] == 400

        # Clearing both snacks removes the day, for that company only.
        assert call(alphabet_hr, "PUT", f"/food/{DAY}", {"morning": " ", "evening": ""})[0] == 200
        assert menu_on(employee) is None
        assert menu_on(globex) is not None
    finally:
        call(alphabet_hr, "PUT", f"/food/{DAY}", {"morning": "", "evening": ""})
        call(globex, "PUT", f"/food/{DAY}", {"morning": "", "evening": ""})
    print("food calendar OK")


if __name__ == "__main__":
    main()
