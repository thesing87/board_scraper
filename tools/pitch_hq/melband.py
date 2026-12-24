"""목소리 분리 kim (Kim Mel-Band Roformer) — 계산(추론)에 필요한 부분만. pitch_hq.py가 씀.

- 모델 파일: models/kim.ckpt (Hugging Face KimberleyJSN/melbandroformer, MIT, 913MB). setup.ps1이 받음
- 신경망 모양은 아래 두 곳의 MelBandRoformer를 옮긴 것 (층 이름을 그대로 둬서 모델 파일을 그대로 읽음). 학습·손실·쓰지 않는 갈래는 뺌
- 크기 값(CFG)은 모델에 딸린 설정 그대로 (config_vocals_mel_band_roformer_kj.yaml)

옮긴 코드의 저작권 표시 (둘 다 MIT License):
  BS-RoFormer (https://github.com/lucidrains/BS-RoFormer) — Copyright (c) 2023 Phil Wang
  Music-Source-Separation-Training (https://github.com/ZFTurbo/Music-Source-Separation-Training) — Copyright (c) 2024 Roman Solovyev (ZFTurbo)

  Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files
  (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge,
  publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so,
  subject to the following conditions:
  The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
  MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR
  ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH
  THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""
import contextlib

import librosa
import numpy as np
import torch
import torch.nn.functional as F
from torch import nn
from torch.nn.attention import SDPBackend, sdpa_kernel

SR = 44100
DIM, DEPTH, HEADS, DIM_HEAD, BANDS = 384, 6, 8, 64, 60
N_FFT, HOP = 2048, 441
CHUNK = 352800              # 한 번에 넣는 길이 (8초)
OVERLAP = 2                 # 조각을 1/OVERLAP씩 밀며 겹쳐 평균
FADE = CHUNK // 10          # 이음매를 부드럽게 하는 길이
# cuDNN이 가장 빠르고, 안 되면 차례로 다음 것
BACKENDS = [SDPBackend.CUDNN_ATTENTION, SDPBackend.FLASH_ATTENTION, SDPBackend.EFFICIENT_ATTENTION, SDPBackend.MATH]


class RMSNorm(nn.Module):
    def __init__(self, dim):
        super().__init__()
        self.scale = dim ** 0.5
        self.gamma = nn.Parameter(torch.ones(dim))

    def forward(self, x):
        return F.normalize(x, dim=-1) * self.scale * self.gamma


class Rotary(nn.Module):
    """자리(몇 번째인지)를 q·k를 돌려서 알려 줌"""

    def __init__(self, dim):
        super().__init__()
        self.freqs = nn.Parameter(1. / (10000 ** (torch.arange(0, dim, 2).float() / dim)), requires_grad=False)

    def forward(self, t):
        dev = t.device.type
        with torch.autocast(dev, enabled=False):
            a = torch.arange(t.shape[-2], device=t.device, dtype=torch.float32)[:, None] * self.freqs[None, :]
            cos, sin = a.cos().repeat_interleave(2, -1), a.sin().repeat_interleave(2, -1)
            x = t.float()
            half = torch.stack((-x[..., 1::2], x[..., ::2]), dim=-1).flatten(-2)
            return (x * cos + half * sin).type(t.dtype)


class Attention(nn.Module):
    def __init__(self, rotary):
        super().__init__()
        inner = HEADS * DIM_HEAD
        self.rotary_embed = rotary
        self.norm = RMSNorm(DIM)
        self.to_qkv = nn.Linear(DIM, inner * 3, bias=False)
        self.to_gates = nn.Linear(DIM, HEADS)
        self.to_out = nn.Sequential(nn.Linear(inner, DIM, bias=False))

    def forward(self, x):
        x = self.norm(x)
        b, n, _ = x.shape
        q, k, v = self.to_qkv(x).view(b, n, 3, HEADS, DIM_HEAD).permute(2, 0, 3, 1, 4)
        q, k = self.rotary_embed(q), self.rotary_embed(k)
        with sdpa_kernel(BACKENDS, set_priority=True) if x.is_cuda else contextlib.nullcontext():
            out = F.scaled_dot_product_attention(q, k, v)
        out = out * self.to_gates(x).permute(0, 2, 1)[..., None].sigmoid()
        return self.to_out(out.transpose(1, 2).reshape(b, n, -1))


class FeedForward(nn.Module):
    def __init__(self):
        super().__init__()
        # 빈 자리(Identity)는 원래 Dropout: 모델 파일의 층 번호를 맞추려고 둠
        self.net = nn.Sequential(RMSNorm(DIM), nn.Linear(DIM, DIM * 4), nn.GELU(), nn.Identity(), nn.Linear(DIM * 4, DIM))

    def forward(self, x):
        return self.net(x)


class Transformer(nn.Module):
    def __init__(self, rotary):
        super().__init__()
        self.layers = nn.ModuleList([nn.ModuleList([Attention(rotary), FeedForward()])])
        self.norm = RMSNorm(DIM)

    def forward(self, x):
        for attn, ff in self.layers:
            x = attn(x) + x
            x = ff(x) + x
        return self.norm(x)


class BandSplit(nn.Module):
    def __init__(self, sizes):
        super().__init__()
        self.sizes = sizes
        self.to_features = nn.ModuleList([nn.Sequential(RMSNorm(s), nn.Linear(s, DIM)) for s in sizes])

    def forward(self, x):
        return torch.stack([f(p) for p, f in zip(x.split(self.sizes, dim=-1), self.to_features)], dim=-2)


class MaskEstimator(nn.Module):
    def __init__(self, sizes):
        super().__init__()
        h = DIM * 4
        self.to_freqs = nn.ModuleList([nn.Sequential(nn.Sequential(nn.Linear(DIM, h), nn.Tanh(), nn.Linear(h, h), nn.Tanh(), nn.Linear(h, s * 2)),
                                                     nn.GLU(dim=-1)) for s in sizes])

    def forward(self, x):
        return torch.cat([f(p) for p, f in zip(x.unbind(dim=-2), self.to_freqs)], dim=-1)


class MelBandRoformer(nn.Module):
    """(묶음, 2, 소리 길이) → 목소리만 (묶음, 2, 소리 길이)"""

    def __init__(self):
        super().__init__()
        rt, rf = Rotary(DIM_HEAD), Rotary(DIM_HEAD)
        self.layers = nn.ModuleList([nn.ModuleList([Transformer(rt), Transformer(rf)]) for _ in range(DEPTH)])
        # 멜 간격으로 나눈 60묶음 (서로 겹침). 묶음마다 들어가는 주파수 번호
        mel = librosa.filters.mel(sr=SR, n_fft=N_FFT, n_mels=BANDS)
        mel[0, 0] = mel[-1, -1] = 1.
        on = torch.from_numpy(mel > 0)
        assert on.any(dim=0).all(), '어느 묶음에도 안 들어간 주파수가 있음'
        idx = torch.arange(on.shape[1]).expand(BANDS, -1)[on]
        self.register_buffer('idx', (idx[:, None] * 2 + torch.arange(2)).flatten(), persistent=False)             # 두 채널을 번갈아
        self.register_buffer('share', on.sum(0).repeat_interleave(2)[:, None], persistent=False)                  # 주파수마다 몇 묶음에 들었나
        sizes = tuple(4 * n for n in on.sum(1).tolist())                                                          # 채널 2 × 복소수 2
        self.band_split = BandSplit(sizes)
        self.mask_estimators = nn.ModuleList([MaskEstimator(sizes)])

    def forward(self, audio):
        b, ch, n = audio.shape
        win = torch.hann_window(N_FFT, device=audio.device)
        spec = torch.stft(audio.reshape(b * ch, n), N_FFT, HOP, N_FFT, window=win, return_complex=True)           # (묶음·채널, 주파수, 시간)
        f, t = spec.shape[1:]
        spec = spec.view(b, ch, f, t).transpose(1, 2).reshape(b, f * ch, t)
        x = torch.view_as_real(spec[:, self.idx])                                                                 # (묶음, 주파수들, 시간, 2)
        x = self.band_split(x.permute(0, 2, 1, 3).flatten(2))                                                     # (묶음, 시간, 60, DIM)
        for along_time, along_band in self.layers:
            x = along_time(x.transpose(1, 2).reshape(b * BANDS, t, DIM)).view(b, BANDS, t, DIM).transpose(1, 2)
            x = along_band(x.reshape(b * t, BANDS, DIM)).view(b, t, BANDS, DIM)
        m = self.mask_estimators[0](x)
        m = torch.view_as_complex(m.view(b, t, -1, 2).transpose(1, 2).float().contiguous())
        mask = torch.zeros_like(spec).scatter_add_(1, self.idx[None, :, None].expand(b, -1, t), m) / self.share   # 겹친 묶음은 평균
        out = (spec * mask).view(b, f, ch, t).transpose(1, 2).reshape(b * ch, f, t)
        out[:, 0] = 0.                                                                                            # 0Hz는 버림
        return torch.istft(out, N_FFT, HOP, N_FFT, window=win).view(b, ch, -1)


class Kim:
    def __init__(self, path, dev):
        self.dev = dev
        self.net = MelBandRoformer()
        self.net.load_state_dict(torch.load(path, map_location='cpu', weights_only=True), strict=True)
        self.net.eval().to(dev)

    def _run(self, part):
        x = torch.from_numpy(np.stack([part, part]))[None].to(self.dev)
        with torch.inference_mode(), torch.autocast(self.dev, dtype=torch.float16, enabled=self.dev == 'cuda'):
            y = self.net(x)
        y = y[0].float().mean(0).cpu().numpy()
        return np.pad(y, (0, max(0, CHUNK - len(y))))[:CHUNK]

    def vocals(self, x):
        """44.1kHz 한 채널 → 목소리만 (같은 길이). CHUNK씩 겹쳐 계산하고 이음매를 섞음"""
        x = np.asarray(x, dtype=np.float32)
        n0, step = len(x), CHUNK // OVERLAP
        border = CHUNK - step
        pad = n0 > 2 * border                       # 처음과 끝도 두 번씩 겹치게 거울처럼 늘림
        if pad:
            x = np.pad(x, border, mode='reflect')
        n = len(x)
        out, cnt = np.zeros(n, np.float32), np.zeros(n, np.float32)
        ramp = np.linspace(0, 1, FADE, dtype=np.float32)
        for i in range(0, n, step):
            p = x[i:i + CHUNK]
            m = len(p)
            if m < CHUNK:
                p = np.pad(p, (0, CHUNK - m), mode='reflect' if m > CHUNK // 2 + 1 else 'constant')
            w = np.ones(CHUNK, np.float32)
            if i > 0:
                w[:FADE] = ramp
            if i + CHUNK < n:
                w[-FADE:] = ramp[::-1]
            out[i:i + m] += (self._run(p) * w)[:m]
            cnt[i:i + m] += w[:m]
        out /= np.maximum(cnt, 1e-6)
        return out[border:border + n0] if pad else out
