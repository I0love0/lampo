"""Launcher della GUI web: avvia uvicorn su loopback e apre il browser."""

from __future__ import annotations

import argparse
import webbrowser

from lampo.web.app import create_app


def _parse(argv=None):
    p = argparse.ArgumentParser(prog="lampo-web", description="GUI web locale di lampo")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8900)
    p.add_argument("--no-open", action="store_true", help="non aprire il browser")
    return p.parse_args(argv)


def main(argv=None) -> int:
    ns = _parse(argv)
    app = create_app()
    url = f"http://{ns.host}:{ns.port}"
    print(f"lampo web su {url}  (Ctrl-C per fermare)")
    if not ns.no_open:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    import uvicorn

    uvicorn.run(app, host=ns.host, port=ns.port, workers=1, log_level="warning")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
