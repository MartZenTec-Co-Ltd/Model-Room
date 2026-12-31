"""Local GGUF streaming regression tests. No accounts or model files required."""
import io
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import patch
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from room_core import ReplyError, chat_completion
from room_llama import _read_completion, _local_completion


def packet(content='', reason=None, thinking=''):
    delta = dict(content=content, reasoning_content=thinking)
    event = {'choices': [dict(delta=delta, finish_reason=reason)]}
    return b'data: ' + json.dumps(event, ensure_ascii=False).encode() + b'\n\n'


def response(data, mime='text/event-stream; charset=utf-8'):
    obj = io.BytesIO(data)
    obj.headers = {'Content-Type': mime}
    return obj


class LocalReplies(unittest.TestCase):
    def test_slow_stream_outlives_socket_timeout(self):
        received = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                received.update(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                for chunk in [packet(thinking='hidden'), packet('你'), packet('好'), packet('！')]:
                    self.wfile.write(chunk)
                    self.wfile.flush()
                    time.sleep(.15)
                self.wfile.write(packet(reason='stop'))
                self.wfile.write(b'data: {"choices":[],"usage":{"completion_tokens":4}}\n\ndata: [DONE]\n\n')

        with HTTPServer(('127.0.0.1', 0), Handler) as server:
            server.timeout = 2
            worker = threading.Thread(target=server.handle_request, daemon=True)
            worker.start()
            reply = chat_completion('test', '', endpoint=f'http://127.0.0.1:{server.server_port}/v1/chat/completions',
                speaker='local', profile_id='local', model='local', key='', options={'max_tokens': 32},
                thinking='direct', request_timeout=.4, completion_transport=_local_completion)
            worker.join(3)
        self.assertGreater(reply.details['elapsed'], .4)
        self.assertEqual(reply.body, '你好！')
        self.assertEqual(reply.details['completion_tokens'], 4)
        self.assertTrue(received['stream'])
        self.assertFalse(received['chat_template_kwargs']['enable_thinking'])
        self.assertEqual(received['reasoning_budget'], 0)

    def test_json_fallback(self):
        data = b'{"choices":[{"message":{"content":"OK"},"finish_reason":"stop"}]}'
        result = _read_completion(response(data, 'application/json'), 32)
        self.assertEqual(result['choices'][0]['message']['content'], 'OK')

    def test_diagnoses_empty_and_incomplete_results(self):
        for data, hint in [(packet(reason='length', thinking='hidden'), '512'),
                           (packet(reason='stop', thinking='hidden'), '思考'),
                           (packet(reason='stop'), '模板'),
                           (packet('unfinished command'), '中断'),
                           (b'data: {"error":{"message":"hidden"}}\n', '生成失败')]:
            with self.subTest(hint=hint), self.assertRaisesRegex(ReplyError, hint) as caught:
                _read_completion(response(data), 512)
            self.assertNotIn('hidden', str(caught.exception))

    def test_local_failures(self):
        for issue, hint in [(TimeoutError(), '600'), (urllib.error.URLError(TimeoutError()), '600'),
                            (ConnectionResetError(), '连接中断'), (ValueError(), '解析'),
                            (urllib.error.HTTPError('http://127.0.0.1', 503, '', {}, None), '503')]:
            with patch('urllib.request.OpenerDirector.open', side_effect=issue):
                with self.assertRaisesRegex(ReplyError, hint):
                    _local_completion('http://127.0.0.1', {}, {'max_tokens': 512}, 600)

    def test_cloud_transport_unchanged(self):
        data = {'choices': [{'message': {'content': 'OK'}}]}
        with patch('room_core.http_json', return_value=(data, 200, None, 1)) as send:
            chat_completion('test', '', endpoint='https://example.invalid', speaker='test',
                            profile_id='test', model='test', key='', options={}, thinking='')
        payload = send.call_args.args[2]
        self.assertFalse(payload['stream'])
        self.assertNotIn('reasoning_budget', payload)


if __name__ == '__main__':
    unittest.main()
