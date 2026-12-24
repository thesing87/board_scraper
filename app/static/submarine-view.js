// 게임 '심해 잠수정'의 3D 화면: 물빛, 바다 네 곳의 옷 입히기, 물고기 떼·보물·잠수정 그리기. three.js는 /vendor/three/
// 모양(json)과 색(webp)은 로컬 AI로 만든 것 (만드는 법은 mockups/games-3d-tool). 규칙은 submarine.js, 지형은 submarine-sea.js
import * as THREE from '/vendor/three/three.module.min.js';
import { BIGS, KINDS, SEAS, SUBS, inSea } from '/submarine-rules.js';
import { clamp, hash, rng, step } from '/submarine-sea.js';

const { sin, cos, min, max, abs, PI, hypot } = Math;
export const V3 = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
const FIRST = /^(i-(?!sub3)|sand|cliff|kelp|jelly|(geode|levi|ribs)(-n)?$)/, SECOND = /^(spire|statue|whale|skull|rock)(-n)?$/;      // 처음 그대로인 그림. 나머지 모델은 2026-12-24에 바꿔 2, 형태까지 다듬은 것은 3 (오래 보관하게 주므로 바꾸면 번호를 올림)
export const ART = (name, ext = 'webp') => `/submarine/${name}.${ext}?v=${FIRST.test(name) ? 1 : SECOND.test(name) ? 2 : 3}`;

/* ───────── 바다마다 다른 물빛 ─────────
   c: 위·중간·아래의 물색, glow: 햇빛(또는 빛나는 물), abs: 깊어질수록 빨강·초록·파랑이 사라지는 정도, caus: 물결 무늬, heat: 아래에서 올라오는 불빛, lamp: 전조등(얕은 곳, 깊은 곳), rays: 햇살 줄기 */
const LOOKS = {
    reef: { c: ['#5cc3cf', '#0b6484', '#01101c'], glow: '#d8fff4', abs: [.050, .013, .008], fog: .024, amb: 1.25, caus: 1.5, sun: 2.6, sky: 1.5, ground: '#5b7f86', exp: 1.12, heat: 0, lamp: [.5, 2.9], rays: 1 },
    city: { c: ['#3f9dbd', '#0c4f78', '#021529'], glow: '#c9ecff', abs: [.030, .011, .006], fog: .021, amb: 1.12, caus: .55, sun: 2.0, sky: 1.45, ground: '#3f6278', exp: 1.18, heat: 0, lamp: [1.4, 3.0], rays: .5 },
    fire: { c: ['#17384a', '#13202b', '#220b06'], glow: '#ff9a55', abs: [.004, .006, .007], fog: .024, amb: .74, caus: 0, sun: .7, sky: 1.5, ground: '#b0431c', exp: 1.2, heat: 1, lamp: [2.2, 2.6], rays: 0 },
    bone: { c: ['#0b3140', '#062232', '#010a14'], glow: '#5dffe2', abs: [.006, .003, .002], fog: .021, amb: .62, caus: .10, sun: .75, sky: 1.35, ground: '#123a44', exp: 1.25, heat: 0, lamp: [2.8, 3.2], rays: 0 },
};
/* 바다마다 다시 칠하는 색 (같은 바위도 화산에서는 검고, 심해에서는 푸름) */
const TINT = { fire: { rock: '#6f5a52', spire: '#5d4a45' }, bone: { rock: '#8fa6b4', spire: '#7f98a8' }, city: { rock: '#c3cfd2' } };

/* ───────── 그리는 틀 ───────── */
export const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(66, 1, .2, 420);
const hemi = new THREE.HemisphereLight('#ffffff', '#5b7f86', 1.5), sun = new THREE.DirectionalLight('#ffffff', 2.4), SUN = V3(.32, .86, -.4).normalize();
sun.position.copy(SUN);
scene.add(hemi, sun);
export let gl = null, W = 1, HH = 1;
let dpr = 1, box = null;
export function open(cv, stage) {
    gl = new THREE.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: 'high-performance' });
    gl.outputColorSpace = THREE.SRGBColorSpace;
    gl.toneMapping = THREE.ACESFilmicToneMapping;
    dpr = min(devicePixelRatio || 1, 2);
    box = stage;
    new ResizeObserver(resize).observe(stage);
    resize();
}
function resize() {
    const b = box.getBoundingClientRect(); W = max(1, b.width); HH = max(1, b.height);
    gl.setPixelRatio(dpr); gl.setSize(W, HH, false); cam.aspect = W / HH; cam.fov = clamp(50 + 20 / cam.aspect, 58, 78); cam.updateProjectionMatrix();
}
export function lighter() { if (dpr <= 1) return; dpr = max(1, dpr - .25); resize(); }      // 느린 기기: 조금 성기게 그림

/* ───────── 모든 물체가 함께 쓰는 물빛 ─────────
   깊을수록 붉은빛부터 사라지고, 전조등을 비추면 제 색이 돌아옴 */
const C = () => ({ value: new THREE.Color() });
const PX = { value: 800 };
export const U = {
    uTime: { value: 0 }, uC0: C(), uC1: C(), uC2: C(), uGlow: C(), uSun: { value: SUN }, uAbs: { value: V3() }, uFog: { value: .02 }, uAmb: { value: 1 }, uCaus: { value: 1 }, uHeat: { value: 0 }, uShine: { value: 1 },
    uSub: { value: V3() }, uLampP: { value: V3() }, uLampD: { value: V3(0, 0, -1) }, uLampK: { value: 1 }, uPing: { value: new THREE.Vector4(0, 0, 0, 0) }, uPingK: { value: 0 }, uNet: { value: causticMap() },
};
const WATER = `
uniform vec3 uC0,uC1,uC2,uGlow,uSun,uAbs,uSub,uLampP,uLampD; uniform float uTime,uFog,uAmb,uCaus,uHeat,uShine,uLampK,uPingK; uniform vec4 uPing; uniform sampler2D uNet; varying vec3 vW;
vec3 water(vec3 d){ float h=-cameraPosition.y-d.y*26.; vec3 c=mix(uC0,uC1,smoothstep(-18.,20.,h)); c=mix(c,uC2,smoothstep(12.,64.,h));
  float s=max(0.,dot(d,uSun)); return c+uGlow*(pow(s,5.)*.22+pow(s,48.)*.4)*exp(cameraPosition.y*.05)*uShine+vec3(1.,.30,.07)*uHeat*pow(max(0.,-d.y+.12),2.)*.28; }
float net(vec2 p){ return min(texture2D(uNet,p*.075+uTime*vec2(.013,.009)).r,texture2D(uNet,p*.091-uTime*vec2(.011,-.014)).r); }
vec3 veil(vec3 c){ vec3 v=vW-cameraPosition; float d=length(v); return mix(c,water(v/d),1.-exp(-pow(d*uFog,1.5))); }`;
/* 물체에 닿는 빛. own은 잠수정 자신, glow는 스스로 빛나는 정도 */
const LIT = (own, glow = 0) => `{ vec3 nw=inverseTransformDirection(normal,viewMatrix); float dep=max(0.,-vW.y); vec3 ab=exp(-dep*uAbs);
  ${own ? 'float sh=0.;' : 'vec2 sd=vW.xz-uSub.xz; float hh=uSub.y-vW.y; float sh=hh>0.?exp(-dot(sd,sd)/(1.4+hh*.5))*exp(-hh*.1)*.6:0.;'}
  outgoingLight*=ab*(1.-sh)*uAmb; outgoingLight+=diffuseColor.rgb*ab*net(vW.xz+vW.y*.4)*clamp(nw.y*1.3,0.,1.)*uCaus*exp(-dep*.05); outgoingLight+=diffuseColor.rgb*vec3(1.,.34,.09)*uHeat*clamp(.35-nw.y,0.,1.)*.8;
  ${glow ? `outgoingLight+=diffuseColor.rgb*(.12+dot(diffuseColor.rgb,diffuseColor.rgb))*${glow.toFixed(2)};` : ''}
  vec3 L=vW-uLampP; float dl=length(L); L/=dl; ${own ? 'outgoingLight+=diffuseColor.rgb*.16;' : `float cone=smoothstep(.80,.965,dot(L,uLampD));
  outgoingLight+=diffuseColor.rgb*vec3(1.,.95,.82)*mix(.28,1.,smoothstep(0.,7.,dl))*(cone*uLampK/(1.+dl*dl*.011)+.35*uLampK/(1.+dl*dl*.12))*(max(0.,dot(nw,-L))*.8+.2);`}
  float pd=length(vW-uPing.xyz)-uPing.w; outgoingLight+=vec3(.35,1.,.9)*exp(-pd*pd*.5)*uPingK*.55; }`;
function wet(m, o = {}) {
    m.fog = false;
    m.onBeforeCompile = s => {
        Object.assign(s.uniforms, U, o.u);
        s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>\nvarying vec3 vW; uniform float uTime;\n${o.vh || ''}`)
            .replace('#include <begin_vertex>', `#include <begin_vertex>\n${o.v || ''}\nvec4 wp_=vec4(transformed,1.);\n#ifdef USE_INSTANCING\nwp_=instanceMatrix*wp_;\n#endif\nvW=(modelMatrix*wp_).xyz;`);
        s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\n${WATER}\n${o.fh || ''}`).replace('#include <map_fragment>', o.map || '#include <map_fragment>')
            .replace('#include <opaque_fragment>', `${o.flat ? '' : LIT(o.own, o.glow)}\n${o.f || ''}\noutgoingLight=veil(outgoingLight);\n#include <opaque_fragment>`);
    };
    const key = [o.key || 'wet', o.glow || 0, o.own ? 1 : 0].join();
    m.customProgramCacheKey = () => key;
    return m;
}
function causticMap() {                                                    // 물결 무늬: 이어 붙는 256 그림 하나를 두 번 겹쳐 움직임
    const n = 256, d = new Uint8Array(n * n), T = PI * 2;
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
        const px = x / n * T - 250, py = y / n * T - 250; let ix = px, iy = py, c = 1;
        for (let k = 1; k <= 4; k++) { const t = 3.2 * (1 - 3.5 / k), a = px + cos(t - ix) + sin(t + iy), b = py + sin(t - iy) + cos(t + ix); ix = a; iy = b; c += 1 / hypot(px / (sin(ix + t) / .005), py / (cos(iy + t) / .005)); }
        d[y * n + x] = clamp(Math.pow(abs(1.17 - Math.pow(c / 4, 1.4)), 8), 0, 1) * 255;
    }
    const t = new THREE.DataTexture(d, n, n, THREE.RedFormat);
    Object.assign(t, { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, magFilter: THREE.LinearFilter, minFilter: THREE.LinearMipmapLinearFilter, generateMipmaps: true, needsUpdate: true });
    return t;
}
const glsl = (v, f, o = {}) => new THREE.ShaderMaterial({ uniforms: { ...U, ...o.u }, vertexShader: v, fragmentShader: `${WATER}\n${o.fh || ''}\nvoid main(){ ${f}\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}`, transparent: !!o.clear, depthWrite: !o.clear, side: o.side ?? THREE.DoubleSide, blending: o.add ? THREE.AdditiveBlending : THREE.NormalBlending });
const FLAT_V = 'varying vec3 vW; varying vec2 vU; void main(){ vU=uv; vW=(modelMatrix*vec4(position,1.)).xyz; gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }';

/* ───────── 먼 물 · 수면 · 햇살 · 떠다니는 알갱이 ───────── 바다가 바뀌어도 하나씩 */
const dome = new THREE.Mesh(new THREE.SphereGeometry(300, 24, 16), glsl('varying vec3 vW; void main(){ vW=position+cameraPosition; gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }', 'gl_FragColor=vec4(water(normalize(vW-cameraPosition)),1.);'));
dome.frustumCulled = false; dome.renderOrder = -2; dome.material.depthWrite = false;
const top = new THREE.Mesh(new THREE.PlaneGeometry(460, 460).rotateX(PI / 2), glsl(FLAT_V, `
  vec3 v=vW-cameraPosition; float d=length(v); v/=d; float w=net(vW.xz*1.7)*.8+net(vW.zx*.6+9.)*.8; float hole=smoothstep(.62,.80,abs(v.y)+w*.12);
  vec3 c=mix(uC1*.9,uC0*1.5+uGlow*.35,hole)+uGlow*w*(.25+hole*.5); gl_FragColor=vec4(mix(c,water(v),1.-exp(-pow(d*uFog*.8,1.5))),1.);`, { fh: 'varying vec2 vU;' }));
const rays = new THREE.Group();
for (let i = 0; i < 6; i++) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), glsl(FLAT_V, 'float a=sin(vU.x*3.1416); a*=a*smoothstep(0.,.6,vU.y)*(1.-smoothstep(.6,1.,vU.y))*1.1*(.6+.4*sin(uTime*.5+uSeed*5.)); float d=length(vW-cameraPosition); a*=smoothstep(3.,14.,d)*exp(-d*uFog*1.3)*uRay; gl_FragColor=vec4(uGlow*a*.17,1.);',
        { clear: true, add: true, u: { uSeed: { value: i }, uRay: { value: 1 } }, fh: 'varying vec2 vU; uniform float uSeed,uRay;' }));
    m.renderOrder = 5;
    m.userData = { x: (hash(i, 3) - .5) * 46, z: (hash(i, 8) - .5) * 46, w: 2.4 + hash(i, 5) * 4 };
    rays.add(m);
}
const SPARK = { value: 0 };                                                // 심해에서 떠다니는 빛나는 알갱이
{
    const n = 320, room = 30, g = new THREE.BufferGeometry(), a = new Float32Array(n * 3), r = rng(n); for (let i = 0; i < a.length; i++) a[i] = r() * room;
    g.setAttribute('position', new THREE.BufferAttribute(a, 3));
    const p = new THREE.Points(g, glsl(`uniform float uTime,uSpark; varying vec3 vW; varying float vS; uniform float uPx; void main(){ vec3 q=position+vec3(sin(uTime*.2+position.y)*.6,-uTime*.12,cos(uTime*.17+position.x)*.6); vec3 c=cameraPosition; vW=mod(q-c+15.,30.)-15.+c; vS=step(.72,fract(position.x*7.3))*uSpark;
      vec4 m=viewMatrix*vec4(vW,1.); gl_Position=projectionMatrix*m; gl_PointSize=uPx*(.045+.09*vS)/max(.4,-m.z); if(vW.y>-.2) gl_Position=vec4(2.,2.,2.,1.); }`,
        'float r=length(gl_PointCoord-.5); float d=length(vW-cameraPosition); vec3 c=mix(uC0,vec3(1.),.6); c=mix(c,vec3(.35,1.,.9)*1.6,vS); gl_FragColor=vec4(c,smoothstep(.5,.1,r)*(.5+.4*vS*sin(uTime*1.3+vW.x))*exp(-d*.09));', { clear: true, u: { uPx: PX, uSpark: SPARK }, fh: 'varying float vS;' }));
    p.frustumCulled = false; p.renderOrder = 6;
    scene.add(dome, top, rays, p);
}

/* 공기 방울 (잠수정 뒤 · 물고기를 잡을 때) */
const BN = 90, bub = { p: new Float32Array(BN * 3), s: new Float32Array(BN), v: Array.from({ length: BN }, () => V3()), t: new Float32Array(BN), i: 0 }, bg = new THREE.BufferGeometry();
bg.setAttribute('position', new THREE.BufferAttribute(bub.p, 3)); bg.setAttribute('aS', new THREE.BufferAttribute(bub.s, 1));
const bubbles = new THREE.Points(bg, glsl('attribute float aS; uniform float uPx; varying vec3 vW; void main(){ vW=position; vec4 m=viewMatrix*vec4(position,1.); gl_Position=projectionMatrix*m; gl_PointSize=uPx*aS/max(.4,-m.z); }',
    'vec2 q=gl_PointCoord-.5; float r=length(q); if(r>.5) discard; float e=smoothstep(.28,.48,r); float s=smoothstep(.14,.05,length(q+vec2(.15,.16))); gl_FragColor=vec4(veil(mix(uC0,vec3(1.),.55)),.15+e*.55+s*.8);', { clear: true, u: { uPx: PX } }));
bubbles.frustumCulled = false; bubbles.renderOrder = 7; scene.add(bubbles);
export function blow(p, n, spread = .3, s = .12) {
    const any = w => (Math.random() - .5) * w;
    while (n-- > 0) {
        const i = bub.i = (bub.i + 1) % BN;
        bub.p[i * 3] = p.x + any(spread); bub.p[i * 3 + 1] = p.y + any(spread); bub.p[i * 3 + 2] = p.z + any(spread);
        bub.s[i] = s * (.5 + Math.random()); bub.t[i] = 1.6 + Math.random(); bub.v[i].set(any(.8), 1.2 + Math.random(), any(.8));
    }
}
function rise(dt, t) {
    for (let i = 0; i < BN; i++) if (bub.t[i] > 0) {
        bub.t[i] -= dt; const v = bub.v[i];
        bub.p[i * 3] += v.x * dt + sin(t * 5 + i) * .006; bub.p[i * 3 + 1] += v.y * dt; bub.p[i * 3 + 2] += v.z * dt;
        if (bub.t[i] <= 0 || bub.p[i * 3 + 1] > -.1) { bub.t[i] = 0; bub.s[i] = 0; }
    }
    bg.attributes.position.needsUpdate = bg.attributes.aS.needsUpdate = true;
}

/* ───────── 모양과 색 받기 ───────── 한 번 받은 것은 다른 바다에서도 다시 씀 */
const tl = new THREE.TextureLoader(), got = new Map();
const again = async (f, n = 3) => { for (; ;) try { return await f(); } catch (e) { if (!--n) throw e; await new Promise(r => setTimeout(r, 600)); } };
const once = (key, f) => { if (!got.has(key)) got.set(key, again(f).catch(e => { got.delete(key); throw e; })); return got.get(key); };
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
const shape = name => once('g-' + name, async () => {
    const res = await fetch(ART(name, 'json')); if (!res.ok) throw Error(name + ' ' + res.status);
    const d = await res.json(), g = new THREE.BufferGeometry(), at = (k, T, w) => new THREE.BufferAttribute(new T(bytes(d[k]).buffer), w, true);
    g.setAttribute('position', at('p', Int16Array, 3)); g.setAttribute('normal', at('n', Int8Array, 3)); g.setAttribute('uv', at('u', Uint16Array, 2)); g.setIndex(new THREE.BufferAttribute(new Uint16Array(bytes(d.i).buffer), 1));
    g.scale(32767 / 32000, 32767 / 32000, 32767 / 32000); g.userData = d.size; g.computeBoundingSphere();
    return g;
});
const skin = (name, color = true) => once('t-' + name, async () => { const t = await tl.loadAsync(ART(name)); t.flipY = false; if (color) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t; });
const BUMPY = new Set(['subf', 'sub2', 'sub3', 'sub4', 'wreck', 'rock', 'spire', 'gate', 'statue', 'whale', 'levi', 'skull']);      // 요철 그림(이름-n)도 있는 것
async function model(name, o = {}, p = {}) {
    const [g, map, bump] = await Promise.all([shape(name), skin(name), BUMPY.has(name) ? skin(name + '-n', false) : null]);
    return { g, m: wet(new THREE.MeshStandardMaterial({ map, normalMap: bump, normalScale: new THREE.Vector2(1, -1), roughness: .85, metalness: 0, ...p }), { ...o, key: (o.key || 'wet') + (bump ? 'n' : '') }) };
}
const NEAR = (a, b) => `if(fract(dot(floor(gl_FragCoord.xy),vec2(.754877,.569840)))>smoothstep(${a.toFixed(1)},${b.toFixed(1)},length(vW-cameraPosition))) discard;`;      // 카메라에 바짝 붙은 것은 성기게 비침
/* 헤엄: 몸을 흔드는 것은 그래픽카드가 함 (머리가 -x). 고래·거북은 위아래로, 물고기는 좌우로, 문어·오징어는 다리만 */
const SWIM = {
    fish: (k, f) => `float k_=clamp(position.x+.5,0.,1.); transformed.z+=sin(uTime*${f}+aPh-k_*4.2)*k_*k_*${k};`,
    whale: (k, f) => `float k_=clamp(position.x+.5,0.,1.); transformed.y+=sin(uTime*${f}+aPh-k_*3.)*k_*k_*${k};`,
    turtle: () => 'float k_=smoothstep(.10,.42,abs(position.z)); transformed.y+=sin(uTime*2.1+aPh)*k_*.16; transformed.x+=cos(uTime*2.1+aPh)*k_*.05;',
    arms: (k, f) => `float k_=smoothstep(0.,.5,position.x); transformed.z+=sin(uTime*${f}+aPh-position.x*9.)*k_*${k}; transformed.y+=cos(uTime*${f}*.8+aPh-position.x*8.)*k_*${k}*.7; transformed.x*=1.+sin(uTime*${f}+aPh)*.05;`,
    float: () => 'float k_=smoothstep(.1,-.45,position.y); transformed.x+=sin(uTime*2.2+aPh+position.y*7.)*k_*.07; transformed.xz*=1.+sin(uTime*2.6+aPh)*.06*(.4+k_); ',
};
const MOVES = {
    clown: SWIM.fish('.15', '9.'), tang: SWIM.fish('.15', '9.'), puffer: SWIM.fish('.07', '7.'), shark: SWIM.fish('.13', '3.2'), hammer: SWIM.fish('.13', '3.2'), mola: SWIM.fish('.05', '3.'), angler: SWIM.fish('.09', '5.'), gulper: SWIM.fish('.20', '4.'), levi: SWIM.fish('.13', '2.4'),
    whale: SWIM.whale('.12', '1.1'), turtle: SWIM.turtle(), octo: SWIM.arms('.07', '5.'), firefly: SWIM.arms('.05', '9.'), gsquid: SWIM.arms('.08', '3.4'), nautilus: SWIM.fish('.02', '3.'), seahorse: SWIM.float(), dumbo: SWIM.float(), isopod: '',
};
const GLOW = { firefly: .55, angler: .10, dumbo: .10, gulper: .06, geode: .5, heart: 1.1, star: .45, crystal: .5, anem: .8, vent: .25, bell: .12, crown: .1, clam: .12, levi: .16, jelly: 0 };

/* ───────── 바다 하나 입히기 ───────── */
export let view = null;                                                    // 지금 바다: {sea, root, field, fish, big, jelly, loot, sub, prop, beam, home, ...}
const MAT = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = V3(1, 1, 1), E = new THREE.Euler(), T1 = V3(), T2 = V3(), X = V3(), Y = V3(), Z = V3();
function groundOf(sea) {
    const g = sea.groundMesh ||= new THREE.PlaneGeometry(220, 232, 110, 116).rotateX(-PI / 2).translate(0, 0, -62), p = g.attributes.position;
    if (!g.userData.done) { for (let i = 0; i < p.count; i++) p.setY(i, sea.floorAt(p.getX(i), p.getZ(i))); g.computeVertexNormals(); g.userData.done = true; }
    return g;
}
const matrices = list => list.map(o => { E.set(o.lean, o.a, 0); return { m: new THREE.Matrix4().compose(V3(o.x, o.y, o.z), new THREE.Quaternion().setFromEuler(E), V3(o.s, o.sy, o.s)), x: o.x, y: o.y + o.sy / 2, z: o.z, r: o.sy }; });
const herd = (g, m, count, phases = i => i * 1.7) => {                     // 같은 모양 여럿 (물고기 떼)
    const c = g.clone(); c.setAttribute('aPh', new THREE.InstancedBufferAttribute(Float32Array.from({ length: count }, (_, i) => phases(i)), 1));
    const mesh = new THREE.InstancedMesh(c, m, count); mesh.frustumCulled = false; return mesh;
};
const crossed = (() => {                                                   // 해초: 판 두 장을 엇갈린 것
    const a = new THREE.PlaneGeometry(1, 1, 1, 6).translate(0, .5, 0).toNonIndexed(), b = a.clone().rotateY(PI / 2), g = new THREE.BufferGeometry();
    for (const n of ['position', 'uv']) { const x = a.attributes[n], y = b.attributes[n], f = new Float32Array(x.array.length * 2); f.set(x.array); f.set(y.array, x.array.length); g.setAttribute(n, new THREE.BufferAttribute(f, x.itemSize)); }
    const c = g.attributes.position.count, up = new Float32Array(c * 3); for (let i = 0; i < c; i++) up[i * 3 + 1] = 1;
    g.setAttribute('normal', new THREE.BufferAttribute(up, 3)); return g;
})();

/* 바다를 받아 입힘. live는 sea.live(n), subKey는 타는 잠수정. 다 받은 뒤에 한꺼번에 바꿈. 받는 사이에 wanted()가 거짓이 되면 (다른 바다를 고름) 그만둠 */
export async function dress(sea, live, subKey, wanted = () => true) {
    const L = LOOKS[sea.id], tint = TINT[sea.id] || {}, no = sea.index ? String(sea.index + 1) : '', v = { sea, root: new THREE.Group(), field: {}, fish: {}, big: {}, live };
    const fishes = inSea(sea.index).filter(k => KINDS[k].n), bigs = [...new Set(live.bigs.map(b => b.k))], fields = Object.keys(sea.place).filter(k => k !== 'kelp'), loots = [...new Set(live.loot.map(o => o.k))];
    const swim = k => ({ key: 'swim-' + k, vh: 'attribute float aPh;', v: MOVES[k], glow: GLOW[k] });
    const [sand, cliff, kelp, jellyMap, homeModel, subParts, ...rest] = await Promise.all([
        skin('sand' + no), skin('cliff' + no), sea.place.kelp ? skin('kelp') : null, skin('jelly'), model(sea.index ? 'bell' : 'boat', { glow: GLOW.bell * (sea.index ? 1 : 0) }), submarine(subKey),
        ...fields.map(k => model(k, { key: 'stone', f: NEAR(.6, 4.2), glow: GLOW[k] }, { color: tint[k] || '#ffffff' })), ...fishes.map(k => model(k, swim(k))), ...bigs.map(k => model(k, swim(k))),
        ...loots.map(k => model(KINDS[k].as || k, { key: 'loot', f: 'outgoingLight+=diffuseColor.rgb*.10;', glow: GLOW[k] })),
    ]);
    if (!wanted()) return;
    for (const x of [sand, cliff]) x.wrapS = x.wrapT = THREE.RepeatWrapping;
    // 바닥: 평평한 곳은 모래, 비탈은 바위. 불꽃 골짜기는 갈라진 틈으로 불빛
    v.root.add(new THREE.Mesh(groundOf(sea), wet(new THREE.MeshStandardMaterial({ map: sand, roughness: 1 }), {
        key: 'ground' + (L.heat ? 'h' : ''), u: { uCliff: { value: cliff } }, vh: 'varying vec3 vN;', v: 'vN=normal;', fh: 'varying vec3 vN; uniform sampler2D uCliff; float flat_;',
        map: `vec3 n_=normalize(vN); vec3 a_=texture2D(map,vW.xz*.125).rgb; float b_=texture2D(map,vW.zx*.021+.3).g; a_*=.62+b_*.62;
          vec3 c_=mix(texture2D(uCliff,vW.xy*.10).rgb,texture2D(uCliff,vW.zy*.10).rgb,smoothstep(.4,.6,abs(n_.x)/(abs(n_.x)+abs(n_.z)+.001)));
          flat_=smoothstep(.72,.88,n_.y+(b_-.5)*.25); diffuseColor.rgb*=mix(c_,a_,flat_);`,
        f: L.heat ? `{ float q_=min(texture2D(uNet,vW.xz*.045).r,texture2D(uNet,vW.zx*.061+.37).r); float m_=smoothstep(.10,.5,q_)*flat_*smoothstep(-15.,-24.,vW.y)*smoothstep(.30,.62,texture2D(uNet,vW.xz*.011+.2).r+.25);
          outgoingLight*=1.-m_*.6; outgoingLight+=vec3(1.,.26,.05)*m_*(1.35+.5*sin(uTime*.9+vW.x*.3+vW.z*.2)); }` : '',
    })));
    let at = 0;
    for (const k of fields) { const p = rest[at++], m = v.field[k] = new THREE.InstancedMesh(p.g, p.m, sea.place[k].length); m.frustumCulled = false; v.root.add(m); }
    if (sea.place.kelp) {
        if (!kelp.flipY) { kelp.flipY = true; kelp.needsUpdate = true; }
        const m = v.field.kelp = new THREE.InstancedMesh(crossed, wet(new THREE.MeshLambertMaterial({ map: kelp, alphaTest: .42, side: THREE.DoubleSide }), { key: 'kelp', f: NEAR(1, 6.5), v: 'float w_=position.y*position.y; float t_=uTime*.9+instanceMatrix[3].x*.35+instanceMatrix[3].z*.27; transformed.x+=sin(t_+position.y*2.6)*w_*.55; transformed.z+=cos(t_*.8+position.y*2.)*w_*.45;' }), sea.place.kelp.length);
        m.frustumCulled = false; v.root.add(m);
    }
    v.mats = {}; for (const k in v.field) v.mats[k] = sea.mats?.[k] || matrices(sea.place[k]); sea.mats = v.mats;
    for (const k of fishes) { const p = rest[at++]; v.root.add(v.fish[k] = herd(p.g, p.m, KINDS[k].n * KINDS[k].schools)); }
    for (const k of bigs) { const p = rest[at++]; v.root.add(v.big[k] = herd(p.g, p.m, live.bigs.filter(b => b.k === k).length, i => i * 2)); }
    v.lootOf = {}; for (const k of loots) v.lootOf[k] = rest[at++];
    { // 해파리: 어느 쪽에서 봐도 같은 모양이라 늘 카메라를 보는 비치는 판. 갓은 오므렸다 펴고 촉수는 흔들림
        if (!jellyMap.flipY) { jellyMap.flipY = true; jellyMap.needsUpdate = true; }
        const shine = sea.index > 1 ? 1.5 : 1.05;
        v.jelly = new THREE.InstancedMesh(new THREE.PlaneGeometry(jellyMap.image.width / jellyMap.image.height, 1, 10, 20), wet(new THREE.MeshBasicMaterial({ map: jellyMap, transparent: true, depthWrite: false, color: ['#ffffff', '#dff2ff', '#ffc9a0', '#a8fff0'][sea.index] }), {
            flat: true, key: 'jelly' + (sea.index > 1 ? 'g' : ''), v: 'float b_=sin(uTime*1.7+instanceMatrix[3].x); float u_=smoothstep(.02,.2,position.y); transformed.x*=1.+b_*.08*u_-b_*.06*(1.-u_); transformed.y+=b_*.025*u_; float w_=1.-smoothstep(-.4,.06,position.y); transformed.x+=sin(uTime*1.5+position.y*9.+instanceMatrix[3].z)*w_*.045;',
            f: `outgoingLight=diffuseColor.rgb*(.5+.5*exp(-max(0.,-vW.y)*uAbs*.6))*${shine}; float pd=length(vW-uPing.xyz)-uPing.w; outgoingLight+=vec3(.35,1.,.9)*exp(-pd*pd*.5)*uPingK*.55;` }), live.jelly.length);
        v.jelly.frustumCulled = false; v.jelly.renderOrder = 3; v.root.add(v.jelly);
    }
    // 돌아갈 곳: 산호 바다는 배, 깊은 바다는 줄에 매단 기지. 아래로 노란 빛기둥 (카메라가 기둥 안에 들면 사라짐)
    { const b = v.boat = new THREE.Mesh(homeModel.g, homeModel.m); b.scale.setScalar(sea.index ? 7 : 9); b.position.y = sea.index ? -3.4 : -1.3; v.root.add(b); }
    if (sea.index) { const c = new THREE.Mesh(new THREE.CylinderGeometry(.09, .09, 60, 6), wet(new THREE.MeshStandardMaterial({ color: '#7d8890', roughness: .7 }), { key: 'plain' })); c.position.y = 29.7; v.root.add(c); }
    v.home = new THREE.Mesh(new THREE.CylinderGeometry(4.6, 5.4, 26, 32, 1, true).translate(0, -13, 0), glsl('varying vec3 vW; varying vec2 vU; varying float vF; void main(){ vU=uv; vW=(modelMatrix*vec4(position,1.)).xyz; vec3 e=normalize(cameraPosition-vW); e.y*=.3; vF=abs(dot(normalize(normal),normalize(e))); gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }',
        'float a=pow(vU.y,1.5)*(1.-smoothstep(.8,1.,vU.y))*pow(vF,1.6)*(.8+.2*sin(vU.y*60.-uTime*3.)); a*=smoothstep(5.,13.,length(cameraPosition.xz)); gl_FragColor=vec4(vec3(1.,.72,.20)*a*.16*exp(-length(vW-cameraPosition)*uFog*.8),1.);', { clear: true, add: true, fh: 'varying vec2 vU; varying float vF;' }));
    v.home.renderOrder = 3; v.root.add(v.home);
    // 뜨거운 물기둥
    if (sea.vents.length) {
        const m = v.plume = new THREE.InstancedMesh(new THREE.CylinderGeometry(1.5, .55, 1, 12, 6, true).translate(0, .5, 0), glsl('varying vec3 vW; varying vec2 vU; varying float vF; uniform float uTime; void main(){ vU=uv; vec4 w=modelMatrix*instanceMatrix*vec4(position,1.); w.xz+=vec2(sin(uTime*1.3+w.y*.5+w.x),cos(uTime*1.1+w.y*.45+w.z))*uv.y*.7; vW=w.xyz; vec3 e=normalize(cameraPosition-vW); e.y*=.3; vF=abs(dot(normalize(mat3(instanceMatrix)*normal),normalize(e))); gl_Position=projectionMatrix*viewMatrix*w; }',
            'float n=net(vec2(vU.x*22.,vU.y*16.-uTime*5.))+net(vec2(vU.x*31.+5.,vU.y*9.-uTime*3.4)); float a=pow(vF,1.4)*(1.-vU.y)*(.35+n*1.1)*smoothstep(0.,.04,vU.y); vec3 c=mix(vec3(1.,.42,.10)*1.5,vec3(.20,.17,.17),smoothstep(.0,.55,vU.y)); gl_FragColor=vec4(veil(c),clamp(a,0.,.85));', { clear: true, fh: 'varying vec2 vU; varying float vF;' }), sea.vents.length);
        sea.vents.forEach((o, i) => m.setMatrixAt(i, MAT.compose(V3(o.x, o.y, o.z), Q.identity(), V3(o.r, o.h, o.r)))); m.frustumCulled = false; m.renderOrder = 4; v.root.add(m);
    }
    // 은은한 빛무리: 멈춘 것(굴뚝·수정·말미잘)과 움직이는 것(빛나는 물고기)
    {
        const moving = live.fish.filter(f => KINDS[f.k].glow), n = sea.glows.length + moving.length + 1, g = new THREE.BufferGeometry(), p = new Float32Array(n * 3), s = new Float32Array(n), c = new Float32Array(n * 3), k = new THREE.Color();
        const put = (i, x, y, z, size, color) => { p.set([x, y, z], i * 3); s[i] = size; k.set(color); c.set([k.r, k.g, k.b], i * 3); };
        sea.glows.forEach((o, i) => put(i, ...o)); moving.forEach((f, i) => put(sea.glows.length + i, 0, -99, 0, KINDS[f.k].len * 1.7, KINDS[f.k].glow));
        const legend = live.loot.at(-1); put(n - 1, legend.x, legend.y, legend.z, 9, ['#ffc84a', '#ffd76a', '#ff4a2a', '#5affea'][sea.index]);      // 전설의 보물은 멀리서도 반짝임
        g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('aS', new THREE.BufferAttribute(s, 1)); g.setAttribute('aC', new THREE.BufferAttribute(c, 3));
        const h = v.halo = new THREE.Points(g, glsl('attribute float aS; attribute vec3 aC; uniform float uPx,uTime; varying vec3 vW,vC; void main(){ vW=position; vC=aC*(.8+.2*sin(uTime*1.6+position.x)); vec4 m=viewMatrix*vec4(position,1.); gl_Position=projectionMatrix*m; gl_PointSize=min(uPx*aS/max(.4,-m.z),420.); }',
            'float r=length(gl_PointCoord-.5)*2.; float d=length(vW-cameraPosition); gl_FragColor=vec4(vC*pow(max(0.,1.-r),2.2)*.42*exp(-d*uFog*1.1)*smoothstep(2.,8.,d),1.);', { clear: true, add: true, u: { uPx: PX }, fh: 'varying vec3 vC;' }));
        h.frustumCulled = false; h.renderOrder = 5; v.moving = moving; v.root.add(h);
    }
    v.loot = []; v.root.add(v.sub = subParts.group); Object.assign(v, { prop: subParts.prop, beam: subParts.beam, subKey });

    if (view) shed(view);
    view = v; scene.add(v.root);
    ['uC0', 'uC1', 'uC2'].forEach((u, i) => U[u].value.set(L.c[i])); U.uGlow.value.set(L.glow); U.uAbs.value.set(...L.abs); U.uFog.value = L.fog; U.uAmb.value = L.amb; U.uCaus.value = L.caus; U.uHeat.value = L.heat; U.uShine.value = sea.index ? [1, .55, .10, .12][sea.index] : 1; SPARK.value = [0, .25, .5, 1][sea.index];
    sun.intensity = L.sun; hemi.intensity = L.sky; hemi.groundColor.set(L.ground); gl.toneMappingExposure = L.exp; v.lamp = L.lamp;
    top.visible = !sea.index; rays.userData.on = L.rays > 0; for (const r of rays.children) r.material.uniforms.uRay.value = L.rays;
    lay(live); cull();
}
function shed(v) {
    scene.remove(v.root);
    v.root.traverse(o => { if (o.isInstancedMesh) { o.dispose(); if (o.geometry.attributes.aPh) o.geometry.dispose(); } if (o.material) o.material.dispose(); });
    v.halo.geometry.dispose();
}
/* 이번 잠수의 보물을 놓음 */
export function lay(live) {
    const v = view; v.live = live;
    for (const g of v.loot) v.root.remove(g);
    v.loot = live.loot.map(o => { const p = v.lootOf[o.k], g = new THREE.Mesh(p.g, p.m); g.scale.setScalar(KINDS[o.k].len); g.position.set(o.x, o.y, o.z); g.rotation.set(o.tilt, o.a, o.tilt * .6); v.root.add(g); return g; });
    v.moving = live.fish.filter(f => KINDS[f.k].glow);
}
/* 다른 잠수정으로 갈아탐 */
export async function board(subKey) {
    const p = await submarine(subKey); if (!view) return;
    view.root.remove(view.sub); view.root.add(view.sub = p.group); Object.assign(view, { prop: p.prop, beam: p.beam, subKey });
}
/* 잠수정: AI가 만든 몸통 + 돌아가는 프로펠러(코드) + 전조등 불빛 */
const TRIM = { yellow: ['#d98f3d', '#5c6b72'], manta: ['#c9d2d8', '#222a3a'], whale: ['#e9eef2', '#4f7fa8'], brass: ['#d8a24a', '#7a4a24'] };
async function submarine(key) {
    const art = SUBS[key].art, body = await model(art, { own: true, key: 'own' }, { roughness: .42, metalness: key === 'brass' ? .35 : .15 }), size = { yellow: 2.7, manta: 3.7, whale: 3.1, brass: 3.3 }[key], [c0, c1] = TRIM[key];
    const group = new THREE.Group(), hull = new THREE.Mesh(body.g, body.m), metal = c => wet(new THREE.MeshStandardMaterial({ color: c, roughness: .5 }), { own: true, key: 'own0' });
    hull.rotation.y = PI; hull.scale.setScalar(size); group.add(hull);
    const [k, y, z, long] = { yellow: [1, -.08, 0, .5], manta: [.56, .07, .02, .5], whale: [1, -.085, -.12, .5], brass: [.55, -.38, -.5, .8] }[key];      // 프로펠러: 크기, 높이, 앞뒤, 축의 길이. 잠수정마다 꼬리 자리에 맞춤
    const back = body.g.userData[2] * size / 2, prop = new THREE.Group(), blade = new THREE.SphereGeometry(.5, 10, 6).scale(.30, 1, .09).translate(0, .42, 0), mb = metal(c0);
    for (let i = 0; i < 4; i++) { const b = new THREE.Mesh(blade, mb), a = new THREE.Group(); b.rotation.y = .5; a.rotation.z = i * PI / 2; a.add(b); prop.add(a); }
    prop.add(new THREE.Mesh(new THREE.SphereGeometry(.15, 12, 8), mb)); prop.scale.setScalar(.62); prop.position.z = .16;
    const ring = new THREE.Mesh(new THREE.TorusGeometry(.56, .075, 10, 28), metal(c1)), shaft = new THREE.Mesh(new THREE.CylinderGeometry(.09, .16, long / k, 10).rotateX(PI / 2), mb), tail = new THREE.Group(); ring.position.z = .14; shaft.position.z = .19 - long / k / 2;
    tail.scale.setScalar(k); tail.position.set(0, y, back + z); tail.add(prop, ring, shaft); group.add(tail);
    if (key === 'yellow') for (const a of [0, PI / 2, PI, -PI / 2]) { const f = new THREE.Mesh(new THREE.BoxGeometry(.07, .05, .42), metal(c1)); f.position.set(sin(a) * .56, cos(a) * .56, -.05); f.rotation.z = -a; tail.add(f); }
    const beam = new THREE.Mesh(new THREE.CylinderGeometry(.25, 3.4, 13, 24, 1, true).translate(0, -6.5, 0).rotateX(PI / 2), glsl('varying vec3 vW; varying vec2 vU; varying float vF; void main(){ vU=uv; vW=(modelMatrix*vec4(position,1.)).xyz; vec3 n=normalize(mat3(modelMatrix)*normal); vF=abs(dot(n,normalize(cameraPosition-vW))); gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }',
        'gl_FragColor=vec4(vec3(1.,.95,.8)*pow(vU.y,2.2)*pow(vF,1.6)*(1.-exp(-uK*.45))*.42,1.);', { clear: true, add: true, u: { uK: U.uLampK }, fh: 'varying vec2 vU; varying float vF; uniform float uK;' }));
    beam.position.z = -1; beam.renderOrder = 4; group.add(beam);
    return { group, prop, beam };
}

/* ───────── 매 순간 그리기 ───────── */
/* 보이는 것만 그림: 물이 흐려 62m 너머는 어차피 안 보임 */
const FAR = 62, fwd = V3(0, 0, -1), rel = V3();
function cull() {
    cam.getWorldDirection(fwd);
    for (const n in view.field) {
        const m = view.field[n]; let c = 0;
        for (const o of view.mats[n]) {
            rel.set(o.x - cam.position.x, o.y - cam.position.y, o.z - cam.position.z); const d = rel.length();
            if (d > (n === 'kelp' ? 46 : FAR) + o.r || d > o.r + 6 && rel.dot(fwd) < d * .35 - o.r) continue;
            m.setMatrixAt(c++, o.m);
        }
        m.count = c; m.instanceMatrix.needsUpdate = true;
    }
}
function aim(m, i, p, d, s, back) {                                        // 머리(-x)가 가는 쪽을 보게. back이면 거꾸로 (오징어가 다리를 앞으로 뻗어 달려듦)
    X.copy(d).normalize(); if (!back) X.negate(); Z.set(-X.z, 0, X.x).normalize(); Y.crossVectors(Z, X); if (Y.y < 0) { Y.negate(); Z.negate(); }
    MAT.makeBasis(X, Y, Z).scale(S.setScalar(s)).setPosition(p); m.setMatrixAt(i, MAT);
}
/* fish·bigs·jelly는 submarine.js가 움직인 것 (p 자리, v 가는 쪽), sub는 잠수정, title은 첫 화면인지 */
let cullT = 0;
export function draw(dt, t, { fish, bigs, jelly, loot, sub, nose, title, deep }) {
    const v = view; U.uTime.value = t; rise(dt, t);
    for (const f of fish) { const flat = KINDS[f.k].flat; T2.copy(f.v); T2.y *= flat ? 0 : .6; if (T2.lengthSq() < .01) T2.set(1, 0, 0); aim(v.fish[f.k], f.i, f.p, T2, f.gone >= 1 ? .0001 : f.s * (1 - f.gone)); }
    for (const k in v.fish) v.fish[k].instanceMatrix.needsUpdate = true;
    const n = {}; for (const b of bigs) { const i = n[b.k] = (n[b.k] ?? -1) + 1; aim(v.big[b.k], i, b.p, b.v, BIGS[b.k].len, b.k === 'gsquid' && b.mad > 0); } for (const k in v.big) v.big[k].instanceMatrix.needsUpdate = true;
    jelly.forEach((j, i) => { Q.setFromEuler(E.set(0, Math.atan2(cam.position.x - j.p.x, cam.position.z - j.p.z), sin(t * .5 + j.t) * .16, 'YXZ')); v.jelly.setMatrixAt(i, MAT.compose(j.p, Q, S.setScalar(j.s * 1.25))); E.order = 'XYZ'; });
    v.jelly.instanceMatrix.needsUpdate = true;
    loot.forEach((o, i) => { const g = v.loot[i]; if (!g || !o.gone) return; g.visible = o.gone < 1; g.position.lerp(sub.p, o.gone * .4); g.scale.setScalar(KINDS[o.k].len * (1 - o.gone)); });
    if (v.moving.length || loot.at(-1)?.gone) { const a = v.halo.geometry.attributes.position, s = v.sea.glows.length; v.moving.forEach((f, i) => a.setXYZ(s + i, f.p.x, f.gone ? -99 : f.p.y, f.p.z)); if (loot.at(-1)?.gone) a.setY(a.count - 1, -99); a.needsUpdate = true; }

    v.sub.position.copy(sub.p); v.sub.rotation.set(sub.pitch, sub.yaw, sub.roll, 'YXZ'); v.prop.rotation.z += dt * (3 + sub.go * 26);
    U.uSub.value.copy(sub.p); U.uLampP.value.copy(sub.p).addScaledVector(nose, 1.1); U.uLampD.value.copy(nose);
    const dark = step(10, 40, deep); U.uLampK.value = v.lamp[0] + dark * (v.lamp[1] - v.lamp[0]); v.beam.visible = v.sea.index > 0 || dark > .02; v.home.visible = !title;
    if (!v.sea.index) { v.boat.position.y = -1.3 + sin(t * .8) * .15; v.boat.rotation.z = sin(t * .7) * .03; } else v.boat.rotation.y = sin(t * .13) * .5;
    if (rays.visible = rays.userData.on && cam.position.y > -34) for (const r of rays.children) {
        const u = r.userData, rx = Math.round((cam.position.x - u.x) / 46) * 46 + u.x - SUN.x * 14, rz = Math.round((cam.position.z - u.z) / 46) * 46 + u.z - SUN.z * 14, long = 4 - max(-30, v.sea.floorAt(rx, rz));      // 햇살은 바닥에 닿기 전에 사라짐
        r.position.set(rx, 4 - long / 2, rz); r.scale.set(u.w, long, 1); r.rotation.set(0, Math.atan2(cam.position.x - rx, cam.position.z - rz), .3);
    }
    PX.value = HH * dpr * .5 / Math.tan(cam.fov * PI / 360);
    if ((cullT -= dt) <= 0) { cullT = .12; cull(); }
    gl.render(scene, cam);
}
/* 화면 위의 자리 (글자와 표시를 얹을 곳). 뒤에 있으면 null */
export function onScreen(p) { T1.copy(p).project(cam); return T1.z < 1 ? { x: (T1.x * .5 + .5) * W, y: (.5 - T1.y * .5) * HH } : null; }
export const ping = { at(p) { U.uPing.value.set(p.x, p.y, p.z, 0); }, spread(r, k) { U.uPing.value.w = r; U.uPingK.value = k; } };
