#!/usr/bin/env python3
"""Keep a valid stock.json for Pages; preserve the last real stock on scrape failures."""
import datetime as dt
import json
import pathlib

STOCK_FILE = pathlib.Path("stock.json")
LOG_FILE = pathlib.Path("stock-fetch.log")
SOURCE = "https://bloxfruitsvalues.com/stock"


def main():
    try:
        current = json.loads(STOCK_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        current = {}
    data = current.get("data") if isinstance(current, dict) else None
    if (isinstance(data, dict) and not data.get("unavailable")
            and data.get("normal") and data.get("mirage")):
        print("Keeping the last valid public stock snapshot.")
        return

    try:
        lines = LOG_FILE.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        reason = lines[-1][-3000:] if lines else "Wiki scrape produced no stock JSON."
    except OSError:
        reason = "Wiki scrape produced no stock JSON."
    timestamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    if data and data.get("unavailable_reason") == reason:
        timestamp = current.get("updated_at", timestamp)
    snapshot = {
        "updated_at": timestamp,
        "source": SOURCE,
        "data": {
            "unavailable": True,
            "unavailable_reason": reason,
            "normal": [],
            "previous_normal": [],
            "mirage": [],
            "previous_mirage": [],
        },
    }
    STOCK_FILE.write_text(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print("No fresh stock could be read; wrote an honest unavailable status.")


if __name__ == "__main__":
    main()
