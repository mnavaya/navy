// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// DimDate — calendar spanning min–max of all ops + finance date/ts columns
let
    // Fixed span from profile of synthetic CSVs (extend if data grows)
    StartDate = #date(2026, 8, 1),
    EndDate = #date(2026, 9, 9),
    DayCount = Duration.Days(EndDate - StartDate) + 1,
    DateList = List.Dates(StartDate, DayCount, #duration(1,0,0,0)),
    ToTable = Table.FromList(DateList, Splitter.SplitByNothing(), {"Date"}),
    Typed = Table.TransformColumnTypes(ToTable, {{"Date", type date}}),
    AddDateKey = Table.AddColumn(Typed, "DateKey", each Number.From(Date.ToText([Date], "yyyyMMdd")), Int64.Type),
    AddYear = Table.AddColumn(AddDateKey, "Year", each Date.Year([Date]), Int64.Type),
    AddMonth = Table.AddColumn(AddYear, "Month", each Date.Month([Date]), Int64.Type),
    AddMonthName = Table.AddColumn(AddMonth, "MonthName", each Date.MonthName([Date]), type text),
    AddMonthStart = Table.AddColumn(AddMonthName, "MonthStart", each Date.StartOfMonth([Date]), type date),
    AddDay = Table.AddColumn(AddMonthStart, "Day", each Date.Day([Date]), Int64.Type),
    AddDow = Table.AddColumn(AddDay, "DayOfWeek", each Date.DayOfWeek([Date], Day.Monday) + 1, Int64.Type),
    AddDowName = Table.AddColumn(AddDow, "DayName", each Date.DayOfWeekName([Date]), type text),
    AddIsWeekend = Table.AddColumn(AddDowName, "IsWeekend", each Date.DayOfWeek([Date], Day.Monday) >= 5, type logical),
    AddQuarter = Table.AddColumn(AddIsWeekend, "Quarter", each "Q" & Text.From(Date.QuarterOfYear([Date])), type text),
    AddYearMonth = Table.AddColumn(AddQuarter, "YearMonth", each Date.ToText([Date], "yyyy-MM"), type text),
    AddIsMTD = Table.AddColumn(AddYearMonth, "IsCurrentMonth", each Date.StartOfMonth([Date]) = Date.StartOfMonth(EndDate), type logical)
in
    AddIsMTD
