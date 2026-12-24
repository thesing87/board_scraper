# 인테리어 그림 도구 (2026-12-24)

3D 인테리어의 재질·가구 모델·나무·넣기 칸 카드 그림을 이 PC의 로컬 AI로 만든 차례. 의자·변기·화장대·서랍장은 Blender로 직접 만듦(아래 '블렌더 가구'). AI가 그린 원본과 모델은 깃에 없는 `output/art_interior`에 있고, 여기 있는 것은 사본이라 그 폴더에 두고 돌림.

1. `order1.py`~`order6.py`: 그릴 것과 설명(주문서). `ai.py pics <주문서>`로 그림, `ai.py models <이름…>`으로 그 그림을 3D로 (ComfyUI가 켜져 있어야 함)
2. `webs.sh <일 폴더> 이름:면수…` (`web.py`, Blender): 3D를 바로 세우고 면을 줄이고 그늘을 구움 → `web/`
3. `finish.py <나올 폴더> [이름…]`: 고른 색을 입힐 곳(가림막)을 찾고 그림을 따로 빼 앱에 담음. 어떤 것이 어느 가구인지는 `FINAL`, 색을 입힐 곳의 본디 색은 `TINT`
4. `tex.py`(나무·천·벽지·돌·바닥·타일·잔디·러그·책·등나무), `leaf.py`(잎·솔가지), `pano.py`(먼 풍경), `front.py`(세탁기·건조기·스탠드 에어컨 앞면) → `tex/`, `lay.py <나올 폴더>`로 앱에 담음
5. `thumbs.py <서버 주소> <쿠키> <나올 폴더> 200 [종류…]`: 앱의 모양 코드 그대로 가구를 하나씩 찍어 넣기 칸 카드 `t_<종류>.webp`로. **가구 모양을 고치면 이것도 다시 돌림**

나올 폴더는 `app/static/interior/`. 파일을 바꾸면 `interior-art.js`의 `V`를 올림(브라우저가 30일 보관).

- 통짜 가구 가운데 소파·침대·화분·옷은 AI 모델, 의자·변기·화장대는 Blender 모델. 칸이 치수대로 나뉘거나 반듯해야 하는 것(장·선반·욕조·세면대·가전)은 모델이 비뚤거나 울퉁불퉁해서 `interior-furniture.js`에서 짜고 AI 재질·앞면 그림을 입힘
- 그림을 모델(GLB) 안에 넣으면 사이트의 보안 규칙에 막혀 안 보임 → webp로 따로
- 나무는 통짜 3D가 부서져서 잎 그림을 여러 장 겹친 카드로 (`foliage`)

## 블렌더 가구 (`blender/`)

Blender 5.3 파이썬으로 모양·재질을 짜고 색·묶음(고른 색 자리·거칠기·금속)·요철·그늘을 구움. `output/art_interior/blend`에 두고 돌림.

1. `run.sh <일 폴더> hard:chair hard:wc hard:vanity`: 동시에 빚고 구움 (`DRAFT=1`을 앞에 붙이면 초벌). `kit.py`는 함께 쓰는 모양·재질·굽기, `soft.py`는 비교만 하고 앱에는 안 넣은 소파·침대
2. `fin.py <일 폴더> <나올 폴더> chair wc vanity`: webp·glb로 줄이고 `models.json`의 기준색을 고침
3. 서랍장은 `blender -b --factory-startup -P parts.py -- <나올 폴더>/dresser.glb`: 앞판·손잡이·다리·발굽 네 조각. 치수대로 서랍 수를 나누는 것은 `interior-furniture.js`의 `dresser` (통짜로 하면 크기를 키울 때 서랍이 늘어나 보임). 틈새 그늘은 꼭짓점 색으로 구워 두어 어떤 색·나뭇결에도 어울림
4. `pair.py <나올 폴더> 이름=<앱 static 폴더의 위> … -- 가구…`: 같은 빛·각도로 찍어 견줌. 끝나면 위의 `thumbs.py`로 카드 그림도 다시

## 집 밖 동네 (`tex_town.py`)

걸어 보기에서 나가는 동네(`app/static/interior-town.js`)의 지붕·외벽·보도블록·아스팔트와 문·창 묶음(`fronts`).

1. 지붕·외벽·보도블록·아스팔트·문·창 그림을 뽑아 한 폴더에 둠 (이름은 `tex_town.py` 위쪽에)
2. `python tex_town.py <그림 폴더> <나올 폴더>`: 이어 붙는 재질과 요철(`_n`), 문·창 묶음을 webp로. 나온 것을 `app/static/interior/`에 넣음 (아스팔트는 512px면 넉넉함)
