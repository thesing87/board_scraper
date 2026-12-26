"""gemini.generate_json: 답이 늦거나(시간 초과) 끊기면 같은 모델로 다시 기다리지 않고 다음 모델로, 503은 같은 모델로 한 번 더 뒤 다음,
모두 실패하면 마지막 오류로 GeminiError, 실패한 모델은 잠시 뒤로 미룸. 요청은 가짜로 바꿔 끼움 (인터넷 안 씀)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import json, tempfile
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', GEMINI_API_KEY='test-key', GEMINI_MODEL='')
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


def fake(plan, keep_cool=False):
    if not keep_cool:
        gemini._cool.clear()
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

# 429: 구글이 알려 주는 걸린 한도를 오류 글·quotas에 (모델마다, 같은 한도는 한 줄로) · 자세한 내용이 없으면 예전 글 그대로
def limit(model, qid, metric, value, retry=None):
    details = [{'@type': 'type.googleapis.com/google.rpc.QuotaFailure', 'violations': [
        {'quotaMetric': metric, 'quotaId': qid, 'quotaDimensions': {'location': 'global', 'model': model}, 'quotaValue': value}]}]
    if retry:
        details.append({'@type': 'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay': retry})
    return Res(429, {'error': {'code': 429, 'message': 'quota', 'details': details}})


calls.clear()
requests.post = fake({'m-a': [limit('m-a', 'GenerateRequestsPerMinutePerProjectPerModel-FreeTier', 'generativelanguage.googleapis.com/generate_content_free_tier_requests', '10', '33.2s')],
                      'm-b': [limit('m-b', 'GenerateContentInputTokensPerModelPerMinute-FreeTier', 'generativelanguage.googleapis.com/generate_content_free_tier_input_token_count', '250000', '20s')],
                      'm-c': [limit('m-c', 'GenerateRequestsPerMinutePerProjectPerModel-FreeTier', 'generativelanguage.googleapis.com/generate_content_free_tier_requests', '10', '5s')]})
try:
    gemini.generate_json('q', {})
    raise AssertionError('오류가 나야 함')
except gemini.GeminiError as e:
    assert str(e) == '한도 초과 (429): 1분 요청 수 (한도 10) — m-a, m-c / 1분 입력 토큰 (한도 250,000) — m-b · 약 34초 뒤 다시 돼요', str(e)
    assert [(q['model'], q['search'], q['day']) for q in e.quotas] == [('m-a', False, False), ('m-b', False, False), ('m-c', False, False)]
# 검색 하루 한도
calls.clear()
requests.post = fake({n: [limit(n, 'SearchGroundingRequestsPerDayPerProject-FreeTier', 'generativelanguage.googleapis.com/search_grounding_request_count', '500')] for n in ('m-a', 'm-b', 'm-c')})
try:
    gemini.generate_json('q', {}, search=True)
    raise AssertionError('오류가 나야 함')
except gemini.GeminiError as e:
    assert str(e).startswith('한도 초과 (429): 검색 하루 요청 수 (한도 500) — m-a, m-b, m-c · 하루 한도는 매일 오후 4~5시'), str(e)
    assert all(q['search'] and q['day'] for q in e.quotas)
# 알 수 없는 이름은 그대로 · 자세한 내용이 없으면 예전 글
assert gemini.quota_text(gemini.quota_info(limit('m', 'SomethingNew', 'x/new_metric', ''), 'm')) == 'SomethingNew — m'
calls.clear()
requests.post = fake({n: [Res(429, {'error': {'message': 'quota'}})] for n in ('m-a', 'm-b', 'm-c')})
try:
    gemini.generate_json('q', {})
    raise AssertionError('오류가 나야 함')
except gemini.GeminiError as e:
    assert str(e) == '한도 초과 (429)' and e.quotas == [], str(e)

# 실패한 모델은 뒤로 미룸: 한도(429)·답이 늦음 → 다음 요청은 잘 되는 모델부터, 미룬 모델은 빨리 풀리는 것부터 뒤에 · 답을 받으면 풀어 줌
calls.clear()
requests.post = fake({'m-a': [Res(429, {'error': {'message': 'quota'}})], 'm-b': [requests.ReadTimeout('late')], 'm-c': [Res(200, OK), Res(200, OK)]})
assert gemini.generate_json('q', {})[1] == 'm-c' and calls == ['m-a', 'm-b', 'm-c'], calls
assert set(gemini._cool) == {'m-a', 'm-b'}
calls.clear()
assert gemini.generate_json('q', {})[1] == 'm-c' and calls == ['m-c'], calls
assert gemini.ordered(['m-a', 'm-b', 'm-c']) == ['m-c', 'm-a', 'm-b']
gemini._cool['m-a'] = 0   # 풀림
requests.post = fake({'m-a': [Res(200, OK)]}, keep_cool=True)
calls.clear()
assert gemini.generate_json('q', {})[1] == 'm-a' and calls == ['m-a'] and 'm-a' not in gemini._cool, calls
# 하루 한도면 풀릴 때까지 · 검색 한도만이면 미루지 않음 · 400은 미루지 않음
day = limit('m-a', 'GenerateRequestsPerDayPerProjectPerModel-FreeTier', 'x/requests', '20')
requests.post = fake({'m-a': [day], 'm-b': [limit('m-b', 'SearchGroundingRequestsPerDayPerProject-FreeTier', 'x/search_grounding_request_count', '500')],
                      'm-c': [Res(400, {'error': {'message': 'bad'}})]})
try:
    gemini.generate_json('q', {})
except gemini.GeminiError:
    pass
assert abs(gemini._cool['m-a'] - gemini.time.time() - gemini._day_reset_wait()) < 5, gemini._cool
assert set(gemini._cool) == {'m-a'}, gemini._cool
# 모두 미뤄 두었으면 빨리 풀리는 것부터 그래도 물음
gemini._cool.update({'m-a': gemini.time.time() + 300, 'm-b': gemini.time.time() + 100, 'm-c': gemini.time.time() + 200})
assert gemini.ordered(['m-a', 'm-b', 'm-c']) == ['m-b', 'm-c', 'm-a']
print('OK gemini 다음 모델로')
