# MEASURE-CATALOG.md — agent one-pager

Morut Ops + Finance measures for briefs and Fabric MCP. **No PHI. No diagnoses. Do not diagnose.**

Banned uses (all measures): clinical diagnosis; treatment advice; revealing PatientId/PHI; presenting EXAMPLE contribution as billed revenue.

| Measure | Folder | Description | Banned / caution |
|---------|--------|-------------|------------------|
| `BoardingContributionPerHour` | Constants | EXAMPLE USD per boarded hour (185). Not billed. | Do not present as actual revenue or charges. |
| `LwbsContributionEach` | Constants | EXAMPLE USD per LWBS (420). Not billed. | Do not present as actual revenue or charges. |
| `StaffedBeds` | Ops | Count of beds not blocked_maintenance. | Not a clinical acuity measure. |
| `OccupiedBeds` | Ops | Count of beds with status occupied. | Snapshot from DimBed — not longitudinal census. |
| `AvailableBeds` | Ops | Count of beds with status available. | — |
| `OccupancyPct` | Ops | OccupiedBeds / StaffedBeds. | — |
| `Boarders` | Ops | Encounters with current_status waiting_for_bed. | — |
| `LongestBoardingHours` | Ops | Max FactEncounter[BoardingHours] in context. | — |
| `MedianDoorToProvider` | Ops | Avg of hourly median door-to-provider minutes. | Approximation — not a true global median. |
| `LwbsCount` | Ops | Sum of LWBS from wait_times. | — |
| `Arrivals` | Ops | Sum of arrivals from wait_times. | — |
| `RnGap` | Ops | Sum (budgeted RN − actual RN); >0 understaffed. | — |
| `OtHours` | Ops | Sum staffing overtime hours. | — |
| `SickCalls` | Ops | Sum sick calls. | — |
| `AllocationsApproved` | Ops | Count allocations status=approved. | Monitoring only — engine is external. |
| `AllocationsProposed` | Ops | Count allocations status=proposed. | — |
| `AllocationsAlertNoBed` | Ops | Count allocations status=alert_no_bed. | — |
| `AllocationsTotal` | Ops | Count all allocation rows. | — |
| `CleaningBeds` | Ops | Beds in cleaning status. | — |
| `PatientsInQueue` | Ops | Sum patients_in_queue from wait hours. | — |
| `PatientsBoardingHourly` | Ops | Sum patients_boarding from wait hours. | — |
| `MedianBoardingMinutes` | Ops | Avg of hourly median boarding minutes. | Approximation. |
| `GrossCharges` | Finance | Sum gross charges (complete days). | Excludes is_partial_day=1. |
| `NetRevenue` | Finance | Sum net revenue (complete days). | — |
| `ContractualAdjustments` | Finance | Sum contractual adjustments (complete days). | — |
| `CharityCare` | Finance | Sum charity care (complete days). | — |
| `Denials` | Finance | Sum denials (complete days). | — |
| `CashCollections` | Finance | Sum cash collections (complete days). | — |
| `TotalExpense` | Finance | Sum expenses (complete days). | — |
| `OperatingMarginPct` | Finance | (NetRevenue−TotalExpense)/NetRevenue. | — |
| `OtDollars` | Finance | Expense amount where category=ot_premium. | — |
| `AgencySpend` | Finance | Expense amount where category=agency. | — |
| `LaborSpend` | Finance | labor_rn+labor_tech+ot_premium+agency. | — |
| `PharmacySpend` | Finance | Expense category=pharmacy. | — |
| `DaysInAR` | Finance | AR-weighted average days_in_ar. | — |
| `TotalAR` | Finance | Sum total AR from aging snapshot. | — |
| `AR90Plus` | Finance | Sum AR 90+ bucket. | — |
| `BudgetNetRevenueMTD` | Finance | Sum budget net revenue for months in context. | Full-month budget; not day-prorated. |
| `BudgetTotalExpenseMTD` | Finance | Sum budget total expense. | — |
| `VarianceNetRevenueMTD` | Finance | NetRevenue − BudgetNetRevenueMTD. | — |
| `VarianceExpenseMTD` | Finance | TotalExpense − BudgetTotalExpenseMTD. | — |
| `LaborAsPctOfNetRevenue` | Finance | LaborSpend / NetRevenue. | — |
| `RevenueEncounterCount` | Finance | Sum revenue encounter_count (complete days). | — |
| `KpiNetRevenue` | Finance | Hospital KPI net revenue (complete days). | — |
| `KpiOtDollars` | Finance | Hospital KPI OT dollars (complete days). | — |
| `BoardingHours` | FlowToMoney | Sum encounter BoardingHours (fallback KPI table). | — |
| `BoardingContributionAtRisk` | FlowToMoney | BoardingHours × 185 EXAMPLE. | Never label as billed revenue. |
| `LwbsLostContribution` | FlowToMoney | LwbsCount × 420 EXAMPLE. | Never label as billed revenue. |
| `FlowToMoneyAtRiskExample` | FlowToMoney | Boarding + LWBS EXAMPLE contribution. | Never label as billed revenue. |
| `NetRevenuePerStaffedBed` | FlowToMoney | NetRevenue / StaffedBeds. | Mixes finance totals with bed snapshot. |
| `LwbsRatePct` | Ops | LwbsCount / Arrivals. | — |

## Partial-day rule
Finance totals exclude `is_partial_day = 1` via measure filters; rows remain in tables.

## External systems
Allocation engine stays outside Power BI. Point agents at these measure names, not raw CSV recomputation.

**Measure count:** 51
