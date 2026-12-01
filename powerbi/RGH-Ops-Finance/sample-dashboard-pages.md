# sample-dashboard-pages.md — suggested report pages

Four **Ops** pages + four **CFO** pages. Visual titles in quotes. Prefer measures from `MEASURES.dax`.

---

## Ops 1 — Bed board (now)

- KPI cards: `StaffedBeds`, `OccupiedBeds`, `AvailableBeds`, `OccupancyPct`, `CleaningBeds`, `Boarders`
- Stacked bar: bed count by `DimBed[Status]` × `DimWard[WardName]`
- Table: wards sorted by occupancy (`OccupiedBeds` / `StaffedBeds`)
- Slicer: `DimWard[Department]`, `DimWard[LevelOfCare]`

## Ops 2 — Flow & waits

- KPI: `MedianDoorToProvider`, `PatientsInQueue`, `LwbsCount`, `LwbsRatePct`, `Arrivals`
- Line: `Arrivals` & `LwbsCount` by `DimDate[Date]` (area slicer `FactWaitHour[Area]`)
- Clustered bar: `MedianDoorToProvider` by Area (latest day)
- Card: `MedianBoardingMinutes`, `PatientsBoardingHourly`

## Ops 3 — Staffing

- KPI: `RnGap`, `OtHours`, `SickCalls`
- Matrix: `FactStaffing[ActualRn]` vs `BudgetedRn` by WardName × ShiftName
- Bar: `OtHours` by `DimDate[Date]`
- Conditional format: RnGap > 0 understaffed

## Ops 4 — Allocations monitor

- KPI: `AllocationsApproved`, `AllocationsProposed`, `AllocationsAlertNoBed`, `AllocationsTotal`
- Donut: allocation count by `FactAllocation[Status]`
- Table: recent allocations (AllocationId, Status, RiskFlag, Score, ProposedBedId) — **no PatientId**
- Note visual: “Allocation engine runs outside Power BI”

---

## CFO 1 — P&L pulse

- KPI: `NetRevenue`, `TotalExpense`, `OperatingMarginPct`, `CashCollections`
- Waterfall or stacked column: GrossCharges → adjustments → `NetRevenue` (use GrossCharges, ContractualAdjustments, CharityCare, Denials)
- Line (dual axis): NetRevenue vs TotalExpense by Date (complete days only via measures)
- Slicer: DimCostCenter, DimDate

## CFO 2 — Labor & premium pay

- KPI: `LaborSpend`, `OtDollars`, `AgencySpend`, `LaborAsPctOfNetRevenue`
- Stacked bar: expense by `ExpenseCategory` (labor_rn, labor_tech, ot_premium, agency)
- Line: `OtDollars` & ops `OtHours` by date (flow alignment)
- Matrix: cost center × labor categories

## CFO 3 — Budget vs actual (MTD)

- KPI: `BudgetNetRevenueMTD`, `VarianceNetRevenueMTD`, `BudgetTotalExpenseMTD`, `VarianceExpenseMTD`
- Bar: NetRevenue vs Budget by CostCenterName
- Table: monthly budget rows with variance measures
- Slicer: YearMonth / MonthStart

## CFO 4 — AR + FlowToMoney (EXAMPLE)

- KPI: `DaysInAR`, `TotalAR`, `AR90Plus`, `Denials`
- Stacked bar: AR buckets (Current0_30 … D90Plus) by PayerName
- KPI (orange EXAMPLE label): `BoardingHours`, `BoardingContributionAtRisk`, `LwbsLostContribution`, `FlowToMoneyAtRiskExample`
- Text box (required): “Contribution rates are EXAMPLE planning assumptions ($185/boarded-hr, $420/LWBS) — not billed revenue.”

---

## Cross-cutting

- Sync date slicer across pages where sensible.
- Hide `PatientId` from all field lists used on these pages.
- Publish pages as an App with RLS audiences per `rls-roles.md`.
