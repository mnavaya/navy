"""CLI: python -m modules.cli <command> [--role ROLE] [options]. Every call checks permissions_ext and writes an audit event."""
from __future__ import annotations
import argparse, json
import pandas as pd
from . import capacity, discharge, denials, workforce, audit, interop, sustainability, quality

def _p(x):
    if isinstance(x, pd.DataFrame): print(x.to_string(index=False, max_rows=40))
    elif isinstance(x, dict):
        for k, v in x.items():
            if isinstance(v, pd.DataFrame): print(f"\n## {k}"); _p(v)
            elif k not in ("model",): print(f"{k}: {json.dumps(v, default=str)}")
    else: print(x)

CMDS = {
    "snapshot": ("capacity.read", lambda a: capacity.snapshot()),
    "surge": ("capacity.simulate", lambda a: capacity.simulate_surge(a.er_pct, a.close, a.staff_loss, a.hours)),
    "discharges": ("discharge.read", lambda a: discharge.expected_discharges()),
    "dbn": ("discharge.read", lambda a: discharge.discharge_before_noon()),
    "avoidable": ("discharge.read", lambda a: discharge.avoidable_day_list()),
    "denials": ("denials.read", lambda a: {**denials.train_and_backtest(), "by_payer": denials.risk_by("payer_class"), "by_service": denials.risk_by("cost_center_id")}),
    "price-transparency": ("price_transparency.read", lambda a: denials.price_transparency_checklist()),
    "ratios": ("workforce.read", lambda a: workforce.ratios()),
    "fatigue": ("workforce.flags.read", lambda a: workforce.fatigue_flags()),
    "audit-verify": ("audit.verify", lambda a: audit.verify()),
    "fhir-export": ("interop.export", lambda a: interop.write_bundle(a.out, status_filter=a.status, limit=a.limit)),
    "sustainability": ("sustainability.read", lambda a: sustainability.metrics()),
    "ed-throughput": ("quality.read", lambda a: quality.ed_throughput()),
    "horizon": ("quality.read", lambda a: quality.regulatory_horizon()),
}

def main(argv=None):
    ap = argparse.ArgumentParser(prog="modules.cli"); ap.add_argument("command", choices=sorted(CMDS))
    ap.add_argument("--role", default="analyst"); ap.add_argument("--user", default="cli_demo")
    ap.add_argument("--er-pct", type=float, default=0); ap.add_argument("--close", nargs="*", default=[]); ap.add_argument("--staff-loss", type=float, default=0)
    ap.add_argument("--hours", type=int, default=72); ap.add_argument("--out", default="fhir_bundle.json"); ap.add_argument("--status", nargs="*"); ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv); perm, fn = CMDS[a.command]; user = {"username": a.user, "role": a.role}
    audit.guarded(user, perm, f"cli:{a.command}"); _p(fn(a))

if __name__ == "__main__": main()
