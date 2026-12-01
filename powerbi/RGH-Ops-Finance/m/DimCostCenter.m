// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// DimCostCenter — from finance/cost_centers.csv; WardName for DimWard bridge
let
    Source = Csv.Document(File.Contents(pDataRoot & "/finance/cost_centers.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"cost_center_id", type text}, {"name", type text},
        {"type", type text}, {"maps_to_ward", type text}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"cost_center_id", "CostCenterId"},
        {"name", "CostCenterName"},
        {"type", "CostCenterType"},
        {"maps_to_ward", "WardName"}
    }),
    // Blank WardName → null for cleaner relationships
    Clean = Table.ReplaceValue(Rename, "", null, Replacer.ReplaceValue, {"WardName"})
in
    Clean
