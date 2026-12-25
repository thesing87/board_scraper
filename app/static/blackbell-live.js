// 게임 '검은 종'의 함께 하기 연결: 소식은 SSE로 받고 POST로 보냄. 서버는 blackbell_live.py, 싸움을 맞추는 일은 blackbell-crew.js, 화면은 blackbell-mates.js
import { stance, seen, wash } from './blackbell-crew.js';

const API = '/api/games/blackbell/live', GAP = 100, CALM = 1000;      // 밀리초, 움직임을 보내는 사이. 마을에 가만히 서 있을 때는 CALM마다
const cid = Array.from(crypto.getRandomValues(new Uint8Array(10)), b => b.toString(36)).join('').slice(0, 16);      // 이 창의 이름 (다시 이을 때 알아봄)
let es = null, key = '', seq = 0, flying = false, held = null, next = 0, asked = 0, was = '', still = 0, retry = 0, tries = 0;

async function post(body, ms = 6000) {
    const res = await fetch(API, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ k: key, ...body }), signal: AbortSignal.timeout?.(ms) }), d = await res.json().catch(() => ({}));
    if (!res.ok) throw Object.assign(new Error((d.message || '').replace(/^❌\s*/, '') || '연결이 끊겼어요'), { status: res.status });
    return d;
}

export const live = {
    me: 0, up: false, folk: [], crews: [], at: '',               // up: 이어져 있는지, folk: 마을에 들어온 사람 모두(나까지), at: 내가 들어가 있는 일행의 번호
    on: { folk() {}, call() {}, say() {}, need() {}, full() {}, gone() {} },
    get mine() { return live.folk.find(q => q.id === live.me); },
    crew: id => live.crews.find(c => c.id === id),
    who: id => live.folk.find(q => q.id === id),
    /* 나와 같은 곳에 있는 다른 사람들 */
    near: () => live.folk.filter(q => q.id !== live.me && q.crew === live.at),
    open() {
        if (es || window.GUEST || !window.EventSource) return;
        const s = es = new EventSource(`${API}?cid=${cid}`), hear = (n, f) => s.addEventListener(n, e => { if (es !== s) return; let d; try { d = JSON.parse(e.data); } catch { return; } f(d); });
        const news = v => { live.folk = Array.isArray(v.folk) ? v.folk : []; live.crews = Array.isArray(v.crews) ? v.crews : []; };
        hear('hello', d => { const again = key === d.key; key = d.key; live.me = d.me; live.up = true; tries = 0; if (!again) { seq = 0; held = null; } news(d); live.on.folk(again ? 'again' : 'hello'); });
        hear('folk', d => { news(d); live.on.folk(''); });
        hear('call', d => live.on.call(wash(d)));
        hear('say', d => live.on.say(d));
        hear('need', d => live.on.need(d.id));
        hear('full', d => live.on.full(d.crew, wash(d.full)));
        hear('t', ([id, d]) => live.hear(id, wash(d)));
        hear('bye', () => { live.close(); live.on.gone(); });                       // 다른 창이나 기기에서 들어옴
        s.onerror = () => {
            if (es !== s) return;
            live.up = false; live.on.folk('');
            if (s.readyState === 2) { es = null; clearTimeout(retry); if (tries++ < 6) retry = setTimeout(live.open, 4000 * tries); }      // 받아 주지 않음: 조금씩 더 기다렸다가
        };
    },
    close(tell) {
        clearTimeout(retry);
        if (tell && key) try { fetch(API, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ k: key, bye: 1 }), keepalive: true }).catch(() => { /* 서버가 곧 알아챔 */ }); } catch { /* 닫는 중 */ }
        if (es) es.close();
        es = null; key = ''; live.up = false; live.folk = []; live.crews = []; live.at = ''; held = null;
    },
    ask: post,
    tell: body => post(body).catch(() => { /* 다음 소식에서 맞춰짐 */ }),
    /* 다른 사람의 움직임 한 묶음 */
    hear(id, d) {
        const S = live.S, m = S && S.mates.get(id);
        if (!m || !d) return;
        m.g = d.g | 0;
        if (m.g !== S.g) return;                                                    // 나락의 다른 깊이에 있음
        seen(m, d.p);
        if (!S.town) S.hear(m, d);
    },
    /* 한 장마다: 보낼 때가 되면 내 움직임을 보냄. 한 번에 하나씩, 못 보낸 것은 그대로 다시 */
    beat(S, now) {
        live.S = S;
        if (!live.up || !S || !S.crew) { if (S) S.out.length = 0; return; }
        if (S.guest && !S.ready && now - asked > 2500) { asked = now; live.tell({ need: 1 }); }
        if (flying || now < next) return;
        if (!held) {
            const p = stance(S.p, S.s, S.vel);
            if (S.town) { const k = p.slice(0, 4).join(); if (k === was && now - still < CALM) return; was = k; still = now; S.out.length = 0; }
            held = { n: ++seq, c: live.at, g: S.g, p, ...S.parcel(seq) };
        }
        flying = true; next = now + GAP;
        const sent = held;
        post(sent, 4000).then(() => { if (held === sent) held = null; }, e => { if (e.status) { if (held === sent) held = null; next = performance.now() + 400; } else next = performance.now() + 300; }).finally(() => { flying = false; });
    },
    asked() { asked = performance.now(); },
    busy: () => flying || !!held,
};
