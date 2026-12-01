// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// FactMedsWardDay — grain: date × ward_id (ops counts only; no diagnoses/PHI)
let
    Source = Csv.Document(File.Contents(pDataRoot & "/medications.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"date", type date},
        {"ward_id", type text},
        {"antibiotic_dot", Int64.Type},
        {"high_alert_dispenses", Int64.Type},
        {"stockout_flags", type text},
        {"controlled_substance_variance_count", Int64.Type}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"date", "MedDate"},
        {"ward_id", "WardId"},
        {"antibiotic_dot", "AntibioticDot"},
        {"high_alert_dispenses", "HighAlertDispenses"},
        {"stockout_flags", "StockoutFlags"},
        {"controlled_substance_variance_count", "ControlledSubstanceVarianceCount"}
    }),
    AddDateKey = Table.AddColumn(Rename, "MedDateKey", each Number.From(Date.ToText([MedDate], "yyyyMMdd")), Int64.Type)
in
    AddDateKey
