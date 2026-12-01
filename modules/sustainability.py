"""Sustainability metrics. The project has NO energy/waste data, so this module ships a clearly labelled
SYNTHETIC EXAMPLE dataset (modules/data/sustainability_SYNTHETIC_EXAMPLE.csv). Replace with metered data before any use.

CO2e factor: US EPA eGRID2023 U.S. national average total output emission rate 770.884 lb CO2e/MWh
(https://www.epa.gov/egrid/summary-data) = 0.34967 kg CO2e/kWh. Use the local eGRID subregion rate for real reporting.
Waste CO2e is NOT estimated (factor depends on waste stream & treatment; see EPA WARM https://www.epa.gov/waste-reduction-model).
"""
from __future__ import annotations
from pathlib import Path
import numpy as np, pandas as pd
from ._data import load, ts

DATA = Path(__file__).resolve().parent / "data" / "sustainability_SYNTHETIC_EXAMPLE.csv"
EGRID_KG_CO2E_PER_KWH = 770.884 * 0.453592 / 1000
FACTOR_SOURCE = "US EPA eGRID2023 U.S. average total output CO2e rate, 770.884 lb/MWh — https://www.epa.gov/egrid/summary-data"
LABEL = "SYNTHETIC EXAMPLE DATA — not measured, for UI/demo only"

def patient_days() -> pd.Series:
    """Daily inpatient census = sum of night-shift census_at_shift_start over inpatient units (staffing.csv)."""
    s = load("staffing.csv"); s = s[(s["shift"] == "night") & ~s.unit.isin(["ER", "Casualty"]) & ~s.unit.str.startswith("OPD")]
    return s.groupby("shift_date").census_at_shift_start.sum().rename("patient_days")

def build_synthetic(seed: int = 42, overwrite: bool = False) -> pd.DataFrame:
    if DATA.exists() and not overwrite: return pd.read_csv(DATA)
    pdays = patient_days(); rng = np.random.default_rng(seed)
    df = pd.DataFrame({"date": [str(d) for d in pdays.index], "patient_days": pdays.values})
    df["electricity_kwh"] = (df.patient_days * rng.normal(95, 8, len(df)) + 9000).round(0)  # illustrative values
    df["natural_gas_kwh"] = (df.patient_days * rng.normal(60, 6, len(df))).round(0)
    df["regulated_medical_waste_kg"] = (df.patient_days * rng.normal(1.2, .15, len(df))).round(1)
    df["general_waste_kg"] = (df.patient_days * rng.normal(6.5, .6, len(df))).round(1)
    df["recycled_kg"] = (df.general_waste_kg * rng.uniform(.15, .3, len(df))).round(1)
    df["data_label"] = LABEL; DATA.parent.mkdir(exist_ok=True); df.to_csv(DATA, index=False); return df

def metrics() -> dict:
    df = build_synthetic(); tot = df.sum(numeric_only=True)
    co2 = tot.electricity_kwh * EGRID_KG_CO2E_PER_KWH
    daily = df.assign(kwh_per_bed_day=df.electricity_kwh / df.patient_days, waste_kg_per_patient_day=(df.regulated_medical_waste_kg + df.general_waste_kg) / df.patient_days,
                      electricity_co2e_kg=df.electricity_kwh * EGRID_KG_CO2E_PER_KWH).round(2)
    return {"label": LABEL, "factor_source": FACTOR_SOURCE, "days": len(df),
            "kwh_per_bed_day": round(tot.electricity_kwh / tot.patient_days, 1),
            "total_energy_kwh_per_bed_day": round((tot.electricity_kwh + tot.natural_gas_kwh) / tot.patient_days, 1),
            "waste_kg_per_patient_day": round((tot.regulated_medical_waste_kg + tot.general_waste_kg) / tot.patient_days, 2),
            "rmw_share_pct": round(100 * tot.regulated_medical_waste_kg / (tot.regulated_medical_waste_kg + tot.general_waste_kg), 1),
            "recycling_rate_pct": round(100 * tot.recycled_kg / tot.general_waste_kg, 1),
            "electricity_co2e_tonnes": round(co2 / 1000, 1), "co2e_kg_per_patient_day": round(co2 / tot.patient_days, 1),
            "note": "Scope 2 electricity only (location-based). Natural gas (Scope 1) and waste CO2e not estimated.", "daily": daily}
