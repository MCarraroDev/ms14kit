"""raw/ (dump_db.ps1 output) -> svg/<SymbolID>_<component>.svg + svg/index.csv + svg/index.html"""
import collections, csv, html, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from msdecomp import uncompress
from render import render

os.makedirs("svg", exist_ok=True)
comps = {r["Component_ID"]: r["Component_Name"] for r in csv.DictReader(open("raw/components.csv", encoding="utf-8-sig"))}
users = collections.defaultdict(lambda: {"ANSI": set(), "DIN": set()})
for r in csv.DictReader(open("raw/comp_symbol.csv", encoding="utf-8-sig")):
    name = comps.get(r["Component_ID"], r["Component_ID"])
    users[r["Symbol_ID_ANSI"]]["ANSI"].add(name)
    users[r["Symbol_ID_DIN"]]["DIN"].add(name)

rows, problems = [], []
for r in csv.DictReader(open("raw/symbols_index.csv", encoding="utf-8-sig")):
    sid = r["Symbol_ID"]
    try:
        xml, _ = uncompress(open("raw/sym/" + r["file"], "rb").read())
        svg = render(xml)
    except Exception as e:
        problems.append((sid, repr(e)))
        continue
    if svg is None:
        problems.append((sid, "empty symbol"))
        continue
    u = users.get(sid, {"ANSI": set(), "DIN": set()})
    names = sorted(u["ANSI"] | u["DIN"])
    label = re.sub(r"[^A-Za-z0-9_.+-]+", "_", names[0])[:60] if names else "unused"
    fname = f"{sid}_{label}.svg"
    open("svg/" + fname, "w", encoding="utf-8").write(svg)
    std = "+".join(k for k in ("ANSI", "DIN") if u[k]) or "-"
    rows.append((sid, fname, std, len(names), ";".join(names)))

with open("svg/index.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["Symbol_ID", "file", "standard", "n_components", "components"])
    w.writerows(rows)

cards = "".join(
    f'<figure title="{html.escape(c[:500])}"><img loading="lazy" src="{html.escape(fn)}"><figcaption>{sid} {html.escape(fn.split("_", 1)[1][:-4])} '
    f'<small>({std}, {n})</small></figcaption></figure>'
    for sid, fn, std, n, c in rows)
open("svg/index.html", "w", encoding="utf-8").write(
    "<!doctype html><meta charset=utf-8><title>Multisim 14.3 symbols</title><style>"
    "body{font:12px system-ui;margin:12px}figure{display:inline-block;margin:6px;padding:6px;border:1px solid #ddd;vertical-align:top;width:160px}"
    "img{max-width:160px;max-height:160px;display:block;margin:auto}figcaption{word-break:break-all}</style>"
    f"<h1>Multisim 14.3 symbols — {len(rows)}</h1>{cards}")

print("svg:", len(rows), "problems:", len(problems))
for p in problems:
    print(p)
