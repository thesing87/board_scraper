// 시안 '심해 잠수정': 한 손가락으로 모는 3D 잠수. 그림(모양·색)은 세 그림체가 따로 있고 규칙과 자리는 같음
// 좌표는 m, 수면이 y = 0, 배는 (0, 0), 앞쪽(-z)으로 갈수록 깊어짐
import * as THREE from './three.module.min.js';

const $ = id => document.getElementById(id), { sin, cos, min, max, abs, PI, hypot, exp } = Math;
const clamp = (v, a, b) => v < a ? a : v > b ? b : v, lerp = (a, b, t) => a + (b - a) * t;
const step = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
function rng(s) { return () => ((s = Math.imul(s ^ s >>> 15, 1 | s) + 0x6D2B79F5 | 0, s ^ s >>> 14) >>> 0) / 4294967296; }
const V3 = (x, y, z) => new THREE.Vector3(x, y, z);

// ───────── 그림체 셋 ─────────
const STYLES = {
  r: { name: '실사풍', c: ['#5cc3cf', '#0b6484', '#01101c'], glow: '#d8fff4', abs: [.050, .013, .008], fog: .024, amb: 1.25, caus: 1.5, sun: 2.6, sky: 1.5, tone: THREE.ACESFilmicToneMapping, exp: 1.12 },
  s: { name: '장난감풍', c: ['#a9ecea', '#46b3d6', '#23428c'], glow: '#fffbe0', abs: [.020, .007, .003], fog: .020, amb: 1.0, caus: .75, sun: 1.9, sky: 1.7, tone: THREE.NeutralToneMapping, exp: 1.0 },
  t: { name: '만화풍', c: ['#4fdccb', '#1287b0', '#0c1b56'], glow: '#fff6c8', abs: [.030, .010, .004], fog: .021, amb: 1.05, caus: 1.0, sun: 2.4, sky: 1.4, tone: THREE.NeutralToneMapping, exp: 1.05 },
};

// ───────── 바다 바닥 ─────────
const hash = (x, z) => { const s = sin(x * 127.1 + z * 311.7) * 43758.5453; return s - Math.floor(s); };
function noise(x, z) {
  const i = Math.floor(x), j = Math.floor(z), u = step(0, 1, x - i), v = step(0, 1, z - j);
  return lerp(lerp(hash(i, j), hash(i + 1, j), u), lerp(hash(i, j + 1), hash(i + 1, j + 1), u), v) * 2 - 1;
}
const WRECK = { x: -34, z: -80 }, TRENCH = { x: 24, z: -128 };
function floorAt(x, z) {
  const w = noise(x * .03 + 7, z * .03) * 9;                                         // 절벽 선이 구불구불하게
  let d = 12 + 15 * step(8, -58, z + w) + 12 * step(-62, -76, z + w) + 24 * step(-98, -114, z + w * 1.3);
  d += noise(x * .045, z * .045) * 3.2 + noise(x * .11 + 40, z * .11) * 1.1;
  const k = step(17, 8, hypot(x - WRECK.x, z - WRECK.z)); d = lerp(d, 39, k);
  const edge = max(step(74, 100, abs(x)), step(24, 46, z), step(-150, -172, z));      // 가장자리는 벽
  return -lerp(d, 2, edge);
}
const slope = (x, z) => hypot(floorAt(x + 1, z) - floorAt(x - 1, z), floorAt(x, z + 1) - floorAt(x, z - 1)) / 2;

// ───────── 놓는 것 (자리는 늘 같음) ─────────
const place = { rock: [], spire: [], coral1: [], coral2: [], kelp: [] }, solid = [];
{
  const r = rng(20261224), spot = (n, lo, hi, f, steep = .55) => {
    let left = n, guard = n * 60;
    while (left && guard--) {
      const x = (r() - .5) * 176, z = 30 - r() * 184, y = floorAt(x, z);
      if (-y < lo || -y > hi || slope(x, z) > steep || hypot(x, z) < 9 || hypot(x - WRECK.x, z - WRECK.z) < 15) continue;
      if (f(x, y, z) !== false) left--;
    }
  };
  const put = (k, x, y, z, s, sy = s) => place[k].push({ x, y, z, s, sy, a: r() * PI * 2 });
  spot(46, 9, 66, (x, y, z) => { const s = 1.8 + r() * r() * 5; put('rock', x, y - s * .14, z, s); solid.push([x, y + s * .22, z, s * .43]); }, .9);
  spot(20, 18, 66, (x, y, z) => { const s = 8 + r() * 9; put('spire', x, y - s * .05, z, s); for (let i = 0; i < 4; i++) solid.push([x, y + s * (.12 + i * .22), z, s * (.23 - i * .045)]); }, .9);
  spot(26, 11, 34, (x, y, z) => {                                                    // 산호는 모여 자람
    for (let i = 0; i < 5; i++) {
      const a = r() * PI * 2, d = i ? 1.4 + r() * 3.4 : 0, px = x + cos(a) * d, pz = z + sin(a) * d, py = floorAt(px, pz), s = 1.1 + r() * 1.7;
      put(r() < .5 ? 'coral1' : 'coral2', px, py - .12, pz, s); if (s > 2) solid.push([px, py + s * .3, pz, s * .3]);
    }
  });
  spot(34, 10, 30, (x, y, z) => {
    for (let i = 0; i < 6; i++) { const px = x + (r() - .5) * 5, pz = z + (r() - .5) * 5, s = 3.2 + r() * 4.6; put('kelp', px, floorAt(px, pz) - .1, pz, .9 + r() * .4, s); }
  });
  for (const [t, u, h, R] of [[-8, 0, 2.6, 3], [-4, 0, 2.6, 3.6], [0, 0, 2.2, 3.4], [4, 0, 2.6, 3.6], [8, 0, 3, 3]]) solid.push([WRECK.x + t * cos(.5) + u, -39 + h, WRECK.z - t * sin(.5), R]);
}
const hit = (p, R) => {                                                              // 바위·바닥에 부딪히면 밖으로 밀어냄. 부딪힌 세기를 돌려줌
  let bump = 0; const y = floorAt(p.x, p.z) + R;
  if (p.y < y) { bump = y - p.y; p.y = y; }
  for (const [x, sy, z, r] of solid) {
    const dx = p.x - x, dy = p.y - sy, dz = p.z - z, d = hypot(dx, dy, dz), m = r + R;
    if (d < m && d > .001) { const k = (m - d) / d; p.x += dx * k; p.y += dy * k; p.z += dz * k; bump = max(bump, m - d); }
  }
  return bump;
};

function clearView(p, c) {                                                             // 잠수정과 카메라 사이에 바위가 끼면 카메라를 바위 앞으로 당김
  const x = c.x - p.x, y = c.y - p.y, z = c.z - p.z, L = hypot(x, y, z); let k = 1;
  for (const [sx, sy, sz, r] of solid) {
    const ax = sx - p.x, ay = sy - p.y, az = sz - p.z, R = r * .92, t = (ax * x + ay * y + az * z) / L; if (t <= 0 || t > L + R) continue;
    const q = ax * ax + ay * ay + az * az - t * t, e = q < R * R ? t - Math.sqrt(R * R - q) : 99; if (e > .4) k = min(k, max(.6, (e - .4) / L));
  }
  if (k < 1) c.set(p.x + x * k, p.y + y * k + (1 - k) * .9, p.z + z * k);
}

// ───────── 규칙 ─────────
const KINDS = {
  clown: { name: '흰동가리', pay: 8, len: 1.0, n: 10, schools: 3, lo: 11, hi: 26, v: 2.4 },
  tang: { name: '블루탱', pay: 12, len: 1.15, n: 9, schools: 3, lo: 16, hi: 36, v: 3.1 },
  puffer: { name: '복어', pay: 22, len: 1.3, n: 4, schools: 3, lo: 24, hi: 44, v: 1.7 },
  vase: { name: '옛 항아리', pay: 35, len: 1.7 }, chest: { name: '보물 상자', pay: 90, len: 2.1 }, mask: { name: '황금 가면', pay: 300, len: 2.6 },
};
const UP = {
  air: { name: '산소통', cost: [60, 150], v: [75, 100, 130], say: v => `${v}초` },
  bag: { name: '짐칸', cost: [50, 130], v: [6, 9, 12], say: v => `${v}칸` },
  engine: { name: '엔진', cost: [70, 160], v: [7, 8.6, 10.4], say: v => `${v.toFixed(1)}m/초` },
  hull: { name: '선체', cost: [90, 240], v: [32, 48, 72], say: v => `${v}m까지` },
};
const SAVE = 'sub-mock-1', fresh = () => ({ coins: 0, lv: { air: 0, bag: 0, engine: 0, hull: 0 }, dives: 0, found: {}, style: 'r', won: false, mute: false });
let me = fresh();
try { me = { ...me, ...JSON.parse(localStorage.getItem(SAVE) || '{}') }; } catch { /* 저장이 막힌 곳에서는 그때그때만 */ }
const keep = () => { try { localStorage.setItem(SAVE, JSON.stringify(me)); } catch { /* 위와 같음 */ } };
const stat = k => UP[k].v[me.lv[k]];

// ───────── 화면 ─────────
const cv = $('cv'), gl = new THREE.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: 'high-performance' });
gl.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(66, 1, .2, 420);
const hemi = new THREE.HemisphereLight('#ffffff', '#5b7f86', 1.5), sun = new THREE.DirectionalLight('#ffffff', 2.4);
const SUN = V3(.32, .86, -.4).normalize(); sun.position.copy(SUN); scene.add(hemi, sun);
let dpr = min(devicePixelRatio || 1, 2), W = 1, HH = 1;
function resize() {
  const b = $('stage').getBoundingClientRect(); W = max(1, b.width); HH = max(1, b.height);
  gl.setPixelRatio(dpr); gl.setSize(W, HH, false); cam.aspect = W / HH; cam.fov = clamp(50 + 20 / cam.aspect, 58, 78); cam.updateProjectionMatrix();
}
new ResizeObserver(resize).observe($('stage'));

// 모든 물체가 함께 쓰는 물빛: 깊을수록 붉은빛부터 사라지고, 전조등을 비추면 제 색이 돌아옴
const C = () => ({ value: new THREE.Color() });
const U = {
  uTime: { value: 0 }, uC0: C(), uC1: C(), uC2: C(), uGlow: C(), uSun: { value: SUN }, uAbs: { value: V3(0, 0, 0) }, uFog: { value: .02 }, uAmb: { value: 1 }, uCaus: { value: 1 },
  uSub: { value: V3(0, 0, 0) }, uLampP: { value: V3(0, 0, 0) }, uLampD: { value: V3(0, 0, -1) }, uLampK: { value: 1 }, uPing: { value: new THREE.Vector4(0, 0, 0, 0) }, uPingK: { value: 0 }, uNet: { value: causticMap() },
};
const WATER = `
uniform vec3 uC0,uC1,uC2,uGlow,uSun,uAbs,uSub,uLampP,uLampD; uniform float uTime,uFog,uAmb,uCaus,uLampK,uPingK; uniform vec4 uPing; uniform sampler2D uNet; varying vec3 vW;
vec3 water(vec3 d){ float h=-cameraPosition.y-d.y*26.; vec3 c=mix(uC0,uC1,smoothstep(-18.,20.,h)); c=mix(c,uC2,smoothstep(12.,64.,h));
  float s=max(0.,dot(d,uSun)); return c+uGlow*(pow(s,5.)*.22+pow(s,48.)*.4)*exp(cameraPosition.y*.05); }
float net(vec2 p){ return min(texture2D(uNet,p*.075+uTime*vec2(.013,.009)).r,texture2D(uNet,p*.091-uTime*vec2(.011,-.014)).r); }
vec3 veil(vec3 c){ vec3 v=vW-cameraPosition; float d=length(v); return mix(c,water(v/d),1.-exp(-pow(d*uFog,1.5))); }`;
const LIT = own => `{ vec3 nw=inverseTransformDirection(normal,viewMatrix); float dep=max(0.,-vW.y); vec3 ab=exp(-dep*uAbs);
  ${own ? 'float sh=0.;' : 'vec2 sd=vW.xz-uSub.xz; float hh=uSub.y-vW.y; float sh=hh>0.?exp(-dot(sd,sd)/(1.4+hh*.5))*exp(-hh*.1)*.6:0.;'}
  outgoingLight*=ab*(1.-sh)*uAmb; outgoingLight+=diffuseColor.rgb*ab*net(vW.xz+vW.y*.4)*clamp(nw.y*1.3,0.,1.)*uCaus*exp(-dep*.05);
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
      .replace('#include <opaque_fragment>', `${o.flat ? '' : LIT(o.own)}\n${o.f || ''}\noutgoingLight=veil(outgoingLight);\n#include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => o.key || 'wet';
  return m;
}
function causticMap() {                                                               // 물결 무늬: 이어 붙는 256 그림 하나를 두 번 겹쳐 움직임
  const n = 256, d = new Uint8Array(n * n), T = PI * 2;
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const px = x / n * T - 250, py = y / n * T - 250; let ix = px, iy = py, c = 1;
    for (let k = 1; k <= 4; k++) { const t = 3.2 * (1 - 3.5 / k), a = px + cos(t - ix) + sin(t + iy), b = py + sin(t - iy) + cos(t + ix); ix = a; iy = b; c += 1 / hypot(px / (sin(ix + t) / .005), py / (cos(iy + t) / .005)); }
    d[y * n + x] = clamp(Math.pow(abs(1.17 - Math.pow(c / 4, 1.4)), 8), 0, 1) * 255;
  }
  const t = new THREE.DataTexture(d, n, n, THREE.RedFormat); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.needsUpdate = true; return t;
}
const glsl = (v, f, o = {}) => new THREE.ShaderMaterial({ uniforms: { ...U, ...o.u }, vertexShader: v, fragmentShader: `${WATER}\n${o.fh || ''}\nvoid main(){ ${f}\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}`, transparent: !!o.clear, depthWrite: !o.clear, side: o.side ?? THREE.DoubleSide, blending: o.add ? THREE.AdditiveBlending : THREE.NormalBlending });

// 먼 물 · 수면 · 빛줄기 · 떠다니는 알갱이 (그림체와 상관없이 하나씩)
const dome = new THREE.Mesh(new THREE.SphereGeometry(300, 24, 16), glsl('varying vec3 vW; void main(){ vW=position+cameraPosition; gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }', 'gl_FragColor=vec4(water(normalize(vW-cameraPosition)),1.);'));
dome.frustumCulled = false; dome.renderOrder = -2; dome.material.depthWrite = false; scene.add(dome);
const top = new THREE.Mesh(new THREE.PlaneGeometry(460, 460).rotateX(PI / 2), glsl('varying vec3 vW; void main(){ vW=(modelMatrix*vec4(position,1.)).xyz; gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }', `
  vec3 v=vW-cameraPosition; float d=length(v); v/=d; float w=net(vW.xz*1.7)*.8+net(vW.zx*.6+9.)*.8; float hole=smoothstep(.62,.80,abs(v.y)+w*.12);
  vec3 c=mix(uC1*.9,uC0*1.5+uGlow*.35,hole)+uGlow*w*(.25+hole*.5); gl_FragColor=vec4(mix(c,water(v),1.-exp(-pow(d*uFog*.8,1.5))),1.);`));
scene.add(top);
const rays = new THREE.Group(); rays.renderOrder = 5;
for (let i = 0; i < 6; i++) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), glsl('varying vec3 vW; varying vec2 vU; void main(){ vU=uv; vW=(modelMatrix*vec4(position,1.)).xyz; gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }',
    'float a=sin(vU.x*3.1416); a*=a*smoothstep(0.,.6,vU.y)*(1.-smoothstep(.6,1.,vU.y))*1.1*(.6+.4*sin(uTime*.5+uSeed*5.)); float d=length(vW-cameraPosition); a*=smoothstep(3.,14.,d)*exp(-d*uFog*1.3); gl_FragColor=vec4(uGlow*a*.17,1.);', { clear: true, add: true, u: { uSeed: { value: i } }, fh: 'varying vec2 vU; uniform float uSeed;' }));
  m.userData = { x: (hash(i, 3) - .5) * 46, z: (hash(i, 8) - .5) * 46, w: 2.4 + hash(i, 5) * 4 }; rays.add(m);
}
scene.add(rays);
function dust(n, box, size, fragment, extra) {
  const g = new THREE.BufferGeometry(), a = new Float32Array(n * 3), r = rng(n); for (let i = 0; i < a.length; i++) a[i] = r() * box;
  g.setAttribute('position', new THREE.BufferAttribute(a, 3));
  const p = new THREE.Points(g, glsl(`uniform float uTime; varying vec3 vW; uniform float uPx; void main(){ vec3 q=position+vec3(sin(uTime*.2+position.y)*.6,${extra},cos(uTime*.17+position.x)*.6); vec3 c=cameraPosition; vW=mod(q-c+${box / 2}.,${box}.)-${box / 2}.+c;
    vec4 m=viewMatrix*vec4(vW,1.); gl_Position=projectionMatrix*m; gl_PointSize=uPx*${size}/max(.4,-m.z); if(vW.y>-.2) gl_Position=vec4(2.,2.,2.,1.); }`, fragment, { clear: true, u: { uPx: PX } }));
  p.frustumCulled = false; p.renderOrder = 6; return p;
}
const PX = { value: 800 };
scene.add(dust(320, 30, '.045', 'float r=length(gl_PointCoord-.5); float d=length(vW-cameraPosition); gl_FragColor=vec4(mix(uC0,vec3(1.),.6),smoothstep(.5,.1,r)*.5*exp(-d*.09));', '-uTime*.12'));

// 공기 방울 (잠수정 뒤 · 물고기를 잡을 때)
const BN = 90, bub = { p: new Float32Array(BN * 3), s: new Float32Array(BN), v: [], t: new Float32Array(BN), i: 0 };
const bg = new THREE.BufferGeometry(); bg.setAttribute('position', new THREE.BufferAttribute(bub.p, 3)); bg.setAttribute('aS', new THREE.BufferAttribute(bub.s, 1));
const bubbles = new THREE.Points(bg, glsl('attribute float aS; uniform float uPx; varying vec3 vW; void main(){ vW=position; vec4 m=viewMatrix*vec4(position,1.); gl_Position=projectionMatrix*m; gl_PointSize=uPx*aS/max(.4,-m.z); }',
  'vec2 q=gl_PointCoord-.5; float r=length(q); if(r>.5) discard; float e=smoothstep(.28,.48,r); float s=smoothstep(.14,.05,length(q+vec2(.15,.16))); gl_FragColor=vec4(veil(mix(uC0,vec3(1.),.55)),.15+e*.55+s*.8);', { clear: true, u: { uPx: PX } }));
bubbles.frustumCulled = false; bubbles.renderOrder = 7; scene.add(bubbles);
for (let i = 0; i < BN; i++) bub.v.push(V3(0, 0, 0));
function blow(p, n, spread = .3, s = .12) { while (n-- > 0) { const i = bub.i = (bub.i + 1) % BN; bub.p[i * 3] = p.x + (Math.random() - .5) * spread; bub.p[i * 3 + 1] = p.y + (Math.random() - .5) * spread; bub.p[i * 3 + 2] = p.z + (Math.random() - .5) * spread; bub.s[i] = s * (.5 + Math.random()); bub.t[i] = 1.6 + Math.random(); bub.v[i].set((Math.random() - .5) * .8, 1.2 + Math.random(), (Math.random() - .5) * .8); } }

// ───────── 그림체 하나를 받아 옷 입히기 ─────────
const kits = {}, tl = new THREE.TextureLoader(), again = async (f, n = 3) => { for (; ;) try { return await f(); } catch (e) { if (!--n) throw e; await new Promise(r => setTimeout(r, 600)); } };
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
function geometry(d) {
  const g = new THREE.BufferGeometry(), at = (k, T, w) => { const b = bytes(d[k]); return new THREE.BufferAttribute(new T(b.buffer), w, true); };
  g.setAttribute('position', at('p', Int16Array, 3)); g.setAttribute('normal', at('n', Int8Array, 3)); g.setAttribute('uv', at('u', Uint16Array, 2)); g.setIndex(new THREE.BufferAttribute(new Uint16Array(bytes(d.i).buffer), 1));
  g.scale(32767 / 32000, 32767 / 32000, 32767 / 32000); g.userData = d.size; g.computeBoundingSphere(); return g;
}
function kit(s) {
  return kits[s] ||= (async () => {
    const tex = async (k, color = true) => { const t = await again(() => tl.loadAsync(`./${s}/${k}.webp`)); t.flipY = false; if (color) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t; };
    const names = ['subf', 'clown', 'tang', 'puffer', 'shark', 'jelly', 'rock', 'spire', 'coral1', 'coral2', 'chest', 'vase', 'mask', 'wreck', 'boat'], bumps = s === 'r' ? ['subf', 'wreck', 'rock', 'spire'] : [];
    const [m, sand, cliff, kelp, ...t] = await Promise.all([again(() => fetch(`./m_${s}.json`).then(r => { if (!r.ok) throw Error(r.status); return r.json(); })), tex('sand'), tex('cliff'), tex('kelp'), ...names.map(n => tex(n)), ...bumps.map(n => tex(n + '_n', false))]);
    for (const x of [sand, cliff]) x.wrapS = x.wrapT = THREE.RepeatWrapping; kelp.flipY = true; kelp.needsUpdate = true;
    const g = {}, map = {}, bump = {}; names.forEach((n, i) => { g[n] = n === 'jelly' ? new THREE.PlaneGeometry(t[i].image.width / t[i].image.height, 1, 10, 20) : geometry(m[n]); map[n] = t[i]; }); map.jelly.flipY = true; bumps.forEach((n, i) => { bump[n] = t[names.length + i]; });
    return { g, map, bump, sand, cliff, kelp };
  })().catch(e => { delete kits[s]; throw e; });
}
const NEAR = (a, b) => `if(fract(dot(floor(gl_FragCoord.xy),vec2(.754877,.569840)))>smoothstep(${a.toFixed(1)},${b.toFixed(1)},length(vW-cameraPosition))) discard;`;   // 카메라에 바짝 붙은 것은 성기게 비침
let ramp = null;
const paint = (s, k, n, o = {}, p = {}) => {
  if (s === 't') { ramp ||= Object.assign(new THREE.DataTexture(new Uint8Array([120, 190, 255, 255]), 4, 1, THREE.RedFormat), { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, needsUpdate: true }); return wet(new THREE.MeshToonMaterial({ map: k.map[n], gradientMap: ramp, ...p }), o); }
  return wet(new THREE.MeshStandardMaterial({ map: k.map[n], normalMap: k.bump[n] || null, roughness: s === 's' ? .55 : .85, metalness: 0, ...p }), { ...o, key: (o.key || 'wet') + (k.bump[n] ? 'n' : '') });
};
const line = (geo, w) => new THREE.Mesh(geo, wet(new THREE.MeshBasicMaterial({ color: '#0a1a33', side: THREE.BackSide }), { flat: true, key: 'line' + w, v: `transformed+=normal*${w};`, f: 'outgoingLight*=exp(-max(0.,-vW.y)*uAbs);' }));

let view = null;                                                                      // 지금 옷: {root, sub, prop, fish, ...}
const MAT = new THREE.Matrix4(), Q = new THREE.Quaternion(), P = V3(0, 0, 0), S = V3(1, 1, 1), E = new THREE.Euler();
const mats = {}; for (const k in place) mats[k] = place[k].map(o => { E.set(0, o.a, 0); return { m: new THREE.Matrix4().compose(V3(o.x, o.y, o.z), new THREE.Quaternion().setFromEuler(E), V3(o.s, o.sy, o.s)), x: o.x, y: o.y + o.sy / 2, z: o.z, r: o.sy }; });
const ground = (() => {
  const nx = 110, nz = 116, g = new THREE.PlaneGeometry(220, 232, nx, nz).rotateX(-PI / 2).translate(0, 0, -62), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) p.setY(i, floorAt(p.getX(i), p.getZ(i)));
  g.computeVertexNormals(); return g;
})();
async function dress(s) {
  const k = await kit(s), L = STYLES[s], v = { root: new THREE.Group(), fish: {}, field: {}, s };
  ['uC0', 'uC1', 'uC2'].forEach((u, i) => U[u].value.set(L.c[i])); U.uGlow.value.set(L.glow); U.uAbs.value.set(...L.abs); U.uFog.value = L.fog; U.uAmb.value = L.amb; U.uCaus.value = L.caus;
  sun.intensity = L.sun; hemi.intensity = L.sky; gl.toneMapping = L.tone; gl.toneMappingExposure = L.exp;
  // 바닥: 평평한 곳은 모래, 비탈은 바위
  v.root.add(new THREE.Mesh(ground, wet(s === 't' ? new THREE.MeshToonMaterial({ map: k.sand, gradientMap: null }) : new THREE.MeshStandardMaterial({ map: k.sand, roughness: 1 }), {
    key: 'ground', u: { uCliff: { value: k.cliff } }, vh: 'varying vec3 vN;', v: 'vN=normal;', fh: 'varying vec3 vN; uniform sampler2D uCliff;',
    map: `vec3 n_=normalize(vN); vec3 a_=texture2D(map,vW.xz*.125).rgb; float b_=texture2D(map,vW.zx*.021+.3).g; a_*=.62+b_*.62;
      vec3 c_=mix(texture2D(uCliff,vW.xy*.10).rgb,texture2D(uCliff,vW.zy*.10).rgb,smoothstep(.4,.6,abs(n_.x)/(abs(n_.x)+abs(n_.z)+.001)));
      diffuseColor.rgb*=mix(c_,a_,smoothstep(.72,.88,n_.y+(b_-.5)*.25));` })));
  for (const n of ['rock', 'spire', 'coral1', 'coral2']) { const m = new THREE.InstancedMesh(k.g[n], paint(s, k, n, { key: 'stone', f: NEAR(.6, 4.2) }), mats[n].length); m.frustumCulled = false; v.field[n] = m; v.root.add(m); }
  const leaf = new THREE.PlaneGeometry(1, 1, 1, 6).translate(0, .5, 0), cross = new THREE.BufferGeometry();
  { const a = leaf.toNonIndexed(), b = a.clone().rotateY(PI / 2); for (const n of ['position', 'uv']) { const x = a.attributes[n], y = b.attributes[n], f = new Float32Array(x.array.length * 2); f.set(x.array); f.set(y.array, x.array.length); cross.setAttribute(n, new THREE.BufferAttribute(f, x.itemSize)); }
    const c = cross.attributes.position.count, up = new Float32Array(c * 3); for (let i = 0; i < c; i++) up[i * 3 + 1] = 1; cross.setAttribute('normal', new THREE.BufferAttribute(up, 3)); }
  { const m = new THREE.InstancedMesh(cross, wet(new THREE.MeshLambertMaterial({ map: k.kelp, alphaTest: .42, side: THREE.DoubleSide }), { key: 'kelp', f: NEAR(1, 6.5), v: 'float w_=position.y*position.y; float t_=uTime*.9+instanceMatrix[3].x*.35+instanceMatrix[3].z*.27; transformed.x+=sin(t_+position.y*2.6)*w_*.55; transformed.z+=cos(t_*.8+position.y*2.)*w_*.45;' }), mats.kelp.length); m.frustumCulled = false; v.field.kelp = m; v.root.add(m); }
  // 물고기: 몸을 좌우로 흔드는 것은 그래픽카드가 함 (그림이 왼쪽을 봐서 머리가 -x)
  const swim = (amp, speed) => ({ key: 'swim' + amp, vh: 'attribute float aPh;', v: `float k_=clamp(position.x+.5,0.,1.); transformed.z+=sin(uTime*${speed}+aPh-k_*4.2)*k_*k_*${amp};` });
  for (const n of ['clown', 'tang', 'puffer']) {
    const c = KINDS[n].n * KINDS[n].schools, g = k.g[n].clone(), ph = new Float32Array(c); for (let i = 0; i < c; i++) ph[i] = i * 1.7; g.setAttribute('aPh', new THREE.InstancedBufferAttribute(ph, 1));
    const m = new THREE.InstancedMesh(g, paint(s, k, n, swim(n === 'puffer' ? '.07' : '.15', n === 'puffer' ? '7.' : '9.')), c); m.frustumCulled = false; v.fish[n] = m; v.root.add(m);
  }
  { const g = k.g.shark.clone(); g.setAttribute('aPh', new THREE.InstancedBufferAttribute(new Float32Array([0, 2]), 1)); v.shark = new THREE.InstancedMesh(g, paint(s, k, 'shark', swim('.13', '3.2')), 2); v.shark.frustumCulled = false; v.root.add(v.shark); }
  // 해파리: 어느 쪽에서 봐도 같은 모양이라 늘 카메라를 보는 비치는 판. 갓은 오므렸다 펴고 촉수는 흔들림
  { v.jelly = new THREE.InstancedMesh(k.g.jelly, wet(new THREE.MeshBasicMaterial({ map: k.map.jelly, transparent: true, depthWrite: false }), { flat: true, key: 'jelly', v: 'float b_=sin(uTime*1.7+instanceMatrix[3].x); float u_=smoothstep(.02,.2,position.y); transformed.x*=1.+b_*.08*u_-b_*.06*(1.-u_); transformed.y+=b_*.025*u_; float w_=1.-smoothstep(-.4,.06,position.y); transformed.x+=sin(uTime*1.5+position.y*9.+instanceMatrix[3].z)*w_*.045;', f: 'outgoingLight=diffuseColor.rgb*(.5+.5*exp(-max(0.,-vW.y)*uAbs*.6))*1.05; float pd=length(vW-uPing.xyz)-uPing.w; outgoingLight+=vec3(.35,1.,.9)*exp(-pd*pd*.5)*uPingK*.55;' }), jelly.length); v.jelly.frustumCulled = false; v.jelly.renderOrder = 3; v.root.add(v.jelly); }
  // 보물은 하나씩 (잡으면 하나씩 사라짐)
  v.loot = loot.map(o => {
    const g = new THREE.Group(); g.add(new THREE.Mesh(k.g[o.k], paint(s, k, o.k, { key: 'loot', f: 'outgoingLight+=diffuseColor.rgb*.10;' }))); if (s === 't') g.add(line(k.g[o.k], '.012'));
    g.scale.setScalar(KINDS[o.k].len); g.position.copy(o.p); g.rotation.set(o.tilt, o.a, o.tilt * .6); v.root.add(g); return g;
  });
  { const w = new THREE.Mesh(k.g.wreck, paint(s, k, 'wreck')); w.scale.setScalar(24); w.position.set(WRECK.x, -39.9, WRECK.z); w.rotation.y = .5 + (k.g.wreck.userData[2] > k.g.wreck.userData[0] ? PI / 2 : 0); v.root.add(w); }
  { const b = v.boat = new THREE.Mesh(k.g.boat, paint(s, k, 'boat')); b.scale.setScalar(9); b.position.y = -1.3; v.root.add(b); }
  // 잠수정: AI 몸통 + 돌아가는 프로펠러(코드) + 전조등 불빛
  const sub = v.sub = new THREE.Group(), body = new THREE.Mesh(k.g.subf, paint(s, k, 'subf', { own: true, key: 'own' }, s === 'r' ? { roughness: .42, metalness: .15 } : {})); body.rotation.y = PI; body.scale.setScalar(2.7); sub.add(body);
  if (s === 't') { const l = line(k.g.subf, '.010'); l.rotation.y = PI; l.scale.setScalar(2.7); sub.add(l); }
  const back = k.g.subf.userData[2] * 1.35, metal = (c, r = .5) => wet(s === 't' ? new THREE.MeshToonMaterial({ color: c }) : new THREE.MeshStandardMaterial({ color: c, roughness: r }), { own: true, key: 'own0' });
  const prop = v.prop = new THREE.Group(), blade = new THREE.SphereGeometry(.5, 10, 6).scale(.30, 1, .09).translate(0, .42, 0), mb = metal(s === 's' ? '#ff9a7a' : '#d98f3d');
  for (let i = 0; i < 4; i++) { const b = new THREE.Mesh(blade, mb), a = new THREE.Group(); b.rotation.y = .5; a.rotation.z = i * PI / 2; a.add(b); prop.add(a); }
  prop.add(new THREE.Mesh(new THREE.SphereGeometry(.15, 12, 8), mb)); prop.scale.setScalar(.62); prop.position.z = back + .16;
  const ring = new THREE.Mesh(new THREE.TorusGeometry(.56, .075, 10, 28), metal(s === 's' ? '#f6f1e4' : '#5c6b72')); ring.position.z = back + .14; const shaft = new THREE.Mesh(new THREE.CylinderGeometry(.09, .16, .5, 10).rotateX(PI / 2), mb); shaft.position.z = back - .06; sub.add(prop, ring, shaft);
  for (const a of [0, PI / 2, PI, -PI / 2]) { const f = new THREE.Mesh(new THREE.BoxGeometry(.05, .5, .3), metal(s === 's' ? '#ff9a7a' : '#e2622b')); f.position.set(sin(a) * .5, cos(a) * .5, back - .1); f.rotation.z = -a; sub.add(f); }
  const beam = v.beam = new THREE.Mesh(new THREE.CylinderGeometry(.25, 3.4, 13, 24, 1, true).translate(0, -6.5, 0).rotateX(PI / 2), glsl('varying vec3 vW; varying vec2 vU; varying float vF; void main(){ vU=uv; vW=(modelMatrix*vec4(position,1.)).xyz; vec3 n=normalize(mat3(modelMatrix)*normal); vF=abs(dot(n,normalize(cameraPosition-vW))); gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }',
    'gl_FragColor=vec4(vec3(1.,.95,.8)*pow(vU.y,2.2)*pow(vF,1.6)*uK*.34,1.);', { clear: true, add: true, u: { uK: U.uLampK }, fh: 'varying vec2 vU; varying float vF; uniform float uK;' })); beam.position.z = -1; beam.renderOrder = 4; sub.add(beam);
  v.root.add(sub);
  // 배 아래 빛기둥: 돌아갈 곳
  v.home = new THREE.Mesh(new THREE.CylinderGeometry(4.6, 5.4, 26, 32, 1, true).translate(0, -13, 0), glsl('varying vec3 vW; varying vec2 vU; varying float vF; void main(){ vU=uv; vW=(modelMatrix*vec4(position,1.)).xyz; vec3 e=normalize(cameraPosition-vW); e.y*=.3; vF=abs(dot(normalize(normal),normalize(e))); gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }',
    'float a=pow(vU.y,1.5)*(1.-smoothstep(.8,1.,vU.y))*pow(vF,1.6)*(.8+.2*sin(vU.y*60.-uTime*3.)); gl_FragColor=vec4(vec3(1.,.72,.20)*a*.16*exp(-length(vW-cameraPosition)*uFog*.8),1.);', { clear: true, add: true, fh: 'varying vec2 vU; varying float vF;' })); v.home.renderOrder = 3; v.root.add(v.home);
  if (view) { scene.remove(view.root); view.root.traverse(o => { if (o.isInstancedMesh) o.dispose(); o.material?.dispose(); }); }
  view = v; scene.add(v.root); me.style = s; keep(); cull(true); document.documentElement.dataset.look = s;
  for (const i of document.querySelectorAll('img[data-i]')) i.src = `./${s}/i_${i.dataset.i}.webp`;
}
// 보이는 것만 그림: 물이 흐려 60m 너머는 어차피 안 보임
const FAR = 62, fwd = V3(0, 0, -1), rel = V3(0, 0, 0);
function cull() {
  if (!view) return; cam.getWorldDirection(fwd);
  for (const n in view.field) {
    const m = view.field[n]; let c = 0;
    for (const o of mats[n]) { rel.set(o.x - cam.position.x, o.y - cam.position.y, o.z - cam.position.z); const d = rel.length(); if (d > (n === 'kelp' ? 46 : FAR) + o.r || d > o.r + 6 && rel.dot(fwd) < d * .35 - o.r) continue; m.setMatrixAt(c++, o.m); }
    m.count = c; m.instanceMatrix.needsUpdate = true;
  }
}

// ───────── 생물과 보물 ─────────
let fish = [], loot = [], jelly = [], sharks = [];
function seed(n) {
  const r = rng(n * 7919 + 11); fish = []; loot = []; jelly = []; sharks = [];
  const water = (lo, hi, over) => { for (let i = 0; i < 400; i++) { const x = (r() - .5) * 130, z = 8 - r() * 148, y = floorAt(x, z); if (-y > lo && -y < hi && hypot(x, z) > 14) return V3(x, y + over, z); } return V3(0, -9, -20); };
  for (const k of ['clown', 'tang', 'puffer']) {
    const K = KINDS[k]; let i = 0;
    for (let s = 0; s < K.schools; s++) {
      const c = s === 0 && k !== 'puffer' ? V3(k === 'clown' ? -9 : 12, floorAt(k === 'clown' ? -9 : 12, -26) + 4.5, -26) : water(K.lo, K.hi, 3 + r() * 3), school = { home: c, c: c.clone(), a: r() * 9 };
      for (let j = 0; j < K.n; j++) fish.push({ k, i: i++, school, o: V3((r() - .5) * 5, (r() - .5) * 2.4, (r() - .5) * 5), p: c.clone().add(V3((r() - .5) * 5, 0, (r() - .5) * 5)), v: V3(1, 0, 0), t: r() * 9, s: K.len * (.8 + r() * .4), gone: 0 });
    }
  }
  const lay = (k, x, z) => { const mid = k === 'mask'; loot.push({ k, p: V3(x, floorAt(x, z) + (mid ? KINDS[k].len * .42 : -.1), z), a: mid ? .3 : r() * 6, tilt: mid ? -.35 : (r() - .5) * .5, gone: 0 }); };
  for (const [lo, hi, c] of [[12, 22, 3], [22, 31, 3], [34, 43, 2]]) for (let i = 0; i < c; i++) { const p = water(lo, hi, 0); lay('vase', p.x, p.z); }
  lay('chest', WRECK.x + 11, WRECK.z + 9); { const p = water(22, 31, 0); lay('chest', p.x, p.z); } { const p = water(52, 66, 0); lay('chest', p.x, p.z); } lay('mask', TRENCH.x, TRENCH.z);
  for (let i = 0; i < 9; i++) { const p = water(18, 46, 5 + r() * 5); jelly.push({ p, y: p.y, t: r() * 9, s: 1.7 + r(), hurt: 0 }); }
  sharks.push({ home: V3(WRECK.x + 6, -31, WRECK.z + 4), p: V3(WRECK.x + 16, -31, WRECK.z), v: V3(0, 0, 1), a: 0, mad: 0, rest: 0 }, { home: V3(TRENCH.x - 8, -52, TRENCH.z + 6), p: V3(TRENCH.x - 24, -52, TRENCH.z), v: V3(0, 0, 1), a: 2, mad: 0, rest: 0 });
}
const X = V3(0, 0, 0), Y = V3(0, 0, 0), Z = V3(0, 0, 0);
function aim(m, i, p, d, s) { X.copy(d).normalize().negate(); Z.set(-X.z, 0, X.x).normalize(); Y.crossVectors(Z, X); if (Y.y < 0) { Y.negate(); Z.negate(); } MAT.makeBasis(X, Y, Z).scale(S.setScalar(s)).setPosition(p); m.setMatrixAt(i, MAT); }

// ───────── 한 번의 잠수 ─────────
const sub = { p: V3(0, -5, -4), v: V3(0, 0, 0), yaw: 0, pitch: 0, roll: 0, go: 0, turn: 0 };
let mode = 'title', air = 75, bag = [], aimed = null, hold = 0, left = false, ping = 9, pingAt = 9, shake = 0, tired = 0, shots = [], fpsLog = [], deepest = 0, told = {}, sinceHit = 9;
const nose = V3(0, 0, -1);
function dive() {
  me.dives++; keep(); seed(me.dives); if (view) relay();
  Object.assign(sub, { yaw: 0, pitch: -.1, roll: 0, go: 0, turn: 0 }); sub.p.set(0, -4.2, -3); sub.v.set(0, 0, 0);
  air = stat('air'); bag = []; aimed = null; hold = 0; left = false; ping = pingAt = 9; shake = 0; fpsLog = []; deepest = 0; sinceHit = 9; told = {}; show('play');
  if (me.dives === 1) { say('화면을 누른 채 끌면 그쪽으로 가요', 5); setTimeout(() => mode === 'play' && say('짧게 톡 누르면 음파로 보물을 찾아요', 5), 6500); } else say(`${stat('hull')}m까지 내려갈 수 있어요`, 3);
  sound.start();
}
function relay() { const old = view.loot; for (const g of old) view.root.remove(g); const k = view.s; kits[k].then(kk => { if (view.s !== k) return; view.loot = loot.map(o => { const g = new THREE.Group(); g.add(new THREE.Mesh(kk.g[o.k], old.find(x => x.userData === o.k)?.children[0].material || paint(k, kk, o.k, { key: 'loot', f: 'outgoingLight+=diffuseColor.rgb*.10;' }))); if (k === 't') g.add(line(kk.g[o.k], '.012')); g.scale.setScalar(KINDS[o.k].len); g.position.copy(o.p); g.rotation.set(o.tilt, o.a, o.tilt * .6); view.root.add(g); return g; }); }); }
function hurt(n, why) { air = max(0, air - n); shake = .5; sinceHit = 0; say(`${why} 산소 -${n}`, 2, true); sound.hit(); }
function gain(o) {
  bag.push(o.k); o.gone = .001; blow(sub.p, 8, 1, .15); sound.get(KINDS[o.k].pay); navigator.vibrate?.(18); drawBag(true);
  if (o.k === 'mask') say('황금 가면이에요! 배까지 무사히 올라가요', 4); else if (bag.length === stat('bag')) say('짐칸이 가득 찼어요. 배로 돌아가요', 3); else say(`${KINDS[o.k].name} +${KINDS[o.k].pay}`, 1.2);
}
function sonar() { if (pingAt < 5) return; pingAt = ping = 0; U.uPing.value.set(sub.p.x, sub.p.y, sub.p.z, 0); sound.ping(); for (const s of sharks) if (s.p.distanceTo(sub.p) < 16) { s.mad = 0; s.rest = 7; say('상어가 놀라 달아나요', 1.6); } }
function end(safe) {
  const lost = safe ? [] : bag.splice(Math.ceil(bag.length / 2)), sum = bag.reduce((a, k) => a + KINDS[k].pay, 0), won = safe && bag.includes('mask');
  me.coins += sum; for (const k of bag) me.found[k] = (me.found[k] || 0) + 1; if (won) me.won = true; keep(); touch = null; sound.home(safe);
  const f = fpsLog.filter(x => x > 0).sort((a, b) => a - b), avg = f.length ? 1000 / (f.reduce((a, b) => a + b, 0) / f.length) : 0, slow = f.length ? 1000 / f[Math.floor(f.length * .98)] : 0;
  $('r-title').textContent = won ? '황금 가면을 건졌어요!' : safe ? '무사히 돌아왔어요' : '산소가 떨어져 구조됐어요';
  $('r-note').textContent = won ? '시안에서 찾을 수 있는 가장 깊은 보물이에요. 이어서 더 잠수해도 돼요.' : safe ? `가장 깊이 내려간 곳은 ${Math.round(deepest)}m예요.` : lost.length ? `짐 ${lost.length}개를 바다에 두고 왔어요.` : '다음에는 노란 빛기둥으로 조금 일찍 돌아와요.';
  const count = {}; for (const k of bag) count[k] = (count[k] || 0) + 1;
  $('r-list').replaceChildren(...Object.entries(count).map(([k, n]) => { const li = document.createElement('li'), i = new Image(); i.src = `./${me.style}/i_${k}.webp`; i.alt = ''; i.dataset.i = k; const b = document.createElement('b'); b.textContent = KINDS[k].name; const s = document.createElement('span'); s.textContent = `${n}개 · ${n * KINDS[k].pay}`; li.append(i, b, s); return li; }));
  $('r-sum').textContent = sum ? `+${sum}` : '빈손이에요'; $('r-fps').textContent = avg ? `이 기기에서 1초에 평균 ${Math.round(avg)}장, 느릴 때 ${Math.round(min(avg, slow))}장 그렸어요.` : '';
  shop(); show('dock');
}
function shop() {
  $('coins').textContent = me.coins;
  for (const b of document.querySelectorAll('#shop button')) {
    const k = b.dataset.k, u = UP[k], l = me.lv[k], full = l > 1; b.disabled = full || me.coins < u.cost[l];
    b.querySelector('b').textContent = u.name; b.querySelector('span').textContent = full ? u.say(u.v[l]) : `${u.say(u.v[l])} → ${u.say(u.v[l + 1])}`; b.querySelector('em').textContent = full ? '다 키웠어요' : u.cost[l]; b.querySelector('i').style.setProperty('--n', l + 1);
  }
}

// ───────── 손가락 · 자판 ─────────
let touch = null; const keys = {};
cv.addEventListener('pointerdown', e => { if (mode !== 'play' || touch) return; touch = { id: e.pointerId, x0: e.clientX, y0: e.clientY, x: 0, y: 0, t: performance.now(), far: 0 }; try { cv.setPointerCapture(e.pointerId); } catch { /* 이미 뗀 손가락 */ } stick(); });
cv.addEventListener('pointermove', e => { if (!touch || e.pointerId !== touch.id) return; const R = 74; let x = e.clientX - touch.x0, y = e.clientY - touch.y0; const d = hypot(x, y); touch.far = max(touch.far, d); if (d > R) { touch.x0 += x * (1 - R / d); touch.y0 += y * (1 - R / d); x *= R / d; y *= R / d; } touch.x = x / R; touch.y = y / R; stick(); });
const up = e => { if (!touch || e.pointerId !== touch.id) return; if (e.type === 'pointerup' && touch.far < 12 && performance.now() - touch.t < 260) sonar(); touch = null; stick(); };
cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up); cv.addEventListener('touchstart', e => e.preventDefault(), { passive: false }); cv.addEventListener('contextmenu', e => e.preventDefault());
function stick() { const s = $('stick'); s.classList.toggle('on', !!touch); if (touch) { const b = $('stage').getBoundingClientRect(); s.style.transform = `translate(${touch.x0 - b.left}px,${touch.y0 - b.top}px)`; s.firstElementChild.style.transform = `translate(${touch.x * 40}px,${touch.y * 40}px)`; } }
addEventListener('keydown', e => { if (mode === 'play' && /^(Arrow|Space)/.test(e.code)) e.preventDefault(); if (e.repeat) return; keys[e.code] = 1; if (e.code === 'Space' && mode === 'play') sonar(); if (e.code === 'Escape') mode === 'play' ? show('pause') : mode === 'pause' && show('play'); });
addEventListener('keyup', e => { delete keys[e.code]; }); addEventListener('blur', () => { for (const k in keys) delete keys[k]; });
document.addEventListener('visibilitychange', () => { if (document.hidden && mode === 'play') show('pause'); });

// ───────── 매 순간 ─────────
const T1 = V3(0, 0, 0), T2 = V3(0, 0, 0), camP = V3(0, -4, 6), camL = V3(0, -5, -6);
function tick(dt, t) {
  const play = mode === 'play';
  if (play) {
    let x = touch ? touch.x : 0, y = touch ? touch.y : 0, on = !!touch;
    const kx = (keys.ArrowRight || keys.KeyD ? 1 : 0) - (keys.ArrowLeft || keys.KeyA ? 1 : 0), ky = (keys.ArrowDown || keys.KeyS ? 1 : 0) - (keys.ArrowUp || keys.KeyW ? 1 : 0); if (kx || ky || keys.ShiftLeft) { x = kx; y = ky; on = true; }
    const curve = v => Math.sign(v) * Math.pow(abs(v), 1.35), eng = stat('engine');
    sub.turn = lerp(sub.turn, -curve(x) * 1.75, 1 - exp(-dt * 6)); sub.yaw += sub.turn * dt; sub.pitch = lerp(sub.pitch, on ? -curve(y) * .95 : 0, 1 - exp(-dt * (on ? 3.6 : 1.4))); sub.roll = lerp(sub.roll, sub.turn * .26, 1 - exp(-dt * 4)); sub.go = lerp(sub.go, on ? 1 : 0, 1 - exp(-dt * (on ? 2.6 : 1.1)));
    nose.set(-sin(sub.yaw) * cos(sub.pitch), sin(sub.pitch), -cos(sub.yaw) * cos(sub.pitch)); T1.copy(nose).multiplyScalar(eng * sub.go); sub.v.lerp(T1, 1 - exp(-dt * 3.4)); sub.p.addScaledVector(sub.v, dt);
    const b = hit(sub.p, 1.15); if (b > .06 && sinceHit > 1) { sinceHit = .4; shake = max(shake, .18); sound.thud(); }
    if (sub.p.y > -1.6) { sub.p.y = -1.6; sub.v.y = min(0, sub.v.y); }
    const deep = -sub.p.y, limit = stat('hull'), over = deep - limit; deepest = max(deepest, deep); sinceHit += dt;
    air -= dt * (over > 0 ? 3.5 : 1);
    if (over > 0) { sub.p.y += min(over, 3) * dt * 1.2; if (!(told.deep > t)) { told.deep = t + 4; say('선체가 삐걱거려요! 더 깊은 곳은 선체를 키운 뒤에', 3, true); sound.creak(); shake = max(shake, .25); } }
    const far = hypot(sub.p.x, sub.p.z); if (far > 13 || deep > 14) left = true;
    if (left && far < 5.2 && deep < 6.5) return end(true);
    if (air <= 0) return end(false);
    if (air < 20 && !(told.low > air)) { told.low = max(0, air - 5); say(air > 16 ? '산소가 얼마 남지 않았어요' : '', 2, true); sound.low(); }
    catching(dt); foes(dt, t); if (sub.go > .3 && Math.random() < dt * 14 * sub.go) { T1.copy(nose).multiplyScalar(-1.7).add(sub.p); blow(T1, 1); }
  } else if (mode === 'title' || mode === 'sheet') { sub.p.set(0, -11 + sin(t * .7) * .25, -16); sub.yaw = .5; sub.pitch = .05; sub.roll = sin(t * .6) * .05; sub.go = .35; nose.set(-sin(.5), 0, -cos(.5)); if (Math.random() < dt * 5) { T1.copy(nose).multiplyScalar(-1.7).add(sub.p); blow(T1, 1); } }
  school(dt, t);
  pingAt += dt; if (ping < 9) { ping += dt; U.uPing.value.w = ping * 24; U.uPingK.value = max(0, 1 - ping / 2.4); }
  for (let i = 0; i < BN; i++) if (bub.t[i] > 0) { bub.t[i] -= dt; const v = bub.v[i]; bub.p[i * 3] += v.x * dt + sin(t * 5 + i) * .006; bub.p[i * 3 + 1] += v.y * dt; bub.p[i * 3 + 2] += v.z * dt; if (bub.t[i] <= 0 || bub.p[i * 3 + 1] > -.1) { bub.t[i] = 0; bub.s[i] = 0; } }
  bg.attributes.position.needsUpdate = bg.attributes.aS.needsUpdate = true;
  // 카메라: 잠수정 뒤를 조금 늦게 따라감
  if (play) {
    const back = W < HH ? 8.6 : 7.4; T1.set(sin(sub.yaw), 0, cos(sub.yaw)).multiplyScalar(back * cos(sub.pitch * .55)).add(sub.p); T1.y += 2.5 - sin(sub.pitch) * back * .62; T1.y = clamp(T1.y, floorAt(T1.x, T1.z) + 1.1, -.7); clearView(sub.p, T1);
    camP.lerp(T1, 1 - exp(-dt * 5)); T2.copy(nose).multiplyScalar(7).add(sub.p); T2.y += .5; camL.lerp(T2, 1 - exp(-dt * 7));
  } else if (mode === 'title' || mode === 'sheet') { const a = 2.62 + sin(t * .11) * .28, d = W < HH ? 7.8 : 6.6; camP.set(sub.p.x + sin(a) * d, -10.2 + sin(t * .2) * .4, sub.p.z + cos(a) * d); camL.set(sub.p.x + (W < HH ? 0 : 2.6), sub.p.y + (W < HH ? .7 : .2), sub.p.z); }
  cam.position.copy(camP); if (shake > 0) { shake -= dt; cam.position.x += (Math.random() - .5) * shake * .7; cam.position.y += (Math.random() - .5) * shake * .7; } cam.lookAt(camL);
}
function school(dt, t) {
  if (!view) return; const near = mode === 'play';
  for (const f of fish) {
    const K = KINDS[f.k], m = view.fish[f.k];
    if (f.gone) { f.gone = min(1, f.gone + dt * 3); if (f.gone < 1) f.p.lerp(sub.p, f.gone * .5); aim(m, f.i, f.p, f.v, f.gone < 1 ? f.s * (1 - f.gone) : .0001); continue; }
    const s = f.school, a = t * .16 + s.a; T1.set(s.home.x + sin(a) * 8, s.home.y + sin(a * 1.7) * 1.2, s.home.z + cos(a * .8) * 8); T2.set(sin(t * .5 + f.t), sin(t * .7 + f.t * 2) * .5, cos(t * .45 + f.t)).multiplyScalar(1.2).add(f.o).add(T1).sub(f.p);
    const want = min(1, T2.length() / 3); T2.normalize().multiplyScalar(K.v * (.45 + want * .7));
    if (near) { rel.copy(f.p).sub(sub.p); const d = rel.length(); if (d < 6) T2.addScaledVector(rel, (6 - d) * .16 * K.v / max(d, .5)); }
    f.v.lerp(T2, 1 - exp(-dt * 2)); f.p.addScaledVector(f.v, dt); const y = floorAt(f.p.x, f.p.z) + 1; if (f.p.y < y) f.p.y = y; if (f.p.y > -2) f.p.y = -2;
    T2.copy(f.v); T2.y *= .6; if (T2.lengthSq() < .01) T2.set(1, 0, 0); aim(m, f.i, f.p, T2, f.s);
  }
  for (const k in view.fish) view.fish[k].instanceMatrix.needsUpdate = true;
  jelly.forEach((j, i) => { j.p.y = j.y + sin(t * .4 + j.t) * 1.3; Q.setFromEuler(E.set(0, Math.atan2(cam.position.x - j.p.x, cam.position.z - j.p.z), sin(t * .5 + j.t) * .16, 'YXZ')); view.jelly.setMatrixAt(i, MAT.compose(j.p, Q, S.setScalar(j.s * 1.25))); E.order = 'XYZ'; }); view.jelly.instanceMatrix.needsUpdate = true;
  sharks.forEach((s, i) => { if (mode !== 'play') patrol(s, dt, t); aim(view.shark, i, s.p, s.v, 6.4); }); view.shark.instanceMatrix.needsUpdate = true;
}
function patrol(s, dt, t) { const a = t * .22 + s.a; T1.set(s.home.x + cos(a) * 15, s.home.y + sin(a * 2) * 2, s.home.z + sin(a) * 15).sub(s.p).clampLength(0, 3.6); s.v.lerp(T1, 1 - exp(-dt * 1.4)); s.p.addScaledVector(s.v, dt); hit(s.p, 1.4); }
function foes(dt, t) {
  for (const s of sharks) {
    s.rest = max(0, s.rest - dt); const d = s.p.distanceTo(sub.p);
    if (s.rest > 0) { T1.copy(s.p).sub(sub.p).normalize().multiplyScalar(d < 24 ? 7 : 2.5); T1.y *= .3; s.v.lerp(T1, 1 - exp(-dt * 2)); s.p.addScaledVector(s.v, dt); hit(s.p, 1.4); if (s.p.y > -20) s.p.y = -20; continue; }
    if (s.mad <= 0 && d < 15 && -sub.p.y > 20) { s.mad = 6; say('상어예요! 톡 눌러 음파로 쫓아요', 2.2, true); sound.shark(); }
    if (s.mad > 0) { s.mad -= dt; T1.copy(sub.p).sub(s.p).normalize().multiplyScalar(7.7); s.v.lerp(T1, 1 - exp(-dt * 2.2)); s.p.addScaledVector(s.v, dt); hit(s.p, 1.2); if (s.mad <= 0) s.rest = 4; if (d < 3) { s.mad = 0; s.rest = 6; T1.copy(s.v).normalize(); sub.v.addScaledVector(T1, 9); hurt(12, '상어에게 물렸어요!'); if (bag.length && bag[bag.length - 1] !== 'mask') { bag.pop(); drawBag(); } } } else patrol(s, dt, t);
  }
  for (const j of jelly) { j.hurt = max(0, j.hurt - dt); if (!j.hurt && j.p.distanceTo(sub.p) < 1.1 + j.s * .42) { j.hurt = 2; T1.copy(sub.p).sub(j.p).normalize(); sub.v.addScaledVector(T1, 6); hurt(6, '해파리에 쏘였어요!'); } }
}
const ringP = V3(0, 0, 0), onScreen = (p, out) => { out.copy(p).project(cam); return out.z < 1; };
function catching(dt) {
  let best = null, bd = 1e9; const full = bag.length >= stat('bag');
  if (!full) { for (const o of loot) { if (o.gone) continue; const d = o.p.distanceTo(sub.p); if (d < 4.6 && d - 3 < bd) { bd = d - 3; best = o; } } for (const f of fish) { if (f.gone) continue; rel.copy(f.p).sub(sub.p); const d = rel.length(); if (d < 6.2 && rel.dot(nose) > d * .5 && d < bd) { bd = d; best = f; } } if (aimed && aimed !== best && !aimed.gone) { rel.copy(aimed.p).sub(sub.p); const d = rel.length(); if (d < 7 && (aimed.o === undefined || rel.dot(nose) > d * .3)) best = aimed; } }
  if (best !== aimed) { aimed = best; hold = 0; } if (!best) return; hold += dt / (best.school ? .75 : .6); if (hold >= 1) { gain(best); aimed = null; hold = 0; }
}

// ───────── 글자와 표시 ─────────
let sayT = 0; const say = (s, sec, bad) => { if (!s) return; const e = $('say'); e.textContent = s; e.classList.toggle('bad', !!bad); e.classList.add('on'); clearTimeout(sayT); sayT = setTimeout(() => e.classList.remove('on'), sec * 1000); };
function drawBag(pop) { const n = stat('bag'); $('bag').replaceChildren(...Array.from({ length: n }, (_, i) => { const s = document.createElement('span'); if (bag[i]) { const im = new Image(); im.src = `./${me.style}/i_${bag[i]}.webp`; im.alt = KINDS[bag[i]].name; im.dataset.i = bag[i]; s.append(im); if (pop && i === bag.length - 1) s.className = 'pop'; } return s; })); }
const marks = Array.from({ length: 6 }, () => { const e = document.createElement('div'); e.className = 'mark'; e.append(document.createElement('i'), document.createElement('b')); $('hud').append(e); return e; });
let hudT = 0;
function hud(dt) {
  const R = $('ring');
  if (aimed && mode === 'play' && onScreen(aimed.p, ringP)) { R.classList.add('on'); R.style.transform = `translate(${(ringP.x * .5 + .5) * W}px,${(.5 - ringP.y * .5) * HH}px)`; R.querySelector('circle:last-child').style.strokeDashoffset = 157 * (1 - min(1, hold)); } else R.classList.remove('on');
  const seen = ping < 7 && mode === 'play' ? loot.filter(o => !o.gone && o !== aimed && o.p.distanceTo(sub.p) < min(52, ping * 24)).sort((a, b) => a.p.distanceTo(sub.p) - b.p.distanceTo(sub.p)).slice(0, 6) : [];
  marks.forEach((e, i) => { const o = seen[i]; if (!o || !onScreen(o.p, ringP)) { e.classList.remove('on'); return; } e.classList.add('on'); e.style.transform = `translate(${clamp((ringP.x * .5 + .5) * W, 26, W - 26)}px,${clamp((.5 - ringP.y * .5) * HH, 120, HH - 60)}px)`; e.style.opacity = clamp(7 - ping, 0, 1); e.lastChild.textContent = `${Math.round(o.p.distanceTo(sub.p))}m`; });
  if ((hudT -= dt) > 0) return; hudT = .1;
  const full = stat('air'), k = clamp(air / full, 0, 1), deep = -sub.p.y, limit = stat('hull');
  $('air').style.transform = `scaleX(${k})`; $('airn').textContent = Math.ceil(air); $('hud').classList.toggle('low', air < 20); $('hurt').classList.toggle('on', sinceHit < .5 && shake > .2 || deep > limit);
  $('deep').textContent = Math.round(deep); $('limit').textContent = `/ ${limit}m`; $('needle').style.top = `${clamp(deep / 72, 0, 1) * 100}%`; $('lim').style.top = `${limit / 72 * 100}%`;
  const a = Math.atan2(-sub.p.x, sub.p.z) - -sub.yaw; $('arrow').style.transform = `rotate(${a}rad)`; $('dist').textContent = `${Math.round(hypot(sub.p.x, sub.p.z, sub.p.y))}m`; $('sonar').classList.toggle('wait', pingAt < 5);
}
function show(m) { if (m === 'play' && mode === 'pause') last = 0; mode = m; document.body.dataset.mode = m; if (m === 'play') { drawBag(); hudT = 0; } if (m !== 'play') { touch = null; stick(); for (const e of marks) e.classList.remove('on'); } sound.hush(m !== 'play' && m !== 'dock' && m !== 'title'); }

// ───────── 소리 (시안용: 코드로 만든 소리) ─────────
const sound = (() => {
  let ac, out, bed; const on = () => { if (ac) { ac.resume?.(); return true; } try { ac = new (window.AudioContext || window.webkitAudioContext)(); } catch { return false; } out = ac.createGain(); out.gain.value = me.mute ? 0 : .8; out.connect(ac.destination);
    const n = ac.createBuffer(1, ac.sampleRate * 4, ac.sampleRate), d = n.getChannelData(0); let b = 0; for (let i = 0; i < d.length; i++) { b = b * .985 + (Math.random() * 2 - 1) * .015; d[i] = b * 6; } const s = ac.createBufferSource(), f = ac.createBiquadFilter(); s.buffer = n; s.loop = true; f.type = 'lowpass'; f.frequency.value = 340; bed = ac.createGain(); bed.gain.value = .16; s.connect(f).connect(bed).connect(out); s.start();
    for (const [h, g] of [[55, .05], [82.5, .035], [110.4, .02]]) { const o = ac.createOscillator(), v = ac.createGain(), l = ac.createOscillator(), lg = ac.createGain(); o.frequency.value = h; v.gain.value = g; l.frequency.value = .07 + h / 2000; lg.gain.value = g * .7; l.connect(lg).connect(v.gain); o.connect(v).connect(bed); v.gain.value = g * 6; o.start(); l.start(); } return true; };
  const tone = (f0, f1, t, g, type = 'sine', at = 0) => { if (!ac || me.mute) return; const o = ac.createOscillator(), v = ac.createGain(), n = ac.currentTime + at; o.type = type; o.frequency.setValueAtTime(f0, n); o.frequency.exponentialRampToValueAtTime(f1, n + t); v.gain.setValueAtTime(0, n); v.gain.linearRampToValueAtTime(g, n + .012); v.gain.exponentialRampToValueAtTime(.0008, n + t); o.connect(v).connect(out); o.start(n); o.stop(n + t + .05); };
  return { start: on, ping() { for (let i = 0; i < 4; i++) tone(1250, 1180, .9, .2 / (1 + i * 1.7), 'sine', i * .34); }, get(p) { const b = p > 80 ? 660 : p > 20 ? 560 : 500;[1, 1.25, 1.5, ...(p > 80 ? [2] : [])].forEach((m, i) => tone(b * m, b * m, .28, .16, 'triangle', i * .07)); }, hit() { tone(190, 48, .45, .5, 'sawtooth'); }, thud() { tone(120, 52, .22, .35); }, creak() { tone(95, 61, .7, .22, 'sawtooth'); tone(143, 88, .5, .12, 'sawtooth', .15); }, low() { tone(880, 880, .12, .14, 'square'); tone(880, 880, .12, .14, 'square', .2); }, shark() { [0, .28, .56].forEach(a => tone(73, 78, .2, .4, 'sawtooth', a)); }, home(ok) { (ok ? [392, 494, 587, 784] : [330, 294, 247]).forEach((f, i) => tone(f, f, .5, .15, 'triangle', i * .11)); }, hush(q) { if (bed) bed.gain.linearRampToValueAtTime(q ? .03 : .16, ac.currentTime + .3); }, mute() { if (out) out.gain.value = me.mute ? 0 : .8; } };
})();

// ───────── 돌리기 ─────────
let last = 0, clock = 0, cullT = 0, slowT = 0, slowN = 0, frames = 0;
function frame(now) {
  requestAnimationFrame(frame); if (!view) return; const raw = last ? now - last : 16; last = now; const dt = min(.05, raw / 1000);
  if (mode !== 'pause' && mode !== 'dock') { clock += dt; tick(dt, clock); }
  if (mode === 'dock' || mode === 'pause') { clock += dt * .3; school(dt * .3, clock); }
  if (mode === 'play' && raw < 400) { fpsLog.push(raw); slowT += raw; if (++slowN === 90) { if (slowT / 90 > 21 && dpr > 1) { dpr = max(1, dpr - .25); resize(); } slowT = slowN = 0; } }
  U.uTime.value = clock; const s = view.sub; s.position.copy(sub.p); s.rotation.set(sub.pitch, sub.yaw, sub.roll, 'YXZ'); view.prop.rotation.z += dt * (3 + sub.go * 26); U.uSub.value.copy(sub.p); T1.copy(nose).multiplyScalar(1.1); U.uLampP.value.copy(sub.p).add(T1); U.uLampD.value.copy(nose); const dark = step(10, 40, -sub.p.y); U.uLampK.value = .5 + dark * 2.4; view.beam.visible = dark > .02; view.home.visible = mode !== 'title' && mode !== 'sheet'; view.boat.position.y = -1.3 + sin(clock * .8) * .15; view.boat.rotation.z = sin(clock * .7) * .03;
  loot.forEach((o, i) => { const g = view.loot[i]; if (!g) return; if (o.gone) { o.gone = min(1, o.gone + dt * 2.6); g.visible = o.gone < 1; g.position.lerp(sub.p, o.gone * .4); g.scale.setScalar(KINDS[o.k].len * (1 - o.gone)); } });
  dome.position.set(0, 0, 0); for (const r of rays.children) { const u = r.userData, bx = Math.round((cam.position.x - u.x) / 46) * 46 + u.x, bz = Math.round((cam.position.z - u.z) / 46) * 46 + u.z; const rx = bx - SUN.x * 14, rz = bz - SUN.z * 14, long = 4 - max(-30, floorAt(rx, rz)); r.position.set(rx, 4 - long / 2, rz); r.scale.set(u.w, long, 1); r.rotation.set(0, Math.atan2(cam.position.x - r.position.x, cam.position.z - r.position.z), .3); } rays.visible = cam.position.y > -34;
  PX.value = HH * dpr * .5 / Math.tan(cam.fov * PI / 360); if ((cullT -= dt) <= 0) { cullT = .12; cull(); }
  gl.render(scene, cam); hud(dt); frames++;
}

// ───────── 단추 ─────────
const busy = v => document.body.classList.toggle('busy', v);
async function wear(s) { busy(true); $('fail').hidden = true; try { await dress(s); for (const b of document.querySelectorAll('[data-style]')) b.setAttribute('aria-pressed', b.dataset.style === s); } catch (e) { console.error(e); $('fail').hidden = false; } busy(false); }
for (const b of document.querySelectorAll('[data-style]')) b.onclick = () => wear(b.dataset.style);
for (const b of document.querySelectorAll('[data-go]')) b.onclick = () => { const g = b.dataset.go; g === 'dive' ? view && dive() : g === 'reset' ? (me = { ...fresh(), style: me.style, mute: me.mute }, keep(), seed(0), relay(), show('title')) : show(g); };
for (const b of document.querySelectorAll('#shop button')) b.onclick = () => { const k = b.dataset.k, c = UP[k].cost[me.lv[k]]; if (me.coins < c) return; me.coins -= c; me.lv[k]++; keep(); shop(); sound.get(90); };
$('mute').onclick = () => { me.mute = !me.mute; keep(); sound.mute(); $('mute').textContent = me.mute ? '소리 켜기' : '소리 끄기'; }; $('mute').textContent = me.mute ? '소리 켜기' : '소리 끄기';
seed(0); resize(); show('title');
wear(STYLES[me.style] ? me.style : 'r').then(() => { document.body.classList.add('ready'); requestAnimationFrame(frame); });
window.__sub = { sub, get mode() { return mode; }, get air() { return air; }, set air(v) { air = v; }, get bag() { return bag; }, get me() { return me; }, set me(v) { me = v; }, get fish() { return fish; }, get loot() { return loot; }, get sharks() { return sharks; }, get jelly() { return jelly; }, get frames() { return frames; }, get left() { return left; }, stat, floorAt, end, dive, sonar, show, wear, gl, scene, cam, camP, camL, keys, tick, solid };
