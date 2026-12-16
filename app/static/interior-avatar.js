// 3D 인테리어 아바타 · 함께 보기 · 채팅 (서버 interior_live.py). interior.js가 initAvatars(ctx)로 붙임
// - 캐릭터: RG Poly Cartoon City 무료판(CC0) 16명, /avatar/<이름>.glb (그림은 /avatar/atlas.png 하나를 같이 씀), 동작은 /avatar/anims.glb
// - 같은 도면을 보는 사람: /api/ledger/interior/live (SSE)로 들어옴·움직임·꾸밈·채팅·나감을 받음. 내 움직임은 0.15초마다 바뀐 것만 보냄
// - 걸어 보기 문: door(누가 문을 열고 닫음) 소식은 ctx.onDoor로, hello의 doors(지금 열린 문)는 ctx.onHello에서 받음
// - 함께 고치기: 같은 SSE로 edit(다른 사람이 고친 조각)·reload(도면 전체 저장)·hold(누가 어느 가구를 잡고 있는지)를 받아 ctx.onEdit·onReload·onHold로 넘김
// - 위치는 도면 좌표(cm), 방향 yaw는 걸어 보기 카메라와 같은 값 (몸이 -z를 보는 캐릭터라 돌리면 그대로 보는 쪽). 채팅 글은 textContent로만 넣음
import * as THREE from '/vendor/three/three.module.min.js';
import { GLTFLoader } from '/vendor/three/addons/loaders/GLTFLoader.js';
import { clone as cloneSkinned } from '/vendor/three/addons/utils/SkeletonUtils.js';
import { CSS2DObject } from '/vendor/three/addons/renderers/CSS2DRenderer.js';

const V = 1;   // 아바타 파일을 바꾸면 올림 (브라우저가 오래 보관함)
export const CHARS = ['Character_1_2_2', 'Character_2_1_3', 'Character_3_2_3', 'Character_4_1_1', 'Character_5_2_3', 'Character_5_3_1',
  'Character_6_2_2', 'Character_8_3_1', 'Character_9_3_4', 'Character_9_5_7', 'Character_10_4_3', 'Character_11_3_1',
  'Character_B_1', 'PoliceMan_A_4_1', 'Character_Z_4', 'Character_Z_9'];
const HAIRS = ['', '#262626', '#5a3825', '#8b5a2b', '#c9a27a', '#efd08a', '#a3a3a3', '#f2f2f2', '#e07aa0', '#5b7fd6', '#c0392b'];
const CLIP = { idle: 'Idle_A', walk: 'Walk_A', run: 'Runing_A', look: 'LookingAround', stretch: 'Idle_B', jump: 'Jump_B_Full', pose: 'FightM_Pose', fall: 'Death_A' };
const ONCE = new Set(['look', 'stretch', 'jump', 'fall']);   // 한 번 하고 멈춤 (나머지는 되풀이)
export const EMOTES = [['look', '두리번'], ['stretch', '기지개'], ['jump', '점프'], ['pose', '포즈'], ['fall', '쓰러지기']];
export const HEIGHT = 1.7;   // m, 아바타 키 (실제 성인 정도 · 문 높이 2.1m)
const SLIM = 0.8, HEAD = 0.85;  // 만화 캐릭터를 사람 비율에 가깝게: 몸 폭·두께 80%, 머리 85% (작아진 만큼 키에 맞춰 몸이 길어짐)
const API = '/api/ledger/interior';

const loader = new GLTFLoader();
let atlas = null, atlasReady = null;
const atlasTex = () => atlas || (atlas = Object.assign(new THREE.TextureLoader().load(`/avatar/atlas.png?v=${V}`, () => atlasDone()), { flipY: false, colorSpace: THREE.SRGBColorSpace }));
let atlasDone = () => {};
atlasReady = new Promise(r => { atlasDone = r; });
const tmpl = {};             // 캐릭터 이름 → Promise<{scene, scale}>
let animsP = null;           // Promise<AnimationClip[]>
function loadChar(name) {
  return tmpl[name] || (tmpl[name] = loader.loadAsync(`/avatar/${name}.glb?v=${V}`).then(g => g.scene));
}
function loadAnims() {
  return animsP || (animsP = loader.loadAsync(`/avatar/anims.glb?v=${V}`).then(g => g.animations));
}
// 캐릭터에 없는 뼈(Root·IK)의 움직임은 빼고 붙임. 머리 크기 움직임도 뺌 (줄여 둔 머리가 되돌아가지 않게)
function clipsFor(model, clips) {
  const names = new Set(); model.traverse(o => names.add(o.name));
  return clips.map(c => new THREE.AnimationClip(c.name, c.duration, c.tracks.filter(t => names.has(t.name.split('.')[0]) && t.name !== 'Head.scale')));
}
// 머리를 줄임 (동작을 붙이기 전에, 키를 재기 전에 한 번)
function smallHead(model) { const h = model.getObjectByName('Head'); if (h) h.scale.multiplyScalar(HEAD); }
function paint(model, hair) {
  model.traverse(o => {
    if (!o.isMesh) return;
    o.castShadow = true; o.frustumCulled = false;   // 걷는 동안 몸이 처음 자리 밖으로 나가도 그림
    const m = o.material = o.material.clone();
    if (m.name === 'Hair' && hair) { m.map = null; m.color.set(hair); } else { m.map = atlasTex(); m.color.set('#ffffff'); }
    m.roughness = 0.85; m.metalness = 0; m.needsUpdate = true;
  });
}

// 아바타 하나 (나 · 다른 사람)
function makeAvatar(name, mine) {
  const root = new THREE.Group();
  const tagEl = document.createElement('div'); tagEl.className = 'av-tag' + (mine ? ' me' : '');
  const bubble = document.createElement('div'); bubble.className = 'av-bubble hidden';
  const nm = document.createElement('span'); nm.className = 'av-name'; nm.textContent = name;
  tagEl.append(bubble, nm);
  const tag = new CSS2DObject(tagEl); tag.position.y = HEIGHT + 0.22; root.add(tag);
  return { root, tag, tagEl, bubble, nm, name, mine, wrap: null, mixer: null, acts: {}, cur: null, a: 'idle', look: null, loading: 0,
    x: 0, z: 0, yaw: 0, tx: 0, tz: 0, tyaw: 0, placed: false, bubbleT: 0 };
}
async function setLook(av, look) {
  const key = look.char + '|' + look.hair; if (av.look === key) return;
  av.look = key; const n = ++av.loading;
  const [src, clips] = await Promise.all([loadChar(look.char), loadAnims()]);
  if (n !== av.loading) return;   // 그사이 또 바꿈
  const model = cloneSkinned(src); paint(model, look.hair); smallHead(model);
  const wrap = new THREE.Group(); wrap.add(model);
  if (av.wrap) av.root.remove(av.wrap);
  av.wrap = wrap; av.root.add(wrap);
  av.mixer = new THREE.AnimationMixer(model); av.acts = {};
  for (const c of clipsFor(model, clips)) av.acts[c.name] = av.mixer.clipAction(c);
  av.cur = null; play(av, av.a, true); av.mixer.update(0.3);
  if (!src.userData.scale) {   // 서 있는 모양으로 키를 재서 맞춤 (캐릭터마다 한 번)
    model.updateMatrixWorld(true);
    const bb = new THREE.Box3().setFromObject(model, true); src.userData.scale = HEIGHT / Math.max(0.1, bb.max.y - bb.min.y);
  }
  wrap.scale.set(src.userData.scale * SLIM, src.userData.scale, src.userData.scale * SLIM);
}
function play(av, a, now) {
  av.a = a;
  const act = av.acts[CLIP[a] || CLIP.idle]; if (!act || av.cur === act) return;
  act.reset(); act.setLoop(ONCE.has(a) ? THREE.LoopOnce : THREE.LoopRepeat); act.clampWhenFinished = true;
  act.fadeIn(now ? 0 : 0.2).play();
  if (av.cur) av.cur.fadeOut(now ? 0 : 0.2);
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
  charsEl.innerHTML = CHARS.map((c, i) => `<button type="button" data-v="${c}" title="${c.includes('_Z_') ? '좀비' : c.startsWith('Police') ? '경찰' : i + 1 + '번'}"><img alt=""><span>${c.includes('_Z_') ? '좀비' : c.startsWith('Police') ? '경찰' : i + 1}</span></button>`).join('');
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
  // 캐릭터 얼굴 그림: 작은 화면 하나로 한 번씩 찍어 둠 ('나' 탭을 처음 열 때)
  let thumbsDone = false;
  async function makeThumbs() {
    if (thumbsDone) return; thumbsDone = true;
    const W = 120, H = 150, r = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    r.setSize(W, H); r.outputColorSpace = THREE.SRGBColorSpace;
    const sc = new THREE.Scene(); sc.add(new THREE.HemisphereLight('#ffffff', '#9a8a78', 2.2));
    const d = new THREE.DirectionalLight('#fff', 1.6); d.position.set(1, 2, 3); sc.add(d);
    const cam = new THREE.PerspectiveCamera(30, W / H, 0.1, 20);
    atlasTex(); const [clips] = await Promise.all([loadAnims(), atlasReady]);   // 그림이 오기 전에 찍으면 까맣게 나옴
    for (const b of charsEl.querySelectorAll('button')) {
      const src = await loadChar(b.dataset.v), model = cloneSkinned(src); paint(model, ''); smallHead(model); model.scale.set(SLIM, 1, SLIM);
      const mx = new THREE.AnimationMixer(model), idle = clipsFor(model, clips).find(c => c.name === CLIP.idle);
      if (idle) { mx.clipAction(idle).play(); mx.update(0.5); }
      sc.add(model); model.updateMatrixWorld(true);
      const bb = new THREE.Box3().setFromObject(model, true), h = bb.max.y - bb.min.y, cy = bb.min.y + h * 0.72;
      cam.position.set(0, cy, -h * 1.25); cam.lookAt(0, cy - h * 0.06, 0);   // 얼굴은 -z 쪽
      r.render(sc, cam); b.querySelector('img').src = r.domElement.toDataURL('image/png');
      sc.remove(model);
    }
    r.dispose(); r.forceContextLoss();
  }

  function renderPeople() {
    const ul = $('avPeople'); ul.innerHTML = '';
    for (const av of people.values()) {
      const li = document.createElement('li'); li.textContent = av.name + (av.mine ? ' (나)' : '');
      ul.appendChild(li);
    }
    const n = people.size;
    $('chatWho').textContent = n > 1 ? `함께 보는 사람 ${n}명` : '혼자 보는 중';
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
    av.tx = p.x; av.tz = p.z; av.tyaw = p.yaw;
    if (jump) { av.x = p.x; av.z = p.z; av.yaw = p.yaw; }
    av.placed = true; av.root.visible = true;
    if (p.a && p.a !== av.a) play(av, p.a);
  }
  function drop(id) {
    const av = people.get(id); if (!av) return;
    group.remove(av.root); av.tag.element.remove(); people.delete(id);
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
  $('chatPeek').onclick = e => { e.stopPropagation(); setFold(false); $('chatIn').focus({ preventScroll: true }); };
  $('chatForm').onsubmit = async e => {
    e.preventDefault();
    const inp = $('chatIn'), text = inp.value.trim(); if (!text || !esPlan) return;
    inp.value = '';
    const r = await ctx.req(API, { action: 'chat', id: esPlan, text });
    if (r.status !== 200) { inp.value = text; ctx.toast(String(r.data.message || '보내지 못했어요').replace(/^❌\s*/, '')); return; }
    gotChat(r.data.chat);
  };
  $('chatIn').addEventListener('keydown', e => { e.stopPropagation(); if (e.key === 'Escape') e.target.blur(); });
  function setFold(on) {
    $('chatBox').classList.toggle('fold', on); localStorage.setItem('interior_chat_fold', on ? '1' : '');
    if (!on) { $('chatUnread').textContent = ''; logEl.scrollTop = logEl.scrollHeight; $('chatPeek').classList.add('hidden'); }
  }
  $('chatHead').onclick = () => setFold(!$('chatBox').classList.contains('fold'));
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
  setFold(localStorage.getItem('interior_chat_fold') === '1' || matchMedia('(max-width: 760px)').matches);
  // Enter: 채팅 칸으로 (입력 칸 밖에서)
  addEventListener('keydown', e => {
    if (e.key !== 'Enter' || /INPUT|SELECT|TEXTAREA|BUTTON/.test(document.activeElement.tagName) || !esPlan) return;
    e.preventDefault(); setFold(false); $('chatIn').focus();
  });
  $('emotes').innerHTML = EMOTES.map(([k, t]) => `<button type="button" data-a="${k}">${t}</button>`).join('');
  $('emotes').onclick = e => { const b = e.target.closest('button'); if (b) emote(b.dataset.a); };
  function emote(a) {
    if (!me || !me.placed) return;
    play(me, a); clearTimeout(emoteT);
    const clip = me.acts[CLIP[a]]; const ms = ONCE.has(a) ? (clip ? clip.getClip().duration * 1000 + 600 : 1500) : 4000;
    emoteT = setTimeout(() => { if (me && me.a === a) play(me, 'idle'); }, ms);
    sendNow();
  }

  // ── 연결 (SSE)
  function connect(planId) {
    if (es) { es.close(); es = null; }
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
      renderPeople();
    });
    on('edit', m => { if (ctx.onEdit) ctx.onEdit(m); });
    on('reload', m => { if (ctx.onReload) ctx.onReload(m); });
    on('door', m => { if (ctx.onDoor) ctx.onDoor(m); });
    on('hold', x => { if (x.what) holds.set(x.id, x); else holds.delete(x.id); if (ctx.onHold) ctx.onHold(); });
    on('join', p => { upsert(p); logLine('sys', '', `${p.name}님이 들어왔어요`); renderPeople(); });
    on('leave', p => { const av = people.get(p.id); if (av) logLine('sys', '', `${av.name}님이 나갔어요`); drop(p.id); if (holds.delete(p.id) && ctx.onHold) ctx.onHold(); renderPeople(); });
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
  function state() { return me && me.placed ? { x: Math.round(me.x * 10) / 10, z: Math.round(me.z * 10) / 10, yaw: Math.round(me.yaw * 100) / 100, a: me.a } : null; }
  async function sendNow() {
    const s = state(); if (!s || !esPlan || !meId) return;
    const k = JSON.stringify(s); if (k === sent) return;
    sent = k; await ctx.req(API, { action: 'move', id: esPlan, ...s });
  }
  // 내가 잡고 있는 가구 (고름 · 끄는 중이면 자리도): 바뀐 것만 보냄
  async function sendHold() {
    if (!esPlan || !meId) return;
    const k = JSON.stringify(myHold); if (k === sentHold) return;
    sentHold = k; await ctx.req(API, { action: 'hold', id: esPlan, ...(myHold || { what: null }) });
  }
  setInterval(() => { sendNow(); sendHold(); }, 150);

  // ── 매 화면 (interior.js의 loop)
  const camRay = new THREE.Raycaster(), tv = new THREE.Vector3(), cv = new THREE.Vector3();
  function frame(dt) {
    const walking = ctx.view() === 'walk';
    if (faded.size && (!walking || !third)) clearFade();
    for (const av of people.values()) {
      if (!av.placed) continue;
      if (!av.mine) {
        const k = 1 - Math.exp(-dt * 9);
        av.x += (av.tx - av.x) * k; av.z += (av.tz - av.z) * k; av.yaw += angDiff(av.yaw, av.tyaw) * k;
      }
      av.root.position.set(ctx.SX(av.x), 0, ctx.SZ(av.z)); av.root.rotation.y = av.yaw;
      av.root.visible = !(av.mine && walking && (!third || camClose));   // 1인칭이거나 카메라가 몸에 붙으면 내 몸은 숨김
      av.tag.visible = av.root.visible;
      if (av.mixer) av.mixer.update(dt);
    }
  }
  // 걸어 보기: interior.js의 walkStep이 부름. 내 아바타를 걸음 자리에 두고, 3인칭이면 카메라를 뒤에
  function walkUpdate(walk, moved, run, cam, walls, ceilH) {
    if (!me) return false;
    me.x = walk.x; me.z = walk.z; me.yaw = walk.yaw; me.placed = true;   // 이 캐릭터들은 -z를 봄 = 카메라와 같은 쪽
    const busy = me.a !== 'idle' && me.a !== 'walk' && me.a !== 'run';
    if (moved) { if (busy) clearTimeout(emoteT); play(me, run ? 'run' : 'walk'); } else if (!busy) play(me, 'idle');
    if (!third) { if (faded.size) clearFade(); return false; }
    tv.set(ctx.SX(walk.x), Math.min(HEIGHT * 0.83, ceilH - 0.35), ctx.SZ(walk.z));   // 가슴~어깨 높이를 봄
    // 세로로 긴 화면(휴대폰)은 좌우가 좁아 더 뒤에서
    const dist = 2.3 * (walk.zoom || 1) / Math.sqrt(Math.min(1, Math.max(0.4, cam.aspect))), cy = walk.yaw + (walk.oy || 0), pt = walk.pitch + (walk.op || 0), cp = Math.cos(pt);   // oy·op: 왼쪽 끌기로 카메라만 돌린 만큼
    cv.set(Math.sin(cy) * cp, -Math.sin(pt), Math.cos(cy) * cp).normalize();   // 카메라가 놓일 쪽 (보는 쪽의 반대)
    // 카메라는 늘 제 거리에: 아바타와 카메라 사이에 있는 벽은 당겨 오지 않고 반쯤 비치게 (fadeWalls)
    camRay.set(tv, cv); camRay.far = dist;
    const wallSet = new Set(walls), between = new Set();
    for (const h of camRay.intersectObjects(walls, true)) { let o = h.object; while (o && !wallSet.has(o)) o = o.parent; if (o) between.add(o); }
    fadeWalls(between, walk.dt || 0.016);
    cam.position.copy(tv).addScaledVector(cv, dist);
    cam.position.y = clampN(cam.position.y, 0.25, ceilH - 0.08);
    camClose = cam.position.distanceTo(tv) < 0.75;
    cam.lookAt(tv.x, tv.y + 0.05, tv.z);
    return true;
  }
  // 벽 반투명: 가리는 벽만 재질을 복제해 투명하게, 다 보이게 되면 원래 재질로 (복제한 것은 버림)
  const faded = new Set();
  const FADE = 0.22;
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
      const tgt = between.has(w) ? FADE : 1, cur = w.userData.fade ?? 1;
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
    myPos: () => (me && me.placed ? { x: me.x, z: me.z, yaw: me.yaw } : null),
    moved: () => sendNow(),
    // 걸어 보기에서 문을 열고 닫음 → 같은 도면을 보는 사람에게 (도면엔 저장하지 않음)
    door: async (what, open) => { if (esPlan && meId) await ctx.req(API, { action: 'door', id: esPlan, what, open }); },
    emote,
    onTab: t => { if (t === 'me') makeThumbs(); },
  };
}
