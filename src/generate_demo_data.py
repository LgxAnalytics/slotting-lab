"""
Synthetic data generator - BinFlow case study.

Fictional company: Meridian Components (industrial IoT hardware distributor).
100% of the data produced here is synthetic and randomly generated. It is
statistically SEEDED to reproduce four common mid-size warehouse pathologies:

    P1  Pareto-skewed SKU velocity   - a small share of SKUs dominates picks
    P2  Legacy category-block slotting - bins assigned by product family,
                                         velocity ignored
    P3  Device <-> accessory affinity  - batteries/PSUs co-picked with devices,
                                         but stored aisles apart
    P4  Sustained YoY volume growth    - the pathology compounds every year

Outputs (./data):
    catalog.csv          SKU master (sku, name, category, paired accessories)
    slotting_before.csv  legacy bin assignment
    entries.csv          order lines 2020 -> 2026-H1 (order_id, ts, sku, qty, bin)
"""

from pathlib import Path
import numpy as np
import pandas as pd

from warehouse_model import all_bins, bin_id, bin_roundtrip, AISLES

SEED = 42
rng = np.random.default_rng(SEED)

COMPANY = "Meridian Components"
BASE_ORDERS_2020 = 5200
YOY_GROWTH = 1.16
YEARS = list(range(2020, 2027))          # 2026 = half year
H1_FACTOR = 0.55

CATEGORIES = [
    ("HND", "Handheld Terminal", 22),
    ("GTW", "IoT Gateway",       12),
    ("SNS", "Sensor Node",       26),
    ("BAT", "Battery Pack",      34),
    ("PSU", "Charger / Dock",    16),
    ("CBL", "Cable & Adapter",   32),
    ("ACC", "Mount & Accessory", 38),
]
DEVICE_CATS = {"HND", "GTW", "SNS"}

ADJ = ["Nova", "Vertex", "Atlas", "Orion", "Pulse", "Titan", "Echo", "Zephyr",
       "Falcon", "Delta", "Sigma", "Lumen", "Vector", "Cobalt", "Onyx", "Argon"]


def build_catalog() -> pd.DataFrame:
    rows = []
    for code, cat_name, n in CATEGORIES:
        for i in range(n):
            rows.append({
                "sku": f"{code}-{1000 + i}",
                "name": f"{rng.choice(ADJ)} {cat_name} {rng.integers(10, 99)}",
                "category": code,
            })
    cat = pd.DataFrame(rows)

    # P3 - pair every device with a battery and a charger (round-robin)
    bats = cat.loc[cat.category == "BAT", "sku"].tolist()
    psus = cat.loc[cat.category == "PSU", "sku"].tolist()
    devices = cat.category.isin(DEVICE_CATS)
    cat["paired_bat"] = None
    cat["paired_psu"] = None
    for j, idx in enumerate(cat.index[devices]):
        cat.at[idx, "paired_bat"] = bats[j % len(bats)]
        cat.at[idx, "paired_psu"] = psus[j % len(psus)]

    # P1 - Zipf-like velocity weights, decoupled from category order
    ranks = rng.permutation(len(cat)) + 1
    w = ranks.astype(float) ** -0.85
    cat["velocity_w"] = w / w.sum()
    return cat


def legacy_slotting(cat: pd.DataFrame) -> pd.DataFrame:
    """P2 - category blocks in alphabetical order, shuffled inside a block."""
    bins = all_bins()                                  # closest-first
    assign, cursor = [], 0
    for code in sorted(c[0] for c in CATEGORIES):      # ACC, BAT, CBL, ...
        skus = cat.loc[cat.category == code, "sku"].sample(frac=1, random_state=SEED).tolist()
        block = bins[cursor:cursor + len(skus)]
        cursor += len(skus)
        for sku, (a, b, lvl) in zip(skus, block):
            assign.append({"sku": sku, "bin": bin_id(a, b, lvl), "aisle": a, "bay": b,
                           "level": lvl, "roundtrip_m": round(bin_roundtrip(a, b), 1)})
    return pd.DataFrame(assign)


def generate_orders(cat: pd.DataFrame) -> pd.DataFrame:
    sku_arr = cat["sku"].to_numpy()
    p = cat["velocity_w"].to_numpy()
    pair_bat = dict(zip(cat["sku"], cat["paired_bat"]))
    pair_psu = dict(zip(cat["sku"], cat["paired_psu"]))
    is_device = set(cat.loc[cat.category.isin(DEVICE_CATS), "sku"])

    rows, order_id = [], 0
    for yi, year in enumerate(YEARS):
        n_orders = int(BASE_ORDERS_2020 * YOY_GROWTH ** yi * (H1_FACTOR if year == 2026 else 1))
        max_day = 181 if year == 2026 else 365
        days = rng.integers(0, max_day, n_orders)
        for d in days:
            order_id += 1
            ts = pd.Timestamp(year, 1, 1) + pd.Timedelta(days=int(d))
            picked = set(rng.choice(sku_arr, size=1 + rng.poisson(2.2), p=p))
            extra = set()
            for s in sorted(picked):                           # P3 affinity (sorted -> deterministic)
                if s in is_device:
                    if rng.random() < 0.62:
                        extra.add(pair_bat[s])
                    if rng.random() < 0.27:
                        extra.add(pair_psu[s])
            for s in sorted(picked | extra):
                rows.append((order_id, ts, s, int(1 + rng.geometric(0.55))))
    df = pd.DataFrame(rows, columns=["order_id", "ts", "sku", "qty"])
    return df.sort_values(["ts", "order_id"], ignore_index=True)


def main():
    out = Path(__file__).resolve().parents[1] / "data"
    out.mkdir(exist_ok=True)

    cat = build_catalog()
    slot = legacy_slotting(cat)
    entries = generate_orders(cat).merge(slot[["sku", "bin", "aisle", "bay"]], on="sku")

    cat.to_csv(out / "catalog.csv", index=False)
    slot.to_csv(out / "slotting_before.csv", index=False)
    entries.to_csv(out / "entries.csv", index=False)

    print(f"{COMPANY} - synthetic dataset ready")
    print(f"  SKUs:        {len(cat)}")
    print(f"  Orders:      {entries.order_id.nunique():,}")
    print(f"  Order lines: {len(entries):,}  ({entries.ts.min().date()} -> {entries.ts.max().date()})")


if __name__ == "__main__":
    main()
