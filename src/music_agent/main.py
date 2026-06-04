from __future__ import annotations

import argparse
import sys

import uvicorn

from music_agent.bootstrap import bootstrap_users
from music_agent.config import get_settings
from music_agent.logging_utils import configure_logging
from music_agent.services import UserAdminService
from music_agent.store import build_project_store


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Music Agent MVP")
    subparsers = parser.add_subparsers(dest="command")

    serve_parser = subparsers.add_parser("serve", help="Run the FastAPI service.")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--reload", action="store_true")

    create_user_parser = subparsers.add_parser("create-user", help="Create a user in the configured store.")
    create_user_parser.add_argument("--username", required=True)
    create_user_parser.add_argument("--password", required=True)
    create_user_parser.add_argument("--display-name", default=None)

    rotate_password_parser = subparsers.add_parser("rotate-password", help="Rotate an existing user's password.")
    rotate_password_parser.add_argument("--username", required=True)
    rotate_password_parser.add_argument("--password", required=True)

    args = parser.parse_args(argv)
    if args.command == "serve":
        configure_logging()
        uvicorn.run("music_agent.api:app", host=args.host, port=args.port, reload=args.reload)
        return

    if args.command in {"create-user", "rotate-password"}:
        settings = get_settings()
        store = build_project_store(settings)
        bootstrap_users(settings, store)
        admin = UserAdminService(store)
        if args.command == "create-user":
            user = admin.create_user(
                username=args.username,
                password=args.password,
                display_name=args.display_name,
            )
            print(f"Created user '{user.username}' ({user.user_id}).")
            return
        user = admin.rotate_password(username=args.username, password=args.password)
        print(f"Rotated password for '{user.username}'.")
        return

    if args.command is None:
        parser.print_help()
        return

    parser.print_help()
    sys.exit(1)


if __name__ == "__main__":
    main()
