"""Profile photo regression test. Run against a seeded DB with the API on :8000:

    python tests/test_photos.py

Checks that a photo is visible only inside its own company, that another company can't remove it, and
that the server rejects a file whose bytes aren't really an image. Leaves Globex's admin without a photo.
"""
import base64
import urllib.error

from test_tenant_isolation import BASE, call, two_companies

# The server only checks the file signature, so a PNG header plus padding is enough for a test upload.
FAKE_PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 64).decode()
NOT_AN_IMAGE = "data:image/png;base64," + base64.b64encode(b"<svg onload=alert(1)/>").decode()


def get_photo(s, user_id):
    try:
        with s.open(f"{BASE}/people/{user_id}/photo") as r:
            return r.status, r.headers.get("content-type"), r.headers.get("x-content-type-options")
    except urllib.error.HTTPError as e:
        return e.code, None, None


def main():
    alphabet, globex = two_companies()

    status, me = call(globex, "PUT", "/people/me/photo", {"dataUrl": FAKE_PNG})
    assert status == 200, (status, me)
    uid = me["id"]
    try:
        assert get_photo(globex, uid) == (200, "image/png", "nosniff"), get_photo(globex, uid)
        assert get_photo(alphabet, uid)[0] == 404, "another company can see the photo"
        assert call(alphabet, "DELETE", f"/people/{uid}/photo")[0] == 404, "another company can remove the photo"
        assert get_photo(globex, uid)[0] == 200, "photo disappeared after another company's delete"

        status, body = call(globex, "PUT", "/people/me/photo", {"dataUrl": NOT_AN_IMAGE})
        assert status == 400, (status, body)
        assert get_photo(globex, uid)[1] == "image/png", "a rejected upload replaced the photo"
    finally:
        assert call(globex, "DELETE", "/people/me/photo")[0] == 200
    assert get_photo(globex, uid)[0] == 404, "photo still served after removal"
    print("photos OK")


if __name__ == "__main__":
    main()
