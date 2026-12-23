r"""뼈대 만들기: agent.py가 부품을 나눠 만들 때 SkinTokens의 파이썬으로 실행 (LocalAI\skintokens\.venv\Scripts\python.exe skeleton.py <겉면.npz> <저장할 뼈대.npz> [무작위 값])

겉면(vertices, faces)을 읽어 관절(joints)·이어진 순서(parents)·점마다의 무게(skin)를 저장함. 30초쯤 걸리고 그래픽 메모리를 4GB쯤 씀.
SkinTokens의 공식 demo.py와 같은 순서와 설정이지만 다른 점 셋: 네트워크 포트를 열지 않음(공식은 0.0.0.0에 엶),
flash-attn 대신 PyTorch의 같은 계산(Windows용이 없음), 모델 파일은 안의 코드를 실행하지 않고 값만 읽음."""
import os
import sys
import time
import types

MESH, OUT = map(os.path.abspath, sys.argv[1:3])
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 1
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
torch.manual_seed(SEED)
np.random.seed(SEED)
asset = Asset(vertices=data['vertices'].astype('f4'), faces=data['faces'].astype('i4'), cls='articulation', path=MESH)
transform.apply(asset=asset)
item = ModelInput(asset=asset, tokens=None)
ready = model.process_fn([item])[0]
batch = dict(vertices=ready['vertices'][None].cuda(), normals=ready['normals'][None].cuda(), cls=[ready['non']['cls']], model_input=[item],
             generate_kwargs=dict(max_length=2048, top_k=5, top_p=0.95, temperature=1.0, repetition_penalty=2.0, num_return_sequences=1, num_beams=10, do_sample=True))
with torch.no_grad():
    got = model.predict_step(batch, make_asset=True)['results'][0]
a, d = got.asset, got.detokenize_output
# 모델이 쓴 크기(-1~1)에서 원래 크기로 되돌림
scale = np.ptp(data['vertices'], 0).max() / np.ptp(a.vertices, 0).max()
shift = data['vertices'].mean(0) - a.vertices.mean(0) * scale
np.savez_compressed(OUT, joints=a.joints * scale + shift, parents=np.array(d.parents), skin=a.skin.astype('f4'))
print(f'skeleton {time.time() - started:.0f}s done: {a.J} bones', flush=True)
