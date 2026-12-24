"""Offline process-level acceptance: python backend/test_summary_task.py."""
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

import api_summarize as api
import database as db

URL = 'https://example.test/video'


def run_phase(path, phase):
    db.DB_PATH = path
    db.init_db()
    if phase == 'seed':
        db.create_user('one@example.test', 'not-a-password')
        db.create_user('two@example.test', 'not-a-password')
    subtitle = {'has_subtitle': True, 'full_text': 'fixture', 'segments': []}

    def extract(url):
        if phase == 'resume' and url == URL + '/interrupted':
            raise AssertionError('checkpoint should avoid extracting again')
        if url.endswith('/missing'):
            return {**subtitle, 'has_subtitle': False, 'full_text': ''}
        return subtitle

    async def model(_, inputs):
        if phase == 'crash':
            os._exit(42)
        yield {'event': 'summary', 'data': 'fixture summary'}
        yield {'event': 'mindmap', 'data': {'markdown': '# fixture'}}

    app = FastAPI()
    app.include_router(api.router)

    def user(request: Request):
        value = request.headers.get('x-test-user')
        return {'id': int(value)} if value else None

    app.dependency_overrides[api.get_optional_user] = user
    with patch.object(api, '_get_extractor', return_value=SimpleNamespace(extract=extract)), \
         patch.object(api, '_get_graphs', return_value=(None, None)), \
         patch.object(api, '_stream_graph', side_effect=model), \
         patch.dict(os.environ, {'VIDEO_INDEX_ENABLED': '0'}), TestClient(app) as client:
        def post(url=URL, owner=1, retry=False):
            headers = {'x-test-user': str(owner)} if owner else {}
            response = client.post('/api/summary-task', headers=headers, json={'url': url, 'retry': retry})
            response.raise_for_status()
            return [tuple(line.split(': ', 1)[1] for line in block.splitlines())
                    for block in response.text.replace('\r\n', '\n').strip().split('\n\n')
                    if block.startswith('event: ')]

        if phase == 'seed':
            assert json.loads(dict(post(owner=None))['error'])['need_login']
            assert 'error' in dict(post(URL + '/missing'))
            assert db.get_user_by_id(1)['daily_summary_count'] == 0
            assert dict(post())['done'] == '[DONE]'
        elif phase == 'crash':
            post(URL + '/interrupted')
            raise AssertionError('process did not exit during model call')
        else:
            count = db.get_user_by_id(1)['daily_summary_count']
            assert count == 2, count
            restored = dict(post())
            assert json.loads(restored['task'])['status'] == 'restored'
            assert 'quota' not in restored and json.loads(restored['summary']) == 'fixture summary'
            assert json.loads(dict(post(URL + '/interrupted'))['error'])['retryable']
            assert dict(post(URL + '/interrupted', retry=True))['done'] == '[DONE]'
            assert db.get_user_by_id(1)['daily_summary_count'] == count
            assert json.loads(dict(post(owner=2))['task'])['status'] == 'running'
            assert db.get_user_by_id(2)['daily_summary_count'] == 1


def test_restart():
    with TemporaryDirectory() as directory:
        path = str(Path(directory) / 'app.db')
        for phase, expected in [('seed', 0), ('crash', 42), ('resume', 0)]:
            result = subprocess.run([sys.executable, __file__, path, phase], timeout=15)
            assert result.returncode == expected, (phase, result.returncode)
    print('摘要任务验收通过：进程中断、结果恢复、字幕复用、重试不重复扣额、账号隔离')


if __name__ == '__main__':
    if len(sys.argv) == 3:
        run_phase(*sys.argv[1:])
    else:
        test_restart()
