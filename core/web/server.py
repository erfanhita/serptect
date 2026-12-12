"""
SerpTect — Web Server Launcher
Runs the Uvicorn ASGI server with configurable host, port, and reload options.
"""

import argparse
import os
import sys
from pathlib import Path
import uvicorn


def run_server(host: str = "0.0.0.0", port: int = 8000, reload: bool = False, lang: str | None = None):
    if lang in ("en", "fa"):
        os.environ["SERPTECT_DEFAULT_LANG"] = lang
    active_lang = os.getenv("SERPTECT_DEFAULT_LANG", "en").strip().lower()
    active_lang = "fa" if active_lang in ("fa", "fa-ir", "persian") else "en"
    direction = "RTL" if active_lang == "fa" else "LTR"
    print(f"============================================================")
    print(f"  SerpTect — Web Management Panel")
    print(f"  Listening on: http://{host}:{port}")
    print(f"  API Docs:     http://{host}:{port}/docs")
    print(f"  Default UI:   {active_lang.upper()} ({direction}) — Bilingual EN/FA")
    print(f"============================================================")
    if reload:
        # Strictly isolate reload to web/content source dirs to prevent loops from SQLite / reports
        web_dir = Path(__file__).resolve().parent
        content_dir = web_dir.parent / "content"
        reload_dirs = [str(p) for p in (web_dir, content_dir) if p.is_dir()]
        uvicorn.run(
            "core.web.app:app",
            host=host,
            port=port,
            reload=True,
            reload_dirs=reload_dirs,
            reload_excludes=["*.db*", "*.sqlite*", "*.wal", "*.shm", "data/*", "tenants/*", ".git/*"]
        )
    else:
        uvicorn.run("core.web.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start SerpTect Web UI")
    parser.add_argument("--host", default="127.0.0.1", help="Host address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port (default: 8000)")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload on code change")
    parser.add_argument("--lang", choices=["en", "fa"], default=None, help="Default UI language (en or fa; default: en)")
    args = parser.parse_args()

    run_server(host=args.host, port=args.port, reload=args.reload, lang=args.lang)

