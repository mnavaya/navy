// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// DimPayer — payer_class from revenue / AR
let
    Static = #table(
        {"PayerClass", "PayerName", "PayerGroup"},
        {
            {"medicare", "Medicare", "Government"},
            {"medicaid", "Medicaid", "Government"},
            {"commercial", "Commercial", "Commercial"},
            {"self_pay", "Self Pay", "Self Pay"},
            {"other", "Other", "Other"}
        }
    ),
    Typed = Table.TransformColumnTypes(Static, {
        {"PayerClass", type text}, {"PayerName", type text}, {"PayerGroup", type text}
    })
in
    Typed
