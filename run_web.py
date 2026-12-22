#!/usr/bin/env python
"""
SerpTect — Web Management UI Entry Point
Usage:
    python run_web.py
    python run_web.py --port 8080 --host 0.0.0.0
"""

import os
import sys
from pathlib import Path

# Ensure engine root is in sys.path
ENGINE_ROOT = Path(__file__).resolve().parent
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))
os.environ.setdefault("SERPTECT_HOME", str(Path.cwd().resolve()))

from core.web.server import run_server

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Launch SerpTect Web Management UI")
    parser.add_argument("--host", default="127.0.0.1", help="Bind IP address (default: 127.0.0.1; use 0.0.0.0 only behind auth/proxy)")
    parser.add_argument("--port", type=int, default=8000, help="Port (default: 8000)")
    parser.add_argument("--reload", action="store_true", help="Auto-reload mode")
    parser.add_argument("--lang", choices=["en", "fa"], default=None, help="Default UI language (en or fa; default: en)")
    args = parser.parse_args()

    run_server(host=args.host, port=args.port, reload=args.reload, lang=args.lang)

