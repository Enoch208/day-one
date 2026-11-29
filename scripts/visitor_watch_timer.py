"""Prepare expiring, signed Watch deliveries locally, or deliver them on a portless timer."""
import argparse
from datetime import datetime, timezone
import hashlib
import hmac
import json
from pathlib import Path
import sys
import time
import urllib.request
import uuid

ENDPOINT = "https://day-one-bvetf.sprites.app"
WAKE = "/api/visitor-watch/catalog/wake"
HOUR = 3600


def prepare(now, until, key):
    if not 0 < until - now <= 72 * HOUR or len(key) < 32:
        raise ValueError("Use a valid signing key and an expiry within 72 hours")
    first = (now // 180 + 1) * 180 + 180
    # A bootstrap delivery and a repeat exercise the production timer and deduplication.
    slots = {first, first + 180, until - 301}
    midnight = (now + HOUR) // 86400 * 86400 - HOUR
    slots.update(range(midnight + 180, until, 6 * HOUR))
    tickets = []
    for stamp in sorted(s for s in slots if now < s < until - 300):
        body = json.dumps({"event_id": uuid.uuid4().hex, "kind": "nightly", "timestamp": stamp},
                          sort_keys=True, separators=(",", ":"))
        payload = "\n".join((str(stamp), json.loads(body)["event_id"], "POST", WAKE, body))
        signature = hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()
        tickets.append({"body": body, "signature": signature})
    return {"until": until, "tickets": tickets}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def deliver(ticket, deadline):
    body = ticket["body"]
    event = json.loads(body)["event_id"]
    req = urllib.request.Request(ENDPOINT + WAKE, body.encode(), {
        "Content-Type": "application/json", "X-Day-One-Signature": ticket["signature"],
    })
    opener = urllib.request.build_opener(NoRedirect())
    while time.time() < deadline - 1:
        try:
            with opener.open(req, timeout=min(90, max(1, deadline-time.time()))) as response:
                receipt = json.loads(response.read(32768))
            if receipt.get("event_id") != event or not isinstance(receipt.get("checks"), list):
                raise ValueError("Invalid wake acknowledgement")
            print(f"accepted event={event} source_checks={len(receipt['checks'])}", flush=True)
            return
        except (OSError, ValueError) as error:
            print(f"delivery error={type(error).__name__}", flush=True)
            time.sleep(max(0, min(20, deadline-time.time())))
    print(f"missed event={event}", flush=True)


def run(schedule):
    for ticket in schedule["tickets"]:
        stamp = json.loads(ticket["body"])["timestamp"]
        deadline = min(schedule["until"], stamp + 270)
        if time.time() >= deadline:
            continue
        time.sleep(max(0, stamp-time.time()))
        print("timer due", datetime.fromtimestamp(stamp, timezone.utc).isoformat(), flush=True)
        deliver(ticket, deadline)
    time.sleep(max(0, schedule["until"]-time.time()))
    print("Judging window closed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prepare-until", type=int)
    group.add_argument("--deliver", type=Path)
    args = parser.parse_args()
    if args.deliver:
        run(json.loads(args.deliver.read_text()))
    else:
        print(json.dumps(prepare(int(time.time()), args.prepare_until, sys.stdin.buffer.read().strip())))
