"""키워드 게시판 시험에 쓰는 가짜 자료.

예전에는 실제로 모은 글(output/board_data_backup.json 등, git에 올리지 않음)을 복사해 썼는데, 그 파일이 없는 PC에서는
시험이 시작하자마자 멈췄음. 그래서 같은 모양의 글을 여기서 만들어 냄. 부를 때마다 똑같이 나옴(난수 씨앗 고정).

시험이 기대는 것 (바꿀 때 조심):
- 키워드 순서: 싼타페가 맨 앞 (첫 게시판), 자동차에 싼타페·싼하·캐스퍼·EV5, 야구에 삼성
- 알림: 자동차는 동영상만, 야구는 모두 끔 (e2e_alerts)
- '싼타페 하이브리드'로 찾으면 꼭 HYBRID(12)건이고 모두 싼타페와 싼하 두 게시판에 함께 있음 (e2e_feed, test_backend)
- 싼하는 지워지지 않은 글이 21개 넘고 새 글일수록 번호가 큼 (sim_sync)
- 게시판마다 안 읽은 새 글이 NEW(14)개 = 두 쪽 (e2e_home, e2e_unread)
- 글 하나가 화면 절반쯤 되게 김: 짧으면 화면에 다 보여 바로 읽음이 되어 e2e_feed의 '지나간 글만 읽음'을 볼 수 없음
"""
import json
import os
import random

HYBRID = 12
NEW = 14
KEYWORDS = {'car': ['싼타페', '싼하', '캐스퍼', 'EV5'], 'digital': ['모니터'], 'baseball': ['삼성']}
BOARD_CONFIG = {'car': {'alert': False, 'video_alert': True}, 'digital': {'alert': True, 'video_alert': True},
                'baseball': {'alert': False, 'video_alert': False}}
COUNTS = {'싼타페': 48, '싼하': 18, '캐스퍼': 30, 'EV5': 25, '모니터': 22, '삼성': 34}   # 싼타페·싼하에는 HYBRID건이 더 붙음

TITLES = ['{} 출고 후기 남깁니다', '{} 이 가격이면 괜찮은가요', '오늘 본 {} 이야기', '{} 고민하다 결국 정했습니다', '{} 한 달 써 본 느낌', '{} 관련해서 질문 있어요']
LINES = ['주말에 직접 보고 왔는데 사진보다 실물이 훨씬 나았습니다.', '가격은 생각보다 조금 높았지만 구성이 좋아서 넘어갔어요.',
         '비슷한 고민 하시는 분들께 도움이 되면 좋겠습니다.', '기다리는 동안 여러 글을 읽어 봤는데 의견이 갈리더군요.',
         '아쉬운 점도 있습니다. 소리가 조금 거슬릴 때가 있어요.', '가족들은 모두 마음에 들어 합니다.', '다음 달에 한 번 더 글 올리겠습니다.',
         '처음 며칠은 낯설었는데 이제는 익숙해졌습니다.', '궁금한 점은 댓글로 물어봐 주세요.']
REPLIES = ['좋은 정보 고맙습니다', '저도 같은 생각이에요', '사진도 올려 주세요', '가격이 조금 아쉽네요', '축하드립니다', '비슷한 경험을 했어요']


def _post(rnd, no, word, title=None, **more):
    body = [f'<p>{word} 이야기입니다. {rnd.choice(LINES)}</p>'] + [f'<p>{line}</p>' for line in rnd.sample(LINES, 8)]
    comments = [{'author': f'댓글이{rnd.randint(1, 40)}', 'date': f'{rnd.randint(1, 23)} 시간 전', 'votes': str(rnd.randint(0, 9)),
                 'content': [f'<p>{rnd.choice(REPLIES)}</p>'], 'is_reply': i > 0 and rnd.random() < 0.3} for i in range(rnd.randint(1, 4))]
    return {'id': str(no), 'title': title or rnd.choice(TITLES).format(word), 'author': f'글쓴이{rnd.randint(1, 60)}',
            'date': f'2026.11.{no % 28 + 1:02d} {no % 24:02d}:{no % 60:02d}', 'views': str(rnd.randint(100, 9000)), 'votes': str(rnd.randint(0, 80)),
            'comment_count': str(len(comments)), 'link': f'https://www.fmkorea.com/{no}', 'content': body, 'videos': [], 'comments': comments, **more}


def make():
    """(글, 키워드, 게시판 설정). 글은 {'게시판::키워드': [새 글부터]} (예전 board_data_backup.json 모양)"""
    rnd = random.Random(20261226)
    numbers = iter(range(9100000000, 9199999999, 137))
    # 번호가 커지는 순서(오래된 글 → 새 글)로 만들고 끝에 뒤집음
    lists = {}
    for board, words in KEYWORDS.items():
        for word in words:
            lists[f'{board}::{word}'] = [_post(rnd, next(numbers), word) for _ in range(COUNTS[word])]
    both = [_post(rnd, next(numbers), '싼타페', f'싼타페 하이브리드(싼하) 이야기 {i + 1}') for i in range(HYBRID)]
    lists['car::캐스퍼'][3]['is_deleted'] = True   # 원문이 지워진 글도 하나
    for key in ('car::싼타페', 'car::싼하'):
        lists[key] += both
    for key, posts in lists.items():
        posts.reverse()
        lists[key] = [dict(p, is_new=i < NEW) for i, p in enumerate(posts)]
    return lists, KEYWORDS, BOARD_CONFIG


def write(folder):
    """시험용 OUTPUT_DIR에 예전 JSON 파일 셋을 씀. storage.init_db()가 읽어 새 DB로 옮김"""
    for name, data in zip(('board_data_backup.json', 'keywords_config.json', 'board_config.json'), make()):
        with open(os.path.join(folder, name), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
