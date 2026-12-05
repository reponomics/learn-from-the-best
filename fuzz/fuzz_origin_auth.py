"""Check origin authentication and WSGI dispatch using synthetic requests."""

import json
import sys
from pathlib import Path

import atheris

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
with atheris.instrument_imports(include=["origin_auth"]):
    from origin_auth import FORBIDDEN_BODY, HEADER_ENV, OriginAuthentication

# Public synthetic fixture, deliberately unrelated to any deployment credential.
SECRET = "fuzz-fixture-origin-secret-not-for-deployment"


@atheris.instrument_func
def test_one_input(data):
    try:
        request = json.loads(data)
    except (ValueError, RecursionError):
        return
    if not isinstance(request, dict):
        return
    environ = {
        "PATH_INFO": request.get("path"),
        "REQUEST_METHOD": request.get("method"),
        HEADER_ENV: request.get("header"),
    }
    calls, statuses = [], []

    def application(environment, start_response):
        calls.append(environment)
        start_response("200 OK", [])
        return [b"application"]

    allowed = ((request.get("path") == "/healthz" and request.get("method") in ("GET", "HEAD"))
               or request.get("header") == SECRET)
    guard = OriginAuthentication(application, SECRET.encode("ascii"))
    body = list(guard(environ, lambda status, headers: statuses.append(status)))
    assert bool(calls) == allowed
    assert statuses == ["200 OK" if allowed else "403 Forbidden"]
    expected = [b"application"] if allowed else [] if request.get("method") == "HEAD" else [FORBIDDEN_BODY]
    assert body == expected


if __name__ == "__main__":
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()
