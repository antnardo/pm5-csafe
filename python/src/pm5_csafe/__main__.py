"""``python -m pm5_csafe [--reply] F1 91 91 F2``: explain a frame."""

import argparse

from pm5_csafe.explain import text
from pm5_csafe.frame import FrameError


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pm5_csafe", description="Explain a CSAFE frame.")
    parser.add_argument("--reply", action="store_true", help="the frame comes from the PM")
    parser.add_argument("bytes", nargs="+", help="the frame, in hexadecimal")
    arguments = parser.parse_args()
    try:
        print(text(bytes.fromhex("".join(arguments.bytes)), arguments.reply))
    except FrameError as error:
        raise SystemExit(f"not a valid frame: {error}") from error
    except ValueError as error:
        raise SystemExit(f"cannot read this: {error}") from error


if __name__ == "__main__":
    main()
