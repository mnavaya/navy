# MODEL.md — Morut Ops + Finance star schema

## Purpose

Ops throughput + finance performance for Morut synthetic data.
**No PHI exposure in NLQ visuals. No diagnoses. Do not diagnose.**

## Parameter

- `pDataRoot` → ops root (default `/workspace/hospital-ops`); finance under `pDataRoot/finance/`.

## Dimensions

| Table | Grain | Keys | Notes |
|-------|-------|------|-------|
| DimDate | day | DateKey, Date | IsWeekend, MonthStart, YearMonth; mark as date table |
| DimWard | ward/unit | WardKey, WardId, WardName | Union of beds wards, staffing units, cost_center.maps_to_ward |
| DimCostCenter | cost center | CostCenterId | WardName → DimWard when maps_to_ward set |
| DimBed | bed | BedId | WardId → DimWard; Status for occupancy |
| DimSource | intake channel | SourceKey | er, casualty, opd, direct_admit |
| DimPayer | payer class | PayerClass | medicare, medicaid, commercial, self_pay, other |
| DimShift | shift | ShiftKey | day, evening, night |

## Facts

| Table | Grain | Date key | Notes |
|-------|-------|----------|-------|
| FactEncounter | encounter_id | ArrivalDateKey | **BoardingHours** calc column; PatientId join-only |
| FactBedEvent | event_id | EventDateKey | occupy/release style events |
| FactWaitHour | area × hour | WaitDateKey | ED/OPD/casualty waits |
| FactStaffing | date × shift × unit | ShiftDateKey | RnGap column |
| FactMedsWardDay | date × ward_id | MedDateKey | ops counts only |
| FactAllocation | allocation_id | AllocationDateKey | engine output; not the engine |
| FactRevenueDaily | date × CC × source × payer | RevDateKey | keep IsPartialDay rows |
| FactExpenseDaily | date × CC × category | ExpDateKey | keep IsPartialDay rows |
| FactBudgetMonthly | month × CC | MonthStartDateKey | MonthStart = yyyy-MM-01 |
| FactARAging | snapshot × payer | SnapshotDateKey | DAR + buckets |
| FactFinanceKPI | hospital-day | KpiDateKey | rollup + EXAMPLE notes |

## BoardingHours (FactEncounter)

```
if boarding_start_ts is null → blank
else end = disposition_ts if present else 2026-09-09 07:00-05:00
BoardingHours = max(0, hours between boarding_start_ts and end)
```

## Partial days

- Columns `IsPartialDay` / `IsCompleteDay` remain on finance facts.
- Measures under **Finance** (and KPI helpers) filter `IsCompleteDay = TRUE`.
- Do **not** delete partial-day rows — useful for “today so far” separate visuals if needed.

## Contribution EXAMPLE constants

| Measure | Value | Label |
|---------|-------|-------|
| BoardingContributionPerHour | 185 | EXAMPLE — not billed |
| LwbsContributionEach | 420 | EXAMPLE — not billed |

`BoardingContributionAtRisk` and `LwbsLostContribution` **must** be labeled EXAMPLE in report titles/tooltips.

## PatientId / PHI

- `FactEncounter[PatientId]` is retained for joins/audit only.
- Hide from Report view; exclude from Q&A; never put on NLQ-facing visuals.
- Synthetic IDs are still treated as sensitive for demo discipline.

## RLS

See `rls-roles.md`. Roles: `house_supervisor`, `bed_manager`, `cfo`, `clinic_lead`.

## Banned NLQ (Copilot / Q&A)

Do **not** answer or train synonyms for:

- Diagnosis, differential, “what is wrong with…”, treatment recommendations
- Requests for PHI, patient names, SSN, MRN, or listing `patient_id`
- Clinical decision-making framed as care advice

Allowed: bed counts, waits, staffing gaps, allocations status, revenue/expense/AR, EXAMPLE flow-to-money contribution.

## Relationship notes

- Prefer single-direction filters (fact → dim).
- `FactBedEvent` / `FactAllocation` → `FactEncounter` are many-to-one on EncounterId (optional; disable if ambiguous filter paths).
- DimCostCenter → DimWard is many-to-one on WardName (Pharmacy/Admin have null WardName — no match, which is correct).
