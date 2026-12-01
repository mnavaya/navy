// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// FactBedEvent — grain: one row per bed occupancy event
let
    Source = Csv.Document(File.Contents(pDataRoot & "/bed_occupancy_events.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"event_id", type text},
        {"ts", type datetimezone},
        {"bed_id", type text},
        {"encounter_id", type text},
        {"event_type", type text},
        {"actor_role", type text}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"event_id", "EventId"},
        {"ts", "EventTs"},
        {"bed_id", "BedId"},
        {"encounter_id", "EncounterId"},
        {"event_type", "EventType"},
        {"actor_role", "ActorRole"}
    }),
    AddDate = Table.AddColumn(Rename, "EventDate", each Date.From([EventTs]), type date),
    AddDateKey = Table.AddColumn(AddDate, "EventDateKey", each Number.From(Date.ToText(Date.From([EventTs]), "yyyyMMdd")), Int64.Type)
in
    AddDateKey
