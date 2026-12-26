"""Allow running the GUI with `python -m ac3_engine.gui`."""
from __future__ import annotations

import argparse

from .server import launch


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch MMI AC3 v1.2 Web GUI")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8033, help="Bind port (default: 8033, 0 = auto)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser tab")
    args = parser.parse_args()
    launch(host=args.host, port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
