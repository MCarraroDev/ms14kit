"""Experiment: draw a wire between two component pins.

    python exp_wire.py in.ms14 out.ms14 R6.1 R5.1 [x,y ...]

The second pin must already be on a net. The first pin joins that net.
Optional x,y bends go between the two pin positions.
"""
import re
import sys
import uuid

from exp_dup import item_end
from ms14io import read_ms14, write_ms14


def _port(L, ref, pin):
    ref, _, nth = ref.partition("#")   # "+V#3": 3rd part named +V
    k = [i for i, l in enumerate(L) if l.startswith(
        '<CiComponent Class="CiComponent" LocalName="&amp;ASC%s" ' % ref)][int(nth or 1) - 1]
    cid = re.search(r'CiID="(\d+)"', L[k - 1]).group(1)
    name = '"&amp;ASC%s"' % pin if pin else '""'   # rail/ground pins are unnamed
    p = next(i for i, l in enumerate(L) if l.startswith(
        '<CiPort Class="CiPort" LocalName=%s Component="%s"' % (name, cid)))
    port = re.search(r'CiID="(\d+)"', L[p - 1]).group(1)
    n = L.index("<Nodes>", p) + 1          # line holding the node ref
    node = re.match(r'<Item CiID="(\d+)"/>', L[n])
    # pin graphics: CIITPinSymbolComp PortID -> its CIITPinConnectorComp -> CODPinComp
    s = next(i for i, l in enumerate(L) if 'PortID="%s"' % port in l)
    c = next(i for i in range(s, len(L)) if "<ConnectList>" == L[i]) + 1
    pin_comp = re.match(r'<Item ID="(\d+)" Class="CODPinComp"', L[c]).group(1)
    d = L.index('<Item ID="%s" Class="CODPinComp">' % pin_comp)
    xy = re.search(r'CenterX="([-\d.]+)" CenterY="([-\d.]+)"', L[d + 1]).groups()
    return dict(port=port, node=node.group(1) if node else None, nline=n,
                pin=pin_comp, xy=xy)


def _new_net(L, A, B, node, text, xy):
    """Both pins free: clone an existing CiNode and net label for a new net."""
    d = next(i for i, l in enumerate(L) if l.endswith('Class="CiNode">') and
             re.search(r'LocalName="&amp;ASC\d+"', L[i + 1]))
    e = item_end(L, d)
    names = [int(x) for x in re.findall(r'<CiNode Class="CiNode" LocalName="&amp;ASC(\d+)"',
                                        "\n".join(L))]
    blk = L[d:e + 1]
    blk[0] = re.sub(r'CiID="\d+"', 'CiID="%s"' % node, blk[0])
    blk[1] = re.sub(r'LocalName="[^"]*"', 'LocalName="&amp;ASC%d"' % (max(names) + 1), blk[1])
    p0, p1 = blk.index("<Ports>"), blk.index("</Ports>")
    blk[p0 + 1:p1] = ['<Item CiID="%s"/>' % A["port"], '<Item CiID="%s"/>' % B["port"]]
    t = next(i for i, l in enumerate(L) if l.endswith('Class="CODNodeTextComp">'))
    lab = L[t:item_end(L, t) + 1]
    lab[0] = re.sub(r'ID="\d+"', 'ID="%s"' % text, lab[0])
    lab[1] = re.sub(r'Transformer-M20="[^"]*" Transformer-M21="[^"]*"',
                    'Transformer-M20="%s" Transformer-M21="%s"' % xy, lab[1])
    lab[lab.index("<Links>") + 1:lab.index("</Links>")] = []
    c = next(i for i, l in enumerate(L) if l.startswith('<CiCircuit Class="CiCircuit"'))
    return {e: blk, L.index("<Nodes>", c): ['<Item CiID="%s"/>' % node]}, lab


def add_wire(xml, a, b, bends=()):
    L = xml.decode("latin1").split("\n")
    A, B = _port(L, *a.split(".")), _port(L, *b.split("."))
    if A["node"] is not None:
        raise ValueError("first pin must be free")
    used = set(map(int, re.findall(r'(?:ID|CiID)="(\d+)"', xml.decode("latin1"))))
    link = str(max(used) + 1008)
    ins = {}
    if B["node"] is None:   # new net
        node, text = str(max(used) + 1016), str(max(used) + 1024)
        extra, label = _new_net(L, A, B, node, text, A["xy"])
        L[B["nline"]] = '<Item CiID="%s"/>' % node
        ins.update(extra)
        proto = next(l for l in L if l.startswith("<CIITLinkComp "))
        proto = re.sub(r'Node="\d+" NodeText="\d+"',
                       'Node="%s" NodeText="%s"' % (node, text), proto)
    else:
        node = B["node"]
        text = next(re.search(r'NodeText="(\d+)"', l).group(1)
                    for l in L if l.startswith("<CIITLinkComp ") and 'Node="%s"' % node in l)
        proto = next(l for l in L if l.startswith("<CIITLinkComp ") and 'Node="%s"' % node in l)
        label = None
    head = re.sub(r'Connect1="\d+" Connect2="\d+"',
                  'Connect1="%s" Connect2="%s"' % (A["pin"], B["pin"]), proto)
    pts = [A["xy"]] + [tuple(p.split(",")) for p in bends] + [B["xy"]]
    wire = ['<Item ID="%s" Class="CIITLinkComp">' % link, head, "<Points>"] + \
           ['<Item X="%s" Y="%s"/>' % p for p in pts] + \
           ["</Points>", '<ElectricalObject HiddenName="0">', "<ModifierInfo>",
            '<Element NetModifier="&amp;ASCNI_EWB_NET_AUTONAMED">',
            '<Item Value="" Guid="{%s}"/>' % str(uuid.uuid4()).upper(),
            "</Element>", "</ModifierInfo>", "</ElectricalObject>",
            "</CIITLinkComp>", "</Item>"]

    L[A["nline"]] = '<Item CiID="%s"/>' % node
    if label is None:
        # node's Ports list gets the new port
        d = next(i for i, l in enumerate(L) if l == '<Item CiID="%s" Class="CiNode">' % node)
        ins[L.index("<Ports>", d)] = ['<Item CiID="%s"/>' % A["port"]]
        # net label (CODNodeTextComp) lists its links
        t = next(i for i, l in enumerate(L) if l == '<Item ID="%s" Class="CODNodeTextComp">' % text)
        ins[L.index("<Links>", t)] = ['<Item ID="%s" Class="CIITLinkComp"/>' % link]
        # wire object goes into the sheet's top-level Objects, right before the label
        ins[t - 1] = wire
    else:
        i = label.index("<Links>")
        label[i + 1:i + 1] = ['<Item ID="%s" Class="CIITLinkComp"/>' % link]
        # top-level Objects of the sheet end right before <ReferencedComponents>
        r = L.index("<ReferencedComponents>")
        ins[r - 2] = wire + label
    out = []
    for i, l in enumerate(L):
        out.append(l)
        out += ins.get(i, [])
    return "\n".join(out).encode("latin1")


if __name__ == "__main__":
    a = sys.argv
    write_ms14(add_wire(read_ms14(a[1]), a[3], a[4], a[5:]), a[2])
    print("written", a[2])
