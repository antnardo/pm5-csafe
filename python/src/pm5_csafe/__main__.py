"""Explain a frame, or an error number.

``python -m pm5_csafe [--reply] F1 91 91 F2``
``python -m pm5_csafe --error 65-1000``, or ``--error`` alone for the whole table
"""

import argparse

from pm5_csafe.error_codes import ERRORS, explain_error
from pm5_csafe.explain import text
from pm5_csafe.frame import FrameError


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m pm5_csafe", description="Explain a CSAFE frame or an error number."
    )
    parser.add_argument("--reply", action="store_true", help="the frame comes from the PM")
    parser.add_argument(
        "--error", nargs="*", metavar="NUMBER", help="explain errors, such as 65 or 65-1000; alone, list them"
    )
    parser.add_argument("bytes", nargs="*", help="the frame, in hexadecimal")
    arguments = parser.parse_args()
    if (arguments.error is None) == (not arguments.bytes):
        parser.error("give a frame, or --error")
    try:
        if arguments.error is not None:
            for number in arguments.error or map(str, ERRORS):
                print(explain_error(number))
            return
        print(text(bytes.fromhex("".join(arguments.bytes)), arguments.reply))
    except FrameError as error:
        raise SystemExit(f"not a valid frame: {error}") from error
    except ValueError as error:
        raise SystemExit(f"cannot read this: {error}") from error


if __name__ == "__main__":
    main()
