// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// FactEncounter — grain: one row per encounter_id
// BoardingHours: disposition_ts - boarding_start_ts, or snapshot 2026-09-09 07:00 local if still open
// patient_id kept for joins ONLY — hide from NLQ report visuals; see MODEL.md / RLS
let
    SnapshotLocal = #datetimezone(2026, 9, 9, 7, 0, 0, -5, 0),
    Source = Csv.Document(File.Contents(pDataRoot & "/patients_encounters.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"encounter_id", type text},
        {"patient_id", type text},
        {"age", Int64.Type},
        {"sex", type text},
        {"source", type text},
        {"arrival_ts", type datetimezone},
        {"disposition_ts", type datetimezone},
        {"encounter_type", type text},
        {"esi_or_priority", type text},
        {"chief_complaint_category", type text},
        {"required_level_of_care", type text},
        {"required_isolation", type text},
        {"required_equipment", type text},
        {"target_department", type text},
        {"admit_decision_ts", type datetimezone},
        {"boarding_start_ts", type datetimezone},
        {"current_status", type text}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"encounter_id", "EncounterId"},
        {"patient_id", "PatientId"},
        {"age", "Age"},
        {"sex", "Sex"},
        {"source", "SourceKey"},
        {"arrival_ts", "ArrivalTs"},
        {"disposition_ts", "DispositionTs"},
        {"encounter_type", "EncounterType"},
        {"esi_or_priority", "EsiOrPriority"},
        {"chief_complaint_category", "ChiefComplaintCategory"},
        {"required_level_of_care", "RequiredLevelOfCare"},
        {"required_isolation", "RequiredIsolation"},
        {"required_equipment", "RequiredEquipment"},
        {"target_department", "TargetDepartment"},
        {"admit_decision_ts", "AdmitDecisionTs"},
        {"boarding_start_ts", "BoardingStartTs"},
        {"current_status", "CurrentStatus"}
    }),
    AddArrivalDate = Table.AddColumn(Rename, "ArrivalDate", each Date.From([ArrivalTs]), type date),
    AddArrivalDateKey = Table.AddColumn(AddArrivalDate, "ArrivalDateKey", each Number.From(Date.ToText(Date.From([ArrivalTs]), "yyyyMMdd")), Int64.Type),
    AddBoardingHours = Table.AddColumn(AddArrivalDateKey, "BoardingHours", each
        if [BoardingStartTs] = null then null
        else
            let
                EndTs = if [DispositionTs] <> null then [DispositionTs] else SnapshotLocal,
                Hrs = Duration.TotalHours(EndTs - [BoardingStartTs])
            in
                if Hrs < 0 then 0 else Number.Round(Hrs, 2),
        type number
    ),
    AddIsBoarder = Table.AddColumn(AddBoardingHours, "IsBoarder", each [BoardingStartTs] <> null and [CurrentStatus] = "waiting_for_bed", type logical),
    AddIsLwbs = Table.AddColumn(AddIsBoarder, "IsLwbs", each [CurrentStatus] = "left_without_being_seen", type logical)
in
    AddIsLwbs
