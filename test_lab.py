import unittest
import workflow as w
import sales as s


class Review(unittest.TestCase):
    def setUp(self):
        self.db = w.connect()
        self.addCleanup(self.db.close)
        self.rid = w.submit(self.db)

    def approve(self, rid=None, unit="箱", actor="审核员甲"):
        return w.decide(self.db, rid or self.rid, 1, actor, "approve", unit=unit)

    def count(self):
        return self.db.execute("SELECT COUNT(*) FROM draft").fetchone()[0]

    def test_wrong_unit_rolls_back(self):
        with self.assertRaises(ValueError):
            self.approve(unit="包")
        self.assertEqual(w.get(self.db,self.rid)["state"],"pending")
        self.assertEqual(self.count(),0)

    def test_repeat_submit(self):
        self.approve()
        with self.assertRaises(w.Conflict):
            self.approve(actor="审核员乙")
        self.assertEqual(self.count(),1)
        result=self.db.execute("SELECT packs, amount_fen FROM draft").fetchone()
        self.assertEqual(tuple(result),(10,20000))
        self.assertEqual(w.get(self.db,self.rid)["candidate"]["unit"],"包")

    def test_duplicate_order(self):
        self.approve()
        second=w.submit(self.db)
        with self.assertRaises(w.Conflict):
            self.approve(second)
        self.assertEqual(w.get(self.db,second)["revision"],1)
        self.assertEqual(self.count(),1)

    def test_return(self):
        w.decide(self.db,self.rid,1,"审核员乙","return",reason="确认数量")
        self.assertEqual(self.count(),0)
        self.assertEqual(w.get(self.db,self.rid)["state"],"returned")

    def test_model_cannot_approve(self):
        with self.assertRaises(PermissionError):
            self.approve(actor="extractor")


class Analysis(unittest.TestCase):
    def sample(self,case,budget=3):
        db=s.dataset(case)
        self.addCleanup(db.close)
        return s.analyze(db,budget)

    def test_concentrated(self):
        rows=self.sample("集中")
        self.assertEqual(rows[0]["delta_pence"]["全部"],-100000)
        self.assertEqual(rows[2]["country"],"英国")
        self.assertEqual(rows[2]["delta_pence"]["A"],-60000)

    def test_distributed(self):
        last=self.sample("分散")[-1]
        self.assertIsNone(last["country"])
        self.assertEqual(last["delta_pence"]["A"],-70000)

    def test_early_stop(self):
        self.assertEqual(len(self.sample("持平")),1)

    def test_budget(self):
        self.assertEqual(len(self.sample("集中",2)),2)

if __name__=="__main__":
    unittest.main()
