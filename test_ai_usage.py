import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import recap


class AIUsageTests(unittest.TestCase):
    def test_codex_attaches_images_without_changing_text_only_calls(self):
        def run(args, **kwargs):
            Path(args[args.index('-o') + 1]).write_text('{"usable":true}')
            return subprocess.CompletedProcess(args, 0, '', '')
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'AI_USAGE', Path(d) / 'usage.jsonl'), \
                patch.object(recap.subprocess, 'run', side_effect=run) as command:
            recap._codex('ดูภาพ', False, images=[Path(d) / 'timeline.jpg'])
            args = command.call_args.args[0]
            self.assertIn('--image', args)
            self.assertTrue(args[args.index('--image') + 1].endswith('timeline.jpg'))

    def test_claude_allows_image_read_tool_only_for_image_requests(self):
        result = subprocess.CompletedProcess([], 0, json.dumps({'result': '{"usable":true}'}), '')
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'AI_USAGE', Path(d) / 'usage.jsonl'), \
                patch.object(recap.subprocess, 'run', return_value=result) as command:
            recap._claude('ดูภาพ', False, images=[Path(d) / 'timeline.jpg'])
            args = command.call_args.args[0]
            self.assertEqual(args[args.index('--tools') + 1], 'Read')
            self.assertIn('timeline.jpg', command.call_args.kwargs['input'])
            recap._claude('ข้อความ', False)
            args = command.call_args.args[0]
            self.assertEqual(args[args.index('--tools') + 1], '')

    def test_story_model_goes_to_claude_only(self):
        calls = []
        with patch.object(recap, 'ai_order', return_value=['claude']), \
                patch.object(recap, '_claude', side_effect=lambda p, w, **kw: calls.append(kw) or '{"ok":1}'):
            recap.ask_ai('บท', model='sonnet')
            recap.ask_ai('บท')
        self.assertEqual(calls, [{'model': 'sonnet'}, {}])
        result = subprocess.CompletedProcess([], 0, json.dumps({'result': '{}'}), '')
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'AI_USAGE', Path(d) / 'usage.jsonl'), \
                patch.object(recap.subprocess, 'run', return_value=result) as command:
            recap._claude('บท', False, model='sonnet')
            args = command.call_args.args[0]
            self.assertEqual(args[args.index('--model') + 1], 'sonnet')

    def test_claude_does_not_inherit_codex_config_but_keeps_custom_config(self):
        codex = str(Path.home() / '.codex')
        with patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': codex, 'CODEX_HOME': codex}):
            self.assertNotIn('CLAUDE_CONFIG_DIR', recap.claude_env())
            self.assertEqual(os.environ['CLAUDE_CONFIG_DIR'], codex)
        with patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': str(Path.home() / '.claude-work')}):
            self.assertEqual(recap.claude_env()['CLAUDE_CONFIG_DIR'], str(Path.home() / '.claude-work'))

    def test_claude_returns_answer_and_records_usage_without_prompt_content(self):
        envelope = {'result': '{"ok":true}', 'num_turns': 2, 'modelUsage': {'test-model': {}},
                    'usage': {'input_tokens': 100, 'cache_read_input_tokens': 80, 'output_tokens': 20}}
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'AI_USAGE', Path(d) / 'usage.jsonl', create=True), \
                patch.object(recap.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, json.dumps(envelope), '')):
            self.assertEqual(json.loads(recap._claude('private story text', True)), {'ok': True})
            entry = json.loads(recap.AI_USAGE.read_text())
            self.assertEqual(entry['usage']['input_tokens'], 100)
            self.assertEqual(entry['turns'], 2)
            self.assertNotIn('private story text', recap.AI_USAGE.read_text())

    def test_codex_keeps_answer_file_and_records_completed_turn_usage(self):
        def run(args, **kwargs):
            Path(args[args.index('-o') + 1]).write_text('{"ok":true}')
            return subprocess.CompletedProcess(args, 0, json.dumps({'type': 'turn.completed', 'usage': {
                'input_tokens': 120, 'cached_input_tokens': 90, 'output_tokens': 12}}), '')

        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'AI_USAGE', Path(d) / 'usage.jsonl', create=True), \
                patch.object(recap.subprocess, 'run', side_effect=run):
            self.assertEqual(json.loads(recap._codex('story', False)), {'ok': True})
            entry = json.loads(recap.AI_USAGE.read_text())
            self.assertEqual(entry['usage']['cached_input_tokens'], 90)

    def test_usage_log_failure_does_not_retry_a_successful_ai_request(self):
        result = subprocess.CompletedProcess([], 0, json.dumps({'result': '{"ok":true}', 'modelUsage': None}), '')
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'AI_USAGE', Path(d), create=True), \
                patch.object(recap.subprocess, 'run', return_value=result) as run:
            self.assertEqual(json.loads(recap._claude('story', False)), {'ok': True})
            self.assertEqual(run.call_count, 1)

    def test_random_topic_cycle_covers_every_category_without_repeating(self):
        with patch.object(recap, '_TOPIC_BAG', [], create=True), patch.object(recap.random, 'choice', side_effect=lambda values: values[0]):
            topics = [recap.random_angle().split(' / ')[0].removeprefix('หมวด ') for _ in recap.TOPICS]
        self.assertEqual(set(topics), set(recap.TOPICS))
        self.assertEqual(len(topics), len(set(topics)))

    def test_auto_research_also_supplies_scene_plan_in_one_ai_invocation(self):
        plan = {'title': 'เรื่องใหม่', 'style': 'illustration', 'sources': ['https://example.com/new'],
                'segments': [{'lines': ['เหตุการณ์ใหม่'], 'image': 'a scene'}]}
        calls = []

        def ask(prompt, ai='auto', web=False, log=print):
            calls.append(web)
            return plan if web else plan

        def video(work, *args, **kwargs):
            path = work / 'recap.mp4'
            path.write_bytes(b'video')
            return path

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'out').mkdir()
            with patch.object(recap, 'OUT', root / 'out'), patch.object(recap, 'FINAL', root / 'final'), \
                    patch.object(recap, 'HISTORY', root / 'history.txt'), patch.object(recap, 'ask_ai', ask), \
                    patch.object(recap, 'prepare_audio'), patch.object(recap, 'draw'), patch.object(recap, 'render', video):
                made, errors = recap.make_auto(1, log=lambda m: None)
            self.assertEqual(errors, [])
            self.assertEqual(len(made), 1)
            self.assertEqual(calls, [True], 'ไม่ควรส่งเรื่องเข้า AI รอบที่สองเพื่อเขียนแผนฉากซ้ำ')

    def test_invalid_generated_plan_stops_without_another_ai_request(self):
        with tempfile.TemporaryDirectory() as d, patch.object(recap, 'OUT', Path(d)), \
                patch.object(recap, 'HISTORY', Path(d) / 'history.txt'), \
                patch.object(recap, 'ask_ai', return_value={'title': 'เรื่อง', 'segments': []}) as ask, \
                patch.object(recap, 'prepare_audio', side_effect=AssertionError('ต้องไม่เริ่มพากย์')):
            made, errors = recap.make_auto(1, log=lambda m: None)
            self.assertEqual(made, [])
            self.assertEqual(len(errors), 1)
            self.assertEqual(ask.call_count, 1)


if __name__ == '__main__':
    unittest.main()
