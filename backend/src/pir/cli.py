import argparse

import uvicorn

from pir.core.settings import Settings
from pir.main import create_app
from pir.runtime import upgrade_database


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pir")
    commands = parser.add_subparsers(dest="command", required=True)

    migrate = commands.add_parser("migrate")
    migrate.add_argument("--database-url", default=Settings(_env_file=None).database_url)

    serve = commands.add_parser("serve")
    serve.add_argument("--database-url", default=Settings(_env_file=None).database_url)
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", default=8765, type=int)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "migrate":
        upgrade_database(args.database_url)
        return

    settings = Settings(
        app_host=args.host,
        app_port=args.port,
        database_url=args.database_url,
        _env_file=None,
    )
    uvicorn.run(create_app(settings), host=settings.app_host, port=settings.app_port)
