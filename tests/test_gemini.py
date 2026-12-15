"""gemini.generate_json: 답이 늦거나(시간 초과) 끊기면 같은 모델로 다시 기다리지 않고 다음 모델로, 503은 같은 모델로 한 번 더 뒤 다음,
모두 실패하면 마지막 오류로 GeminiError. 요청은 가짜로 바꿔 끼움 (인터넷 안 씀)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import json
os.environ.update(LOG_LEVEL='CRITICAL', GEMINI_API_KEY='test-key', GEMINI_MODEL='')
import requests
import gemini

gemini._model.update(names=['m-a', 'm-b', 'm-c'], at=9e18)   # 모델 목록은 받지 않음
gemini.RETRY_WAIT_SECONDS = 0
calls = []


class Res:
    def __init__(self, code, data):
        self.status_code, self._data, self.text = code, data, json.dumps(data)

    def json(self):
        return self._data


OK = {'candidates': [{'content': {'parts': [{'text': '[{"a": 1}]'}]}}]}


def fake(plan):
    def post(url, data=None, headers=None, timeout=None):
        name = url.split('/models/')[1].split(':')[0]
        calls.append(name)
        assert timeout == gemini.ANSWER_TIMEOUT
        r = plan[name].pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    return post


# 시간 초과 → 다음 모델, 끊김 → 다음 모델, 셋째에서 답
requests.post = fake({'m-a': [requests.ReadTimeout('late')], 'm-b': [requests.ConnectionError('cut')], 'm-c': [Res(200, OK)]})
assert gemini.generate_json('q', {}) == ([{'a': 1}], 'm-c') and calls == ['m-a', 'm-b', 'm-c'], calls

# 503은 같은 모델로 한 번 더 (그래도 503이면 다음)
calls.clear()
busy = Res(503, {'error': {'message': 'high demand'}})
requests.post = fake({'m-a': [busy, busy], 'm-b': [Res(200, OK)]})
assert gemini.generate_json('q', {})[1] == 'm-b' and calls == ['m-a', 'm-a', 'm-b'], calls

# 모두 늦으면 마지막 오류
calls.clear()
requests.post = fake({n: [requests.ReadTimeout('late')] for n in ('m-a', 'm-b', 'm-c')})
try:
    gemini.generate_json('q', {})
    raise AssertionError('오류가 나야 함')
except gemini.GeminiError as e:
    assert 'm-c' in str(e) and '늦거나' in str(e), e
assert calls == ['m-a', 'm-b', 'm-c'], calls

# 400(요청이 잘못됨)은 다음 모델로 가지 않음
calls.clear()
requests.post = fake({'m-a': [Res(400, {'error': {'message': 'bad'}})]})
try:
    gemini.generate_json('q', {})
    raise AssertionError('오류가 나야 함')
except gemini.GeminiError as e:
    assert '400' in str(e)
assert calls == ['m-a'], calls
print('OK gemini 다음 모델로')
