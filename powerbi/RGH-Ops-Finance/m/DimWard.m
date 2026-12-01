// Parameter: pDataRoot
// Create in Power BI: Home → Transform data → Manage Parameters
// Name: pDataRoot  Type: Text  Current Value: /workspace/hospital-ops
// (On Windows, e.g. C:\data\hospital-ops — use forward or escaped backslashes.)

// DimWard — union of bed wards, staffing units, and cost_center maps_to_ward
let
    Beds = Csv.Document(File.Contents(pDataRoot & "/beds.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    BedsH = Table.PromoteHeaders(Beds, [PromoteAllScalars=true]),
    FromBeds = Table.Distinct(
        Table.SelectColumns(
            Table.TransformColumnTypes(BedsH, {
                {"ward_id", type text}, {"ward_name", type text},
                {"department", type text}, {"level_of_care", type text}
            }),
            {"ward_id", "ward_name", "department", "level_of_care"}
        )
    ),
    FromBedsNamed = Table.RenameColumns(FromBeds, {
        {"ward_id", "WardId"}, {"ward_name", "WardName"},
        {"department", "Department"}, {"level_of_care", "LevelOfCare"}
    }),
    AddBedFlag = Table.AddColumn(FromBedsNamed, "HasBeds", each true, type logical),

    Staff = Csv.Document(File.Contents(pDataRoot & "/staffing.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    StaffH = Table.PromoteHeaders(Staff, [PromoteAllScalars=true]),
    Units = Table.Distinct(Table.SelectColumns(StaffH, {"unit"})),
    FromStaff = Table.RenameColumns(Units, {{"unit", "WardName"}}),
    FromStaffFull = Table.AddColumn(
        Table.AddColumn(
            Table.AddColumn(
                Table.AddColumn(FromStaff, "WardId", each null, type text),
                "Department", each null, type text
            ),
            "LevelOfCare", each null, type text
        ),
        "HasBeds", each false, type logical
    ),

    CC = Csv.Document(File.Contents(pDataRoot & "/finance/cost_centers.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    CCH = Table.PromoteHeaders(CC, [PromoteAllScalars=true]),
    Maps = Table.SelectRows(CCH, each [maps_to_ward] <> null and [maps_to_ward] <> ""),
    FromCC = Table.RenameColumns(Table.Distinct(Table.SelectColumns(Maps, {"maps_to_ward"})), {{"maps_to_ward", "WardName"}}),
    FromCCFull = Table.AddColumn(
        Table.AddColumn(
            Table.AddColumn(
                Table.AddColumn(FromCC, "WardId", each null, type text),
                "Department", each null, type text
            ),
            "LevelOfCare", each null, type text
        ),
        "HasBeds", each false, type logical
    ),

    Combined = Table.Combine({AddBedFlag, FromStaffFull, FromCCFull}),
    // Prefer row with WardId / Department when duplicates on WardName
    Grouped = Table.Group(Combined, {"WardName"}, {
        {"WardId", each List.First(List.RemoveNulls([WardId])), type text},
        {"Department", each List.First(List.RemoveNulls([Department])), type text},
        {"LevelOfCare", each List.First(List.RemoveNulls([LevelOfCare])), type text},
        {"HasBeds", each List.Max(List.Transform([HasBeds], each if _ = true then 1 else 0)) = 1, type logical}
    }),
    AddKey = Table.AddColumn(Grouped, "WardKey", each if [WardId] <> null and [WardId] <> "" then [WardId] else "UNIT-" & Text.Upper(Text.Replace([WardName], " ", "-")), type text),
    Reorder = Table.ReorderColumns(AddKey, {"WardKey", "WardId", "WardName", "Department", "LevelOfCare", "HasBeds"})
in
    Reorder
