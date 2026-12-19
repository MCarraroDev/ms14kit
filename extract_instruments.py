"""Instrument symbols (XMM, XSC, XFG, ...) are not in the component DB: each
instrument DLL carries its symbol as a plain-XML PE resource of type INST_SYM.
Scan the Multisim install for embedded BaseSymbolDocument XML -> svg_instruments/."""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render import render

SRC = r"C:\Program Files (x86)\National Instruments\Circuit Design Suite 14.3"
OUT = "svg_instruments"
os.makedirs(OUT, exist_ok=True)
DOC = re.compile(rb'<\?xml version="1\.0"\?>\s*<DrDoc Type="BaseSymbolDocument">.*?</DrDoc>', re.S)

n, problems = 0, []
for path in sorted(glob.glob(os.path.join(SRC, "*.dll")) + glob.glob(os.path.join(SRC, "*.exe"))):
    docs = DOC.findall(open(path, "rb").read())
    base = os.path.splitext(os.path.basename(path))[0]
    for i, xml in enumerate(docs):
        name = base if len(docs) == 1 else f"{base}_{i + 1}"
        try:
            svg = render(xml)
        except Exception as e:
            problems.append((name, repr(e)))
            continue
        if svg is None:
            problems.append((name, "empty symbol"))
            continue
        open(os.path.join(OUT, name + ".svg"), "w", encoding="utf-8").write(svg)
        n += 1

cards = "".join(f'<figure><img src="{f}"><figcaption>{f[:-4]}</figcaption></figure>'
                for f in sorted(os.listdir(OUT)) if f.endswith(".svg"))
open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(
    "<!doctype html><meta charset=utf-8><title>Multisim 14.3 instruments</title><style>body{font:12px system-ui}"
    "figure{display:inline-block;margin:6px;padding:6px;border:1px solid #ddd;vertical-align:top}"
    f"img{{max-width:220px;max-height:220px;display:block}}</style><h1>Multisim 14.3 instruments — {n}</h1>{cards}")
print("svg:", n, "problems:", problems)
