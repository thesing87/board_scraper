# 심해 잠수정 정식판의 그림·모델·소리 만드는 도구

`output/art_submarine`, `output/art_sound`에서 돌리던 것의 사본. 그림·모델·소리 원본은 output에만 있고, 게임이 쓰는 것은 `app/static/submarine`에 있음.

1. `order3.py`, `order4.py` — 그림 주문 (ComfyUI, FLUX.2 klein). 두세 장 뽑아 고른 것이 `pic/`
2. `quick.py` — 그림 → 3D 모델 (Pixal3D), `glb/`
3. `web1.py 이름…` — 블렌더로 바로 세우고 면을 줄이고 색을 다시 구움 (`web.py`, 하나에 15초). 종잇장처럼 얇은 것은 `voxel`(두께를 준 뒤 다시 짬), 갈라지는 바위는 `wrap_ball.py`
4. `sym.py 이름 앞x,앞z flat|up` — 기울어진 것을 좌우 대칭면으로 바로 세움. 결과는 `yaw.json`
5. `pack3.py [이름…]` — 게임용으로 묶기. 특별한 이름: ground icons plants title card
6. `balls.py 이름 칸 반지름` — 모델 겉에서 부딪히는 공을 잼 (신전)
7. `sound.py` → `mix.py sub` — 음악(ACE Music)과 효과음(Stable Audio 3)을 두 벌 뽑아 재서 고르고 다듬음
8. 눈으로 보기: `models.py`(늘어놓기), `big.py`(크게), `scenes.py 바다번호`, `pages.py`
