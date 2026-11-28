import argparse
import json
import os
import time
import uuid

import httpx

from app.watch import Wake, WatchUnavailable, signature_for


def mentor_origin():
    origin = httpx.URL(os.environ.get("DAY_ONE_ORIGIN", "http://127.0.0.1:8000"))
    local_http = origin.scheme == "http" and origin.host in {"127.0.0.1", "localhost", "::1"}
    if not origin.host or not (origin.scheme == "https" or local_http):
        raise ValueError("Configure an HTTPS Mentor origin or a loopback HTTP origin")
    if origin.userinfo or origin.raw_path != b"/" or origin.fragment:
        raise ValueError("The Mentor origin must contain only its scheme, host and optional port")
    return origin


def send(client, watch_id, kind, *, url_watch=False):
    if url_watch and kind != "source_change":
        raise ValueError("URL Watch supports source_change wakes")
    collection = "url-watch" if url_watch else "watch"
    body = Wake(event_id=uuid.uuid4().hex, kind=kind, timestamp=int(time.time()))
    signature = signature_for(watch_id, body, collection)
    response = client.post(f"/api/{collection}/{watch_id}/wake", json=body.model_dump(),
                           headers={"X-Day-One-Signature": signature})
    response.raise_for_status()
    receipt = response.json()
    if not isinstance(receipt, dict) or (receipt.get("watch_id"), receipt.get("kind"), receipt.get("event_id")) != (
        watch_id, kind, body.event_id,
    ):
        raise ValueError("The Mentor returned a receipt for a different wake")
    return receipt


def main():
    parser = argparse.ArgumentParser(description="Send one signed wake to an enrolled Mentor Watch")
    parser.add_argument("watch_id", type=uuid.UUID)
    parser.add_argument("kind", choices=("nightly", "source_change"))
    parser.add_argument("--url-watch", action="store_true", help="Refresh an enrolled documentation URL")
    args = parser.parse_args()
    try:
        with httpx.Client(base_url=mentor_origin(), trust_env=False, follow_redirects=False, timeout=30 if args.url_watch else 10) as client:
            receipt = send(client, str(args.watch_id), args.kind, url_watch=args.url_watch)
    except (WatchUnavailable, ValueError, httpx.HTTPError, httpx.InvalidURL) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
