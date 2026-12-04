"""Render the Aspeberget mask experiment from its published, per-ship results."""

import json
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MaxNLocator
import numpy as np

from research.levin_gap import baselines

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "research/results/levin-gap.json"
OUTPUT = ROOT.parent / "website/public/levin/figurar/loynd-skipskant.svg"


def select_example(folds):
    middle = median(fold["gain_chord"] for fold in folds.values())
    panel = min(folds, key=lambda p: (round(abs(folds[p]["gain_chord"]-middle), 10), p))
    ships = folds[panel]["ships"]
    gains = {s["id"]:s["error"]["chord"]-s["error"]["template"] for s in ships}
    within = median(gains.values())
    ship = min(ships, key=lambda s: (round(abs(gains[s["id"]]-within), 10), s["id"]))
    return panel, ship


def render():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    folds = data["folds"]
    panel, ship = select_example(folds)
    x = np.array(data["x"])*100
    y = np.array(ship["y_pct"])
    chord, smooth = baselines(y)
    middle = x[1:-1]

    plt.rcParams.update({
        "font.family":"DejaVu Sans", "font.size":9, "axes.labelsize":9,
        "xtick.labelsize":8.5, "ytick.labelsize":8.5, "legend.fontsize":8.5,
        "figure.facecolor":"black", "axes.facecolor":"black", "text.color":"white",
        "axes.labelcolor":"#dedede", "axes.edgecolor":"#888888",
        "xtick.color":"#dedede", "ytick.color":"#dedede",
        "axes.spines.top":False, "axes.spines.right":False,
        "svg.fonttype":"none", "svg.hashsalt":"petroglyf-levin-gap-v1",
    })
    fig = plt.figure(figsize=(7.2, 7.8))
    fig.text(.07, .971, "Å spå ein løynd skipskant", fontsize=16, weight="bold", va="top")
    fig.text(.07, .921, f"A   Ein båt på {panel}", fontsize=11.5, weight="bold")
    fig.text(.07, .895, "Det grå feltet var skjult då dei tre føreseiingane vart laga.", color="#d4d4d4")
    ax = fig.add_axes([.145, .64, .81, .22])
    ax.axvspan(25, 75, color="#202020")
    ax.plot(x, y, "-o", color="white", linewidth=1.4, markersize=3.1, label="Registrert kant", zorder=5)
    models = [
        ("Boge frå andre felt", chord+folds[panel]["template_pct"], (0,(6,2)), "#dadada"),
        ("Rett line", chord, (0,(1,1.5)), "#bbbbbb"),
        ("Lokal kurve", smooth, (0,(5,2,1,2)), "#a8a8a8"),
    ]
    for label, prediction, style, color in models:
        ax.plot(middle, np.r_[y[1], prediction, y[-2]], color=color, linestyle=style,
                linewidth=1.7, label=label)
    ax.set(xlim=(19, 81), xlabel="Plass langs figuren (% av spennet)",
           ylabel="Kanthøgd frå venstre grensepunkt\n(% av spennet)", xticks=[20,25,35,50,65,75,80])
    ax.yaxis.set_major_locator(MaxNLocator(5, integer=True))
    ax.legend(loc="lower left", bbox_to_anchor=(-.012,1.0), frameon=False, ncol=4,
              handlelength=2.4, columnspacing=1.4, borderaxespad=0)
    fig.text(.07, .529, "B   Kva vinn me på å bruke dei andre felta?", fontsize=11.5, weight="bold")
    fig.text(.07, .503, "Til høgre for null har bogen frå andre felt mindre feil. Tal på skip står i parentes.",
             color="#d4d4d4")
    ax = fig.add_axes([.225, .105, .73, .352])
    sites = sorted(folds, key=lambda name:int(name.split()[1].split(":")[0]))
    pos = np.arange(len(sites)+1)
    ax.axvline(0, color="#999999", linewidth=.8)
    ax.axhline(len(sites)-.5, color="#555555", linewidth=.6)
    for rival, label, marker, face, shift in [
        ("chord","Mot rett line","o","white",-.15),
        ("smooth","Mot lokal kurve","D","black",.15),
    ]:
        scores = [folds[p]["gain_"+rival] for p in sites]+[data["gains"][rival]["mean"]]
        ax.scatter(scores, pos+shift, marker=marker, facecolor=face, edgecolor="white", s=22,
                   linewidth=.9, label=label, zorder=3)
    labels = [f"{p} ({folds[p]['n']})" for p in sites]+["Alle felt, lik vekt"]
    ax.set(yticks=pos, yticklabels=labels, ylim=(len(sites)+.6, -.65),
           xlim=(-1.65,1.65), xticks=[-1.5,-1,-.5,0,.5,1,1.5],
           xlabel="Mindre feil med bogen frå andre felt (prosentpoeng av spennet)")
    ax.tick_params(axis="y", length=0, pad=7)
    ax.spines["left"].set_visible(False)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda n, _: f"{n:g}".replace("-", "−").replace(".", ",")))
    ax.legend(loc="lower left", bbox_to_anchor=(-.01,1.005), frameon=False, ncol=2, borderaxespad=0)
    fig.text(.07, .021,
             f"Døme {ship['id']}. Felt og båt er valde etter medianfordelen mot rett line.",
             color="#c9c9c9", fontsize=8.5)
    fig.savefig(OUTPUT, metadata={
        "Date":None, "Title":"Å spå ein løynd skipskant",
        "Description":"Eit målt døme frå Tanum 12:1 og resultata for alle dei tolv prøvefelta.",
    })
    plt.close(fig)


if __name__ == "__main__":
    render()
