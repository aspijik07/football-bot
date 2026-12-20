#!/usr/bin/env python3
"""
Push generated matches.json from football-bot to one or multiple PHP Panels (footbot_receiver.php).
Supports multiple URLs in FOOTBOT_PANEL_URL (comma- or newline-separated), plus optional
FOOTBOT_PANEL_URLS / FOOTBOT_PANEL_URL2 / FOOTBOT_PANEL_URL_2 secrets.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MATCHES_PATH = os.path.join(BASE_DIR, "matches.json")


def collect_panel_urls() -> list[str]:
    raw_sources = [
        os.environ.get("FOOTBOT_PANEL_URL", ""),
        os.environ.get("FOOTBOT_PANEL_URL2", ""),
        os.environ.get("FOOTBOT_PANEL_URL_2", ""),
        os.environ.get("FOOTBOT_PANEL_URLS", ""),
    ]
    urls: list[str] = []
    for raw in raw_sources:
        for part in re.split(r"[,\r\n]+", raw):
            u = part.strip()
            if u and u not in urls:
                urls.append(u)
    return urls


def push_to_url(panel_url: str, sync_key: str, raw_payload: str) -> bool:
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
            print(f"[OK] {panel_url} ({resp.status}): {body}")
            return True
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else ""
        print(f"[ERR] {panel_url} HTTP {e.code}: {err_body}", file=sys.stderr)
        return False
    except Exception as exc:
        print(f"[ERR] {panel_url} failed: {exc}", file=sys.stderr)
        return False


def main() -> int:
    panel_urls = collect_panel_urls()
    sync_key = os.environ.get("FOOTBOT_SYNC_KEY", "").strip()

    if not panel_urls or not sync_key:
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
    print(f"Pushing matches.json (today={today_count}, tomorrow={tomorrow_count}) to {len(panel_urls)} panel(s)...")

    all_ok = True
    for url in panel_urls:
        if not push_to_url(url, sync_key, raw_payload):
            all_ok = False

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
