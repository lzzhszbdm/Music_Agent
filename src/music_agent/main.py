from __future__ import annotations

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Music Agent MVP")
    subparsers = parser.add_subparsers(dest="command")

    serve_parser = subparsers.add_parser("serve", help="Run the FastAPI service.")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--reload", action="store_true")

    args = parser.parse_args()
    if args.command != "serve":
        parser.print_help()
        return

    uvicorn.run("music_agent.api:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()

