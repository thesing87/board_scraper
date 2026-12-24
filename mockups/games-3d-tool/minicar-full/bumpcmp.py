"""심해 잠수정의 요철: 왼쪽 지금(1, 1), 가운데 고친 것(1, -1), 오른쪽 요철 없이. 색 없이 그림 → mend/bc.jpg"""
from g import *
import base64
names = 'subf sub2 sub3 sub4 wreck rock spire gate statue whale levi skull'.split(); d.get(BASE + '/games/'); time.sleep(.3)
r = d.execute_async_script("""const [names, done] = arguments; (async () => {
const THREE = await import('/vendor/three/three.module.min.js'); const cv = document.createElement('canvas'), gl = new THREE.WebGLRenderer({ canvas: cv, antialias: true, preserveDrawingBuffer: true }); gl.setPixelRatio(1); gl.setSize(1920, 1440, false); gl.setScissorTest(true); const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
for (let k = 0; k < names.length; k++) { const q = await (await fetch('/submarine/' + names[k] + '.json')).json(), g = new THREE.BufferGeometry(), at = (a, T, w) => new THREE.BufferAttribute(new T(bytes(q[a]).buffer), w, true); g.setAttribute('position', at('p', Int16Array, 3)); g.setAttribute('normal', at('n', Int8Array, 3)); g.setAttribute('uv', at('u', Uint16Array, 2)); g.setIndex(new THREE.BufferAttribute(new Uint16Array(bytes(q.i).buffer), 1)); g.center();
 const t = await new THREE.TextureLoader().loadAsync('/submarine/' + names[k] + '-n.webp'); t.flipY = false; t.anisotropy = 8;
 [[t, 1], [t, -1], [null, 1]].forEach(([m, y], i) => { const s = new THREE.Scene(); s.background = new THREE.Color('#8fa3b8'); const l = new THREE.DirectionalLight('#fff', 3); l.position.set(-2, 4, 3); s.add(l, new THREE.HemisphereLight('#fff', '#667', .8), new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: '#a8a49c', roughness: .6, normalMap: m, normalScale: new THREE.Vector2(1, y) }))); g.computeBoundingSphere(); const cam = new THREE.PerspectiveCamera(20, 4 / 3, .05, 40), R = g.boundingSphere.radius * 4.9; cam.position.set(.62 * R, .3 * R, .72 * R); cam.lookAt(0, 0, 0); const x = (k % 2) * 960 + i * 320, yy = 1440 - 240 * (1 + (k >> 1)); gl.setViewport(x, yy, 320, 240); gl.setScissor(x, yy, 320, 240); gl.render(s, cam); }); }
done(cv.toDataURL('image/jpeg', .93)); })().catch(e => done('!' + e.stack))""", names)
if r[0] == '!': print(r); bye()
open(f'{HERE}/mend/bc.jpg', 'wb').write(base64.b64decode(r.split(',')[1])); print(logs()); bye()
