"""
Warehouse geometry & routing model - BinFlow case study (Meridian Components).

Layout (fictional, single hall):
    - 6 aisles: A..F, desk sits in front of aisle A
    - 24 bays per aisle, 4 levels per bay (A..D)  -> 576 bins
    - Bin address grammar: <AISLE>-<BAY:02d>-<LEVEL>   e.g. "C-07-B"

Routing policy (return routing, conservative):
    For each order the picker starts at the pack desk, and for every aisle
    that contains at least one pick line, walks to the deepest required bay
    and back. Cross-aisle travel equals a round trip to the farthest aisle.
    This deliberately simple policy is applied IDENTICALLY before and after
    re-slotting, so the relative saving is model-consistent.
"""

AISLES = "ABCDEF"
N_BAYS = 24
LEVELS = "ABCD"

CROSS_PITCH = 3.4   # m between aisle centrelines
CROSS_OFFSET = 2.0  # m from desk to aisle A centreline
BAY_PITCH = 1.35    # m of depth per bay

def aisle_cross_dist(aisle: str) -> float:
    """One-way distance from desk to the mouth of an aisle."""
    return CROSS_OFFSET + AISLES.index(aisle) * CROSS_PITCH

def bay_depth(bay: int) -> float:
    """One-way depth from aisle mouth to a bay."""
    return bay * BAY_PITCH

def bin_roundtrip(aisle: str, bay: int) -> float:
    """Round-trip distance desk -> single bin -> desk (used for ranking bins)."""
    return 2.0 * (aisle_cross_dist(aisle) + bay_depth(bay))

def route_length(lines) -> float:
    """
    Route length for one order under the return-routing policy.
    `lines` is an iterable of (aisle, bay) tuples.
    """
    deepest = {}
    for aisle, bay in lines:
        if bay > deepest.get(aisle, 0):
            deepest[aisle] = bay
    if not deepest:
        return 0.0
    cross = 2.0 * max(aisle_cross_dist(a) for a in deepest)
    in_aisle = sum(2.0 * bay_depth(b) for b in deepest.values())
    return cross + in_aisle

def all_bins():
    """All bins ordered by round-trip distance (closest first)."""
    bins = [(a, b, lvl) for a in AISLES for b in range(1, N_BAYS + 1) for lvl in LEVELS]
    return sorted(bins, key=lambda x: (bin_roundtrip(x[0], x[1]), x[2]))

def bin_id(aisle: str, bay: int, level: str) -> str:
    return f"{aisle}-{bay:02d}-{level}"
