"""노래 '음정 연습'의 방 소음 문턱 (karaoke-live.js의 LivePitch({gate: true}) · 앱의 LivePitch(true), 1.68부터):
가짜 소리를 웹(node)과 앱(자바) 계산에 똑같이 넣어
· 멀리서 나는 말소리(TV)만 있으면 → 문턱 없을 땐 음으로 읽지만 문턱이 있으면 안 읽음
· 그 위에서 가까이 부르면 → 바로 읽음 · 조용한 방의 작은 목소리도 읽음 · 처음부터 부르고 있었어도 숨 한 번 쉰 뒤엔 읽음
· 말소리 위에서 12초 끄는 음(비브라토)도 안 끊김 · 도중에 켠 TV 말소리는 몇 초 뒤엔 안 읽음
· 2~3kHz가 센 목소리(기본음·홀수 배음 약함)의 라2·도3·미3·솔3을 한 옥타브 위로 안 읽음 (1.69부터 아래 음 확인)
· 음이 바뀌는 순간 두 음이 겹친 칸(라3+미4는 라2의 배음처럼 보임)을 한 옥타브 아래로 안 읽음
· 웹과 앱의 계산 결과가 같음 (문턱 있을 때·없을 때)
node나 javac가 없으면 그쪽은 건너뜀 (둘 다 없으면 실패)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import json, shutil, subprocess, tempfile
import numpy as np

RATE, HOP, N = 16000, 800, 2048
FORM = np.array([1, 0.8, 0.9, 0.5, 0.6, 0.35, 0.2, 0.25, 0.15, 0.1, 0.08, 0.05])   # 목소리처럼 배음이 들쭉날쭉
rng = np.random.default_rng(5)


def harmonic(midi, amp):
    """midi: 표본마다의 음(MIDI) → 배음 있는 소리"""
    ph = np.cumsum(2 * np.pi * 440 * 2 ** ((midi - 69) / 12) / RATE)
    return amp / 3 * sum(a * np.sin((h + 1) * ph) for h, a in enumerate(FORM))


def t(sec):
    return np.arange(int(RATE * sec)) / RATE


def speech(sec, amp, t0=0.0):
    """멀리서 나는 말소리: 음이 계속 미끄러지고 0.25초마다 음절처럼 커졌다 작아짐"""
    tt = t(sec) + t0
    midi = 55 + 3 * np.sin(2 * np.pi * 1.3 * tt) + 2 * np.sin(2 * np.pi * 3.1 * tt)
    env = np.abs(np.sin(np.pi * (tt % 0.25) / 0.25)) ** 0.5
    return harmonic(midi, amp) * env


def voice(sec, m, amp, vib=0.0):
    tt = t(sec)
    edge = np.minimum(1, np.minimum(np.arange(len(tt)) / 400, (len(tt) - np.arange(len(tt))) / 400))
    return harmonic(m + vib * np.sin(2 * np.pi * 5.5 * tt), amp) * edge


def noise(sec, amp):
    return rng.uniform(-amp, amp, int(RATE * sec))


def bright(m, sec, seed=0):
    """2~3kHz가 센 목소리 (휴대폰 마이크·노래 소리: 기본음·홀수 배음이 약하고 저음 손실, 비브라토 ±0.3반음)"""
    r = np.random.default_rng(seed)
    tt = t(sec)
    f0 = 440 * 2 ** ((m - 69) / 12)
    ph = np.cumsum(2 * np.pi * f0 * 2 ** (0.3 * np.sin(2 * np.pi * 5.5 * tt) / 12) / RATE)
    out = 0
    for h in range(1, int(7800 / f0)):
        f = h * f0
        a = (f / 500) ** -0.8 if f > 500 else 1.0
        a *= (1 + 6 * np.exp(-((f - 2800) / 900) ** 2)) * (f / 200) ** 2 / np.sqrt(1 + (f / 200) ** 4)
        a *= .3 if h == 1 else .25 if h % 2 else 1
        out = out + a * np.sin(h * ph + r.uniform(0, 6))
    return .05 * out / np.sqrt(np.mean(out ** 2))


def overlap(notes, sec=2.0, over=0.3, amp=0.04):
    """음마다 sec초, 앞뒤 음과 over초씩 겹쳐 이어 부름 (겹치는 동안 한쪽은 작아지고 한쪽은 커짐)"""
    n, o = int(RATE * sec), int(RATE * over)
    out = np.zeros(n * len(notes) - o * (len(notes) - 1))
    fade = np.minimum(1, np.minimum(np.arange(n) / o, (n - np.arange(n)) / o))
    for k, m in enumerate(notes):
        out[k * (n - o):k * (n - o) + n] += voice(sec, m, amp) * fade
    return out


def cat(*parts):
    return np.concatenate(parts).astype(np.float32)


CASES = {
    # 0~6초 말소리(TV)만
    'tv': cat(speech(6, 0.02) + noise(6, 0.001)),
    # 2초 TV → 4초 가까이서 라3 (TV는 그대로)
    'voice_over_tv': cat(speech(2, 0.02) + noise(2, 0.001), voice(4, 57, 0.15) + speech(4, 0.02, 2) + noise(4, 0.001)),
    # 조용한 방: 1초 조용 → 3초 작은 목소리 도4
    'quiet_soft': cat(noise(1, 0.0005), voice(3, 60, 0.02) + noise(3, 0.0005)),
    # 처음부터 부름: 2초 라3 → 0.4초 숨 → 2초 시3 (작은 목소리)
    'sing_from_start': cat(voice(2, 57, 0.03) + noise(2, 0.0005), noise(0.4, 0.0005), voice(2, 59, 0.03) + noise(2, 0.0005)),
    # 말소리 위에서 12초 끄는 레4 (비브라토 ±0.5반음)
    'long_vibrato': cat(speech(1, 0.015) + noise(1, 0.002), voice(12, 62, 0.05, 0.5) + speech(12, 0.015, 1) + noise(12, 0.002)),
    # 조용하다가 2초에 TV 말소리가 켜짐
    'tv_turns_on': cat(noise(2, 0.0005), speech(14, 0.02) + noise(14, 0.0005)),
    # 2~3kHz가 센 목소리: 1초 조용 → 라2 · 도3 · 미3 · 솔3 2초씩 (사이 0.4초 숨)
    # 음이 바뀌는 순간 두 음이 0.3초 겹침 (울림·이어 부르기): 1초 조용 → 라3 · 미4 · 라3 · 레4 2초씩
    'overlap': cat(noise(1, 0.0005), overlap((57, 64, 57, 62)) + noise(7.1, 0.0005)),
    'bright': cat(noise(1, 0.0005), *[q for m in (45, 48, 52, 55) for q in (bright(m, 2) + noise(2, 0.0005), noise(0.4, 0.0005))]),
}

tmp = tempfile.mkdtemp()
for name, x in CASES.items():
    x.astype('<f4').tofile(os.path.join(tmp, name + '.f32'))
names = list(CASES)

JS = """
const { LivePitch, HOP, N } = require(process.argv[2]);
const fs = require('fs'), out = {};
for (const name of process.argv[4].split(',')) {
    const b = fs.readFileSync(process.argv[3] + '/' + name + '.f32');
    const x = new Float32Array(b.buffer, b.byteOffset, b.length / 4);
    for (const gate of [false, true]) {
        const lp = LivePitch({ gate }), r = [];
        for (let end = N; end <= x.length; end += HOP) { const m = lp.frame(x.subarray(end - N, end)).m; r.push(m === m ? m : null); }
        out[name + (gate ? ':gate' : ':old')] = r;
    }
}
console.log(JSON.stringify(out));
"""

JAVA = """package kr.home.ledgernotify;
public class GateCheck {
    public static void main(String[] a) throws Exception {
        StringBuilder o = new StringBuilder("{");
        for (String name : a[1].split(",")) {
            byte[] b = java.nio.file.Files.readAllBytes(java.nio.file.Paths.get(a[0], name + ".f32"));
            java.nio.FloatBuffer fb = java.nio.ByteBuffer.wrap(b).order(java.nio.ByteOrder.LITTLE_ENDIAN).asFloatBuffer();
            float[] x = new float[fb.remaining()]; fb.get(x);
            for (boolean gate : new boolean[]{false, true}) {
                LivePitch lp = new LivePitch(gate);
                if (o.length() > 1) o.append(',');
                o.append('"').append(name).append(gate ? ":gate" : ":old").append("\\":[");
                for (int end = LivePitch.N, k = 0; end <= x.length; end += LivePitch.HOP, k++) {
                    double m = lp.frame(x, end - LivePitch.N);
                    if (k > 0) o.append(',');
                    o.append(m == m ? String.valueOf(m) : "null");
                }
                o.append(']');
            }
        }
        System.out.println(o.append('}'));
    }
}
"""

results = {}
node = shutil.which('node')
if node:
    js = os.path.join(tmp, 'run.js')
    open(js, 'w', encoding='utf-8').write(JS)
    p = subprocess.run([node, js, os.path.join(ROOT, 'app', 'static', 'karaoke-live.js'), tmp, ','.join(names)],
                       capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr
    results['web'] = json.loads(p.stdout)
javac, java = shutil.which('javac'), shutil.which('java')
if javac and java:
    src = os.path.join(tmp, 'java', 'kr', 'home', 'ledgernotify')
    os.makedirs(src)
    open(os.path.join(src, 'GateCheck.java'), 'w', encoding='utf-8').write(JAVA)
    shutil.copy(os.path.join(ROOT, 'android', 'ledger-notify', 'app', 'src', 'main', 'java', 'kr', 'home', 'ledgernotify', 'LivePitch.java'), src)
    classes = os.path.join(tmp, 'classes')
    p = subprocess.run([javac, '-encoding', 'UTF-8', '-d', classes, os.path.join(src, 'LivePitch.java'), os.path.join(src, 'GateCheck.java')],
                       capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr
    p = subprocess.run([java, '-cp', classes, 'kr.home.ledgernotify.GateCheck', tmp, ','.join(names)], capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr
    results['app'] = json.loads(p.stdout)
assert results, 'node도 javac도 없어 확인 못 함'

FPS = RATE / HOP


def span(r, a, b):
    """a~b초에 끝나는 칸들"""
    return [m for k, m in enumerate(r) if a < (N + k * HOP) / RATE <= b]


def voiced(r, a, b):
    s = span(r, a, b)
    return sum(m is not None for m in s) / len(s)


def correct(r, a, b, m0):
    s = span(r, a, b)
    return sum(m is not None and abs(m - m0) < 0.5 for m in s) / len(s)


for who, res in results.items():
    old, g = (lambda name: res[name + ':old']), (lambda name: res[name + ':gate'])
    # 말소리(TV)만: 문턱이 없으면 음으로 읽고, 있으면 안 읽음
    assert voiced(old('tv'), 0.5, 6) > 0.5, (who, voiced(old('tv'), 0.5, 6))
    assert voiced(g('tv'), 0, 6) < 0.03, (who, voiced(g('tv'), 0, 6))
    # TV 위에서 가까이 부르면 바로
    assert voiced(g('voice_over_tv'), 0, 2) < 0.03, who
    assert correct(g('voice_over_tv'), 2.3, 6, 57) > 0.9, (who, correct(g('voice_over_tv'), 2.3, 6, 57))
    # 조용한 방의 작은 목소리
    assert correct(g('quiet_soft'), 1.3, 4, 60) > 0.9, (who, correct(g('quiet_soft'), 1.3, 4, 60))
    # 처음부터 부르고 있었으면 숨 한 번 뒤에는 읽힘
    assert correct(g('sing_from_start'), 2.7, 4.4, 59) > 0.9, (who, correct(g('sing_from_start'), 2.7, 4.4, 59))
    # 12초 끄는 음(비브라토)이 끝까지 안 끊김
    assert voiced(g('long_vibrato'), 1.3, 13) > 0.95, (who, voiced(g('long_vibrato'), 1.3, 13))
    assert voiced(g('long_vibrato'), 11, 13) > 0.95, (who, voiced(g('long_vibrato'), 11, 13))
    # 도중에 켠 TV: 처음 몇 초는 읽혀도 10초 안에는 바탕 소리가 됨
    assert voiced(g('tv_turns_on'), 12, 16) < 0.03, (who, voiced(g('tv_turns_on'), 12, 16))
    # 두 음이 겹친 칸을 한 옥타브(또는 옥타브+5도) 아래로 안 읽음 · 음마다 가운데는 맞게
    for r in (old('overlap'), g('overlap')):
        low = [m for m in span(r, 1, 8.1) if m is not None and m < 56]
        assert not low, (who, low[:8])
        for k, m in enumerate((57, 64, 57, 62)):
            a = 1 + k * 1.7
            assert correct(r, a + 0.5, a + 1.7, m) > 0.9, (who, m, correct(r, a + 0.5, a + 1.7, m))
    # 2~3kHz가 센 목소리를 한 옥타브 위로 안 읽음 (문턱 있을 때·없을 때)
    for k, m in enumerate((45, 48, 52, 55)):
        a = 1 + k * 2.4
        for r in (old('bright'), g('bright')):
            assert correct(r, a + 0.4, a + 2, m) > 0.9, (who, m, correct(r, a + 0.4, a + 2, m), [x for x in span(r, a + 0.4, a + 2)][:8])

# 웹과 앱이 같은 계산
if len(results) == 2:
    for key, a in results['web'].items():
        b = results['app'][key]
        assert len(a) == len(b), key
        diff = [k for k, (p, q) in enumerate(zip(a, b)) if (p is None) != (q is None) or (p is not None and abs(p - q) > 1e-6)]
        assert not diff, (key, diff[:5], [(a[k], b[k]) for k in diff[:5]])

print('ok', ', '.join(results))
