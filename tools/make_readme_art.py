"""Generate EchinoAI README artwork (original design): hero card, collector card, WHO stage strip.
Dot-matrix 'ultrasound' icons are drawn procedurally per WHO-IWGE stage.
Usage (from repo root): python tools/make_readme_art.py assets
Edit STATS below after each eval.py run, then regenerate.
"""
import math
import os
import random
import sys

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)

MONO = "'JetBrains Mono','Fira Code',Consolas,'SFMono-Regular','DejaVu Sans Mono',monospace"
TYPE = "'Courier New',Courier,'Nimbus Mono PS','Liberation Mono',monospace"

STATS = {"acc_conf": "96.9%", "coverage": "92.7%", "conf_rate": "70%", "set_size": "1.33",
         "rules": 67, "ml": 88, "memory": 86, "fused": 88}


# ---------------------------------------------------------------- ultrasound intensity per stage
def intensity(stage, x, y, rnd):
    """x, y in [-1, 1]. Returns 0..1 echo brightness."""
    r = math.hypot(x, y)
    tissue = 0.30 + 0.22 * rnd.random()
    R = 0.62
    if r > 0.98:
        return 0.0
    if stage == "CL":
        return 0.03 if r < R else tissue
    if stage == "CE1":
        if 0.60 < r < 0.64 or 0.665 < r < 0.69:
            return 0.95
        if r < 0.60:
            if y > 0.38 and rnd.random() < 0.55:      # hydatid sand settling
                return 0.35 + 0.3 * rnd.random()
            return 0.03
        return tissue
    if stage == "CE2":
        if 0.60 < r < 0.67:
            return 0.95
        if r < 0.60:
            for cx, cy, cr in [(0, 0, 0.17), (0.32, 0.1, 0.15), (-0.3, 0.12, 0.16), (0.05, -0.33, 0.16),
                               (0.1, 0.36, 0.14), (-0.22, -0.25, 0.12), (0.3, -0.24, 0.12), (-0.36, 0.36, 0.08)]:
                if math.hypot(x - cx, y - cy) < cr:
                    return 0.03
            return 0.62 + 0.2 * rnd.random()             # septa between daughter cysts
        return tissue
    if stage == "CE3a":
        if 0.60 < r < 0.66:
            return 0.9
        if r < 0.60:
            yy = 0.12 * math.sin(5.5 * x + 0.6) + 0.06  # floating 'water-lily' membrane
            if abs(y - yy) < 0.045 and abs(x) < 0.52:
                return 0.95
            return 0.03
        return tissue
    if stage == "CE3b":
        if 0.60 < r < 0.66:
            return 0.9
        if r < 0.60:
            for cx, cy, cr in [(-0.25, -0.18, 0.13), (0.22, -0.25, 0.11), (0.2, 0.22, 0.14), (-0.2, 0.28, 0.1)]:
                if math.hypot(x - cx, y - cy) < cr:
                    return 0.03
            return 0.5 + 0.3 * rnd.random()              # solid matrix
        return tissue
    if stage == "CE4":
        if r < 0.64:
            a = math.atan2(y, x)
            return max(0.05, 0.45 + 0.4 * math.sin(22 * r + 3 * math.sin(4 * a)) * (0.7 + 0.3 * rnd.random()))
        return tissue
    if stage == "CE5":
        if 0.54 < r < 0.66 and y < 0.35:
            return 1.0                                   # calcified 'eggshell' wall
        if r < 0.54 and y < 0.35:
            return 0.5 + 0.25 * rnd.random()
        if y >= 0.35 and abs(x) < 0.52:
            return 0.02                                  # posterior acoustic shadow
        return tissue
    return tissue


def dot_disk(stage, cx, cy, radius, step, color, seed=1, max_op=1.0):
    rnd = random.Random(seed)
    out = []
    n = int(radius * 2 / step)
    for i in range(n + 1):
        for j in range(n + 1):
            px = cx - radius + i * step
            py = cy - radius + j * step
            x, y = (px - cx) / radius, (py - cy) / radius
            if math.hypot(x, y) > 0.98:
                continue
            v = intensity(stage, x, y, rnd)
            if v < 0.06:
                continue
            fade = 1.0 if math.hypot(x, y) < 0.85 else max(0.0, (0.98 - math.hypot(x, y)) / 0.13)
            rr = step * 0.42 * (0.35 + 0.65 * v)
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{rr:.2f}" fill="{color}" opacity="{min(max_op, v * fade):.2f}"/>')
    return "\n".join(out)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------------------------------------------------------------- 1. hero card
def hero():
    W, H = 1200, 560
    tiles = [("ACCURACY WHEN CONFIDENT", STATS["acc_conf"]), ("WHO-IWGE STAGES", "7"),
             ("CONFORMAL COVERAGE", STATS["coverage"]), ("GPUS NEEDED", "0")]
    tile_svg = []
    tw = (W - 120) / 4
    for k, (lab, val) in enumerate(tiles):
        x = 60 + k * tw
        tile_svg.append(f'''
  <text x="{x + 16}" y="462" class="lab">{esc(lab)}</text>
  <circle cx="{x + tw - 26}" cy="458" r="3" fill="#3b82f6"/>
  <text x="{x + 16}" y="508" class="num">{esc(val)}</text>''')
        if k:
            tile_svg.append(f'<line x1="{x}" y1="440" x2="{x}" y2="520" stroke="#1c2747"/>')
    art = dot_disk("CE2", 900, 222, 150, 5.8, "#d6e4ff", seed=7)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="EchinoAI: evidence-first hydatid cyst staging">
<title>EchinoAI: evidence-first WHO-IWGE hydatid cyst staging</title>
<defs>
  <pattern id="grid" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="0.9" fill="#1a2547"/></pattern>
  <pattern id="dots" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="4" fill="#0d1428"/><circle cx="2" cy="2" r="1.45" fill="#eef3ff"/></pattern>
  <radialGradient id="glow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#2b5bd7" stop-opacity="0.28"/><stop offset="1" stop-color="#2b5bd7" stop-opacity="0"/></radialGradient>
  <style>
    .cap {{ font: 600 12px {MONO}; letter-spacing: 3px; fill: #5d6f99; }}
    .hi {{ font: 600 14px {MONO}; letter-spacing: 4px; fill: #4c8dff; }}
    .big {{ font: 700 104px {TYPE}; letter-spacing: -2px; }}
    .stack {{ font: 700 17px {MONO}; fill: #e8eefc; }}
    .sub {{ font: 500 14px {MONO}; fill: #8191b8; }}
    .lab {{ font: 600 11px {MONO}; letter-spacing: 2.5px; fill: #6c7ca6; }}
    .num {{ font: 700 34px {MONO}; fill: #f1f5ff; }}
    .pulse {{ animation: p 1.6s ease-in-out infinite; }}
    @keyframes p {{ 0%,100% {{ opacity: 1 }} 50% {{ opacity: 0.25 }} }}
  </style>
</defs>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="22" fill="#0b1124" stroke="#1d2a50"/>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="22" fill="url(#grid)" opacity="0.8"/>
<text x="60" y="58" class="cap">ECHINOAI / EVIDENCE-FIRST STAGING</text>
<circle cx="{W - 256}" cy="54" r="4" fill="#22c55e" class="pulse"/>
<text x="{W - 60}" y="58" class="cap" text-anchor="end">LIVE · #DATANYX26</text>
<text x="60" y="128" class="hi">HELLO, DOCTOR. THIS IS</text>
<text x="56" y="226" class="big" fill="url(#dots)">Echino</text>
<text x="56" y="322" class="big" fill="url(#dots)">AI</text>
<text x="60" y="366" class="stack">Python / scikit-learn / Streamlit</text>
<text x="60" y="394" class="sub">WHO-IWGE hydatid cyst staging · CL, CE1 to CE5 · offline, CPU-only</text>
<circle cx="900" cy="222" r="190" fill="url(#glow)"/>
<circle cx="900" cy="222" r="166" fill="none" stroke="#2a3d70" stroke-width="1"/>
<circle cx="900" cy="222" r="178" fill="none" stroke="#1f2e57" stroke-width="1" stroke-dasharray="2 6"/>
<path d="M 900 38 v 12 M 900 394 v 12 M 716 222 h 12 M 1072 222 h 12" stroke="#3b5fb0" stroke-width="1.5"/>
<g>{art}</g>
<text x="900" y="426" class="cap" text-anchor="middle" style="font-size:10px">CE2 · DAUGHTER CYSTS · ACTIVE</text>
<line x1="60" y1="440" x2="{W - 60}" y2="440" stroke="#1c2747"/>
{"".join(tile_svg)}
<text x="{W - 60}" y="546" class="cap" text-anchor="end" style="font-size:10px;letter-spacing:2px">team xlgah · ps 1502</text>
</svg>'''


# ---------------------------------------------------------------- 2. collector card
def collector():
    W, H = 1200, 540
    cx0, cy0, cw, ch = 60, 50, 380, 440
    engines = [("R", "WHO rule engine", STATS["rules"], "#38bdf8"),
               ("M", "ML text model", STATS["ml"], "#a78bfa"),
               ("H", "Hopfield memory", STATS["memory"], "#f472b6")]
    eng_svg = []
    for k, (ic, name, pwr, col) in enumerate(engines):
        y = cy0 + 360 + k * 30
        eng_svg.append(f'''
  <rect x="{cx0 + 24}" y="{y - 15}" width="20" height="20" rx="4" fill="{col}" opacity="0.18" stroke="{col}"/>
  <text x="{cx0 + 34}" y="{y}" class="ic" fill="{col}" text-anchor="middle">{ic}</text>
  <text x="{cx0 + 56}" y="{y}" class="eng">{esc(name)}</text>
  <text x="{cx0 + cw - 24}" y="{y}" class="pwr" text-anchor="end">{pwr} PWR</text>''')
    tiles = [(STATS["acc_conf"], "ACCURACY WHEN CONFIDENT", "#38bdf8", "#22d3ee"),
             (STATS["conf_rate"], "CASES CALLED CONFIDENT", "#a78bfa", "#818cf8"),
             (STATS["set_size"], "AVG PREDICTION-SET SIZE", "#34d399", "#2dd4bf"),
             ("25", "HAND-WRITTEN HARD CASES", "#f472b6", "#fb7185")]
    t_svg = []
    for k, (val, lab, c1, c2) in enumerate(tiles):
        x = 520 + (k % 2) * 315
        y = 240 + (k // 2) * 125
        t_svg.append(f'''
  <linearGradient id="t{k}" x1="0" x2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>
  <rect x="{x}" y="{y}" width="295" height="108" rx="12" fill="#111a33" stroke="#22305a"/>
  <text x="{x + 22}" y="{y + 56}" class="tnum" fill="url(#t{k})">{esc(val)}</text>
  <text x="{x + 22}" y="{y + 86}" class="tlab">{esc(lab)}</text>''')
    art = dot_disk("CE3a", cx0 + cw / 2, cy0 + 172, 100, 4.8, "#e9f0ff", seed=3)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="EchinoAI collector card with key results">
<title>EchinoAI: three engines and key results</title>
<defs>
  <linearGradient id="border" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#7c3aed"/><stop offset="0.45" stop-color="#22d3ee"/><stop offset="0.75" stop-color="#34d399"/><stop offset="1" stop-color="#f472b6"/>
  </linearGradient>
  <linearGradient id="artbg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#101a3a"/><stop offset="1" stop-color="#070b18"/></linearGradient>
  <style>
    .t {{ font: 700 25px {MONO}; fill: #f8fafc; }}
    .star {{ font: 700 13px {MONO}; fill: #facc15; }}
    .leg {{ font: 600 10.5px {MONO}; letter-spacing: 2px; fill: #8b9bc4; }}
    .ic {{ font: 800 12px {MONO}; }}
    .eng {{ font: 600 14px {MONO}; fill: #e2e8f0; }}
    .pwr {{ font: 600 12px {MONO}; fill: #8b9bc4; }}
    .ed {{ font: 600 13px {MONO}; letter-spacing: 4px; fill: #22d3ee; }}
    .handle {{ font: 800 56px {MONO}; fill: #f8fafc; }}
    .role {{ font: 500 16px {MONO}; fill: #94a3c8; }}
    .tnum {{ font: 800 40px {MONO}; }}
    .tlab {{ font: 600 11px {MONO}; letter-spacing: 2px; fill: #8b9bc4; }}
    .foot {{ font: 600 10px {MONO}; letter-spacing: 2px; fill: #4b5a82; }}
  </style>
</defs>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="22" fill="#0a0f1f" stroke="#18223f"/>
<rect x="{cx0 - 4}" y="{cy0 - 4}" width="{cw + 8}" height="{ch + 8}" rx="24" fill="url(#border)"/>
<rect x="{cx0}" y="{cy0}" width="{cw}" height="{ch}" rx="20" fill="#0e1530"/>
<text x="{cx0 + 24}" y="{cy0 + 44}" class="t">EchinoAI</text>
<text x="{cx0 + cw - 24}" y="{cy0 + 42}" class="star" text-anchor="end">★ PS 1502</text>
<rect x="{cx0 + 24}" y="{cy0 + 62}" width="{cw - 48}" height="234" rx="10" fill="url(#artbg)" stroke="#22305a"/>
<g>{art}</g>
<text x="{cx0 + cw / 2}" y="{cy0 + 285}" class="leg" text-anchor="middle">CE3a · WATER-LILY SIGN</text>
{"".join(eng_svg)}
<text x="{cx0 + 24}" y="{cy0 + 324}" class="leg">TRANSPARENT · 3 ENGINES · SINCE 2026</text>
<text x="520" y="100" class="ed">COLLECTOR'S EDITION · DATANYX'26</text>
<text x="516" y="164" class="handle">@echinoai</text>
<text x="520" y="200" class="role">Clinical decision support · offline · doctor signs off</text>
{"".join(t_svg)}
<text x="{W - 40}" y="{H - 22}" class="foot" text-anchor="end">synthetic data · decision support only</text>
</svg>'''


# ---------------------------------------------------------------- 3. stage strip
def strip():
    stages = [("CL", "UNDETERMINED", "#94a3b8", "simple cyst"), ("CE1", "ACTIVE", "#fb923c", "wall + sand"),
              ("CE2", "ACTIVE", "#fb923c", "daughter cysts"), ("CE3a", "TRANSITIONAL", "#facc15", "detached membrane"),
              ("CE3b", "TRANSITIONAL", "#facc15", "vesicles in matrix"), ("CE4", "INACTIVE", "#4ade80", "ball of wool"),
              ("CE5", "INACTIVE", "#4ade80", "calcified wall")]
    W, H = 1200, 250
    cw = (W - 40) / 7
    parts = []
    for k, (s, ph, col, sign) in enumerate(stages):
        cx = 20 + cw * k + cw / 2
        parts.append(f'<rect x="{20 + cw * k + 6}" y="16" width="{cw - 12}" height="218" rx="14" fill="#0e1530" stroke="#1f2b52"/>')
        parts.append(dot_disk(s, cx, 92, 58, 4.4, "#e6eeff", seed=11 + k))
        parts.append(f'<text x="{cx}" y="182" class="s" text-anchor="middle">{s}</text>')
        parts.append(f'<text x="{cx}" y="202" class="p" fill="{col}" text-anchor="middle">{ph}</text>')
        parts.append(f'<text x="{cx}" y="221" class="g" text-anchor="middle">{esc(sign)}</text>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="The seven WHO-IWGE stages drawn as dot-matrix ultrasound icons">
<title>WHO-IWGE stages: CL, CE1, CE2, CE3a, CE3b, CE4, CE5</title>
<style>
  .s {{ font: 800 22px {MONO}; fill: #f8fafc; }}
  .p {{ font: 700 10px {MONO}; letter-spacing: 2px; }}
  .g {{ font: 500 11px {MONO}; fill: #8b9bc4; }}
</style>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="20" fill="#0a0f1f" stroke="#18223f"/>
{"".join(parts)}
</svg>'''


for name, fn in [("hero.svg", hero), ("card.svg", collector), ("stages.svg", strip)]:
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(fn())
    print(name, os.path.getsize(os.path.join(OUT, name)) // 1024, "KB")
