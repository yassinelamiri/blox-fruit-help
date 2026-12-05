#!/usr/bin/env python3
"""
Met a jour values.json avec les values et la demande de bloxfruitsvalues.com.
Lance automatiquement par GitHub Actions (voir update-values.yml), toutes les 6 h.
Le site Blox Fruit Help lit values.json et remplace ses values integrees.
Sans dependance : uniquement la bibliotheque standard de Python.
"""
import json, os, re, sys, urllib.request, datetime
from html.parser import HTMLParser

BASE = "https://bloxfruitsvalues.com/value-list/"
PAGES = {"f": "fruits", "l": "limiteds", "g": "gamepasses"}
HEAD = {"User-Agent": "BloxFruitHelp/1.0 (site de fan, mise a jour auto toutes les 6 h)"}
OUT = "values.json"
MAXPAGES = 6
TRENDS = {"stable", "overpaid", "underpaid", "fluctuating", "unstable", "high", "low",
          "rising", "dropping", "very hot", "hot", "unknown"}
STOP = TRENDS | {"regular", "permanent", "perm", "physical", "normal", "value", "demand"}
MULT = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}

def parse_val(s):
    m = re.fullmatch(r"\s*([\d.,]+)\s*([KMBT]?)\s*", str(s), re.I)
    if not m:
        return None
    try:
        return int(round(float(m.group(1).replace(",", "")) * MULT.get(m.group(2).upper(), 1)))
    except ValueError:
        return None

class Tok(HTMLParser):
    def __init__(self):
        super().__init__()
        self.t, self.skip = [], 0
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1
    def handle_data(self, d):
        d = d.strip()
        if d and not self.skip:
            self.t.append(d)

def ok_name(n):
    return n and 2 <= len(n) <= 40 and not re.fullmatch(r"[\d.,\s%$]+[KMBT]?", n, re.I) and n.lower() not in STOP

def from_text(html):
    p = Tok(); p.feed(html); t = p.t; out = {}
    for i, tok in enumerate(t):
        m = re.fullmatch(r"Value\s*([\d.,]+\s*[KMBT]?)", tok, re.I)
        j = i + 1
        if not m and tok.lower() == "value" and i + 1 < len(t):
            m = re.fullmatch(r"([\d.,]+\s*[KMBT]?)", t[i + 1], re.I); j = i + 2
        if not m:
            continue
        v = parse_val(m.group(1))
        d = None
        if j < len(t):
            dm = re.fullmatch(r"Demand\s*(\d+)", t[j], re.I)
            if dm:
                d = int(dm.group(1))
            elif t[j].lower() == "demand" and j + 1 < len(t) and t[j + 1].isdigit():
                d = int(t[j + 1])
        k = i - 1
        while k >= 0 and not ok_name(t[k]) and i - k < 6:
            k -= 1
        if k < 0 or not ok_name(t[k]) or v is None:
            continue
        name = t[k]
        tr = None
        for q in range(max(0, k - 3), k):
            if t[q].lower() in TRENDS:
                tr = t[q].capitalize()
        out.setdefault(name, {"v": v, "d": d, "t": tr})
    return out

def walk(o, acc):
    if isinstance(o, dict):
        nm = o.get("name") or o.get("title")
        vv = next((o[k] for k in ("value", "currentValue", "current_value", "price") if k in o), None)
        if isinstance(nm, str) and vv is not None:
            v = vv if isinstance(vv, (int, float)) else parse_val(vv)
            dm = o.get("demand")
            d = int(dm) if isinstance(dm, (int, float)) or (isinstance(dm, str) and dm.isdigit()) else None
            tr = o.get("trend") or o.get("status") or o.get("stability")
            if v is not None and ok_name(nm):
                acc.setdefault(nm, {"v": int(v), "d": d, "t": tr.capitalize() if isinstance(tr, str) else None})
        for x in o.values():
            walk(x, acc)
    elif isinstance(o, list):
        for x in o:
            walk(x, acc)

def from_json(html):
    acc = {}
    m = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if m:
        try:
            walk(json.loads(m.group(1)), acc)
        except Exception:
            pass
    return acc

def from_raw(html):
    """Cherche des objets JSON meme caches dans le code de la page (Next.js, etc.)."""
    s = html.replace('\\"', '"').replace('\\\\', '\\')
    out = {}
    for m in re.finditer(r'"(?:name|title)":\s*"([^"\\]{2,40})"', s):
        name = m.group(1)
        if not ok_name(name) or name in out:
            continue
        seg = s[m.end(): m.end() + 600]
        vm = re.search(r'"(?:value|currentValue|current_value|regularValue|physicalValue|price)":\s*"?([\d.,]+\s*[KMBT]?)"?', seg, re.I)
        if not vm:
            continue
        v = parse_val(vm.group(1))
        if v is None:
            continue
        dm = re.search(r'"demand":\s*"?(\d+)"?', seg, re.I)
        out[name] = {"v": v, "d": int(dm.group(1)) if dm else None, "t": None}
    return out

def parse(html):
    r = from_raw(html)
    r.update(from_text(html))
    r.update(from_json(html))  # le JSON propre a la priorite
    return r

ROOT = "https://bloxfruitsvalues.com"

def api_paths(html):
    p = set(re.findall(r'["\'`](/api/[A-Za-z0-9_\-/.?=&%]+)["\'`]', html))
    p |= set(re.findall(r'["\'`](https://[A-Za-z0-9_.\-]+/api/[A-Za-z0-9_\-/.?=&%]+)["\'`]', html))
    return sorted(p)

def discover(html):
    """Si la page ne contient pas les values, cherche les adresses d'API qu'elle appelle."""
    acc = {}
    for p in api_paths(html)[:10]:
        url = p if p.startswith("http") else ROOT + p
        try:
            walk(json.loads(get(url)), acc)
            print("[diag] API lue :", url, "->", len(acc), "elements au total")
        except Exception as e:
            print("[diag] API illisible :", url, e)
    return acc

def diagnose(url, html):
    t = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
    print(f"[diag] {url} : {len(html)} octets, titre={t.group(1).strip()[:80] if t else None}")
    print("[diag] Dough:", html.count("Dough"), "| Value:", html.count("Value"), "| __NEXT_DATA__:", "__NEXT_DATA__" in html,
          "| __next_f:", html.count("__next_f"), "| api:", api_paths(html)[:5])
    for w in ("Kitsune", "Dough"):
        i = html.find(w)
        if i >= 0:
            print("[diag] autour de", w, ":", re.sub(r"\s+", " ", html[max(0, i - 150): i + 250]))
            break
    else:
        print("[diag] debut de la page :", re.sub(r"\s+", " ", html[:300]))

def get(url):
    req = urllib.request.Request(url, headers=HEAD)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")

def main():
    old = {}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding="utf-8")).get("items", {})
        except Exception:
            pass
    items = dict(old)
    found = 0
    for kind, page in PAGES.items():
        seen = set()
        for n in range(1, MAXPAGES + 1):
            url = BASE + page + ("" if n == 1 else f"?page={n}")
            try:
                html = get(url)
                got = parse(html)
                if not got and n == 1:
                    diagnose(url, html)
                    got = discover(html)
            except Exception as e:
                print("erreur", url, e); break
            new = {k: v for k, v in got.items() if k not in seen}
            if not new:
                break
            seen.update(new)
            for k, v in new.items():
                items[k] = {"v": v["v"], "d": v["d"], "t": v["t"], "k": kind}
            print(f"{url} -> {len(new)} elements")
        found += len(seen)
    if found < 15:
        print(f"Seulement {found} elements lus : values.json n'est pas modifie.")
        sys.exit(1)
    data = {"updated": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": "bloxfruitsvalues.com", "items": items}
    json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"values.json ecrit : {len(items)} elements ({found} lus cette fois).")

if __name__ == "__main__":
    main()
