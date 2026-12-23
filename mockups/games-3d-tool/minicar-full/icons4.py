"""차 그림 여덟 장(i-이름.webp)을 게임의 모델로 찍기: 비스듬한 앞모습, 바탕 없음"""
from g import *
import base64, io, subprocess
d.get(BASE + '/games/'); time.sleep(.3)
r = d.execute_async_script("""const done = arguments[0]; (async () => {
const THREE = await import('/vendor/three/three.module.min.js'), V = await import('/minicar-view.js'), { RoomEnvironment } = await import('/vendor/three/addons/environments/RoomEnvironment.js');
const cv = document.createElement('canvas'), gl = new THREE.WebGLRenderer({ canvas: cv, antialias: true, alpha: true, preserveDrawingBuffer: true }); gl.setSize(640, 480, false); gl.toneMapping = THREE.ACESFilmicToneMapping; gl.toneMappingExposure = 1.15; const env = new THREE.PMREMGenerator(gl).fromScene(new RoomEnvironment(), .04).texture, out = {};
for (const k of ['red', 'blue', 'yellow', 'green', 'police', 'ice', 'fire', 'gold']) { const s = new THREE.Scene(); s.environment = env; s.environmentIntensity = .8; const l = new THREE.DirectionalLight('#fff', 2.4); l.position.set(-1, 3, 2.4); s.add(l, new THREE.HemisphereLight('#fff', '#998', .8)); const c = await V.makeCar(k); c.scale.setScalar(1 / .17); c.userData.blob.visible = false; c.rotation.y = -.72; for (const [h, , f] of c.userData.wheels) if (f) h.rotation.y = -.3; s.add(c);
 const cam = new THREE.PerspectiveCamera(20, 4 / 3, .1, 20); cam.position.set(0, 1.0, 3.9); cam.lookAt(0, k === 'ice' ? .4 : .22, 0); gl.render(s, cam); out[k] = cv.toDataURL('image/png'); }
done(out); })().catch(e => done(String(e.stack)))""")
if isinstance(r, str): print(r); bye()
for k, v in r.items(): open(f'{HERE}/i_{k}.png', 'wb').write(base64.b64decode(v.split(',')[1]))
subprocess.run([ROOT + '/output/art_tool/venv/Scripts/python.exe', '-c', """
import sys; from PIL import Image
S = Image.new('RGB', (4 * 260, 2 * 190), '#2b3a58')
for n, k in enumerate('red blue yellow green police ice fire gold'.split()):
    im = Image.open(f'i_{k}.png'); im = im.crop(im.getbbox()); im.thumbnail((236, 168), Image.LANCZOS); sq = Image.new('RGBA', (240, 172)); sq.paste(im, ((240 - im.width) // 2, 170 - im.height)); sq.save(f'../../app/static/minicar/i-{k}.webp', quality=88, method=6); S.paste(sq, (n % 4 * 260 + 10, n // 4 * 190 + 9), sq)
S.save('see_i.jpg', quality=88)
"""], cwd=HERE); print(logs()); bye()
