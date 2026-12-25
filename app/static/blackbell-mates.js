// 게임 '검은 종'의 함께 하기 화면: 왼쪽 위의 함께하는 사람 칸, 함께 가자는 물음, 말하기와 말풍선, 이름표, 일으켜 세우는 고리, 화면 밖 동료를 가리키는 화살표
// 연결은 blackbell-live.js, 싸움을 맞추는 일은 blackbell-crew.js, 마을과 층 오가기는 blackbell.js
import { HUES } from './blackbell-crew.js';
import { FLOORS } from './blackbell-rules.js';
import { live } from './blackbell-live.js';

const $ = id => document.getElementById(id), { min, max, abs, atan2, cos, sin, PI } = Math;
/* 고르는 말. 수를 바꾸면 blackbell_live.py의 WORDS도 함께 */
export const WORDS = ['안녕!', '같이 가자!', '여기야!', '도와줘!', '고마워!', '잘했어!', '잠깐만!', '조심해!'];
export const safe = t => String(t).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
export const tint = q => HUES[(q.hue | 0) % HUES.length][2];
export const place = c => c.a ? `나락 깊이 ${c.a.n}` : ((FLOORS[c.d - 1] || {}).n || '던전') + (c.tr ? `, 시련 ${c.tr}` : '');
const name = q => { const n = String(q.name); return n.length > 8 ? n.slice(0, 7) + '…' : n; };

let act = null, box = '', asked = null, askT = 0, told = new Map(), bars = [];
export const mates = {
    /* act: { S() 지금 싸움, go(일행 번호) 함께 하러 감, free() 지금 갈 수 있는지, toast, chime } */
    init(a) {
        act = a;
        $('b-say').onclick = () => mates.talk($('talk').hidden);
        $('talk').innerHTML = `<div class="words">${WORDS.map((w, i) => `<button type="button" data-word="${i}">${w}</button>`).join('')}</div><form><input type="text" maxlength="60" autocomplete="off" enterkeyhint="send" aria-label="할 말" placeholder="직접 쓰기"><button type="submit" class="btn">보내기</button></form>`;
        const send = say => live.ask({ say }).catch(e => act.toast(safe(e.message)));
        for (const b of $('talk').querySelectorAll('[data-word]')) b.onclick = () => { mates.talk(false); send(+b.dataset.word); };
        const f = $('talk').querySelector('form'), box = f.firstElementChild;
        f.onsubmit = e => { e.preventDefault(); const t = box.value.trim(); box.value = ''; mates.talk(false); if (t) send(t); };
        box.onkeydown = e => { e.stopPropagation(); if (e.key === 'Escape') mates.talk(false); };
    },
    /* 말하기 창. 직접 쓰는 것은 마을에서만 */
    talk(on) {
        const S = act.S();
        on = on && !!S && S.crew;
        $('talk').hidden = !on;
        if (on) $('talk').querySelector('form').hidden = !S.town; else if ($('talk').contains(document.activeElement)) document.activeElement.blur();
    },
    /* 누가 말함 */
    said(d) {
        const S = act.S(), text = typeof d.say === 'number' ? WORDS[d.say] || '' : String(d.say).slice(0, 60);
        if (!S || !text) return;
        told.set(d.id, { text, end: performance.now() + 3200 + text.length * 60, at: performance.now() });
        act.chime();
    },
    /* 함께 가자는 물음 */
    call(d) {
        const S = act.S(), who = live.who(d.id), c = live.crew(d.crew);
        if (!S || !who || !c || !act.free()) return;
        asked = d.crew; askT = performance.now() + 25000;
        const far = c.a ? 99 : act.far(c);
        $('call').innerHTML = `<b style="color:${tint(who)}">${safe(who.name)}님이 내려가요</b><span>${place(c)}. ${!c.a && c.d > far ? '아직 안 가 본 곳이라 괴물이 셀 수 있어요' : '함께 가면 괴물도 더 튼튼해져요'}</span><div class="go"><button type="button" class="btn">함께 가기</button><button type="button" class="btn dim">${S.town ? '마을에 있기' : '여기 있기'}</button></div>`;
        const [yes, no] = $('call').querySelectorAll('button');
        yes.onclick = () => { const id = asked; mates.quiet(); act.go(id); };
        no.onclick = () => mates.quiet();
        $('call').hidden = false;
        act.chime(1);
    },
    quiet() { asked = null; $('call').hidden = true; },
    /* 사람 칸을 다시 그림. 바뀐 것이 없으면 그대로 */
    panel() {
        const S = act.S(), E = $('pty');
        if (asked) { const c = live.crew(asked); if (!c || c.who.length >= 4 || c.who.includes(live.me) || performance.now() > askT) mates.quiet(); }
        if (!S) return;
        $('b-say').hidden = !S.crew;
        if (!S.crew && !$('talk').hidden) mates.talk(false);
        const L = live.up ? live.folk.filter(q => q.id !== live.me).map(q => ({ q, c: q.crew ? live.crew(q.crew) : null, near: q.crew === live.at })).sort((a, b) => b.near - a.near).slice(0, 5) : [...S.mates.values()].map(q => ({ q, c: null, near: true }));
        const key = L.map(({ q, c, near }) => [q.id, q.name, q.hue, q.lv, q.away, near, c && place(c), c && c.shut, c && c.who.length].join()).join('|') + S.town + act.free();
        if (key !== box) {
            box = key;
            E.innerHTML = L.map(({ q, c, near }) => {
                const go = !near && c && !c.shut && c.who.length < 4 && act.free();
                return `<${go ? 'button type="button"' : 'div'} class="${near ? 'by' : 'off'}" data-q="${q.id}"><i style="background:${tint(q)}"></i><span>${safe(name(q))}<small>${near ? `레벨 ${q.lv}` : c ? place(c) : '마을'}</small></span>${near ? S.town ? '' : '<u><s></s></u>' : go ? '<em>함께 하기</em>' : ''}</${go ? 'button' : 'div'}>`;
            }).join('');
            for (const b of E.querySelectorAll('button')) b.onclick = () => { const q = live.who(+b.dataset.q); if (q && q.crew && act.free()) act.go(q.crew); };
            bars = L.filter(q => q.near).map(({ q }) => ({ id: q.id, e: E.querySelector(`[data-q="${q.id}"]`), v: '' }));
        }
        for (const b of bars) {
            const m = S.mates.get(b.id), here = m && (S.town || S.here(m)), v = !m ? '' : `${m.st === 'dead'}${!here}${Math.ceil(m.hp / m.max * 50)}`;
            if (v === b.v || !b.e) continue;
            b.v = v;
            b.e.classList.toggle('dn', !!m && m.st === 'dead'); b.e.classList.toggle('gone', !here);
            const s = b.e.querySelector('s'); if (s && m) s.style.transform = `scaleX(${max(0, min(1, m.hp / m.max))})`;
        }
    },
    /* 화면 위 글자판에 이름표·말풍선·고리·화살표를 그림. plate는 blackbell.js의 이름표 */
    draw(c, S, V, plate) {
        const now = performance.now(), at = {}, W = V.w, H = V.h, dark = m => !S.town && V.light.at(m.x, m.z) < .04;
        for (const [id, b] of told) if (now > b.end) told.delete(id);
        for (const m of S.mates.values()) {
            if (m.tx === undefined || !S.town && !S.here(m)) continue;
            const col = tint(m), down = m.st === 'dead', b = told.get(m.id);
            V.xy(m.x, down ? 1.2 : m.st === 'leap' ? 3.6 : 2.35, m.z, at);
            const inside = at.on && at.x > 14 && at.x < W - 14 && at.y > 40 && at.y < H - 110;
            if (!inside || dark(m)) {
                // 화면 밖이나 어둠 속: 있는 쪽을 가리킴
                V.xy(S.p.x, 1, S.p.z, at); const px = at.x, py = at.y; V.xy(m.x, 1, m.z, at);
                const a = atan2(at.y - py, at.x - px), k = min((W / 2 - 24) / max(.001, abs(cos(a))), (H * (H > W ? .27 : .3)) / max(.001, abs(sin(a)))), x = W / 2 + cos(a) * k, y = H * (H > W ? .45 : .48) + sin(a) * k;
                c.save(); c.translate(x, y); c.rotate(a); c.fillStyle = down && now % 700 < 350 ? '#ff6a50' : col; c.strokeStyle = '#000b'; c.lineWidth = 2; c.beginPath(); c.moveTo(11, 0); c.lineTo(-7, -8); c.lineTo(-3, 0); c.lineTo(-7, 8); c.closePath(); c.stroke(); c.fill(); c.restore();
                c.font = '700 12px system-ui'; c.lineWidth = 3; c.strokeStyle = '#000c'; if (b) { bubble(c, b.text, x, y - 14, W); continue; } const t = down ? '도와줘요!' : name(m), half = c.measureText(t).width / 2 + 6, tx = max(half, min(W - half, x)); c.strokeText(t, tx, y - 13); c.fillStyle = col; c.fillText(t, tx, y - 13);
                continue;
            }
            if (down) { ring(c, at.x, at.y - 34, m.up, col); c.font = '700 13px system-ui'; c.lineWidth = 3.5; c.strokeStyle = '#000c'; const t = m.up > 0 ? '일으키고 있어요' : '곁에 서서 일으켜 주세요'; c.strokeText(t, at.x, at.y + 6); c.fillStyle = '#ffe2a6'; c.fillText(t, at.x, at.y + 6); }
            c.font = '600 12.5px system-ui';
            if (!down) plate(c, name(m), at.x, at.y, col, '', undefined, 19);
            if (b) bubble(c, b.text, at.x, at.y - 22, W);
        }
        const b = told.get(live.me);
        if (b) { V.xy(S.p.x, 2.45, S.p.z, at); bubble(c, b.text, at.x, at.y - 6, W); }
        if (S.crew && S.p.st === 'dead' && !S.over) { V.xy(S.p.x, 1.2, S.p.z, at); ring(c, at.x, at.y - 34, S.p.up || 0, '#ffd98a'); }
        if (S.going && S.exitAt) { V.xy(S.exitAt.x, 2.6, S.exitAt.z, at); if (at.on) { c.font = '700 13.5px system-ui'; plate(c, `모이는 중 ${S.going[0]}/${S.going[1]}, ${S.going[2]}초 뒤에 나가요`, max(120, min(W - 120, at.x)), at.y, '#cfe3ff', '#5a84c0', undefined, 24); } }
    },
};
/* 차오르는 고리 */
function ring(c, x, y, k, col) {
    c.lineWidth = 7; c.strokeStyle = 'rgba(8,6,5,.8)'; c.beginPath(); c.arc(x, y, 19, 0, 7); c.stroke();
    c.lineWidth = 4; c.strokeStyle = 'rgba(255,255,255,.25)'; c.stroke();
    c.strokeStyle = col; c.beginPath(); c.arc(x, y, 19, -PI / 2, -PI / 2 + PI * 2 * max(0, min(1, k))); c.stroke();
    c.lineWidth = 2; c.fillStyle = '#ffe2a6'; c.beginPath(); c.moveTo(x, y - 9); c.lineTo(x + 7, y); c.lineTo(x + 3, y); c.lineTo(x + 3, y + 8); c.lineTo(x - 3, y + 8); c.lineTo(x - 3, y); c.lineTo(x - 7, y); c.fill();
}
/* 말풍선: 길면 줄을 바꿈 */
function bubble(c, text, x, y, W) {
    c.font = '600 13.5px system-ui';
    const rows = [''], most = min(210, W * .55);
    for (const ch of Array.from(text)) { if (c.measureText(rows.at(-1) + ch).width > most) rows.push(''); rows[rows.length - 1] += ch; }
    const w = max(...rows.map(r => c.measureText(r).width)) + 20, h = rows.length * 18 + 9, cx = max(w / 2 + 6, min(W - w / 2 - 6, x)), top = max(6, y - h);
    c.fillStyle = '#efe2c4'; c.beginPath(); c.roundRect(cx - w / 2, top, w, h, 9); c.fill();
    c.beginPath(); c.moveTo(x - 5, top + h - 1); c.lineTo(x + 5, top + h - 1); c.lineTo(x, top + h + 6); c.fill();
    c.fillStyle = '#2a1f12'; rows.forEach((r, i) => c.fillText(r, cx, top + 18 + i * 18));
}
