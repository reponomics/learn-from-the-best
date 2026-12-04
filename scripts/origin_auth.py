"""Authenticate origin requests while preserving Fly's minimal health probe."""

import hmac
import re

HEADER_ENV = "HTTP_X_ORIGIN_VERIFY"
SECRET_PATTERN = re.compile(r"[A-Za-z0-9_-]{32,256}\Z")
FORBIDDEN_BODY = b'{"error":"Forbidden."}'


def load_origin_secret(environment):
    required = environment.get("REQUIRE_ORIGIN_AUTH", "0")
    if required not in ("0", "1"):
        raise ValueError("REQUIRE_ORIGIN_AUTH must be 0 or 1.")
    secret = environment.get("ORIGIN_VERIFY_SECRET", "")
    if not secret:
        if required == "1":
            raise ValueError("ORIGIN_VERIFY_SECRET is required.")
        return None
    if not SECRET_PATTERN.fullmatch(secret):
        raise ValueError("ORIGIN_VERIFY_SECRET must contain 32–256 URL-safe ASCII characters.")
    return secret.encode("ascii")


class OriginAuthentication:
    def __init__(self, application, secret):
        self.application = application
        self.secret = secret

    def authorized(self, environ):
        if self.secret is None:
            return True
        if environ.get("PATH_INFO") == "/healthz" and environ.get("REQUEST_METHOD") in ("GET", "HEAD"):
            return True
        supplied = environ.get(HEADER_ENV, "")
        if not isinstance(supplied, str) or not supplied.isascii():
            return False
        return hmac.compare_digest(supplied.encode("ascii"), self.secret)

    def __call__(self, environ, start_response):
        if self.authorized(environ):
            return self.application(environ, start_response)
        start_response("403 Forbidden", [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(FORBIDDEN_BODY))),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
            ("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"),
        ])
        return [] if environ.get("REQUEST_METHOD") == "HEAD" else [FORBIDDEN_BODY]
