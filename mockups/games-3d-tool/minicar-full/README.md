# 정식 '거실 그랑프리'를 만든 도구 (2026-12-24)

시안에서 쓴 것(윗 폴더)에 더해, 정식 게임의 차 넷·소품·소리·그림을 만든 차례. 사본이라 깃에 없는 `output/art_minicar`(소리는 `output/art_sound`)에 두고 돌림. `.venv`는 브라우저와 서버, `output/art_tool/venv`는 그림(PIL)

1. `ai.py pics order4.py`: 새 차, 소품, 깔개, 카드 그림을 로컬 AI로 여러 장 → 고른 것만 `ai.py models`로 3D
2. `webs2.py r_이름…`(`.venv`, Blender): 바로 세우고 면을 줄이고 색을 다시 구움. 빨래 바구니는 3D로 뽑으면 짜임이 우툴두툴해서 쓰지 않음 (3-1)
3. `pack4.py [이름… flat title card]`(`art_tool`): `app/static/minicar/`에 모양 `m-*.json`, 색 `*.webp`, 깔개·판자, 제목 글꼴, 목록 카드와 아이콘. 앞이 +z가 되게 돌리는 각도는 `yaw.json`
   - 3-1. `basket5.py`: 빨래 바구니만 단순한 모양(둥근 통 + 테두리 + 수건 두 장)에 원래 그림을 펴서 입힘. 576KB → 141KB. 그림을 바꾼 것은 `minicar-view.js`의 `NEW`에서 번호를 올림
4. `side4.py`: 차의 옆모습과 앞모습에 0.1칸 눈금 → 바퀴집 가운데를 읽어 `wheel.json`에 → `side4.py w`로 끼운 모습 확인. `look4.py 이름…`은 앞·옆·위·비스듬히
5. `icons4.py`: 차고와 순위에 쓰는 차 그림 `i-*.webp`를 게임의 모델로 찍음 (3과 4가 끝난 뒤)
6. `sound.py`(음악은 ACE Music, 효과음은 Stable Audio) → `mix.py car 이름…`: 둘 가운데 파형이 나은 것을 골라 이음매 없이 다듬음
7. 보기: `map.py`(길을 위에서, 가구와의 여유·굽이), `s2.py 길번호`(제 빠르기로 달리는 모습), `s3.py`(덮는 화면과 가로·PC), `fps.py 길번호 늦추는배수`, `hitch.py 길번호`(한 장이 오래 걸린 순간). 틀은 `g.py`

- 난이도는 `tests/sim_minicar.py`: 서툰·초보·보통·잘하는 사람을 흉내 낸 자동 운전. 초보는 대체로 동, 보통은 은, 잘하면 금이 되게 메달 시간을 맞춤
- PC 화면이 잠겨 있으면 윈도우가 헤드리스 크롬의 화면 넘김을 1초에 4장으로 늦춤(그래픽카드 사용률 2%). `--disable-direct-composition`을 주면 제 속도
- 달리다가 처음 보이는 물건에서 0.2~0.4초 멈칫하던 것은 방을 꾸민 뒤 모두 한 번 그려 두어(`VIEW.warm`) 없앰
- 3D 모델과 '단순한 모양 + 2D 그림' 견주기: `cmp.py`(표본 열두 개, 겉모양과 색 차이) → `sheet5.py`. 결과 그림은 `mockups/games-3d-compare/`. 잠수함·차·인형·물고기는 3D가 낫고, 둥근 통에 무늬가 촘촘한 것은 2D 그림이 나음
