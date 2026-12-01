"""ED throughput & flow quality metrics (operational). Added as 'modern/upcoming' extras: LWBS, door-to-provider,
boarding hours, and a regulatory/interoperability readiness horizon list with official sources."""
from __future__ import annotations
import pandas as pd
from ._data import load, ts, as_of

def ed_throughput(days: int = 7) -> pd.DataFrame:
    w = load("wait_times.csv"); w["t"] = ts(w.ts_hour); w = w[w.t > as_of() - pd.Timedelta(days=days)]
    g = w.groupby("area").agg(arrivals=("arrivals", "sum"), lwbs=("lwbs", "sum"), median_door_to_provider_min=("median_door_to_provider_min", "median"),
                              boarding_patient_hours=("patients_boarding", "sum"), peak_queue=("patients_in_queue", "max")).reset_index()
    g["lwbs_rate_pct"] = (100 * g.lwbs / g.arrivals.replace(0, pd.NA)).astype(float).round(2); return g

HORIZON = [
    {"item": "CMS Interoperability & Prior Authorization Final Rule (CMS-0057-F): payer FHIR APIs incl. Prior Authorization API; most API requirements from Jan 2027",
     "relevance": "Denials/prior-auth workflow; interop module FHIR R4 groundwork", "source": "https://www.cms.gov/cms-interoperability-and-prior-authorization-final-rule-cms-0057-f"},
    {"item": "TEFCA (Trusted Exchange Framework and Common Agreement) nationwide exchange via QHINs",
     "relevance": "Encounter/ADT exchange; FHIR-based exchange roadmap", "source": "https://www.healthit.gov/topic/interoperability/policy/trusted-exchange-framework-and-common-agreement-tefca"},
    {"item": "Hospital Price Transparency enforcement (45 CFR 180)", "relevance": "denials.price_transparency_checklist",
     "source": "https://www.cms.gov/priorities/key-initiatives/hospital-price-transparency/hospitals"},
    {"item": "HIPAA Security Rule audit controls (45 CFR 164.312(b))", "relevance": "audit module hash-chained access log",
     "source": "https://www.hhs.gov/hipaa/for-professionals/security/index.html"},
    {"item": "ONC HTI-1 decision-support intervention transparency (predictive DSI source attributes)", "relevance": "Document any predictive/ models shown to staff",
     "source": "https://www.healthit.gov/topic/laws-regulation-and-policy/health-data-technology-and-interoperability-certification-program"},
]

def regulatory_horizon() -> pd.DataFrame:
    return pd.DataFrame(HORIZON)
