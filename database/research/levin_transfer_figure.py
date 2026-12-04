"""Draw one paired point per external panel, from the two transfer comparisons."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "research/results/levin-transfer.json"
OUTPUT = ROOT.parent / "website/public/levin/figurar/andre-felt.svg"


def render():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    original, matched = data["primary"], data["same_geometry_diagnostic"]["primary"]
    sites = sorted(original["panel_errors"])
    if set(sites) != set(matched["panel_errors"]):
        raise ValueError("The two comparisons need the same held-out panels")

    def differences(result):
        return np.array([result["panel_errors"][p]["chord"]-result["panel_errors"][p]["template"]
                         for p in sites])

    x, y = differences(original), differences(matched)
    mean = [np.mean(x), np.mean(y)]
    plt.rcParams.update({
        "font.family":"DejaVu Sans", "font.size":9.5, "axes.labelsize":9.5,
        "xtick.labelsize":9, "ytick.labelsize":9, "figure.facecolor":"black",
        "axes.facecolor":"black", "text.color":"white", "axes.labelcolor":"#eeeeee",
        "axes.edgecolor":"#888888", "xtick.color":"#dedede", "ytick.color":"#dedede",
        "axes.spines.top":False, "axes.spines.right":False,
        "svg.fonttype":"none", "svg.hashsalt":"petroglyf-levin-transfer-v1",
    })
    fig = plt.figure(figsize=(7.2,5.6))
    fig.text(.065,.933,"Rett line gav minst feil i snitt",fontsize=16, weight="bold")
    fig.text(.065,.885,f"Geometrisk vald skipskant på {len(sites)} nye felt i Bohuslän, {original['ships']} båtar.",
             color="#dedede")
    fig.text(.065,.842,"Éin sirkel per felt. Kvar akse viser kor mykje lågare feil bogen får enn ei rett line.",
             color="#dedede")

    ax = fig.add_axes([.142,.284,.812,.505])
    ax.axvline(0,color="#999999",linewidth=.75)
    ax.axhline(0,color="#999999",linewidth=.75)
    ax.scatter(x,y, s=21, facecolor="#000000", edgecolor="#dddddd", linewidth=.85)
    ax.scatter(*mean, s=66, marker="D", facecolor="white", edgecolor="black", linewidth=1, zorder=5)
    ax.set(xlabel="Førehandsvald boge (prosentpoeng av spennet)",
           ylabel="Boge med sams kantregel (prosentpoeng)",
           xlim=(-1.05,1.05), ylim=(-.88,.38), xticks=[-1,-.5,0,.5,1],
           yticks=[-.75,-.50,-.25,0,.25])
    fmt = FuncFormatter(lambda n,_: f"{n:g}".replace("-","−").replace(".",","))
    ax.xaxis.set_major_formatter(fmt)
    ax.yaxis.set_major_formatter(fmt)
    ax.annotate("Begge bogane betre", xy=(.95,.335), ha="right", va="center", fontsize=8.5, color="#dddddd")
    ax.annotate("Rett line betre enn begge", xy=(-1.01,-.845), va="center", fontsize=8.5, color="#dddddd")

    def signed(value):
        return f"{value:+.3f}".replace("-", "−").replace(".", ",")

    fig.text(.065,.146,f"◆  Med lik vekt per felt er snittet {signed(mean[0])} vassrett og {signed(mean[1])} loddrett.", fontsize=9.5)
    fig.text(.065,.098,f"Den førehandsvalde bogen vann på {sum(x>0)} av {len(sites)} felt. Med sams kantregel vann bogen på {sum(y>0)}.", fontsize=9.5)
    fig.text(.065,.044,"Sams kantregel i begge områda vart prøvd i etterkant. Kva side som vende mot sjåaren, er uvisst.",
             color="#cccccc", fontsize=8.5)
    fig.savefig(OUTPUT, metadata={
        "Date":None, "Title":"Rett line gav minst feil i snitt",
        "Description":"Begge samanlikningane på alle dei 94 nye felta. Ved null har bogen og den rette lina lik feil.",
    })
    plt.close(fig)


if __name__ == "__main__":
    render()
