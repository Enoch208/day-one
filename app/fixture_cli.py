import argparse
import json
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.orchestrator import rookies
from app.orchestrator.fixture import GUIDES, preview, revision
from app.orchestrator.requests import PRIORITIES, RequestStore


def main():
    parser = argparse.ArgumentParser(description="Run an owned Day One fixture locally")
    parser.add_argument("--db", type=Path, default=Path("private/fixture.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("preview")
    inspect.add_argument("guide", choices=GUIDES)
    approve = commands.add_parser("approve")
    approve.add_argument("guide", choices=GUIDES)
    approve.add_argument("revision")
    approve.add_argument("key")
    approve.add_argument("--priority", choices=PRIORITIES, default="owner")
    work = commands.add_parser("work", help="Process the next eligible local request")
    work.add_argument("--worker", choices=(rookies.PRIMARY, rookies.SECONDARY), default=rookies.PRIMARY)
    capacity = commands.add_parser("enable-second", help="Register owner-approved capacity in the local queue")
    capacity.add_argument("--approve-paid-capacity", action="store_true", required=True)
    capacity.add_argument("--monthly-cap-usd", required=True)
    capacity.add_argument("--g2-receipt", type=Path, required=True)
    capacity.add_argument("--g3-receipt", type=Path, required=True)
    for name in ("run", "show"):
        commands.add_parser(name).add_argument("key")
    args = parser.parse_args()
    try:
        if args.command == "preview":
            plan = preview(args.guide)
            result = {"revision": revision(plan), "plan": plan}
        else:
            store = RequestStore(args.db)
            if args.command == "approve":
                store.approve(args.key, args.guide, args.revision, args.priority)
                result = store.report(args.key)
            elif args.command == "enable-second":
                with closing(store.connect()) as db:
                    rookies.authorize_secondary(db, Decimal(args.monthly_cap_usd), args.g2_receipt, args.g3_receipt)
                result = {"worker": rookies.SECONDARY, "state": "ENABLED"}
            elif args.command == "work":
                result = store.run_next(args.worker) or {"state": "IDLE"}
            elif args.command == "run":
                result = store.run(args.key)
            else:
                result = store.report(args.key)
    except (ValueError, OSError, InvalidOperation) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(result, indent=2))
    if args.command == "run" and result["state"] != "PASSED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
