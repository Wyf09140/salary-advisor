"""Figure 1: data pipeline (redrawn with the final row count, 289,469)."""
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = sys.argv[1] if len(sys.argv) > 1 else "report/figures/figure1_pipeline.png"
W, H = 15.3, 7.1
fig = plt.figure(figsize=(W, H), dpi=200)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W); ax.set_ylim(0, H); ax.invert_yaxis(); ax.axis("off")

STY = {
    "src":  ("#EEF3FB", "#7C9DCB"),
    "proc": ("#EDF6EF", "#7FB28A"),
    "out":  ("#FDF6E7", "#D4A64B"),
    "mod":  ("#F2EFFA", "#9B8BC9"),
}

def box(x, y, w, h, title, sub, kind):
    face, edge = STY[kind]
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.18",
                                fc=face, ec=edge, lw=2.2))
    ax.text(x + w / 2, y + h * 0.36, title, ha="center", va="center", fontsize=17, fontweight="bold", color="#1E1E1E")
    ax.text(x + w / 2, y + h * 0.70, sub, ha="center", va="center", fontsize=13.5, color="#444444")
    return (x, y, w, h)

def right(b): return (b[0] + b[2], b[1] + b[3] / 2)
def left(b): return (b[0], b[1] + b[3] / 2)

def arrow(p, q, rad=0.0):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=16, lw=1.6, color="#707070",
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=0, shrinkB=2))

sw, sh = 3.3, 1.08
s1 = box(0.2, 0.4, sw, sh, "DOL LCA FY2025–26", "employer-offered wages", "src")
s2 = box(0.2, 1.9, sw, sh, "LinkedIn postings", "salary, skills text", "src")
s3 = box(0.2, 3.4, sw, sh, "O*NET 31.0 titles", "title → SOC reference", "src")
s4 = box(0.2, 4.9, sw, sh, "BLS OEWS May 2025", "percentiles, area definitions", "src")

pw = 3.6
p1 = box(4.5, 0.4, pw, sh, "Filter early career", "certified H-1B, Level I/II", "proc")
p2 = box(4.5, 1.9, pw, sh, "Map title → SOC", "keyword rules + TF-IDF", "proc")
p3 = box(4.5, 3.4, pw, sh, "Map county → metro", "OEWS area definitions", "proc")
p4 = box(4.5, 4.9, pw, sh, "Annualize and clean", r"\$30k–\$500k, employer names", "proc")

ow, oh = 2.4, 1.36
o1 = box(9.05, 1.55, ow, oh, "train.parquet", "289,469 rows", "out")
o2 = box(9.05, 4.27, ow, oh, "oews.parquet", "P10 / P50 / P90", "out")

mw = 2.62
m1 = box(12.45, 0.77, mw, 1.08, "Stage 1", "wage range model", "mod")
m2 = box(12.45, 2.95, mw, 1.08, "Stage 2", "skill uplift model", "mod")
m3 = box(12.45, 5.14, mw, 1.08, "Baseline", "OEWS median lookup", "mod")

arrow(right(s1), left(p1))
arrow(right(s2), left(p2))
arrow(right(s3), (p2[0], p2[1] + 0.8))
arrow(right(s4), left(p3))
arrow((s1[0] + sw, s1[1] + 0.9), (p4[0], p4[1] + 0.1), rad=0.12)
arrow((s2[0] + sw, s2[1] + 0.85), (p4[0], p4[1] + 0.12), rad=0.06)

for p in (p1, p2, p3, p4):
    arrow(right(p), (o1[0], o1[1] + 0.68))

# OEWS straight to oews.parquet
x0 = s4[0] + sw / 2
ax.plot([x0, x0, 8.58, 8.58], [s4[1] + sh, 6.72, 6.72, o2[1] + 0.68], color="#707070", lw=1.6)
arrow((8.58, o2[1] + 0.68), (o2[0], o2[1] + 0.68))

for o in (o1, o2):
    for m in (m1, m2, m3):
        arrow(right(o), left(m))

fig.savefig(OUT, dpi=100, facecolor="white")
print("saved", OUT)
