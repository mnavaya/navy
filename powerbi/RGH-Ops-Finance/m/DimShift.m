// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// DimShift — day / evening / night
let
    Static = #table(
        {"ShiftKey", "ShiftName", "SortOrder", "StartHour"},
        {
            {"day", "Day", 1, 7},
            {"evening", "Evening", 2, 15},
            {"night", "Night", 3, 23}
        }
    ),
    Typed = Table.TransformColumnTypes(Static, {
        {"ShiftKey", type text}, {"ShiftName", type text},
        {"SortOrder", Int64.Type}, {"StartHour", Int64.Type}
    })
in
    Typed
