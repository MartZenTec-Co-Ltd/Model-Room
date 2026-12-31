"""Offline terminal integration: exercise real broker approvals, not live models."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import room_terminal
from room_group import Member, Target
from room_task_runner import PROTOCOL


class TerminalAgentTests(unittest.TestCase):
    def test_terminal_removes_control_sequences(self):
        self.assertEqual(room_terminal.safe_text('a\x1b[31mred\x1b[0m\x1b]0;fake\x07b'), 'aredb')

    def run_session(self, decision):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / 'project'
            workspace.mkdir()
            target = Target(Member('fake', 'Test Model', 'fake', 'fake'), SimpleNamespace(), '')
            actions = iter([
                {'tool':'write_file','arguments':{'path':'result.txt','content':'approved content'},'reason':'Write result'},
                {'done':True,'summary':'Complete'},
            ])
            def fake_ask(profile, prompt, context, key, **kwargs):
                body = json.dumps(next(actions)) if prompt.startswith(PROTOCOL) else 'Test response'
                return SimpleNamespace(body=body)
            prompts = iter(['prepare a file', decision, '/quit'])
            with patch.object(room_terminal, 'data_dir', return_value=root/'data'), \
                 patch.object(room_terminal, 'choose_targets', return_value=(target,)), \
                 patch.object(room_terminal, 'ask_profile', side_effect=fake_ask), \
                 patch('sys.stdin.isatty', return_value=True), \
                 patch('builtins.input', side_effect=lambda prompt='': next(prompts)), \
                 contextlib.redirect_stdout(io.StringIO()):
                result = room_terminal.main(['--workspace', str(workspace)])
            self.assertEqual(result, 0)
            output = workspace/'result.txt'
            return output.read_text(encoding='utf-8') if output.exists() else None

    def test_denied_write_does_not_execute(self):
        self.assertIsNone(self.run_session('NO'))

    def test_approved_write_executes(self):
        self.assertEqual(self.run_session('YES'), 'approved content')


if __name__ == '__main__':
    unittest.main()
