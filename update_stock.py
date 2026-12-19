#!/usr/bin/env python3
"""Fetch shared Blox Fruits stock server-side; the API key is never written to stock.json."""
import datetime as dt
import json
import os
import pathlib
import tempfile
import urllib.error
import urllib.request

API_URL = "https://api.parse.bot/scraper/78cf8155-3819-45d0-b799-92f840a94827/get_stock"
OUTPUT = pathlib.Path("stock.json")


def unwrap(payload):
    data = payload
    for _ in range(4):
        if not isinstance(data, dict):
            break
        if any(isinstance(data.get(k), list) for k in ("normal", "normal_stock", "normalStock")):
            return data
        nested = next((data.get(k) for k in ("data", "result", "stock") if isinstance(data.get(k), dict)), None)
        if nested is None:
            break
        data = nested
    raise ValueError("API response did not contain a Normal dealer stock array")


def main():
    key = os.environ.get("STOCK_API_KEY", "").strip()
    if not key:
        raise SystemExit("Missing STOCK_API_KEY repository secret; no stock file was changed.")

    request = urllib.request.Request(
        API_URL,
        headers={"Accept": "application/json", "User-Agent": "BloxFruitHelp stock updater/1.0", "X-API-Key": key},
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Never print request headers or the secret. HTTP bodies may contain provider diagnostics.
        raise SystemExit(f"Stock provider returned HTTP {exc.code}; check the secret and API quota.") from None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Could not read stock provider response ({type(exc).__name__}).") from None

    data = unwrap(payload)
    fields = (
        "normal", "normal_stock", "normalStock", "mirage", "mirage_stock", "mirageStock",
        "previous_normal", "previousNormal", "normal_previous", "last_normal", "lastNormal",
        "normal_last", "normalLast", "previous_mirage", "previousMirage", "mirage_previous",
        "last_mirage", "lastMirage", "mirage_last", "mirageLast",
        "normal_resets_at", "normal_resets_at_epoch", "normal_next_reset", "normalNextReset",
        "mirage_resets_at", "mirage_resets_at_epoch", "mirage_next_reset", "mirageNextReset",
    )
    safe_data = {name: data[name] for name in fields if name in data}
    normal = next((safe_data.get(k) for k in ("normal", "normal_stock", "normalStock") if isinstance(safe_data.get(k), list)), None)
    mirage = next((safe_data.get(k) for k in ("mirage", "mirage_stock", "mirageStock") if isinstance(safe_data.get(k), list)), None)
    if normal is None or mirage is None:
        raise SystemExit("Stock response is missing a Normal or Mirage array; stock.json was not changed.")

    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    result = {"updated_at": now, "source": "Blox Fruits Fandom API", "data": safe_data}
    text = json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n"
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=OUTPUT.parent, delete=False) as tmp:
        tmp.write(text)
        temp_name = tmp.name
    pathlib.Path(temp_name).replace(OUTPUT)
    print(f"Updated shared stock snapshot at {now} UTC ({len(normal)} Normal, {len(mirage)} Mirage).")


if __name__ == "__main__":
    main()
