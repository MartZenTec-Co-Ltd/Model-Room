import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from room_native_skills import choose_skills

class DiscoveryTests(unittest.TestCase):
    def test_installed_skill_matches_task_and_is_deduplicated(self):
        skill={'name':'document-specialist','instructions':'Draft', 'keywords':['合同']}
        result=choose_skills('准备合同',installed=[skill,skill])
        self.assertEqual(sum(s['name']=='document-specialist' for s in result),1)
    def test_automatic_disabled(self):
        skill={'name':'document-specialist','instructions':'Draft','keywords':['合同']}
        self.assertEqual(choose_skills('合同',automatic=False,installed=[skill]),[])
    def test_malformed_keywords_do_not_crash(self):
        self.assertEqual(choose_skills('anything',installed=[{'name':'skill','keywords':None}]),[])

if __name__ == '__main__': unittest.main()
