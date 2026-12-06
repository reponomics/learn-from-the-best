"""Serve the compiled application and explicitly selected license notices."""

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
WEB_ROOT = ROOT / "web/dist"
LICENSE_PATHS = {
    "/licenses/best-practices/LICENSE.txt": ROOT / "catalog/LICENSE.txt",
    "/licenses/CDLA-Permissive-2.0/LICENSE.txt": ROOT / "third_party/CDLA-Permissive-2.0/LICENSE.txt",
}
ASSET_PATH = re.compile(r"/assets/[A-Za-z0-9_-][A-Za-z0-9_.-]*\Z")
CONTENT_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".webp": "image/webp",
    ".woff2": "font/woff2",
}


def content_policy() -> str:
    """UI components use inline positioning styles; scripts remain same-origin only."""
    return "; ".join([
        "default-src 'none'", "script-src 'self'",
        "style-src 'self' 'unsafe-inline'", "connect-src 'self'",
        "img-src 'self' data:", "font-src 'self' data:",
        "base-uri 'none'", "frame-ancestors 'none'", "form-action 'none'",
    ])


@dataclass(frozen=True)
class WebAsset:
    body: bytes
    content_type: str


class WebAssets:
    def __init__(self, root: str | Path = WEB_ROOT) -> None:
        self.root = Path(root).resolve()
        try:
            self.page = WebAsset((self.root / "index.html").read_bytes(), "text/html; charset=utf-8")
        except FileNotFoundError as error:
            raise FileNotFoundError("Build the frontend first: make frontend-install frontend-build") from error

    def get(self, request_path: str) -> WebAsset | None:
        path = unquote(request_path)
        if path in ("/", "/index.html"):
            return self.page
        if path in LICENSE_PATHS:
            return WebAsset(LICENSE_PATHS[path].read_bytes(), "text/plain; charset=utf-8")
        if not ASSET_PATH.fullmatch(path):
            return None
        candidate = (self.root / path.lstrip("/")).resolve()
        content_type = CONTENT_TYPES.get(candidate.suffix)
        if candidate.parent != self.root / "assets" or content_type is None or not candidate.is_file():
            return None
        return WebAsset(candidate.read_bytes(), content_type)
