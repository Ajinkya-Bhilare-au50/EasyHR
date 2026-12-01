"""Payroll API regression test. Run against a seeded DB with the API on :8000:

    python tests/test_payroll.py

Locks January 2030 for both test companies (locks can't be undone, so a far-future month is used),
runs payroll, edits a draft payslip and checks permissions and company isolation. It never issues
the payslips, so it can be run again.
"""
from test_tenant_isolation import call, login, two_companies

Y, M = 2030, 1
MONTH = f"/payroll/{Y}/{M}"


def main():
    alphabet_hr, globex = two_companies()
    employee = login("alphabet-inc", "2140", "Password@123")  # Arjun: Employee role only

    # Only payroll admins see payroll.
    assert call(employee, "GET", MONTH)[0] == 403
    assert call(employee, "POST", f"{MONTH}/run")[0] == 403

    # Payroll needs the month locked first.
    if not call(globex, "GET", MONTH)[1]["locked"]:
        assert call(globex, "POST", f"{MONTH}/run")[0] == 409
        assert call(globex, "POST", "/admin/payroll-lock", {"year": Y, "month": M})[0] == 201
    if not call(alphabet_hr, "GET", MONTH)[1]["locked"]:
        assert call(alphabet_hr, "POST", "/admin/payroll-lock", {"year": Y, "month": M})[0] == 201

    status, a = call(alphabet_hr, "POST", f"{MONTH}/run")
    assert status == 200 and a["status"] == "draft" and a["items"], (status, a)
    assert call(globex, "POST", f"{MONTH}/run")[0] == 200

    # Each company sees only its own payslips.
    g = call(globex, "GET", MONTH)[1]
    a_ids, g_ids = {p["id"] for p in a["items"]}, {p["id"] for p in g["items"]}
    assert not (a_ids & g_ids)
    assert all(p["employee"]["name"] != "Arjun" for p in g["items"])

    # The whole month is still ahead, so every day is paid at the full monthly salary.
    arjun = next(p for p in a["items"] if p["employee"]["employeeCode"] == "2140")
    assert arjun["lopDays"] == 0 and arjun["payableDays"] == 31, arjun
    status, slip = call(alphabet_hr, "GET", f"/payslips/{arjun['id']}")
    assert status == 200 and slip["deductions"]["Provident fund"] == 1800, slip
    assert abs(sum(slip["earnings"].values()) - slip["gross"]) < 1
    assert abs(slip["gross"] - slip["totalDeductions"] - slip["net"]) < 1
    base_net = slip["net"] + slip["tds"]  # net before any TDS from an earlier run

    try:
        # HR adds a bonus, a recovery and TDS.
        status, r = call(alphabet_hr, "PATCH", f"/payroll/payslips/{arjun['id']}", {
            "adjustments": [{"name": "Joining bonus", "kind": "earning", "amount": 5000},
                            {"name": "Loan recovery", "kind": "deduction", "amount": 1000}], "tds": 2500})
        assert status == 200, (status, r)
        assert r["earnings"]["Joining bonus"] == 5000 and r["deductions"]["TDS"] == 2500
        assert abs(r["net"] - (base_net + 5000 - 1000 - 2500)) < 1, (r["net"], base_net)

        # Statutory names are reserved; amounts must be positive.
        assert call(alphabet_hr, "PATCH", f"/payroll/payslips/{arjun['id']}",
                    {"adjustments": [{"name": "TDS", "kind": "deduction", "amount": 1}]})[0] == 400
        assert call(alphabet_hr, "PATCH", f"/payroll/payslips/{arjun['id']}",
                    {"adjustments": [{"name": "Bonus", "kind": "earning", "amount": -5}]})[0] == 422

        # Re-running keeps HR's adjustments.
        call(alphabet_hr, "POST", f"{MONTH}/run")
        assert call(alphabet_hr, "GET", f"/payslips/{arjun['id']}")[1]["deductions"]["TDS"] == 2500

        # A draft is hidden from the employee, and other companies can't see or edit it.
        assert call(employee, "GET", f"/payslips/{arjun['id']}")[0] == 404
        assert all(p["id"] != arjun["id"] for p in call(employee, "GET", "/payslips/me")[1]["items"])
        assert call(globex, "GET", f"/payslips/{arjun['id']}")[0] == 404
        assert call(globex, "PATCH", f"/payroll/payslips/{arjun['id']}", {"adjustments": [], "tds": 0})[0] == 404
    finally:
        call(alphabet_hr, "PATCH", f"/payroll/payslips/{arjun['id']}", {"adjustments": [], "tds": 0})
    print("payroll OK")


if __name__ == "__main__":
    main()
