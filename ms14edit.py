"""Inspect and edit component values in a Multisim 14 .ms14 file.

    python ms14edit.py circuit.ms14 summary
    python ms14edit.py circuit.ms14 set out.ms14 R3=22k V1=10

How a value is stored (reversed from Multisim 14.3 files): it is stored in the
<CiComponent LocalName="&amp;ASC<ref>"> block, in 4 places:
  - CiaParamList <parameters> item 1 (string) and <doubles> item 1 (number,
    present for sources). The SPICE template references them as "#1".
  - Attributes item 41 (plain value) and 42 (display text, e.g. 10k + Ohm).
    These are empty for some parts.
  - Schematic label: CIITSymTextCompValue Output, inside the CIITSymbolComp
    whose CiComponent= attribute is the component's CiID.
Edits are line-level text replacements, so the rest of the file stays
byte-identical.
"""
import re
import sys
import xml.etree.ElementTree as ET

from ms14io import read_ms14, write_ms14

VALUE_IDX = 1          # CiaParamList index of the main value ("#1")
ATTR_VALUE, ATTR_DISPLAY = 41, 42
_SUFFIX = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3,
           "k": 1e3, "meg": 1e6, "g": 1e9, "t": 1e12}


def spice_float(s):
    m = re.fullmatch(r"\s*([-+]?[\d.]+(?:e[-+]?\d+)?)(meg|[fpnumkgt])?\s*",
                     s.lower())
    if not m:
        raise ValueError("bad value %r" % s)
    return float(m.group(1)) * _SUFFIX.get(m.group(2), 1)


def decode(s):
    """Multisim string attr: '&ASCtext' or '&UNItext' with _uc<n><4n hex>."""
    if s is None:
        return ""
    if s.startswith("&ASC"):
        return s[4:]
    if s.startswith("&UNI"):
        def rep(m):
            n, h = int(m.group(1)), m.group(2)
            return "".join(chr(int(h[i:i + 4], 16)) for i in range(0, 4 * n, 4))
        return re.sub(r"_uc(\d)((?:[0-9a-f]{4})+)", rep, s[4:])
    return s


def summary(xml):
    """{ref: {"value": label text, "pins": {pin: net}}} for real parts."""
    root = ET.fromstring(xml)
    nodes, ports = {}, {}
    for it in root.iter("Item"):
        cls, cid = it.get("Class"), it.get("CiID")
        if cls == "CiNode":
            nodes[cid] = decode(it.find("CiNode").get("LocalName"))
        elif cls == "CiPort":
            p = it.find("CiPort")
            n = p.find("Nodes")
            ports.setdefault(p.get("Component"), []).append(
                (decode(p.get("LocalName")),
                 n[0].get("CiID") if n is not None and len(n) else None))
    labels = {}
    for sym in root.iter("CIITSymbolComp"):
        v = next(sym.iter("CIITSymTextCompValue"), None)
        labels[sym.get("CiComponent")] = decode(v.get("Output")) if v is not None else ""
    out = {}
    for it in root.iter("Item"):
        if it.get("Class") != "CiComponent":
            continue
        ref = decode(it.find("CiComponent").get("LocalName"))
        if not re.match(r"[A-Za-z]+\d", ref):   # skip ground "0", rails "+V"
            continue
        cid = it.get("CiID")
        out[ref] = {"value": labels.get(cid, ""),
                    "pins": {pin: nodes.get(n, "?") for pin, n in ports.get(cid, [])}}
    return out


def _attr_lines(lines, start, end):
    """Map Attributes item index -> line indexes inside a CiComponent block."""
    i = next(k for k in range(start, end) if lines[k] == "<Attributes>") + 1
    idx, depth, res = -1, 0, {}
    while lines[i] != "</Attributes>" or depth:
        l = lines[i]
        if l.startswith("<Item"):
            if depth == 0:
                idx += 1
            # multi-line attr values (SPICE templates) leave a quote open;
            # those items are self-closing on a later line
            if not l.endswith("/>") and l.count('"') % 2 == 0:
                depth += 1
        elif l == "</Item>":
            depth -= 1
        if depth:
            res.setdefault(idx, []).append(i)
        i += 1
    return res


def _set_list_item(lines, start, end, tag, value):
    """Set item VALUE_IDX of the first <tag> list in the block. Old value or None."""
    try:
        k = next(i for i in range(start, end) if lines[i] == "<%s>" % tag)
    except StopIteration:
        return None
    k += 1 + VALUE_IDX
    m = re.fullmatch(r'<Item Value="([^"]*)"/>', lines[k])
    if not m:
        return None
    lines[k] = '<Item Value="%s"/>' % value
    return m.group(1)


def set_value(xml, ref, new):
    lines = xml.decode("latin1").split("\n")
    head = '<CiComponent Class="CiComponent" LocalName="&amp;ASC%s" ' % ref
    hits = [i for i, l in enumerate(lines) if l.startswith(head)]
    if len(hits) != 1:
        raise KeyError("component %s found %d times" % (ref, len(hits)))
    start = hits[0]
    end = lines.index("</CiComponent>", start)
    cid = re.search(r'CiID="(\d+)"', lines[start - 1]).group(1)

    old = _set_list_item(lines, start, end, "parameters", "&amp;ASC" + new)
    if old is None or not old.startswith("&amp;ASC"):
        raise ValueError("%s has no editable main value" % ref)
    old = old[len("&amp;ASC"):]
    _set_list_item(lines, start, end, "doubles", "%.15g" % spice_float(new))

    attrs = _attr_lines(lines, start, end)
    for a in (ATTR_VALUE, ATTR_DISPLAY):
        for k in attrs.get(a, []):
            m = re.search(r'String="&amp;(ASC|UNI)' + re.escape(old), lines[k])
            if m:
                lines[k] = lines[k][:m.start()] + 'String="&amp;' + m.group(1) + new + lines[k][m.end():]

    sym = next(i for i, l in enumerate(lines) if 'CiComponent="%s"' % cid in l)
    k = next(i for i in range(sym, len(lines)) if "CIITSymTextCompValue Class" in lines[i])
    lines[k] = re.sub(r'Output="&amp;(ASC|UNI)' + re.escape(old),
                      lambda m: 'Output="&amp;' + m.group(1) + new, lines[k], count=1)
    return "\n".join(lines).encode("latin1")


if __name__ == "__main__":
    src, cmd = sys.argv[1], sys.argv[2]
    x = read_ms14(src)
    if cmd == "summary":
        for ref, d in summary(x).items():
            print(ref, repr(d["value"]), d["pins"])
    elif cmd == "set":
        for kv in sys.argv[4:]:
            ref, val = kv.split("=", 1)
            x = set_value(x, ref, val)
        write_ms14(x, sys.argv[3])
        print("written", sys.argv[3])
