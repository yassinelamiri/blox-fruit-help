#!/usr/bin/env python3
"""Read the public Blox Fruits Wiki Stock page and publish a small JSON snapshot."""
import datetime as dt
import json
import pathlib
import tempfile

STOCK_PAGE = "https://blox-fruits.fandom.com/wiki/Stock"
OUTPUT = pathlib.Path("stock.json")


EXTRACT_JS = r"""() => {
  const clean = (el) => (el?.innerText || el?.textContent || '').replace(/\s+/g, ' ').trim();
  const all = [...document.querySelectorAll('h1,h2,h3,h4,h5,div,span,p,strong,b')];
  const byText = (predicate) => all.filter(el => predicate(clean(el)));
  const leafMarkers = (matches) => matches.filter(el => !matches.some(other => other !== el && el.contains(other)));
  const normal = leafMarkers(byText(t => /^Normal Dealer\b/i.test(t) && t.length < 80))
    .sort((a,b) => clean(a).length - clean(b).length)[0];
  const mirage = leafMarkers(byText(t => /^Mirage Dealer\b/i.test(t) && t.length < 80))
    .sort((a,b) => clean(a).length - clean(b).length)[0];
  const lastStocks = leafMarkers(byText(t => /^Last Stock$/i.test(t)));
  const listHeading = leafMarkers(byText(t => /^List of Blox Fruits$/i.test(t)))
    .sort((a,b) => clean(a).length - clean(b).length)[0];
  if (!normal || !mirage || lastStocks.length < 2 || !listHeading) {
    return {error: 'Could not locate the four stock sections in the Wiki page', title: document.title,
      headings: all.map(clean).filter(t => /normal|mirage|last stock|list of blox fruits/i.test(t)).slice(0, 20),
      normal: Boolean(normal), mirage: Boolean(mirage), lastStockCount: lastStocks.length, listHeading: Boolean(listHeading)};
  }
  const fruitLinks = [...document.querySelectorAll('a[href*="/wiki/"]')].filter(a => {
    const images = [...a.querySelectorAll('img')];
    return images.some(img => /static\.wikia\.nocookie\.net\/roblox-blox-piece\/images\//i.test(img.src));
  }).map(a => {
    const u = new URL(a.href);
    let name = decodeURIComponent(u.pathname.split('/').pop() || '').replace(/_/g, ' ').trim();
    name = name.replace(/\s+Fruit$/i, '');
    if (!name || /^(Stock|Blox Fruits|Blox Fruit Dealer|Advanced Blox Fruit Dealer)$/i.test(name)) return null;
    const imgs = [...a.querySelectorAll('img')];
    const image = imgs.find(img => /_Fruit\.png(?:$|\?)/i.test(img.src)) ||
      imgs.find(img => !/MoneyIcon|RobuxIcon/i.test(img.src));
    if (!image) return null;
    const nums = (a.innerText || a.textContent || '').match(/\d[\d,]*/g) || [];
    const beli = nums.length ? Number(nums[nums.length - 1].replace(/,/g, '')) : null;
    return {node: a, item: {name, image: image.src, price_beli: Number.isFinite(beli) ? beli : null}};
  }).filter(Boolean);

  const events = [
    {node: normal, marker: 'normal'},
    ...lastStocks.map(node => ({node, marker: 'last'})),
    {node: mirage, marker: 'mirage'},
    {node: listHeading, marker: 'end'},
    ...fruitLinks.map(({node, item}) => ({node, marker: 'fruit', item}))
  ];
  events.sort((a,b) => {
    if (a.node === b.node) return 0;
    const p = a.node.compareDocumentPosition(b.node);
    return p & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1;
  });
  const out = {normal: [], previous_normal: [], mirage: [], previous_mirage: []};
  let section = null, lastCount = 0;
  for (const e of events) {
    if (e.marker === 'end') break;
    if (e.marker === 'normal') { section = 'normal'; continue; }
    if (e.marker === 'mirage') { section = 'mirage'; continue; }
    if (e.marker === 'last') {
      if (section === 'normal') section = 'previous_normal';
      else if (section === 'mirage') section = 'previous_mirage';
      lastCount++;
      continue;
    }
    if (e.marker === 'fruit' && section && out[section]) out[section].push(e.item);
  }
  if (!out.normal.length || !out.mirage.length || lastCount < 2) {
    return {error: 'Wiki page loaded, but stock cards were not found in all sections', title: document.title,
      found: Object.fromEntries(Object.entries(out).map(([k,v]) => [k,v.length]))};
  }
  return out;
}"""


def next_reset(hours: int, now: dt.datetime) -> str:
    period = hours * 3600
    epoch = int(now.timestamp())
    return dt.datetime.fromtimestamp((epoch // period + 1) * period, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def fetch_stock():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SystemExit("Playwright is missing; install it in the stock workflow.") from None
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(locale="en-US", user_agent=(
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ))
        try:
            page.goto(STOCK_PAGE, wait_until="domcontentloaded", timeout=60000)
            # Do not wait on fragile label selectors: evaluate the rendered DOM and report
            # the markers actually present if the Wiki changes its headings or blocks access.
            page.wait_for_timeout(4000)
            result = page.evaluate(EXTRACT_JS)
        except Exception as exc:
            raise SystemExit(f"Could not read the public Wiki Stock page ({type(exc).__name__}); keeping the previous snapshot.") from None
        finally:
            browser.close()
    if not isinstance(result, dict) or result.get("error"):
        detail = result.get("error", "unknown page structure") if isinstance(result, dict) else "invalid response"
        if isinstance(result, dict):
            diagnostic = {k: result[k] for k in ("title", "headings", "normal", "mirage", "lastStockCount", "listHeading", "found") if k in result}
            if diagnostic:
                detail += " · page markers=" + json.dumps(diagnostic, ensure_ascii=False)
        raise SystemExit(f"Wiki stock extraction failed: {detail}; keeping the previous snapshot.")
    return result


def main():
    stocks = fetch_stock()
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    snapshot = {
        "updated_at": now.isoformat().replace("+00:00", "Z"),
        "source": STOCK_PAGE,
        "data": {
            **stocks,
            "normal_resets_at": next_reset(4, now),
            "mirage_resets_at": next_reset(1, now),
        },
    }
    text = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")) + "\n"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=OUTPUT.parent, delete=False) as tmp:
        tmp.write(text)
        temp_name = tmp.name
    pathlib.Path(temp_name).replace(OUTPUT)
    print("Public Wiki stock snapshot updated: "
          f"{len(stocks['normal'])} Normal, {len(stocks['previous_normal'])} previous Normal, "
          f"{len(stocks['mirage'])} Mirage, {len(stocks['previous_mirage'])} previous Mirage.")


if __name__ == "__main__":
    main()
