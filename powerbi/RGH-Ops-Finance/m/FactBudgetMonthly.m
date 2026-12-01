// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// FactBudgetMonthly — grain: month × cost_center
let
    Source = Csv.Document(File.Contents(pDataRoot & "/finance/budget_monthly.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    // month is yyyy-MM
    AddMonthStart = Table.AddColumn(Promote, "MonthStart", each Date.From(Text.From([month]) & "-01"), type date),
    Typed = Table.TransformColumnTypes(AddMonthStart, {
        {"month", type text},
        {"cost_center_id", type text},
        {"budget_net_revenue", type number},
        {"budget_labor", type number},
        {"budget_pharmacy", type number},
        {"budget_other", type number},
        {"budget_total_expense", type number}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"month", "YearMonth"},
        {"cost_center_id", "CostCenterId"},
        {"budget_net_revenue", "BudgetNetRevenue"},
        {"budget_labor", "BudgetLabor"},
        {"budget_pharmacy", "BudgetPharmacy"},
        {"budget_other", "BudgetOther"},
        {"budget_total_expense", "BudgetTotalExpense"}
    }),
    AddDateKey = Table.AddColumn(Rename, "MonthStartDateKey", each Number.From(Date.ToText([MonthStart], "yyyyMMdd")), Int64.Type)
in
    AddDateKey
