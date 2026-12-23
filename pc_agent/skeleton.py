r"""뼈대 만들기: agent.py가 부품을 나눠 만들 때 SkinTokens의 파이썬으로 실행 (LocalAI\skintokens\.venv\Scripts\python.exe skeleton.py <겉면.npz> <저장할 뼈대.npz>)

겉면(vertices, faces)을 읽어 관절(joints)·이어진 순서(parents)·점마다의 무게(skin)를 저장함. 1분쯤 걸리고 그래픽 메모리를 4GB쯤 씀.
같은 몸이라도 손가락 뼈가 빠질 때가 있어서, 양손에 손가락이 없으면 뼈대의 종류를 바꿔 다시 만들고 가장 나은 것을 씀 (TRIES).
SkinTokens의 공식 demo.py와 같은 순서와 설정이지만 다른 점 셋: 네트워크 포트를 열지 않음(공식은 0.0.0.0에 엶),
flash-attn 대신 PyTorch의 같은 계산(Windows용이 없음), 모델 파일은 안의 코드를 실행하지 않고 값만 읽음."""
import os
import sys
import time
import types

MESH, OUT = map(os.path.abspath, sys.argv[1:3])
# (종류, 무작위 값). articulation이 군더더기 뼈가 가장 적고, 모델이 모르는 이름(any)은 '종류를 정하지 않음'이라 손가락을 더 잘 찾음
TRIES = ('articulation', 1), ('any', 1), ('any', 2), ('vroid', 1)
LAST_START = 130               # 초. 이보다 늦으면 다시 만들지 않음 (agent.py의 SKELETON_TIMEOUT 안에 끝나게)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bones import finger_count, good, grade
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(sys.executable))))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
os.environ['HF_HUB_OFFLINE'] = os.environ['TRANSFORMERS_OFFLINE'] = '1'

import numpy as np
import torch
import torch.nn.functional as F


def attention(q, k, v):                                     # (묶음, 길이, 머리, 폭) → flash_attn_func과 같은 모양
    return F.scaled_dot_product_attention(*(t.transpose(1, 2) for t in (q, k, v))).transpose(1, 2), None


stand_in = types.ModuleType('flash_attn_interface')
stand_in.flash_attn_func = attention
sys.modules['flash_attn_interface'] = stand_in
read = torch.load
torch.load = lambda *a, **k: read(*a, **{**k, 'weights_only': True})
from transformers import AutoModelForCausalLM
make = AutoModelForCausalLM.from_config
AutoModelForCausalLM.from_config = lambda config, attn_implementation=None, **k: make(config, attn_implementation='sdpa', **k)

from src.data.transform import Transform
from src.model.spec import ModelInput
from src.model.tokenrig import TokenRig
from src.rig_package.info.asset import Asset

started = time.time()
model = TokenRig.load_from_system_checkpoint('experiments/articulation_xl_quantization_256_token_4/grpo_1400.ckpt').to('cuda').eval()
transform = Transform.parse(**model.transform_config['predict_transform'])
print(f'skeleton {time.time() - started:.0f}s model loaded', flush=True)
data = np.load(MESH)


def attempt(kind, seed):
    """뼈대 하나를 만들어 (관절, 이어진 순서, 점마다의 무게)로 돌려줌"""
    torch.manual_seed(seed)
    np.random.seed(seed)
    asset = Asset(vertices=data['vertices'].astype('f4'), faces=data['faces'].astype('i4'), cls=kind, path=MESH)
    transform.apply(asset=asset)
    item = ModelInput(asset=asset, tokens=None)
    ready = model.process_fn([item])[0]
    batch = dict(vertices=ready['vertices'][None].cuda(), normals=ready['normals'][None].cuda(), cls=[ready['non']['cls']], model_input=[item],
                 generate_kwargs=dict(max_length=2048, top_k=5, top_p=0.95, temperature=1.0, repetition_penalty=2.0, num_return_sequences=1, num_beams=10, do_sample=True))
    with torch.no_grad():
        got = model.predict_step(batch, make_asset=True)['results'][0]
    a = got.asset
    # 모델이 쓴 크기(-1~1)에서 원래 크기로 되돌림
    scale = np.ptp(data['vertices'], 0).max() / np.ptp(a.vertices, 0).max()
    shift = data['vertices'].mean(0) - a.vertices.mean(0) * scale
    return a.joints * scale + shift, np.array(got.detokenize_output.parents), a.skin.astype('f4')


best, best_grade = None, None
for kind, seed in TRIES:
    if best and time.time() - started > LAST_START:
        break
    try:
        made = attempt(kind, seed)
    except (RuntimeError, AssertionError, ValueError, IndexError, KeyError) as e:      # 말이 안 되는 뼈대가 나오면 다시
        print(f'skeleton {time.time() - started:.0f}s {kind} {seed} failed: {type(e).__name__} {e}'[:300], flush=True)
        continue
    now = grade(*made[:2])
    print(f'skeleton {time.time() - started:.0f}s {kind} {seed}: {len(made[1])} bones, fingers {finger_count(*made[:2])}', flush=True)
    if best is None or now > best_grade:
        best, best_grade = made, now
        np.savez_compressed(OUT + '.part.npz', joints=made[0], parents=made[1], skin=made[2])
        os.replace(OUT + '.part.npz', OUT)              # 다시 만들다가 시간이 다 되어도 이것은 남음
    if good(now):
        break
if best is None:
    raise SystemExit('no skeleton')
print(f'skeleton {time.time() - started:.0f}s done: {len(best[1])} bones', flush=True)
