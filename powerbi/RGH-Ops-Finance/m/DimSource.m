// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// DimSource — encounter / revenue intake channel
let
    // Static + distinct from encounters and revenue
    Static = #table(
        {"SourceKey", "SourceName", "SourceGroup"},
        {
            {"er", "Emergency Department", "Acute"},
            {"casualty", "Casualty", "Acute"},
            {"opd", "Outpatient Department", "Ambulatory"},
            {"direct_admit", "Direct Admit", "Acute"}
        }
    ),
    Typed = Table.TransformColumnTypes(Static, {
        {"SourceKey", type text}, {"SourceName", type text}, {"SourceGroup", type text}
    })
in
    Typed
