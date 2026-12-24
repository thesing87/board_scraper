"""지금 앱과 블렌더판을 같은 빛·같은 각도로 찍음. pair.py <나올 폴더> <이름=앱 폴더> ... [-- 가구...]"""
import base64, functools, http.server, json, os, re, sys, threading
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
A = sys.argv[1:]; ONLY = A[A.index('--') + 1:] if '--' in A else []; A = A[:A.index('--')] if '--' in A else A; OUT = A[0]; APPS = dict(a.split('=', 1) for a in A[1:])
JOBS = [dict(n=t, t=t) for t in 'sofa bed chair wc vanity dresser'.split()] + [dict(n='big_sofa', t='sofa', w=280), dict(n='big_dresser', t='dresser', w=140), dict(n='tall_dresser', t='dresser', h=140), dict(n='big_vanity', t='vanity', w=150), dict(n='col_sofa', t='sofa', c='#3f6f8f'), dict(n='col_bed', t='bed', c='#8f9f6a'), dict(n='col_chair', t='chair', c='#b4553f'), dict(n='col_dresser', t='dresser', c='#4f6b5a'), dict(n='wood_dresser', t='dresser', c='#b07f52'), dict(n='small_dresser', t='dresser', w=40, h=55, c='#b07f52'), dict(n='wide_dresser', t='dresser', w=160, h=80, c='#c9a27a'), dict(n='low_dresser', t='dresser', w=90, h=30)]
if ONLY: JOBS = [j for j in JOBS if j['n'] in ONLY]
class S(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript', '.webp': 'image/webp', '.glb': 'model/gltf-binary'}
    def __init__(s, *a, root=None, **k): s.root = root; super().__init__(*a, **k)
    def translate_path(s, p): return s.root + p.split('?')[0]
    def log_message(s, *a): pass
    def do_GET(s):
        if s.path == '/blank': s.send_response(200); s.send_header('Content-Type', 'text/html'); s.end_headers(); s.wfile.write(b'<!doctype html><title>x</title>'); return
        super().do_GET()
JS = r'''const [LIST, done] = arguments; (async () => {
const THREE = await import('/vendor/three/three.module.min.js'), ART = await import('/interior-art.js'), B = (await import('/interior-furniture.js')).B, { RoomEnvironment } = await import('/vendor/three/addons/environments/RoomEnvironment.js');
const N = 900, r = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true }); r.setSize(N, N, false); r.toneMapping = THREE.ACESFilmicToneMapping; r.toneMappingExposure = 0.78; r.shadowMap.enabled = true; r.shadowMap.type = THREE.PCFSoftShadowMap; ART.init(r);
const env = new THREE.PMREMGenerator(r).fromScene(new RoomEnvironment(), 0.04).texture, wait = ms => new Promise(f => setTimeout(f, ms)), out = {}, stat = {};
const make = j => { const g = new THREE.Group(), t = TYPES[j.t]; ART.missing.clear(); B[j.t](g, (j.w || t.w) / 100, t.d / 100, (j.h || t.h) / 100, new THREE.Color(j.c || t.color), 7, {}); ART.pack(g); return g; };
const NEAR = { sofa: [[-0.55, 0.62, 0.15], [-0.5, 0.45, 1], 0.95], bed: [[0.1, 0.62, -0.45], [0.75, 0.75, 1], 1.35], chair: [[0, 0.62, 0], [-0.75, 0.42, 1], 0.62], wc: [[0, 0.42, 0.05], [-0.95, 0.3, 0.75], 0.72], vanity: [[0.12, 0.8, 0.05], [-0.6, 0.35, 1], 0.85], dresser: [[-0.18, 0.78, 0.2], [-0.6, 0.35, 1], 0.6] };
const BACK = { sofa: [-0.75, 0.4, -1], bed: [-1, 0.45, 0.35], chair: [0.7, 0.35, -1], wc: [1, 0.35, 0.1], vanity: [1, 0.25, 0.45], dresser: [-1, 0.4, 0.6] };
for (const j of LIST) {
  let g = make(j); for (let i = 0; i < 60 && ART.missing.size; i++) { await wait(200); g = make(j); }
  const s = new THREE.Scene(); s.background = new THREE.Color('#eceae5'); s.environment = env; s.environmentIntensity = 0.62; s.add(new THREE.HemisphereLight('#ffffff', '#b8aa9a', 0.5)); const sun = new THREE.DirectionalLight('#fff1dd', 2.6); s.add(sun, sun.target);
  g.traverse(m => { if (m.isMesh) { m.castShadow = !m.userData.noShadow; m.receiveShadow = true; } }); s.add(g);
  const t = TYPES[j.t], W = (j.w || t.w) / 200, H = (j.h || t.h) / 100, D = t.d / 200, b = new THREE.Box3(new THREE.Vector3(-W, 0, -D), new THREE.Vector3(W, H, D)), c = b.getCenter(new THREE.Vector3()), R = b.getSize(new THREE.Vector3()).length() / 2;
  sun.position.set(c.x - R * 1.2, c.y + R * 2.6, c.z + R * 1.8); sun.target.position.copy(c); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.normalBias = 0.02; sun.shadow.radius = 5; Object.assign(sun.shadow.camera, { left: -R * 1.6, right: R * 1.6, top: R * 1.6, bottom: -R * 1.6, near: 0.01, far: R * 7 });
  const fl = new THREE.Mesh(new THREE.PlaneGeometry(R * 12, R * 12), new THREE.ShadowMaterial({ opacity: 0.22 })); fl.rotation.x = -Math.PI / 2; fl.position.y = -0.001; fl.receiveShadow = true; s.add(fl);
  const cam = new THREE.PerspectiveCamera(26, 1, 0.01, 60), shoot = async k => { r.render(s, cam); await wait(30); r.render(s, cam); out[j.n + '_' + k] = r.domElement.toDataURL('image/jpeg', 0.94); };
  const fit = (dir, fill) => { const v = new THREE.Vector3(...dir).normalize(); let L = R / Math.sin(13 * Math.PI / 180); const place = q => { cam.position.copy(c).addScaledVector(v, q); cam.lookAt(c); cam.updateMatrixWorld(); cam.updateProjectionMatrix(); let m = 0; for (let i = 0; i < 8; i++) { const p = new THREE.Vector3(i & 1 ? b.min.x : b.max.x, i & 2 ? b.min.y : b.max.y, i & 4 ? b.min.z : b.max.z).project(cam); m = Math.max(m, Math.abs(p.x), Math.abs(p.y)); } return m; }; for (let i = 0; i < 12; i++) L *= place(L) / fill; place(L); };
  fit(j.t === 'bed' ? [0.6, 0.95, 1] : [0.62, 0.5, 1], 0.92); await shoot('a');
  if (j.n === j.t) { const [at, dir, span] = NEAR[j.t], p = new THREE.Vector3(...at), v = new THREE.Vector3(...dir).normalize(); cam.position.copy(p).addScaledVector(v, span / 2 / Math.tan(13 * Math.PI / 180)); cam.lookAt(p); await shoot('b'); fit(BACK[j.t], 0.92); await shoot('c'); }
  let tri = 0, calls = 0; const bx = new THREE.Box3().setFromObject(g).getSize(new THREE.Vector3()); g.traverse(m => { if (m.isMesh) { calls++; tri += (m.geometry.index ? m.geometry.index.count : m.geometry.attributes.position.count) / 3; } }); stat[j.n] = { tri: Math.round(tri), calls, box: bx.toArray().map(v => +v.toFixed(3)) };
}
return { out, stat }; })().then(done, e => done('오류 ' + e + e.stack))'''
def run(who, root):
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(S, root=root + '/app/static')); threading.Thread(target=srv.serve_forever, daemon=True).start(); types = re.search(r'const TYPES = (\{.*?\n\});', open(root + '/app/static/interior.js', encoding='utf-8').read(), re.S).group(1)
    o = Options(); [o.add_argument(a) for a in ('--headless=new', '--window-size=900,900', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist')]; o.set_capability('goog:loggingPrefs', {'browser': 'ALL'}); d = Chrome(options=o)
    try:
        d.set_script_timeout(120); d.get(f'http://127.0.0.1:{srv.server_port}/blank'); d.execute_script('window.TYPES=(' + types + ')'); res = d.execute_async_script(JS, JOBS); [print('  오류', x['message'][:240]) for x in d.get_log('browser') if x['level'] == 'SEVERE' and 'favicon' not in x['message']]
    finally: d.quit(); srv.shutdown()
    if isinstance(res, str): print(who, res); return
    for k, u in res['out'].items(): open(f'{OUT}/{k}_{who}.jpg', 'wb').write(base64.b64decode(u.split(',')[1]))
    p = f'{OUT}/stat_{who}.json'; st = json.load(open(p)) if os.path.exists(p) else {}; st.update(res['stat']); json.dump(st, open(p, 'w')); print(who, res['stat'])
if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True); T = [threading.Thread(target=run, args=x) for x in APPS.items()]; [t.start() for t in T]; [t.join() for t in T]
