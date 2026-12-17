"""원래 관리자(아이디 OWNER_LOGIN_ID, 기본 thesing87)의 비밀번호를 다시 정해요 (관리자 암호가 없어서, 잊었을 때 쓰는 비상용).
NAS에서:  docker exec -it fmkorea-web python app/owner_password.py
로그인한 기기는 모두 끊겨요."""
import getpass
import sys

import accounts
import storage


def main():
    storage.init_db()
    password = getpass.getpass('새 비밀번호 (6자 이상): ')
    if password != getpass.getpass('한 번 더: '):
        print('두 번 넣은 비밀번호가 달라요.')
        return 1
    try:
        login_id = accounts.set_owner_password(password)
    except accounts.AccountError as e:
        print(e)
        return 1
    print(f'비밀번호를 바꿨어요. 아이디 {login_id}로 로그인해 주세요.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
