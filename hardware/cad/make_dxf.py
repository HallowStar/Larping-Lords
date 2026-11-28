"""
SortLah laser-cut parts generator (DXF, millimetres).
Run:  python make_dxf.py      ->  writes cad/dxf/*.dxf  (+ sheet layouts)

Layers:  CUT (red, cut through)   ENGRAVE (blue, light engrave / score)
Change the numbers in PARAMETERS (sheet thickness, sheet size, bin height) and re-run.
"""
import math, pathlib
import ezdxf
import shapely.geometry as sgeom
import shapely.geometry.polygon
from ezdxf.addons import text2path
from ezdxf import path as ezpath
from ezdxf.fonts import fonts

# ---------------- PARAMETERS ----------------
T = 3.0            # wood / acrylic thickness (mm). Change to 5.0 if you get 5 mm sheets.
KERF = 0.25        # makes notches this much narrower so finger joints are snug. Raise if loose. (0.15 tested loose, 28 Nov)
KERF_TEST_VALUES = (0.20, 0.25, 0.30, 0.35)   # pairs in joint_test_tightness_set.dxf
# Laser sheets in cutting order (same parts, same sizes; only grouped by priority).
# 1 = the working demo (tray in WOOD: opaque and lighter for the servo), 2 = the open-front body, 3 = only if time allows.
PRIORITY_GROUPS = [
    ("1_CORE_wood",       ["base", "divider_full", "divider_half", "tray_round"]),
    ("2_BODY_wood",       ["back", "side_left", "side_right", "ceiling", "front_top_strip", "front_lip_strip"]),
    ("3_OPTIONAL_wood",   ["lid"]),
    ("3_OPTIONAL_acrylic", ["door_clear", "funnel_front", "funnel_back", "funnel_left", "funnel_right",
                            "sign_deposit", "sign_recyclables", "sign_general"]),
]
SHEET_W, SHEET_H = 980.0, 680.0   # laser bed / sheet size for the layout files

W = 330.0          # outer width  (left-right)
DEPTH = 330.0      # outer depth  (front-back, without the door)
H = 770.0          # outer height. Short version: H = 600 and LIP_TOP = 180
BAY = 60.0         # electronics bay under the lid (ESP32 + phone live here)
LIP_TOP = 240.0    # depth from the top to the bottom of the front opening
LIP_H = 40.0       # front strip under the opening
FUNNEL_DROP = 80.0 # funnel height (45 degree walls)
FUNNEL_EXIT = 160.0
TRAY_D = 240.0
TRAY_GAP = 95.0    # funnel exit -> tray underside

# mechanism stack (must match make_stl.py)
PLATE_ABOVE_AXIS, AXIS_Z, BASE_T = 15.0, 29.0, 5.0
CAP_TOTAL, CAP_SLOT = 41.0 + 12.2, 20.0
DIV_DROP = 15.0        # divider is this much lower away from the cap, so the tilted tray clears it
CAP_HALF = 28.0        # half-width of the raised part that plugs into the cap
TURN_X_OFFSET = 20.25   # tray centre to cheek A outer face is 25.25 mm (see make_stl.py)

OUT = pathlib.Path(__file__).parent / "dxf"

# ---------------- derived ----------------
WI = W - 2 * T                      # interior width
DI = DEPTH - T                      # interior depth (door is outside)
FUNNEL_BOTTOM = LIP_TOP + FUNNEL_DROP
TRAY_DEPTH = FUNNEL_BOTTOM + TRAY_GAP              # tray underside, measured from the top
AXIS_DEPTH = TRAY_DEPTH + PLATE_ABOVE_AXIS
CAP_BOTTOM_DEPTH = AXIS_DEPTH + AXIS_Z + 0.5 + CAP_TOTAL
DIV_TOP_DEPTH = CAP_BOTTOM_DEPTH - CAP_SLOT
DIV_H = H - DIV_TOP_DEPTH - T                       # divider height standing on the base
DOOR_H = H - (LIP_TOP + LIP_H)


# ---------------- drawing helpers ----------------
def new_doc():
    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.MM
    doc.layers.add("CUT", color=1)
    doc.layers.add("ENGRAVE", color=5)
    return doc


class Part:
    def __init__(self, name, material):
        self.name, self.material = name, material
        self.cut, self.engrave, self.circles, self.texts = [], [], [], []   # polylines / (cx,cy,r,layer) / (str,x,y,h,layer)

    def bbox(self):
        pts = [p for pl in self.cut for p in pl] + [(c[0] - c[2], c[1] - c[2]) for c in self.circles] + [(c[0] + c[2], c[1] + c[2]) for c in self.circles]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    def draw(self, msp, dx=0.0, dy=0.0):
        for pl in self.cut:
            msp.add_lwpolyline([(x + dx, y + dy) for x, y in pl], close=True, dxfattribs={"layer": "CUT"})
        for pl in self.engrave:
            msp.add_lwpolyline([(x + dx, y + dy) for x, y in pl], close=False, dxfattribs={"layer": "ENGRAVE"})
        for cx, cy, r, layer in self.circles:
            msp.add_circle((cx + dx, cy + dy), r, dxfattribs={"layer": layer})
        for t in self.texts:
            s, x, y, h, layer = t[:5]
            add_text_paths(msp, s, x + dx, y + dy, h, layer, t[5] if len(t) > 5 else 0.0)


FONT = fonts.FontFace(family="Arial", weight=700)

def add_text_paths(msp, s, x, y, h, layer, angle=0.0):
    """Text converted to outlines so every laser program can read it."""
    try:
        paths = text2path.make_paths_from_str(s, FONT, size=h, align=text2path.TextEntityAlignment.MIDDLE_CENTER)
        for p in paths:
            p = p.transform(ezdxf.math.Matrix44.z_rotate(math.radians(angle)) @ ezdxf.math.Matrix44.translate(x, y, 0))
            ezpath.render_lwpolylines(msp, [p], distance=0.1, dxfattribs={"layer": layer})
    except Exception:
        msp.add_text(s, height=h, dxfattribs={"layer": layer}).set_placement((x, y), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)


def finger_count(length, target=25.0):
    n = max(3, int(round(length / target)))
    return n if n % 2 == 1 else n + 1


def edge(p0, p1, mode, n=None):
    """Points along an edge p0->p1 (exclusive of p1). Notches go to the LEFT of travel
    (into the panel, for a counter-clockwise outline). mode: 'plain', 'even', 'odd'."""
    (x0, y0), (x1, y1) = p0, p1
    L = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    nx, ny = -uy, ux                      # inward normal for CCW outline
    if mode == "plain":
        return [p0]
    n = n or finger_count(L)
    seg = L / n
    pts = [p0]
    for i in range(n):
        notch = (i % 2 == 0) if mode == "even" else (i % 2 == 1)
        if not notch:
            continue
        a = i * seg + (KERF / 2 if i > 0 else 0)
        b = (i + 1) * seg - (KERF / 2 if i < n - 1 else 0)
        A = (x0 + ux * a, y0 + uy * a)
        Bp = (x0 + ux * b, y0 + uy * b)
        pts += [A, (A[0] + nx * T, A[1] + ny * T), (Bp[0] + nx * T, Bp[1] + ny * T), Bp]
    return pts


def panel(name, material, w, h, modes):
    """Rectangle w x h, CCW from bottom-left. modes = (bottom, right, top, left).
    Built as rectangle minus notch rectangles, so two notches meeting at a corner
    merge cleanly instead of making the outline cross itself."""
    p = Part(name, material)
    c = [(0, 0), (w, 0), (w, h), (0, h)]
    shape = sgeom.box(0, 0, w, h)
    for i in range(4):
        pts = edge(c[i], c[(i + 1) % 4], modes[i])[1:]
        for k in range(0, len(pts), 4):            # each notch is 4 points: A, A+in, B+in, B
            shape = shape.difference(sgeom.Polygon(pts[k:k + 4]).buffer(1e-9, join_style=2))
    shape = sgeom.polygon.orient(shape, 1.0)
    p.cut.append(simplify([(round(x, 4), round(y, 4)) for x, y in list(shape.exterior.coords)[:-1]]))
    return p


def simplify(pts):
    """Drop duplicate points and points lying on a straight line between their neighbours
    (this also removes the zero-width 'spike' where a corner notch starts), so every
    outline is a clean, non-overlapping loop."""
    pts = list(pts)
    changed = True
    while changed and len(pts) > 3:
        changed = False
        for i in range(len(pts)):
            a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
            cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            if math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-6 or abs(cross) < 1e-6:
                del pts[i]
                changed = True
                break
    return pts


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def guide(p, y, x0, x1, label=None, h=6):
    """Engraved horizontal guide line on a wall (y measured from the panel bottom)."""
    p.engrave.append([(x0, y), (x1, y)])
    if label:
        p.texts.append((label, x0 + 6 + len(label) * h * 0.32, y + h * 0.9, h, "ENGRAVE"))


# ---------------- parts ----------------
def depth_to_y(d):   # wall panels are drawn with y=0 at the bottom
    return H - d


def make_parts():
    parts = []
    # back: sides join on left/right (even), base on bottom (odd)
    back = panel("back", "wood", W, H, ("odd", "even", "plain", "even"))
    for d, lab in ((BAY, "ceiling (glue under)"), (FUNNEL_BOTTOM, "funnel bottom"), (DIV_TOP_DEPTH, "divider top")):
        guide(back, depth_to_y(d), 20, W - 20, lab)
    back.circles.append((W - 40, depth_to_y(BAY / 2), 10, "CUT"))   # cable hole into the electronics bay
    parts.append(back)

    for side in ("left", "right"):
        # drawn looking at the OUTSIDE face; back edge is on the right for "left", on the left for "right"
        modes = ("odd", "odd", "plain", "plain") if side == "left" else ("odd", "plain", "plain", "odd")
        sp = panel(f"side_{side}", "wood", DEPTH, H, modes)
        x_front = 0 if side == "left" else DEPTH
        sign = 1 if side == "left" else -1
        for d, lab in ((BAY, "ceiling"), (LIP_TOP, "opening bottom / funnel top"), (FUNNEL_BOTTOM, "funnel bottom"),
                       (TRAY_DEPTH, "tray (level)"), (DIV_TOP_DEPTH, "divider top")):
            guide(sp, depth_to_y(d), 20, DEPTH - 20, lab)
        # front opening marker (no cut: the opening is between the lid bay and the lip strip)
        parts.append(sp)

    parts.append(panel("base", "wood", W, DEPTH, ("plain", "even", "even", "even")))

    ceiling = Part("ceiling", "wood"); ceiling.cut.append(rect(0, 0, WI, DI))
    ceiling.circles += [(WI - 30, DI - 30, 10, "CUT"), (WI / 2, DI / 2, 25, "CUT")]   # camera hole: phone sits on the ceiling, lens over it
    ceiling.texts.append(("phone lens over this hole", WI / 2, DI / 2 - 36, 7, "ENGRAVE"))
    parts.append(ceiling)

    lid = Part("lid", "wood"); lid.cut.append(rect(0, 0, W + 12, DEPTH + 12))
    a = 120; cx, cy = (W + 12) / 2, (DEPTH + 12) / 2
    lid.engrave.append(rect(cx - a / 2, cy - a / 2, cx + a / 2, cy + a / 2) + [(cx - a / 2, cy - a / 2)])
    lid.texts.append(("ASHTRAY", cx, cy, 12, "ENGRAVE"))
    lid.texts.append(("SortLah", cx, cy - a / 2 - 22, 16, "ENGRAVE"))
    parts.append(lid)

    top_strip = Part("front_top_strip", "wood"); top_strip.cut.append(rect(0, 0, WI, BAY)); parts.append(top_strip)
    lip = Part("front_lip_strip", "wood"); lip.cut.append(rect(0, 0, WI, LIP_H)); parts.append(lip)

    # T-divider: full panel (left-right, mid-depth) with 2 slots; half panel (front-back) with 2 tongues
    low = DIV_H - DIV_DROP; c0, c1 = WI / 2 - CAP_HALF, WI / 2 + CAP_HALF
    full = Part("divider_full", "wood")
    full.cut.append([(0, 0), (WI, 0), (WI, low), (c1, low), (c1, DIV_H), (c0, DIV_H), (c0, low), (0, low)])
    tong_h = 30
    for yc in (DIV_H * 0.3, DIV_H * 0.7):
        full.cut.append(rect(WI / 2 - (T + 0.2) / 2, yc - (tong_h + 0.4) / 2, WI / 2 + (T + 0.2) / 2, yc + (tong_h + 0.4) / 2))
    full.texts.append(("DIVIDER (full) - front face", WI / 2, DIV_H - 14, 7, "ENGRAVE"))
    parts.append(full)
    half_len = DI / 2 - T / 2
    hp = [(0, 0), (half_len, 0)]
    y_marks = sorted([DIV_H * 0.3 - tong_h / 2, DIV_H * 0.3 + tong_h / 2, DIV_H * 0.7 - tong_h / 2, DIV_H * 0.7 + tong_h / 2])
    hp += [(half_len, y_marks[0]), (half_len + T, y_marks[0]), (half_len + T, y_marks[1]), (half_len, y_marks[1]),
           (half_len, y_marks[2]), (half_len + T, y_marks[2]), (half_len + T, y_marks[3]), (half_len, y_marks[3]),
           (half_len, DIV_H), (half_len - CAP_HALF, DIV_H), (half_len - CAP_HALF, DIV_H - DIV_DROP), (0, DIV_H - DIV_DROP)]
    half = Part("divider_half", "wood"); half.cut.append(hp)
    half.texts.append(("DIVIDER (half) - front edge here", half_len / 2, DIV_H - 14, 6, "ENGRAVE"))
    parts.append(half)

    # acrylic
    door = Part("door_clear", "acrylic"); door.cut.append(rect(0, 0, W, DOOR_H))
    door.circles.append((W - 30, DOOR_H - 30, 12, "CUT"))   # finger hole
    parts.append(door)

    tray = Part("tray_round", "acrylic")
    r = TRAY_D / 2
    tray.circles.append((r, r, r, "CUT"))
    # (no dot grid: it served no purpose and cost laser time; the camera side of the tray stays plain)
    # glue outlines for the two cradle cheeks (axis runs along x through the centre)
    a0, a1 = -16 - TURN_X_OFFSET, 0 - TURN_X_OFFSET        # cheek A pad
    b0, b1 = 41.5 - TURN_X_OFFSET, 56.0 - TURN_X_OFFSET    # cheek B pad
    for x0, x1 in ((a0, a1), (b0, b1)):
        tray.engrave.append(rect(r + x0, r - 15, r + x1, r + 15) + [(r + x0, r - 15)])
    tray.engrave.append([(r - r + 8, r), (r + r - 8, r)])  # tilt axis line
    tray.texts.append(("glue A (horn side)", r + (a0 + a1) / 2, r + 24, 5, "ENGRAVE"))
    tray.texts.append(("glue B (screw side)", r + (b0 + b1) / 2, r + 24, 5, "ENGRAVE"))
    tray.texts.append(("tilt axis: cheeks go under these boxes", r, r - 8, 5, "ENGRAVE"))
    tray.circles.append((r, r + r - 10, 1.7, "CUT"))         # rubber-band hole
    parts.append(tray)

    # funnel: 4 trapezoids (45 degree walls)
    for name, top_len in (("funnel_front", WI), ("funnel_back", WI), ("funnel_left", DI), ("funnel_right", DI)):
        inset = (top_len - FUNNEL_EXIT) / 2
        other_inset = ((DI if top_len == WI else WI) - FUNNEL_EXIT) / 2
        slant = math.hypot(other_inset, FUNNEL_DROP)
        f = Part(name, "acrylic")
        f.cut.append([(0, slant), (top_len, slant), (top_len - inset, 0), (inset, 0)])
        parts.append(f)

    for label, sub in (("DEPOSIT", "cans + bottles  10c"), ("RECYCLABLES", "clean & dry"), ("GENERAL", "everything else")):
        s = Part(f"sign_{label.lower()}", "acrylic"); s.cut.append(rect(0, 0, 120, 40))
        s.texts.append((label, 60, 25, 11, "ENGRAVE")); s.texts.append((sub, 60, 10, 6, "ENGRAVE"))
        parts.append(s)

    # 5-minute joint test: the same 75 mm toothed edge on both pieces, same finger size (25 mm) as the real walls.
    # A has notch-tab-notch, B has tab-notch-tab, so they push together into an L.
    parts.append(panel("joint_test_A", "wood", 40, 75, ("plain", "even", "plain", "plain")))
    parts.append(panel("joint_test_B", "wood", 40, 75, ("plain", "odd", "plain", "plain")))
    return parts


def layout(items):
    """Simple shelf packing onto SHEET_W x SHEET_H sheets (6 mm gaps)."""
    gap = 6.0
    items = list(items)
    items.sort(key=lambda p: -((p.bbox()[2] - p.bbox()[0]) * (p.bbox()[3] - p.bbox()[1])))
    sheets = []   # each: {"shelves": [[y, h, x_used]], "next_y": float, "items": [...]}
    for p in items:
        x0, y0, x1, y1 = p.bbox()
        options = [(x1 - x0, y1 - y0, False), (y1 - y0, x1 - x0, True)]
        options = [o for o in options if o[0] <= SHEET_W - 2 * gap and o[1] <= SHEET_H - 2 * gap]
        if not options:
            raise SystemExit(f"{p.name} does not fit a {SHEET_W:.0f} x {SHEET_H:.0f} sheet. Lower H or use bigger sheets.")
        placed = False
        for s in sheets:
            for w, h, rot in options:
                for sh in s["shelves"]:                      # existing shelf with room
                    if h <= sh[1] and sh[2] + w <= SHEET_W - gap:
                        s["items"].append((p, sh[2], sh[0], rot)); sh[2] += w + gap; placed = True; break
                if placed: break
                if s["next_y"] + h <= SHEET_H - gap:         # open a new shelf
                    s["shelves"].append([s["next_y"], h, gap + w + gap]); s["items"].append((p, gap, s["next_y"], rot))
                    s["next_y"] += h + gap; placed = True; break
            if placed: break
        if not placed:
            w, h, rot = min(options, key=lambda o: o[1])
            sheets.append({"shelves": [[gap, h, gap + w + gap]], "next_y": gap + h + gap, "items": [(p, gap, gap, rot)]})
    return [s["items"] for s in sheets]


def rotated(p):
    q = Part(p.name, p.material)
    x0, y0, x1, y1 = p.bbox()
    f = lambda x, y: (y - y0, (x1 - x0) - (x - x0))
    q.cut = [[f(*pt) for pt in pl] for pl in p.cut]
    q.engrave = [[f(*pt) for pt in pl] for pl in p.engrave]
    q.circles = [(*f(c[0], c[1]), c[2], c[3]) for c in p.circles]
    q.texts = [(t[0], *f(t[1], t[2]), t[3], t[4], (t[5] if len(t) > 5 else 0.0) - 90.0) for t in p.texts]
    return q


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.dxf"):
        old.unlink()
    parts = make_parts()
    for p in parts:
        doc = new_doc(); x0, y0, _, _ = p.bbox(); p.draw(doc.modelspace(), -x0, -y0)
        doc.saveas(OUT / f"{p.name}.dxf")
    # tightness test: 4 joint pairs at 4 KERF values in one small file; the best-fitting pair's number becomes KERF
    doc = new_doc(); msp = doc.modelspace(); main_kerf = KERF
    for j, k in enumerate(KERF_TEST_VALUES):
        KERF = k
        for row, (nm, mode) in enumerate((("A", "even"), ("B", "odd"))):
            pc = panel(f"kerf_{k}_{nm}", "wood", 40, 75, ("plain", mode, "plain", "plain"))
            pc.texts.append((f"{k:.2f} {nm}", 18, 37, 6, "ENGRAVE"))
            pc.draw(msp, j * 55, row * 85)
    KERF = main_kerf
    doc.saveas(OUT / "joint_test_tightness_set.dxf")
    # sheets in CUTTING ORDER: everything the working demo needs comes off the laser first
    by_name = {p.name: p for p in parts if not p.name.startswith("joint_test")}
    assigned = [n for _, names in PRIORITY_GROUPS for n in names]
    missing = sorted(set(by_name) - set(assigned)); extra = sorted(set(assigned) - set(by_name))
    dup = sorted({n for n in assigned if assigned.count(n) > 1})
    if missing or extra or dup:
        raise SystemExit(f"PRIORITY_GROUPS wrong: missing {missing}, unknown {extra}, twice {dup}")
    summary = []
    for group, names in PRIORITY_GROUPS:
        sheets = layout([by_name[n] for n in names])
        for i, sheet in enumerate(sheets, 1):
            doc = new_doc(); msp = doc.modelspace()
            msp.add_lwpolyline(rect(0, 0, SHEET_W, SHEET_H), close=True, dxfattribs={"layer": "ENGRAVE", "linetype": "DASHED"})
            for p, x, y, rot in sheet:
                q = rotated(p) if rot else p
                bx0, by0, _, _ = q.bbox(); q.draw(msp, x - bx0, y - by0)
            fn = f"SHEET_{group}" + (f"_{i}" if len(sheets) > 1 else "") + ".dxf"; doc.saveas(OUT / fn)
            summary.append(f"{fn}: " + ", ".join(p.name for p, *_ in sheet))
    print(f"T={T}  H={H}  tray underside {TRAY_DEPTH:.0f} mm from top, divider height {DIV_H:.0f} mm, door {W:.0f} x {DOOR_H:.0f}")
    print("\n".join(summary))
