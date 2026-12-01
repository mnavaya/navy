// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// FactExpenseDaily — grain: date × cost_center × category
let
    Source = Csv.Document(File.Contents(pDataRoot & "/finance/expense_daily.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"date", type date},
        {"cost_center_id", type text},
        {"category", type text},
        {"amount", type number},
        {"hours_if_labor", type number},
        {"is_partial_day", Int64.Type}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"date", "ExpDate"},
        {"cost_center_id", "CostCenterId"},
        {"category", "ExpenseCategory"},
        {"amount", "Amount"},
        {"hours_if_labor", "HoursIfLabor"},
        {"is_partial_day", "IsPartialDay"}
    }),
    AddDateKey = Table.AddColumn(Rename, "ExpDateKey", each Number.From(Date.ToText([ExpDate], "yyyyMMdd")), Int64.Type),
    AddIsComplete = Table.AddColumn(AddDateKey, "IsCompleteDay", each [IsPartialDay] = 0, type logical)
in
    AddIsComplete
