"""Render Multisim BaseSymbolDocument XML to SVG.

Attribute semantics follow Win32 GDI (reversed from the XML + Multisim):
  PS  pen style   (5 = PS_NULL: no outline)
  PW  pen width   (0/1 = hairline)
  PFC pen colour  (COLORREF 0x00BBGGRR, -1 = default)
  BS  brush style (1 = BS_NULL: no fill, 0 = solid with BC)
  LayerInfo V="0" marks an alternate state layer (not drawn by default).
"""
import base64, math, sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

INK = "#000000"


def n(v):
    return f"{round(v, 1):g}"  # 1 decimal: invisible at any sane zoom


def colorref(v, default):
    v = int(v)
    if v < 0:
        return default
    return "#%02x%02x%02x" % (v & 255, (v >> 8) & 255, (v >> 16) & 255)


def pts(el):
    pa = el.find("PtA")
    return [] if pa is None else [(float(p.get("X")), float(p.get("Y"))) for p in pa]


class Svg:
    def __init__(self):
        self.out, self.xs, self.ys = [], [], []

    def grow(self, ps):
        for x, y in ps:
            self.xs.append(x)
            self.ys.append(y)

    def style(self, el, closed):
        ps, bs = el.get("PS", "0"), el.get("BS", "1")
        stroke = "none" if ps == "5" else colorref(el.get("PFC", "-1"), INK)
        width = max(1, int(el.get("PW", "0")))
        fill = "none"
        if closed and bs == "0":
            fill = colorref(el.get("BC", "-1"), stroke if stroke != "none" else INK)
        a = []  # root <svg> sets stroke=INK stroke-width=1 fill=none
        if stroke != INK: a.append(f'stroke="{stroke}"')
        if width != 1: a.append(f'stroke-width="{width}"')
        if fill != "none": a.append(f'fill="{fill}"')
        if ps in ("1", "2", "3", "4"): a.append('stroke-dasharray="4 2"')
        return " ".join(a)

    def poly(self, el, ps, closed):
        if len(ps) < 2:
            return
        self.grow(ps)
        tag = "polygon" if closed else "polyline"
        d = " ".join(f"{n(x)},{n(y)}" for x, y in ps)
        st = self.style(el, closed)
        self.out.append(f'<{tag} points="{d}"{" " + st if st else ""}/>')

    def path(self, el, d):
        st = self.style(el, False)
        self.out.append(f'<path d="{d}"{" " + st if st else ""}/>')

    def element(self, el):
        t = el.get("Type")
        if el.get("Vis", "1") == "0":
            return
        p = pts(el)
        if t in ("Line", "MultiLine"):
            self.poly(el, p, False)
        elif t == "Polygon":
            self.poly(el, p, True)
        elif t in ("Rectangle", "GraphicBox"):
            (x0, y0), (x1, y1) = p
            self.poly(el, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True)
        elif t == "Ellipse":
            (x0, y0), (x1, y1) = p
            self.grow(p)
            self.out.append(f'<ellipse cx="{(x0+x1)/2:g}" cy="{(y0+y1)/2:g}" rx="{abs(x1-x0)/2:g}" '
                            f'ry="{abs(y1-y0)/2:g}" {self.style(el, True)}/>')
        elif t == "Circle":  # centre + point on circumference
            (cx, cy), (ex, ey) = p
            r = math.hypot(ex - cx, ey - cy)
            self.grow([(cx - r, cy - r), (cx + r, cy + r)])
            self.out.append(f'<circle cx="{cx:g}" cy="{cy:g}" r="{n(r)}" {self.style(el, True)}/>')
        elif t == "HalfEllipseArc":  # chord ends P0,P1 + apex P2
            (ax, ay), (bx, by), (px, py) = p
            cx, cy = (ax + bx) / 2, (ay + by) / 2
            u, v = (ax - cx, ay - cy), (px - cx, py - cy)
            curve = [(cx + u[0]*math.cos(a) + v[0]*math.sin(a), cy + u[1]*math.cos(a) + v[1]*math.sin(a))
                     for a in (math.pi * i / 32 for i in range(33))]
            ru, rv = math.hypot(*u), math.hypot(*v)
            if ru and rv and abs(u[0]*v[0] + u[1]*v[1]) < 1e-6 * ru * rv:  # axes perpendicular: true ellipse
                self.grow(curve)
                rot, sw = math.degrees(math.atan2(u[1], u[0])), int(u[0]*v[1] - u[1]*v[0] > 0)
                arc = f"A{n(ru)},{n(rv)} {n(rot)} 0 {sw} "
                self.path(el, f"M{n(ax)},{n(ay)} {arc}{n(px)},{n(py)} {arc}{n(bx)},{n(by)}")
            else:
                self.poly(el, curve, False)
        elif t == "SegmentArc":  # circular arc through start P0, end P1 and P2
            c = arc3(*p)
            if len(c) == 2:
                self.poly(el, c, False)
            else:  # two halves, each <= 180 deg, so the large-arc flag is always 0
                r, sw, (x0, y0), (xm, ym), (x1, y1) = c[1], c[2], c[0][0], c[0][16], c[0][-1]
                self.grow(c[0])
                self.path(el, f"M{n(x0)},{n(y0)} A{n(r)},{n(r)} 0 0 {sw} {n(xm)},{n(ym)} A{n(r)},{n(r)} 0 0 {sw} {n(x1)},{n(y1)}")
        elif t == "Bezier":
            (x0, y0), (x1, y1), (x2, y2), (x3, y3) = p[:4]
            self.grow(p)
            self.out.append(f'<path d="M{x0:g},{y0:g} C{x1:g},{y1:g} {x2:g},{y2:g} {x3:g},{y3:g}" {self.style(el, False)}/>')
        elif t in ("Text", "VariableText", "PinNameText", "PinNumberText"):
            self.text(el, p)
        elif t == "Bitmap":
            self.bitmap(el, p)
        elif t == "Pin":
            for c in el:
                if c.get("Type") in ("Group", "PinNameText", "PinNumberText"):
                    self.element(c)
        elif t == "Group":
            ol = el.find("OL")
            for c in (ol if ol is not None else []):
                self.element(c)
        # BoundaryBox, WireConnectionPoint, Point: nothing to draw

    def text(self, el, p):
        txt = el.get("Txt", "")
        if not txt or txt.startswith("##") or not p:
            return
        x, y = p[0]
        h = float(el.get("H", "8"))
        ang = int(el.get("O", "0")) / 10
        weight = "bold" if int(el.get("Wg", "400")) >= 600 else "normal"
        italic = ' font-style="italic"' if el.get("I") == "1" else ""
        rot = f' transform="rotate({-ang:g} {x:g} {y:g})"' if ang else ""
        fill = colorref(el.get("PFC", "-1"), INK)
        lines = txt.split("\n")
        self.grow([(x, y), (x + 0.6 * h * max(map(len, lines)), y + h * len(lines))])
        spans = "".join(f'<tspan x="{x:g}" dy="{h if i else 0:g}">{escape(s)}</tspan>' for i, s in enumerate(lines))
        # Multisim anchors text at its top-left corner
        self.out.append(f'<text x="{x:g}" y="{y:g}" dominant-baseline="hanging" font-family={quoteattr(el.get("FN", "Arial"))} '
                        f'stroke="none" font-size="{h:g}" font-weight="{weight}"{italic} fill="{fill}"{rot}>{spans}</text>')

    def bitmap(self, el, p):
        bm = el.find("Bmap")
        if bm is None or not p:
            return
        dib = base64.b64decode("".join(bm.find("Bmp").text.split()))
        raw = base64.b64decode("".join(bm.find("BMPhdr").text.split())) + dib
        w = int.from_bytes(dib[4:8], "little", signed=True)
        h = abs(int.from_bytes(dib[8:12], "little", signed=True))
        x, y = p[0]
        self.grow([(x, y), (x + w, y + h)])
        mime = "bmp"
        try:
            import io
            from PIL import Image
            buf = io.BytesIO()
            Image.open(io.BytesIO(raw)).save(buf, "PNG", optimize=True)
            raw, mime = buf.getvalue(), "png"
        except ImportError:
            pass  # shortcut: without Pillow the BMP stays as is
        self.out.append(f'<image x="{x:g}" y="{y:g}" width="{w}" height="{h}" '
                        f'href="data:image/{mime};base64,{base64.b64encode(raw).decode()}"/>')

    def svg(self, pad=2):
        if not self.xs:
            return None
        x0, y0 = min(self.xs) - pad, min(self.ys) - pad
        w, h = max(self.xs) + pad - x0, max(self.ys) + pad - y0
        body = "\n".join(self.out)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:g} {y0:g} {w:g} {h:g}" '
                f'width="{w*2:g}" height="{h*2:g}" stroke="{INK}" stroke-width="1" fill="none" stroke-linecap="round" stroke-linejoin="round">\n{body}\n</svg>\n')


def arc3(a, b, m, k=32):
    (ax, ay), (bx, by), (mx, my) = a, b, m
    d = 2 * (ax * (by - my) + bx * (my - ay) + mx * (ay - by))
    if abs(d) < 1e-9:
        return [a, b]
    ux = ((ax*ax+ay*ay)*(by-my) + (bx*bx+by*by)*(my-ay) + (mx*mx+my*my)*(ay-by)) / d
    uy = ((ax*ax+ay*ay)*(mx-bx) + (bx*bx+by*by)*(ax-mx) + (mx*mx+my*my)*(bx-ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    t0, t1, tm = (math.atan2(y - uy, x - ux) for x, y in (a, b, m))
    span = (t1 - t0) % (2 * math.pi)
    if (tm - t0) % (2 * math.pi) > span:  # P2 lies on the other way round
        span -= 2 * math.pi
    return [(ux + r * math.cos(t0 + span * i / k), uy + r * math.sin(t0 + span * i / k)) for i in range(k + 1)], r, int(span > 0)


def render(xml_bytes):
    root = ET.fromstring(xml_bytes)
    s = Svg()
    for layer in root.find("LrsArr"):
        if layer.get("LN") == "Border" or layer.get("V") == "0":
            continue
        for el in layer.find("DS"):
            s.element(el)
    return s.svg()


if __name__ == "__main__":
    sys.stdout.write(render(open(sys.argv[1], "rb").read()) or "")
