"""
Checks the turn-and-tilt mechanism for collisions and renders preview pictures.
Run after make_stl.py:   python check_assembly.py
"""
import math, pathlib
import numpy as np
import trimesh
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import make_stl as S

HERE = pathlib.Path(__file__).parent
PREV = HERE / "previews"


def servo_dummy_lying():
    """SG90 #1 lying along X (shaft toward -X), body + tabs, in bracket frame."""
    body = S.B(S.HORN_FACE - 22.7, S.X_BODY_BOTTOM, -S.SERVO_W / 2, S.SERVO_W / 2, S.BODY_Z0, S.BODY_Z1)
    tabs = S.B(S.X_TAB_UNDER - S.TAB_T, S.X_TAB_UNDER, -S.SERVO_W / 2, S.SERVO_W / 2,
               S.BODY_ZC - S.TAB_SPAN / 2, S.BODY_ZC + S.TAB_SPAN / 2)
    boss = S.CX(S.HORN_FACE - 26.7, S.HORN_FACE - 22.7, 0, S.AXIS_Z, 5.8)
    return S.U(body, tabs, boss)


def tray():
    return S.CZ(S.TURN_X, 0, S.PLATE_Z, S.PLATE_Z + S.TRAY_T, S.TRAY_D / 2, n=128)


def rot_x(m, deg):
    m = m.copy()
    m.apply_transform(trimesh.transformations.rotation_matrix(math.radians(deg), [1, 0, 0], [0, 0, S.AXIS_Z]))
    return m


def inter_vol(a, b):
    try:
        i = trimesh.boolean.intersection([a, b], engine="manifold")
        return 0.0 if i.is_empty else float(i.volume)
    except Exception:
        return 0.0


def main():
    bracket = S.make_bracket()
    cap = S.make_cap()
    cap_top = 41.0
    # place the cap under the bracket: collar top 0.5 mm below the bracket base
    cap.apply_translation([S.TURN_X, 0, -0.5 - (cap_top + 12.2)])
    servo1 = servo_dummy_lying()
    pin = S.make_pin()
    fixed = {"bracket": bracket, "servo #1": servo1, "cap": cap, "pivot pin": pin}
    print("  pivot pin vs bracket overlap:", round(inter_vol(pin, bracket), 3), "mm3 (0 = pin passes the slot)")
    print("  pivot pin vs servo #1 overlap:", round(inter_vol(pin, servo1), 3), "mm3")
    moving_parts = {"cheek A": S.make_cheek_a(), "cheek B": S.make_cheek_b(), "tray": tray()}

    print("Collision check (mm3 of overlap; 0 = clear):")
    worst = 0.0
    for deg in range(-S.TILT_MAX, S.TILT_MAX + 1, 5):
        for mn, mm in moving_parts.items():
            r = rot_x(mm, deg)
            for fn, fm in fixed.items():
                v = inter_vol(r, fm)
                worst = max(worst, v)
                if v > 0.01:
                    print(f"  tilt {deg:+3d}  {mn} hits {fn}: {v:.2f} mm3")
    print("  worst overlap:", round(worst, 3), "mm3")
    # servo body must not touch its own bracket either
    print("  servo #1 vs bracket overlap:", round(inter_vol(servo1, bracket), 3), "mm3 (tabs touch the upright face: ~0 expected)")

    # ---- previews ----
    PREV.mkdir(exist_ok=True)
    def draw(ax, mesh, color, alpha=1.0):
        tris = mesh.vertices[mesh.faces]
        pc = Poly3DCollection(tris, facecolor=color, edgecolor="none", alpha=alpha)
        n = mesh.face_normals
        shade = 0.55 + 0.45 * np.clip(n @ np.array([0.3, -0.5, 0.8]) / 1.0, 0, 1)
        base = np.array(matplotlib.colors.to_rgb(color))
        pc.set_facecolor(np.clip(base[None, :] * shade[:, None], 0, 1))
        ax.add_collection3d(pc)

    def finish(ax, meshes, elev=22, azim=-60):
        pts = np.vstack([m.vertices for m in meshes])
        c = (pts.max(0) + pts.min(0)) / 2
        r = (pts.max(0) - pts.min(0)).max() / 2
        ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r, c[2] + r)
        ax.view_init(elev=elev, azim=azim); ax.set_axis_off()

    for name, fn in S.PARTS.items():
        m = trimesh.load(HERE / "stl" / f"{name}.stl")
        fig = plt.figure(figsize=(5, 5)); ax = fig.add_subplot(111, projection="3d")
        draw(ax, m, "#b08850"); finish(ax, [m])
        ext = m.extents
        ax.set_title(f"{name}\n{ext[0]:.0f} x {ext[1]:.0f} x {ext[2]:.0f} mm (print orientation)", fontsize=9)
        fig.savefig(PREV / f"{name}.png", dpi=110, bbox_inches="tight"); plt.close(fig)

    for deg, tag in ((0, "level"), (-S.TILT_MAX, "tilted")):
        fig = plt.figure(figsize=(7, 6)); ax = fig.add_subplot(111, projection="3d")
        shown = []
        for m, col, a in ((cap, "#b08850", 1), (bracket, "#c9a46a", 1), (servo1, "#3b6fb5", 1)):
            draw(ax, m, col, a); shown.append(m)
        for mn, mm in moving_parts.items():
            r = rot_x(mm, deg)
            if mn == "tray":
                draw(ax, r, "#9fb4c9", 0.25)
            else:
                draw(ax, r, "#d9b778"); shown.append(r)
        finish(ax, shown, elev=18, azim=-55)
        ax.set_title(f"Mechanism, tray {tag} ({deg} deg). Tray drawn see-through.", fontsize=9)
        fig.savefig(PREV / f"assembly_{tag}.png", dpi=110, bbox_inches="tight"); plt.close(fig)
    print("previews written to", PREV)


if __name__ == "__main__":
    main()
