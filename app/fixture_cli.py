import argparse
import json
from pathlib import Path

from app.orchestrator.fixture import GUIDES, preview, revision
from app.orchestrator.requests import RequestStore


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
                store.approve(args.key, args.guide, args.revision)
            result = store.run(args.key) if args.command == "run" else store.report(args.key)
    except ValueError as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(result, indent=2))
    if args.command == "run" and result["state"] != "PASSED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
