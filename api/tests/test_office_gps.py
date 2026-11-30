"""Office GPS check regression test. Run against a seeded DB with the API on :8000:

    python tests/test_office_gps.py

Checks that a check-out keeps the check-in's location, that office punches are verified against the
company's offices in "flag" and "enforce" modes, that WFH punches never store a position, and that
another company can't see or change the offices. Adds a few punches to Globex's admin for today, and
leaves Globex with no offices and the default "flag" policy.

The API allows 10 punches a minute from one IP address, so this test pauses when it reaches that
limit and takes about two minutes.
"""
import time

from test_tenant_isolation import call, two_companies

OFFICE = {"name": "Test office", "latitude": 18.5204, "longitude": 73.8567, "radiusM": 200}
AT_OFFICE = {"latitude": 18.5210, "longitude": 73.8570, "accuracy": 20}  # about 75 m away
FAR_AWAY = {"latitude": 18.5650, "longitude": 73.8567, "accuracy": 20}  # about 5 km north


def post_punch(s, body):
    """POST a punch, waiting out the punch rate limit when it is reached."""
    while True:
        status, r = call(s, "POST", "/attendance/punch", {"source": "web", **body})  # call() drops an empty body
        if status != 429:
            return status, r
        print("punch rate limit reached, waiting a minute...")
        time.sleep(61)


def punch(s, expect=200, **body):
    status, r = post_punch(s, body)
    assert status == expect, (status, r, body)
    return r


def last_punch(s):
    return call(s, "GET", "/attendance/today")[1]["punches"][-1]


def ensure_checked_out(s):
    if call(s, "GET", "/attendance/today")[1]["checkedIn"]:
        punch(s)


def main():
    alphabet, globex = two_companies()
    ensure_checked_out(globex)
    for o in call(globex, "GET", "/admin/offices")[1]["items"]:
        call(globex, "DELETE", f"/admin/offices/{o['id']}")
    assert call(globex, "PUT", "/admin/offices/policy", {"mode": "flag"})[0] == 200

    # No offices yet: nothing is GPS-checked.
    assert call(globex, "GET", "/attendance/today")[1]["gps"]["enabled"] is False
    punch(globex, location="WFO", **AT_OFFICE)
    assert last_punch(globex)["geoStatus"] is None
    punch(globex)

    status, office = call(globex, "POST", "/admin/offices", OFFICE)
    assert status == 200, office
    try:
        # Other companies can't see, change or delete it, and their punches aren't checked against it.
        assert all(o["id"] != office["id"] for o in call(alphabet, "GET", "/admin/offices")[1]["items"])
        assert call(alphabet, "PUT", f"/admin/offices/{office['id']}", OFFICE)[0] == 404
        assert call(alphabet, "DELETE", f"/admin/offices/{office['id']}")[0] == 404
        assert call(globex, "GET", "/attendance/today")[1]["gps"] == {"enabled": True, "mode": "flag"}

        # Flag: office punches are recorded with the result, never refused.
        punch(globex, location="WFO", **AT_OFFICE)
        p = last_punch(globex)
        assert (p["location"], p["geoStatus"], p["office"]) == ("WFO", "verified", "Test office"), p
        # A check-out keeps the check-in's location, whatever the browser says.
        punch(globex, location="WFH", **FAR_AWAY)
        p = last_punch(globex)
        assert (p["type"], p["location"], p["geoStatus"]) == ("out", "WFO", "outside"), p
        assert 4500 < p["distanceM"] < 5500, p

        punch(globex, location="WFO")
        assert last_punch(globex)["geoStatus"] == "unavailable"
        punch(globex)

        # WFH: no position is stored even if the browser sends one, and the check-out stays WFH.
        punch(globex, location="WFH", **AT_OFFICE)
        state = call(globex, "GET", "/attendance/today")[1]
        assert state["openLocation"] == "WFH"
        punch(globex, location="WFO", **AT_OFFICE)
        raw = call(globex, "GET", "/attendance/raw")[1]["items"][:2]  # newest first: the WFH out and in
        assert all(r["location"] == "WFH" and r["latitude"] is None and r["geoStatus"] is None for r in raw), raw

        # Enforce: an office check-in must be at an office; check-out is never blocked.
        assert call(globex, "PUT", "/admin/offices/policy", {"mode": "enforce"})[0] == 200
        status, r = post_punch(globex, {"location": "WFO", **FAR_AWAY})
        assert status == 403 and "Test office" in r["detail"], (status, r)
        assert post_punch(globex, {"location": "WFO"})[0] == 403
        punch(globex, location="WFH")  # home check-ins still work
        punch(globex)
        punch(globex, location="WFO", **AT_OFFICE)
        punch(globex, **FAR_AWAY)
        assert last_punch(globex)["geoStatus"] == "outside"

        # Off: office punches don't ask for a position.
        assert call(globex, "PUT", "/admin/offices/policy", {"mode": "off"})[0] == 200
        punch(globex, location="WFO", **FAR_AWAY)
        assert last_punch(globex)["geoStatus"] is None
        punch(globex)

        assert call(globex, "PUT", "/admin/offices/policy", {"mode": "sometimes"})[0] == 400
        assert call(globex, "POST", "/admin/offices", {**OFFICE, "latitude": 95})[0] == 422
        assert post_punch(globex, {"location": "WFO", "latitude": 200, "longitude": 0})[0] == 422
    finally:
        ensure_checked_out(globex)
        call(globex, "DELETE", f"/admin/offices/{office['id']}")
        call(globex, "PUT", "/admin/offices/policy", {"mode": "flag"})
    print("office GPS OK")


if __name__ == "__main__":
    main()
