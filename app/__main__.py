"""Price Hunter command-line entry point."""

import argparse
from importlib.metadata import version
from pathlib import Path

from app.settings import SettingsError, load_settings


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="price-hunter",
        description="Price Hunter application bootstrap",
    )
    parser.add_argument("--version", action="version", version=version("price-hunter"))
    parser.add_argument(
        "--check-config", action="store_true", help="validate settings and exit"
    )
    parser.add_argument(
        "--env-file", type=Path, help="load this dotenv file for --check-config"
    )
    args = parser.parse_args()
    if args.check_config:
        try:
            load_settings(env_file=args.env_file)
        except SettingsError as error:
            parser.error(str(error))
        print("Configuration is valid.")
        return
    if args.env_file is not None:
        parser.error("--env-file requires --check-config")
    parser.print_help()


if __name__ == "__main__":
    main()
