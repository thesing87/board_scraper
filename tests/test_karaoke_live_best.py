"""노래 '음정 연습'의 최고음 (karaoke-live.js의 BestNote): 0.3초(6칸) 넘게 반음 하나 안에서 낸 음만 최고음으로 셈
· 길게 낸 음 → 가장 가까운 음 · 0.15초 튄 높은 소리·쉼으로 끊긴 음은 안 셈 · 비브라토(±40센트)는 그 음
· 미끄러지듯 올라가는 소리(반음 하나 넘게 움직임)는 끝에서 멈춘 음만
node가 없으면 건너뜀"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import json, shutil, subprocess

node = shutil.which('node')
if not node:
    print('건너뜀: node 없음')
    sys.exit(0)
NaN = None
CASES = [
    ('길게 낸 라3', [57.1] * 8, 57),
    ('6칸 안 된 음', [64] * 5, None),
    ('튄 높은 소리 3칸 뒤 라3', [57] * 4 + [72] * 3 + [57] * 6, 57),
    ('쉼으로 끊긴 미4', [64] * 3 + [NaN] + [64] * 3, None),
    ('비브라토 솔4', [66.6, 67.4, 66.7, 67.3, 66.8, 67.2, 66.6, 67.4], 67),
    ('미끄러지듯 올라가 도5에서 멈춤', [60 + i * 0.5 for i in range(24)] + [72] * 6, 72),
]
script = """
const { BestNote } = require(process.argv[1]);
const cases = JSON.parse(process.argv[2]), out = [];
for (const notes of cases) {
    const b = BestNote(); let best = NaN;
    for (const m of notes) { const v = b.push(m == null ? NaN : m); if (v === v && !(v <= best)) best = v; }
    out.push(best === best ? best : null);
}
console.log(JSON.stringify(out));
"""
p = subprocess.run([node, '-e', script, os.path.join(ROOT, 'app', 'static', 'karaoke-live.js'), json.dumps([c[1] for c in CASES])],
                   capture_output=True, text=True, timeout=60)
assert p.returncode == 0, p.stderr
got = json.loads(p.stdout)
for (name, _, want), g in zip(CASES, got):
    assert g == want, (name, g, want)
print('ok', len(CASES))
