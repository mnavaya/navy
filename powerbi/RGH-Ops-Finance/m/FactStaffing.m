// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// FactStaffing — grain: shift_date × shift × unit
let
    Source = Csv.Document(File.Contents(pDataRoot & "/staffing.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"shift_date", type date},
        {"shift", type text},
        {"unit", type text},
        {"budgeted_rn", Int64.Type},
        {"actual_rn", Int64.Type},
        {"budgeted_tech", Int64.Type},
        {"actual_tech", Int64.Type},
        {"census_at_shift_start", Int64.Type},
        {"hours_overtime", type number},
        {"sick_calls", Int64.Type}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"shift_date", "ShiftDate"},
        {"shift", "ShiftKey"},
        {"unit", "WardName"},
        {"budgeted_rn", "BudgetedRn"},
        {"actual_rn", "ActualRn"},
        {"budgeted_tech", "BudgetedTech"},
        {"actual_tech", "ActualTech"},
        {"census_at_shift_start", "CensusAtShiftStart"},
        {"hours_overtime", "HoursOvertime"},
        {"sick_calls", "SickCalls"}
    }),
    AddDateKey = Table.AddColumn(Rename, "ShiftDateKey", each Number.From(Date.ToText([ShiftDate], "yyyyMMdd")), Int64.Type),
    AddRnGap = Table.AddColumn(AddDateKey, "RnGap", each [BudgetedRn] - [ActualRn], Int64.Type)
in
    AddRnGap
