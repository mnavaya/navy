// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// FactFinanceKPI — hospital-level daily rollup (keep partial days; filter in measures)
let
    Source = Csv.Document(File.Contents(pDataRoot & "/finance/finance_kpis.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"date", type date},
        {"is_partial_day", Int64.Type},
        {"net_revenue", type number},
        {"total_expense", type number},
        {"operating_margin_pct", type number},
        {"labor_as_pct_of_nps", type number},
        {"ot_dollars", type number},
        {"boarding_hours", type number},
        {"boarding_contribution_impact", type number},
        {"boarding_rate_note", type text},
        {"lwbs_count", Int64.Type},
        {"lwbs_estimated_lost_contribution", type number},
        {"lwbs_rate_note", type text},
        {"cash_collections", type number}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"date", "KpiDate"},
        {"is_partial_day", "IsPartialDay"},
        {"net_revenue", "NetRevenue"},
        {"total_expense", "TotalExpense"},
        {"operating_margin_pct", "OperatingMarginPct"},
        {"labor_as_pct_of_nps", "LaborAsPctOfNps"},
        {"ot_dollars", "OtDollars"},
        {"boarding_hours", "BoardingHours"},
        {"boarding_contribution_impact", "BoardingContributionImpact"},
        {"boarding_rate_note", "BoardingRateNote"},
        {"lwbs_count", "LwbsCount"},
        {"lwbs_estimated_lost_contribution", "LwbsEstimatedLostContribution"},
        {"lwbs_rate_note", "LwbsRateNote"},
        {"cash_collections", "CashCollections"}
    }),
    AddDateKey = Table.AddColumn(Rename, "KpiDateKey", each Number.From(Date.ToText([KpiDate], "yyyyMMdd")), Int64.Type),
    AddIsComplete = Table.AddColumn(AddDateKey, "IsCompleteDay", each [IsPartialDay] = 0, type logical)
in
    AddIsComplete
