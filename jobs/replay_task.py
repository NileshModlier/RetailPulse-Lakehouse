"""Replay task for retailpulse_refresh.

Reads the orders CSV from the olist_orders volume and replaces JSON batches
in the order_events volume. This file does not start a pipeline.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from retailpulse.replay_events import clear_event_batches, replay_file


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Replay olist orders into the events volume.")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--batch-size", type=int, default=1000)
    args = parser.parse_args(argv)
    if not args.input.is_file():
        print(f"Orders file not found: {args.input}", file=sys.stderr)
        return 1
    removed = clear_event_batches(args.output)
    written = replay_file(args.input, args.output, args.batch_size)
    print(
        f"Removed {removed} previous batch file(s). "
        f"Wrote {len(written)} batch file(s) to {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
