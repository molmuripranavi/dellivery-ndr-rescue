"""Static files whose address changes with their content.

With one fixed address, a browser could pair a new page with a style.css it saved before the
last deploy, which breaks the whole layout.
"""

import mimetypes
from hashlib import sha256
from urllib.parse import parse_qs

from fastapi import Response
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

from app.web import WEB_FOLDER

FOLDER = WEB_FOLDER / "static"
VERSIONS = {f.name: sha256(f.read_bytes()).hexdigest()[:12] for f in FOLDER.iterdir()}
mimetypes.add_type("font/woff2", ".woff2")  # missing from the small production image


def static(name: str) -> str:
    return f"/static/{name}?v={VERSIONS[name]}"


class Assets(StaticFiles):
    """Tell browsers how long to keep each file."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        asked = parse_qs(scope["query_string"].decode("latin-1")).get("v", [""])[0]
        if asked and asked == VERSIONS.get(path):
            keep = "public, max-age=31536000, immutable"
        elif path.endswith(".woff2"):  # style.css names the font without a version
            keep = "public, max-age=604800"
        else:  # also a version this copy does not have, as can happen during a deploy
            keep = "no-cache"
        response.headers["Cache-Control"] = keep
        return response
