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

물건을 고치거나 더할 때, 다른 PC에서 할 때는 `hole/이어하기.md`부터. 남은 일을 차례로 하는 명령은 `hole/go.py`.

물건 112종 가운데 109종은 집 PC의 로컬 AI가 만들고, 접시·물놀이장·텔레비전은 형태를 코드로 짓고 겉면 그림만 로컬 AI가 그림 (만드는 중의 것은 `output/art_hole_ai/`, git에는 없음).

1. `pc.py login` : 사이트의 Claude 연결(`/mcp`)에 관리자로 한 번 허락. 그 뒤로 `pc.py call <도구> '{…}'`
2. 밑그림: `models/`(코드로 깎은 모양) → `node build.mjs --out ../../../output/art_hole_ai/bin` → `draft.py`. 찍는 각도는 `order.py`의 `VIEW`
3. `make.py <이름>…` : 밑그림을 로컬 AI가 다시 그리고(주문은 `order.py`) 그 그림을 3D로 만듦. 끊겨도 다시 돌리면 이어서 함
   - 밑그림을 보내는 주소는 하루 80개까지라 한 주소에 세 장씩 담음 (`app/claude_files.py`의 `MAX_BOXES`)
   - `--redraw`는 있는 그림을 새 주문으로 고쳐 그림. 밑그림의 잔잎처럼 없애야 할 것이 있으면 `generate_image`로 글만 주고 그리는 편이 나음 (나무)
   - 그림에 안 보이는 뒷면은 로컬 AI가 지어냄. 뒤가 지저분하면 `--again glb`로 다시 만들거나 밑그림 각도를 바꿈
4. `mend.py` : 3D 수정 도구(`repair_3d_model`, `tools/mesh_fix`)로 6만 면을 5천~1만 면으로. 대시보드의 '블렌더 맡기기'가 켜져 있어야 함. 전후 그림은 `fix/<이름>/look.jpg`. 블렌더가 있는 PC에서는 `--here --both 2`가 훨씬 빠름 (하나에 1분 안쪽, 대시보드에 대화가 쌓이지 않음)
   - 다듬은 뒤에: 바닥 밑으로 삐져나온 기둥은 `flat.py <이름>`, 색만 틀린 것은 `tint.py <이름>`. 다시 다듬으면 지워지니 또 돌림
   - 로컬 AI가 끝내 못 만드는 단순한 물건은 `node hand.mjs <이름,…>` → 블렌더로 `hand.py` (겉면 그림은 `hand/`)
   - 눈으로 보기: 네 방향 `look.py`, 전후 `compare.py`, 판별로 모두 `show.py`
5. `node points.mjs` → `turn.py` : 그림의 비스듬한 자세로 나온 모델을 밑그림 모델에 겹쳐 바로 세울 각도를 찾음 (`output/art_tool/venv`의 numpy·scipy). 어긋남이 .1을 넘으면 눈으로 볼 것
6. `node pack.mjs` : 게임 상자(`BOX`)에 맞추고 가벼운 모양 두 단계를 더해 `app/static/hole/m-<이름>.bin`으로. 읽는 쪽은 `app/static/hole-model.js` (짐작하는 식 `guess`·`near`·`side`·`open`이 두 파일에서 같아야 함)
7. `draft.py --icon ../../../app/static/hole` : 목표와 판 고르기에 쓰는 아이콘(`i-*.webp`)

바닥과 깔개 그림(`t-*.webp`)을 만들던 도구는 다른 PC의 `output/art_hole/`에 있음 (git에는 없음).

- 화면 글이나 그림·모양을 고치면 `hole/stamp.py`를 돌려 글꼴과 판 번호를 새로 적음 (그림·모양만이면 `--art`)
- 물건 크기나 배치(`hole-stages.js`)를 바꾸면 서버 `app/hole.py`의 `TOTAL`·`THINGS`도 고침 (`tests/e2e_hole.py stages`가 견줌)
