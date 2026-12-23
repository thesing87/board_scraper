# 게임 그래픽 도구 (2026-12-23)

게임 그림을 이 PC의 그림 AI로 그리고 묶은 차례. 그림 AI(`worker.py`, 모델, 그린 원본)는 깃에 없는 `output/art_tool`에 있고, 여기 있는 것은 사본이라 그 폴더에 두고 돌림.

1. `up1.py`~`up9.py`: 그릴 것과 설명(주문서). `worker.py`가 하나씩 그려 `out/up/{toon,clay}/`에 둠
2. `sheet.py`: 그린 것을 한 장에 모아 보고 고름
3. `pack_seogo.py` (고른 것 `seogo_pick.*`): 서고의 밤 → `app/static/seogo/`, `seogo-art.js`
4. `pack_kkachi.py` (풍경 `kkachi_scene.*`): 까치네 과일청 → `app/static/kkachi/`, `kkachi-atlas.js`
5. `card_kkachi.py`(게임 화면의 그리기 함수로 카드 그림을 만듦) 다음에 `pack_cards.py`: 목록 카드, 아이콘, 스도쿠 책상

6. `unlock/`: 서고의 밤에 해금으로 들어간 것(스테이지·캐릭터·재주·무기·물건)과 제목 글씨. 대시보드의 로컬 AI로 그린 원본은 깃에 없는 `output/art_unlock`에 있고, `pack_unlock.py`(배경 지우기는 `cut.py`)와 `pack_logo.py`가 `sheet2.webp`·`logo.webp`로 묶음. 배경 셋(`hall-*.webp`)은 같은 폴더의 `orig/`를 줄인 것

그림체: 까치네 과일청만 말랑한 3D(clay), 나머지는 또렷한 만화(toon).
카드·아이콘·책상 그림을 바꾸면 쓰는 곳의 `?v=1`을 올려야 새 그림이 보임 (30일 보관). 게임 안 그림은 묶는 도구가 판 번호를 저절로 바꿈.
