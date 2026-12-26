"""회원가입 알림 (YeYe홈 앱, FCM): 누가 가입을 요청하면 원래 관리자의 휴대폰에 알리고, 그 자리에서 허락함.

- 어느 화면에서 가입했든 (web_server._account_signup, 예전 앱의 이름만 보내는 가입). 원래 관리자가 로그인한 휴대폰(duty_push_tokens) 모두에
- 앱 1.78부터(signup = 1): 데이터 알림을 앱이 '허락' 단추를 붙여 띄움 (SignupAction.java). 누르면 앱이 열리고 같은 내용의 창.
  그전 앱: 단추 없이 시스템이 띄우는 알림
- 허락은 /api/ledger/admin {action: signup-approve}: 관리자 페이지에서와 같이 가입한 페이지의 기능만 켬 (accounts.approve)
"""
import threading

from config import log_msg, short_err
from storage import _db
import accounts
import duty_push
import user_push

LABEL = '가입 알림'
KIND = 'signup'      # DutyPush.java KIND_SIGNUP과 같게


def _asking(conn, where, value):
    return conn.execute(f"SELECT id, login_id, name, note, status, signup_feature FROM ledger_users WHERE {where} = ?", (value,)).fetchone()


def _words(row):
    """(제목, 내용)"""
    label = accounts.FEATURE_LABELS.get(row['signup_feature'], '')
    lines = [f"아이디 {row['login_id']}", f"“{row['note']}”" if row['note'] else '',
             f'허락하면 {label}만 쓸 수 있어요' if label else '허락한 뒤 쓸 기능은 관리자 페이지에서 켜 주세요']
    return f"회원가입 요청 · {row['name']}", '\n'.join(l for l in lines if l)


def messages(login_id):
    """duty_push.send에 줄 알림 (기다리는 요청이 아니거나 받을 휴대폰이 없으면 빈 목록)"""
    with _db() as conn:
        row = _asking(conn, 'login_id', login_id)
        phones = conn.execute("""SELECT t.token, t.signup FROM duty_push_tokens t JOIN ledger_sessions s ON s.token_hash = t.session_hash
                                 JOIN ledger_users u ON u.id = s.user_id WHERE u.is_admin = 1""").fetchall()
    if not row or row['status'] != 'pending':
        return []
    title, body = _words(row)
    data = {'kind': KIND, 'user_id': str(row['id'])}
    new, old = ([p['token'] for p in phones if bool(p['signup']) is on] for on in (True, False))
    out = []
    if new:
        out.append({'title': title, 'body': body, 'tokens': new, 'data_only': True, 'data': data})
    if old:
        out.append({'title': title, 'body': body, 'tokens': old, 'channel': user_push.CHANNEL, 'data': data})
    return out


def asked(login_id):
    """가입 요청이 들어옴. 보내기는 따로 스레드에서 (가입 답을 늦추지 않게), 못 보내도 가입 요청은 그대로"""
    try:
        got = messages(login_id)
    except Exception as e:
        log_msg(f"[{LABEL}] 오류: {short_err(e)}", "ERROR")
        return
    if got:
        _fire(got)


def _fire(got):
    def run():
        try:
            duty_push.send(got, LABEL)
        except Exception as e:
            log_msg(f"[{LABEL}] 오류: {short_err(e)}", "ERROR")
    threading.Thread(target=run, daemon=True, name='signup-push').start()


def _waiting(user_id):
    with _db() as conn:
        row = _asking(conn, 'id', user_id)
    if not row:
        raise accounts.AccountError('이미 거절했거나 지운 요청이에요.')
    if row['status'] != 'pending':
        raise accounts.AccountError(f"{row['name']}님은 이미 허락했어요.")
    return row


def show(user_id):
    """알림을 눌러 연 창에 보일 것"""
    title, body = _words(_waiting(user_id))
    return {'title': title, 'body': body}


def approve(user_id):
    """허락하고, 휴대폰에 잠깐 보일 말"""
    row = _waiting(user_id)
    accounts.approve(user_id)
    log_msg(f"[계정] 휴대폰 알림에서 허락: {row['login_id']}")
    label = accounts.FEATURE_LABELS.get(row['signup_feature'], '')
    return {'message': f"{row['name']}님을 허락했어요. " + (f'{label}만 쓸 수 있어요.' if label else '쓸 기능은 관리자 페이지에서 켜 주세요.')}
