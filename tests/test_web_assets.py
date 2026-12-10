import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from serve import SearchServer
from service import SearchApplication
from web_assets import LICENSE_PATHS, WebAssets, content_policy


class WebAssetTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name) / "dist"
        (self.root / "assets").mkdir(parents=True)
        (self.root / "index.html").write_text('<html><script src="/assets/app-123.js"></script></html>')
        (self.root / "assets/app-123.js").write_text('console.log("hello")')
        (self.root / "assets/app-123.css").write_text("body { color: black; }")
        (self.root / "assets/app-123.js.map").write_text("private source map")
        self.assets = WebAssets(self.root)

    def test_compiled_files_have_explicit_mime_types(self):
        self.assertEqual(self.assets.get("/").content_type, "text/html; charset=utf-8")
        self.assertEqual(self.assets.get("/index.html"), self.assets.get("/"))
        self.assertEqual(self.assets.get("/assets/app-123.js").content_type, "text/javascript; charset=utf-8")
        self.assertEqual(self.assets.get("/assets/app-123.css").content_type, "text/css; charset=utf-8")

    def test_paths_cannot_expose_sources_or_escape_the_asset_directory(self):
        secret = Path(self.directory.name) / "secret.js"
        secret.write_text("secret")
        (self.root / "assets/link.js").symlink_to(secret)
        for path in ["/package.json", "/src/App.vue", "/assets/app-123.js.map",
                     "/assets/missing.js", "/assets/../index.html", "/assets/%2e%2e/secret.js",
                     "/assets/%252e%252e/secret.js", "/assets/link.js", "/assets/./app-123.js",
                     "/catalog/source.json", "/catalog/LICENSE.txt", "/licenses/best-practices/source.json",
                     "/licenses/best-practices/../source.json", "/licenses/%2e%2e/secret.js"]:
            with self.subTest(path=path):
                self.assertIsNone(self.assets.get(path))

    def test_missing_build_has_an_actionable_error(self):
        with self.assertRaisesRegex(FileNotFoundError, "make frontend-install frontend-build"):
            WebAssets(Path(self.directory.name) / "missing")

    def test_wsgi_get_head_and_unknown_asset(self):
        app = SearchApplication.__new__(SearchApplication)
        app.assets = self.assets
        app.policy = content_policy()
        app.routes = {}

        def request(path, method="GET"):
            response = {}

            def start_response(status, headers):
                response.update(status=status, headers=dict(headers))

            response["body"] = b"".join(app({"PATH_INFO": path, "REQUEST_METHOD": method}, start_response))
            return response

        result = request("/assets/app-123.js")
        head = request("/assets/app-123.js", "HEAD")
        self.assertEqual(result["status"], "200 OK")
        self.assertEqual(result["headers"]["Content-Type"], "text/javascript; charset=utf-8")
        self.assertEqual(result["headers"], head["headers"])
        self.assertEqual(head["body"], b"")
        self.assertEqual(int(head["headers"]["Content-Length"]), len(result["body"]))
        self.assertEqual(request("/assets/%2e%2e/secret.js")["status"], "404 Not Found")
        self.assertEqual(request("/assets/missing.js")["status"], "404 Not Found")
        for path, source in LICENSE_PATHS.items():
            with self.subTest(path=path):
                notice = request(path)
                self.assertEqual(notice["status"], "200 OK")
                self.assertEqual(notice["headers"]["Content-Type"], "text/plain; charset=utf-8")
                self.assertEqual(notice["body"], source.read_bytes())
                self.assertEqual(request(path, "HEAD")["body"], b"")

    def test_local_server_serves_the_same_assets_and_head_contract(self):
        application = SearchApplication.__new__(SearchApplication)
        application.assets = self.assets
        application.policy = content_policy()
        application.routes = {}
        with patch('serve.SearchApplication', return_value=application):
            server = SearchServer(Path('unused.sqlite'), 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base_url = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base_url + "/assets/app-123.css") as response:
                body = response.read()
                self.assertEqual(response.headers["Content-Type"], "text/css; charset=utf-8")
                self.assertEqual(response.headers["Content-Security-Policy"], content_policy())
            with urlopen(Request(base_url + "/assets/app-123.css", method="HEAD")) as response:
                self.assertEqual(response.read(), b"")
                self.assertEqual(int(response.headers["Content-Length"]), len(body))
            with self.assertRaises(HTTPError) as error:
                urlopen(base_url + "/assets/%2e%2e/secret.js")
            self.assertEqual(error.exception.code, 404)
            for path, source in LICENSE_PATHS.items():
                with self.subTest(path=path), urlopen(base_url + path) as response:
                    self.assertEqual(response.headers["Content-Type"], "text/plain; charset=utf-8")
                    self.assertEqual(response.read(), source.read_bytes())
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
