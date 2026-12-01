// FactMarketIntel — PUBLIC/MARKET external data (NOT internal synthetic data)
// Source: market_intel/market_intel.csv (cumulative; one row per sourced item per digest date)
let
    Source = Csv.Document(File.Contents(pDataRoot & "/market_intel/market_intel.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Promoted, {
        {"date", type date}, {"area", type text}, {"headline", type text}, {"source_url", type text},
        {"source_name", type text}, {"published", type text}, {"summary", type text},
        {"relevance", type text}, {"data_class", type text}, {"collected_via", type text}}),
    RelevanceRank = Table.AddColumn(Typed, "RelevanceRank",
        each if [relevance] = "high" then 1 else if [relevance] = "medium" then 2 else 3, Int64.Type)
in
    RelevanceRank
