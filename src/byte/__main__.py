"""Run BYTE from the command line."""

from argparse import ArgumentParser


def main() -> int:
    parser = ArgumentParser(
        prog="byte",
        description="Check that the BYTE command-line interface starts.",
        allow_abbrev=False,
    )
    parser.parse_args()
    print("BYTE CLI started.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
