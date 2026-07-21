"""
Step 2 - Slotting optimisation (AFTER state).

Strategy (velocity + affinity hybrid):
    1. Rank all bins by round-trip distance from the pack desk.
    2. Rank all SKUs by pick velocity, assign greedily (fastest -> closest).
    3. Affinity pass: for every device SKU, pull its paired battery into a
       physically adjacent bin (same aisle, bay distance <= 1) via swaps.

Re-runs the SAME return-routing model on the SAME synthetic order history
with the new bin map, then renders dashboards/02_after_optimization.png
and writes data/slotting_after.csv.
"""

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from warehouse_model import AISLES, N_BAYS, all_bins, bin_id, bin_roundtrip, route_length

GREEN, DARK, GRID, RED = "#1F7A5C", "#2B2D33", "#E8E8E8", "#D64541"
ROOT = Path(__file__).resolve().parents[1]


def optimized_slotting(cat: pd.DataFrame, velocity: pd.Series) -> pd.DataFrame:
    order = velocity.reindex(cat.sku).fillna(0).sort_values(ascending=False).index.tolist()
    bins = all_bins()
    pos = {sku: bins[i] for i, sku in enumerate(order)}          # velocity pass

    # affinity pass - battery next to its device
    loc_of = dict(pos)
    devices = cat.dropna(subset=["paired_bat"]).set_index("sku")["paired_bat"]
    occupied = {v: k for k, v in loc_of.items()}
    for dev in order:
        if dev not in devices.index:
            continue
        bat = devices[dev]
        da, db, _ = loc_of[dev]
        ba, bb, _ = loc_of[bat]
        if da == ba and abs(db - bb) <= 1:
            continue                                             # already adjacent
        target = next(((a, b, l) for (a, b, l) in bins
                       if a == da and abs(b - db) <= 1 and occupied.get((a, b, l)) not in devices.index
                       and occupied.get((a, b, l)) != dev), None)
        if target is None:
            continue
        other = occupied.get(target)
        occupied[loc_of[bat]], loc_of[bat if other is None else other] = other, loc_of[bat]
        if other is not None:
            occupied[loc_of[other]] = other
        loc_of[bat] = target
        occupied[target] = bat

    rows = [{"sku": s, "bin": bin_id(*p), "aisle": p[0], "bay": p[1], "level": p[2],
             "roundtrip_m": round(bin_roundtrip(p[0], p[1]), 1)}
            for s, p in loc_of.items()]
    return pd.DataFrame(rows)


def per_order_routes(e: pd.DataFrame) -> pd.Series:
    """Route length (m) per order over the FULL history, return-routing policy."""
    return e.groupby("order_id").apply(
        lambda g: route_length(zip(g["aisle"], g["bay"])), include_groups=False)


def main():
    cat = pd.read_csv(ROOT / "data" / "catalog.csv")
    e = pd.read_csv(ROOT / "data" / "entries.csv", parse_dates=["ts"])
    velocity = e.groupby("sku").size()

    slot_after = optimized_slotting(cat, velocity)
    slot_after.to_csv(ROOT / "data" / "slotting_after.csv", index=False)

    e_after = e.drop(columns=["bin", "aisle", "bay"]).merge(
        slot_after[["sku", "bin", "aisle", "bay"]], on="sku")

    # full-history per-order routes for both scenarios -> BI fact table
    routes_b, routes_a = per_order_routes(e), per_order_routes(e_after)
    meta = e.groupby("order_id").agg(ts=("ts", "first"), lines=("sku", "size"))
    fact = meta.assign(m_before=routes_b, m_after=routes_a).reset_index()
    fact.to_csv(ROOT / "data" / "orders_routes.csv", index=False)

    y2025 = meta.ts.dt.year == 2025
    per_b, per_a = routes_b[y2025], routes_a[y2025]
    km_b, km_a = per_b.sum() / 1000.0, per_a.sum() / 1000.0
    red = 1 - km_a / km_b
    hours_saved = (km_b - km_a) * 1000 / 1.25 / 3600

    # ---------------- dashboard ----------------
    fig, ax = plt.subplots(2, 2, figsize=(15, 9.2))
    fig.suptitle("Meridian Components - Slotting Optimisation Result (synthetic data)",
                 fontsize=17, fontweight="bold", color=DARK, y=0.985)

    # p1 heat map AFTER
    hm = np.zeros((len(AISLES), N_BAYS))
    for (ai, bay), n in e_after.groupby(["aisle", "bay"]).size().items():
        hm[AISLES.index(ai), bay - 1] = n
    a = ax[0, 0]
    im = a.imshow(hm, cmap="YlGn", aspect="auto")
    a.set_yticks(range(len(AISLES)), [f"Aisle {c}" for c in AISLES])
    a.set_xticks(range(0, N_BAYS, 4), range(1, N_BAYS + 1, 4))
    a.set_xlabel("Bay (desk side -> deep)")
    a.set_title("Pick heat map AFTER - hot zone pulled to the desk", loc="left", fontweight="bold")
    fig.colorbar(im, ax=a, shrink=0.85, label="pick visits")

    # p2 km before/after
    a = ax[0, 1]
    bars = a.bar(["Legacy slotting", "Velocity + affinity"], [km_b, km_a], color=["#9AA3AD", GREEN], width=0.55)
    a.bar_label(bars, fmt="%.0f km", fontweight="bold")
    a.set_title("Picker travel, full year 2025 (identical routing model)", loc="left", fontweight="bold")
    a.annotate(f"-{red:.0%}", xy=(1, km_a), xytext=(0.42, km_b * 0.82),
               fontsize=26, fontweight="bold", color=GREEN)

    # p3 per-order distribution
    a = ax[1, 0]
    bins_h = np.linspace(0, max(per_b.max(), per_a.max()), 45)
    a.hist(per_b, bins=bins_h, alpha=0.55, color="#9AA3AD", label=f"before (avg {per_b.mean():.0f} m)")
    a.hist(per_a, bins=bins_h, alpha=0.65, color=GREEN, label=f"after (avg {per_a.mean():.0f} m)")
    a.set_title("Route length per order, 2025", loc="left", fontweight="bold")
    a.set_xlabel("metres per order"); a.legend(frameon=False)

    # p4 value summary
    a = ax[1, 1]
    a.axis("off")
    lines = [
        ("Annual travel removed", f"{km_b - km_a:,.0f} km"),
        ("Route reduction", f"-{red:.0%}"),
        ("Walking time recovered / yr", f"~{hours_saved:,.0f} h"),
        ("Physical moves required", f"{(slot_after.merge(pd.read_csv(ROOT / 'data' / 'slotting_before.csv')[['sku','bin']], on='sku', suffixes=('','_old')).query('bin != bin_old').shape[0])} bin changes"),
        ("Capex required", "0 EUR - relabel & move only"),
    ]
    for i, (k, v) in enumerate(lines):
        a.text(0.02, 0.88 - i * 0.17, k, fontsize=12.5, color=DARK)
        a.text(0.98, 0.88 - i * 0.17, v, fontsize=14, fontweight="bold", color=GREEN, ha="right")
    a.set_title("Value summary (synthetic scenario)", loc="left", fontweight="bold")

    for axx in ax.flat[:3]:
        axx.spines[["top", "right"]].set_visible(False)
        axx.grid(axis="y", color=GRID, lw=0.8)
        axx.set_axisbelow(True)

    fig.text(0.5, 0.005, "Synthetic dataset - fictional company. Same orders, same routing model, only the bin map changes.",
             ha="center", fontsize=8.5, color="#8A8F98")
    fig.tight_layout(rect=[0, 0.015, 1, 0.97])
    out = ROOT / "dashboards" / "02_after_optimization.png"
    fig.savefig(out, dpi=140)
    print(f"saved {out}")
    print(f"2025: {km_b:,.0f} km -> {km_a:,.0f} km   reduction -{red:.1%}   (~{hours_saved:,.0f} h/yr)")


if __name__ == "__main__":
    main()
