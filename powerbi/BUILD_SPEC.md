# Power BI layer - build spec

Interactive consumption layer on top of the same synthetic dataset. Goal: one .pbix
with a **scenario story** (legacy vs velocity+affinity) a recruiter can click through.

Prerequisite: run the Python pipeline once so `data/*.csv` exists
(`generate_demo_data.py` → `optimize.py`).

## 1. Data model (star-ish)

| Table (Get Data → Text/CSV) | Grain | Role |
|---|---|---|
| `orders_routes.csv` | 1 row = 1 order | **FactOrders** - `m_before`, `m_after` precomputed by the identical routing model (keeps DAX honest - no per-line distance abuse) |
| `entries.csv` | 1 row = 1 order line | **FactPicks** - heat maps, Pareto, SKU drill |
| `catalog.csv` | 1 row = 1 SKU | **DimSKU** |
| `slotting_before.csv` + `slotting_after.csv` | 1 row = 1 SKU | **DimSlot** - append with added column `scenario` = "Legacy" / "Optimised" (Power Query → Append Queries) |

Relationships: `FactPicks[sku] → DimSKU[sku]` (many-to-one), `FactPicks[order_id] → FactOrders[order_id]`.
Keep DimSlot disconnected - it feeds the heat-map matrix filtered by a `scenario` slicer.

## 2. Core DAX measures

```dax
Total Lines      = COUNTROWS ( FactPicks )
Km Before        = DIVIDE ( SUM ( FactOrders[m_before] ), 1000 )
Km After         = DIVIDE ( SUM ( FactOrders[m_after] ), 1000 )
Route Reduction  = 1 - DIVIDE ( [Km After], [Km Before] )
Hours Recovered  = ( [Km Before] - [Km After] ) * 1000 / 1.25 / 3600
Avg Route Before = AVERAGE ( FactOrders[m_before] )
Avg Route After  = AVERAGE ( FactOrders[m_after] )
Pick Visits      = COUNTROWS ( FactPicks )   -- use on aisle × bay matrix
```

## 3. Report pages

| Page | Visuals |
|---|---|
| **1 · Diagnosis** | KPI cards (Total Lines, Km Before, Hours), column chart lines/year, Pareto (line+column combo on DimSKU by rank), matrix `aisle` × `bay` with `Pick Visits` + conditional background (heat map), scenario slicer set to *Legacy* |
| **2 · Optimisation** | Same matrix with slicer flipped to *Optimised*, clustered bar Km Before vs After, big card `Route Reduction`, card `Hours Recovered`, histogram (`m_before`/`m_after` binned) |
| **3 · SKU Explorer** | Table: sku, name, category, picks, bin before → after, `roundtrip_m` delta; drill from any visual |

Heat-map matrix trick: Format → Cell elements → Background color → gradient on `Pick Visits`,
turn row/column subtotals off, shrink font → warehouse floor emerges.

## 4. Publishing reality check

- Power BI **Desktop** is free (Windows) - authoring costs nothing.
- Power BI **Service** requires an organisational e-mail (consumer Gmail/Outlook is
  rejected). Do **not** use an employer tenant for a personal portfolio.
- Portfolio-safe distribution: commit the `.pbix` here + export each page as PNG into
  `powerbi/screenshots/` and embed in the main README; optionally host interactively
  on novypro.com (free BI portfolio host) and link it.

## 5. Definition of done

- [ ] .pbix committed in `powerbi/`
- [ ] 3 pages built, scenario slicer works
- [ ] Page screenshots embedded in root README
- [ ] Measures documented (this file) match the .pbix
