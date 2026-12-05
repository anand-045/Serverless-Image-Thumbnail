import base64, io, json, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from PIL import Image
from app import app as thumb
health = thumb


def call(application, method="GET", body=b"", path="/api/thumbnail"):
    out = {}
    def sr(status, headers): out["status"], out["headers"] = status, dict(headers)
    env = {"PATH_INFO": path, "REQUEST_METHOD": method, "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body)}
    data = b"".join(application(env, sr))
    out["json"] = json.loads(data) if data else None
    return out


def img(fmt="JPEG", size=(1200, 800), mode="RGB"):
    b = io.BytesIO(); Image.new(mode, size, (40, 110, 80)).save(b, fmt); return b.getvalue()


def post(payload): return call(thumb, "POST", json.dumps(payload).encode())


class Tests(unittest.TestCase):
    def test_health(self):
        r = call(health, "GET", b"", "/api/health"); self.assertEqual(r["status"], "200 OK"); self.assertEqual(r["json"]["status"], "healthy")

    def test_width_honored(self):
        for w in (150, 600):
            r = post({"image_base64": base64.b64encode(img()).decode(), "thumbnail_width": w})
            self.assertEqual(r["status"], "200 OK")
            self.assertEqual(r["json"]["metadata"]["thumbnail_width"], w)
            self.assertEqual(r["json"]["metadata"]["thumbnail_height"], w * 2 // 3)

    def test_data_uri_and_png_alpha(self):
        d = "data:image/png;base64," + base64.b64encode(img("PNG", (400, 300), "RGBA")).decode()
        self.assertEqual(post({"image_base64": d, "thumbnail_width": 100})["status"], "200 OK")

    def test_default_width(self):
        r = post({"image_base64": base64.b64encode(img()).decode()})
        self.assertEqual(r["json"]["metadata"]["thumbnail_width"], 300)

    def test_bad_requests(self):
        ok = base64.b64encode(img()).decode()
        cases = [
            {"image_base64": ok, "thumbnail_width": 10},
            {"image_base64": ok, "thumbnail_width": 5000},
            {"image_base64": ok, "thumbnail_width": "300"},
            {"image_base64": ok, "image_url": "https://example.com/a.jpg"},
            {},
            {"image_base64": "!!!notbase64"},
            {"image_base64": base64.b64encode(b"not an image").decode()},
            {"image_base64": base64.b64encode(img("GIF", (50, 50), "P")).decode()},
            {"image_base64": base64.b64encode(img("BMP", (50, 50))).decode()},
        ]
        for c in cases:
            r = post(c); self.assertEqual(r["status"], "400 Bad Request", c); self.assertFalse(r["json"]["success"])

    def test_ssrf_blocked(self):
        for u in ("http://127.0.0.1/a.jpg", "http://localhost/a.jpg", "http://169.254.169.254/latest",
                  "http://10.0.0.1/a.jpg", "ftp://example.com/a.jpg", "http://user:pw@example.com/a.jpg", "file:///etc/passwd"):
            r = post({"image_url": u}); self.assertEqual(r["status"], "400 Bad Request", u)

    def test_methods_and_empty(self):
        self.assertEqual(call(thumb, "GET")["status"], "405 Method Not Allowed")
        self.assertEqual(call(thumb, "OPTIONS")["status"], "204 No Content")
        self.assertEqual(call(thumb, "POST", b"")["status"], "400 Bad Request")
        self.assertEqual(call(thumb, "POST", b"{bad json")["status"], "400 Bad Request")

    def test_unknown_route(self):
        self.assertEqual(call(thumb, "GET", b"", "/api/nope")["status"], "404 Not Found")
        self.assertEqual(call(thumb, "POST", b"", "/api/health")["status"], "405 Method Not Allowed")

    def test_too_large(self):
        r = call(thumb, "POST", b"x" * 4_300_000); self.assertEqual(r["status"], "400 Bad Request")

    def test_3mb_upload_fits(self):
        import random; random.seed(1)
        b = io.BytesIO(); Image.frombytes("RGB", (1200, 800), random.randbytes(1200*800*3)).save(b, "PNG")
        raw = b.getvalue()[: 3 * 1024 * 1024]  # worst case size, content invalid -> must be rejected cleanly, not crash
        body = json.dumps({"image_base64": "data:image/png;base64," + base64.b64encode(raw).decode(), "thumbnail_width": 300}).encode()
        self.assertLess(len(body), 4_200_000)
        self.assertIn(call(thumb, "POST", body)["status"], ("200 OK", "400 Bad Request"))

if __name__ == "__main__": unittest.main(verbosity=2)
