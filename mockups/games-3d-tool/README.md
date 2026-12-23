# 3D 게임 시안 그림 도구 (2026-12-24)

'심해 잠수정'(`mockups/games-submarine`)과 '거실 그랑프리'(`mockups/games-minicar`)의 모양과 그림을 이 PC의 로컬 AI로 만든 차례. AI가 그린 원본과 모델은 깃에 없는 `output/art_submarine`, `output/art_minicar`에 있고, 여기 있는 것은 사본이라 그 폴더에 두고 돌림.

1. `ai.py pics <주문서>`: 그림 (ComfyUI가 켜져 있어야 함). 주문서는 `submarine_order1.py`, `submarine_order2.py`, `minicar_order1.py`~`minicar_order3.py`
2. `quick.py <일 폴더> 이름… [--full]`: 그림을 3D로. 작은 물건은 512 단계까지만, 배·차처럼 크게 보이는 것만 `--full`. 줄에 두 개씩만 넣어 다른 작업이 끼어들 수 있음
3. `submarine_webs.py`, `minicar_webs.py` (`web.py`·`wrap_ball.py`, Blender): 나오는 대로 바로 세우고 면을 줄이고 색을 다시 구움 → `web/`
4. `submarine_pack.py <나올 폴더> [r s t]`, `minicar_pack.py`: 모양은 `m_<그림체>.json`, 색은 `<그림체>/*.webp`로 묶음. 손으로 바로잡은 각도는 `yaw.json`, 바퀴 자리는 `wheel.json`
5. `minicar_prep.py`: 앱의 3D 인테리어 코드와 거실용 그림·모델을 시안 폴더로 복사
6. `serve.py 8497`로 띄우고 `t2.py`·`c2.py`(저절로 하는 시험: 난이도), `t4.py`·`c3.py`(장면 찍기), `t5.py`(휴대폰 흉내 속도), `poster.py`(고르는 화면의 사진)

- 울퉁불퉁한 바위는 면을 줄이면 산산이 갈라짐 → 공을 겉에 씌워(`wrap_ball.py`) 빈틈없이 만들고, 색을 굽는 거리(`cage`)를 9로 늘림
- 차 그림은 "창문이 검은 유리로 막힘, 바퀴 없음"으로 그려야 3D가 깨끗함. 창문이 뚫리면 안쪽까지 만들다 뭉개짐
- 바퀴는 따로 원통으로 만들어 돌아가고 꺾이게 함
- 해파리는 3D로 만들면 촉수가 뭉개져서, AI 그림을 늘 카메라를 보는 비치는 판으로 세움
- 황금 가면은 면을 4500개까지 남겨야 틈이 안 생김. 바위기둥 굵기는 그림체마다 다르게 맞춤(`submarine_pack.py`의 `r/s/t_spire`)
- 차 아이콘은 `icons.py <day|toy>`(브라우저로 찍기) → `icons2.py <r|s>`(배경 오리기) 순서. 앞의 것은 `.venv`, 뒤의 것은 `output/art_tool/venv`로 돌림
- 바퀴 자리는 `web/<차>_0.png`(옆모습)에서 림 가운데를 읽어 `wheel.json`에 적고 `c7.py`로 확인. `f`·`b`는 차 길이에 대한 앞뒤 자리, `r`은 반지름, `x`는 바깥쪽, `up`은 차를 얼마나 띄울지
- `t6.py`(잠수정), `c8.py`(미니카)는 처음 하는 사람처럼 손가락만으로 한 판을 끝까지 해 봄. `cand.py`는 고르는 화면 사진 후보 찍기
- 각도 파일은 이름을 나눠 둠: 돌릴 때는 `submarine_yaw.json`, `minicar_yaw.json`을 각 폴더에 `yaw.json`으로 둠. `submarine_`, `minicar_`가 붙은 다른 파일도 마찬가지로 앞말을 떼고 씀
