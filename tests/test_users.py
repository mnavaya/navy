import os, sys, tempfile, unittest, importlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); os.environ["MORUT_USERS_FILE"] = os.path.join(self.d, "u.json")
        import scripts.access_control as ac; self.ac = importlib.reload(ac)
        ac.ITERATIONS = 1000
        self.ac.save_users({n: {"role": r, "password": ac.hash_password("pw-" + n + "-123456"), "disabled": False}
                            for n, r in [("a", "admin"), ("c", "cfo"), ("o", "ops_manager"), ("n", "analyst")]})
    def test_auth(self):
        self.assertEqual(self.ac.authenticate("c", "pw-c-123456")["role"], "cfo")
        self.assertIsNone(self.ac.authenticate("c", "wrong"))
        self.assertIsNone(self.ac.authenticate("ghost", "x"))
    def test_salted(self):
        h1, h2 = self.ac.hash_password("same"), self.ac.hash_password("same")
        self.assertNotEqual(h1["hash"], h2["hash"])
    def test_disabled(self):
        u = self.ac.load_users(); u["o"]["disabled"] = True; self.ac.save_users(u)
        self.assertIsNone(self.ac.authenticate("o", "pw-o-123456"))
    def test_matrix(self):
        ac = self.ac; U = lambda n: ac.authenticate(n, f"pw-{n}-123456")
        a, c, o, n = U("a"), U("c"), U("o"), U("n")
        self.assertTrue(ac.can(o, "beds.approve_high_risk"))
        for x in (a, c, n): self.assertFalse(ac.can(x, "beds.approve_high_risk"))
        self.assertTrue(ac.can(c, "finance.read")); self.assertFalse(ac.can(o, "finance.read"))
        self.assertTrue(ac.can(c, "ops.summary.read")); self.assertFalse(ac.can(c, "ops.detail.read"))
        self.assertTrue(ac.can(a, "users.manage")); self.assertFalse(ac.can(c, "users.manage"))
        self.assertTrue(ac.can(n, "finance.read")); self.assertFalse(ac.can(n, "beds.allocate"))
        self.assertTrue(ac.can_read_market_area(o, "demand")); self.assertTrue(ac.can_read_market_area(o, "regulatory"))
        self.assertFalse(ac.can_read_market_area(o, "payer")); self.assertTrue(ac.can_read_market_area(c, "payer"))
        with self.assertRaises(PermissionError): ac.require(n, "staffing.edit")
        self.assertFalse(ac.can(None, "finance.read"))

if __name__ == "__main__": unittest.main(verbosity=2)
