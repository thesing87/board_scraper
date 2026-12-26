"""회원 한 사람에게 보내는 휴대폰 알림 (YeYe홈 앱, FCM): 주식·충전기 알림처럼 원래 관리자는 텔레그램으로 받고
다른 회원은 텔레그램 대화방이 없어 앱 알림으로 받는 것.

- 그 회원이 로그인한 휴대폰(duty_push_tokens, 앱이 알림을 하나라도 켜면 등록)에 보냄. 보내기는 duty_push.send
- 텔레그램용 글(HTML <b> 등)을 받으면 태그를 빼고 첫 줄을 제목, 나머지를 내용으로
- data kind: 'stocks'·'charger'·'fuel' (앱 1.61부터 이 종류를 '주식·충전기(·주유비) 알림' 채널로 띄우고 누르면 그 화면. fuel은 1.77부터 주유비 화면을 엶.
  그전 앱은 앱이 뒤에 있으면 시스템이 띄우고, 앞에 있으면 근무표 알림처럼 띄움)
"""
import html
import re

from storage import _db

CHANNEL = 'user_alert'      # 앱의 알림 채널 (DutyPush.java USER_CHANNEL과 같게)
_TAG_RE = re.compile(r'<[^>]+>')


def tokens(user_id):
    """그 회원이 로그인한 휴대폰의 FCM 토큰"""
    with _db() as conn:
        return [r['token'] for r in conn.execute(
            """SELECT t.token FROM duty_push_tokens t JOIN ledger_sessions s ON s.token_hash = t.session_hash
               WHERE s.user_id = ?""", (user_id,))]


def ready(user_id):
    """알림을 받을 휴대폰이 있는지"""
    return bool(tokens(user_id))


def plain(text):
    """텔레그램 HTML 글 → (제목, 내용)"""
    lines = html.unescape(_TAG_RE.sub('', str(text or ''))).strip().splitlines()
    title = lines[0].strip() if lines else ''
    body = '\n'.join(l for l in lines[1:] if l.strip()).strip()
    return title, body


def send(user_id, text, kind, key='', label='회원 알림'):
    """보낸 휴대폰 수 (받을 휴대폰이 없거나 Firebase 키가 없으면 0)"""
    got = tokens(user_id)
    if not got:
        return 0
    title, body = plain(text)
    import duty_push
    return duty_push.send([{'title': title, 'body': body or title, 'tokens': got, 'channel': CHANNEL,
                            'data': {'kind': kind, 'key': str(key or '')}}], label)
