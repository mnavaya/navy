
#!/usr/bin/env python3
from __future__ import annotations
import csv
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np

TZ = ZoneInfo("America/Chicago")
R = Path("/workspace/hospital-ops")
OUT = R / "charts"
OUT.mkdir(exist_ok=True)
SNAPSHOT = datetime(2026, 10, 14, 7, 0, 0, tzinfo=TZ)
SNAP_LABEL = SNAPSHOT.strftime("%-d %b %Y %H:%M") if False else SNAPSHOT.strftime("%d %b %Y %H:%M").lstrip("0").replace(" 0", " ")
# portable label
SNAP_LABEL = f"{SNAPSHOT.day} {SNAPSHOT.strftime('%b %Y')} {SNAPSHOT.strftime('%H:%M')}"

NAVY = "#1B365D"
STEEL = "#4F6D7A"
RED = "#8C2F39"
AMBER = "#C47B17"
GREEN = "#2F6F4E"
GRAY = "#5C6570"
LIGHT = "#E8EEF2"
BG = "#FFFFFF"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": BG,
    "axes.edgecolor": "#C5CDD3",
    "axes.labelcolor": NAVY,
    "axes.titlecolor": NAVY,
    "xtick.color": GRAY,
    "ytick.color": GRAY,
    "text.color": NAVY,
    "font.size": 9,
    "axes.titlesize": 11,
    "axes.labelsize": 9,
    "axes.grid": True,
    "grid.color": "#EEF2F4",
    "grid.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.dpi": 140,
})


def load(name):
    with (R / name).open(newline="") as f:
        return list(csv.DictReader(f))


def save(fig, name):
    p = OUT / name
    fig.tight_layout()
    fig.savefig(p, bbox_inches="tight")
    plt.close(fig)
    print("wrote", p)


def chart_er_arrivals():
    wt = load("wait_times.csv")
    by_day = defaultdict(lambda: {"arrivals": 0, "lwbs": 0, "board_max": 0})
    for r in wt:
        if r["area"] != "er":
            continue
        d = r["ts_hour"][:10]
        by_day[d]["arrivals"] += int(r["arrivals"])
        by_day[d]["lwbs"] += int(r["lwbs"])
        b = int(r["patients_boarding"] or 0)
        if b > by_day[d]["board_max"]:
            by_day[d]["board_max"] = b
    days = sorted(by_day)  # includes Sep 2 partial
    x = [datetime.fromisoformat(d) for d in days]
    arr = [by_day[d]["arrivals"] for d in days]
    board = [by_day[d]["board_max"] for d in days]
    fig, ax1 = plt.subplots(figsize=(8.2, 3.6))
    ax1.bar(x, arr, width=0.7, color=STEEL, label="ER arrivals")
    ax1.set_ylabel("Arrivals")
    ax1.set_xlabel("")
    ax2 = ax1.twinx()
    ax2.plot(x, board, color=RED, marker="o", linewidth=1.6, markersize=4, label="Peak boarding (census)")
    ax2.set_ylabel("Patients boarding")
    ax2.spines["right"].set_visible(True)
    ax2.grid(False)
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.autofmt_xdate(rotation=40, ha="right")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left", frameon=False)
    ax1.set_title(f"ER arrivals and peak boarding — 20 Aug to {SNAPSHOT.day} {SNAPSHOT.strftime('%b %Y')} (07:00)")
    ax1.annotate("Tue 1 Sep evening surge",
                 xy=(datetime(2026, 9, 1), by_day["2026-09-01"]["arrivals"]),
                 xytext=(datetime(2026, 8, 26), max(arr) * 0.92),
                 arrowprops=dict(arrowstyle="->", color=AMBER),
                 color=AMBER, fontsize=8)
    fig.text(0.01, 0.01, f"Synthetic data — Morut ops  |  {SNAPSHOT.day} {SNAPSHOT.strftime('%b')} is a partial day to 07:00", fontsize=7, color=GRAY)
    save(fig, "er_arrivals_boarding.png")


def chart_occupancy():
    beds = load("beds.csv")
    order = ["W-ICU", "W-HDU", "W-ISO", "W-OBS", "W-PED", "W-CAR", "W-ORT", "W-SUR", "W-MSA", "W-MSB"]
    labels, occ_p, res_p, other = [], [], [], []
    names = {}
    for wid in order:
        w = [b for b in beds if b["ward_id"] == wid]
        n = len(w)
        names[wid] = w[0]["ward_name"]
        occ = sum(1 for b in w if b["status"] == "occupied")
        res = sum(1 for b in w if b["status"] == "reserved")
        labels.append(names[wid])
        occ_p.append(100 * occ / n)
        res_p.append(100 * res / n)
    fig, ax = plt.subplots(figsize=(8.2, 3.8))
    y = np.arange(len(labels))
    ax.barh(y, occ_p, color=NAVY, label="Occupied")
    ax.barh(y, res_p, left=occ_p, color=AMBER, label="Reserved (07:00 allocation)")
    ax.axvline(85, color=STEEL, linestyle="--", linewidth=0.9, label="85% reference")
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Percent of staffed beds")
    ax.set_xlim(0, 100)
    ax.invert_yaxis()
    ax.set_title(f"Bed occupancy by ward — {SNAP_LABEL} America/Chicago")
    ax.legend(loc="lower right", frameon=False, fontsize=8)
    fig.text(0.01, 0.01, "Synthetic data — Morut ops  |  Occupied excludes reserved/cleaning/blocked", fontsize=7, color=GRAY)
    save(fig, "occupancy_by_ward.png")


def chart_waits():
    wt = load("wait_times.csv")
    # daily median of hourly medians for er, casualty; OPD medicine clinic hours
    series = {"er": defaultdict(list), "casualty": defaultdict(list), "opd_medicine": defaultdict(list)}
    for r in wt:
        if r["area"] not in series:
            continue
        if not r["median_door_to_provider_min"]:
            continue
        d = r["ts_hour"][:10]
        series[r["area"]][d].append(float(r["median_door_to_provider_min"]))
    days = sorted(set().union(*[s.keys() for s in series.values()]))
    x = [datetime.fromisoformat(d) for d in days]
    fig, ax = plt.subplots(figsize=(8.2, 3.6))
    styles = {
        "er": (RED, "ER"),
        "casualty": (STEEL, "Casualty"),
        "opd_medicine": (GREEN, "OPD Medicine"),
    }
    for key, (color, lab) in styles.items():
        y = [float(np.median(series[key][d])) if series[key][d] else np.nan for d in days]
        ax.plot(x, y, color=color, marker="o", markersize=3.5, linewidth=1.5, label=lab)
    ax.axhline(20, color=AMBER, linestyle="--", linewidth=0.9, label="ER target 20 min")
    ax.set_ylabel("Median door-to-provider (min)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.autofmt_xdate(rotation=40, ha="right")
    ax.set_title("Median door-to-provider — ER vs Casualty vs OPD Medicine")
    ax.legend(loc="upper left", frameon=False, ncol=2)
    fig.text(0.01, 0.01, "Synthetic data — Morut ops  |  Daily median of hourly medians", fontsize=7, color=GRAY)
    save(fig, "median_waits.png")


def chart_rn_nights():
    st = load("staffing.csv")
    # last 7 completed nights ending at SNAPSHOT (night of D is shift ending D+1 07:00)
    last_night = (SNAPSHOT - timedelta(days=1)).date()
    days = [(last_night - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    want = set(days)
    rows = [r for r in st if r["shift"] == "night" and r["shift_date"] in want]
    bud, act = [], []
    msb_gap = []
    for d in days:
        sub = [r for r in rows if r["shift_date"] == d]
        bud.append(sum(int(r["budgeted_rn"]) for r in sub))
        act.append(sum(int(r["actual_rn"]) for r in sub))
        msb = next(r for r in sub if r["unit"] == "MedSurg B")
        msb_gap.append(int(msb["budgeted_rn"]) - int(msb["actual_rn"]))
    x = np.arange(len(days))
    fig, ax = plt.subplots(figsize=(8.2, 3.6))
    w = 0.36
    ax.bar(x - w / 2, bud, w, color=LIGHT, edgecolor=NAVY, label="Budgeted RN")
    ax.bar(x + w / 2, act, w, color=NAVY, label="Actual RN")
    ax.set_xticks(x)
    ax.set_xticklabels([datetime.fromisoformat(d).strftime("%d %b") for d in days])
    ax.set_ylabel("Night-shift RNs (all units)")
    ax.set_title("Night-shift RN staffing — actual vs budgeted (last 7 nights)")
    ax.legend(loc="upper right", frameon=False)
    # annotate the night with the largest RN gap if any
    gaps = []
    for i, d in enumerate(days):
        sub = [r for r in rows if r["shift_date"] == d]
        gap = sum(int(r["budgeted_rn"]) - int(r["actual_rn"]) for r in sub)
        gaps.append((gap, i, d))
    gap, i, d = max(gaps)
    if gap > 0:
        ax.annotate(f"Short {gap} RN ({d[5:]})",
                    xy=(i + w / 2, act[i]),
                    xytext=(max(0, i - 2.1), min(act) - 4),
                    arrowprops=dict(arrowstyle="->", color=RED),
                    color=RED, fontsize=8)
    fig.text(0.01, 0.01, f"Synthetic data — Morut ops  |  Nights ending at {SNAP_LABEL}", fontsize=7, color=GRAY)
    save(fig, "rn_nights.png")


if __name__ == "__main__":
    chart_er_arrivals()
    chart_occupancy()
    chart_waits()
    chart_rn_nights()
