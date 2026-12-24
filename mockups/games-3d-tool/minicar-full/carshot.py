"""게임의 차(바퀴까지)를 세 방향에서 찍기: carshot.py <나올 이름> [이름...] → mend/cs_<이름>_<차>.png (1080x270)"""
from g import *
import base64
out, *names = sys.argv[1:]; names = names or 'red blue yellow green police ice fire gold'.split(); d.get(BASE + '/games/'); time.sleep(.3); d.set_script_timeout(60)
r = d.execute_async_script("""const [names, done] = arguments; (async () => {
const THREE = await import('/vendor/three/three.module.min.js'), V = await import('/minicar-view.js'), { RoomEnvironment } = await import('/vendor/three/addons/environments/RoomEnvironment.js');
const cv = document.createElement('canvas'), gl = new THREE.WebGLRenderer({ canvas: cv, antialias: true, preserveDrawingBuffer: true }); gl.setPixelRatio(1); gl.setSize(1440, 360, false); gl.toneMapping = THREE.ACESFilmicToneMapping; gl.toneMappingExposure = 1.02; gl.setScissorTest(true); const env = new THREE.PMREMGenerator(gl).fromScene(new RoomEnvironment(), .04).texture, out = {};
for (const k of names) { const s = new THREE.Scene(); s.environment = env; s.environmentIntensity = .42; s.background = new THREE.Color('#cbb79c'); const l = new THREE.DirectionalLight('#fff1d6', 3.4); l.position.set(-1.7, 4.2, 3.2); s.add(l, new THREE.HemisphereLight('#ffffff', '#a98c6c', .95)); const c = await V.makeCar(k); c.scale.setScalar(1 / .17); c.position.set(0, 0, 0); s.add(c);
 [[205, 24], [38, 14], [90, 5]].forEach(([a, e], i) => { const cam = new THREE.PerspectiveCamera(k === 'ice' ? 17 : 13.5, 4 / 3, .1, 20), A = a * Math.PI / 180, E = e * Math.PI / 180, R = 4.1; const y = k === 'ice' ? .4 : k === 'yellow' || k === 'fire' ? .27 : .17; cam.position.set(Math.sin(A) * Math.cos(E) * R, y + Math.sin(E) * R, Math.cos(A) * Math.cos(E) * R); cam.lookAt(0, y, 0); gl.setViewport(i * 480, 0, 480, 360); gl.setScissor(i * 480, 0, 480, 360); gl.render(s, cam); }); out[k] = cv.toDataURL('image/png'); }
done(out); })().catch(e => done(String(e.stack)))""", names)
if isinstance(r, str): print(r); bye()
for k, v in r.items(): open(f'{HERE}/mend/cs_{out}_{k}.png', 'wb').write(base64.b64decode(v.split(',')[1]))
print(out, logs()); bye()
