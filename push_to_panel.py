#!/usr/bin/env python3
"""
Push generated matches.json from football-bot to MAIN PHP Panel (footbot_receiver.php).
Runs as a non-blocking step in GitHub Actions after gh-pages deploy so banners are live.
Does not touch or alter any existing football-bot dashboard or Banner Studio behavior.
"""

import json
import os
import sys
import urllib.error
import urllib.request


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MATCHES_PATH = os.path.join(BASE_DIR, "matches.json")


def main() -> int:
    panel_url = os.environ.get("FOOTBOT_PANEL_URL", "").strip()
    sync_key = os.environ.get("FOOTBOT_SYNC_KEY", "").strip()

    if not panel_url or not sync_key:
        print(
            "INFO: FOOTBOT_PANEL_URL or FOOTBOT_SYNC_KEY secret not configured; skipping panel push.",
            file=sys.stderr,
        )
        return 0

    if not os.path.exists(MATCHES_PATH):
        print(f"ERROR: matches.json not found at {MATCHES_PATH}", file=sys.stderr)
        return 1

    with open(MATCHES_PATH, "r", encoding="utf-8") as f:
        raw_payload = f.read()

    # Validate JSON before pushing
    parsed = json.loads(raw_payload)
    today_count = len(parsed.get("today") or [])
    tomorrow_count = len(parsed.get("tomorrow") or [])
    print(f"Pushing matches.json (today={today_count}, tomorrow={tomorrow_count}) to {panel_url}...")

    req = urllib.request.Request(
        panel_url,
        data=raw_payload.encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "X-Footbot-Key": sync_key,
            "User-Agent": "FootBot-Sync/1.0",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            print(f"Panel response ({resp.status}): {body}")
            return 0
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else ""
        print(f"HTTP Error {e.code}: {err_body}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Request failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
