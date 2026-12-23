#!/usr/bin/env python3
"""Read the public stock page's rendered data and publish a static JSON snapshot."""
import datetime as dt
import json
import pathlib
import re
import tempfile
from urllib.parse import urljoin

STOCK_PAGE = "https://bloxfruitsvalues.com/stock"
OUTPUT = pathlib.Path("stock.json")
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _flight_payloads(html: str) -> str:
    """Reassemble the public Next.js flight strings embedded in the HTML page."""
    chunks = []
    for match in re.finditer(r"self\.__next_f\.push\((.*?)\)</script>", html, re.DOTALL):
        try:
            value = json.loads(match.group(1))
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(value, list) and len(value) > 1 and isinstance(value[1], str):
            chunks.append(value[1])
    return "".join(chunks)


def object_with_id_in_text(text: str, dealer_id: str, decoder):
    token = re.compile(r'"id"\s*:\s*"' + re.escape(dealer_id) + r'"')
    for match in token.finditer(text):
        start = text.rfind("{", 0, match.start())
        while start >= 0:
            try:
                value, _ = decoder.raw_decode(text[start:])
            except json.JSONDecodeError:
                value = None
            if isinstance(value, dict) and value.get("id") == dealer_id:
                return value
            start = text.rfind("{", 0, start)
    return None


def _dealer_sides_in_text(text: str, decoder):
    sides = {}
    for match in re.finditer(r'"current"\s*:\s*\{', text):
        start = text.rfind("{", 0, match.start())
        if start < 0:
            continue
        try:
            value, _ = decoder.raw_decode(text[start:])
        except json.JSONDecodeError:
            continue
        if not isinstance(value, dict) or not isinstance(_dealer_items(value), list):
            continue
        minutes = value.get("everyMinutes")
        label = str(value.get("id", "") or value.get("name", "")).lower()
        if minutes == 240 or "normal" in label:
            sides["normal"] = value
        elif minutes == 120 or "mirage" in label:
            sides["mirage"] = value
    return sides


def _snapshot_from_html(html: str):
    flight = _flight_payloads(html)
    decoder = json.JSONDecoder()



    # Older page revisions used initialSnapshot with normal/mirage.fruits.
    marker = '"initialSnapshot"'
    pos = flight.find(marker)
    while pos >= 0:
        start = flight.find("{", pos + len(marker))
        if start >= 0:
            try:
                candidate, _ = decoder.raw_decode(flight[start:])
                normal, mirage = candidate.get("normal"), candidate.get("mirage")
                if (isinstance(normal, dict) and isinstance(normal.get("fruits"), list)
                        and isinstance(mirage, dict) and isinstance(mirage.get("fruits"), list)):
                    return candidate
            except (json.JSONDecodeError, AttributeError, TypeError):
                pass
        pos = flight.find(marker, pos + len(marker))

    # Current public page serializes the two dealer snapshots as objects keyed by id.
    # Some page chunks carry a second JSON string layer, so progressively decode escaped quotes.
    layer = flight
    for _ in range(12):
        normal = (object_with_id_in_text(layer, "normal-dealer", decoder)
                  or object_with_id_in_text(layer, "blox-fruit-dealer", decoder))
        mirage = object_with_id_in_text(layer, "mirage-dealer", decoder)
        sides = _dealer_sides_in_text(layer, decoder)
        normal = normal or sides.get("normal")
        mirage = mirage or sides.get("mirage")
        if normal and mirage and _dealer_items(normal) and _dealer_items(mirage):
            return {"normal": normal, "mirage": mirage, "stale": bool(normal.get("stale") or mirage.get("stale"))}
        next_layer = layer.replace(r'\"', '"')
        if next_layer == layer:
            break
        layer = next_layer
    return None

def _dealer_items(side):
    """Return inventory from either observed dealer response layout."""
    fruits = side.get("items")
    if not isinstance(fruits, list):
        fruits = side.get("current", {}).get("items")
    return fruits if isinstance(fruits, list) else []


def _fruit_rows(side):
    rows = []
    fruits = side.get("fruits")
    if not isinstance(fruits, list):
        fruits = _dealer_items(side)
    for fruit in fruits:
        if not isinstance(fruit, dict) or not fruit.get("name"):
            continue
        image = fruit.get("image") or fruit.get("imageUrl")
        price = fruit.get("beliPrice")
        if price is None and isinstance(fruit.get("price"), dict):
            price = fruit["price"].get("amount")
        rows.append({
            "name": str(fruit["name"]),
            "image": urljoin(STOCK_PAGE, str(image)) if image else "",
            "price_beli": price,
            "price_robux": fruit.get("robuxPrice"),
            "rarity": fruit.get("rarity"),
        })
    return rows


def fetch_stock():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SystemExit("Playwright is missing; install it in the stock workflow.") from None

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(locale="en-US", user_agent=USER_AGENT)
        try:
            page.goto(STOCK_PAGE, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)
            title = page.title()
            html = page.content()
        except Exception as exc:
            raise SystemExit(
                f"Could not load the public stock page ({type(exc).__name__}); retaining the published unavailable status."
            ) from None
        finally:
            browser.close()

    snapshot = _snapshot_from_html(html)
    if not snapshot:
        plain_title = re.sub(r"\s+", " ", title).strip()[:100]
        flight = _flight_payloads(html)
        markers = ("initialSnapshot", "normal-dealer", "mirage-dealer", "Normal Stock", "everyMinutes", "current", "__next_f")
        diagnostic = {
            "title": plain_title,
            "html_bytes": len(html),
            "flight_chars": len(flight),
            "marker_positions": {m: flight.find(m) for m in markers},
            "contexts": {m: flight[max(0, flight.find(m) - 100):flight.find(m) + 1000] for m in ("normal-dealer", "mirage-dealer", "Normal Stock", "everyMinutes") if flight.find(m) >= 0},
            "script_pushes": len(re.findall(r"self\.__next_f\.push\(", html)),
        }
        raise SystemExit(
            "Could not find the live stock snapshot in the public page; "
            f"page diagnostics={json.dumps(diagnostic, ensure_ascii=False)}."
        )
    data = {
        "normal": _fruit_rows(snapshot["normal"]),
        "previous_normal": [],
        "mirage": _fruit_rows(snapshot["mirage"]),
        "previous_mirage": [],
        "normal_resets_at": (snapshot["normal"].get("window", {}).get("resetsAt")
                             or snapshot["normal"].get("current", {}).get("endsAt")
                             or snapshot["normal"].get("next", {}).get("at")),
        "mirage_resets_at": (snapshot["mirage"].get("window", {}).get("resetsAt")
                             or snapshot["mirage"].get("current", {}).get("endsAt")
                             or snapshot["mirage"].get("next", {}).get("at")),
        "source_stale": bool(snapshot.get("stale", False)),
    }
    if not data["normal"] or not data["mirage"]:
        raise SystemExit(
            "The public stock page returned an empty Normal or Mirage inventory; "
            "keeping the current unavailable status rather than publishing empty stock."
        )
    return data


def main():
    stocks = fetch_stock()
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    snapshot = {
        "updated_at": now.isoformat().replace("+00:00", "Z"),
        "source": STOCK_PAGE,
        "data": stocks,
    }
    # Keep the published snapshot stable between rotations; that lets the Actions
    # workflow push only when the actual inventory changes, not once every hour.
    try:
        previous = json.loads(OUTPUT.read_text(encoding="utf-8"))
        if previous.get("data") == stocks and previous.get("updated_at"):
            snapshot["updated_at"] = previous["updated_at"]
    except (OSError, json.JSONDecodeError, AttributeError):
        pass
    text = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")) + "\n"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=OUTPUT.parent, delete=False) as tmp:
        tmp.write(text)
        temp_name = tmp.name
    pathlib.Path(temp_name).replace(OUTPUT)
    print(
        "Public stock snapshot updated: "
        f"{len(stocks['normal'])} Normal, {len(stocks['mirage'])} Mirage."
    )


if __name__ == "__main__":
    main()
