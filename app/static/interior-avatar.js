// 3D 인테리어 아바타 · 함께 보기 · 채팅 (서버 interior_live.py). interior.js가 initAvatars(ctx)로 붙임
// - 캐릭터: 로컬 AI로 만든 애니메이션 영화풍 12명, /avatar/<이름>.glb + 색(_c)·요철(_n)·머리카락 자리(_h)·얼굴 그림(_t) webp, 동작은 /avatar/moves.glb 하나를 같이 쓰고 뛰기만 다리 길이에 맞춘 <이름>_run.glb
// - 같은 도면을 보는 사람: /api/ledger/interior/live (SSE)로 들어옴·움직임·꾸밈·채팅·나감을 받음. 내 움직임은 0.15초마다 바뀐 것만 보냄
// - 걸어 보기 문: door(누가 문을 열고 닫음) 소식은 ctx.onDoor로, hello의 doors(지금 열린 문)는 ctx.onHello에서 받음
// - 함께 고치기: 같은 SSE로 edit(다른 사람이 고친 조각)·reload(도면 전체 저장)·hold(누가 어느 가구를 잡고 있는지)를 받아 ctx.onEdit·onReload·onHold로 넘김
// - 앉기·눕기: 자세(interior-pose.js)는 동작 이름 a로, 앉은 높이는 y(cm)로 함께 보냄. 어디에 앉을지는 interior.js가 정해 seat()로 알려 줌
// - 위치는 도면 좌표(cm), 방향 yaw는 걸어 보기 카메라와 같은 값 (몸이 -z를 보는 캐릭터라 돌리면 그대로 보는 쪽). 채팅 글은 textContent로만 넣음
import * as THREE from '/vendor/three/three.module.min.js';
import { GLTFLoader } from '/vendor/three/addons/loaders/GLTFLoader.js';
import { clone as cloneSkinned } from '/vendor/three/addons/utils/SkeletonUtils.js';
import { CSS2DObject } from '/vendor/three/addons/renderers/CSS2DRenderer.js';
import { POSES, SWING_L, isPosed, poseClip, swingAt } from '/interior-pose.js';

const V = 8;   // 아바타 파일을 바꾸면 올림 (브라우저가 오래 보관함)
// 이름 → [부르는 말, 키(m), 원래 머리카락의 밝기(머리색을 바꿀 때 결을 살리는 기준)]
const WHO = {
  knit: ['크림 니트', 1.63, 0.0098],
  cardigan: ['카디건', 1.65, 0.0288],
  hoodie: ['보라 후드', 1.66, 0.0045],
  overall: ['멜빵바지', 1.6, 0.0096],
  pajama: ['잠옷', 1.62, 0.0144],
  grandma: ['할머니', 1.55, 0.2912],
  sweat: ['맨투맨', 1.75, 0.0045],
  shirt: ['흰 셔츠', 1.78, 0.0307],
  grayhood: ['회색 후드', 1.74, 0.005],
  check: ['체크 남방', 1.77, 0.0078],
  mustard: ['겨자 니트', 1.72, 0.0058],
  grandpa: ['할아버지', 1.68, 0.5347],
};
export const CHARS = Object.keys(WHO);
const HAIRS = ['', '#262626', '#5a3825', '#8b5a2b', '#c9a27a', '#efd08a', '#a3a3a3', '#f2f2f2', '#e07aa0', '#5b7fd6', '#c0392b'];
const CLIP = { idle: 'Idle_A', walk: 'Walk_A', run: 'Runing_A', look: 'LookingAround', stretch: 'Idle_B', jump: 'Jump_B_Full', pose: 'FightM_Pose', fall: 'Death_A' };
const ONCE = new Set(['look', 'stretch', 'jump', 'fall']);   // 한 번 하고 멈춤 (나머지는 되풀이)
export const EMOTES = [['look', '두리번'], ['stretch', '기지개'], ['jump', '점프'], ['pose', '포즈'], ['fall', '쓰러지기'], ['floor', '바닥에 앉기']];
export const HEIGHT = 1.7;   // m, 눈높이·카메라의 기준 키 (캐릭터마다 실제 키는 WHO에, 문 높이 2.1m)
const STEP = { walk: 1.6, run: 3.17 };   // 동작 그대로일 때 엉덩이 높이 1m마다 1초에 나가는 거리(m). 실제로 움직인 만큼 재생 빠르기를 맞춰 발이 미끄러지지 않게 함
const RUN_V = 2;   // 걷기·뛰기 파일(<이름>_run.glb)을 바꾸면 올림
const API = '/api/ledger/interior';

const loader = new GLTFLoader();
const texLoader = new THREE.TextureLoader();
const tmpl = {}, pics = {}, gaits = {};  // 이름 → Promise<scene>, 그림 이름 → Promise<Texture>, 이름 → Promise<걷기·뛰기 AnimationClip[]>
let movesP = null;           // Promise<AnimationClip[]>
function loadChar(name) {
  return tmpl[name] || (tmpl[name] = loader.loadAsync(`/avatar/${name}.glb?v=${V}`).then(g => g.scene).catch(err => { delete tmpl[name]; throw err; }));
}
function loadMoves() {
  return movesP || (movesP = loader.loadAsync(`/avatar/moves.glb?v=${V}`).then(g => g.animations).catch(err => { movesP = null; throw err; }));
}
function loadGait(name) {
  return gaits[name] || (gaits[name] = loader.loadAsync(`/avatar/${name}_run.glb?v=${RUN_V}`).then(g => g.animations).catch(err => { delete gaits[name]; throw err; }));
}
function loadPic(file, srgb) {
  return pics[file] || (pics[file] = texLoader.loadAsync(`/avatar/${file}.webp?v=${V}`).then(t => Object.assign(t, { flipY: false, anisotropy: 4, colorSpace: srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace })).catch(err => { delete pics[file]; throw err; }));
}
// 동작의 엉덩이 자리는 '엉덩이 높이 = 1'로 적혀 있어 캐릭터의 엉덩이 높이를 곱함 (캐릭터마다 한 번)
// 걷기·뛰기는 그 캐릭터의 것(다리 길이에 맞춤), 나머지는 모두 같이 쓰는 것
function clipsFor(src, moves, gait) {
  if (src.userData.clips) return src.userData.clips;
  const h = src.getObjectByName('Hips').position;
  return src.userData.clips = [...moves.filter(c => !gait.some(o => o.name === c.name)), ...gait].map(c => new THREE.AnimationClip(c.name, c.duration, c.tracks.map(t => {
    if (t.name !== 'Hips.position') return t;
    const v = t.values.slice();
    for (let i = 0; i < v.length; i += 3) { v[i] = h.x + v[i] * h.y; v[i + 1] = h.y + v[i + 1] * h.y; v[i + 2] = h.z + v[i + 2] * h.y; }
    return new THREE.VectorKeyframeTrack(t.name, t.times, v);
  })));
}
// 겉면 재질. 머리색을 고르면 머리카락 자리(_h)만 그 색으로 물들이고, 밝고 어두운 결은 그대로 둠
async function makeSkin(name, hair) {
  const [map, normalMap, hairMap] = await Promise.all([loadPic(name + '_c', true), loadPic(name + '_n'), hair ? loadPic(name + '_h') : null]);
  const m = new THREE.MeshStandardMaterial({ map, normalMap, roughness: 0.88, metalness: 0 });
  if (hairMap) {
    m.onBeforeCompile = sh => {
      Object.assign(sh.uniforms, { hairMap: { value: hairMap }, hairColor: { value: new THREE.Color(hair) }, hairLum: { value: WHO[name][2] } });
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nuniform sampler2D hairMap;\nuniform vec3 hairColor;\nuniform float hairLum;')
        .replace('#include <map_fragment>', `#include <map_fragment>
  float hairK = texture2D(hairMap, vMapUv).r, hairL = pow(dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722)) / hairLum, 0.4);
  diffuseColor.rgb = mix(diffuseColor.rgb, min(hairColor * clamp(0.3 + 0.7 * hairL, 0.35, 1.5), vec3(1.0)), hairK);`);
    };
    m.customProgramCacheKey = () => 'avatar-hair';
  }
  return m;
}

// 아바타 하나 (나 · 다른 사람)
function makeAvatar(name, mine) {
  const root = new THREE.Group();
  const tagEl = document.createElement('div'); tagEl.className = 'av-tag' + (mine ? ' me' : '');
  const bubble = document.createElement('div'); bubble.className = 'av-bubble hidden';
  const nm = document.createElement('span'); nm.className = 'av-name'; nm.textContent = name;
  tagEl.append(bubble, nm);
  const tag = new CSS2DObject(tagEl); tag.position.y = HEIGHT + 0.22; root.add(tag);
  return { root, tag, tagEl, bubble, nm, name, mine, wrap: null, skin: null, mixer: null, acts: {}, cur: null, a: 'idle', look: null, loading: 0, hip: 0.88, tall: HEIGHT, src: null, v: 0, px: null, pz: 0,
    x: 0, y: 0, z: 0, yaw: 0, tx: 0, ty: 0, tz: 0, tyaw: 0, off: { x: 0, y: 0, z: 0, yaw: 0 }, sw: 0, stray: false, placed: false, bubbleT: 0 };   // off: 앉고 일어날 때 전 자리에서 미끄러지듯 옮겨 가는 남은 만큼 (나만)
}
async function setLook(av, look) {
  const name = WHO[look.char] ? look.char : CHARS[0], key = name + '|' + look.hair; if (av.look === key) return;
  av.look = key; const n = ++av.loading;
  let src, moves, gait, skin;
  try { [src, moves, gait, skin] = await Promise.all([loadChar(name), loadMoves(), loadGait(name), makeSkin(name, look.hair)]); } catch (err) { if (n === av.loading) av.look = null; return; }   // 못 받으면 지금 모습 그대로
  if (n !== av.loading) { skin.dispose(); return; }   // 그사이 또 바꿈
  const model = cloneSkinned(src), tall = WHO[name][1];
  model.traverse(o => { if (o.isMesh) { o.material = skin; o.castShadow = o.receiveShadow = true; o.frustumCulled = false; } });   // 걷는 동안 몸이 처음 자리 밖으로 나가도 그림
  const wrap = new THREE.Group(); wrap.add(model); wrap.scale.setScalar(tall);   // 파일은 키가 1
  if (av.wrap) { av.root.remove(av.wrap); av.mixer.stopAllAction(); av.skin.dispose(); }
  av.wrap = wrap; av.skin = skin; av.root.add(wrap); av.tall = tall; av.src = src; av.tag.position.y = tagY(av); av.hip = src.getObjectByName('Hips').position.y * tall;
  av.mixer = new THREE.AnimationMixer(model); av.acts = {};
  for (const c of clipsFor(src, moves, gait)) av.acts[c.name] = av.mixer.clipAction(c);
  av.cur = null; play(av, av.a, true); av.mixer.update(0.3);
}
const tagY = av => (isPosed(av.a) ? POSES[av.a].tag * av.tall + 0.2 : av.tall + 0.2);   // 이름표 높이 (몸의 바닥에서)
// 앉기·눕기 동작: 앉은 높이마다 다리 모양이 달라 그때 만듦 (캐릭터마다 기억해 다시 씀)
function poseAct(av, a) {
  if (!av.src) return null;
  const y = Math.round(av.ty / 2) * 2, key = a + '@' + y; if (av.acts[key]) return av.acts[key];
  const made = av.src.userData.poses ||= new Map(); if (made.size > 40) made.clear();
  if (!made.has(key)) made.set(key, poseClip(av.src, a, y, av.tall));
  return av.acts[key] = av.mixer.clipAction(made.get(key));
}
function play(av, a, now) {
  const step = STEP[av.a] && STEP[a], slow = isPosed(a) || isPosed(av.a) ? 0.4 : 0.2; av.a = a;
  const act = isPosed(a) ? poseAct(av, a) : av.acts[CLIP[a] || CLIP.idle]; if (!act || av.cur === act) return;
  act.reset(); if (step && av.cur) act.time = av.cur.time / av.cur.getClip().duration * act.getClip().duration;   // 걷기 ↔ 뛰기: 발 박자를 이어 감 (둘 다 0초에 왼발이 닿음)
  act.setLoop(ONCE.has(a) ? THREE.LoopOnce : THREE.LoopRepeat); act.clampWhenFinished = true;
  act.fadeIn(now ? 0 : slow).play();
  if (av.cur) av.cur.fadeOut(now ? 0 : slow);
  av.cur = act;
}
function say(av, text) {
  av.bubble.textContent = text; av.bubble.classList.remove('hidden');
  clearTimeout(av.bubbleT); av.bubbleT = setTimeout(() => av.bubble.classList.add('hidden'), Math.min(9000, 3500 + text.length * 120));
}
// 사람마다 색 (잡고 있는 가구 테두리·이름표)
const COLORS = ['#e8590c', '#7048e8', '#0ca678', '#d6336c', '#1c7ed6', '#f59f00', '#2b8a3e', '#ae3ec9'];
export const colorOf = id => COLORS[Math.abs(id | 0) % COLORS.length];
const clampN = (v, a, b) => Math.max(a, Math.min(b, v));
const angDiff = (a, b) => Math.atan2(Math.sin(b - a), Math.cos(b - a));

// ctx: { scene, SX, SZ, view(), spawn() → [x, z, 카메라 yaw], resolve(x, z) → 벽·가구를 비킨 [x, z], req, toast, el(id) }
export function initAvatars(ctx) {
  const group = new THREE.Group(); group.name = 'avatars'; ctx.scene.add(group);
  const $ = ctx.el;
  const people = new Map();   // id → avatar (나 포함)
  let meId = null, me = null, myLook = null, es = null, esPlan = null, retryT = 0, sent = '', sendT = 0, emoteT = 0;
  let third = (localStorage.getItem('interior_walkcam') || '3') === '3', camClose = false;
  const seenChat = new Set();
  const holds = new Map();   // 사람 id → {what, x, z, rot} (다른 사람이 잡고 있는 것)
  let myHold = null, sentHold = 'null';

  // ── 왼쪽 '나' 탭: 캐릭터 고르기 · 머리색 · 함께 보는 사람
  const charsEl = $('avChars'), hairEl = $('avHair');
  charsEl.innerHTML = CHARS.map(c => `<button type="button" data-v="${c}" title="${WHO[c][0]}"><img src="/avatar/${c}_t.webp?v=${V}" width="120" height="150" loading="lazy" alt=""><span>${WHO[c][0]}</span></button>`).join('');
  hairEl.innerHTML = HAIRS.map(c => `<button type="button" data-v="${c}" class="${c ? '' : 'orig'}" style="${c ? 'background:' + c : ''}" title="${c ? c : '원래 색'}" aria-label="${c ? '머리색 ' + c : '원래 머리색'}"></button>`).join('');
  function markLook() {
    if (!myLook) return;
    charsEl.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.v === myLook.char));
    hairEl.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.v === myLook.hair));
  }
  async function chooseLook(look) {
    myLook = look; markLook();
    if (me) setLook(me, look);
    const r = await ctx.req(API, { action: 'avatar', look });
    if (r.status !== 200) ctx.toast(String(r.data.message || '저장하지 못했어요').replace(/^❌\s*/, ''));
  }
  charsEl.onclick = e => { const b = e.target.closest('button'); if (b && myLook) chooseLook({ ...myLook, char: b.dataset.v }); };
  hairEl.onclick = e => { const b = e.target.closest('button'); if (b && myLook) chooseLook({ ...myLook, hair: b.dataset.v }); };
  function renderPeople() {
    const ul = $('avPeople'); ul.innerHTML = '';
    for (const av of people.values()) {
      const li = document.createElement('li'); li.textContent = av.name + (av.mine ? ' (나)' : '') + (av.stray ? ' · 동네 산책 중' : '');
      ul.appendChild(li);
    }
    const n = people.size;
    $('chatWho').textContent = n > 1 ? `함께 보는 사람 ${n}명` : '혼자 보는 중'; $('chatHead').title = `채팅 · ${$('chatWho').textContent}`;
    $('avCount').textContent = n > 1 ? n : ''; $('chatN').textContent = n > 1 ? n : '';
  }

  // ── 사람 넣기·빼기
  function upsert(p) {
    let av = people.get(p.id);
    if (!av) { av = makeAvatar(p.name, p.id === meId); people.set(p.id, av); group.add(av.root); }
    if (p.look) setLook(av, p.look);
    if (p.pos) moveTo(av, p.pos, !av.placed);
    av.root.visible = av.placed;
    if (av.mine) { me = av; myLook = p.look || myLook; markLook(); }
    return av;
  }
  function moveTo(av, p, jump) {
    av.tx = p.x; av.ty = p.y || 0; av.tz = p.z; av.tyaw = p.yaw;
    if (jump) { av.x = p.x; av.y = av.ty; av.z = p.z; av.yaw = p.yaw; }
    av.placed = true; av.root.visible = true;
    if (p.a && (p.a !== av.a || isPosed(p.a))) play(av, p.a);
  }
  function drop(id) {
    const av = people.get(id); if (!av) return;
    group.remove(av.root); av.tag.element.remove(); if (av.skin) av.skin.dispose(); av.loading++; people.delete(id);
    if (av === me) me = null;
  }
  function clearAll() { for (const id of [...people.keys()]) drop(id); seenChat.clear(); holds.clear(); sentHold = 'null'; if (ctx.onHold) ctx.onHold(); $('chatLog').innerHTML = ''; delete $('chatLog').dataset.day; renderPeople(); }

  // ── 채팅
  const logEl = $('chatLog');
  // 보낸 시각 at: 서버 'YYYY-MM-DD HH:MM:SS' → 말 오른쪽에 '오전 9:14', 날이 바뀌는 곳에 '오늘'·'어제 · 12월 16일' 줄
  const ymd = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  function dayLabel(day) {
    const now = new Date(), y = new Date(now); y.setDate(now.getDate() - 1);
    const [Y, M, D] = day.split('-').map(Number), md = `${M}월 ${D}일`;
    return day === ymd(now) ? '오늘' : day === ymd(y) ? `어제 · ${md}` : Y === now.getFullYear() ? md : `${Y}년 ${md}`;
  }
  function clock(at) {
    const [h, mi] = at.slice(11, 16).split(':').map(Number);
    return `${h < 12 ? '오전' : '오후'} ${h % 12 || 12}:${String(mi).padStart(2, '0')}`;
  }
  function logLine(cls, who, text, at) {
    const ok = typeof at === 'string' && /^\d{4}-\d\d-\d\d \d\d:\d\d/.test(at);
    if (ok && at.slice(0, 10) !== logEl.dataset.day) {
      logEl.dataset.day = at.slice(0, 10);
      const d = document.createElement('li'); d.className = 'day'; d.textContent = dayLabel(logEl.dataset.day); logEl.appendChild(d);
    }
    const li = document.createElement('li'); li.className = cls;
    if (who) { const b = document.createElement('b'); b.textContent = who; li.appendChild(b); }
    const s = document.createElement('span'); s.textContent = text; li.appendChild(s);
    if (ok) { const t = document.createElement('time'); t.dateTime = at.replace(' ', 'T'); t.textContent = clock(at); t.title = at.slice(0, 16); li.appendChild(t); }
    logEl.appendChild(li);
    while (logEl.children.length > 120) logEl.firstChild.remove();
    logEl.scrollTop = logEl.scrollHeight;
  }
  function gotChat(m, old) {
    if (seenChat.has(m.id)) return; seenChat.add(m.id);
    logLine(m.uid === meId ? 'mine' : '', m.name, m.text, m.at);
    if (old) return;
    const av = people.get(m.uid); if (av) say(av, m.text);
    if ($('chatBox').classList.contains('fold') && m.uid !== meId) {
      const u = $('chatUnread'); u.textContent = (+u.textContent || 0) + 1;
      peek(m.name, m.text);
    }
  }
  // 접어 둔 동안 새 말: 한 줄 미리보기를 몇 초 보이고 짧게 떨림 (휴대폰), 누르면 채팅을 펼침
  let peekT = 0;
  function peek(name, text) {
    const el = $('chatPeek'); el.querySelector('b').textContent = name; el.querySelector('span').textContent = text;
    el.classList.remove('hidden'); el.style.animation = 'none'; void el.offsetWidth; el.style.animation = '';
    clearTimeout(peekT); peekT = setTimeout(() => el.classList.add('hidden'), Math.min(7000, 3500 + text.length * 60));
    try { if (navigator.vibrate && document.visibilityState === 'visible') navigator.vibrate(30); } catch (err) { /* 떨림 막힘 */ }
  }
  $('chatPeek').onclick = e => { e.stopPropagation(); setFold(false, true); $('chatIn').focus({ preventScroll: true }); };
  $('chatForm').onsubmit = async e => {
    e.preventDefault();
    const inp = $('chatIn'), text = inp.value.trim(); if (!text || !esPlan) return;
    inp.value = '';
    const r = await ctx.req(API, { action: 'chat', id: esPlan, text });
    if (r.status !== 200) { inp.value = text; ctx.toast(String(r.data.message || '보내지 못했어요').replace(/^❌\s*/, '')); return; }
    gotChat(r.data.chat);
  };
  $('chatIn').addEventListener('keydown', e => { e.stopPropagation(); if (e.key === 'Escape') e.target.blur(); });
  // 접으면 둥근 단추만. 넓은 화면(PC)에서는 혼자면 접고 누가 들어오면 펼침. 직접 접거나 펼치면(byHand) 그 도면을 보는 동안 그대로.
  // 휴대폰은 늘 접힌 채로 시작하고 저절로 펼치지 않음
  const phone = matchMedia('(max-width: 760px)');
  let byHand = false, foldT = 0;
  function autoFold(wait) {
    clearTimeout(foldT); if (byHand || phone.matches) return;
    if (people.size > 1) setFold(false);
    else if (wait) foldT = setTimeout(autoFold, 4000);   // 나갔다 바로 돌아오기도 하고(새로 고침), '나갔어요'도 읽게 조금 뒤에
    else if (document.activeElement !== $('chatIn') && !$('chatIn').value) setFold(true);   // 쓰는 중이면 그대로
  }
  function setFold(on, hand) {
    if (hand) byHand = true;
    if (on === $('chatBox').classList.contains('fold')) return;
    $('chatBox').classList.toggle('fold', on); $('chatHead').setAttribute('aria-expanded', !on);
    if (!on) { $('chatUnread').textContent = ''; logEl.scrollTop = logEl.scrollHeight; $('chatPeek').classList.add('hidden'); }
  }
  $('chatHead').onclick = () => setFold(!$('chatBox').classList.contains('fold'), true);
  // 채팅창 투명도: ◐ 누르면 막대가 펼쳐짐 · 값은 이 기기에 기억 (20~100%, 바탕만 흐려짐)
  function setOpacity(v) {
    v = Math.max(20, Math.min(100, Math.round(+v || 94)));
    $('chatBox').style.setProperty('--chat-a', (v / 100).toFixed(2)); $('chatOpIn').value = v; $('chatOpV').textContent = v + '%';
    return v;
  }
  setOpacity(localStorage.getItem('interior_chat_alpha') || 94);
  $('chatOpIn').oninput = e => localStorage.setItem('interior_chat_alpha', setOpacity(e.target.value));
  $('chatOpIn').addEventListener('keydown', e => e.stopPropagation());   // 방향키가 가구·걷기로 가지 않게
  $('chatOp').onclick = () => {
    const on = $('chatOpRow').classList.toggle('hidden') === false;
    $('chatOp').setAttribute('aria-expanded', on ? 'true' : 'false');
  };
  setFold(true);
  // Enter: 채팅 칸으로 (입력 칸 밖에서)
  addEventListener('keydown', e => {
    if (e.key !== 'Enter' || /INPUT|SELECT|TEXTAREA|BUTTON/.test(document.activeElement.tagName) || !esPlan) return;
    e.preventDefault(); setFold(false, true); $('chatIn').focus();
  });
  $('emotes').innerHTML = EMOTES.map(([k, t]) => `<button type="button" data-a="${k}">${t}</button>`).join('');
  $('emotes').onclick = e => { const b = e.target.closest('button'); if (b) emote(b.dataset.a); };
  function emote(a) {
    if (!me || !me.placed) return;
    if (a === 'floor') { ctx.sitFloor(); return; }   // 서 있는 자리에 앉음 (움직이거나 '일어나기'를 누를 때까지)
    ctx.standUp();
    play(me, a); clearTimeout(emoteT);
    const clip = me.acts[CLIP[a]]; const ms = ONCE.has(a) ? (clip ? clip.getClip().duration * 1000 + 600 : 1500) : 4000;
    emoteT = setTimeout(() => { if (me && me.a === a) play(me, 'idle'); }, ms);
    sendNow();
  }

  // ── 연결 (SSE)
  function connect(planId) {
    if (es) { es.close(); es = null; }
    if (planId !== esPlan) byHand = false;
    clearTimeout(retryT); clearAll(); esPlan = planId; meId = null; sent = '';
    if (!planId) return;
    es = new EventSource(`${API}/live?plan=${planId}`);
    const on = (ev, fn) => es.addEventListener(ev, e => { try { fn(JSON.parse(e.data)); } catch (err) { /* 잘못 온 소식 */ } });
    on('hello', h => {
      meId = h.me; const ids = new Set(h.people.map(p => p.id));
      for (const id of [...people.keys()]) if (!ids.has(id)) drop(id);
      for (const p of h.people) upsert(p);
      if (me && !me.placed) {   // 처음 들어옴: 현관 안쪽에, 사람마다 옆으로 조금씩 비켜 섬 (겹치지 않게)
        const [x, z, yaw] = ctx.spawn(), side = ((meId % 5) - 2) * 45;
        const [sx, sz] = ctx.resolve(x + Math.cos(yaw) * side, z - Math.sin(yaw) * side);
        moveTo(me, { x: sx, z: sz, yaw, a: 'idle' }, true);
      }
      sent = ''; sendNow(); sentHold = 'null'; sendHold();
      for (const m of h.chat) gotChat(m, true);
      holds.clear(); for (const x of h.holds || []) if (x.id !== meId) holds.set(x.id, x);
      if (ctx.onHold) ctx.onHold();
      if (ctx.onHello) ctx.onHello(h);
      renderPeople(); autoFold();
    });
    on('edit', m => { if (ctx.onEdit) ctx.onEdit(m); });
    on('reload', m => { if (ctx.onReload) ctx.onReload(m); });
    on('door', m => { if (ctx.onDoor) ctx.onDoor(m); });
    on('hold', x => { if (x.what) holds.set(x.id, x); else holds.delete(x.id); if (ctx.onHold) ctx.onHold(); });
    on('join', p => { upsert(p); logLine('sys', '', `${p.name}님이 들어왔어요`); renderPeople(); autoFold(); });
    on('leave', p => { const av = people.get(p.id); if (av) logLine('sys', '', `${av.name}님이 나갔어요`); drop(p.id); if (holds.delete(p.id) && ctx.onHold) ctx.onHold(); renderPeople(); autoFold(true); });
    on('move', p => { const av = people.get(p.id); if (av && !av.mine) moveTo(av, p, !av.placed); });
    on('look', p => { const av = people.get(p.id); if (av) setLook(av, p.look); if (p.id === meId) { myLook = p.look; markLook(); } });
    on('chat', m => gotChat(m));
    es.onerror = () => {
      if (es && es.readyState === EventSource.CLOSED) {   // 서버가 거절(도면 지움 등): 잠시 뒤 다시
        es = null; retryT = setTimeout(() => { if (esPlan === planId) connect(planId); }, 8000);
      }
    };
  }

  // ── 내 움직임 보내기
  function state() { return me && me.placed ? { x: Math.round(me.x * 10) / 10, z: Math.round(me.z * 10) / 10, yaw: Math.round(me.yaw * 100) / 100, a: me.a, ...(me.y ? { y: Math.round(me.y) } : {}) } : null; }
  async function sendNow() {
    const s = state(); if (!s || !esPlan || !meId) return;
    const k = JSON.stringify(s); if (k === sent) return;
    sent = k; const r = await ctx.req(API, { action: 'move', id: esPlan, ...s });
    if (r.data && r.data.taken && isPosed(me && me.a)) ctx.onTaken();   // 거의 같은 때에 다른 사람이 먼저 앉음
  }
  // 내가 잡고 있는 가구 (고름 · 끄는 중이면 자리도): 바뀐 것만 보냄
  async function sendHold() {
    if (!esPlan || !meId) return;
    const k = JSON.stringify(myHold); if (k === sentHold) return;
    sentHold = k; await ctx.req(API, { action: 'hold', id: esPlan, ...(myHold || { what: null }) });
  }
  setInterval(() => { sendNow(); sendHold(); }, 150);

  // ── 매 화면 (interior.js의 loop)
  const camRay = new THREE.Raycaster(), tv = new THREE.Vector3(), cv = new THREE.Vector3(); let camUp = HEIGHT * 0.83;
  function frame(dt) {
    const walking = ctx.view() === 'walk';
    if (faded.size && (!walking || !third)) clearFade();
    for (const av of people.values()) {
      if (!av.placed) continue;
      if (!av.mine) {
        const k = 1 - Math.exp(-dt * 9);
        av.x += (av.tx - av.x) * k; av.y += (av.ty - av.y) * k; av.z += (av.tz - av.z) * k; av.yaw += angDiff(av.yaw, av.tyaw) * k;
      }
      const o = av.off, ko = Math.exp(-dt * 7); for (const i in o) o[i] = Math.abs(o[i]) < 0.001 ? 0 : o[i] * ko;
      av.root.position.set(ctx.SX(av.x + o.x), (av.y + o.y) / 100, ctx.SZ(av.z + o.z)); av.root.rotation.set(0, av.yaw + o.yaw, 0, 'YXZ');
      if (av.a === 'swing') {   // 그네: 매단 곳을 가운데로 앞뒤로 (흔들림은 천천히 커짐)
        av.sw += (1 - av.sw) * Math.min(1, dt * 0.7); const t = swingAt(av.x, av.z) * av.sw, f = SWING_L * Math.sin(t);
        av.root.position.x -= Math.sin(av.yaw) * f; av.root.position.z -= Math.cos(av.yaw) * f; av.root.position.y += SWING_L * (1 - Math.cos(t)); av.root.rotation.x = t;
      } else av.sw = 0;
      const stray = ctx.strayed(av.x, av.z); if (stray !== av.stray) { av.stray = stray; renderPeople(); }   // 동네를 안 그리는 화면에서는 멀리 나간 사람을 감추고 이름 옆에 표시
      av.tag.position.y += (tagY(av) - av.tag.position.y) * Math.min(1, dt * 7);
      av.root.visible = !stray && !(av.mine && walking && (!third || camClose));   // 1인칭이거나 카메라가 몸에 붙으면 내 몸은 숨김
      av.tag.visible = av.root.visible;
      if (av.mixer) {
        // 걷기·뛰기는 실제로 움직인 빠르기에 맞춰 발을 디딤
        const go = av.px === null || dt <= 0 ? av.v : Math.min(4, Math.hypot(av.x - av.px, av.z - av.pz) / 100 / dt), k = STEP[av.a];
        av.v += (go - av.v) * Math.min(1, dt * 8);
        if (k && av.cur) av.cur.timeScale = clampN(av.v / (k * av.hip), 0.35, 1.5);
        av.mixer.update(dt);
      }
      av.px = av.x; av.pz = av.z;
    }
  }
  // 걸어 보기: interior.js의 walkStep이 부름. 내 아바타를 걸음 자리에 두고, 3인칭이면 카메라를 뒤에
  function walkUpdate(walk, moved, run, cam, walls, ceilH) {
    if (!me) return false;
    me.x = walk.x; me.z = walk.z; me.yaw = walk.yaw; me.placed = true;   // 이 캐릭터들은 -z를 봄 = 카메라와 같은 쪽
    const busy = me.a !== 'idle' && me.a !== 'walk' && me.a !== 'run', sat = isPosed(me.a) ? POSES[me.a] : null;
    if (sat) { /* 앉아 있음: seat()가 정한 그대로 */ } else if (moved) { if (busy) clearTimeout(emoteT); play(me, run ? 'run' : 'walk'); } else if (!busy) play(me, 'idle');
    if (!third) { if (faded.size) clearFade(); return false; }
    camUp += ((sat ? me.y / 100 + sat.look * me.tall : HEIGHT * 0.83) - camUp) * Math.min(1, (walk.dt || 0.016) * 7);   // 앉으면 천천히 낮게
    tv.set(ctx.SX(walk.x + me.off.x), Math.min(camUp, ceilH - 0.35), ctx.SZ(walk.z + me.off.z));   // 가슴~어깨 높이를 봄
    // 세로로 긴 화면(휴대폰)은 좌우가 좁아 더 뒤에서
    const far = 2.3 * (walk.zoom || 1) / Math.sqrt(Math.min(1, Math.max(0.4, cam.aspect))), cy = walk.yaw + (walk.oy || 0), pt = walk.pitch + (walk.op || 0), cp = Math.cos(pt);   // oy·op: 왼쪽 끌기로 카메라만 돌린 만큼
    cv.set(Math.sin(cy) * cp, -Math.sin(pt), Math.cos(cy) * cp).normalize();   // 카메라가 놓일 쪽 (보는 쪽의 반대)
    // 카메라는 늘 제 거리에: 아바타와 카메라 사이에 있는 벽은 당겨 오지 않고 반쯤 비치게 (fadeWalls)
    const dist = ctx.camReach(tv, cv, far); camRay.set(tv, cv); camRay.far = dist;
    const wallSet = new Set(walls), between = new Set();
    for (const h of camRay.intersectObjects(walls, true)) { let o = h.object; while (o && !wallSet.has(o)) o = o.parent; if (o) between.add(o); }
    fadeWalls(between, walk.dt || 0.016);
    cam.position.copy(tv).addScaledVector(cv, dist);
    cam.position.y = clampN(cam.position.y, 0.25, ctx.camTop(cam.position.x, cam.position.z, ceilH - 0.08));
    camClose = cam.position.distanceTo(tv) < 0.75;
    cam.lookAt(tv.x, tv.y + 0.05, tv.z);
    return true;
  }
  // 벽 반투명: 가리는 벽만 재질을 복제해 투명하게, 다 보이게 되면 원래 재질로 (복제한 것은 버림)
  const faded = new Set();
  const FADE = 0.22;   // 집 밖에서 벽을 등지면 벽이 화면을 다 덮으므로 거의 안 보이게 (fadeWalls)
  function setWallAlpha(w, a) {
    if (a >= 0.995) {
      if (!w.userData.fadeOn) return;
      w.traverse(o => { if (o.userData.matOrig) { const c = o.material; (Array.isArray(c) ? c : [c]).forEach(m => m.dispose()); o.material = o.userData.matOrig; delete o.userData.matOrig; } });
      w.userData.fadeOn = false; w.userData.fade = 1; faded.delete(w); return;
    }
    if (!w.userData.fadeOn) {
      w.traverse(o => {
        if (!o.isMesh || !o.material) return;
        o.userData.matOrig = o.material;
        const mk = m => { const c = m.clone(); c.transparent = true; c.depthWrite = false; c.userData.op0 = m.transparent ? m.opacity : 1; return c; };
        o.material = Array.isArray(o.material) ? o.material.map(mk) : mk(o.material);
      });
      w.userData.fadeOn = true; faded.add(w);
    }
    w.userData.fade = a;
    w.traverse(o => { if (o.userData.matOrig) (Array.isArray(o.material) ? o.material : [o.material]).forEach(m => { m.opacity = m.userData.op0 * a; }); });
  }
  function fadeWalls(between, dt) {
    const k = Math.min(1, dt * 10);
    for (const w of between) if (!faded.has(w)) { w.userData.fade = 1; setWallAlpha(w, 0.99); }
    for (const w of [...faded]) {
      if (!w.parent) { faded.delete(w); continue; }   // 방을 다시 그려 없어진 벽
      const tgt = between.has(w) ? (ctx.isOut() ? 0.03 : FADE) : 1, cur = w.userData.fade ?? 1;
      setWallAlpha(w, cur + (tgt - cur) * k);
    }
  }
  function clearFade() { for (const w of [...faded]) setWallAlpha(w, 1); }
  function setThird(on) { third = on; localStorage.setItem('interior_walkcam', on ? '3' : '1'); $('walkCam').textContent = on ? '3인칭' : '1인칭'; }
  $('walkCam').onclick = () => setThird(!third);
  setThird(third);

  return {
    setPlan: id => { if (id !== esPlan) connect(id); },
    setHold: h => { myHold = h; },
    holds: () => [...holds.entries()].map(([id, x]) => ({ ...x, id, name: (people.get(id) || {}).name || '', color: colorOf(id) })),
    colorOf,
    setMyLook: look => { if (!myLook && look) { myLook = look; markLook(); } },
    frame, walkUpdate,
    isThird: () => third,
    myPos: () => (me && me.placed ? { x: me.x, y: me.y, z: me.z, yaw: me.yaw, a: me.a } : null),
    myTall: () => (me ? me.tall : HEIGHT),
    // 앉기·눕기 (s: {a, x, y, z, yaw}) · 일어나기 (null이면 to 자리에 섬). glide: 지금 보이는 자리에서 스르르 옮겨 감
    seat: (s, to, glide = true) => {
      if (!me) return;
      const p = s || { ...to, y: 0, a: 'idle' }, o = me.off;
      if (glide) Object.assign(o, { x: me.x + o.x - p.x, y: me.y + o.y - p.y, z: me.z + o.z - p.z, yaw: angDiff(p.yaw, me.yaw + o.yaw) });
      Object.assign(me, { x: p.x, y: p.y, z: p.z, yaw: p.yaw, tx: p.x, ty: p.y, tz: p.z, tyaw: p.yaw, placed: true }); clearTimeout(emoteT); play(me, p.a);
    },
    // 앉아 있는 사람들 (others: 나 빼고): [{a, x, y, z, yaw}]
    sitting: others => [...people.values()].filter(av => av.placed && isPosed(av.a) && !(others && av.mine)).map(av => ({ a: av.a, x: av.mine ? av.x : av.tx, y: av.mine ? av.y : av.ty, z: av.mine ? av.z : av.tz, yaw: av.mine ? av.yaw : av.tyaw, sw: av.sw })),
    // 1인칭 눈 자리 (앉거나 누웠을 때): [x cm, y m, z cm]
    eye: () => { const p = me && POSES[me.a]; if (!p) return null; const [b, up] = p.eye, t = me.tall; return [me.x + me.off.x + Math.sin(me.yaw) * b * t * 100, (me.y + me.off.y) / 100 + up * t, me.z + me.off.z + Math.cos(me.yaw) * b * t * 100]; },
    moved: () => sendNow(),
    // 걸어 보기에서 문을 열고 닫음 → 같은 도면을 보는 사람에게 (도면엔 저장하지 않음)
    door: async (what, open) => { if (esPlan && meId) await ctx.req(API, { action: 'door', id: esPlan, what, open }); },
    emote,
  };
}
