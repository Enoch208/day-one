import argparse
import json
import os
import re
import subprocess

ORG = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
CONNECTION = re.compile(r"[A-Za-z0-9_-]{1,128}")
INVENTORY = "/oauth/connections?provider=ollama"


def readiness(org):
    if not ORG.fullmatch(org):
        return {"status": "ERROR", "reason": "invalid_organization"}
    try:
        result = subprocess.run(
            ["sprite", "api", "-o", org, INVENTORY, "--", "--request", "GET", "--fail", "--silent", "--max-time", "10"],
            env={**os.environ, "UPGRADE_CHECK": "false", "NO_COLOR": "1"}, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15,
        )
    except FileNotFoundError:
        return {"status": "ERROR", "reason": "cli_unavailable"}
    except subprocess.TimeoutExpired:
        return {"status": "ERROR", "reason": "cli_timeout"}
    except OSError:
        return {"status": "ERROR", "reason": "cli_failed"}
    if result.returncode:
        return {"status": "ERROR", "reason": "cli_failed"}

    try:
        rows = json.loads(result.stdout)["connections"]
        if not isinstance(rows, list):
            raise ValueError
        ids = set()
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("provider"), str):
                raise ValueError
            if row["provider"] == "ollama":
                conn_id = row.get("id")
                if not isinstance(conn_id, str) or not CONNECTION.fullmatch(conn_id):
                    raise ValueError
                ids.add(conn_id)
    except (KeyError, TypeError, ValueError, RecursionError):
        return {"status": "ERROR", "reason": "invalid_inventory"}

    count = len(ids)
    if count == 1:
        status = "CONFIGURED"
    elif count == 0:
        status = "MISSING"
    else:
        status = "AMBIGUOUS"
    return {"status": status, "ollama_connections": count}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check Ollama organization inventory without calling a model")
    parser.add_argument("--org", required=True, help="Selected Sprites organization slug")
    args = parser.parse_args(argv)
    receipt = {"scope": "organization_connector_inventory", **readiness(args.org)}
    print(json.dumps(receipt, sort_keys=True))
    if receipt["status"] == "ERROR":
        return 2
    return 0 if receipt["status"] == "CONFIGURED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
