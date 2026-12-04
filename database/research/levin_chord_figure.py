"""Draw the sensitivity of the Engelstrup result to the registration landmarks."""
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[1]


def number(value, digits=2):
    return f"{value:.{digits}f}".replace("-", "−").replace(".", ",")


def main():
    plt.switch_backend("Agg")
    data = json.loads((ROOT / "research/results/levin-engelstrup.json").read_text())
    control = data["chord_control"]
    labels = ["Hovudet over båten", "Skåla over båten", "Ringen under båten", "Hovudet ved ringen"]
    plt.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "engelstrup",
                         "font.family": "DejaVu Sans", "font.size": 10,
                         "text.color": "white", "xtick.color": "#ccc", "ytick.color": "white"})
    fig, ax = plt.subplots(figsize=(7.2, 3), facecolor="black")
    fig.subplots_adjust(left=.32, right=.90, top=.77, bottom=.26)
    ax.set_facecolor("black")
    fig.text(.035, .89, "Kva vinn me på å følgje kjølen?", fontsize=17)
    fig.text(.035, .77, "Merke halde utanfor", fontsize=9, color="#ccc")
    ax.axvline(0, color="#aaa", linewidth=.9)
    for row in control["fits"]:
        i, gain = row["omitted_landmark"], row["gain_pp"]
        color = "#fff" if i == control["primary_omitted_landmark"] else "#bbb"
        ax.plot([0, gain], [i, i], color=color, linewidth=2)
        ax.plot(gain, i, "o", color=color, markersize=6)
        ax.annotate(("+" if gain > 0 else "") + number(gain), (gain, i),
                    xytext=(6 if gain >= 0 else -6, 0), textcoords="offset points",
                    ha="left" if gain >= 0 else "right", va="center", color=color)
    ax.set(xlim=(-.20,.34), ylim=(3.45,-.55), xticks=[-.1,0,.1,.2,.3], yticks=range(4), yticklabels=labels)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: number(x, 1) if x else "0"))
    ax.tick_params(length=0, pad=5)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.text(.035,.05,"Feil med rett line minus feil med avteikna kjøl, i prosentpoeng av kjølspennet", fontsize=9.5)
    fig.savefig(ROOT.parent / "website/public/levin/figurar/engelstrup-rett-line.svg", metadata={"Date": None})
    plt.close(fig)


if __name__ == "__main__":
    main()
