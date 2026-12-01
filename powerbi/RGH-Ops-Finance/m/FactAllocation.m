// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// FactAllocation — grain: one allocation proposal/decision
let
    Source = Csv.Document(File.Contents(pDataRoot & "/allocations.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"allocation_id", type text},
        {"ts", type datetimezone},
        {"encounter_id", type text},
        {"proposed_bed_id", type text},
        {"score", type number},
        {"constraints_met", type text},
        {"risk_flag", type text},
        {"status", type text},
        {"approved_by_role", type text},
        {"reason_code", type text},
        {"audit_hash", type text}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"allocation_id", "AllocationId"},
        {"ts", "AllocationTs"},
        {"encounter_id", "EncounterId"},
        {"proposed_bed_id", "ProposedBedId"},
        {"score", "Score"},
        {"constraints_met", "ConstraintsMet"},
        {"risk_flag", "RiskFlag"},
        {"status", "Status"},
        {"approved_by_role", "ApprovedByRole"},
        {"reason_code", "ReasonCode"},
        {"audit_hash", "AuditHash"}
    }),
    AddDate = Table.AddColumn(Rename, "AllocationDate", each Date.From([AllocationTs]), type date),
    AddDateKey = Table.AddColumn(AddDate, "AllocationDateKey", each Number.From(Date.ToText(Date.From([AllocationTs]), "yyyyMMdd")), Int64.Type)
in
    AddDateKey
