// 납골당 시안: 조작, 화면 위 글자, 가방·기술 창, 저장
import { CELL, SLOTS, RAR, AFF, UNIQ, SKILLS, MAX_RANK, xpNeed, statsOf, gain, priceOf, forgeCost, newId } from './rules.js';
import { Sim, freshHero, BAG, FOES } from './sim.js';
import { View, loadArt, RC } from './view.js';
import { Snd } from './snd.js';
const $ = q => document.querySelector(q), { min, max, abs, hypot, round, floor, PI } = Math, Q = new URLSearchParams(location.search), KEY = 'crypt_demo_v1';
const el = (h, c = 'div') => { const e = document.createElement(c); e.innerHTML = h; return e; }, num = n => n.toLocaleString('ko-KR');
let S, V, snd, hero, opt = { snd: true, mus: true, q: 0 }, on = false, stop = 0, acc = 0, slowmo = 0, freeze = 0, pop = [], labels = [], sel = null, tab = '', over = false, tipDone = {};
const save = () => { try { localStorage.setItem(KEY, JSON.stringify({ hero, opt, tipDone })); } catch {} };
try { const s = JSON.parse(localStorage.getItem(KEY) || 'null'); if (s && s.hero && s.hero.gear) { hero = s.hero; Object.assign(opt, s.opt); tipDone = s.tipDone || {}; for (const it of [...hero.bag, ...Object.values(hero.gear)]) if (it) newId(it.id); } } catch {}
const touch = matchMedia('(pointer: coarse)').matches; document.body.classList.toggle('touch', touch);

// ── 시작 ──
const cv = $('#cv'), hud = $('#hud'), hc = hud.getContext('2d');
cv.addEventListener('touchstart', e => e.preventDefault(), { passive: false }); document.addEventListener('contextmenu', e => e.preventDefault()); document.addEventListener('gesturestart', e => e.preventDefault());
const art = await loadArt((a, b) => { $('#load i').style.width = 100 * a / b + '%'; }).catch(e => { $('#title p').textContent = '그림을 받지 못했어요. 새로고침해 주세요.'; throw e; });
V = new View(cv, art); snd = new Snd(opt); $('#load').hidden = true; const st = $('#start'); st.hidden = false;
st.append(...(hero ? [Object.assign(el(`이어 하기 · ${hero.depth}층 · 레벨 ${hero.lv}`, 'button'), { className: 'btn', onclick: () => begin() }), Object.assign(el('처음부터 새로', 'button'), { className: 'btn sub2', onclick: () => { hero = freshHero(); begin(); } })] : [Object.assign(el('내려가기', 'button'), { className: 'btn', onclick: () => { hero = freshHero(); begin(); } })]), el(touch ? '왼쪽을 끌어 움직이고, 오른쪽 단추로 싸워요' : '마우스로 가리켜 움직이고 때려요 (W A S D도 됨)', 'small'));
function begin() { snd.wake(); snd.play('gate'); $('#title').hidden = true; $('#ui').hidden = false; floorOn(); on = true; }
function floorOn(seed) { S = new Sim(hero, seed); V.setFloor(S); over = false; acc = 0; pop = []; $('#boss').hidden = true; snd.song('crypt'); exAt = -1; say(`납골당 ${hero.depth}층`, hero.depth > 1 ? '더 깊고, 더 사나워요' : '종소리를 따라 내려왔습니다', 2.6); refresh(); hint('move', touch ? '왼쪽을 끌어 움직이고, 칼 단추를 누르고 있으면 베어요' : '왼쪽 단추로 가리킨 곳으로 가요. 괴물을 누르면 베어요', 3.2); window.__g = { S, V, snd, floorOn, hero, step }; }

// ── 조작 ──
const keys = {}, stick = { id: null, x: 0, y: 0, dx: 0, dy: 0 }, mouse = { down: false, x: 0, y: 0 }; let atk = false;
const K = { KeyW: [0, -1], KeyS: [0, 1], KeyA: [-1, 0], KeyD: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] };
const cast = i => { if (on && !stop && S && !over) { const r = i === 3 ? S.roll() : S.skill(i); if (r) hint('sk', '', 0); } };
addEventListener('keydown', e => { if (e.repeat && !K[e.code]) return; keys[e.code] = true; if (!on) return; if (e.code === 'Escape') return tab ? close() : pause(); if (e.code === 'KeyI' || e.code === 'KeyB') return tab === 'bag' ? close() : bag(); if (e.code === 'KeyK') return tab === 'skill' ? close() : skills(); if (e.code === 'KeyM') return big(); if (stop) return; if (/^Digit[123]$/.test(e.code)) cast(+e.code[5] - 1); if (e.code === 'Space') { e.preventDefault(); cast(3); } if (e.code === 'KeyQ') S.potion(); });
addEventListener('keyup', e => { keys[e.code] = false; }); addEventListener('blur', () => { for (const k in keys) keys[k] = false; mouse.down = atk = false; drop(); });
const drop = () => { stick.id = null; stick.dx = stick.dy = 0; $('#stick').hidden = true; };
cv.addEventListener('pointerdown', e => { if (!on || stop) return; snd.wake(); if (e.pointerType === 'mouse') { if (e.button === 2) return cast(1); mouse.down = true; mouse.x = e.clientX; mouse.y = e.clientY; return; } if (stick.id === null && e.clientX < innerWidth * .6) { stick.id = e.pointerId; stick.x = e.clientX; stick.y = e.clientY; stick.dx = stick.dy = 0; const s = $('#stick'); s.hidden = false; s.style.left = e.clientX + 'px'; s.style.top = e.clientY + 'px'; s.firstChild.style.transform = ''; try { cv.setPointerCapture(e.pointerId); } catch {} } });
addEventListener('pointermove', e => { if (e.pointerType === 'mouse') { mouse.x = e.clientX; mouse.y = e.clientY; return; } if (e.pointerId !== stick.id) return; let x = e.clientX - stick.x, y = e.clientY - stick.y; const d = hypot(x, y), R = 48; if (d > R) { const k = (d - R) / d; stick.x += x * k * .9; stick.y += y * k * .9; const s = $('#stick'); s.style.left = stick.x + 'px'; s.style.top = stick.y + 'px'; x *= R / d; y *= R / d; } stick.dx = x / R; stick.dy = y / R; $('#stick').firstChild.style.transform = `translate(${x}px,${y}px)`; });
for (const n of ['pointerup', 'pointercancel']) addEventListener(n, e => { if (e.pointerType === 'mouse') mouse.down = false; if (e.pointerId === stick.id) drop(); });
const hold = (q, f, up) => { const b = $(q); b.addEventListener('touchstart', e => e.preventDefault(), { passive: false }); b.addEventListener('pointerdown', e => { e.preventDefault(); e.stopPropagation(); snd.wake(); b.classList.add('on'); try { b.setPointerCapture(e.pointerId); } catch {} f(); }); for (const n of ['pointerup', 'pointercancel', 'lostpointercapture']) b.addEventListener(n, () => { b.classList.remove('on'); up && up(); }); };
hold('#b-atk', () => { atk = true; }, () => { atk = false; }); hold('#b-roll', () => cast(3)); [0, 1, 2].forEach(i => hold('#b-' + i, () => cast(i))); hold('#b-pot', () => { if (S && !stop && !S.potion() && S.p.pot < 1) toast('물약이 없어요. 괴물 열둘을 쓰러뜨릴 때마다 하나씩 생겨요'); });
$('#b-bag').onclick = () => bag(); $('#b-skill').onclick = () => skills(); $('#pause').onclick = () => pause(); $('#mapb').onclick = () => big();
const big = () => { $('#mapb').classList.toggle('big'); exAt = -1; };
function input() { if (window.__drive) return window.__drive(S);
  const I = S.in; let x = stick.dx, y = stick.dy; for (const k in K) if (keys[k]) { x += K[k][0]; y += K[k][1]; } let a = atk || keys.KeyJ; const l = hypot(x, y); if (l > 1) { x /= l; y /= l; } if (l < .14) x = y = 0; I.x = (x + y) * Math.SQRT1_2; I.z = (y - x) * Math.SQRT1_2;
  if (mouse.down) { const g = ground(mouse.x, mouse.y), p = S.p, f = S.foes.find(f => f.hp > 0 && f.st !== 'sleep' && hypot(f.x - g.x, f.z - g.z) < f.r + 1.1); if (f) { const d = hypot(f.x - p.x, f.z - p.z); a = true; I.x = I.z = 0; if (d > S.s.reach + f.r) { I.x = (f.x - p.x) / d; I.z = (f.z - p.z) / d; a = false; } } else { const u = S.F.props.find(q => q.hp && !q.gone && hypot(q.x - g.x, q.z - g.z) < .8 && hypot(q.x - p.x, q.z - p.z) < S.s.reach); const dx = g.x - p.x, dz = g.z - p.z, d = hypot(dx, dz); if (u) a = true; else if (d > .5) { I.x = dx / d; I.z = dz / d; } } }
  I.atk = !!a;
}
const G = { x: 0, z: 0 }; function ground(px, py) { const c = V.cam, v = V.tmp.set(px / V.w * 2 - 1, 1 - py / V.h * 2, .5).unproject(c).sub(c.position), k = -c.position.y / v.y; G.x = c.position.x + v.x * k; G.z = c.position.z + v.z * k; return G; }

// ── 한 장마다 ──
let last = 0, ms = 16, slowT = 0, goodT = 0; const LEV = [1, .8, .65]; V.quality(LEV[opt.q] || 1);
function loop(t) { requestAnimationFrame(loop); const dt = min(.05, (t - last) / 1000 || .016), raw = t - last; last = t; if (!on || document.hidden || window.__hold) return; if (raw < 200) watch(raw); step(stop ? 0 : dt); }
function step(dt) {
  if (dt > 0) { if (freeze > 0) { freeze -= dt; dt *= .12; } if (slowmo > 0) { slowmo -= dt; dt *= .35; } input(); acc += dt; let n = 0; while (acc >= 1 / 60 && n++ < 4) { acc -= 1 / 60; S.step(1 / 60); events(); } if (n >= 4) acc = 0; }
  V.frame(dt); draw(dt); if (S.over && !over) ended();
}
// 느린 기기에서는 그림을 조금 거칠게
function watch(r) { ms += (r - ms) * .04; if (ms > 23) { slowT += r; goodT = 0; if (slowT > 2500 && opt.q < 2) { opt.q++; V.quality(LEV[opt.q]); if (opt.q === 2) { V.sun.castShadow = false; } slowT = 0; ms = 16; save(); } } else slowT = 0; }
addEventListener('resize', () => { V.size(); sizeHud(); exAt = -1; }); document.addEventListener('visibilitychange', () => { snd.hush(document.hidden); if (document.hidden && on) save(); if (document.hidden && on && !stop && !over) pause(); });
let hd = 1; function sizeHud() { hd = min(devicePixelRatio || 1, 2); hud.width = innerWidth * hd; hud.height = innerHeight * hd; } sizeHud();

function events() {
  for (const v of S.ev) {
    V.on(v); const p = S.p, far = v.x == null ? 1 : max(.15, 1 - hypot(v.x - p.x, v.z - p.z) / 16);
    switch (v.e) {
      case 'swing': snd.play('swing', 1, S.s.kind === 'sword' ? 1.05 : .82); break; case 'spin': snd.play('spin'); break; case 'wave': snd.play('fire'); break; case 'leap': snd.play('swing', 1, .7); break; case 'slam': snd.play('slam'); break; case 'bell': snd.play('bell'); break; case 'roll': snd.play('roll'); break;
      case 'hit': snd.play(v.crit ? 'crit' : 'hit', 1, v.k === 'skel' ? 1.1 : .85); if (V.light.at(v.x, v.z) > .1) number(v.x, v.y + .3, v.z, v.n, v.crit ? 2 : 1); if (v.crit) freeze = max(freeze, .045); break;
      case 'burn': number(v.x, v.y + .1, v.z, v.n, 0); break;
      case 'die': snd.play(v.k === 'skel' ? 'bones' : 'die', far, v.k === 'boss' ? .55 : 1); if (v.k === 'boss') { slowmo = .8; snd.song('crypt'); $('#boss').hidden = true; } break;
      case 'hurt': snd.play('hurt'); number(p.x, 2, p.z, v.n, 3); flash = 1; if (navigator.vibrate && v.big && touch) try { navigator.vibrate(30); } catch {} break;
      case 'urn': snd.play('bones', .5, 1.5); break; case 'chest': snd.play('chest'); break; case 'altar': snd.play('level', .7, .8); toast('푸른 불의 제단이 생명력과 마나를 채워 줬어요'); break;
      case 'toss': if (v.rar === 3) snd.play('legend'); else if (v.rar >= 0 || v.key) snd.play('drop', .7); break; case 'gold': snd.play('gold', .8); number(p.x, 2.1, p.z, '+' + v.n, 4); break;
      case 'take': took(v.it); break; case 'full': toast('가방이 꽉 찼어요. 가방에서 부수면 금화가 돼요'); break; case 'pot': snd.play('potion', .6, 1.3); break; case 'potion': snd.play('potion'); number(p.x, 2, p.z, '+' + v.n, 5); break; case 'nomana': if (!nag) { nag = 1.4; toast('마나가 모자라요. 칼로 베면 마나가 차요'); } break;
      case 'level': snd.play('level'); say(`레벨 ${v.lv}`, '기술 점수를 하나 얻었어요', 1.8); refresh(); save(); break; case 'key': snd.play('legend', .7, 1.2); say('뿔 달린 열쇠', '대장의 방 문을 열 수 있어요', 2.2); break; case 'gate': snd.play('gate'); break; case 'locked': toast('잠긴 문이에요. 종지기 그렘이 열쇠를 가지고 있어요'); break;
      case 'wake': if (v.k !== 'boss') snd.play('growl', .7, v.k === 'skel' ? 1.3 : v.k === 'cult' ? .8 : 1, .5); if (v.elite) toast(v.elite === 'key' ? '종지기 그렘이 나타났어요' : '상자지기가 상자를 지키고 있어요'); break; case 'boss': snd.play('roar'); snd.song('boss'); $('#boss').hidden = false; $('#boss b').textContent = '뿔 달린 도살자'; say('뿔 달린 도살자', '바닥이 붉어지면 구르기로 피하세요', 2.4); break;
      case 'roar': snd.play('roar', .8, 1.1); break; case 'wind': if (v.act !== 'dash') snd.play('growl', .8, .55, .3); break; case 'crash': snd.play('slam', .8, 1.15); break; case 'quake': snd.play('slam', 1, .85); break; case 'dash': snd.play('growl', 1, .6, .1); break; case 'chant': snd.play('fire', .3 * far, .6, .2); break; case 'bolt': snd.play('fire', .5 * far, 1.3); break; case 'claw': snd.play('swing', .6 * far, .9); break; case 'rise': snd.play('bones', .5, .8, .2); break; case 'call': say('일어나라, 내 종들아', '', 1.4); break; case 'burst': snd.play('fire', .8, .8); break;
    }
  } S.ev.length = 0;
}

// ── 화면 위 글자 ──
let flash = 0, nag = 0, sayT = 0; const at = {};
const number = (x, y, z, n, k) => { if (pop.length > 40) pop.shift(); pop.push({ x: x + (Math.random() - .5) * .5, y, z: z + (Math.random() - .5) * .5, n, k, t: 0, v: Math.random() - .5 }); };
const PC = [['#ffb06a', 13], ['#f4ead8', 17], ['#ffc93c', 26], ['#ff6a50', 19], ['#ffd66b', 14], ['#8fe07a', 19]];
function draw(dt) {
  const c = hc, p = S.p, s = S.s; c.setTransform(hd, 0, 0, hd, 0, 0); c.clearRect(0, 0, V.w, V.h); c.textAlign = 'center'; c.lineJoin = 'round'; nag = max(0, nag - dt);
  for (const f of S.foes) if (f.hp > 0 && f.k !== 'boss' && f.st !== 'sleep' && (f.hp < f.max || f.elite) && V.light.at(f.x, f.z) > .3) { V.xy(f.x, FOES[f.k].h * f.size + .35, f.z, at); if (!at.on) continue; const w = f.elite ? 74 : 40, h = f.elite ? 6 : 4; c.fillStyle = '#000b'; c.fillRect(at.x - w / 2 - 1, at.y - 1, w + 2, h + 2); c.fillStyle = f.burn > 0 ? '#ff9a3a' : f.elite ? '#e0762a' : '#c03a22'; c.fillRect(at.x - w / 2, at.y, w * f.hp / f.max, h); if (f.elite) { c.font = '700 12px system-ui'; c.lineWidth = 3; c.strokeStyle = '#000c'; c.strokeText(f.n, at.x, at.y - 5); c.fillStyle = '#ffc793'; c.fillText(f.n, at.x, at.y - 5); } }
  // 떨어진 물건 이름: 겹치면 위로 올림
  const box = []; c.font = '600 12.5px system-ui'; for (const l of S.loot) if ((l.it || l.key) && l.t > .5 && V.light.at(l.x, l.z) > .2) { V.xy(l.x, 1.05, l.z, at); if (!at.on) continue; const n = l.key ? '뿔 달린 열쇠' : l.it.n, w = c.measureText(n).width + 12; let y = at.y; for (let k = 0; k < 8 && box.some(b => abs(b.x - at.x) < (b.w + w) / 2 && abs(b.y - y) < 19); k++) y -= 19; box.push({ x: at.x, y, w }); const col = RC[l.key ? 3 : l.it.rar]; c.fillStyle = 'rgba(8,6,5,.78)'; c.fillRect(at.x - w / 2, y - 14, w, 18); c.fillStyle = col; c.fillText(n, at.x, y - .5); if (l.key || l.it.rar > 1) { c.strokeStyle = col; c.lineWidth = 1; c.strokeRect(at.x - w / 2 + .5, y - 13.5, w - 1, 17); } }
  for (const q of pop) { q.t += dt; const T = q.k === 2 ? .95 : .75, k = q.t / T; V.xy(q.x, q.y + k * .9, q.z, at); const [col, z] = PC[q.k], sc = q.k === 2 ? 1 + max(0, .5 - q.t * 4) : 1 + max(0, .25 - q.t * 3); c.globalAlpha = k > .6 ? max(0, (1 - k) / .4) : 1; c.font = `800 ${z * sc}px system-ui`; c.lineWidth = 4; c.strokeStyle = 'rgba(10,4,2,.85)'; const x = at.x + q.v * 26 * k; c.strokeText(q.n, x, at.y); c.fillStyle = col; c.fillText(q.n, x, at.y); } c.globalAlpha = 1; pop = pop.filter(q => q.t < (q.k === 2 ? .95 : .75));
  flash = max(0, flash - dt * 2.4); $('#hurt').style.opacity = max(flash * .8, p.hp < s.hp * .3 && p.hp > 0 ? .4 + .15 * Math.sin(V.t * 6) : 0);
  orb($('.orb.hp canvas'), p.hp / s.hp, ['#ff5a3a', '#8e1409', '#3a0604'], 0); orb($('.orb.mp canvas'), p.mp / s.mp, ['#5a9cff', '#173f9e', '#07133a'], 2); txt('#hpn', Math.ceil(p.hp)); txt('#mpn', floor(p.mp));
  [0, 1, 2].forEach(i => { const b = $('#b-' + i), k = p.cd[i] / (SKILLS[i].cd || 1); cool(b, k); b.classList.toggle('no', p.mp < SKILLS[i].mp || p.cd[i] > 0); }); txt('#b-2 b', p.cd[2] > 0 ? Math.ceil(p.cd[2]) : ''); cool($('#b-roll'), p.roll / 1.15); $('#b-pot i').style.transform = `scaleY(${p.potCd / 1.2})`; $('#b-pot').classList.toggle('no', p.pot < 1); txt('#b-pot b', p.pot);
  $('#xp i').style.transform = `scaleX(${hero.xp / xpNeed(hero.lv)})`; txt('#xp span', `레벨 ${hero.lv} · 금화 ${num(hero.gold)}`);
  const B = S.boss; if (!$('#boss').hidden) { const k = max(0, B.hp / B.max); $('#boss s').style.transform = `scaleX(${k})`; B.lag = max(k, (B.lag ?? 1) - dt * .25); $('#boss u').style.transform = `scaleX(${B.lag})`; }
  goal(); map(); if (sayT > 0 && (sayT -= dt) <= 0) $('#say').classList.remove('on');
}
const seenTxt = new Map(); function txt(q, v) { v = String(v); if (seenTxt.get(q) === v) return; seenTxt.set(q, v); $(q).textContent = v; }
const cool = (b, k) => { const v = k > 0 ? `conic-gradient(rgba(0,0,0,.72) ${k * 360}deg,transparent 0)` : 'none', i = b.querySelector('i'); if (i.dataset.v !== v) { i.dataset.v = v; i.style.background = v; } };
function orb(cv, k, C, ph) { const c = cv.getContext('2d'), R = 76, t = V.t; c.clearRect(0, 0, 152, 152); c.save(); c.beginPath(); c.arc(R, R, R, 0, 7); c.clip(); c.fillStyle = C[2]; c.fillRect(0, 0, 152, 152); const y = 152 * (1 - max(0, min(1, k))); const g = c.createLinearGradient(0, y, 0, 152); g.addColorStop(0, C[0]); g.addColorStop(.35, C[1]); g.addColorStop(1, C[2]); c.fillStyle = g; c.beginPath(); c.moveTo(0, 152); for (let x = 0; x <= 152; x += 8) c.lineTo(x, y + Math.sin(x * .06 + t * 2.4 + ph) * 3 + Math.sin(x * .11 - t * 1.7) * 2); c.lineTo(152, 152); c.fill(); const h = c.createRadialGradient(50, 40, 4, 60, 56, 74); h.addColorStop(0, 'rgba(255,255,255,.5)'); h.addColorStop(.22, 'rgba(255,255,255,.12)'); h.addColorStop(1, 'rgba(0,0,0,.42)'); c.fillStyle = h; c.fillRect(0, 0, 152, 152); c.restore(); }
function goal() { const left = S.foes.filter(f => f.hp > 0).length; const t = ['종지기 그렘을 찾아 열쇠를 되찾으세요', '열쇠로 대장의 방 문을 여세요', '뿔 달린 도살자를 쓰러뜨리세요', '이겼어요'][S.goal]; if (goal.t === t + hero.depth) return; goal.t = t + hero.depth; $('#goal').innerHTML = `<b>납골당 ${hero.depth}층</b>${t}`; }
function say(a, b, t) { $('#say').innerHTML = `<b>${a}</b><span>${b}</span>`; $('#say').classList.add('on'); sayT = t; }
function hint(k, t, d) { if (tipDone[k]) return; tipDone[k] = 1; if (t) setTimeout(() => on && toast(t, 6500), d * 1000); }
function toast(t, d = 3200, o = {}) { const T = $('#toast'), e = document.createElement(o.go ? 'button' : 'div'); e.innerHTML = o.html || t; if (o.c) e.style.setProperty('--c', o.c); if (o.go) e.onclick = () => { o.go(); e.remove(); }; T.append(e); while (T.children.length > 3) T.firstChild.remove(); setTimeout(() => e.remove(), d); return e; }
function took(it) { const d = gain(hero, it); snd.play('equip', .5, 1.2); toast('', d > 0 ? 6000 : 3000, { c: RC[it.rar], html: `<img src="a/i_${it.i}.webp" alt=""><span>${it.n}</span><em class="${d > 0 ? '' : 'dn'}">${d > 0 ? '▲ ' + d + ' 바로 끼기' : ''}</em>`, go: d > 0 ? () => { if (hero.bag.includes(it)) wear(it); } : null }); refresh(); if (d > 0) hint('gear', '더 센 장비는 이 알림을 눌러 바로 낄 수 있어요', .6); }
function refresh() { const n = hero.bag.filter(it => gain(hero, it) > 0).length, b = $('#b-bag b'); b.hidden = !n; b.textContent = n; const k = $('#b-skill b'); k.hidden = !hero.sp; k.textContent = hero.sp; }
function wear(it) { S.wear(it); V.dress(); snd.play('equip'); refresh(); save(); }

// ── 지도 ──
let exAt = -1; const mc = $('#map').getContext('2d');
function map() {
  const p = S.p, F = S.F, B = $('#mapb').classList.contains('big'), key = `${p.x * 2 | 0},${p.z * 2 | 0},${S.exAt},${S.open},${B},${S.goal},${V.t * 2 | 0}`; if (key === exAt) return; exAt = key; const W = B ? 640 : 300, c = mc; if (c.canvas.width !== W) c.canvas.width = c.canvas.height = W; c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, W, W);
  const k = B ? 9.6 : 11.5, cx = B ? F.W / 2 : p.x / CELL, cy = B ? F.H / 2 : p.z / CELL; c.translate(W / 2, W / 2); c.rotate(PI / 4); c.scale(k, k); c.translate(-cx, -cy); const open = (x, y) => F.g[y * F.W + x] > 0;
  for (let y = 0; y < F.H; y++) for (let x = 0; x < F.W; x++) if (S.seen[y * F.W + x]) { c.fillStyle = F.g[y * F.W + x] === 9 ? '#5c3424' : '#54493a'; c.fillRect(x, y, 1.04, 1.04); }
  c.strokeStyle = '#cdb584'; c.lineWidth = .2; c.beginPath(); for (let y = 0; y < F.H; y++) for (let x = 0; x < F.W; x++) if (S.seen[y * F.W + x]) { if (!open(x, y - 1)) { c.moveTo(x, y); c.lineTo(x + 1, y); } if (!open(x - 1, y)) { c.moveTo(x, y); c.lineTo(x, y + 1); } if (!open(x + 1, y)) { c.moveTo(x + 1, y); c.lineTo(x + 1, y + 1); } if (!open(x, y + 1)) { c.moveTo(x, y + 1); c.lineTo(x + 1, y + 1); } } c.stroke();
  const dot = (x, z, r, col) => { c.fillStyle = col; c.beginPath(); c.arc(x / CELL, z / CELL, r, 0, 7); c.fill(); }; const sn = (x, z) => S.seen[(z / CELL | 0) * F.W + (x / CELL | 0)]; for (const q of F.props) if (!q.used && sn(q.x, q.z)) { if (q.k === 'chest') dot(q.x, q.z, .75, '#ffcf4a'); if (q.k === 'altar') dot(q.x, q.z, .75, '#5ab0ff'); } if (!S.open) for (const [x, y] of F.gate) if (S.seen[y * F.W + x]) { c.fillStyle = '#ff7a3a'; c.fillRect(x, y, 1, 1); }
  for (const l of S.loot) if (l.key) dot(l.x, l.z, .8, '#ffb347'); for (const f of S.foes) if (f.hp > 0 && f.st !== 'sleep' && V.light.at(f.x, f.z) > .3) dot(f.x, f.z, f.k === 'boss' ? 1.1 : f.elite ? .75 : .5, '#e2492c');
  c.translate(p.x / CELL, p.z / CELL); c.rotate(-p.a); c.fillStyle = '#fff'; c.beginPath(); c.moveTo(0, 1.25); c.lineTo(-.8, -.8); c.lineTo(0, -.35); c.lineTo(.8, -.8); c.fill();
}

// ── 창 ──
const P = $('#panel'), card = $('.card'); function open(t, html, wide) { tab = t; stop = 1; drop(); atk = mouse.down = false; card.innerHTML = html; if (P.hidden) { P.hidden = false; card.scrollTop = 0; } }
// 층이 끝난 뒤에 연 창을 닫으면 끝 창으로 돌아감 (다음 층으로 갈 길이 사라지지 않게)
function close() { if (S && S.over && over) { sel = null; save(); return endCard(); } shut(); }
function shut() { P.hidden = true; tab = ''; stop = 0; sel = null; save(); } P.addEventListener('pointerdown', e => { if (e.target === P && tab && tab !== 'end') close(); });
const slot = (it, o = {}) => `<button class="slot r${it ? it.rar : 0} ${it && it === sel ? 'on' : ''}" ${o.at || ''} aria-label="${it ? it.n : o.n || '빈 칸'}">${it ? `<img src="a/i_${it.i}.webp" alt="">${o.up ? '<i>▲</i>' : ''}${it.up ? `<u>+${it.up}</u>` : it.lock ? '<u>잠금</u>' : ''}` : `<small>${o.n || ''}</small>`}</button>`;
function lines(it) { const up = 1 + .08 * (it.up || 0), o = []; if (it.min) o.push(`<li>공격력 <b>${round(it.min * up)}~${round(it.max * up)}</b></li><li>${it.sp >= 1 ? '빠름' : it.sp > .8 ? '보통 빠르기' : '느림'}</li>`); if (it.arm) o.push(`<li>방어도 <b>${round(it.arm * up)}</b></li>`); for (const [k, v] of it.aff) o.push(`<li class="c1">${AFF[k][0]} +${v}${AFF[k][1]}</li>`); if (it.u) o.push(`<li class="w">${UNIQ[it.u].say}</li>`); return `<ul>${o.join('')}</ul>`; }
function bag() {
  const h = hero, s = S.s, g = h.gear, isOn = sel && g[sel.slot] === sel; if (sel && !isOn && !h.bag.includes(sel)) sel = null; if (!sel) { const top = h.bag.reduce((a, q) => gain(h, q) > (a ? gain(h, a) : 0) ? q : a, null); sel = top || h.bag[0] || g.weapon; } const it = sel, worn = it && g[it.slot] === it, d = it && !worn ? gain(h, it) : 0, junk = h.bag.filter(q => q.rar < 2 && !q.lock && gain(h, q) <= 0), jg = junk.reduce((a, q) => a + priceOf(q), 0), fc = it && worn ? forgeCost(it) : 0;
  open('bag', `<div class="hd"><h2>가방</h2><button class="x" data-x aria-label="닫기">×</button></div><div class="stats"><span class="pw">전투력 <b>${num(s.power)}</b></span><span>생명력 <b>${s.hp}</b></span><span>공격력 <b>${round(s.min)}~${round(s.max)}</b></span><span>피해 줄임 <b>${round(s.cut * 100)}%</b></span><span>치명타 <b>${round(s.cc * 100)}%</b></span><span>금화 <b>${num(h.gold)}</b></span></div>
<div class="two"><div><div class="gear">${Object.keys(SLOTS).map(k => slot(g[k], { n: SLOTS[k], at: `data-g="${k}"` })).join('')}</div><div class="bag">${Array.from({ length: BAG }, (_, i) => slot(h.bag[i], { up: h.bag[i] && gain(h, h.bag[i]) > 0, at: h.bag[i] ? `data-i="${i}"` : 'disabled' })).join('')}</div></div>
<div class="info">${it ? `<h3 class="c${it.rar}">${it.n}${it.up ? ` +${it.up}` : ''}</h3><div class="sub">${RAR[it.rar]} ${SLOTS[it.slot]} · ${it.lv}레벨${worn ? ' · 끼고 있어요' : ` · 전투력 <b class="${d < 0 ? 'dn' : ''}">${d > 0 ? '+' : ''}${d}</b>`}</div>${lines(it)}${!worn && g[it.slot] ? `<div class="sub">지금: <span class="c${g[it.slot].rar}">${g[it.slot].n}</span></div>` : ''}<div class="go">${worn ? ((it.up || 0) < 5 && (it.min || it.arm) ? `<button class="btn" data-f ${h.gold < fc ? 'disabled' : ''}>벼리기 · 금화 ${num(fc)}</button>` : '') : `<button class="btn" data-w>끼기</button><button class="btn sub2" data-s ${it.lock ? 'disabled' : ''}>부수기 · +${priceOf(it)}</button><button class="btn sub2" data-l>${it.lock ? '풀기' : '잠그기'}</button>`}</div>` : '<div class="sub">주운 장비가 여기에 담겨요</div>'}</div></div>${junk.length > 1 ? `<div class="go" style="margin-top:10px"><button class="btn sub2" data-j>약한 일반·마법 장비 ${junk.length}개 부수기 · +${num(jg)}</button></div>` : ''}`);
  card.querySelectorAll('[data-g]').forEach(b => { b.onclick = () => { if (g[b.dataset.g]) { sel = g[b.dataset.g]; bag(); } }; }); card.querySelectorAll('[data-i]').forEach(b => { b.onclick = () => { sel = h.bag[+b.dataset.i]; bag(); }; }); const B = (q, f) => { const b = card.querySelector(q); if (b) b.onclick = f; };
  B('[data-x]', close); B('[data-w]', () => { const i = h.bag.indexOf(it); wear(it); sel = h.bag[i] || it; if (gain(h, sel) <= 0) sel = it; bag(); }); B('[data-s]', () => { S.sell(it); snd.play('gold'); sel = null; refresh(); bag(); }); B('[data-l]', () => { it.lock = !it.lock; bag(); }); B('[data-j]', () => { junk.forEach(q => S.sell(q)); snd.play('gold'); sel = null; refresh(); bag(); }); B('[data-f]', () => { h.gold -= fc; it.up = (it.up || 0) + 1; S.stat(); snd.play('crit', .7, 1.2); refresh(); bag(); });
}
const ICON = ['spin', 'wave', 'leap', 'skin', 'heat'];
function skills() {
  const h = hero; open('skill', `<div class="hd"><h2>기술</h2><button class="x" data-x aria-label="닫기">×</button></div><div class="stats"><span class="pw">남은 점수 <b>${h.sp}</b></span><span>레벨이 오를 때마다 하나씩 생겨요</span></div>${SKILLS.map((k, i) => `<div class="sk-row"><img src="a/k_${ICON[i]}.webp" alt=""><div><b>${k.n}</b><span class="pips">${Array.from({ length: MAX_RANK }, (_, q) => `<i class="${q < h.rank[i] ? 'f' : ''}"></i>`).join('')}</span><p>${k.say}${k.mp ? ` (마나 ${k.mp}${k.cd ? `, ${k.cd}초마다` : ''})` : ''}</p>${k.at3 ? `<p class="at">3단계: ${k.at3}</p>` : ''}</div><button class="btn" data-k="${i}" ${h.sp < 1 || h.rank[i] >= MAX_RANK ? 'disabled' : ''} aria-label="${k.n} 올리기">+</button></div>`).join('')}`);
  card.querySelector('[data-x]').onclick = close; card.querySelectorAll('[data-k]').forEach(b => { b.onclick = () => { h.rank[+b.dataset.k]++; h.sp--; S.stat(); snd.play('equip', 1, .8); refresh(); skills(); }; });
}
function pause() {
  if (over) return; open('pause', `<div class="hd"><h2>잠깐 멈춤</h2><button class="x" data-x aria-label="닫기">×</button></div><div class="opts"><label>효과음<input type="checkbox" data-o="snd" ${opt.snd ? 'checked' : ''}></label><label>음악<input type="checkbox" data-o="mus" ${opt.mus ? 'checked' : ''}></label><label>가벼운 그림 (느릴 때)<input type="checkbox" data-o="q" ${opt.q ? 'checked' : ''}></label></div>${touch ? '' : '<p class="keys" style="margin:10px 0"><b>왼쪽 단추</b> 가기·베기 · <b>오른쪽 단추</b> 불꽃 가르기 · <b>W A S D</b> 움직이기 · <b>J</b> 베기 · <b>1 2 3</b> 기술 · <b>띄어쓰기</b> 구르기 · <b>Q</b> 물약 · <b>I</b> 가방 · <b>K</b> 기술 창 · <b>M</b> 지도</p>'}<div class="go" style="margin-top:12px"><button class="btn" data-x>이어 하기</button><button class="btn sub2" data-n>이 층 다시</button></div>`);
  card.querySelectorAll('[data-x]').forEach(b => { b.onclick = close; }); card.querySelectorAll('[data-o]').forEach(b => { b.onchange = () => { const k = b.dataset.o; if (k === 'q') { opt.q = b.checked ? 1 : 0; V.sun.castShadow = true; V.quality(LEV[opt.q]); } else { opt[k] = b.checked; snd.set(); } save(); }; }); card.querySelector('[data-n]').onclick = () => { close(); floorOn(); };
}
function ended() {
  over = true; save(); const s = S; setTimeout(() => { if (S === s) endCard(); }, S.over === 'win' ? 1700 : 1500);
}
function endCard() {
    const win = S.over === 'win', t = S.t, best = [...S.found].sort((a, b) => b.rar - a.rar).slice(0, 8); open('end', `<div class="end"><h2>${win ? '도살자가 쓰러졌어요' : '쓰러졌어요'}</h2><p>${win ? '종소리가 더 깊은 곳에서 들려와요' : '레벨과 장비는 그대로예요. 층은 새로 바뀌어요'}</p><div class="tally"><div><b>${floor(t / 60)}:${String(floor(t % 60)).padStart(2, '0')}</b>걸린 시간</div><div><b>${S.kills}</b>쓰러뜨린 괴물</div><div><b>${num(S.s.power)}</b>전투력</div></div>${best.length ? `<div class="finds">${best.map(it => `<div class="slot r${it.rar}"><img src="a/i_${it.i}.webp" alt=""></div>`).join('')}</div>` : ''}<div class="go"><button class="btn" data-n>${win ? `${hero.depth + 1}층으로 내려가기` : '다시 일어나기'}</button><button class="btn sub2" data-b>가방 보기</button></div></div>`);
    card.querySelector('[data-n]').onclick = () => { if (win) hero.depth++; shut(); floorOn(); save(); }; card.querySelector('[data-b]').onclick = () => bag();
}
requestAnimationFrame(loop); if (Q.has('auto')) { hero = hero && Q.get('auto') !== 'new' ? hero : freshHero(); if (Q.has('d')) hero.depth = +Q.get('d'); begin(); if (Q.has('seed')) floorOn(+Q.get('seed')); } window.ready = true;
