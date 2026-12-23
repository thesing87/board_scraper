"""묶은 모델을 앞(+z)·옆·위에서: look4.py <이름...> → g_look.png. 차는 바퀴까지"""
from g import *
names = sys.argv[1:]; size(1500, 1000, False, 1); d.get(BASE + '/games/'); time.sleep(.3)
r = d.execute_async_script("""const [names, done] = arguments; (async () => {
const THREE = await import('/vendor/three/three.module.min.js'), V = await import('/minicar-view.js');
document.body.innerHTML = '<canvas id=c style="position:fixed;inset:0;width:1500px;height:1000px;z-index:9999"></canvas>'; const gl = new THREE.WebGLRenderer({ canvas: document.getElementById('c'), antialias: true, preserveDrawingBuffer: true }); gl.setSize(1500, 1000, false); gl.setScissorTest(true); gl.toneMapping = THREE.ACESFilmicToneMapping;
const n = names.length, cw = 1500 / n, rows = 4, ch = 1000 / rows, bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
for (let k = 0; k < n; k++) { const name = names[k], s = new THREE.Scene(); s.background = new THREE.Color('#dfe6ee'); s.add(new THREE.HemisphereLight('#fff', '#998', 2.2)); const l = new THREE.DirectionalLight('#fff', 2.5); l.position.set(1, 2, 2); s.add(l); let S = 1;
 if (['red','blue','yellow','green','police','ice','fire','gold'].includes(name)) { const c = await V.makeCar(name); c.scale.setScalar(1 / .17); c.userData.blob.visible = false; s.add(c); }
 else { const o = await (await fetch('/minicar/m-' + name + '.json?v=1')).json(), g = new THREE.BufferGeometry(), at = (q, T, w) => new THREE.BufferAttribute(new T(bytes(o[q]).buffer), w, true); g.setAttribute('position', at('p', Int16Array, 3)); g.setAttribute('normal', at('n', Int8Array, 3)); g.setAttribute('uv', at('u', Uint16Array, 2)); g.setIndex(new THREE.BufferAttribute(new Uint16Array(bytes(o.i).buffer), 1)); const t = await new THREE.TextureLoader().loadAsync('/minicar/' + name + '.webp?v=1'); t.flipY = false; t.colorSpace = 'srgb'; s.add(new THREE.Mesh(g, new THREE.MeshStandardMaterial({ map: t, roughness: .6 }))); }
 const h = .35; s.add(new THREE.AxesHelper(.6)); [[0, h, 3], [3, h, 0], [0, 3.4, .001], [1.8, 1.4, 2.4]].forEach((p, r) => { const a = cw / ch, w = .62, cam = new THREE.OrthographicCamera(-w * a, w * a, w, -w, .1, 10); cam.position.set(...p); cam.lookAt(0, r === 2 ? 0 : h, 0); gl.setViewport(k * cw, 1000 - (r + 1) * ch, cw, ch); gl.setScissor(k * cw, 1000 - (r + 1) * ch, cw, ch); gl.render(s, cam); }); }
done('ok'); })().catch(e => done(String(e.stack)))""", names)
print(r); shot('look'); print(logs()); bye()
