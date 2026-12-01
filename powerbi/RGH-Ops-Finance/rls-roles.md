# RLS roles — Morut Ops + Finance

Apply in Power BI **Manage roles**. Use USERNAME()/USERPRINCIPALNAME() mapping tables in production; filters below are **demo predicates** on the semantic model.

Shared rules for all roles:

- Never surface `PatientId` on visuals.
- Finance EXAMPLE contribution measures remain EXAMPLE — not billed.
- No diagnosis fields exist; do not invent them.

---

## house_supervisor

**Intent:** House-wide bed / flow / staffing oversight.

**Filter tables:**

| Table | DAX filter |
|-------|------------|
| DimWard | `TRUE()` — all wards |
| DimBed | `TRUE()` |
| FactStaffing | `TRUE()` |
| FactWaitHour | `TRUE()` |
| FactAllocation | `TRUE()` |
| FactEncounter | `TRUE()` — but reports must not show PatientId |
| FactRevenueDaily | `FALSE()` — no detailed revenue |
| FactExpenseDaily | `FALSE()` |
| FactBudgetMonthly | `FALSE()` |
| FactARAging | `FALSE()` |
| FactFinanceKPI | optional `TRUE()` for boarding/LWBS KPI columns only via dedicated page |

**Allowed measures:** Ops + FlowToMoney EXAMPLE; high-level BoardingHours / LwbsCount.  
**Denied:** payer-level AR, budget variances, cost-center P&L.

---

## bed_manager

**Intent:** Bed board, allocations, occupancy by ward.

**Filter tables:**

| Table | DAX filter |
|-------|------------|
| DimBed | `TRUE()` |
| DimWard | `TRUE()` |
| FactAllocation | `TRUE()` |
| FactBedEvent | `TRUE()` |
| FactEncounter | `[CurrentStatus] IN { "waiting_for_bed", "admitted_in_bed", "in_er_treatment" }` |
| FactStaffing | `TRUE()` for census context |
| FactRevenueDaily / Expense / Budget / AR | `FALSE()` |

**Allowed measures:** StaffedBeds, OccupiedBeds, OccupancyPct, AvailableBeds, Boarders, LongestBoardingHours, Allocations*.  
**Denied:** NetRevenue, Denials, DaysInAR, budget measures.

---

## cfo

**Intent:** Full finance + flow-to-money; limited raw encounter PHI columns.

**Filter tables:**

| Table | DAX filter |
|-------|------------|
| FactRevenueDaily | `TRUE()` |
| FactExpenseDaily | `TRUE()` |
| FactBudgetMonthly | `TRUE()` |
| FactARAging | `TRUE()` |
| FactFinanceKPI | `TRUE()` |
| DimCostCenter / DimPayer / DimDate | `TRUE()` |
| FactEncounter | `TRUE()` for aggregate boarding/LWBS only — hide PatientId, Age, Sex on CFO pages |
| FactAllocation | `TRUE()` optional for throughput dollars context |

**Allowed measures:** all Finance + FlowToMoney + Ops aggregates.  
**Denied:** row-level encounter browsing in NLQ (use aggregates).

---

## clinic_lead

**Intent:** Ambulatory / OPD + related cost centers; own clinic footprint.

**Filter tables (demo — OPD / Medicine-facing):**

| Table | DAX filter |
|-------|------------|
| DimWard | `[WardName] IN { "OPD Medicine", "OPD Cardiology", "OPD Pediatrics", "OPD Orthopedics", "OPD Surgery", "MedSurg A", "MedSurg B", "Observation" }` |
| DimCostCenter | `[CostCenterId] IN { "CC-OPD", "CC-MSA", "CC-MSB", "CC-OBS" }` |
| FactWaitHour | `[Area] IN { "opd_medicine", "opd_cardiology", "opd_pediatrics", "opd_orthopedics", "opd_surgery" }` |
| FactStaffing | `[WardName] IN { "OPD Medicine", "OPD Cardiology", "OPD Pediatrics", "OPD Orthopedics", "OPD Surgery", "MedSurg A", "MedSurg B", "Observation" }` |
| FactRevenueDaily | related cost centers only (via DimCostCenter RLS) |
| FactExpenseDaily | related cost centers only |
| FactEncounter | `[SourceKey] = "opd"` |
| ICU / ER beds | not in DimWard filter → hidden |

**Allowed measures:** clinic waits, OPD staffing gaps, CC-level NetRevenue/Expense for mapped CCs.  
**Denied:** hospital-wide AR, ICU boarders list, full FactAllocation.

---

## Implementation tips

1. Create roles with the table filters above.
2. Test as role in Desktop before publish.
3. In Fabric, map Entra groups → roles.
4. For NLQ, combine RLS with `synonyms.json` banned phrases in `MODEL.md`.

---

# App roles (match `scripts/access_control.py` / `docs/PERMISSIONS.md`)

Create these four roles in **Modeling → Manage roles**. In production, map AAD users/groups to roles in the Service (dataset → Security); do not hard-code names in DAX.

## cfo
| Table | DAX filter |
|---|---|
| FactRevenueDaily, FactExpenseDaily, FactBudgetMonthly, FactARAging, FactFinanceKPI, DimPayer, DimCostCenter | `TRUE()` |
| FactMarketIntel | `TRUE()` |
| FactEncounter, FactWaitHour, FactAllocation, FactStaffing, FactMedsWardDay | `FALSE()` — ops via summary KPIs in FactFinanceKPI only |
| DimWard, DimBed | `TRUE()` (dimensions only) |

## ops_manager
| Table | DAX filter |
|---|---|
| FactEncounter, FactWaitHour, FactAllocation, FactStaffing, FactMedsWardDay, DimWard, DimBed, DimShift | `TRUE()` |
| FactRevenueDaily, FactExpenseDaily, FactBudgetMonthly, FactARAging, DimCostCenter | `FALSE()` |
| FactFinanceKPI | `TRUE()` (boarding/LWBS ops KPIs; hide $ columns via OLS) |
| FactMarketIntel | `FactMarketIntel[area] IN {"demand", "regulatory"}` |

## analyst
All tables `TRUE()` (read-only is enforced by workspace **Viewer** role — no Build/edit; approvals happen outside Power BI in `allocate_beds.py`, which requires `beds.approve_high_risk`).

## admin
No data role (manages users/workspace membership only). If a model role is required: all fact tables `FALSE()`.

Validate with **View as → role** for each. Never expose `PatientId`.
