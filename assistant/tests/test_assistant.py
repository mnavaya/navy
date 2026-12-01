"""python3 assistant/tests/test_assistant.py"""
import json, os, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
import pandas as pd
from assistant import ask
U = lambda r: {"username": f"t_{r}", "role": r}
OUT = ROOT / "predictive" / "output"


class T(unittest.TestCase):
    def test_uses_real_acl(self): self.assertEqual(ask.ACL, "scripts/access_control.py")

    def test_refuse_clinical(self):
        for q in ["what diagnosis fits these symptoms", "what dose of heparin should he take", "treatment plan for sepsis"]:
            self.assertIn("can't help with clinical", ask.answer(q, U("analyst")).text)

    def test_refuse_patient_level(self):
        self.assertIn("individual patients", ask.answer("when will ENC-055CF8 be discharged", U("analyst")).text)

    def test_unknown_not_available(self):
        self.assertIn("not available", ask.answer("weather on mars", U("analyst")).text)

    def test_permissions(self):
        cases = [("month-end revenue projection", "ops_manager", False), ("month-end revenue projection", "cfo", True),
                 ("bed census forecast next 48h", "cfo", False), ("bed census forecast next 48h", "ops_manager", True),
                 ("staffing shortfall risk", "cfo", False), ("staffing shortfall risk", "analyst", True),
                 ("list users", "analyst", False), ("list users", "admin", True), ("ops summary", "cfo", True),
                 ("ER arrivals forecast tomorrow", "admin", False), ("net revenue yesterday", "admin", False)]
        for q, r, ok in cases:
            t = ask.answer(q, U(r)).text
            self.assertEqual("Access denied" not in t, ok, f"{q} / {r}: {t}")

    def test_market_area_permissions(self):
        self.assertIn("Access denied", ask.answer("market drug shortages", U("ops_manager")).text)
        self.assertNotIn("Access denied", ask.answer("market demand population trends", U("ops_manager")).text)

    def test_none_user(self): self.assertIn("Access denied", ask.answer("ops summary", None).text)

    def test_numbers_match_source(self):
        a = ask.answer("month-end revenue projection", U("cfo"))
        f = pd.read_csv(OUT / "finance_month_end_projection.csv").set_index("metric")
        self.assertAlmostEqual(a.numbers["net_revenue_proj"], f.loc["net_revenue", "month_end_projection"])
        self.assertIn("finance_month_end_projection.csv", a.sources[0])
        k = pd.read_csv(ROOT / "finance/finance_kpis.csv"); d = k[k.is_partial_day == 0].date.max()
        self.assertAlmostEqual(ask.answer("net revenue yesterday", U("cfo")).numbers["net_revenue"], k[k.date == d].net_revenue.iloc[0])

    def test_no_nov_budget(self): self.assertIn("not available", ask.answer("budget 2026-11", U("cfo")).text)

    def test_every_answer_cites_source(self):
        for q in ["ER arrivals tomorrow", "overnight lwbs risk", "boarder demand", "overtime hours", "AR by payer", "pending allocations", "pharmacy stockouts"]:
            self.assertTrue(ask.answer(q, U("analyst")).sources, q)

    def test_password_login(self):
        from scripts import access_control as ac
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "u.json"; p.write_text(json.dumps({"tcfo": {"role": "cfo", "password": ac.hash_password("correct-horse-12"), "disabled": False},
                                                             "tdis": {"role": "admin", "password": ac.hash_password("x" * 12), "disabled": True}}))
            old = ac.USERS_FILE; ac.USERS_FILE = p
            try:
                os.environ["MORUT_PASSWORD"] = "correct-horse-12"; self.assertEqual(ask.resolve_user("tcfo", True)["role"], "cfo")
                os.environ["MORUT_PASSWORD"] = "wrong-password!"; self.assertIsNone(ask.resolve_user("tcfo", True))
                self.assertIsNone(ask.resolve_user("tdis", False))
            finally:
                ac.USERS_FILE = old; os.environ.pop("MORUT_PASSWORD", None); os.environ.pop("RGH_PASSWORD", None)


class Forecasts(unittest.TestCase):
    def test_outputs_have_pi_and_backtest(self):
        for f in ["arrivals_forecast", "er_overnight_forecast", "bed_census_forecast", "staffing_shortfall_risk", "finance_month_end_projection"]:
            df = pd.read_csv(OUT / f"{f}.csv"); cols = " ".join(df.columns)
            self.assertIn("pi80_low", cols); self.assertIn("pi80_high", cols); self.assertIn("backtest", cols)
            self.assertTrue(df.label.dropna().str.contains("SYNTHETIC").all(), f)

    def test_pi_contains_point(self):
        a = pd.read_csv(OUT / "arrivals_forecast.csv")
        self.assertTrue(((a.pi80_low <= a.forecast) & (a.forecast <= a.pi80_high)).all())


if __name__ == "__main__":
    unittest.main(verbosity=2)
