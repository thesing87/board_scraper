"""표준 입력의 글을 텔레그램 상태 알림으로 보냄 (컨테이너 안에서 실행, deploy/notify.sh가 부름).
연결이 안 되면 앱의 다른 알림처럼 대기열에 넣어 수집기가 다시 보냄"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app'))
import notifier  # noqa: E402

text = sys.stdin.buffer.read().decode('utf-8', 'replace').strip()
if text:
    notifier.send_telegram_message(text)
