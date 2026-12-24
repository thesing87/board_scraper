"""투명한 바탕으로 한 장 찍기: icon9.py x submarine/<이름> → icon9.png (cmp8.py에서 갈라 나옴)"""
import base64
from g import *
name, *LIST = sys.argv[1:]; b = lambda p: base64.b64encode(open(p, 'rb').read()).decode()
def pack(full, root):
    game, k = full.split('/'); j = f"{root}/{game}/{'m-' if game == 'minicar' else ''}{k}.json"; n = f'{root}/{game}/{k}-n.webp'
    return dict(o=json.load(open(j)), map=b(f'{root}/{game}/{k}.webp'), bump=b(n) if os.path.exists(n) else None, car=game == 'minicar' and 'wheel' in json.load(open(j)))
data = [[pack(f, ROOT + '/app/static')] * 2 for f in LIST]
W, H = 768 * 6, 768; size(W, H, False, 1); d.get(BASE + '/games/'); time.sleep(.3)
r = d.execute_async_script(r"""const [data, W, H, done] = arguments; (async () => {
const THREE = await import('/vendor/three/three.module.min.js'), { RoomEnvironment } = await import('/vendor/three/addons/environments/RoomEnvironment.js'); document.body.innerHTML = `<canvas id=c style="position:fixed;inset:0;width:${W}px;height:${H}px;z-index:9999"></canvas>`;
const gl = new THREE.WebGLRenderer({ canvas: document.getElementById('c'), antialias: true, alpha: true, preserveDrawingBuffer: true }); gl.setSize(W, H, false); gl.setScissorTest(true); gl.toneMapping = THREE.ACESFilmicToneMapping; const env = new THREE.PMREMGenerator(gl).fromScene(new RoomEnvironment(), .04).texture, bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0)), ANG = [[33, 13], [33, 13], [33, 13]];
const n = data.length, cw = 768, ch = 768; for (let k = 0; k < n; k++) for (let row = 0; row < 2; row++) { const { o, map, bump, car } = data[k][row], g = new THREE.BufferGeometry(), at = (q, T, w) => new THREE.BufferAttribute(new T(bytes(o[q]).buffer), w, true); g.setAttribute('position', at('p', Int16Array, 3)); g.setAttribute('normal', at('n', Int8Array, 3)); g.setAttribute('uv', at('u', Uint16Array, 2)); g.setIndex(new THREE.BufferAttribute(new Uint16Array(bytes(o.i).buffer), 1)); g.center(); g.computeBoundingSphere();
 const tx = async (s, c) => { const t = await new THREE.TextureLoader().loadAsync('data:image/webp;base64,' + s); t.flipY = false; t.anisotropy = 8; if (c) t.colorSpace = THREE.SRGBColorSpace; return t; }, m = new THREE.MeshPhysicalMaterial({ map: await tx(map, 1), normalMap: bump ? await tx(bump) : null, roughness: car ? .32 : .75, clearcoat: car ? .8 : 0, clearcoatRoughness: .12 }), s = new THREE.Scene(); gl.setClearColor(0, 0); s.environment = env; s.environmentIntensity = car ? .8 : .5; const l = new THREE.DirectionalLight('#fff1d6', 2.6); l.position.set(-1.5, 3, 2); s.add(l, new THREE.HemisphereLight('#fff', '#a98c6c', .9), new THREE.Mesh(g, m));
 ANG.forEach(([y, p], v) => { const cam = new THREE.PerspectiveCamera(20, cw / ch, .1, 20), a = y * Math.PI / 180, q = p * Math.PI / 180, far = g.boundingSphere.radius / Math.sin(Math.PI / 18) * .98; cam.position.set(Math.sin(a) * Math.cos(q), Math.sin(q), Math.cos(a) * Math.cos(q)).multiplyScalar(far); cam.lookAt(0, 0, 0); const x = (k % 2 * 6 + row * 3 + v) * cw, Y = H - (Math.floor(k / 2) + 1) * ch; gl.setViewport(x, Y, cw, ch); gl.setScissor(x, Y, cw, ch); gl.render(s, cam); }); }
done(gl.domElement.toDataURL('image/png')); })().catch(e => done(String(e.stack)))""", data, W, H)
open('icon9.png', 'wb').write(base64.b64decode(r.split(',')[1])) if r.startswith('data:') else print(r)
print(logs(), flush=True); d.quit(); os._exit(0)
