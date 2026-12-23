"""차의 옆모습과 앞모습에 0.1칸 눈금 (바퀴집 자리 재기): side4.py [w] → g_side.png. w를 주면 바퀴를 끼운 모습"""
from g import *
size(1600, 1200, False, 1); d.get(BASE + '/games/'); time.sleep(.3)
r = d.execute_async_script("""const [wheel, done] = arguments; (async () => {
const THREE = await import('/vendor/three/three.module.min.js'), V = await import('/minicar-view.js');
document.body.innerHTML = '<canvas id=c style="position:fixed;inset:0;width:1600px;height:1200px;z-index:9999"></canvas>'; const gl = new THREE.WebGLRenderer({ canvas: document.getElementById('c'), antialias: true, preserveDrawingBuffer: true }); gl.setSize(1600, 1200, false); gl.setScissorTest(true);
const L = ['police', 'ice', 'fire', 'gold']; for (let k = 0; k < 4; k++) { const s = new THREE.Scene(); s.background = new THREE.Color('#ffd9f0'); s.add(new THREE.HemisphereLight('#fff', '#998', 3)); const c = await V.makeCar(L[k]); c.scale.setScalar(1 / .17); c.userData.blob.visible = false; if (!wheel) { for (const [h] of c.userData.wheels) h.visible = false; c.userData.body.children[0].position.y = 0; } s.add(c);
 const line = (a, b, col) => s.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(...a), new THREE.Vector3(...b)]), new THREE.LineBasicMaterial({ color: col }))); for (let i = -5; i <= 5; i++) { line([1, 0, i / 10], [1, .8, i / 10], i ? '#00f' : '#f00'); line([i / 10, 0, 1], [i / 10, .8, 1], i ? '#00f' : '#f00'); } for (let i = 0; i <= 8; i++) { line([1, i / 10, -.5], [1, i / 10, .5], '#080'); line([-.5, i / 10, 1], [.5, i / 10, 1], '#080'); }
 const x = k % 2 * 800, y = 600 - (k >> 1) * 600; [[3, .35, 0, 0], [0, .35, 3, 1]].forEach(([a, b, c2, n]) => { const w = n ? 290 : 510, half = .54, cam = new THREE.OrthographicCamera(-half * w / 510, half * w / 510, half * 600 / 510, -half * 600 / 510, .1, 10); cam.position.set(a, b, c2); cam.lookAt(0, .35, 0); gl.setViewport(x + n * 510, y, w, 600); gl.setScissor(x + n * 510, y, w, 600); gl.render(s, cam); }); }
done('ok'); })().catch(e => done(String(e.stack)))""", len(sys.argv) > 1)
print(r); shot('side'); print(logs()); bye()
