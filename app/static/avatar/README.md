# 인테리어 아바타 파일

- 캐릭터 12명: 이 PC의 로컬 AI로 만든 애니메이션 영화풍 (2026-12-24, 그전에는 RG Poly Cartoon City 만화 캐릭터 16명)
  - 그림 FLUX.2 klein → 3D 몸 Pixal3D → 면 줄이기·색 굽기(Blender) → 뼈대 SkinTokens. 손가락 뼈가 빠진 캐릭터만 Blender로 넣은 뼈대
  - 색: 로컬 AI(UltraTex)가 3D 몸을 여섯 방향에서 보고 새로 그린 2D 그림을 온몸에 입힘 (온몸 한 번 + 머리만 크게 한 번). 안 보인 자리 메우기·살색 맞추기·머리카락 자리는 코드로
  - 만드는 도구는 저장소 밖 `output/art_avatar/` (몸·뼈대: make.py · face2.py · export.py, 색: over.py → wear.py → hair.py --over → dress_app.py)
  - 멜빵바지는 뒷머리 모양도 다시 빚음: 3D로 만들 때 나온 철사 같은 고리가 면을 줄이며 부서져 뾰족했던 것을 도톰한 컬로 메움 (`output/art_avatar/shape/`: sdf → cast → prep → low → carry, 색을 다시 입힌 뒤 dress_shape.py)
  - 나머지 열한 명은 머리만 새로 다듬은 것: 머리카락의 갈라지고 뾰족한 곳을 메워 다시 줄인 머리를 지금 옷·손 위에 이어 붙임. 이은 곳은 옷깃 안쪽 목에 숨김 (`output/art_avatar/graft/`: one.sh = cut → join → pack → build, 그다음 dress_shape.py). 목·옷깃·머리끝에 남은 흠은 `graft/fixes.py`(색·요철)와 `graft/cloth.py`(찢긴 옷에 새 천)가 `graft/plan.json`의 사람별 값으로 고침. 잠옷을 바꾸면 `minicar-view.js`의 `?v=`도 올림
- 캐릭터마다: `<이름>.glb`(몸·뼈대, 키가 1) · `_c.webp`(색) · `_n.webp`(요철) · `_h.webp`(머리카락 자리, 머리색을 고른 때만 받음) · `_t.webp`(고르는 칸의 얼굴 그림)
- `moves.glb`: 모든 캐릭터가 같이 쓰는 동작 (Idle_A·Idle_B·Walk_A·Runing_A·LookingAround·Jump_B_Full·FightM_Pose·Death_A). 엉덩이 자리는 '엉덩이 높이 = 1'로 적혀 있어 화면이 캐릭터에 맞춰 곱함
  - 두리번·기지개·점프·포즈·쓰러지기는 RG Poly **Cartoon City Massive Pack – Characters** 무료판(CC0, https://rg-poly.itch.io/cartoon-city-massive-pack-characters)의 동작을 새 뼈대로 옮긴 것
- 이름을 더하거나 바꾸면 `interior-avatar.js`의 `WHO`와 `interior_live.py`의 `CHARS`를 같이 고침 (저장된 옛 이름은 `OLD_CHARS`가 이어 줌)
- `<이름>_run.glb`: 그 캐릭터의 뛰기(Runing_A)와 걷기(Walk_A). 발이 바닥을 딛는 자리를 먼저 정하고 다리를 길이에 맞춰 풀어, 디딘 발이 미끄러지거나 뜨지 않음 (`moves.glb`의 Runing_A·Walk_A는 쓰지 않음). 저장소 밖 `output/art_avatar/run/export_run.py`가 만들고, 바꾸면 `interior-avatar.js`의 `RUN_V`와 `minicar-view.js`의 `pajama_run.glb?v=`를 같이 올림. 몸의 뼈대(다리 길이)를 바꾸면 다시 만듦
- 파일을 바꾸면 `interior-avatar.js`의 `V`를 올려 브라우저가 새로 받게 함 (오래 보관하도록 보냄)
