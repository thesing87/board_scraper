# 게임 그래픽 도구 (2026-12-23)

게임 그림을 이 PC의 그림 AI로 그리고 묶은 차례. 그림 AI(`worker.py`, 모델, 그린 원본)는 깃에 없는 `output/art_tool`에 있고, 여기 있는 것은 사본이라 그 폴더에 두고 돌림.

1. `up1.py`~`up9.py`: 그릴 것과 설명(주문서). `worker.py`가 하나씩 그려 `out/up/{toon,clay}/`에 둠
2. `sheet.py`: 그린 것을 한 장에 모아 보고 고름
3. `pack_seogo.py` (고른 것 `seogo_pick.*`): 서고의 밤 → `app/static/seogo/`, `seogo-art.js`
4. `pack_kkachi.py` (풍경 `kkachi_scene.*`): 까치네 과일청 → `app/static/kkachi/`, `kkachi-atlas.js`
5. `card_kkachi.py`(게임 화면의 그리기 함수로 카드 그림을 만듦) 다음에 `pack_cards.py`: 목록 카드, 아이콘, 스도쿠 책상

6. `unlock/`: 서고의 밤에 해금으로 들어간 것(스테이지·캐릭터·재주·무기·물건)과 제목 글씨. 대시보드의 로컬 AI로 그린 원본은 깃에 없는 `output/art_unlock`에 있고, `pack_unlock.py`(배경 지우기는 `cut.py`)와 `pack_logo.py`가 `sheet2.webp`·`logo.webp`로 묶음. 배경 셋(`hall-*.webp`)은 같은 폴더의 `orig/`를 줄인 것 판 안의 사건과 유물 그림은 `pack_event.py`가 `sheet3.webp`와 `seogo-art3.js`로 묶음 (원본은 `output/art_tool/out/upcut/relic`)

7. `bagknight/`: 배낭 기사. 대시보드의 로컬 AI로 그린 원본은 깃에 없는 `output/art_bagknight`에 있고, 여기 있는 것은 사본이라 그 폴더에 두고 돌림. `jobs.py`(그림 이름과 로컬 AI 작업 번호) → `take.py`(미리보기 모으기) → `cuts.py`(배경 지우기) → `pack.py`(크기 맞춰 묶기, `bagknight-art.js`) → `build.py`(코드 손질과 해 보는 시안) → `install.py`(`app/static`으로 옮기고 꾸밈 그림에 판 번호 붙이기). `build.py`는 새 그림을 넣기 전 판에서 다시 만들기 때문에, 그 뒤에 게임 코드를 고쳤다면 `install.py`로 덮지 말고 `app/static`을 바로 고침

그림체: 까치네 과일청만 말랑한 3D(clay), 나머지는 또렷한 만화(toon).
카드·아이콘·책상 그림을 바꾸면 쓰는 곳의 `?v=1`을 올려야 새 그림이 보임 (30일 보관). 게임 안 그림은 묶는 도구가 판 번호를 저절로 바꿈.

## 꿀꺽 구멍 (hole/)

- 그림 → 3D → 겉면을 굽고 묶는 도구는 이 PC의 `output/art_hole/`에 있음 (git에는 없음). 결과가 `app/static/hole/`의 `*.webp`(겉면·바닥·아이콘)와 `m-<판>.json`(모양)
- 화면 글이나 그림·모양을 고치면 `hole/stamp.py`를 돌려 글꼴과 판 번호를 새로 적음
- 물건 크기나 배치(`hole-stages.js`)를 바꾸면 서버 `app/hole.py`의 `TOTAL`·`THINGS`도 고침 (`tests/e2e_hole.py stages`가 견줌)
