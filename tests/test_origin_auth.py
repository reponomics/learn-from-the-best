import secrets
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from origin_auth import HEADER_ENV, OriginAuthentication, load_origin_secret


class OriginConfigurationTests(unittest.TestCase):
    def test_local_service_can_run_without_secret(self):
        self.assertIsNone(load_origin_secret({}))
        self.assertIsNone(load_origin_secret({"REQUIRE_ORIGIN_AUTH": "0"}))

    def test_required_secret_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "required"):
            load_origin_secret({"REQUIRE_ORIGIN_AUTH": "1"})

    def test_configured_secret_enables_authentication(self):
        secret = secrets.token_urlsafe(32)
        for required in ("0", "1"):
            with self.subTest(required=required):
                self.assertEqual(load_origin_secret({"REQUIRE_ORIGIN_AUTH": required,
                                                    "ORIGIN_VERIFY_SECRET": secret}), secret.encode("ascii"))

    def test_invalid_configuration_does_not_echo_secret(self):
        for secret in ("short", "a" * 257, "x" * 32 + "\n", "ü" * 32, "x" * 32 + ","):
            with self.subTest(length=len(secret)):
                with self.assertRaises(ValueError) as raised:
                    load_origin_secret({"ORIGIN_VERIFY_SECRET": secret})
                self.assertNotIn(secret, str(raised.exception))
        with self.assertRaisesRegex(ValueError, "must be 0 or 1"):
            load_origin_secret({"REQUIRE_ORIGIN_AUTH": "true"})


class OriginAuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.secret = secrets.token_urlsafe(32)
        self.application = Mock(return_value=[b"application"])
        self.middleware = OriginAuthentication(self.application, self.secret.encode("ascii"))
        self.start_response = Mock()

    def request(self, path="/", method="GET", **extra):
        return self.middleware({"PATH_INFO": path, "REQUEST_METHOD": method, **extra}, self.start_response)

    def test_missing_secret_blocks_all_application_surfaces(self):
        for path in ("/", "/index.html", "/assets/app.js", "/api/search", "/api/dataset",
                     "/api/findings", "/licenses/best-practices/LICENSE.txt", "/unknown"):
            with self.subTest(path=path):
                body = b"".join(self.request(path))
                self.assertEqual(self.start_response.call_args.args[0], "403 Forbidden")
                headers = dict(self.start_response.call_args.args[1])
                self.assertEqual(headers["Cache-Control"], "no-store")
                self.assertEqual(int(headers["Content-Length"]), len(body))
                self.assertNotIn(self.secret.encode(), body)
        self.application.assert_not_called()

    def test_invalid_header_is_denied_without_dispatch(self):
        for value in ("", secrets.token_urlsafe(32), self.secret + "," + self.secret,
                      self.secret + " ", "é", "\ud800", None):
            with self.subTest(value_type=type(value).__name__):
                self.request(**{HEADER_ENV: value})
                self.assertEqual(self.start_response.call_args.args[0], "403 Forbidden")
        self.application.assert_not_called()

    def test_other_proxy_headers_do_not_authenticate(self):
        self.request(HTTP_CF_CONNECTING_IP="127.0.0.1", HTTP_CF_RAY="fake",
                     HTTP_HOST="best.reponomics.org", HTTP_X_FORWARDED_FOR="127.0.0.1")
        self.assertEqual(self.start_response.call_args.args[0], "403 Forbidden")
        self.application.assert_not_called()

    def test_valid_header_passes_request_to_application(self):
        body = self.request("/api/search", QUERY_STRING="q=example", **{HEADER_ENV: self.secret})
        self.assertEqual(body, [b"application"])
        self.application.assert_called_once()
        environ, start_response = self.application.call_args.args
        self.assertEqual(environ["QUERY_STRING"], "q=example")
        self.assertIs(start_response, self.start_response)

    def test_health_probe_allows_only_exact_path_and_read_methods(self):
        for method in ("GET", "HEAD"):
            with self.subTest(method=method):
                self.request("/healthz", method, QUERY_STRING="ignored")
                self.application.assert_called_once()
                self.application.reset_mock()
        for path, method in (("/healthz/", "GET"), ("/healthz/../api/search", "GET"),
                             ("/%68ealthz", "GET"), ("/healthz", "POST"), ("/healthz", "OPTIONS")):
            with self.subTest(path=path, method=method):
                self.request(path, method)
                self.assertEqual(self.start_response.call_args.args[0], "403 Forbidden")
        self.application.assert_not_called()

    def test_unauthorized_head_has_no_body(self):
        self.assertEqual(self.request(method="HEAD"), [])
        self.assertEqual(self.start_response.call_args.args[0], "403 Forbidden")
        self.application.assert_not_called()

    def test_unconfigured_local_service_passes_through(self):
        self.middleware = OriginAuthentication(self.application, None)
        self.assertEqual(self.request(), [b"application"])
        self.application.assert_called_once()
