"""Gemini API (Google AI Studio 키)로 JSON 답 받기. 밈 뜻 풀이(memes.py)·가계부 AI 분류(ledger_ai.py)·노래 녹음 AI 정리(karaoke_ai.py).

- 키는 주소에 넣지 않고 x-goog-api-key 머리글로 보냄 (주소는 로그·오류 글에 남을 수 있어서)
- 모델: GEMINI_MODEL이 있으면 그것, 없으면 모델 목록에서 generateContent를 쓸 수 있는 Flash 중 가장 새 판
  (lite·image·tts·live·audio 같은 특수 모델은 빼고, 정식판을 미리보기판보다 먼저). 후보 목록은 하루 동안 기억
- 몰림(503)·한도 초과(429)·답이 늦음(시간 초과)·연결 오류면 다음 후보 모델로 (무료 한도는 모델마다 따로).
  429면 구글이 알려 주는 걸린 한도(QuotaFailure: 1분·하루 요청 수, 입력 토큰, 검색 등과 그 값·모델, RetryInfo: 몇 초 뒤)를
  오류 글과 GeminiError.quotas에 담음 (어떤 한도인지 화면·기록에서 알 수 있게)
  붐빌 때는 짧은 답에도 1분 넘게 걸리는 일이 있어(2026-12 확인) 답 기다리는 시간을 넉넉히
- 실패한 모델(한도 429·몰림 503·서버 오류·답이 늦음·끊김)은 COOL_SECONDS 동안(하루 한도면 풀릴 때까지) 후보 순서의 맨 뒤로.
  무료 등급에서 가장 새 모델이 계속 한도·몰림이라 요청마다 그 모델부터 묻느라 1~2초, 가끔은 답을 기다리다 90초를 버렸음 (2026-12-18 확인).
  검색 한도만 걸린 것은 미루지 않음 (검색 없이 물으면 되니까). 답을 받으면 바로 풀어 줌. 서버가 다시 켜지면 잊음
- 무료 등급은 보낸 내용이 구글 학습에 쓰일 수 있으므로 공개된 글 제목 같은 것만 보냄.
  예외: 노래 녹음 AI 정리는 녹음(목소리)을 보냄 — 무료 키로 보내도 된다고 정함 (2026-12-15)
- 소리 같은 파일은 media=[(형식, 바이트)]로 요청 안에 바로 넣어 보냄 (요청 하나 20MB 아래만, 큰 것은 나눠서)
"""
import base64
import json
import re
import time

import requests

from config import GEMINI_API_KEY, GEMINI_MODEL, log_msg

API = 'https://generativelanguage.googleapis.com/v1beta'
TIMEOUT = (10, 60)           # 모델 목록
ANSWER_TIMEOUT = (10, 90)    # 답 (generateContent)
MODEL_TTL_SECONDS = 24 * 60 * 60
SKIP_WORDS = ('lite', 'image', 'tts', 'live', 'audio', 'embedding', 'vision', 'learnlm', 'robotics', 'computer', 'omni')
# 몰림(503)·서버 오류는 같은 모델로 잠깐 뒤 한 번 더, 그래도 안 되거나 한도 초과(429)·없는 모델(404)이면 다음 모델로 (모두 이만큼까지)
TRY_MODELS = 3
RETRY_WAIT_SECONDS = 5
NEXT_MODEL_CODES = (404, 429, 500, 502, 503, 504)
COOL_SECONDS = 30 * 60          # 실패한 모델을 뒤로 미루는 시간
MISSING_COOL_SECONDS = 24 * 60 * 60   # 없는 모델(404)

_model = {'names': [], 'at': 0.0}
_cool = {}   # 모델 이름 → 이때까지 뒤로 미룸 (time.time())


class GeminiError(Exception):
    def __init__(self, msg, quotas=None):
        super().__init__(msg)
        self.quotas = quotas or []   # 429 때 걸린 한도들 (quota_info)


def quota_info(res, model):
    """429 응답 → 걸린 한도들 [{model, what, value, retry, search, day, id}]. 자세한 내용이 없으면 []"""
    try:
        details = (res.json().get('error') or {}).get('details') or []
    except (ValueError, AttributeError):
        return []
    retry = None
    for d in details:
        if isinstance(d, dict) and str(d.get('@type', '')).endswith('RetryInfo'):
            m = re.match(r'(\d+(?:\.\d+)?)s', str(d.get('retryDelay', '')))
            retry = float(m.group(1)) if m else None
    out = []
    for d in details:
        if not isinstance(d, dict) or not str(d.get('@type', '')).endswith('QuotaFailure'):
            continue
        for v in d.get('violations') or []:
            qid, metric = str(v.get('quotaId') or ''), str(v.get('quotaMetric') or '')
            text = (qid + ' ' + metric).lower()
            day, minute = 'perday' in text or 'per_day' in text, 'perminute' in text or 'per_minute' in text
            search = 'search' in text or 'grounding' in text
            what = ' '.join(x for x in ('검색' if search else '', '하루' if day else '1분' if minute else '',
                                        '입력 토큰' if 'token' in text else '요청 수') if x) if (day or minute or search) else (qid or metric or '알 수 없는 한도')
            out.append({'model': str((v.get('quotaDimensions') or {}).get('model') or model), 'what': what,
                        'value': str(v.get('quotaValue') or ''), 'retry': retry, 'search': search, 'day': day, 'id': qid})
    return out


def quota_text(quotas):
    """걸린 한도를 한 줄로: '검색 하루 요청 수 (한도 500) — m-a, m-b · 하루 한도는 …' """
    if not quotas:
        return ''
    groups = {}
    for q in quotas:
        groups.setdefault((q['what'], q['value']), []).append(q['model'])
    parts = [f"{what}{f' (한도 {int(value):,})' if value.isdigit() else ''} — {', '.join(dict.fromkeys(ms))}"
             for (what, value), ms in groups.items()]
    retry = max((q['retry'] for q in quotas if q['retry']), default=None)
    if any(q['day'] for q in quotas):
        tail = ' · 하루 한도는 매일 오후 4~5시(미국 서부 자정)에 풀려요'
    elif retry:
        tail = f' · 약 {int(retry) + 1}초 뒤 다시 돼요'
    else:
        tail = ''
    return ' / '.join(parts) + tail


def configured():
    return bool(GEMINI_API_KEY)


def _headers():
    return {'x-goog-api-key': GEMINI_API_KEY, 'Content-Type': 'application/json'}


def _version(name):
    """'models/gemini-3.6-flash' → (3, 6). 숫자가 없으면 (0,)"""
    m = re.search(r'gemini-(\d+(?:\.\d+)*)', name)
    return tuple(int(x) for x in m.group(1).split('.')) if m else (0,)


def rank_models(models):
    """모델 목록(API의 models 배열)에서 쓸 만한 Flash 모델 이름들 ('models/…'를 뗀 것), 좋은 것부터"""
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
    return [x[3] for x in sorted(found, reverse=True)]


def pick_model(models):
    ranked = rank_models(models)
    return ranked[0] if ranked else ''


def models():
    """쓸 모델 후보 (좋은 것부터). GEMINI_MODEL이 있으면 그것만"""
    if GEMINI_MODEL:
        return [GEMINI_MODEL]
    if _model['names'] and time.time() - _model['at'] < MODEL_TTL_SECONDS:
        return _model['names']
    res = requests.get(f'{API}/models', params={'pageSize': 200}, headers=_headers(), timeout=TIMEOUT)
    if res.status_code != 200:
        raise GeminiError(f'모델 목록 응답 {res.status_code}: {_error_text(res)}')
    names = rank_models(res.json().get('models') or [])
    if not names:
        raise GeminiError('쓸 수 있는 Flash 모델이 없음')
    _model.update(names=names, at=time.time())
    return names


def model():
    return models()[0]


def _day_reset_wait():
    """하루 한도가 풀릴 때까지(초): 다음 미국 서부 자정(08:00 UTC, 여름엔 한 시간 일찍 풀려도 넉넉히)"""
    return (8 * 3600 - time.time() % 86400) % 86400 or 86400


def _cool_down(name, seconds, why):
    _cool[name] = time.time() + seconds
    log_msg(f"[Gemini] {name} {why} → {int(seconds // 60)}분 동안 뒤로 미룸", "WARN")


def ordered(names):
    """후보 순서: 미뤄 두지 않은 모델 먼저 (원래 순서), 미룬 모델은 빨리 풀리는 것부터 뒤에"""
    now = time.time()
    ready = [n for n in names if _cool.get(n, 0) <= now]
    return ready + sorted((n for n in names if n not in ready), key=lambda n: _cool[n])


def _error_text(res):
    try:
        return (res.json().get('error') or {}).get('message', '')[:150]
    except ValueError:
        return res.text[:150]


def generate_json(prompt, schema, temperature=0.2, media=None, timeout=None, search=False, max_models=None):
    """프롬프트를 보내 schema 모양의 JSON 답을 받음. (답, 쓴 모델). 모든 후보가 실패하면 마지막 오류로 GeminiError.
    media: [(mime, bytes)] 함께 보낼 파일 (소리 등) · timeout: 답 기다리는 시간 (기본 ANSWER_TIMEOUT)
    search: 구글 검색을 쓰게 함 (google_search 도구). 모델이 검색과 JSON 답을 함께 못 하면 응답 400 → 부르는 쪽이 search 없이 다시
    max_models: 후보 모델을 이만큼까지만 (기본 TRY_MODELS)"""
    if not configured():
        raise GeminiError('GEMINI_API_KEY 없음')
    parts = [{'inline_data': {'mime_type': mime, 'data': base64.b64encode(data).decode('ascii')}} for mime, data in (media or [])]
    req = {
        'contents': [{'role': 'user', 'parts': parts + [{'text': prompt}]}],
        'generationConfig': {'responseMimeType': 'application/json', 'responseSchema': schema, 'temperature': temperature},
    }
    if search:
        req['tools'] = [{'google_search': {}}]
    body = json.dumps(req, ensure_ascii=False).encode('utf-8')
    error, quotas = None, []
    for name in ordered(models())[:min(TRY_MODELS, max_models or TRY_MODELS)]:
        for attempt in (1, 2):
            try:
                res = requests.post(f'{API}/models/{name}:generateContent', data=body, headers=_headers(), timeout=timeout or ANSWER_TIMEOUT)
            except (requests.Timeout, requests.ConnectionError) as e:
                # 늦거나 끊기면 같은 모델로 다시 기다리지 않고 다음 모델로
                error, res = GeminiError(f'{name} 답이 늦거나 끊김 ({type(e).__name__})'), None
                _cool_down(name, COOL_SECONDS, f'답이 늦거나 끊김 ({type(e).__name__})')
                break
            if res.status_code == 200:
                _cool.pop(name, None)
                return _answer(res.json()), name
            if res.status_code == 429:
                got = quota_info(res, name)
                quotas += got
                error = GeminiError('한도 초과 (429)' + (f': {quota_text(quotas)}' if quotas else ''), list(quotas))
                if not got or not all(q['search'] for q in got):   # 검색 한도만이면 미루지 않음
                    day = any(q['day'] and not q['search'] for q in got)
                    _cool_down(name, _day_reset_wait() if day else COOL_SECONDS, '하루 한도' if day else '한도 초과 (429)')
            else:
                error = GeminiError(f'응답 {res.status_code}: {_error_text(res)}')
            if res.status_code in (500, 502, 503, 504) and attempt == 1:
                time.sleep(RETRY_WAIT_SECONDS)
                continue
            if res.status_code in (500, 502, 503, 504):
                _cool_down(name, COOL_SECONDS, f'응답 {res.status_code}')
            elif res.status_code == 404:
                _cool_down(name, MISSING_COOL_SECONDS, '없는 모델 (404)')
            break
        if res is not None and res.status_code not in NEXT_MODEL_CODES:
            break
    raise error


def _answer(data):
    try:
        text = ''.join(p.get('text', '') for p in data['candidates'][0]['content']['parts'])
        return json.loads(text)
    except (KeyError, IndexError, TypeError, ValueError):
        reason = ((data.get('candidates') or [{}])[0].get('finishReason') or (data.get('promptFeedback') or {}).get('blockReason') or '알 수 없음')
        raise GeminiError(f'답을 읽지 못함 ({reason})')
