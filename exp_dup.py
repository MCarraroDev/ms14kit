"""Experiment: duplicate a placed component as a new, unconnected part.

    python exp_dup.py in.ms14 out.ms14 R5 R6 DX DY

The copy gets fresh IDs (symbol objects, pin CODPinComps, CiComponent and
CiPorts), a new InstanceID GUID and its own RefDes entries. Its pins have no
node, and it is moved by (DX, DY) in sheet units.
"""
import re
import sys
import uuid

from ms14io import read_ms14, write_ms14


def item_end(L, i):
    """Index of the </Item> closing the <Item ...> opened at line i."""
    d = 0
    for j in range(i, len(L)):
        l = L[j]
        if l.startswith("<Item") and not l.endswith("/>") and l.count('"') % 2 == 0:
            d += 1
        elif l == "</Item>":
            d -= 1
            if d == 0:
                return j
    raise ValueError("unbalanced Item at %d" % i)


def duplicate(xml, old, new, dx, dy):
    L = xml.decode("latin1").split("\n")
    used = set(map(int, re.findall(r'(?:ID|CiID)="(\d+)"', xml.decode("latin1"))))
    nxt = [max(used) + 1000]

    def fresh():
        nxt[0] += 8
        return str(nxt[0])

    # "name#k" picks the k-th part with that LocalName (rails "+V", ground "0")
    old, _, nth = old.partition("#")
    # parts without a RefDes (rails, ground) stay on their global net
    keep_nodes = not re.match(r"[A-Za-z]+\d", old)
    # circuit side: CiComponent + its CiPorts (they follow it)
    k = [i for i, l in enumerate(L) if l.startswith(
        '<CiComponent Class="CiComponent" LocalName="&amp;ASC%s" ' % old)][int(nth or 1) - 1]
    c0 = k - 1
    cid = re.search(r'CiID="(\d+)"', L[c0]).group(1)
    c1 = item_end(L, c0)
    while L[c1 + 1].startswith('<Item CiID=') and 'Class="CiPort"' in L[c1 + 1] \
            and 'Component="%s"' % cid in L[c1 + 2]:
        c1 = item_end(L, c1 + 1)
    # graphic side: CIITSymbolComp item
    s = next(i for i, l in enumerate(L) if 'CiComponent="%s"' % cid in l) - 1
    s1 = item_end(L, s)

    m = {}
    for i in range(s, s1 + 1):
        for x in re.findall(r'<Item ID="(\d+)"', L[i]):
            m.setdefault(x, fresh())
    for i in range(c0, c1 + 1):
        x = re.match(r'<Item CiID="(\d+)" Class=', L[i])
        if x:
            m.setdefault(x.group(1), fresh())

    def remap(l):
        return re.sub(r'="(\d+)"', lambda g: '="%s"' % m.get(g.group(1), g.group(1)), l)

    old_guid = re.search(r'InstanceID="(\{[^}]+\})"', L[k]).group(1)
    new_guid = "{%s}" % str(uuid.uuid4()).upper()

    # new circuit block: unconnected ports
    comp, in_nodes = [], False
    for l in L[c0:c1 + 1]:
        if keep_nodes:
            comp.append(remap(l))
            continue
        if l == "<Nodes>":
            comp += [l, "<Item/>"]
            in_nodes = True
            continue
        if l == "</Nodes>":
            in_nodes = False
        if in_nodes:
            continue
        comp.append(remap(l))
    comp[1] = comp[1].replace('LocalName="&amp;ASC%s"' % old, 'LocalName="&amp;ASC%s"' % new) \
                     .replace(old_guid, new_guid)

    sym = [remap(l) for l in L[s:s1 + 1]]
    t = dict(re.findall(r'(Transformer-M2[01])="([-\d.]+)"', sym[1]))
    sym[1] = sym[1].replace('Transformer-M20="%s"' % t["Transformer-M20"],
                            'Transformer-M20="%g"' % (float(t["Transformer-M20"]) + dx)) \
                   .replace('Transformer-M21="%s"' % t["Transformer-M21"],
                            'Transformer-M21="%g"' % (float(t["Transformer-M21"]) + dy))
    sym = [l.replace('Output="&amp;ASC%s"' % old, 'Output="&amp;ASC%s"' % new) for l in sym]

    inserts = {s1: sym, c1: comp}   # insert after line index
    # CODPinComp bodies and bare refs elsewhere in the drawing
    for i, l in enumerate(L):
        if s <= i <= s1 or c0 <= i <= c1:
            continue
        g = re.match(r'<Item ID="(\d+)" Class="(\w+)"(/?)>$', l)
        if not g or g.group(1) not in m:
            continue
        if g.group(3):
            inserts[i] = [remap(l)]
        else:
            e = item_end(L, i)
            body = [remap(x) for x in L[i:e + 1]]
            body = [re.sub(r'CenterX="([-\d.]+)" CenterY="([-\d.]+)"',
                           lambda c: 'CenterX="%g" CenterY="%g"' % (float(c.group(1)) + dx,
                                                                    float(c.group(2)) + dy), x)
                    for x in body]
            inserts[e] = body
    # CiCircuit component list, pin net memory, instance props
    for i, l in enumerate(L):
        if l == '<Item CiID="%s"/>' % cid:
            inserts[i] = ['<Item CiID="%s"/>' % m[cid]]
        elif old_guid in l and i != k:
            x = l.replace(old_guid, new_guid)
            inserts[i] = [re.sub(r'lastnet="[^"]*"', 'lastnet=""', x)]
    if keep_nodes:   # each node's Ports list gets the copied port
        blk = L[c0:c1 + 1]
        for j, l in enumerate(blk):
            p = re.match(r'<Item CiID="(\d+)" Class="CiPort">', l)
            if not p:
                continue
            n = re.match(r'<Item CiID="(\d+)"/>', blk[blk.index("<Nodes>", j) + 1])
            if n:
                d = L.index('<Item CiID="%s" Class="CiNode">' % n.group(1))
                inserts.setdefault(L.index("<Ports>", d), []).append(
                    '<Item CiID="%s"/>' % m[p.group(1)])
    # RefDes manager entry (parts without RefDes have none)
    if keep_nodes:
        r = None
    else:
        r = L.index('<CIRToInfoMapItem CIRKey="&amp;ASC%s">' % old)
    re_end = L.index("</CIRToInfoMapItem>", r) if r is not None else None
    num_o, num_n = re.sub(r"\D", "", old), re.sub(r"\D", "", new)
    if r is not None:
        inserts[re_end] = [x.replace("&amp;ASC%s\"" % old, "&amp;ASC%s\"" % new)
                        .replace("!0%s!0" % old, "!0%s!0" % new)
                        .replace('IRNumber="%s"' % num_o, 'IRNumber="%s"' % num_n)
                        .replace('Number="%s"' % num_o, 'Number="%s"' % num_n)
                           for x in L[r:re_end + 1]]
    # instrument window/settings (only instruments have one)
    head = '<CSourceSymbolCollectNode Class="CSourceSymbolCollectNode" CompLongName="&amp;ASC%s#' % old
    for i, l in enumerate(L):
        if l.startswith(head):
            e = L.index("</CSourceSymbolCollectNode>", i)
            inserts[e] = [L[i].replace("&amp;ASC%s#" % old, "&amp;ASC%s#" % new)] + L[i + 1:e + 1]

    out = []
    for i, l in enumerate(L):
        out.append(l)
        out += inserts.get(i, [])
    return "\n".join(out).encode("latin1"), m


if __name__ == "__main__":
    a = sys.argv
    x, m = duplicate(read_ms14(a[1]), a[3], a[4], float(a[5]), float(a[6]))
    assert len(set(m.values())) == len(m)
    write_ms14(x, a[2])
    print("written", a[2], "new ids:", len(m))
