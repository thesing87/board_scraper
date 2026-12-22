// 설정 화면의 알림 스위치 (settings.css와 짝). 홈 › 설정 › 알림에는 모든 탭의 것이, 각 탭의 설정에는 그 탭의 것이 같은 이름·같은 스위치로 보임
// - <div data-alerts="memo" data-cap="알림" data-tag="이 휴대폰만"></div> 자리에 묶음(이름 · 줄 · 안 오는 까닭)을 그림. 보일 것이 없으면 비움
// - 저장하는 곳: 결제·가계부·근무표·메모는 이 휴대폰(앱, LedgerApp), 카드·주식은 서버(계정마다). 앱 밖에서는 카드·주식만 보임
// - 켜 두어도 안 오는 까닭: 결제 알림(pay)을 끄면 실적 한 줄·실적 채움이 함께 안 오고, 가계부·근무표·메모 알림을 모두 끄면
//   앱이 이 휴대폰을 서버에서 지워서(DutyPush.changed) 카드 마감·할인도 안 옴. 가계부 알림 하나만 끄면 카드 알림은 그대로 옴 (cards.to_phones)
'use strict';

(function () {
    const app = window.LedgerApp || null;
    const ROWS = {      // 이름은 '언제 오는지'로
        pay: ['결제가 들어오면', '금액과 가게를 바로'],
        ledger: ['다른 사람이 가계부를 고치면', '기록을 넣거나 고치거나 지웠을 때'],
        line: ['결제 알림에 이번 달 실적도', "'50만까지 8.7만 원'처럼 한 줄"],
        goal: ['실적을 채우면', '목표를 넘긴 결제 때 한 번'],
        deadline: ['실적 마감이 다가오면', '3일 전부터, 10만 원 안쪽 남았을 때 아침 9시에'],
        discount: ['할인을 받으면', '받은 할인과 남은 한도'],
        duty: ['다른 사람이 근무표를 고치면', ''],
        alarm: ['정한 시각이 되면', '메모에 넣은 알림 시각'],
        new: ['새 메모가 오면', '나에게 온 메모'],
        done: ['내 체크리스트가 끝나면', '다른 사람이 다 체크했을 때'],
        stocks: ['주식 알림', '아침 수익, 급등락, 평단 등 7가지'],
    };
    const TOPICS = { ledger: ['pay', 'ledger'], card: ['line', 'goal', 'deadline', 'discount'], duty: ['duty'], memo: ['alarm', 'new', 'done'], stocks: ['stocks'] };
    const WHY = {
        pay: ["'결제가 들어오면' 알림을 꺼서 위 두 가지는 안 와요", '<button type="button" data-al-on="pay">켜기 ›</button>'],
        push: ['가계부·근무표·메모 알림을 모두 꺼서 위 두 가지는 안 와요. 하나라도 켜면 다시 와요', ''],
        notify: ['휴대폰 알림 권한이 꺼져 있어서 안 와요. 휴대폰 설정의 YeYe홈 › 알림에서 켜 주세요', ''],
    };
    let phone = null;                                       // 이 휴대폰의 상태 (앱이 알려 줌, 앱 밖이면 null)
    let srv = { card: null, stocks: null, has: () => true };   // 페이지가 알려 줌. card {line, goal, deadline, discount} · stocks {on, channel, ready} · has(기능)
    const readPhone = () => { try { phone = app && app.phoneState ? JSON.parse(app.phoneState()) : null; } catch (e) { phone = null; } };

    // 지금 켜져 있는지. 이 화면에서 켜고 끌 수 없으면 null
    function value(k) {
        const p = phone || {};
        if (k === 'pay') return p.access == null || !(srv.has('ledger') || srv.has('card')) ? null : !!p.alertOn;
        if (k === 'ledger') return p.ledgerPush == null || !srv.has('ledger') ? null : !!p.ledgerPush;
        if (k === 'duty') return p.dutyPush == null || !srv.has('duty') ? null : !!p.dutyPush;
        if (TOPICS.memo.includes(k)) return p.memoPush == null || !srv.has('memo') ? null : !!p[{ alarm: 'memoAlarm', new: 'memoNew', done: 'memoDone' }[k]];
        if (k === 'stocks') return srv.stocks ? !!srv.stocks.on : null;
        return srv.card ? !!srv.card[k] : null;
    }
    // 켜 두어도 안 오는 까닭 (WHY의 이름, 그 밖의 까닭은 줄 아래 글로). 오거나 알 수 없으면 ''
    function blocked(k) {
        const p = phone || {}, card = TOPICS.card.includes(k);
        if (k === 'stocks') return srv.stocks && !srv.stocks.ready ? 'ready' : '';
        if (p.notifyAllowed === false) return card ? 'notify' : 'off';
        if (k === 'line' || k === 'goal') return p.access != null && !p.alertOn ? 'pay' : '';
        if (card) return p.dutyPush != null && !(p.dutyPush || p.ledgerPush || p.memoPush) ? 'push' : '';
        return '';
    }
    function sub(k) {
        if (value(k) && blocked(k) === 'off') return ['휴대폰 알림 권한이 꺼져 있어요 · 껐다 켜면 물어봐요', true];
        if (k === 'stocks' && srv.stocks && !srv.stocks.ready) return [srv.stocks.channel === 'telegram' ? '텔레그램이 아직 연결되지 않아 안 와요' : '알림을 켠 휴대폰이 없어 안 와요', true];
        return [ROWS[k][1], false];
    }

    const row = k => `<label class="set-row" data-al-row="${k}"><span class="n">${ROWS[k][0]}<small></small></span><input type="checkbox" class="tgl" data-al="${k}"></label>`;
    const why = (reason, keys) => `<div class="set-why" data-al-why="${reason}" data-keys="${keys}" hidden><span>${WHY[reason][0]}</span>${WHY[reason][1]}</div>`;
    function groupHtml(box, topic, keys) {
        const tag = topic === 'stocks' ? (srv.stocks.channel === 'telegram' ? '텔레그램으로 와요' : '휴대폰으로 와요') : box.dataset.tag;
        let rows = keys.map(row).join('');
        if (topic === 'card') rows = row('line') + row('goal') + why('pay', 'line goal') + row('deadline') + row('discount') + why('push', 'deadline discount') + why('notify', keys.join(' '));
        // 주소에 ?가 있어야 앱이 이미 열어 둔 주식 탭에서도 설정을 엶 (MainActivity.shouldOverrideUrlLoading)
        if (topic === 'stocks') rows += '<a class="set-row" href="/stocks/?go=settings#settings"><span class="n">언제 알릴지 고르기</span><span class="chev">›</span></a>';
        return `<p class="set-cap">${box.dataset.cap}${tag ? ` <span class="set-tag">${tag}</span>` : ''}</p><div class="set-grp">${rows}</div><p class="msg" data-al-msg role="alert"></p>`;
    }
    // 줄이 달라졌을 때만 새로 그리고, 켜짐·까닭은 그 자리에서 바꿈 (스위치가 움직이는 것이 보이고 초점도 그대로)
    function paint(box) {
        const topic = box.dataset.alerts, keys = TOPICS[topic].filter(k => value(k) !== null);
        const shape = keys.join() + (topic === 'stocks' && srv.stocks ? srv.stocks.channel : '');
        if (box.dataset.shape !== shape) { box.dataset.shape = shape; box.innerHTML = keys.length ? groupHtml(box, topic, keys) : ''; }
        keys.forEach(k => {
            const el = box.querySelector(`[data-al-row="${k}"]`), small = el.querySelector('small'), [text, bad] = sub(k);
            el.querySelector('input').checked = value(k);
            el.classList.toggle('dim', !!WHY[blocked(k)]);
            small.textContent = text;
            small.hidden = !text;
            small.className = bad ? 'bad' : '';
        });
        box.querySelectorAll('[data-al-why]').forEach(w => { w.hidden = !w.dataset.keys.split(' ').some(k => value(k) && blocked(k) === w.dataset.alWhy); });
    }
    function refresh() {
        readPhone();
        document.querySelectorAll('[data-alerts]').forEach(paint);
    }

    async function post(url, body) {
        try {
            const res = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
            const data = await res.json().catch(() => ({}));
            return res.status === 200 ? '' : String(data.message || '저장하지 못했어요').replace(/^❌\s*/, '');
        } catch (e) { return '연결이 안 돼요 · 인터넷을 확인해 주세요'; }
    }
    async function save(k, on, box) {
        const msg = box.querySelector('[data-al-msg]');
        msg.textContent = '';
        if (srv.card && k in srv.card) {
            const was = srv.card[k];
            srv.card[k] = on;
            refresh();
            msg.textContent = await post('/api/ledger/cards', { action: 'settings', [k]: on });
            if (msg.textContent) srv.card[k] = was;
        } else if (k === 'stocks') {
            srv.stocks.on = on;
            msg.textContent = await post('/api/ledger/stocks', { action: 'settings', alerts: { on } });
            if (msg.textContent) srv.stocks.on = !on;
        } else {
            try {
                if (k === 'pay') app.setAlertOn(on);
                else if (k === 'ledger') app.setLedgerPushOn(on);
                else if (k === 'duty') app.setDutyPushOn(on);
                else app.setMemoPushOn(k, on);
            } catch (e) { /* 예전 앱 */ }
            setTimeout(refresh, 300);       // 켤 때 앱이 알림 권한을 물을 수 있음 (닫으면 focus로도 다시 읽음)
        }
        refresh();
        if (window.siteAlerts.onchange) window.siteAlerts.onchange();
    }
    document.addEventListener('change', e => {
        const k = e.target.dataset && e.target.dataset.al;
        if (k) save(k, e.target.checked, e.target.closest('[data-alerts]'));
    });
    document.addEventListener('click', e => {
        const b = e.target.closest && e.target.closest('[data-al-on]');
        if (b) save(b.dataset.alOn, true, b.closest('[data-alerts]'));
    });
    // 앱의 설정·권한 창에 갔다 오거나 다른 탭에서 바꿨으면 다시 읽음
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') refresh(); });
    window.addEventListener('focus', refresh);

    window.siteAlerts = {
        // 페이지가 아는 것(card·stocks·has)을 넣고 다시 그림. card·stocks는 넣은 것을 그대로 고침 (페이지의 값도 함께 바뀜)
        set(next) { srv = { ...srv, ...next }; refresh(); },
        refresh,
        // 켜져 있고 정말로 오는 알림 수. 보일 알림이 하나도 없으면 null
        count() {
            readPhone();
            const keys = Object.values(TOPICS).flat().filter(k => value(k) !== null);
            return keys.length ? keys.filter(k => value(k) && !blocked(k)).length : null;
        },
        onchange: null,     // 스위치를 바꾼 뒤 부름
    };
    // 앱 밖(PC 등)에서는 '이 휴대폰만' 대신 '이 기기만'
    if (!app) document.querySelectorAll('.set-tag.this').forEach(t => { t.textContent = '이 기기만'; });
    refresh();
})();
