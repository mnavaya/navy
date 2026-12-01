// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// FactARAging — grain: snapshot_date × payer_class
let
    Source = Csv.Document(File.Contents(pDataRoot & "/finance/ar_aging.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"snapshot_date", type date},
        {"payer_class", type text},
        {"current_0_30", type number},
        {"d31_60", type number},
        {"d61_90", type number},
        {"d90_plus", type number},
        {"total_ar", type number},
        {"days_in_ar", type number}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"snapshot_date", "SnapshotDate"},
        {"payer_class", "PayerClass"},
        {"current_0_30", "Current0_30"},
        {"d31_60", "D31_60"},
        {"d61_90", "D61_90"},
        {"d90_plus", "D90Plus"},
        {"total_ar", "TotalAR"},
        {"days_in_ar", "DaysInAR"}
    }),
    AddDateKey = Table.AddColumn(Rename, "SnapshotDateKey", each Number.From(Date.ToText([SnapshotDate], "yyyyMMdd")), Int64.Type)
in
    AddDateKey
