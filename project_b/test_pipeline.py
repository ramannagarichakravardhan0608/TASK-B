import unittest
from .pipeline import fixture_rows, inject, rule_detect, profile, PROBLEMS

class PipelineTest(unittest.TestCase):
    def setUp(self): self.rows=fixture_rows(60)
    def test_all_injectors_change_data(self):
        for p in PROBLEMS:
            changed, truth=inject(self.rows,p,.1)
            self.assertTrue(truth, p); self.assertNotEqual(len(changed),0)
    def test_rules_catch_chronology_and_pii(self):
        for p in ("closed_before_created","pii_in_free_text"):
            changed,_=inject(self.rows,p,.2); found={a.problem for a in rule_detect(changed,self.rows)}
            self.assertIn(p,found)
    def test_profile_is_jsonable(self):
        self.assertEqual(profile(self.rows)["rows"],60)
    def test_fixture_is_2023(self): self.assertTrue(all(str(r["created_date"]).startswith("2023-") for r in self.rows))

if __name__=='__main__': unittest.main()
