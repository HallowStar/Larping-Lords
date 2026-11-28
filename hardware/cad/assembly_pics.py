"""Renders the SortLah assembly-guide step pictures from the real part geometry.
usage: python assembly_pics.py <cad_dir> <out_dir>   (e.g. python assembly_pics.py . ../assembly)"""
import sys, math, pathlib
cad = pathlib.Path(sys.argv[1]); out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(cad))
import numpy as np, trimesh, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import make_stl as S
import check_assembly as CA

NEW = "#E8891C"; WOOD = "#C9A46A"; PRINT = "#8C8C86"; SERVO = "#3B6FB5"; ARM = "#F4F4F0"; ACRYL = "#9FC3E0"; DARK = "#333333"
T = trimesh.transformations

def moved(m, R=None, t=(0, 0, 0)):
    m = m.copy()
    if R is not None: m.apply_transform(R)
    m.apply_translation(t); return m

def render(items, fname, title, elev=20, azim=-55, labels=(), size=(6.4, 5.4), lim=None, tight=True):
    """items: list of (mesh, color, alpha). All faces in one collection so depth sorting is per face."""
    tris, cols = [], []
    light = np.array([0.35, -0.55, 0.75]); light /= np.linalg.norm(light)
    for m, c, a in items:
        t = m.vertices[m.faces]; n = m.face_normals
        shade = 0.55 + 0.45 * np.clip(n @ light, 0, 1)
        rgb = np.array(matplotlib.colors.to_rgb(c))
        cc = np.clip(rgb[None, :] * shade[:, None], 0, 1)
        tris.append(t); cols.append(np.hstack([cc, np.full((len(t), 1), a)]))
    tris = np.vstack(tris); cols = np.vstack(cols)
    fig = plt.figure(figsize=size, dpi=130); ax = fig.add_subplot(111, projection="3d")
    ax.add_collection3d(Poly3DCollection(tris, facecolors=cols, edgecolor="none"))
    pts = tris.reshape(-1, 3) if lim is None else np.array(lim)
    c = (pts.max(0) + pts.min(0)) / 2; r = (pts.max(0) - pts.min(0)).max() / 2 * 0.92
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
    ax.view_init(elev=elev, azim=azim); ax.set_axis_off()
    for (x, y, z, txt) in labels:
        ax.text(x, y, z, txt, fontsize=9, color="#111", weight="bold",
                bbox=dict(fc="white", ec="#999", lw=0.6, boxstyle="round,pad=0.25", alpha=0.9))
    fig.subplots_adjust(0, 0, 1, 1)
    fig.savefig(out / fname, facecolor="white", **({"bbox_inches": "tight", "pad_inches": 0.05} if tight else {})); plt.close(fig)
    print("wrote", fname)

# ---------------- mechanism parts in the bracket frame (x = tilt axis, front = +x at the 90 deg fitting pose) ----------------
Rz90 = T.rotation_matrix(math.pi / 2, [0, 0, 1])
CAP_DZ = -0.5 - (41.0 + 12.2)
def capframe(m): return moved(m, Rz90, (S.TURN_X, 0, CAP_DZ))

cap = capframe(S.make_cap())
b0 = 25.2
servo2 = capframe(S.U(S.B(-S.SHAFT_OFF, S.SERVO_L - S.SHAFT_OFF, -S.SERVO_W / 2, S.SERVO_W / 2, b0, b0 + 22.7),
                      S.B(5.5 - S.TAB_SPAN / 2, 5.5 + S.TAB_SPAN / 2, -S.SERVO_W / 2, S.SERVO_W / 2, 41.0, 41.0 + S.TAB_T),
                      S.CZ(0, 0, b0 + 22.7, b0 + 26.5, 5.8), S.CZ(0, 0, b0 + 26.5, 52.0, 2.4)))
arm2 = moved(S.stadium_x(S.TURN_X, 0, 0.2, 1.8, S.HORN_LEN - 1, S.HORN_W - 0.8))
bracket = S.make_bracket()
servo1 = CA.servo_dummy_lying()
arm1 = S.B(-1.8, -0.2, -S.HORN_LEN / 2 + 0.5, S.HORN_LEN / 2 - 0.5, S.AXIS_Z - S.HORN_W / 2 + 0.4, S.AXIS_Z + S.HORN_W / 2 - 0.4)
cheekA = S.make_cheek_a(); cheekB = S.make_cheek_b(); pin = S.make_pin(); tray = CA.tray()
# divider stub: full panel left-right (world y), half panel to the front (world +x); raised middle goes into the cap legs
top_hi = CAP_DZ + 20.0; top_lo = top_hi - 15.0; bot = top_hi - 110
div = S.U(S.B(S.TURN_X - 1.5, S.TURN_X + 1.5, -120, 120, bot, top_lo), S.B(S.TURN_X - 1.5, S.TURN_X + 1.5, -28, 28, top_lo - 1, top_hi),
          S.B(S.TURN_X, S.TURN_X + 120, -1.5, 1.5, bot, top_lo), S.B(S.TURN_X, S.TURN_X + 28, -1.5, 1.5, top_lo - 1, top_hi))

def g(m): return (m, PRINT, 1.0)
step = {}
step["m1"] = [(cap, NEW, 1), (servo2, SERVO, 1)]
step["m2"] = [g(cap), (servo2, SERVO, 1), (arm2, NEW, 1)]
step["m3"] = [g(cap), (servo2, SERVO, 1), (arm2, ARM, 1), (bracket, NEW, 1)]
step["m4"] = [g(cap), (servo2, SERVO, 1), (arm2, ARM, 1), g(bracket), (servo1, NEW, 1)]
mech_lim = np.vstack([cap.vertices, bracket.vertices, cheekB.vertices, cheekA.vertices])
lab_front = (S.TURN_X + 75, 0, CAP_DZ, "FRONT")
render(step["m1"], "m1_turn_servo_in_cap.png", "", elev=48, labels=[(S.TURN_X + 40, 0, CAP_DZ + 10, "FRONT ->")], lim=mech_lim)
render(step["m2"], "m2_arm_on_turn_servo.png", "", elev=48, lim=mech_lim)
render(step["m3"], "m3_bracket_on_arm.png", "", lim=mech_lim)
render(step["m4"], "m4_tilt_servo_in_bracket.png", "", lim=mech_lim)
# cheek A + arm (close-up)
render([(cheekA, PRINT, 1), (arm1, NEW, 1)], "m5_arm_into_cheek_a.png", "", elev=18, azim=25)
# tray upside down with both cheeks glued on (view from below)
render([(tray, ACRYL, 1), (cheekA, NEW, 1), (cheekB, NEW, 1), (arm1, ARM, 1)], "m6_cheeks_glued_under_tray.png", "",
       elev=-40, azim=-55, lim=np.array([[S.TURN_X - 45, -45, S.PLATE_Z - 45], [S.TURN_X + 45, 45, S.PLATE_Z + 45]]), tight=False)
full = [g(cap), (servo2, SERVO, 1), (arm2, ARM, 1), g(bracket), (servo1, SERVO, 1), (arm1, ARM, 1), g(cheekA), g(cheekB)]
render(full + [(pin, NEW, 1), (tray, ACRYL, 0.18)], "m7_tray_on_and_pivot_pin.png", "", lim=mech_lim)
render([(div, NEW, 1)] + full + [g(pin), (tray, ACRYL, 0.18)], "m8_onto_the_divider.png", "",
       labels=[(S.TURN_X + 110, 0, bot + 10, "FRONT")], lim=np.vstack([div.vertices, cheekB.vertices]))

# ---------------- bin body (x left->right, y front->back, z up; mm) ----------------
W = D = 330.0; H = 770.0; t = 3.0; WI = W - 2 * t; DI = D - t
cx, cy = W / 2, t + DI / 2 - t   # interior centre (front at y=0, back wall at y=327..330)
cy = DI / 2
def box(x0, x1, y0, y1, z0, z1): return S.B(x0, x1, y0, y1, z0, z1)
base = box(0, W, 0, D, 0, t); back = box(0, W, D - t, D, 0, H)
left = box(0, t, 0, D, 0, H); right = box(W - t, W, 0, D, 0, H)
ceil_z = H - 60
ceiling = S.D(box(t, W - t, 0, D - t, ceil_z - t, ceil_z), S.CZ(cx, cy, ceil_z - 5, ceil_z + 1, 25), S.CZ(W - t - 30, D - t - 30, ceil_z - 5, ceil_z + 1, 10))
ftop, fbot, ex = H - 240, H - 320, 80.0
def quad(p):  # thin plate from 4 corner points
    p = np.array(p, float); n = np.cross(p[1] - p[0], p[3] - p[0]); n = n / np.linalg.norm(n) * 1.5
    v = np.vstack([p - n, p + n]); f = [[0,1,2],[0,2,3],[4,6,5],[4,7,6],[0,4,5],[0,5,1],[1,5,6],[1,6,2],[2,6,7],[2,7,3],[3,7,4],[3,4,0]]
    return trimesh.Trimesh(v, f)
x0, x1, y0, y1 = t, W - t, 0, D - t
funnel = [quad([(x0, y0, ftop), (x1, y0, ftop), (cx + ex, cy - ex, fbot), (cx - ex, cy - ex, fbot)]),
          quad([(x0, y1, ftop), (x1, y1, ftop), (cx + ex, cy + ex, fbot), (cx - ex, cy + ex, fbot)]),
          quad([(x0, y0, ftop), (x0, y1, ftop), (cx - ex, cy + ex, fbot), (cx - ex, cy - ex, fbot)]),
          quad([(x1, y0, ftop), (x1, y1, ftop), (cx + ex, cy + ex, fbot), (cx + ex, cy - ex, fbot)])]
div_top = t + 274; div_lo = div_top - 15
divider = S.U(box(t, W - t, cy - 1.5, cy + 1.5, t, div_lo), box(cx - 28, cx + 28, cy - 1.5, cy + 1.5, t, div_top),
              box(cx - 1.5, cx + 1.5, 0, cy, t, div_lo), box(cx - 1.5, cx + 1.5, cy - 28, cy, t, div_top))
# real mechanism placed in the body: bracket +x -> body -y (front), tray underside at 415 mm from the top
Rm = T.rotation_matrix(-math.pi / 2, [0, 0, 1])
def body(m): return moved(moved(m, None, (-S.TURN_X, 0, 0)), Rm, (cx, cy, (H - 415) - S.PLATE_Z))
mech = [body(m) for m in (cap, servo2, bracket, servo1, cheekA, cheekB, pin)]
traym = body(tray)
top_strip = box(t, W - t, 0, t, ceil_z, H); lip = box(t, W - t, 0, t, H - 280, H - 240)
door = box(0, W, -t, 0, 0, 490); lid = box(-6, W + 6, -6, D + 6, H, H + t)
phone = box(cx - 38, cx + 38, cy - 20, cy + 140, ceil_z, ceil_z + 8); esp = box(30, 100, 220, 300, ceil_z, ceil_z + 15)
walls = [base, back, left, right]
lim = np.array([[-10, -10, 0], [W + 10, D + 10, H + 5]])
def w(ms, c, a=1.0): return [(m, c, a) for m in ms]
render(w(walls, NEW), "b1_box.png", "", elev=18, azim=-62, lim=lim)
shell = w([base], WOOD) + w([back, left, right], WOOD, 0.35)
render(shell + [(ceiling, NEW, 1), (top_strip, NEW, 1)], "b2_ceiling.png", "", elev=18, azim=-62, lim=lim)
render(shell + [(ceiling, WOOD, 1), (top_strip, WOOD, 1), (lip, NEW, 1)] + w(funnel, NEW, 0.9), "b3_funnel.png", "", elev=18, azim=-62, lim=lim)
render(shell + [(ceiling, WOOD, 1), (top_strip, WOOD, 1), (lip, WOOD, 1)] + w(funnel, ACRYL, 0.35) + [(divider, NEW, 1)], "b4_divider.png", "", elev=18, azim=-62, lim=lim,
       labels=[(cx - 120, 40, div_top + 10, "DEPOSIT"), (cx + 30, 40, div_top + 10, "RECYCLABLES"), (cx - 40, D - 40, div_top + 10, "GENERAL")])
render(shell + [(ceiling, WOOD, 1), (top_strip, WOOD, 1), (lip, WOOD, 1)] + w(funnel, ACRYL, 0.3) + [(divider, WOOD, 1)] + w(mech, NEW) + [(traym, NEW, 0.8)],
       "b5_mechanism_in.png", "", elev=18, azim=-62, lim=lim)
render(w([base, back, left, right], WOOD, 0.35) + [(ceiling, WOOD, 1)] + w(funnel, ACRYL, 0.3) + [(divider, WOOD, 1)] + w(mech, PRINT)
       + [(traym, ACRYL, 0.6), (top_strip, WOOD, 1), (lip, WOOD, 1), (door, NEW, 0.35), (lid, NEW, 0.9), (phone, DARK, 1), (esp, SERVO, 1)],
       "b6_front_door_lid.png", "", elev=18, azim=-62, lim=lim,
       labels=[(cx - 60, -5, H - 150, "OPENING")])
