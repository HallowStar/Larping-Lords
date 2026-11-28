"""
SortLah 3D-printed parts generator (STL).
Run:  python make_stl.py     ->  writes cad/stl/*.stl

All sizes in mm. Change the numbers in PARAMETERS and re-run.
Coordinates used while designing ("bracket frame"):
  X = along the tilt axis, Z = up, tilt axis at (y=0, z=AXIS_Z),
  bracket base bottom at z=0, turn axis is vertical at x=TURN_X, y=0.
"""
import math, pathlib
import numpy as np
import trimesh
from trimesh.creation import box as _box, cylinder as _cyl

# ---------------- PARAMETERS ----------------
T_SHEET = 3.0        # laser sheet thickness used for the T-divider (mm)
FIT = 0.4            # extra clearance for slots / pockets (mm)

# SG90 servo (measure yours with a ruler and adjust if the fit test is tight)
SERVO_L = 23.0       # body length along the tabs
SERVO_W = 12.4       # body width
TAB_Z = 15.8         # body bottom -> underside of mounting tabs
TAB_T = 2.6          # tab thickness
TAB_SPAN = 32.3      # tab tip to tab tip
HOLE_SP = 27.8       # mounting hole centre to centre
SHAFT_OFF = 6.0      # shaft centre -> nearest end of body
HORN_FACE = 30.5     # body bottom -> outer face of the horn arm (horn fitted)
HORN_LEN, HORN_W, HORN_RECESS = 36.0, 7.4, 2.0   # double-arm horn pocket

M3 = 3.4             # M3 screw clearance hole (sensor clip only)
PIN_D = 5.0          # printed pivot pin diameter (no M3 screw in the kit)
PIN_HOLE = 5.6       # hole the pin passes through (cheek turns freely on it)
PILOT = 2.1          # pilot hole for the small self-tapping servo screws (1.8 printed too tight)
AXIS_Z = 29.0        # tilt axis height above bracket base bottom
BASE_T = 5.0         # bracket base thickness
PLATE_ABOVE_AXIS = 15.0  # tray underside height above the tilt axis
TRAY_D, TRAY_T = 240.0, 3.0
TILT_MAX = 50        # degrees each way (used only for the clearance check)

OUT = pathlib.Path(__file__).parent / "stl"

# ---------------- helpers ----------------
def B(x0, x1, y0, y1, z0, z1):
    m = _box(extents=[x1 - x0, y1 - y0, z1 - z0])
    m.apply_translation([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    return m

def CZ(cx, cy, z0, z1, r, n=64):
    m = _cyl(radius=r, height=z1 - z0, sections=n)
    m.apply_translation([cx, cy, (z0 + z1) / 2])
    return m

def CX(x0, x1, cy, cz, r, n=48):
    m = _cyl(radius=r, height=x1 - x0, sections=n)
    m.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
    m.apply_translation([(x0 + x1) / 2, cy, cz])
    return m

def ring(cx, cy, z0, z1, r_in, r_out):
    return CZ(cx, cy, z0, z1, r_out).difference(CZ(cx, cy, z0 - 1, z1 + 1, r_in), engine="manifold")

def stadium_x(x_c, y_c, z0, z1, length, width):
    """Rounded slot along X (flat on Z)."""
    r = width / 2
    core = B(x_c - length / 2 + r, x_c + length / 2 - r, y_c - r, y_c + r, z0, z1)
    return trimesh.boolean.union([core, CZ(x_c - length / 2 + r, y_c, z0, z1, r), CZ(x_c + length / 2 - r, y_c, z0, z1, r)], engine="manifold")

def U(*ms):
    return trimesh.boolean.union(list(ms), engine="manifold")

def D(a, *ms):
    return trimesh.boolean.difference([a] + list(ms), engine="manifold")

# Derived servo geometry (servo lying along X, shaft pointing -X, horn face at x=0)
X_TAB_UNDER = HORN_FACE - TAB_Z            # 14.7: tab underside plane
X_BODY_BOTTOM = HORN_FACE                  # 30.5
BODY_Z0 = AXIS_Z - (SERVO_L - SHAFT_OFF)   # body extends below the axis
BODY_Z1 = AXIS_Z + SHAFT_OFF
BODY_ZC = (BODY_Z0 + BODY_Z1) / 2
UP_X0, UP_X1 = X_TAB_UNDER, X_TAB_UNDER + 4.0        # tab upright
PIN_X0, PIN_X1 = X_BODY_BOTTOM + 6.0, X_BODY_BOTTOM + 10.0
CHEEK_B_X0 = PIN_X1 + 1.0
CHEEK_B_X1 = CHEEK_B_X0 + 4.0
TURN_X = ((-5.0) + CHEEK_B_X1) / 2          # tray centre / turn axis
PLATE_Z = AXIS_Z + PLATE_ABOVE_AXIS          # tray underside


# ---------------- part 1: CAP + COLLAR (holds SG90 #2 upright on the T-divider) ----------------
def make_cap():
    slot_d, bridge, pocket = 20.0, 4.0, 17.0
    top = slot_d + bridge + pocket                       # = tab underside level
    bx0 = -SHAFT_OFF - FIT / 2 - 0.1
    bx1 = SERVO_L - SHAFT_OFF + FIT / 2 + 0.1
    ts = (T_SHEET + FIT) / 2
    housing = B(bx0 - 3, bx1 + 3, -(SERVO_W + FIT) / 2 - 3, (SERVO_W + FIT) / 2 + 3, slot_d, top)
    tube = ring(0, 0, slot_d, top, 23.0, 27.0)
    floor = CZ(0, 0, slot_d, slot_d + bridge, 27.0)
    legs = U(B(-27, 27, -ts - 3, ts + 3, 0, slot_d + 1), B(-ts - 3, ts + 3, -27, 0, 0, slot_d + 1))
    blk = U(housing, tube, floor, legs)
    pocket_cut = B(bx0, bx1, -(SERVO_W + FIT) / 2 - 0.1, (SERVO_W + FIT) / 2 + 0.1, top - pocket, top + 1)
    wire = B(bx1 - 6, bx1, (SERVO_W + FIT) / 2, 29, top - pocket, top + 1)      # wire exit to +Y side
    full_slot = B(-29, 29, -(T_SHEET + FIT) / 2, (T_SHEET + FIT) / 2, -1, slot_d)
    half_slot = B(-(T_SHEET + FIT) / 2, (T_SHEET + FIT) / 2, -29, 0, -1, slot_d)
    xc = SERVO_L / 2 - SHAFT_OFF
    holes = [CZ(xc + s * HOLE_SP / 2, 0, top - 8, top + 1, PILOT / 2) for s in (-1, 1)]
    collar = ring(0, 0, top, top + 12.2, 23.0, 27.0)
    return D(U(blk, collar), pocket_cut, wire, full_slot, half_slot, *holes)


# ---------------- part 2: TILT BRACKET (sits on SG90 #2's horn, holds SG90 #1 + pivot screw) ----------------
def make_bracket():
    base = B(-10, 52, -28, 28, 0, BASE_T)
    # tab upright: wide below the axis, narrow above (stays inside the tray's sweep radius)
    up_low = B(UP_X0, UP_X1, -12, 12, BASE_T, AXIS_Z)
    up_high = U(B(UP_X0, UP_X1, -11, 11, AXIS_Z - 1, AXIS_Z + 6.5),
                B(UP_X0, UP_X1, -8, 8, AXIS_Z + 6.5, AXIS_Z + 12))
    window = B(UP_X0 - 1, UP_X1 + 1, -(SERVO_W + FIT) / 2 - 0.1, (SERVO_W + FIT) / 2 + 0.1, BODY_Z0 - FIT / 2, BODY_Z1 + FIT / 2)
    tab_holes = [CX(UP_X0 - 1, UP_X1 + 1, 0, BODY_ZC + s * HOLE_SP / 2, PILOT / 2) for s in (-1, 1)]
    # pin upright with a vertical slot for the printed pivot pin (line it up with the servo shaft, then hot-glue)
    pin_low = B(PIN_X0, PIN_X1, -10, 10, BASE_T, AXIS_Z)
    pin_high = B(PIN_X0, PIN_X1, -7, 7, AXIS_Z - 1, AXIS_Z + 8)
    pin_slot = U(B(PIN_X0 - 1, PIN_X1 + 1, -PIN_HOLE / 2, PIN_HOLE / 2, AXIS_Z - 2, AXIS_Z + 2),
                 CX(PIN_X0 - 1, PIN_X1 + 1, 0, AXIS_Z - 2, PIN_HOLE / 2), CX(PIN_X0 - 1, PIN_X1 + 1, 0, AXIS_Z + 2, PIN_HOLE / 2))
    # underside: pocket for SG90 #2's double-arm horn + its centre screw head
    horn = stadium_x(TURN_X, 0, -1, HORN_RECESS, HORN_LEN, HORN_W)
    screw_head = CZ(TURN_X, 0, -1, HORN_RECESS + 2.0, 3.2)
    # rubber-band notches on both long edges
    notches = [B(TURN_X - 2, TURN_X + 2, s * 28 - 3, s * 28 + 3, -1, BASE_T + 1) for s in (-1, 1)]
    body = U(base, up_low, up_high, pin_low, pin_high)
    return D(body, window, *tab_holes, pin_slot, horn, screw_head, *notches)


# ---------------- part 3a/3b: TRAY CRADLE cheeks (glued under the tray) ----------------
def make_cheek_a():
    web = B(-5, 0, -19, 19, AXIS_Z - 9, PLATE_Z - 3)
    pad = B(-16, 0, -15, 15, PLATE_Z - 3, PLATE_Z)
    horn = B(-HORN_RECESS, 1, -HORN_LEN / 2, HORN_LEN / 2, AXIS_Z - HORN_W / 2, AXIS_Z + HORN_W / 2)
    screw = CX(-6, 1, 0, AXIS_Z, 3.25)
    return D(U(web, pad), horn, screw)

def make_cheek_b():
    web = B(CHEEK_B_X0, CHEEK_B_X1, -9, 9, AXIS_Z - 8, PLATE_Z - 3)
    pad = B(CHEEK_B_X0, CHEEK_B_X1 + 10.5, -15, 15, PLATE_Z - 3, PLATE_Z)
    hole = CX(CHEEK_B_X0 - 1, CHEEK_B_X1 + 1, 0, AXIS_Z, PIN_HOLE / 2)
    return D(U(web, pad), hole)


# ---------------- part 5: PIVOT PIN (replaces the M3 screw; print 2, one spare) ----------------
def make_pin():
    """Pushed in from outside cheek B, through cheek B and the bracket's pin upright.
    Hot-glue it to the upright; cheek B (and the tray) turns on it."""
    shaft = CX(PIN_X0 - 2.0, CHEEK_B_X1 + 0.6, 0, AXIS_Z, PIN_D / 2)
    head = CX(CHEEK_B_X1 + 0.6, CHEEK_B_X1 + 2.6, 0, AXIS_Z, 4.5)
    return U(shaft, head)


# ---------------- part 4: SENSOR CLIP (L-bracket, print 3) ----------------
def make_clip():
    upright = B(-15, 15, 0, 3, 0, 28)
    flange = B(-15, 15, -16, 0, 0, 3)
    slots = [B(x - M3 / 2, x + M3 / 2, -1, 4, 12, 22) for x in (-8, 8)]
    ends = []
    for x in (-8, 8):
        for z in (12, 22):
            c = _cyl(radius=M3 / 2, height=5, sections=32)
            c.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
            c.apply_translation([x, 1.5, z])
            ends.append(c)
    holes = [CZ(x, -9, -1, 4, M3 / 2) for x in (-8, 8)]
    return D(U(upright, flange), *slots, *ends, *holes)


# ---------------- part 0: FIT TEST (print this first, ~10 min) ----------------
def make_fit_test():
    plate = B(-32, 32, -20, 20, 0, 4)
    window = B(-(SERVO_L + FIT) / 2, (SERVO_L + FIT) / 2, -(SERVO_W + FIT) / 2, (SERVO_W + FIT) / 2, -1, 5)
    holes = [CZ(s * HOLE_SP / 2, 0, -1, 5, PILOT / 2) for s in (-1, 1)]
    horn = B(-27.7 - 0.0, -27.7 + HORN_W, -HORN_LEN / 2 + 2, HORN_LEN / 2 - 2, 4 - HORN_RECESS, 5)  # partial horn pocket
    m3 = CZ(26, 0, -1, 5, PIN_HOLE / 2)
    sheet_slot = B(20 - (T_SHEET + FIT) / 2, 20 + (T_SHEET + FIT) / 2, 10, 21, -1, 5)
    return D(plate, window, *holes, horn, m3, sheet_slot)


def orient_for_print(m, name):
    """Rotate parts so their best face is on the print bed, then drop to z=0."""
    m = m.copy()
    if name == "cheek_a":   # recess face (x=0) down
        m.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [0, 1, 0]))
    if name == "cheek_b":   # outer web face down
        m.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
    if name == "5_pivot_pin":   # head down on the bed, shaft pointing up
        m.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
    if name == "1_cap_collar":   # upside down: collar ring on the bed, legs up (no supports needed)
        m.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [1, 0, 0]))
    b = m.bounds
    m.apply_translation([-(b[0][0] + b[1][0]) / 2, -(b[0][1] + b[1][1]) / 2, -b[0][2]])
    return m


PARTS = {
    "0_fit_test": make_fit_test,
    "1_cap_collar": make_cap,
    "2_tilt_bracket": make_bracket,
    "3a_cradle_cheek_horn": make_cheek_a,
    "3b_cradle_cheek_pin": make_cheek_b,
    "4_sensor_clip": make_clip,
    "5_pivot_pin": make_pin,
}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in PARTS.items():
        m = fn()
        key = "cheek_a" if "cheek_horn" in name else "cheek_b" if "cheek_pin" in name else name
        p = orient_for_print(m, key)
        p.export(OUT / f"{name}.stl")
        ext = p.extents
        print(f"{name:24s} watertight={p.is_watertight}  size={ext[0]:.1f} x {ext[1]:.1f} x {ext[2]:.1f} mm  vol={p.volume/1000:.1f} cm3")
