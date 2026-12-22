"""노래 '음정 연습'에서 목표 음을 들려주는 피아노 소리 (karaoke-live.js의 pianoNote·playTone, app/static/piano/)
· 낼 수 있는 모든 음(솔2~도6)이 반음 하나 안의 녹음 파일로 이어지고, 그 파일이 있고 서버가 내줌 · 만든 사람 표시가 화면에 있음
· 노래 듣기의 기준음(piano/long/)도 같은 음마다 파일이 있고, 2초 뒤에도 들릴 만큼 울림 (ffmpeg가 있을 때만)
· 빠르기를 맞춘 소리의 실제 음 높이가 6센트 안 (ffmpeg가 있을 때만)
node가 없으면 건너뜀"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import json, re, shutil, subprocess
from concurrent.futures import ThreadPoolExecutor

node = shutil.which('node')
if not node:
    print('건너뜀: node 없음')
    sys.exit(0)
STATIC = os.path.join(ROOT, 'app', 'static')
LIVE = os.path.join(STATIC, 'karaoke-live.js')


def run(script, *args):
    p = subprocess.run([node, '-e', script, LIVE, *args], capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


info = run("""const K = require(process.argv[1]), notes = {};
for (let m = K.LO; m <= K.HI; m++) notes[m] = K.pianoNote(m);
console.log(JSON.stringify({ notes, sec: K.TONE_SEC, guard: K.TONE_GUARD }));""")
server = open(os.path.join(ROOT, 'app', 'web_server.py'), encoding='utf-8').read()
assert "f'/piano/{m}.mp3': (f'piano/{m}.mp3', 'audio/mpeg') for m in range(42, 85, 3)" in server
assert "f'/piano/long/{m}.mp3': (f'piano/long/{m}.mp3', 'audio/mpeg') for m in range(42, 85, 3)" in server
served = set(range(42, 85, 3))
assert len(info['notes']) == 42
for m, n in info['notes'].items():
    path = os.path.join(STATIC, 'piano', f"{n['key']}.mp3")
    assert abs(int(m) - n['key']) <= 1 and n['key'] in served and os.path.getsize(path) > 5000, (m, n)
    assert os.path.getsize(os.path.join(STATIC, 'piano', 'long', f"{n['key']}.mp3")) > 20000, m
    assert 0.93 < n['rate'] < 1.07, (m, n)
html = open(os.path.join(STATIC, 'karaoke.html'), encoding='utf-8').read()
assert re.search(r'id="pr-credit"[^>]*>[^<]*Salamander Grand Piano[^<]*Alexander Holm[^<]*CC&nbsp;BY&nbsp;3\.0', html)

ffmpeg = shutil.which('ffmpeg')
if not ffmpeg:
    print('ok (ffmpeg가 없어 음 높이는 안 잼)')
    sys.exit(0)
# 들리는 그대로(빠르기를 맞춘 소리) → 16kHz로 풀어 앱과 같은 계산(LivePitch)과, 더 정밀한 FFT로 잼
import array
for key in served:   # 기준음: 처음 0.3초보다 2초 뒤 0.3초가 6~14dB 작음 (너무 빨리 작아지지도, 전자음처럼 그대로이지도 않게)
    x = array.array('f', subprocess.run([ffmpeg, '-v', 'error', '-i', os.path.join(STATIC, 'piano', 'long', f'{key}.mp3'),
                                         '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True, check=True).stdout)
    power = lambda t: sum(v * v for v in x[int(t * 16000):int((t + .3) * 16000)])
    ratio = power(0) / power(2)
    assert len(x) > 5.8 * 16000 and 10 ** .6 < ratio < 10 ** 1.4, (key, len(x), ratio)
MEASURE = ("""const K = require(process.argv[1]), cp = require('child_process'), path = require('path');
const out = {}, dir = process.argv[3];
for (let m = K.LO; m <= K.HI; m++) {
    const { key, rate } = K.pianoNote(m);
    const w = cp.execFileSync(process.argv[2], ['-v', 'error', '-i', path.join(dir, key + '.mp3'),
        '-af', `aresample=44100,asetrate=${44100 * rate},aresample=16000`, '-ac', '1', '-f', 'f32le', '-'], { maxBuffer: 1e9 });
    const x = new Float32Array(w.buffer.slice(w.byteOffset, w.byteOffset + w.length));
    // 기본음과 2배음 자리 ±40센트에서 가장 센 곳을 0.5센트 단위로 (배음은 조금 높으므로 둘을 세기로 어울림)
    const a = 2400, len = 24000, f0 = 440 * Math.pow(2, (m - 69) / 12);
    let sum = 0, tot = 0;
    for (const k of [1, 2]) {
        let bc = 0, bp = 0;
        for (let c = -40; c <= 40; c += 0.5) {
            const s = 2 * Math.PI * k * f0 * Math.pow(2, c / 1200) / 16000;
            let re = 0, im = 0;
            for (let i = 0; i < len; i += 1) { const v = x[a + i] * (0.5 - 0.5 * Math.cos(2 * Math.PI * i / len)); re += v * Math.cos(s * i); im += v * Math.sin(s * i); }
            const p = Math.hypot(re, im); if (p > bp) { bp = p; bc = c; }
        }
        sum += bc * bp / Math.sqrt(k); tot += bp / Math.sqrt(k);
    }
    out[m] = sum / tot;
}
console.log(JSON.stringify(out));""")
with ThreadPoolExecutor(2) as pool:
    for name, got in zip(('음정 연습', '기준음'), pool.map(lambda d: run(MEASURE, ffmpeg, d), (os.path.join(STATIC, 'piano'), os.path.join(STATIC, 'piano', 'long')))):
        worst = max(got.items(), key=lambda kv: abs(kv[1]))
        assert abs(worst[1]) <= 6, (name, worst, got)
        print('ok', name, len(got), '음, 가장 벗어난 음', worst)
