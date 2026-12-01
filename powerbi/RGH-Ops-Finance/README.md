# Morut Ops + Finance — Power BI package

Morut synthetic **operations + finance** semantic model.
**No PHI. No diagnoses. Do not diagnose.**

Source CSVs live under `pDataRoot` (ops) and `pDataRoot/finance/` (finance).

## 1. Open Power BI Desktop → New → blank

Create a new blank report (File → New, or Get Data from a blank canvas).

## 2. Set parameter `pDataRoot` (or edit M)

1. Home → **Transform data** → **Manage Parameters** → New.
2. Name: `pDataRoot`
3. Type: Text
4. Current value (Linux/box): `/workspace/hospital-ops`
5. On Windows, point at your local copy, e.g. `C:\data\hospital-ops`.

Every query under `m/*.m` references `pDataRoot & "/..."` and `pDataRoot & "/finance/..."`.

## 3. Run each M query / or use a combined loader

For each file in `m/`:

1. Home → **Get data** → **Blank query** → Advanced Editor.
2. Paste the contents of the `.m` file (skip or keep the header comments).
3. Name the query exactly as the file stem (`DimDate`, `FactEncounter`, …).
4. Close & Apply.

Suggested load order: dimensions first (`DimDate`, `DimWard`, `DimCostCenter`, `DimBed`, `DimSource`, `DimPayer`, `DimShift`), then facts.

Alternatively: **Get data → Folder** on the CSV folders, then reshape to match the M logic (calculated columns such as `BoardingHours` and `DateKey` still need the M or DAX equivalents).

## 4. Create relationships from `relationships.csv`

Model view → Manage relationships. Import guidance is in `relationships.csv`:

| Column | Meaning |
|--------|---------|
| from_table / from_col | many side |
| to_table / to_col | one side (dimension) |
| cardinality | `many_to_one` |
| cross_filter | `single` (from fact → dim) |

Mark `DimDate[Date]` as the **Date** table. Hide technical keys (`*DateKey`, `PatientId`) from the report view where possible.

## 5. Paste `MEASURES.dax`

Use Tabular Editor (DAX script) or create measures manually from `MEASURES.dax`.
Organize display folders: **Ops**, **Finance**, **FlowToMoney**, **Constants**.

See also `/workspace/hospital-ops/powerbi/MEASURE-CATALOG.md` for agent-facing one-liners.

## 6. Publish to Fabric workspace

1. File → **Publish** → select your Fabric / Power BI workspace.
2. Confirm dataset + report land in the target workspace.
3. Optionally replace Desktop CSV paths with a Lakehouse / Dataflow Gen2 pointing at the same files.

## 7. Enable tenant MCP preview; register Entra app; connect remote MCP

1. Fabric / Power BI admin: enable **tenant MCP preview** (tenant settings).
2. Register an **Entra ID app** with permission to call Fabric APIs for the workspace.
3. Connect remote MCP endpoint:

   `https://api.fabric.microsoft.com/v1/mcp/powerbi`

4. Authenticate the agent/tooling with the Entra app (client credentials or interactive per your org policy).

## 8. Point agent briefs at measures; allocation engine stays outside PBI

- Agent morning / CFO briefs should cite **measure names** from `MEASURES.dax` / `MEASURE-CATALOG.md`, not ad-hoc CSV math.
- The **bed allocation engine** (`allocate_beds.py` / audit JSON) stays **outside** Power BI. PBI consumes `allocations.csv` as `FactAllocation` for monitoring only.
- NLQ / Copilot: load `synonyms.json` concepts into Q&A synonyms; respect **banned NLQ** in `MODEL.md`.

## Quick file map

| Path | Purpose |
|------|---------|
| `m/*.m` | Power Query (M) for each table |
| `MEASURES.dax` | All DAX measures |
| `relationships.csv` | Star-schema relationships |
| `MODEL.md` | Grains, RLS notes, banned NLQ |
| `rls-roles.md` | Role filters |
| `synonyms.json` | Copilot / Q&A synonyms |
| `sample-dashboard-pages.md` | Suggested report pages |
| `tmdl/` | Lightweight table/measure stubs |

## Assumptions

- Snapshot clock for open boarding: **2026-09-09 07:00 America/Chicago (−05:00)**.
- DimDate span: **2026-08-01 → 2026-09-09** (covers ops + finance CSVs).
- `BoardingContributionPerHour = 185` and `LwbsContributionEach = 420` are **EXAMPLE** planning constants, not billed revenue.
- `is_partial_day = 1` rows stay in fact tables; measures filter them out of day-over-day finance totals.

## Market intelligence (PUBLIC / MARKET data)

- Table `FactMarketIntel` (`m/FactMarketIntel.m`) loads `market_intel/market_intel.csv` — external, publicly sourced items (CMS, Federal Register, openFDA, Census, press releases). `data_class = PUBLIC_MARKET` on every row; keep it on its own report page, labelled "Public/market data", and do **not** relate it to internal synthetic fact tables (optionally relate `date` → `DimDate[Date]`, single direction).
- Columns: date, area (competitor|payer|demand|supply|regulatory), headline, source_url (set Data category = Web URL), source_name, published, summary, relevance, data_class, collected_via.
- Refresh: `python3 market_intel/market_intel.py --date YYYY-MM-DD` then refresh the dataset.
- Suggested measure: `Market Items High = CALCULATE(COUNTROWS(FactMarketIntel), FactMarketIntel[relevance] = "high")`.
- RLS: see "App roles" in `rls-roles.md` (ops_manager sees only demand + regulatory areas).
