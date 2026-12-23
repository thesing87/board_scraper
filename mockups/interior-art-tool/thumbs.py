"""가구 하나하나를 앱의 모양 그대로 그려 그림으로: thumbs.py <서버 주소> <쿠키> <나올 폴더> <크기> [종류...]  (넣기 칸 카드 t_*.webp, 점검용 큰 그림)"""
import base64, os, re, subprocess, sys, tempfile
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
base, cookie, out, side, only = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5:]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../app/static/interior.js'), encoding='utf-8').read()
types = re.search(r'const TYPES = (\{.*?\n\});', src, re.S).group(1)
o = Options()
for a in ['--headless=new', '--window-size=900,900', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist']: o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o); d.get(base + '/interior.css'); k, v = cookie.split('=', 1); d.add_cookie({'name': k, 'value': v, 'path': '/'}); d.get(base + '/interior/'); d.set_script_timeout(50)
res = d.execute_async_script('''const [N, only, done] = arguments; (async () => {
const THREE = await import('/vendor/three/three.module.min.js'), ART = await import('/interior-art.js'), { B } = await import('/interior-furniture.js'), { RoomEnvironment } = await import('/vendor/three/addons/environments/RoomEnvironment.js');
const TYPES = ''' + types + ''';
for (const [k, n] of [['pine', 'pine'], ['round', 'round'], ['bush', 'bush']]) TYPES[k] = { tree: true };
const r = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true }); r.setSize(N, N, false); r.toneMapping = THREE.ACESFilmicToneMapping; r.toneMappingExposure = 0.78; r.shadowMap.enabled = true; r.shadowMap.type = THREE.PCFSoftShadowMap; ART.init(r);
const env = new THREE.PMREMGenerator(r).fromScene(new RoomEnvironment(), 0.04).texture, out = {}, wait = ms => new Promise(f => setTimeout(f, ms));
const make = (k, t) => { const g = new THREE.Group(); ART.missing.clear();
  if (t.tree) { if (k !== 'bush') { const b = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.09, 1.6, 9), ART.skin('wood', '#7d654e', 0.95, 3)); b.position.y = 0.8; g.add(b); } g.add(ART.foliage(k, 1, new THREE.Color('#5f9e4a'), 5)); }
  else { const mode = t.modes && (k === 'syshelf' ? 'mix' : k === 'shower' ? 'right' : 'low'); B[k](g, t.w / 100, t.d / 100, t.h / 100, new THREE.Color(t.color), 7, { mode }); ART.pack(g); } return g; };
const list = Object.entries(TYPES).filter(([k]) => !only.length || only.includes(k));
for (const [k, t] of list) make(k, t);
await wait(3500);
for (const [k, t] of list) {
  let g = make(k, t); for (let i = 0; i < 40 && ART.missing.size; i++) { await wait(300); g = make(k, t); }
  const s = new THREE.Scene(); s.environment = env; s.environmentIntensity = 0.62; s.add(new THREE.HemisphereLight('#ffffff', '#b8aa9a', 0.5)); const sun = new THREE.DirectionalLight('#fff1dd', 2.6); s.add(sun, sun.target);
  g.traverse(m => { if (m.isMesh) { m.castShadow = !m.userData.noShadow; m.receiveShadow = true; } }); s.add(g);
  const b = new THREE.Box3().setFromObject(g), c = b.getCenter(new THREE.Vector3()), R = b.getSize(new THREE.Vector3()).length() / 2;
  sun.position.set(c.x - R * 1.2, c.y + R * 2.6, c.z + R * 1.8); sun.target.position.copy(c); sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024); sun.shadow.normalBias = 0.02; sun.shadow.radius = 6; Object.assign(sun.shadow.camera, { left: -R * 1.6, right: R * 1.6, top: R * 1.6, bottom: -R * 1.6, near: 0.01, far: R * 7 });
  const fl = new THREE.Mesh(new THREE.PlaneGeometry(R * 6, R * 6), new THREE.ShadowMaterial({ opacity: 0.2 })); fl.rotation.x = -Math.PI / 2; fl.position.y = -0.001; fl.receiveShadow = true; if (k !== 'acwall') s.add(fl);
  const cam = new THREE.PerspectiveCamera(26, 1, 0.01, 60), dir = k === 'rug' ? [0.5, 1.5, 1] : k === 'tub' || k === 'sink' || k === 'basin' ? [0.6, 0.95, 1] : [0.62, 0.5, 1]; let L = R / Math.sin(13 * Math.PI / 180); const v = new THREE.Vector3(...dir).normalize();
  const place = q => { cam.position.copy(c).addScaledVector(v, q); cam.lookAt(c); cam.updateMatrixWorld(); cam.updateProjectionMatrix(); let m = 0; for (let i = 0; i < 8; i++) { const p = new THREE.Vector3(i & 1 ? b.min.x : b.max.x, i & 2 ? b.min.y : b.max.y, i & 4 ? b.min.z : b.max.z).project(cam); m = Math.max(m, Math.abs(p.x), Math.abs(p.y)); } return m; };
  for (let i = 0; i < 12; i++) L *= place(L) / 0.93; place(L);
  await wait(60); r.render(s, cam); out[k] = r.domElement.toDataURL('image/png');
}
return out; })().then(done, e => done('오류 ' + e + e.stack))''', side * (2 if side < 300 else 1), only)
for x in list({y['message']: y for y in d.get_log('browser')}.values())[:8]:
    if x['level'] == 'SEVERE' and '409' not in x['message']: print('  오류', x['message'][:260])
d.quit()
if isinstance(res, str): sys.exit(res)
os.makedirs(out, exist_ok=True)
SHRINK = """import glob, os, sys
from PIL import Image
total = 0
for f in glob.glob(sys.argv[1] + '/*.png'):
    o = f'{sys.argv[2]}/t_{os.path.basename(f)[:-4]}.webp'; n = int(sys.argv[3]); Image.open(f).convert('RGBA').resize((n, n), Image.LANCZOS).save(o, quality=82, method=6); total += os.path.getsize(o)
print(total // 1024, 'KB')"""
with tempfile.TemporaryDirectory() as t:   # 그림 줄이기는 PIL이 있는 파이썬으로
    for k, u in res.items(): open(f'{t}/{k}.png', 'wb').write(base64.b64decode(u.split(',')[1]))
    pv = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../art_tool/venv/Scripts/python.exe')
    print(len(res), '장', subprocess.run([pv, '-X', 'utf8', '-c', SHRINK, t, out, str(side)], capture_output=True, text=True, encoding='utf-8').stdout.strip())
