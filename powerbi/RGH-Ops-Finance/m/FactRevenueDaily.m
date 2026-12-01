// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// FactRevenueDaily — grain: date × cost_center × source × payer
// Keep is_partial_day rows; exclude via measures (not row filter)
let
    Source = Csv.Document(File.Contents(pDataRoot & "/finance/revenue_daily.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"date", type date},
        {"cost_center_id", type text},
        {"source", type text},
        {"payer_class", type text},
        {"encounter_count", Int64.Type},
        {"gross_charges", type number},
        {"contractual_adjustments", type number},
        {"charity_care", type number},
        {"denials", type number},
        {"net_revenue", type number},
        {"cash_collections", type number},
        {"is_partial_day", Int64.Type}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"date", "RevDate"},
        {"cost_center_id", "CostCenterId"},
        {"source", "SourceKey"},
        {"payer_class", "PayerClass"},
        {"encounter_count", "EncounterCount"},
        {"gross_charges", "GrossCharges"},
        {"contractual_adjustments", "ContractualAdjustments"},
        {"charity_care", "CharityCare"},
        {"denials", "Denials"},
        {"net_revenue", "NetRevenue"},
        {"cash_collections", "CashCollections"},
        {"is_partial_day", "IsPartialDay"}
    }),
    AddDateKey = Table.AddColumn(Rename, "RevDateKey", each Number.From(Date.ToText([RevDate], "yyyyMMdd")), Int64.Type),
    AddIsComplete = Table.AddColumn(AddDateKey, "IsCompleteDay", each [IsPartialDay] = 0, type logical)
in
    AddIsComplete
