"""Price Hunter command-line entry point."""

import argparse
from importlib.metadata import version


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="price-hunter",
        description="Price Hunter application bootstrap",
    )
    parser.add_argument("--version", action="version", version=version("price-hunter"))
    parser.parse_args()
    parser.print_help()


if __name__ == "__main__":
    main()
