# 인테리어 아바타 파일

- 캐릭터 12명: 이 PC의 로컬 AI로 만든 애니메이션 영화풍 (2026-12-24, 그전에는 RG Poly Cartoon City 만화 캐릭터 16명)
  - 그림 FLUX.2 klein → 3D 몸 Pixal3D → 면 줄이기·색 굽기(Blender) → 뼈대 SkinTokens. 손가락 뼈가 빠진 캐릭터만 Blender로 넣은 뼈대
  - 만드는 도구는 저장소 밖 `output/art_avatar/` (make.py · face2.py · hair.py · export.py)
- 캐릭터마다: `<이름>.glb`(몸·뼈대, 키가 1) · `_c.webp`(색) · `_n.webp`(요철) · `_h.webp`(머리카락 자리, 머리색을 고른 때만 받음) · `_t.webp`(고르는 칸의 얼굴 그림)
- `moves.glb`: 모든 캐릭터가 같이 쓰는 동작 (Idle_A·Idle_B·Walk_A·Runing_A·LookingAround·Jump_B_Full·FightM_Pose·Death_A). 엉덩이 자리는 '엉덩이 높이 = 1'로 적혀 있어 화면이 캐릭터에 맞춰 곱함
  - 두리번·기지개·점프·포즈·쓰러지기는 RG Poly **Cartoon City Massive Pack – Characters** 무료판(CC0, https://rg-poly.itch.io/cartoon-city-massive-pack-characters)의 동작을 새 뼈대로 옮긴 것
- 이름을 더하거나 바꾸면 `interior-avatar.js`의 `WHO`와 `interior_live.py`의 `CHARS`를 같이 고침 (저장된 옛 이름은 `OLD_CHARS`가 이어 줌)
- 파일을 바꾸면 `interior-avatar.js`의 `V`를 올려 브라우저가 새로 받게 함 (오래 보관하도록 보냄)
