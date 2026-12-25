"""Vercel serves this file at /api/plan and Django handles the request."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from config.wsgi import application  # noqa: E402


def app(environ, start_response):
    # Set here so routing does not depend on how the host passes the path.
    environ["SCRIPT_NAME"], environ["PATH_INFO"] = "", "/api/plan"
    return application(environ, start_response)
