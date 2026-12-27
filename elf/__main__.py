"""python -m elf serve|rounds demo|desk [--port N]"""

import argparse
import logging

from . import config
from .rounds import WOKEN, make_rounds
from .store import Store


def main() -> int:
    parser = argparse.ArgumentParser(prog="elf")
    parser.add_argument("task", choices=["serve", "rounds"])
    parser.add_argument("mode", choices=[config.DEMO, config.DESK])
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--woken-by", choices=list(WOKEN), help="for the diary")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    # Their request lines carry connector IDs and drown out the elf's own.
    for noisy in ("httpx", "httpx2", "google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    settings = config.load(args.mode)
    store = Store(settings.db_path)
    if args.task == "rounds":
        return 0 if make_rounds(settings, store, woken_by=args.woken_by) else 1

    from .web import serve

    serve(settings, store, args.port)
    return 0


raise SystemExit(main())
