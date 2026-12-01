// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// FactWaitHour — grain: area × hour
let
    Source = Csv.Document(File.Contents(pDataRoot & "/wait_times.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promote = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promote, {
        {"ts_hour", type datetimezone},
        {"area", type text},
        {"arrivals", Int64.Type},
        {"lwbs", Int64.Type},
        {"median_door_to_provider_min", type number},
        {"median_door_to_disposition_min", type number},
        {"patients_in_queue", Int64.Type},
        {"patients_boarding", Int64.Type},
        {"median_boarding_min", type number}
    }),
    Rename = Table.RenameColumns(Typed, {
        {"ts_hour", "TsHour"},
        {"area", "Area"},
        {"arrivals", "Arrivals"},
        {"lwbs", "Lwbs"},
        {"median_door_to_provider_min", "MedianDoorToProviderMin"},
        {"median_door_to_disposition_min", "MedianDoorToDispositionMin"},
        {"patients_in_queue", "PatientsInQueue"},
        {"patients_boarding", "PatientsBoarding"},
        {"median_boarding_min", "MedianBoardingMin"}
    }),
    AddDate = Table.AddColumn(Rename, "WaitDate", each Date.From([TsHour]), type date),
    AddDateKey = Table.AddColumn(AddDate, "WaitDateKey", each Number.From(Date.ToText(Date.From([TsHour]), "yyyyMMdd")), Int64.Type),
    AddHour = Table.AddColumn(AddDateKey, "Hour", each Time.Hour(Time.From([TsHour])), Int64.Type)
in
    AddHour
