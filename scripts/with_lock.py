"""Run a command while holding one of the advisory locks.

    uv run with-lock normalize -- bash some-script.sh

The lock is held until the command ends, and the exit code is the command's. When another
process holds it, nothing is run and the exit code is 1.
"""

import argparse
import subprocess
import sys
from collections.abc import Sequence

from bootstrap import bootstrap
from postgres import get_engine
from postgres.lock import (
    ELECTIONS,
    GEOCODE,
    MEETINGS,
    NORMALIZE,
    POLICE_LOG_PARSE,
    advisory_lock,
)

# A typo would otherwise take a lock of its own, which no job waits for.
LOCKS = (ELECTIONS, GEOCODE, MEETINGS, NORMALIZE, POLICE_LOG_PARSE)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="with-lock",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("lock", choices=LOCKS)
    parser.add_argument("command", nargs="+", help="the command, after --")
    args = parser.parse_args(argv)
    bootstrap("with_lock")

    with advisory_lock(get_engine(), args.lock) as acquired:
        if not acquired:
            print(
                f"with-lock: another run holds the {args.lock} lock. "
                "Try again when it finishes.",
                file=sys.stderr,
            )
            return 1
        return subprocess.run(args.command, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
