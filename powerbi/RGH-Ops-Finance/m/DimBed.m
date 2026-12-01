// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// DimBed — one row per bed
let
    Source = Csv.Document(File.Contents(pDataRoot & "/beds.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"bed_id", type text}, {"ward_id", type text}, {"ward_name", type text},
        {"department", type text}, {"level_of_care", type text},
        {"isolation_capable", type text}, {"equipment_flags", type text},
        {"sex_cohorting", type text}, {"status", type text},
        {"last_status_change_ts", type datetimezone}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"bed_id", "BedId"}, {"ward_id", "WardId"}, {"ward_name", "WardName"},
        {"department", "Department"}, {"level_of_care", "LevelOfCare"},
        {"isolation_capable", "IsolationCapable"}, {"equipment_flags", "EquipmentFlags"},
        {"sex_cohorting", "SexCohorting"}, {"status", "Status"},
        {"last_status_change_ts", "LastStatusChangeTs"}
    }),
    AddIsStaffed = Table.AddColumn(Rename, "IsStaffable", each [Status] <> "blocked_maintenance", type logical),
    AddIsOccupied = Table.AddColumn(AddIsStaffed, "IsOccupied", each [Status] = "occupied", type logical),
    AddIsAvailable = Table.AddColumn(AddIsOccupied, "IsAvailable", each [Status] = "available", type logical)
in
    AddIsAvailable
