"""Gemini API (Google AI Studio 키)로 JSON 답 받기. 지금은 밈 뜻 풀이(memes.py)만 씀.

- 키는 주소에 넣지 않고 x-goog-api-key 머리글로 보냄 (주소는 로그·오류 글에 남을 수 있어서)
- 모델: GEMINI_MODEL이 있으면 그것, 없으면 모델 목록에서 generateContent를 쓸 수 있는 Flash 중 가장 새 판
  (lite·image·tts·live·audio 같은 특수 모델은 빼고, 정식판을 미리보기판보다 먼저). 고른 모델은 하루 동안 기억
- 무료 등급은 보낸 내용이 구글 학습에 쓰일 수 있으므로 공개된 글 제목 같은 것만 보냄
"""
import json
import re
import time

import requests

from config import GEMINI_API_KEY, GEMINI_MODEL

API = 'https://generativelanguage.googleapis.com/v1beta'
TIMEOUT = (10, 60)
MODEL_TTL_SECONDS = 24 * 60 * 60
SKIP_WORDS = ('lite', 'image', 'tts', 'live', 'audio', 'embedding', 'vision', 'learnlm', 'robotics', 'computer')

_model = {'name': '', 'at': 0.0}


class GeminiError(Exception):
    pass


def configured():
    return bool(GEMINI_API_KEY)


def _headers():
    return {'x-goog-api-key': GEMINI_API_KEY, 'Content-Type': 'application/json'}


def _version(name):
    """'models/gemini-3.6-flash' → (3, 6). 숫자가 없으면 (0,)"""
    m = re.search(r'gemini-(\d+(?:\.\d+)*)', name)
    return tuple(int(x) for x in m.group(1).split('.')) if m else (0,)


def pick_model(models):
    """모델 목록(API의 models 배열)에서 쓸 Flash 모델 이름 ('models/…'를 뗀 것). 없으면 ''"""
    found = []
    for m in models:
        name = m.get('name', '').removeprefix('models/')
        low = name.lower()
        if 'flash' not in low or 'generateContent' not in (m.get('supportedGenerationMethods') or []):
            continue
        if any(w in low for w in SKIP_WORDS):
            continue
        # 정식판(이름에 preview·exp·날짜 없음) 먼저, 그다음 판 번호 큰 것
        stable = not re.search(r'preview|exp|\d{2}-\d{2}', low)
        found.append((stable, _version(name), not low.endswith('-latest'), name))
    if not found:
        return ''
    return max(found)[3]


def model():
    if GEMINI_MODEL:
        return GEMINI_MODEL
    if _model['name'] and time.time() - _model['at'] < MODEL_TTL_SECONDS:
        return _model['name']
    res = requests.get(f'{API}/models', params={'pageSize': 200}, headers=_headers(), timeout=TIMEOUT)
    if res.status_code != 200:
        raise GeminiError(f'모델 목록 응답 {res.status_code}: {_error_text(res)}')
    name = pick_model(res.json().get('models') or [])
    if not name:
        raise GeminiError('쓸 수 있는 Flash 모델이 없음')
    _model.update(name=name, at=time.time())
    return name


def _error_text(res):
    try:
        return (res.json().get('error') or {}).get('message', '')[:150]
    except ValueError:
        return res.text[:150]


def generate_json(prompt, schema, temperature=0.2):
    """프롬프트를 보내 schema 모양의 JSON 답을 받음. (답, 쓴 모델). 실패하면 GeminiError"""
    if not configured():
        raise GeminiError('GEMINI_API_KEY 없음')
    name = model()
    body = {
        'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
        'generationConfig': {'responseMimeType': 'application/json', 'responseSchema': schema, 'temperature': temperature},
    }
    res = requests.post(f'{API}/models/{name}:generateContent', data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
                        headers=_headers(), timeout=TIMEOUT)
    if res.status_code == 429:
        raise GeminiError('한도 초과 (429)')
    if res.status_code != 200:
        if res.status_code == 404:
            _model['name'] = ''   # 모델이 없어졌으면 다음엔 다시 고름
        raise GeminiError(f'응답 {res.status_code}: {_error_text(res)}')
    data = res.json()
    try:
        text = ''.join(p.get('text', '') for p in data['candidates'][0]['content']['parts'])
        return json.loads(text), name
    except (KeyError, IndexError, TypeError, ValueError):
        reason = ((data.get('candidates') or [{}])[0].get('finishReason') or (data.get('promptFeedback') or {}).get('blockReason') or '알 수 없음')
        raise GeminiError(f'답을 읽지 못함 ({reason})')
