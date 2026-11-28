"""Regenerate the README images in assets/ (light + dark variants).

Usage (from repo root):  python tools/make_readme_art.py
Edit ACCURACY below after each eval.py run, then regenerate.
"""
import math
import os
import random

OUT = os.path.join(os.path.dirname(__file__), "..", "assets")
os.makedirs(OUT, exist_ok=True)

SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"

THEMES = {
    "light": {"fg": "#1f2328", "muted": "#59636e", "faint": "#d1d9e0", "bar": "#d1d9e0", "accent": "#0969da",
              "active": "#bc4c00", "trans": "#9a6700", "inactive": "#1a7f37", "undet": "#59636e"},
    "dark": {"fg": "#f0f6fc", "muted": "#9198a1", "faint": "#3d444d", "bar": "#3d444d", "accent": "#4493f8",
             "active": "#f0883e", "trans": "#d29922", "inactive": "#3fb950", "undet": "#9198a1"},
}

# Top-1 accuracy on the 560 held-out synthetic reports (eval.py, v1.1)
ACCURACY = [
    ("WHO rules only", 67.3, False),
    ("Hopfield memory only", 85.7, False),
    ("EchinoAI, all cases", 87.7, False),
    ("ML model only", 88.4, False),
    ("EchinoAI, when CONFIDENT", 96.9, True),
]


def write(name, svg):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(svg)


# ------------------------------------------------------------------ logo
def logo(t):
    c = THEMES[t]
    # mark: a cyst (outer wall) holding daughter cysts, drawn as plain geometry
    daughters = [(0, -7.5, 5.6), (-8.6, 3.6, 5.0), (8.6, 3.6, 5.0), (0, 12.2, 3.6), (-10.6, -8.6, 2.6), (10.6, -8.6, 2.6)]
    d = "".join(f'<circle cx="{32 + x}" cy="{32 + y}" r="{r}" fill="none" stroke="{c["fg"]}" stroke-width="2"/>'
                for x, y, r in daughters)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="260" height="64" viewBox="0 0 260 64" role="img" aria-label="EchinoAI">
<title>EchinoAI</title>
<circle cx="32" cy="32" r="27" fill="none" stroke="{c["fg"]}" stroke-width="3"/>
<circle cx="32" cy="32" r="22.5" fill="none" stroke="{c["fg"]}" stroke-width="1.2" opacity="0.55"/>
{d}
<text x="74" y="43" font-family="{SANS}" font-size="32" font-weight="600" letter-spacing="-0.5" fill="{c["fg"]}">Echino<tspan fill="{c["accent"]}">AI</tspan></text>
</svg>'''


# ------------------------------------------------------------------ accuracy chart (uv style)
def chart(t):
    c = THEMES[t]
    W, row, top, lab_w = 760, 40, 14, 230
    bar_w = W - lab_w - 70
    H = top + row * len(ACCURACY) + 6
    rows = []
    for i, (name, v, hi) in enumerate(ACCURACY):
        y = top + i * row
        w = bar_w * v / 100
        col = c["accent"] if hi else c["bar"]
        weight = 600 if hi else 400
        rows.append(
            f'<text x="{lab_w - 14}" y="{y + 17}" text-anchor="end" font-size="14" font-weight="{weight}" fill="{c["fg"] if hi else c["muted"]}">{name}</text>'
            f'<rect x="{lab_w}" y="{y + 4}" width="{w:.1f}" height="18" rx="3" fill="{col}"/>'
            f'<text x="{lab_w + w + 8:.1f}" y="{y + 18}" font-size="13" font-weight="{weight}" fill="{c["fg"] if hi else c["muted"]}">{v:.1f}%</text>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{SANS}" role="img" aria-label="Top-1 accuracy: rules 67.3%, memory 85.7%, EchinoAI all cases 87.7%, ML 88.4%, EchinoAI when confident 96.9%">
{"".join(rows)}
</svg>'''


# ------------------------------------------------------------------ WHO stage strip
def intensity(stage, x, y, rnd):
    r = math.hypot(x, y)
    tissue = 0.18 + 0.16 * rnd.random()
    if stage == "CL":
        return 0.0 if r < 0.62 else tissue
    if stage == "CE1":
        if 0.60 < r < 0.64 or 0.67 < r < 0.70:
            return 1.0
        if r < 0.60:
            return 0.45 + 0.3 * rnd.random() if (y > 0.36 and rnd.random() < 0.55) else 0.0
        return tissue
    if stage == "CE2":
        if 0.60 < r < 0.67:
            return 1.0
        if r < 0.60:
            for cx, cy, cr in [(0, 0, 0.17), (0.32, 0.1, 0.15), (-0.3, 0.12, 0.16), (0.05, -0.33, 0.16),
                               (0.1, 0.36, 0.14), (-0.22, -0.25, 0.12), (0.3, -0.24, 0.12)]:
                if math.hypot(x - cx, y - cy) < cr:
                    return 0.0
            return 0.7
        return tissue
    if stage == "CE3a":
        if 0.60 < r < 0.66:
            return 1.0
        if r < 0.60:
            yy = 0.12 * math.sin(5.5 * x + 0.6) + 0.06
            return 1.0 if (abs(y - yy) < 0.05 and abs(x) < 0.52) else 0.0
        return tissue
    if stage == "CE3b":
        if 0.60 < r < 0.66:
            return 1.0
        if r < 0.60:
            for cx, cy, cr in [(-0.25, -0.18, 0.14), (0.22, -0.25, 0.12), (0.2, 0.22, 0.15), (-0.2, 0.28, 0.11)]:
                if math.hypot(x - cx, y - cy) < cr:
                    return 0.0
            return 0.55 + 0.25 * rnd.random()
        return tissue
    if stage == "CE4":
        if r < 0.64:
            a = math.atan2(y, x)
            return max(0.0, 0.5 + 0.5 * math.sin(22 * r + 3 * math.sin(4 * a)))
        return tissue
    if stage == "CE5":
        if 0.54 < r < 0.66 and y < 0.35:
            return 1.0
        if r < 0.54 and y < 0.35:
            return 0.55 + 0.2 * rnd.random()
        if y >= 0.35 and abs(x) < 0.52:
            return 0.0
        return tissue
    return tissue


def glyph(stage, cx, cy, R, step, color, seed):
    rnd = random.Random(seed)
    out, n = [], int(2 * R / step)
    for i in range(n + 1):
        for j in range(n + 1):
            px, py = cx - R + i * step, cy - R + j * step
            x, y = (px - cx) / R, (py - cy) / R
            d = math.hypot(x, y)
            if d > 0.95:
                continue
            v = intensity(stage, x, y, rnd)
            if v < 0.05:
                continue
            fade = 1.0 if d < 0.8 else max(0.0, (0.95 - d) / 0.15)
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{step * 0.38:.2f}" fill="{color}" opacity="{v * fade:.2f}"/>')
    return "".join(out)


def stages(t):
    c = THEMES[t]
    items = [("CL", "undetermined", "undet", "simple cyst"), ("CE1", "active", "active", "wall, hydatid sand"),
             ("CE2", "active", "active", "daughter cysts"), ("CE3a", "transitional", "trans", "detached membrane"),
             ("CE3b", "transitional", "trans", "vesicles in matrix"), ("CE4", "inactive", "inactive", "ball of wool"),
             ("CE5", "inactive", "inactive", "calcified wall")]
    W, H, cw = 980, 196, 140
    parts = []
    for k, (s, ph, key, sign) in enumerate(items):
        cx = cw * k + cw / 2
        parts.append(glyph(s, cx, 62, 54, 4.2, c["fg"], 11 + k))
        parts.append(f'<text x="{cx}" y="146" text-anchor="middle" font-size="17" font-weight="600" fill="{c["fg"]}">{s}</text>')
        parts.append(f'<text x="{cx}" y="166" text-anchor="middle" font-size="12" font-weight="600" fill="{c[key]}">{ph}</text>')
        parts.append(f'<text x="{cx}" y="184" text-anchor="middle" font-size="12" fill="{c["muted"]}">{sign}</text>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{SANS}" role="img" aria-label="WHO-IWGE stages CL, CE1, CE2, CE3a, CE3b, CE4, CE5 drawn as ultrasound sketches">
{"".join(parts)}
</svg>'''


for t in THEMES:
    write(f"logo-{t}.svg", logo(t))
    write(f"accuracy-{t}.svg", chart(t))
    write(f"stages-{t}.svg", stages(t))
print("wrote", sorted(os.listdir(OUT)))
