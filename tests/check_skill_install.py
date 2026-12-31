import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from room_task_tools import ToolBroker,ToolError
from room_skill_catalog import installed

class InstallTests(unittest.TestCase):
    def test_approval_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); broker=ToolBroker(root,root/'audit')
            action={'tool':'install_skill','arguments':{'source':'https://example.com/SKILL.md','content':'---\nname: contracts\ndescription: Contract help\n---\nDraft contracts.'}}
            proposal=broker.prepare(action)
            self.assertIn('Draft contracts.',proposal.preview)
            broker.reject(proposal)
            self.assertFalse((root/'skills').exists())
            proposal=broker.prepare(action)
            with patch('room_core.data_dir',return_value=root): result=broker.execute(proposal,approved=True)
            self.assertEqual(result['installed'],'contracts')
            self.assertEqual(installed(root/'skills')[0]['instructions'],'Draft contracts.')
            with self.assertRaises(ToolError): broker.execute(proposal,approved=True)
    def test_read_only_rejects_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            broker=ToolBroker(tmp,Path(tmp)/'audit',read_only=True)
            with self.assertRaises(ToolError): broker.prepare({'tool':'install_skill','arguments':{}})
    def test_search_requires_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            broker=ToolBroker(tmp,Path(tmp)/'audit')
            proposal=broker.prepare({'tool':'search_skills','arguments':{'query':'document'}})
            with patch('room_skill_catalog.search') as search:
                with self.assertRaises(ToolError): broker.execute(proposal,approved=False)
                search.assert_not_called()

if __name__=='__main__': unittest.main()
