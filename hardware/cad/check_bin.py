"""
Checks the tray never hits the funnel or the T-divider, for both turn positions and all tilt angles.
Also renders the laser sheets to PNG for a visual check.   Run:  python check_bin.py
"""
import math, pathlib
import numpy as np
import make_dxf as L
import make_stl as S

tilt_max = S.TILT_MAX
r = L.TRAY_D / 2
hx, hy = (L.WI - L.FUNNEL_EXIT) / 2, (L.DI - L.FUNNEL_EXIT) / 2
e = L.FUNNEL_EXIT / 2

def funnel_depth(x, y):
    """Depth (from the top) of the funnel surface above point (x, y); None if inside the exit."""
    k = max((abs(x) - e) / hx, (abs(y) - e) / hy)
    if k <= 0:
        return None
    return L.FUNNEL_BOTTOM - L.FUNNEL_DROP * min(k, 1.0)

worst_funnel, worst_div = 1e9, 1e9
us = np.linspace(-r, r, 61)
for turn_deg in (45, 135):                      # the two tilt axes are diagonals
    c, s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
    for tilt in range(-tilt_max, tilt_max + 1, 2):
        ct, st = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
        for u in us:
            for v in us:
                if u * u + v * v > r * r:
                    continue
                for zl in (S.PLATE_ABOVE_AXIS, S.PLATE_ABOVE_AXIS + S.TRAY_T):
                    v2 = v * ct - zl * st          # rotate about the u (tilt) axis
                    z2 = v * st + zl * ct
                    x, y = u * c - v2 * s, u * s + v2 * c
                    depth = L.AXIS_DEPTH - z2
                    fd = funnel_depth(x, y)
                    if fd is not None:
                        worst_funnel = min(worst_funnel, depth - fd)          # >0 means below the funnel
                    on_full = abs(y) < L.T / 2 + 1
                    on_half = abs(x) < L.T / 2 + 1 and y < 0
                    if on_full or on_half:                                       # over a divider panel
                        raised = (on_full and abs(x) < L.CAP_HALF) or (on_half and y > -L.CAP_HALF)
                        top = L.DIV_TOP_DEPTH + (0 if raised else L.DIV_DROP)
                        worst_div = min(worst_div, top - depth)                  # >0 means above the divider

print(f"Smallest gap tray-to-funnel:  {worst_funnel:.1f} mm  (must be > 0)")
print(f"Smallest gap tray-to-divider: {worst_div:.1f} mm  (must be > 0)")
low = L.TRAY_DEPTH + r * math.sin(math.radians(tilt_max))
print(f"Tray underside {L.TRAY_DEPTH:.0f} mm from top; lowest tray edge at full tilt ~{low:.0f} mm; bins are {L.H - L.DIV_TOP_DEPTH:.0f} mm tall at the divider")

# ---- render every DXF sheet to PNG ----
from ezdxf.addons.drawing import matplotlib as dm
import ezdxf
out = pathlib.Path(__file__).parent / "previews"
out.mkdir(exist_ok=True)
for f in sorted((pathlib.Path(__file__).parent / "dxf").glob("SHEET_*.dxf")):
    doc = ezdxf.readfile(f)
    auditor = doc.audit()
    dm.qsave(doc.modelspace(), str(out / (f.stem + ".png")), bg="#FFFFFF", dpi=110)
    print(f"{f.name}: audit errors={len(auditor.errors)}")
