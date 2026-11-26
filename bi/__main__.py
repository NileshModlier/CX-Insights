"""Serve the CX Insights dashboards."""

from __future__ import annotations

import argparse

from bi.server import create_server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Open the CX Insights dashboards.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    server = create_server(args.port)
    print(f"CX Insights dashboards at http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
        server.engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
