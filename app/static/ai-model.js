// 3D 모델 돌려 보기 (로컬 AI 화면 ai.js가 창을 열 때만 불러옴). three.js는 /vendor/three/ (3D 인테리어와 같은 것)
import * as THREE from '/vendor/three/three.module.min.js';
import { OrbitControls } from '/vendor/three/addons/controls/OrbitControls.js';
import { GLTFLoader } from '/vendor/three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from '/vendor/three/addons/environments/RoomEnvironment.js';

// 받는 동안 받은 만큼(0~1)을 알려 줌
async function download(url, progress, signal) {
    const res = await fetch(url, { credentials: 'same-origin', signal });
    if (!res.ok) throw new Error('3D 모델을 불러오지 못했어요.');
    const total = Number(res.headers.get('Content-Length')) || 0, parts = [], reader = res.body.getReader();
    let got = 0;
    for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        parts.push(value);
        got += value.length;
        if (total) progress(Math.min(1, got / total));
    }
    return new Blob(parts).arrayBuffer();
}

// host 안에 모델을 띄움 → { look('color'|'shape'), close() }
export async function show(host, url, progress, signal) {
    const data = await download(url, progress, signal);
    const loader = new GLTFLoader();
    // 무늬를 <img>로 읽음: 기본값(fetch로 blob 주소 읽기)은 페이지 보안 정책(connect-src 'self')이 막음
    loader.register(parser => { parser.textureLoader = new THREE.TextureLoader(); return { name: 'textures-as-images' }; });
    const model = (await loader.parseAsync(data, '')).scene;
    if (signal.aborted) return null;
    let renderer;
    try { renderer = new THREE.WebGLRenderer({ antialias: true }); } catch (e) { throw new Error('이 브라우저에서는 3D를 볼 수 없어요. 받기로 내려받아 주세요.'); }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.toneMapping = THREE.NeutralToneMapping;
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#ECEEF2');       // 네 방향 그림의 바탕과 같은 색
    const room = new THREE.PMREMGenerator(renderer);
    scene.environment = room.fromScene(new RoomEnvironment(), 0.04).texture;
    room.dispose();
    const sun = new THREE.DirectionalLight('#FFFFFF', 1.6);
    sun.position.set(1.5, 3, 4);
    scene.add(model, sun);

    // 모델이 창에 꽉 차는 거리에서, 앞쪽 살짝 위
    const box = new THREE.Box3().setFromObject(model), middle = box.getCenter(new THREE.Vector3()), size = box.getSize(new THREE.Vector3());
    const camera = new THREE.PerspectiveCamera(30, 1, size.length() / 100, size.length() * 20);
    const controls = new OrbitControls(camera, renderer.domElement);
    const half = Math.tan(THREE.MathUtils.degToRad(15));
    const fit = () => {
        const wide = Math.max(size.x, size.z) / 2, far = Math.max(size.y / 2 / half, wide / (half * camera.aspect)) * 1.12 + size.z / 2;
        camera.position.copy(middle).add(new THREE.Vector3(0, 0, far).applyAxisAngle(new THREE.Vector3(1, 0, 0), THREE.MathUtils.degToRad(-8)));
        controls.target.copy(middle);
        controls.minDistance = far / 8;
        controls.maxDistance = far * 2.5;
        controls.update();
    };
    const draw = () => renderer.render(scene, camera);
    let touched = false;
    controls.addEventListener('start', () => { touched = true; });
    controls.addEventListener('change', draw);
    const watch = new ResizeObserver(() => {
        const { clientWidth: w, clientHeight: h } = host;
        if (!w || !h) return;
        renderer.setSize(w, h);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        if (!touched) fit();                              // 돌려 보던 중이면 보던 자리 그대로
        draw();
    });
    watch.observe(host);

    const clay = new THREE.MeshStandardMaterial({ color: '#8D939E', roughness: .75 }), meshes = [];
    model.traverse(o => { if (o.isMesh) meshes.push([o, o.material]); });
    return {
        look(kind) {
            const shape = kind === 'shape';
            meshes.forEach(([o, own]) => { o.material = shape ? clay : own; });
            scene.environmentIntensity = shape ? .4 : 1;      // 고른 빛을 줄여 굴곡의 그림자가 보이게
            draw();
        },
        close() {
            watch.disconnect();
            controls.dispose();
            scene.environment.dispose();
            meshes.forEach(([o, own]) => { o.geometry.dispose(); Object.values(own).forEach(v => { if (v && v.isTexture) v.dispose(); }); own.dispose(); });
            clay.dispose();
            renderer.dispose();
            renderer.forceContextLoss();                  // 여러 번 여닫아도 그래픽 메모리가 쌓이지 않게
            renderer.domElement.remove();
        },
    };
}
