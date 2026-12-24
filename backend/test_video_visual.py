"""Run from the repo root; use --live for configured OCR and Ollama."""
import base64
import os
from pathlib import Path
import sys
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx

import api_summarize as api
import video_visual

def main(live):
    app = FastAPI()
    app.include_router(api.router)
    client = TestClient(app)
    headers = {'content-type': 'application/octet-stream'}

    def post(body, req_headers=headers):
        return client.post('/api/video-visual', headers=req_headers, content=body)

    assert post(b'').status_code == 401
    app.dependency_overrides[api.get_optional_user] = lambda: {'id': 1}
    with patch.dict(os.environ, VIDEO_VISUAL_ENABLED='0'):
        assert post(b'').status_code == 503
    with patch.dict(os.environ, VIDEO_VISUAL_ENABLED='1'), \
         patch.object(api, '_check_summary_permission', side_effect=AssertionError('visual must not charge quota')):
        assert post(b'').status_code == 400
        assert post(b'', {}).status_code == 415
        with patch.object(api.transcription, 'MAX_UPLOAD', 4):
            assert post(b'12345').status_code == 413
        assert post(b'not a video').status_code == 422
        with video_visual.SLOT:
            assert post(b'a').status_code == 429
        media = Path(__file__).with_name('fixtures').joinpath('visual-cards.mp4').read_bytes()
        with patch.object(video_visual, 'MAX_SECONDS', 5):
            assert post(media).status_code == 422
        if live:
            response = post(media)
        else:
            with patch.dict(os.environ, VISUAL_MODEL='stub'), patch.object(video_visual, 'read_text', return_value='fixture OCR'), \
                 patch.object(video_visual, 'describe', return_value='fixture interpretation') as model:
                response = post(media)
                assert model.call_args.args[1] == 'stub'
        assert response.status_code == 200, response.text
        data = response.json()
        frames = data['frames']
        assert [frame['seconds'] for frame in frames] == [0, 2.4, 4.8], data
        images = [base64.b64decode(frame['image']) for frame in frames]
        assert len(set(images)) == 3 and all(image.startswith(b'\xff\xd8') for image in images)
        if live:
            texts = [frame['text'] for frame in frames]
            print('OCR:', texts, flush=True)
            print('视觉解读:', data['interpretation'] or data['warnings'], flush=True)
            assert all(text and word in text.upper() for text, word in zip(texts, ('CAT', 'DOG', 'BUS'))), texts
            assert all(word in data['interpretation'].upper() for word in ('CAT', 'DOG', 'BUS')), data

        else:
            assert all(frame['text'] == 'fixture OCR' for frame in frames)
            assert data['interpretation'] == 'fixture interpretation'
            with patch.dict(os.environ, VISUAL_MODEL=''), patch.object(video_visual, 'read_text', return_value=''):
                without_model = post(media).json()
                assert all(frame['text'] == '' for frame in without_model['frames'])
                assert not without_model['interpretation'] and without_model['warnings']
            with patch.dict(os.environ, VISUAL_MODEL='stub'), patch.object(video_visual, 'read_text', side_effect=FileNotFoundError), \
                 patch.object(video_visual, 'describe', side_effect=httpx.ConnectError('offline')):
                degraded = post(media).json()
                assert all(frame['text'] is None for frame in degraded['frames'])
                assert not degraded['interpretation'] and degraded['warnings']
    print('视频视觉分析验收通过' + ('（真实 OCR 和 Ollama）' if live else '（真实抽帧，模拟 OCR 和模型）'))


if __name__ == '__main__':
    main('--live' in sys.argv)
