"""Run a private catalogue on the loopback interface."""

import argparse
import webbrowser
from contextlib import closing
from pathlib import Path
from threading import Timer

from pub_analyzer import catalogue
from pub_analyzer.web import create_app, demo


def main() -> None:
    from waitress import serve

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", type=Path, default=Path.home() / ".pub-analyzer" / "catalogue.sqlite3"
    )
    parser.add_argument(
        "--demo", action="store_true", help="Add the two fictional example collections"
    )
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    args.db.parent.mkdir(exist_ok=True, parents=True)
    app = create_app(args.db)
    suffix = ""
    if args.demo:
        with closing(catalogue.connect(args.db)) as db:
            suffix = f"/reviews/{demo(db)}"
    url = f"http://127.0.0.1:{args.port}{suffix}"
    print(url, flush=True)
    if not args.no_browser:
        Timer(0.7, webbrowser.open, args=[url]).start()
    serve(app, host="127.0.0.1", port=args.port, threads=6, expose_tracebacks=False)


if __name__ == "__main__":
    main()
