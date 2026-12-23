// 카드 실적 (/cards/, YeYe홈 앱의 '카드' 탭): 서버 cards.py (/api/ledger/cards, 가계부 로그인, 내 카드만)
// - 목록: 그 달 카드마다 실적 막대(구간·혜택에 필요한 실적이 눈금)와 '이번 달 할인' 상자(혜택이 있으면), 카드에 안 붙은 결제 수 → #loose
// - 카드 하나(#c아이디): 그 달 실적·받는 혜택·결제 (결제를 누르면 실적에서 빼기: 이 결제만·묶음으로, 다른 카드로 옮기기)
// - 카드 설정(#new·#e아이디): 이름·색, 알림 속 카드 이름, 전월/이번 달 실적·시작일, 실적 구간과 혜택 (함께), 뺄 가게
// - 금액 맞추기(카드 설정 맨 위, 그 달): 카드사 앱의 '지금까지 쓴 금액'을 넣으면 그 기간 실적은 그 금액 + 넣은 뒤 결제,
//   혜택마다 '받은 할인'을 넣으면 그 혜택 할인은 그 금액 + 넣은 뒤 결제로 어림한 할인 (서버 cards.set_manual).
//   카드 설정의 '저장'으로 함께 저장, '알림으로 되돌리기'는 바로. 카드 하나 화면에는 넣은 금액과 그 뒤 결제만 보임
// - 제목 줄 ＋ 카드 더하기 · ↕ 순서 바꾸기 · 톱니 설정. 순서 바꾸기는 목록 자리에서 카드가 이름·막대 한 칸으로 줄고,
//   손잡이를 끌어 놓으면 바로 저장 (서버 cards.reorder, 이름이 겹치면 위 카드로 셈)
// - 목록의 '최근 실적'·'할인' 줄(이번 달만): 둘 다 카드마다 3일 안의 가장 최근 결제 하나 기준 (latestPay).
//   실적 줄은 그 결제가 실적에 더한 금액 (서버 payments[].perf), 할인 줄은 그 결제에 온 카드사 할인 알림의 할인
//   (payments[].discount) 또는 알림이 없으면 혜택 설정으로 어림한 할인 (est_discount), 둘 다 없으면 '할인 없음 (까닭)' (no_discount).
//   할인 알림은 그 카드를 열어 보기 전까지 '새로' (본 할인 알림 id를 이 기기 localStorage cards_seen_discount에 카드마다)
// - 카드 하나 맨 위 '최근 받은 실적·혜택': 그 기간 최근 결제 3건의 실적과 그 결제에 온 할인 (서버 payments[].discount)
// - 통장별 카드값 (서버 card_bills.py, 응답의 bills): 카드사 청구서 알림 금액으로. 목록 맨 위 '다음에 빠질 카드값' 상자(통장마다 합계,
//   그 아래 카드별 결제일·금액, 청구서가 안 온 카드는 '청구서 기다리는 중'), 카드마다 결제 한 줄.
//   카드 설정의 '카드값 결제' 칸(결제일·결제 통장·청구 금액 직접 넣기), 설정의 '내 통장'(이름·색)
// - 설정(#settings): 알림 네 가지(settings.js)·내 통장·홈 카드 (사람마다 서버에)
'use strict';

(function () {
    const $ = id => document.getElementById(id);
    const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const won = n => Math.round(n || 0).toLocaleString('ko-KR');
    const short = n => n >= 10000 && n % 1000 === 0 ? `${n / 10000}만` : won(n);
    const digits = v => { const s = String(v == null ? '' : v).replace(/[^\d]/g, ''); return s ? parseInt(s, 10) : 0; };
    const md = s => `${+s.slice(5, 7)}/${+s.slice(8, 10)}`;
    const app = window.LedgerApp || null;
    if (app) document.documentElement.classList.add('in-app');
    const storageSet = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* 저장 불가 */ } };
    const storageGet = (k, d) => { try { return localStorage.getItem(k) ?? d; } catch (e) { return d; } };
    // 카드마다 열어 본 가장 최근 할인 알림 id ('새로' 표시)
    const seenDiscounts = () => { try { return JSON.parse(storageGet('cards_seen_discount', '{}')) || {}; } catch (e) { return {}; } };
    function markDiscountSeen(c) {
        if (!c) return;
        const id = Math.max(c.recent_discount ? c.recent_discount.id : 0, ...c.payments.map(p => p.discount_id || 0)), seen = seenDiscounts();
        if (!id || (seen[c.id] || 0) >= id) return;
        seen[c.id] = id;
        storageSet('cards_seen_discount', JSON.stringify(seen));
    }
    const st = { me: null, data: null, month: null, view: 'list', id: null, draft: null, ui: { manual: false, tier: -1, ben: -1 }, openPay: null, wordPay: null, picks: [], word: '', busy: false, ordering: false };

    async function req(url, body) {
        let res;
        try {
            res = await fetch(url, body ? { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
                : { credentials: 'same-origin', headers: { Accept: 'application/json' } });
        } catch (e) { return { status: 0, data: { message: '연결이 끊겼어요.' } }; }
        let data = {};
        try { data = await res.json(); } catch (e) { /* 본문 없음 */ }
        return { status: res.status, data };
    }
    const msgOf = d => String((d && d.message) || '처리하지 못했어요.').replace(/^❌\s*/, '');
    const act = body => req('/api/ledger/cards', body);

    // ---------- 불러오기
    async function load() {
        const { status, data } = await req('/api/ledger/cards' + (st.month ? `?month=${st.month}` : ''));
        if (status === 401) {
            st.me = null;
            $('app').hidden = true;
            $('auth').hidden = false;
            return;
        }
        if (status === 403) { if (window.siteNav) window.siteNav.denied(); return; }
        if (status !== 200) { $('list-msg').textContent = status ? msgOf(data) : '연결이 안 돼요 · 인터넷을 확인해 주세요'; return; }
        $('list-msg').textContent = '';
        st.me = data.user;
        st.data = data;
        $('auth').hidden = true;
        $('app').hidden = false;
        applyHash(true);
    }
    window.cardsRefresh = load;
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && st.me && !st.draft) load(); });

    $('login-form').addEventListener('submit', async e => {
        e.preventDefault();
        const name = $('login-name').value.trim(), password = $('login-pw').value;
        if (!name || !password) { $('auth-msg').textContent = '아이디와 비밀번호를 넣어 주세요.'; return; }
        const { status, data } = await req('/api/ledger/session', { action: 'login', name, password });
        if (status !== 200) { $('auth-msg').textContent = msgOf(data); return; }
        $('login-pw').value = '';
        storageSet('ledger_user', data.user.name);
        try { if (app && app.loggedIn) app.loggedIn(); } catch (err) { /* 예전 앱 */ }
        load();
    });

    // ==========================================
    // 보기 바꾸기: 목록 · #c아이디 · #e아이디 · #new · #loose · #settings
    // ==========================================
    function viewFromHash() {
        const h = location.hash;
        if (h === '#settings') return { view: 'set' };
        if (h === '#loose') return { view: 'loose' };
        if (h === '#new') return { view: 'edit', id: null };
        let m = /^#c(\d+)$/.exec(h);
        if (m) return { view: 'detail', id: Number(m[1]) };
        m = /^#e(\d+)$/.exec(h);
        if (m) return { view: 'edit', id: Number(m[1]) };
        return { view: 'list' };
    }
    function go(hash) {
        if (location.hash === hash) return;
        history.pushState({ cards: 1 }, '', hash);
        applyHash();
    }
    function back() {
        if ((history.state || {}).cards) history.back();
        else { history.replaceState(null, '', location.pathname); applyHash(); }
    }
    const findCard = id => (st.data ? st.data.cards : []).find(c => c.id === id);
    function applyHash(keepDraft) {
        const v = viewFromHash();
        if ((v.view === 'detail' || (v.view === 'edit' && v.id)) && !findCard(v.id)) { v.view = 'list'; v.id = null; }
        const same = st.view === v.view && st.id === v.id;
        st.view = v.view;
        st.id = v.id || null;
        // ui: 카드 설정에서 펼친 칸 (금액 맞추기 · 구간 번호 · 혜택 번호, -1은 모두 접음). 설정을 새로 열면 모두 접음
        if (st.view === 'edit' && !(keepDraft && same && st.draft)) { st.draft = draftOf(findCard(st.id)); st.ui = { manual: false, tier: -1, ben: -1 }; }
        if (st.view !== 'edit') st.draft = null;
        if (st.view !== 'list') st.ordering = false;
        if (!same) { st.openPay = null; st.wordPay = null; st.picks = []; window.scrollTo(0, 0); }
        render();
    }
    window.addEventListener('popstate', () => { if (st.me) applyHash(); });
    document.addEventListener('click', e => { if (e.target.closest('[data-back]')) back(); });

    // 목록의 '받은 할인' 줄: '1,800원 할인 받음 · 스타벅스 · 오늘 14:32' (안 본 것은 초록과 '새로').
    //   할인 알림이 없는 결제가 더 최근이면 혜택 설정으로 계산한 '1,500원 할인 예상' (주황)
    // 날짜를 '오늘 14:32' · '어제 09:10' · '12/10'로
    function dayStr(back) {
        const d = new Date(new Date(st.data.today + 'T00:00:00').getTime() - back * 864e5);
        return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    }
    function whenText(day, time) {
        const t = time ? ` ${String(time).slice(0, 5)}` : '';
        return day === st.data.today ? `오늘${t}` : day === dayStr(1) ? `어제${t}` : md(day);
    }
    // 결제가 실적에 더한 금액: '+23,000원 실적' · '−5,000원 실적' · '실적 제외' · '넣은 금액에 포함'
    function perfText(p) {
        if (p.in_manual) return '넣은 금액에 포함';
        if (!p.perf) return p.cancel ? '취소 · 실적 그대로' : '실적 제외';
        return `${p.perf < 0 ? '−' : '+'}${won(Math.abs(p.perf))}원 실적`;
    }
    // 목록의 '최근 실적'·'할인' 줄이 함께 보는 결제: 3일 안의 가장 최근 결제 (이번 달만)
    function latestPay(c) {
        const p = isCurrent() && c.payments[0];
        return p && p.used_on >= dayStr(2) ? p : null;
    }
    function recentPerf(c) {
        const p = latestPay(c);
        if (!p) return '';
        return `<div class="got perf${p.perf > 0 ? ' up' : ''}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 17l6-6 4 4 6-7"/><path d="M15 8h5v5"/></svg>`
            + `<span>${p.perf > 0 ? `<b>${perfText(p)}</b>` : perfText(p)}${p.merchant ? ` · ${esc(p.merchant)}` : ''} · ${whenText(p.used_on, p.used_time)}</span></div>`;
    }
    // 할인 없는 까닭 (서버 pay_no_discount): ' (1만원 이상 결제만)' · 그 밖은 빈칸
    function noDiscountWhy(n) {
        const t = { cancel: '취소한 결제', no_benefit: '혜택 없는 카드', not_shop: '할인 가게 아님', excluded: '실적 제외 결제',
                    perf: n.value ? `실적 ${short(n.value)} 채우면 할인` : '', min_pay: n.value ? `${short(n.value)}원 이상 결제만` : '',
                    limit: '이번 달 한도 다 씀' }[n.why];
        return t ? ` (${t})` : '';
    }
    // 최근 실적 줄과 같은 결제의 할인: 할인 알림이 왔으면 '297원 할인 받음', 없으면 혜택 설정으로 어림한 '1,500원 할인 예상'(주황)
    function recentDiscount(c) {
        const p = latestPay(c);
        if (!p) return '';
        const where = `${p.merchant ? ` · ${esc(p.merchant)}` : ''} · ${whenText(p.used_on, p.used_time)}`;
        if (p.discount == null) {
            if (!p.est_discount) {
                if (!p.no_discount) return '';
                return `<div class="got no-disc"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 12h12"/></svg>`
                    + `<span>할인 없음${noDiscountWhy(p.no_discount)}${where}</span></div>`;
            }
            return `<div class="got est"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>`
                + `<span><b>${won(p.est_discount)}원 할인 예상</b>${where}</span></div>`;
        }
        const fresh = (p.discount_id || 0) > (seenDiscounts()[c.id] || 0);
        const text = `${fresh ? '<b>' : ''}${won(p.discount)}원 할인 받음${fresh ? '</b>' : ''}${where}`;
        return `<div class="got${fresh ? ' fresh' : ''}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>`
            + `<span>${text}</span>${fresh ? '<span class="new">새로</span>' : ''}</div>`;
    }
    function render() {
        for (const v of ['list', 'detail', 'loose', 'edit', 'set']) $(`${v}-view`).hidden = st.view !== v;
        if (st.view === 'list') renderList();
        else if (st.view === 'detail') renderDetail();
        else if (st.view === 'loose') renderLoose();
        else if (st.view === 'edit') renderEdit();
        else renderSet();
    }

    // ==========================================
    // 실적 그리기 (목록·자세히가 함께 씀)
    // ==========================================
    const thisMonth = () => (st.data.today || '').slice(0, 7);
    const isCurrent = () => !st.month;
    function cardSub(c) {
        const s = c.summary;
        const what = [c.tiers.length ? `구간 ${c.tiers.length}` : '', c.benefits.length ? `혜택 ${c.benefits.length}` : ''].filter(Boolean);
        const basis = c.basis === 'prev' ? '전월 실적' : '이번 달 실적';
        const range = c.start_day === 1 ? '1일~말일' : `${md(s.start)}~${md(s.end)}`;
        return [...what, basis, range].join(' · ');
    }
    function amountBar(s) {
        const top = Math.max(s.top, 1), pct = Math.min(1, s.perf / top) * 100;
        const ticks = s.goals.map((g, i) => `<span class="tick${g <= s.perf ? ' hit' : ''}${i === s.goals.length - 1 ? ' end' : ''}" style="left:${g / top * 100}%">${short(g)}</span>`).join('');
        return `<div class="bar"><i class="${s.reached.length ? 'done' : ''}" style="width:${pct}%"></i>${ticks}</div>`;
    }
    function amountState(c, extra) {
        const s = c.summary;
        const got = s.reached.length ? `<span class="pill ok">${short(s.reached[s.reached.length - 1])} ✓</span>` : '';
        const need = s.next ? `<span class="need">${short(s.next)}까지 ${won(s.left)}원${extra && s.days_left ? ` · 하루 ${won(Math.ceil(s.left / s.days_left))}원` : ''}</span>`
            : '<span class="pill ok">모두 채움</span>';
        return `<div class="state">${got}${need}<span class="dim">${c.basis === 'prev' ? '다음 달 혜택' : '이번 달 혜택'}</span></div>`;
    }
    // 이번 달 할인: 혜택마다 받은 할인 막대를 한 상자에 (단계가 나뉜 혜택은 서버가 고른 shown 단계만, 합계도 그것만).
    // 카드사 할인 알림으로 센 것은 '알림 n건', 알림이 온 혜택에서 알림 없이 계산한 결제는 '예상 n건', 혜택에 안 맞는 알림은 이용처별로.
    // 할인 알림이 오는 카드(notice_card)는 제목 옆에 알림 수
    function discountBox(c) {
        const s = c.summary, bens = (s.benefits || []).filter(b => b.shown);
        if (!bens.length && !s.other_count) return '';
        const got = bens.filter(b => b.countable && (b.active || b.manual || b.notices));
        const sum = k => got.reduce((n, b) => n + b[k], 0);
        const all = sum('discount') + sum('after_discount') + (s.other_discount || 0);
        const total = got.length || s.other_count ? `<span><b>${won(all)}</b>${got.length && got.every(b => b.limit) ? ` / ${won(sum('limit'))}` : ''}원</span>` : '';
        const rows = bens.map(b => {
            const on = b.active || b.manual || b.notices;
            // 이용금액 한도 혜택: 숫자와 막대(파랑)는 이용금액 / 이용 한도, 받은 할인은 그 아래 한 줄 (합계에는 할인으로)
            const sp = on && b.countable && b.spend !== null && b.spend !== undefined;
            const v = !on ? (c.basis === 'prev' ? '지난달 실적 부족' : '실적 부족')
                : !b.countable ? '받는 중'
                : sp ? `<small class="dim">이용</small> <b>${won(b.spend)}</b>${b.spend_limit ? ` / ${won(b.spend_limit)}` : ''}원`
                : `<b>${won(b.discount)}</b>${b.limit ? ` / ${won(b.limit)}` : ''}원`;
            const bar = sp ? (b.spend_limit ? `<div class="mini"><i class="spend" style="width:${Math.min(100, b.spend / b.spend_limit * 100)}%"></i></div>` : '')
                + `<div class="dnote">${b.estimated ? '예상 할인' : '받은 할인'} ${won(b.discount)}원${b.limit ? ` (최대 ${won(b.limit)}원)` : ''}${!b.spend_limit ? ''
                    : b.spend >= b.spend_limit ? ' · 이용 한도 다 씀' : ` · ${won(b.spend_limit - b.spend)}원 더 쓰면 한도`}</div>`
                : on && b.countable && b.limit ? `<div class="mini"><i class="lim" style="width:${Math.min(100, b.discount / b.limit * 100)}%"></i></div>`
                    // 한도 뒤 할인율(삼성카드 3% 한도 뒤 1%): 한도를 다 쓰면 그 뒤 할인을 한 줄 (합계에도 더함)
                    + (b.after_rate && (b.after_discount || b.discount >= b.limit) ? `<div class="dnote">한도 다 씀 · 그 뒤 ${b.after_rate}% <b>+${won(b.after_discount || 0)}</b>원</div>` : '') : '';
            const tags = (b.manual ? ' <span class="tag wait">직접 넣음</span>' : '')
                + (b.notices ? ` <span class="tag ok">알림 ${b.notices}건</span>` : '')
                + ((b.notices || s.notice_card) && b.estimated ? ` <span class="tag wait">예상 ${b.estimated}건</span>` : '');
            return `<div class="dr"><div class="by"><span>${b.icon ? `${esc(b.icon)} ` : ''}${esc(b.name)}${tags}</span><span class="v">${v}</span></div>${bar}</div>`;
        }).join('');
        // 혜택에 안 맞는 할인 알림: 카드에서 정한 이름(비우면 '그 밖에 받은 할인') 아래 이용처별로
        const other = s.other_count ? `<div class="dr other"><div class="oh">${esc(s.other_label || '그 밖에 받은 할인')}</div>${(s.other_groups || []).map(g =>
            `<div class="by"><span>${esc(g.merchant)} <span class="tag ok">알림 ${g.count}건</span></span><span class="v"><b>${won(g.amount)}</b>원</span></div>`).join('')}</div>` : '';
        const label = s.days_left != null ? '이번 달' : `${+s.month.slice(5)}월`;
        const n = bens.reduce((k, b) => k + (b.notices || 0), 0) + (s.other_count || 0);
        const head = `${label} 할인${s.notice_card && n ? ` <span class="tag ok">알림 ${n}건</span>` : ''}`;
        return `<div class="disc-box"><div class="dh"><span>${head}</span>${total}</div>${rows}${other}</div>`;
    }
    // 실적 목표마다 받는 것: 구간에 적은 글, 없으면 그 실적이 필요한 혜택 이름
    function goalList(c) {
        const s = c.summary;
        return s.goals.map(g => ({ amount: g, met: s.perf >= g,
            note: (c.tiers.find(t => t.amount === g) || {}).note || c.benefits.filter(b => b.min === g).map(b => b.name).join(' · ') }));
    }
    function perfBody(c, extra) {
        const s = c.summary;
        if (!s.goals.length && !c.benefits.length) return '<div class="set-goal">실적 목표를 정하면 채웠는지 보여요 · 설정 ›</div>';
        // 실적 막대(구간과 혜택마다 필요한 실적이 눈금), 그 아래 이번 달 할인을 한 상자에
        return (s.goals.length ? amountBar(s) + amountState(c, extra) : '') + discountBox(c);
    }

    // ==========================================
    // 통장별 카드값 (card_bills.py)
    // ==========================================
    const billData = () => (st.data && st.data.bills) || { banks: [], bills: [], unset: 0 };
    const billOf = id => billData().bills.find(b => b.card === id);
    const bankOf = id => billData().banks.find(b => b.id === id);
    // 청구서 알림이 안 온 카드: 금액 없이 '청구서 기다리는 중' (합계에서 빼고, 통장 합계 뒤에 '+')
    const waitTag = '<span class="tag x">청구서 기다리는 중</span>';
    function billsBox() {
        const d = billData(), cardsN = st.data.cards.length;
        if (!cardsN) return '';
        const list = [...d.bills].sort((a, b) => a.pay_date.localeCompare(b.pay_date));
        if (!list.length) return `<button type="button" class="bills-hint" data-bills-hint>카드마다 결제일과 결제 통장을 정하면 카드사 청구서 알림에 적힌 금액이 여기에 통장별로 모여요 · 카드 설정 ›</button>`;
        const groups = d.banks.map(b => ({ bank: b, items: list.filter(x => x.bank_id === b.id) })).filter(g => g.items.length);
        const none = list.filter(x => x.bank_id == null);
        if (none.length) groups.push({ bank: { name: '통장 안 정함', color: '#9CA3AF' }, items: none });
        const known = xs => xs.filter(x => x.amount != null);
        const sum = xs => known(xs).reduce((n, x) => n + x.amount, 0);
        const sumText = xs => !known(xs).length ? '—' : `${won(sum(xs))}원${known(xs).length < xs.length ? ' +' : ''}`;
        // 카드 줄을 누르면 금액 직접 넣기 · 지난 알림에서 청구서 고르기 (청구서가 안 온 카드는 '청구서 기다리는 중 · 넣기')
        const line = x => `<button type="button" class="pk" data-pick="${x.card}">${esc(x.name)} ${md(x.pay_date)}${x.amount != null
            ? ` · ${won(x.amount)}${x.manual != null ? '<span class="tag">직접 넣음</span>' : x.notice && x.notice.picked ? '<span class="tag">고름</span>' : ''}`
            : ` ${waitTag}<span class="tag">넣기 ›</span>`}</button>`;
        const rows = groups.map(g => `<div class="bk"><span class="dot" style="background:${esc(g.bank.color)}"></span><span>${esc(g.bank.name)}</span>
            <b>${sumText(g.items)}</b></div><div class="bc">${g.items.map(line).join(' · ')}</div>`).join('');
        // 가까운 결제일부터 먼 결제일까지: '1/14 출금' · '12/25 ~ 1/15 출금'
        const first = list[0].pay_date, last = list[list.length - 1].pay_date;
        const when = first === last ? `${md(first)} 출금` : `${md(first)} ~ ${md(last)} 출금`;
        const got = known(list).length, wait = list.length - got;
        const note = !wait ? `청구서 ${got}장` : got ? `청구서 ${got}장 · ${wait}장은 아직 안 옴` : '아직 청구서 알림이 안 왔어요';
        const extra = [d.unset ? `결제일을 안 정한 카드 ${d.unset}장은 빠져 있어요` : '',
                       d.loose ? `카드 이름이 안 맞는 청구서 알림 ${d.loose}건 · 카드 설정의 '결제 알림 속 카드 이름'을 확인해 주세요` : ''].filter(Boolean);
        return `<section class="bills ybox" aria-label="다음에 빠질 카드값"><div class="bh"><b>다음에 빠질 카드값</b><small>${when}</small></div>${rows}
            <div class="bt"><span>${note}</span><b>${sumText(list)}</b></div>
            ${extra.map(t => `<div class="bc" style="margin-left:0">${t}</div>`).join('')}</section>`;
    }
    // 카드 목록의 결제 한 줄: '1/14 결제 · 국민 생활비 통장 · 812,300원'
    function payLine(c) {
        const b = billOf(c.id);
        if (!b) return '';
        const bank = b.bank_id != null && bankOf(b.bank_id);
        const what = b.amount == null ? '청구서 기다리는 중' : `<b>${won(b.amount)}원</b>${b.manual != null ? ' (직접 넣음)' : ''}`;
        return `<div class="pay-line">${md(b.pay_date)} 결제 · ${bank ? esc(bank.name) : '통장 안 정함'} · ${what}</div>`;
    }

    // ==========================================
    // 목록
    // ==========================================
    function renderList() {
        const d = st.data, cards = d.cards;
        $('me').textContent = st.me.name;
        const m = d.month;
        $('month-label').textContent = `${m.slice(0, 4) === thisMonth().slice(0, 4) ? '' : `${m.slice(2, 4)}년 `}${+m.slice(5)}월`;
        $('next').disabled = isCurrent();
        $('add-btn').hidden = !cards.length;
        $('bills').innerHTML = isCurrent() ? billsBox() : '';
        if (!cards.length) {
            $('sum').innerHTML = '';
            $('cards').innerHTML = `<div class="box empty"><b>카드를 더해 주세요</b><p class="hint">휴대폰이 읽은 카드 결제 알림으로 카드마다 이번 달 쓴 금액과 실적을 바로 세요.
                실적 구간(30만·50만…)이나 혜택마다 필요한 실적을 정하면 채웠는지 보여요.</p>
                ${d.card_names.length ? `<p class="hint">최근 알림에 나온 카드: ${d.card_names.map(esc).join(' · ')}</p>` : ''}
                <button type="button" class="primary" data-new>＋ 카드 더하기</button></div>`;
        } else {
            const used = cards.reduce((a, c) => a + c.summary.used, 0);
            const withGoal = cards.filter(c => c.summary.goals.length);
            const filled = withGoal.filter(c => c.summary.reached.length).length;
            $('sum').innerHTML = `<div><small>${isCurrent() ? '이번 달' : `${+m.slice(5)}월`} 카드 결제</small><b>${won(used)}원</b></div>`
                + (withGoal.length ? `<div><small>실적 채운 카드</small><b>${filled} / ${withGoal.length}</b></div>` : '');
            $('cards').innerHTML = cards.map(c => `<button type="button" class="cc" data-card="${c.id}">
                <div class="cc-head"><span class="chip-ic" style="background:${esc(c.color)}"></span>
                    <span class="cc-name"><b>${esc(c.name)}</b><small>${esc(cardSub(c))}</small></span>
                    <span class="cc-used"><b>${won(c.summary.perf)}원</b><small>실적 · ${c.summary.manual ? '직접 맞춤' : `${c.summary.count}건`}</small></span></div>
                ${isCurrent() ? payLine(c) : ''}${recentPerf(c)}${recentDiscount(c)}<div class="cc-body">${perfBody(c, false)}</div></button>`).join('');
        }
        const n = d.loose.length;
        $('loose-note').innerHTML = n && cards.length ? `<p class="loose-note">카드에 안 붙은 결제 ${n}건 — <button type="button" id="go-loose">골라서 붙이기</button></p>` : '';
        $('order-btn').hidden = cards.length < 2;
        if (cards.length < 2) st.ordering = false;
        for (const id of ['list-top', 'bills', 'sum', 'loose-note']) $(id).hidden = st.ordering;
        for (const id of ['order-top', 'order-hint']) $(id).hidden = !st.ordering;
        if (st.ordering) renderOrder();
    }
    $('cards').addEventListener('click', e => {
        const c = e.target.closest('[data-card]');
        if (c) go(`#c${c.dataset.card}`);
        if (e.target.closest('[data-new]')) go('#new');
    });
    $('loose-note').addEventListener('click', e => { if (e.target.closest('#go-loose')) go('#loose'); });
    // 결제일을 정한 카드가 없을 때의 안내: 첫 카드의 설정으로
    $('bills').addEventListener('click', e => {
        if (e.target.closest('[data-bills-hint]') && st.data.cards.length) go(`#e${st.data.cards[0].id}`);
        const p = e.target.closest('[data-pick]');
        if (p) openPick(Number(p.dataset.pick), false);
    });

    // ==========================================
    // 지난 알림에서 청구서 고르기 (서버 card_bills.candidates · pick · unpick)
    // ==========================================
    const pk = { id: null, all: false, data: null };
    async function openPick(id, all) {
        pk.id = id; pk.all = all;
        $('pick-msg').textContent = '';
        const { status, data } = await act({ action: 'bill_candidates', id, all });
        if (status !== 200) { $('list-msg').textContent = msgOf(data); return; }
        pk.data = data;
        renderPick();
        $('pick-bg').hidden = $('pick-sheet').hidden = false;
    }
    function closePick() { pk.id = null; $('pick-bg').hidden = $('pick-sheet').hidden = true; }
    function renderPick() {
        const d = pk.data, b = d.bill, card = findCard(pk.id);
        $('pick-title').textContent = `${card ? card.name : ''}${b ? ` ${md(b.pay_date)} 결제분` : ''} 청구서 넣기`;
        const n = b && b.notice;
        $('pick-now').innerHTML = !b ? '결제일을 먼저 정해 주세요.'
            : b.manual != null ? `지금은 직접 넣은 금액 ${won(b.manual)}원을 써요. 알림을 고르려면 직접 넣은 금액을 먼저 지워 주세요.`
            : n && n.picked ? `지금 고른 청구서: <b>${won(n.amount)}원</b> <button type="button" class="small" id="pick-undo">고르기 취소</button>`
            : n ? `${md(n.at.slice(0, 10))}에 온 청구서 알림 ${won(n.amount)}원을 쓰고 있어요. 다른 알림을 고르면 그걸로 바뀌어요.`
            : `최근 30일 알림 중 ${d.all ? '모든 알림' : '이 카드 이름이 든 알림'}이에요. 청구서 같은 글이 위에 와요.`;
        const items = d.items.map((it, i) => `<div class="pk-item${it.bill_like ? ' like' : ''}">
            <div class="pk-top"><span>${md(it.at.slice(0, 10))} ${esc((it.at || '').slice(11, 16))}${it.source ? ` · ${esc(it.source)}` : ''}</span>${it.bill_like ? '<span class="tag">청구서 같아요</span>' : ''}</div>
            <div class="pk-text">${esc(it.text)}</div>
            <div class="pk-row"><input data-pk-amt="${i}" inputmode="numeric" value="${it.amount ? won(it.amount) : ''}" placeholder="금액" aria-label="청구 금액">원
                <button type="button" class="small primary" data-pk-go="${i}">이걸로</button></div>
            <button type="button" class="pk-rule" data-pk-rule="${i}">이런 알림은 앞으로 늘 청구서로 ›</button></div>`).join('');
        // 알림 없이 금액만 직접 넣기 (카드 설정의 '청구 금액 직접 넣기'와 같은 값, 넣으면 청구서 알림보다 먼저)
        const manual = b ? `<div class="pk-item pk-manual"><div class="pk-top"><b>금액 직접 넣기</b>${b.manual != null ? '<span class="tag">직접 넣음</span>' : ''}</div>
            <div class="pk-row"><input id="pk-manual" inputmode="numeric" value="${b.manual != null ? won(b.manual) : ''}" placeholder="청구 금액" aria-label="청구 금액 직접 넣기">원
                <button type="button" class="small primary" id="pk-manual-save">저장</button>${b.manual != null ? '<button type="button" class="small" id="pk-manual-clear">지우기</button>' : ''}</div></div>
            <div class="lbl">지난 알림에서 고르기</div>` : '';
        $('pick-list').innerHTML = manual + (items || '<p class="none">고를 알림이 없어요</p>')
            + (!d.all ? '<button type="button" class="pk-more" id="pick-all">모든 알림 보기 (다른 카드 이름 포함)</button>' : '');
    }
    $('pick-close').addEventListener('click', closePick);
    $('pick-bg').addEventListener('click', closePick);
    $('pick-sheet').addEventListener('click', async e => {
        const t = e.target.closest('button');
        if (!t) return;
        if (t.id === 'pick-all') { openPick(pk.id, true); return; }
        if (t.dataset.pkRule != null) { const it = pk.data.items[Number(t.dataset.pkRule)], card = pk.id; closePick(); openRule({ sample: it.text, card }); return; }
        let body = null;
        if (t.id === 'pick-undo') body = { action: 'bill_unpick', id: pk.id };
        else if (t.id === 'pk-manual-save' || t.id === 'pk-manual-clear') {
            const v = digits($('pk-manual').value);
            if (t.id === 'pk-manual-save' && !v) { $('pick-msg').textContent = '금액을 넣어 주세요.'; return; }
            body = { action: 'bill', id: pk.id, month: pk.data.bill.month, amount: t.id === 'pk-manual-save' ? v : null };
        }
        else if (t.dataset.pkGo != null) {
            const it = pk.data.items[Number(t.dataset.pkGo)], v = digits($('pick-sheet').querySelector(`[data-pk-amt="${t.dataset.pkGo}"]`).value);
            if (!v) { $('pick-msg').textContent = '금액을 넣어 주세요.'; return; }
            body = { action: 'bill_pick', id: pk.id, kind: it.kind, ref: it.ref, amount: v };
        }
        if (!body) return;
        t.disabled = true;
        const { status, data } = await act(body);
        t.disabled = false;
        if (status !== 200) { $('pick-msg').textContent = msgOf(data); return; }
        closePick();
        await load();
    });
    $('pick-sheet').addEventListener('focusout', e => { const t = e.target; if (t.dataset.pkAmt != null || t.id === 'pk-manual') t.value = digits(t.value) ? won(digits(t.value)) : ''; });
    $('add-btn').addEventListener('click', () => go('#new'));

    // ==========================================
    // 카드 순서 바꾸기: 손잡이를 끌어 놓으면 그 순서로 저장 (서버 cards.reorder)
    // ==========================================
    // 목록 자리에서 카드마다 이름·실적 금액·손잡이 한 줄과 실적 막대(눈금 글자 없이)만
    function renderOrder() {
        $('cards').innerHTML = st.data.cards.map(c => `<div class="oc" data-id="${c.id}"><div class="oc-head"><span class="chip-ic" style="background:${esc(c.color)}"></span>
            <span class="oc-name">${esc(c.name)}</span><span class="oc-used">${won(c.summary.perf)}원</span><span class="grip" aria-label="${esc(c.name)} 옮기기" role="button">≡</span></div>
            ${c.summary.goals.length ? amountBar(c.summary) : ''}</div>`).join('');
    }
    function setOrdering(on) {
        st.ordering = on;
        $('list-msg').textContent = '';
        window.scrollTo(0, 0);
        renderList();
    }
    $('order-btn').addEventListener('click', () => setOrdering(true));
    $('order-done').addEventListener('click', () => setOrdering(false));
    $('cards').addEventListener('pointerdown', e => {
        const grip = st.ordering && e.target.closest('.grip');
        if (!grip || st.busy) return;
        e.preventDefault();
        startOrderDrag(grip.closest('.oc'), grip, e);
    });
    // 끄는 카드는 손가락을 따라 떠 있고, 놓을 자리는 점선 칸으로 보임 (다른 카드의 가운데를 넘으면 그 앞뒤로)
    function startOrderDrag(row, grip, e) {
        const list = $('cards'), rect = row.getBoundingClientRect(), grabY = e.clientY - rect.top;
        const before = [...list.children].map(r => r.dataset.id).join();
        const ph = document.createElement('div');
        ph.className = 'oc-ph';
        ph.style.height = `${rect.height}px`;
        row.before(ph);
        Object.assign(row.style, { position: 'fixed', left: `${rect.left}px`, top: `${rect.top}px`, width: `${rect.width}px` });
        row.classList.add('is-dragging');
        grip.setPointerCapture(e.pointerId);
        const onMove = ev => {
            row.style.top = `${ev.clientY - grabY}px`;
            const others = [...list.children].filter(r => r !== row && r !== ph);
            const next = others.find(r => { const b = r.getBoundingClientRect(); return ev.clientY < b.top + b.height / 2; });
            if (next) { if (ph.nextSibling !== next) next.before(ph); } else if (list.lastElementChild !== ph) list.append(ph);
        };
        const onEnd = () => {
            grip.removeEventListener('pointermove', onMove);
            grip.removeEventListener('pointerup', onEnd);
            grip.removeEventListener('pointercancel', onEnd);
            row.removeAttribute('style');
            row.classList.remove('is-dragging');
            ph.replaceWith(row);
            const ids = [...list.children].map(r => Number(r.dataset.id));
            if (ids.join() !== before) send({ action: 'reorder', ids }, 'list-msg').then(ok => { if (!ok) renderOrder(); });   // 못 바꾸면 원래 순서로
        };
        grip.addEventListener('pointermove', onMove);
        grip.addEventListener('pointerup', onEnd);
        grip.addEventListener('pointercancel', onEnd);
    }
    $('set-btn').addEventListener('click', () => go('#settings'));
    function moveMonth(n) {
        const [y, m] = st.data.month.split('-').map(Number);
        const t = new Date(y, m - 1 + n, 1);
        const key = `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}`;
        st.month = key >= thisMonth() ? null : key;
        load();
    }
    $('prev').addEventListener('click', () => moveMonth(-1));
    $('next').addEventListener('click', () => moveMonth(1));

    // ==========================================
    // 카드 하나
    // ==========================================
    const effExcluded = p => p.excluded != null ? !!p.excluded : !!p.auto_excluded;
    // here: 이 카드 (null이면 카드에 안 붙은 결제 — 고르는 칸을 늘 보임)
    function payRow(p, cards, here) {
        const tags = [];
        if (p.pending) tags.push('<span class="tag wait">확인 대기</span>');
        if (p.cancel) tags.push('<span class="tag x">취소</span>');
        if (p.excluded === 1) tags.push('<span class="tag x">직접 뺌</span>');
        else if (p.excluded === 0 && p.auto_excluded) tags.push('<span class="tag">직접 넣음</span>');
        else if (p.auto_excluded) tags.push(`<span class="tag x">${p.exclude_word ? `실적 제외 묶음 '${esc(p.exclude_word)}'` : p.discount != null ? '할인받아 실적 제외' : '실적 제외 가게'}</span>`);
        else if (p.over_limit) tags.push('<span class="tag">한도 다 써서 실적</span>');
        if (p.assigned != null) tags.push('<span class="tag">직접 고른 카드</span>');
        if (here && p.in_manual) tags.unshift('<span class="tag x">넣은 금액에 포함</span>');
        const from = p.card || p.source || '';
        const ex = here && effExcluded(p);
        const row = `<button type="button" class="pay${ex ? ' ex' : ''}${p.cancel ? ' cancel' : ''}${here && p.in_manual ? ' in' : ''}" data-pay="${p.id}">
            <span class="d">${md(p.used_on)}${p.used_time ? `<br>${esc(p.used_time)}` : ''}</span>
            <span class="m"><b>${esc(p.merchant || '(가게 이름 없음)')}</b><small>${tags.join('')}${esc(from)}</small></span>
            <span class="a">${p.cancel ? '−' : ''}${won(p.amount)}</span></button>`;
        if (here != null && st.openPay !== p.id) return row;
        const opts = [`<option value="">${here ? '다른 카드로 옮기기' : '카드 고르기'}</option>`]
            .concat(cards.filter(c => c.id !== here).map(c => `<option value="${c.id}">${esc(c.name)}</option>`))
            .concat(here ? ['<option value="0">카드 없음 (실적에 안 셈)</option>'] : [])
            .concat(p.assigned != null ? ['<option value="auto">알림 이름대로</option>'] : []);
        const acts = [];
        if (here) {
            // 한 줄: 앞에 '실적에서 빼기'(빠진 결제는 '실적에서 빠짐') + 짧은 버튼 [이 결제만·다시 넣기] [묶음으로] [설정대로]
            const ex1 = [`<span class="acts-lbl">${ex ? '실적에서 빠짐' : '실적에서 빼기'}</span>`,
                `<button type="button" class="small" data-ex="${ex ? 'in' : 'out'}">${ex ? '다시 넣기' : '이 결제만'}</button>`];
            if (p.raw) ex1.push(`<button type="button" class="small${st.wordPay === p.id ? ' on' : ''}" data-words>묶음으로</button>`);
            if (p.excluded != null) ex1.push('<button type="button" class="small" data-ex="auto">설정대로</button>');
            acts.push(`<div class="ex-row">${ex1.join('')}</div>`);
        }
        acts.push(`<select data-move aria-label="카드">${opts.join('')}</select>`);
        return row + `<div class="pay-acts" data-for="${p.id}">${acts.join('')}</div>` + (here && st.wordPay === p.id ? wordSheet(p, findCard(here)) : '');
    }
    // ---------- 묶음으로 빼기: 결제 알림 글을 낱말로 나눠 보이고, 고른 낱말 묶음이 든 결제를 이 카드 실적에서 뺌
    // (st.wordPay 결제, st.picks 고른 낱말 번호들, st.word 그 묶음 글). 가계부 알림 형식처럼 붙은 낱말은 한 덩어리, 떨어지면 '…'
    const GAP = '…';
    const wKey = s => String(s || '').replace(/\s+/g, '').toLowerCase();
    // 묶음의 덩어리가 알림 글에 차례대로 모두 있는지 (cards.py _word_hit과 같음)
    function wordHit(raw, word) {
        const text = wKey(raw), parts = String(word).split(GAP).map(wKey).filter(Boolean);
        let pos = 0;
        for (const part of parts) { const at = text.indexOf(part, pos); if (at < 0) return false; pos = at + part.length; }
        return parts.length > 0;
    }
    const COMMON_WORDS = ['승인', '원', '결제', '사용', '일시불', '누적', '카드', '체크', '신용', '님'];
    // 낱말: 숫자 덩어리(고를 수 없음)와 나머지 글자 (띄어쓰기·괄호에서 끊음), 알림 글 속 자리(at·end)와 함께
    function wordTokens(raw) {
        return [...String(raw).matchAll(/\d[\d,]*(?:[/.:-]\d+)*|[^\s\d[\](){}<>]+/g)]
            .map(m => ({ t: m[0], num: /^\d/.test(m[0]), at: m.index, end: m.index + m[0].length }));
    }
    // 고른 낱말 → 묶음 글: 바로 이어진 낱말(사이에 다른 낱말 없음)은 알림 글 그대로 한 덩어리, 떨어지면 ' … '
    function wordOf(toks, raw, picks) {
        const idx = [...picks].sort((x, y) => x - y), parts = [];
        let from = null, last = null;
        for (const i of idx) {
            if (last != null && i === last + 1) { last = i; continue; }
            if (from != null) parts.push(raw.slice(toks[from].at, toks[last].end));
            from = last = i;
        }
        if (from != null) parts.push(raw.slice(toks[from].at, toks[last].end));
        return parts.map(x => x.replace(/\s+/g, ' ').trim()).filter(Boolean).join(` ${GAP} `);
    }
    function wordSheet(p, c) {
        const raw = p.raw.replace(/\s*\n\s*/g, ' '), toks = wordTokens(raw), picks = new Set(st.picks);
        const w = st.word = wordOf(toks, raw, picks);
        // 알림 글: 고른 낱말을 노랗게
        let marked = '', at = 0;
        toks.forEach((x, i) => { if (picks.has(i)) { marked += esc(raw.slice(at, x.at)) + `<mark>${esc(x.t)}</mark>`; at = x.end; } });
        marked += esc(raw.slice(at));
        const btns = toks.map((x, i) => x.num ? `<span class="w num">${esc(x.t)}</span>`
            : `<button type="button" class="w${picks.has(i) ? ' on' : ''}" data-word="${i}">${esc(x.t)}</button>`).join('');
        let prev = '<p class="note">빼고 싶은 낱말을 누르세요. 여러 개를 누르면 한 묶음이 되고, 묶음이 다 든 결제만 이 카드 실적과 할인에서 빠져요.</p>';
        if (w) {
            const all = c.payments.filter(x => x.excluded == null && wordHit(x.raw, w));
            const hit = all.filter(x => !effExcluded(x)), cut = hit.reduce((t, x) => t + x.perf, 0);
            const already = (c.exclude_words || []).some(x => wKey(x) === wKey(w));
            const common = [...picks].every(i => COMMON_WORDS.includes(toks[i].t));
            const warn = common || (all.length > 1 && all.length === c.payments.filter(x => x.excluded == null).length)
                ? '<p class="warn">이 묶음은 거의 모든 결제 알림에 들어 있어요. 결제가 다 빠질 수 있으니 낱말을 더 골라 주세요.</p>' : '';
            prev = `<div class="wgroup">묶음 <b>${esc(w)}</b></div>${warn}<div class="wprev"><b>이 묶음이 든 결제 · 이번 기간 ${hit.length}건${already ? ' (이미 빼는 묶음)' : ''}</b>
                ${hit.map(x => `<div><span>${md(x.used_on)} ${esc(x.merchant || '(가게 이름 없음)')}</span><span>${x.cancel ? '−' : ''}${won(x.amount)}원</span></div>`).join('')}
                ${hit.length ? `<div class="sum"><span>실적</span><b>${won(c.summary.perf)} → ${won(c.summary.perf - cut)}원</b></div>`
                             : '<div class="dim">이번 기간에 새로 빠질 결제는 없어요. 앞으로 오는 결제부터 빠져요.</div>'}</div>`;
        }
        return `<div class="wsheet" data-wfor="${p.id}"><b>이 알림에서 뺄 낱말을 누르세요 <small>여러 개 가능</small></b>
            <div class="raw">${marked}</div><div class="words">${btns}</div>${prev}
            <div class="wacts">${picks.size ? '<button type="button" class="small" data-wclear>다시 고르기</button>' : ''}<button type="button" class="small" data-wclose>닫기</button>
            <button type="button" class="small primary" data-wsave${w && !(c.exclude_words || []).some(x => wKey(x) === wKey(w)) ? '' : ' disabled'}>실적에서 빼기</button></div></div>`;
    }
    function renderDetail() {
        const c = findCard(st.id), s = c.summary;
        markDiscountSeen(c);
        $('d-name').textContent = c.name;
        const parts = [];
        const recent = c.payments.slice(0, 3);
        if (recent.length) {
            parts.push(`<div class="box recent"><h3>최근 받은 실적·혜택 <span>최근 ${recent.length}건</span></h3>
                ${recent.map(p => `<div class="rc"><span class="l"><b>${esc(p.merchant || '(가게 이름 없음)')}</b><small>${whenText(p.used_on, p.used_time)}</small></span>
                    <span class="r"><b class="${p.perf > 0 ? 'up' : 'off'}">${perfText(p)}</b>${p.discount ? `<small class="ok">할인 ${won(p.discount)}원 받음</small>` : p.est_discount ? `<small class="est">할인 ${won(p.est_discount)}원 예상</small>`
                        + (p.await_notice ? `<small class="dim">${p.await_notice === 'wait' ? '알림 기다리는 중' : '알림 안 옴'}</small>` : '')
                        : p.below_min ? `<small class="dim">${short(p.below_min)}원 미만이라 할인 없음</small>` : ''}</span></div>`).join('')}
                ${c.payments.length > 3 ? '<p class="note">나머지는 아래 \'결제\' 목록에 있어요</p>' : ''}</div>`);
        }
        parts.push(`<div class="box ybox"><h3>${+s.month.slice(5)}월 실적 <span>${md(s.start)} ~ ${md(s.end)}${s.days_left != null ? ` · 남은 ${s.days_left}일` : ''}</span></h3>
            <div class="big">${won(s.perf)}<small> 원 실적</small></div>
            ${s.manual ? '' : `<div class="note">쓴 금액 ${won(s.used)}원${s.excluded ? ` − 실적 제외 ${won(s.excluded)}원` : ''} · ${s.count}건</div>`}
            ${s.goals.length ? amountBar(s) + amountState(c, true) : ''}
            ${manualHtml(c)}
            ${!s.goals.length && !c.benefits.length ? '<p class="hint" style="margin-top:8px">실적 목표를 정하면 채웠는지 보여요. 위의 \'설정\'에서 정해 주세요.</p>' : ''}</div>`);
        if (s.goals.length) {
            const nowLine = c.basis === 'prev' && s.tiers.length
                ? `<p class="note">지금 받는 혜택: 지난달 실적 ${won(s.prev_perf)}원 → ${(s.tiers.filter(t => t.active).pop() || {}).amount ? `${short(s.tiers.filter(t => t.active).pop().amount)} 구간` : '구간 없음'}</p>` : '';
            parts.push(`<div class="box"><h3>${c.basis === 'prev' ? '다음 달 받는 혜택' : '이번 달 받는 혜택'}</h3>
                ${goalList(c).map(t => `<div class="bf${t.met ? '' : ' faded'}"><span class="ic">${t.met ? '✅' : '⬜'}</span><span class="t"><b>${short(t.amount)}원 이상</b>${t.note ? `<small>${esc(t.note)}</small>` : ''}</span></div>`).join('')}
                ${nowLine}</div>`);
        }
        if (c.benefits.length) {
            parts.push(`<div class="box"><h3>혜택 <span>${c.basis === 'prev' ? `지난달 실적 ${won(s.prev_perf)}원` : '이번 달 실적 기준'}</span></h3>${discountBox(c)}</div>`);
        }
        const pays = c.payments;
        parts.push(`<div class="box"><h3>결제 ${pays.length}건 <span>누르면 빼기·옮기기</span></h3>
            ${pays.length ? pays.map(p => payRow(p, st.data.cards, c.id)).join('') : '<p class="none">이 기간에 읽은 결제가 없어요</p>'}</div>`);
        $('detail').innerHTML = parts.join('');
    }
    // 직접 넣은 금액과 그 뒤 결제 (넣고 고치기는 카드 설정 맨 위)
    function manualHtml(c) {
        const m = c.summary.manual;
        if (!m) return '';
        const at = `${md(m.set_at)} ${m.set_at.slice(11, 16)}`;
        return `<div class="manual-brk"><div><span>직접 넣은 금액 <span class="tag wait">${at}</span></span><b>${won(m.amount)}원</b></div>
            <div><span>그 뒤 결제 ${m.after_count}건</span><b>${m.after_perf < 0 ? '−' : '+'}${won(Math.abs(m.after_perf))}원</b></div>
            <p class="note">알림으로만 세면 ${won(m.alert_perf)}원이에요. 고치려면 위쪽 '설정'에서 맞춰요.</p></div>`;
    }
    $('d-edit').addEventListener('click', () => go(`#e${st.id}`));
    async function payAction(box, e) {
        const row = e.target.closest('[data-pay]');
        if (row) { st.openPay = st.openPay === Number(row.dataset.pay) ? null : Number(row.dataset.pay); st.wordPay = null; st.picks = []; render(); return; }
        if (e.target.closest('[data-words]')) {
            const id = Number(e.target.closest('[data-for]').dataset.for);
            st.wordPay = st.wordPay === id ? null : id; st.picks = []; render(); return;
        }
        const word = e.target.closest('[data-word]');
        if (word) {
            const i = Number(word.dataset.word);
            st.picks = st.picks.includes(i) ? st.picks.filter(x => x !== i) : [...st.picks, i];
            render(); return;
        }
        if (e.target.closest('[data-wclear]')) { st.picks = []; render(); return; }
        if (e.target.closest('[data-wclose]')) { st.wordPay = null; st.picks = []; render(); return; }
        if (e.target.closest('[data-wsave]') && st.word) {
            const body = { action: 'exclude_word', id: st.id, word: st.word };
            st.wordPay = null; st.picks = []; st.openPay = null;
            await send(body);
            return;
        }
        const acts = e.target.closest('[data-for]');
        const ex = e.target.closest('[data-ex]');
        if (acts && ex) {
            const v = ex.dataset.ex;
            st.openPay = null;
            await send({ action: 'exclude', pay: Number(acts.dataset.for), excluded: v === 'auto' ? null : v === 'out' });
        }
    }
    async function payMove(e) {
        const sel = e.target.closest('[data-move]');
        if (!sel || sel.value === '') return;
        const pay = Number(sel.closest('[data-for]').dataset.for);
        st.openPay = null;
        await send({ action: 'assign', pay, card: sel.value === 'auto' ? null : Number(sel.value) });
    }
    $('detail').addEventListener('click', e => payAction($('detail'), e));
    $('detail').addEventListener('change', payMove);
    $('loose').addEventListener('click', e => payAction($('loose'), e));
    $('loose').addEventListener('change', payMove);
    async function send(body, msgId) {
        if (st.busy) return false;
        st.busy = true;
        const { status, data } = await act(body);
        st.busy = false;
        const el = $(msgId || (st.view === 'detail' ? 'detail-msg' : st.view === 'set' ? 'set-msg' : 'list-msg'));
        if (status !== 200) { el.textContent = msgOf(data); return false; }
        el.textContent = '';
        await load();
        return data;
    }

    // ==========================================
    // 카드에 안 붙은 결제
    // ==========================================
    function renderLoose() {
        const pays = st.data.loose;
        $('loose').innerHTML = pays.length ? `<div class="box">${pays.map(p => payRow(p, st.data.cards, null)).join('')}</div>`
            : '<p class="none">이 달에는 없어요</p>';
    }

    // ==========================================
    // 카드 설정 (더하기·고치기): 고치는 내용은 st.draft에 두고 저장할 때 보냄
    // ==========================================
    function draftOf(c) {
        const colors = (st.data && st.data.colors) || ['#1D3A8A'];
        if (!c) return { id: null, name: '', color: colors[(st.data ? st.data.cards.length : 0) % colors.length], aliases: [], basis: 'prev', start_day: 1,
                         tiers: [], benefits: [], excludes: [], exclude_words: [], minus_cancel: true, skip_benefit: false, count_always: false, other_label: '',
                         pay_day: 0, bank_id: null, bill: '' };
        const b = billOf(c.id);
        return { ...JSON.parse(JSON.stringify({ id: c.id, name: c.name, color: c.color, aliases: c.aliases, basis: c.basis, start_day: c.start_day, mode: c.mode,
                                           tiers: c.tiers, benefits: c.benefits, excludes: c.excludes, exclude_words: c.exclude_words || [], minus_cancel: c.minus_cancel, skip_benefit: c.skip_benefit, count_always: c.count_always,
                                           other_label: c.other_label || '', pay_day: c.pay_day || 0,
                                           bank_id: c.bank_id == null ? null : c.bank_id })),
                 manual: manualDraft(c.summary), bill: b && b.manual != null ? won(b.manual) : '' };
    }
    // ---------- 금액 맞추기 (카드 설정 맨 위, 그 달): 칸의 글자는 st.draft.manual에 두고 '저장'에서 바뀐 칸만 보냄
    function manualDraft(s) {
        return { amount: s.manual ? won(s.manual.amount) : '', disc: (s.benefits || []).map(b => b.manual ? won(b.manual.amount) : '') };
    }
    const fmtIn = v => String(v || '').trim() ? won(digits(v)) : '';
    function manualEditHtml(c, v) {
        const s = c.summary, m = s.manual, bens = s.benefits || [];   // 단계가 나뉜 혜택은 해당하는 단계만 (번호는 그대로)
        // 이용금액 한도 혜택은 받은 할인 대신 카드사 앱의 혜택 이용금액을 넣음 (넣은 값이 할인으로 얼마인지 함께)
        const disc = bens.map((b, i) => {
            if (!b.shown) return '';
            const sp = b.spend !== null && b.spend !== undefined;
            const lim = sp ? (b.spend_limit ? ` <small>한도 ${won(b.spend_limit)}원</small>` : '') : (b.limit ? ` <small>한도 ${won(b.limit)}원</small>` : '');
            return `<label class="manual-ben" for="manual-disc-${i}">${esc(b.icon || '🎁')} ${esc(b.name)} ${sp ? '<b>이용금액</b>' : '받은 할인'}${lim}</label>
            <div class="manual-row"><input id="manual-disc-${i}" data-disc="${i}"${sp ? ` data-rate="${b.rate || 0}" data-cap="${b.spend_limit || 0}"` : ''} inputmode="numeric" autocomplete="off" value="${fmtIn(v.disc[i])}" placeholder="${won(sp ? b.alert_spend : b.alert_discount)}"><span>원</span></div>
            ${sp ? `<p class="note" data-disc-note="${i}">${spendNote(v.disc[i], b)}</p>` : ''}`;
        }).join('');
        const set = [m, ...bens.map(b => b.manual)].filter(Boolean).map(x => x.set_at).sort().pop();
        // 처음에는 접어 두고 한 줄 요약만 (직접 넣은 값 · 고친 값 저장 전 · 넣은 값 없음)
        if (!st.ui.manual) {
            const n = bens.filter(b => b.shown && b.manual).length;
            const sub = manualBody(c, v) ? '고친 값은 저장해야 들어가요'
                : set ? `직접 넣음${m ? ` · 쓴 금액 ${won(m.amount)}` : ''}${n ? ` · 할인 ${n}개` : ''} · ${md(set)} ${set.slice(11, 16)}`
                : '넣은 값 없음 · 알림으로 세는 중';
            return `<button type="button" class="manual-fold" data-manual-open><span><b>${+s.month.slice(5)}월 금액 맞추기</b><small>${sub}</small></span><span class="open">열기 ▾</span></button>`;
        }
        return `<div class="lbl first manual-h">${+s.month.slice(5)}월 금액 맞추기 <small>카드사 앱에 나온 금액</small><button type="button" class="fold" data-manual-close>접기 ▴</button></div>
            <p class="note">카드사 앱에 나온 금액을 넣으면, 그 뒤 결제만 알림으로 더해요. 비워 두면 알림으로만 세요.</p>
            ${bens.length ? '<label class="manual-ben" for="manual-amt">쓴 금액 (실적)</label>' : ''}
            <div class="manual-row"><input id="manual-amt" inputmode="numeric" autocomplete="off" value="${fmtIn(v.amount)}" placeholder="${won(m ? m.alert_perf : s.perf)}"><span>원</span></div>
            <p class="note" id="manual-diff"></p>
            ${disc}
            ${set ? `<div class="manual-acts"><span class="note">직접 넣은 때 ${md(set)} ${set.slice(11, 16)}</span><button type="button" class="small" data-manual-clear>알림으로 되돌리기</button></div>` : ''}`;
    }
    // 혜택 설정의 한도 기준 아래 한 줄: '이용금액 30,000원까지 30% → 최대 할인 9,000원'
    function benMaxNote(b) {
        if (b.limit_by !== 'spend') return b.after_rate && b.limit ? `받은 할인이 월 한도까지 차면 그 뒤 결제는 ${b.after_rate}%로 세고, 실적에도 넣어요.`
            : '받은 할인이 월 한도까지 차면 더 세지 않아요.';
        if (!b.limit) return '월 한도를 넣으면 그 이용금액까지만 할인으로 세요.';
        return `이용금액 ${won(b.limit)}원까지 ${b.rate || 0}% → 최대 할인 ${won(Math.floor(b.limit * (b.rate || 0) / 100) + (b.fixed || 0))}원`;
    }
    // 넣은 이용금액이 할인으로 얼마인지: '할인으로는 4,590원 (30%)' (한도를 넘는 부분은 빼고)
    function spendNote(val, b) {
        if (!String(val || '').trim()) return '';
        const v = digits(val), base = b.spend_limit ? Math.min(v, b.spend_limit) : v;
        return `할인으로는 ${won(Math.floor(base * (b.rate || 0) / 100))}원 (${b.rate || 0}%)${b.spend_limit && v >= b.spend_limit ? ' · 이용 한도 다 씀' : ''}`;
    }
    function manualDiff() {
        const c = findCard(st.id), el = $('manual-diff'), inp = $('manual-amt');
        if (!c || !el || !inp) return;
        const base = c.summary.manual ? c.summary.manual.alert_perf : c.summary.perf, v = digits(inp.value);
        el.textContent = !inp.value.trim() ? `알림으로 센 실적 ${won(base)}원` : v === base ? '알림으로 센 실적과 같아요'
            : `알림으로 센 실적 ${won(base)}원보다 ${won(Math.abs(v - base))}원 ${v > base ? '많아요' : '적어요'}`;
    }
    // 바뀐 칸만 보냄 (그대로 둔 칸은 넣은 때가 바뀌지 않게). 비운 칸은 지우고 알림대로. 바뀐 게 없으면 null
    function manualBody(c, v) {
        const s = c.summary, body = { action: 'manual', id: c.id, month: s.month }, discounts = {};
        const changed = (val, old) => String(val || '').trim() ? (!old || digits(val) !== old.amount ? digits(val) : undefined) : (old ? null : undefined);
        const amt = changed(v.amount, s.manual);
        if (amt !== undefined) body.amount = amt;
        (s.benefits || []).forEach((b, i) => {
            if (!b.shown) return;
            const x = changed(v.disc[i], b.manual);
            if (x !== undefined) discounts[b.name] = x;
        });
        if (Object.keys(discounts).length) body.discounts = discounts;
        return 'amount' in body || body.discounts ? body : null;
    }
    async function clearManual() {
        const c = findCard(st.draft.id), s = c.summary, discounts = {};
        (s.benefits || []).forEach(b => { if (b.manual) discounts[b.name] = null; });
        if (await send({ action: 'manual', id: c.id, month: s.month, amount: null, ...(Object.keys(discounts).length ? { discounts } : {}) }, 'edit-msg')) {
            if (st.draft) { st.draft.manual = manualDraft(findCard(c.id).summary); renderEdit(); }
        }
    }
    function chipsHtml(list, key, placeholder) {
        return list.map((w, i) => `<span class="c">${esc(w)}<button type="button" data-chip-x="${key}" data-i="${i}" aria-label="빼기">✕</button></span>`).join('')
            + `<span class="add"><input data-chip-in="${key}" maxlength="${key === 'exclude_words' ? 60 : 20}" placeholder="${esc(placeholder)}"><button type="button" data-chip-add="${key}">넣기</button></span>`;
    }
    // 칩 목록: 'aliases' · 'excludes' · 'exclude_words' · 'shops:혜택 번호'
    function chipList(key) {
        const d = st.draft;
        if (key.startsWith('shops:')) return d.benefits[Number(key.slice(6))].shops;
        return d[key];
    }
    function renderEdit() {
        const d = st.draft;
        $('e-title').textContent = d.id ? '카드 설정' : '카드 더하기';
        $('e-who').textContent = st.me.name;
        $('e-delete').hidden = !d.id;
        const mc = d.id && findCard(d.id);
        $('e-manual').hidden = !mc;
        if (mc) { $('e-manual').innerHTML = manualEditHtml(mc, d.manual); manualDiff(); }
        if (document.activeElement !== $('e-name')) $('e-name').value = d.name;
        $('e-colors').innerHTML = st.data.colors.map(c => `<button type="button" data-color="${c}" class="${c === d.color ? 'on' : ''}" style="background:${c}" aria-label="색"></button>`).join('');
        document.querySelector('[data-chips="aliases"]').innerHTML = chipsHtml(d.aliases, 'aliases', '예: 삼성카드');
        document.querySelector('[data-chips="excludes"]').innerHTML = chipsHtml(d.excludes, 'excludes', '예: 상품권');
        document.querySelector('[data-chips="exclude_words"]').innerHTML = chipsHtml(d.exclude_words, 'exclude_words', '예: 해외');
        const sugg = st.data.card_names.filter(n => !d.aliases.includes(n));
        $('e-sugg').innerHTML = sugg.length ? `최근 알림의 카드 이름: ${sugg.map(n => `<button type="button" data-sugg="${esc(n)}">＋ ${esc(n)}</button>`).join('')}` : '';
        $('e-basis').querySelectorAll('[data-v]').forEach(b => b.classList.toggle('on', b.dataset.v === d.basis));
        if (document.activeElement !== $('e-day')) $('e-day').value = d.start_day;
        $('e-cancel').checked = d.minus_cancel;
        $('e-skip').checked = d.skip_benefit;
        $('e-always').checked = d.count_always;
        if (document.activeElement !== $('e-other')) $('e-other').value = d.other_label;
        $('e-always-row').hidden = d.basis !== 'prev';   // 이번 달 실적 카드에는 없음
        renderPay();
        // 실적 구간: 한 줄 요약 ('30만 · 받는 혜택'), 누르면 그 자리에서 고치기
        $('e-tier-n').textContent = d.tiers.length ? `${d.tiers.length}개` : '';
        $('e-tiers').innerHTML = d.tiers.length ? d.tiers.map((t, i) => st.ui.tier !== i
            ? `<div class="li"><button type="button" class="li-b" data-tier-open="${i}"><b>${t.amount ? `${short(t.amount)} 이상` : '금액 없음'}</b><small>${esc(t.note || '')}</small></button>
                <button type="button" class="x" data-tier-x="${i}" aria-label="구간 빼기">✕</button></div>`
            : `<div class="tier open">
            <div class="tier-h"><input class="amt" data-tier="${i}" data-f="amount" inputmode="numeric" value="${t.amount ? won(t.amount) : ''}" placeholder="300,000">원 이상
                <button type="button" class="fold" data-tier-close>접기 ▴</button></div>
            <input class="note-in" data-tier="${i}" data-f="note" maxlength="80" value="${esc(t.note || '')}" placeholder="받는 혜택 (예: 커피 30% · 통합 할인 월 1만원)"></div>`).join('')
            : '<p class="hint">카드사 안내의 실적 구간이 있으면 넣어 주세요. 예: 30만원 이상 · 50만원 이상</p>';
        // 혜택: 한 줄 요약 ('30만 이상 · 스타벅스 · 30% · 이용 3만까지'), 누르면 언제·어디서·얼마나·월 한도로 묶인 칸을 그 자리에서
        $('e-benefits').innerHTML = d.benefits.length ? d.benefits.map((b, i) => st.ui.ben !== i
            ? `<button type="button" class="li li-b" data-ben-open="${i}"><span><b>${b.icon ? `${esc(b.icon)} ` : ''}${esc(b.name || '') || '이름 없는 혜택'}</b><small>${esc(benSummary(b))}</small></span><i>›</i></button>`
            : `<div class="tier open">
            <div class="tier-h"><input class="ic-in" data-ben="${i}" data-f="icon" maxlength="4" value="${esc(b.icon || '')}" placeholder="🎁" aria-label="아이콘">
                <input data-ben="${i}" data-f="name" maxlength="20" value="${esc(b.name || '')}" placeholder="혜택 이름 (예: 스타벅스 50%)" aria-label="혜택 이름">
                <button type="button" class="fold" data-ben-close>접기 ▴</button></div>
            <div class="grp">언제</div>
            <div class="tog flat"><span>필요한 실적<small>조건이 없으면 비워 두세요</small></span><span class="row small-t"><input class="num-m" data-ben="${i}" data-f="min" inputmode="numeric" value="${b.min ? won(b.min) : ''}" placeholder="0">원 이상</span></div>
            <div class="tog flat"><span>결제 한 번에<small>이보다 적은 결제는 할인으로 세지 않아요</small></span><span class="row small-t"><input class="num-m" data-ben="${i}" data-f="min_pay" inputmode="numeric" value="${b.min_pay ? won(b.min_pay) : ''}" placeholder="0">원 이상</span></div>
            <div class="grp">어디서</div>
            <div class="seg"><button type="button" data-ben-all-v="${i}" data-v="0"${b.all ? '' : ' class="on"'}>정한 가게</button><button type="button" data-ben-all-v="${i}" data-v="1"${b.all ? ' class="on"' : ''}>모든 가게</button></div>
            ${b.all ? '<p class="note">이 카드로 결제하면 어디서나 할인으로 세요 (실적에서 뺄 가게는 빼고).</p>'
                : `<p class="note">가게 이름에 이 글자가 있으면 할인으로 세요.</p><div class="chips">${chipsHtml(b.shops || [], `shops:${i}`, '예: 스타벅스')}</div>`}
            <div class="grp">얼마나</div>
            <div class="tog flat"><span>할인율</span><span class="row small-t"><input class="num-m" data-ben="${i}" data-f="rate" inputmode="decimal" value="${b.rate || ''}" placeholder="0">%</span></div>
            <div class="tog"><span>고정 할인<small>결제마다가 아니라 한 달에 한 번</small></span><span class="row small-t"><input class="num-m" data-ben="${i}" data-f="fixed" inputmode="numeric" value="${b.fixed ? won(b.fixed) : ''}" placeholder="0">원</span></div>
            <div class="grp">월 한도</div>
            <div class="seg"><button type="button" data-ben-by="${i}" data-v="discount"${b.limit_by !== 'spend' ? ' class="on"' : ''}>할인 금액</button><button type="button" data-ben-by="${i}" data-v="spend"${b.limit_by === 'spend' ? ' class="on"' : ''}>이용금액</button></div>
            <div class="tog flat"><span>${b.limit_by === 'spend' ? '이용금액' : '받은 할인'}</span><span class="row small-t"><input class="num-m" data-ben="${i}" data-f="limit" inputmode="numeric" value="${b.limit ? won(b.limit) : ''}" placeholder="없음">원까지</span></div>
            ${b.limit_by !== 'spend' ? `<div class="tog flat"><span>한도 다 쓴 뒤<small>카드사가 낮은 할인율로 계속 할인하면 (비우면 없음)</small></span><span class="row small-t"><input class="num-m" data-ben="${i}" data-f="after_rate" inputmode="decimal" value="${b.after_rate || ''}" placeholder="0">%</span></div>` : ''}
            <p class="note" data-ben-max="${i}">${benMaxNote(b)}</p>
            <button type="button" class="ben-del" data-ben-x="${i}">이 혜택 빼기</button></div>`).join('')
            : '<p class="hint">혜택마다 필요한 실적이 다르면 넣어 주세요. 할인 가게와 월 한도를 넣으면 이번 달 할인을 예상해 한도를 세요.</p>';
    }
    // 카드값 결제 칸: 결제일 · 결제 통장 · 이번 결제분 청구서 (알림 금액, 안 오면 직접 넣기)
    function renderPay() {
        const d = st.draft, banks = billData().banks;
        if (document.activeElement !== $('e-payday')) $('e-payday').value = d.pay_day || '';
        $('e-bank').innerHTML = `<option value="">안 정함</option>` + banks.map(b => `<option value="${b.id}"${b.id === d.bank_id ? ' selected' : ''}>${esc(b.name)}</option>`).join('');
        const b = d.id && billOf(d.id);
        if (!b) { $('e-bill').innerHTML = ''; return; }
        const n = b.notice;
        $('e-bill').innerHTML = `<div class="bill-man"><div class="lbl first">${+b.month.slice(5)}월 ${+b.pay_date.slice(8)}일 결제분</div>
            <p class="note" style="margin:0 2px 8px">${n ? `${md(n.at.slice(0, 10))}에 온 청구서 알림: <b>${won(n.amount)}원</b>` : '아직 이 결제분의 청구서 알림이 안 왔어요.'}</p>
            <div class="row"><input id="e-bill-amt" inputmode="numeric" value="${esc(d.bill)}" placeholder="청구 금액 직접 넣기" aria-label="청구 금액 직접 넣기">원</div>
            <p class="note">청구서 알림이 안 오는 카드면 카드사 앱의 결제할 금액을 넣어 주세요. 넣으면 알림 금액보다 먼저 써요. 비우면 청구서 알림대로.</p></div>`;
    }
    // 혜택 한 줄 요약: '30만 이상 · 스타벅스 · 30% · 이용 3만까지'
    function benSummary(b) {
        const parts = [b.min ? `${short(b.min)} 이상` : '조건 없음', b.all ? '모든 가게' : ((b.shops || []).join(', ') || '가게 없음')];
        if (b.min_pay) parts.push(`${short(b.min_pay)}원 이상 결제`);
        const off = [b.rate ? `${b.rate}%` : '', b.fixed ? `${short(b.fixed)}원` : ''].filter(Boolean).join(' + ');
        parts.push(off || '할인 없음');
        if (b.limit) parts.push(`${b.limit_by === 'spend' ? '이용' : '할인'} ${short(b.limit)}까지${b.limit_by !== 'spend' && b.after_rate ? `, 뒤 ${b.after_rate}%` : ''}`);
        return parts.join(' · ');
    }
    const editView = $('edit-view');
    editView.addEventListener('input', e => {
        const d = st.draft, t = e.target;
        if (t.id === 'manual-amt') { d.manual.amount = t.value; manualDiff(); }
        else if (t.dataset.disc != null) {
            const i = Number(t.dataset.disc), note = editView.querySelector(`[data-disc-note="${i}"]`);
            d.manual.disc[i] = t.value;
            if (note) note.textContent = spendNote(t.value, { rate: +t.dataset.rate, spend_limit: +t.dataset.cap });
        }
        else if (t.id === 'e-name') d.name = t.value;
        else if (t.id === 'e-other') d.other_label = t.value;
        else if (t.id === 'e-day') d.start_day = digits(t.value);
        else if (t.id === 'e-payday') d.pay_day = Math.min(31, digits(t.value));
        else if (t.id === 'e-bill-amt') d.bill = t.value;
        else if (t.dataset.tier != null) {
            const tier = d.tiers[Number(t.dataset.tier)];
            tier[t.dataset.f] = t.dataset.f === 'amount' ? digits(t.value) : t.value;
        } else if (t.dataset.ben != null) {
            const b = d.benefits[Number(t.dataset.ben)], f = t.dataset.f;
            b[f] = f === 'rate' || f === 'after_rate' ? (parseFloat(t.value.replace(/[^\d.]/g, '')) || 0) : ['min', 'min_pay', 'fixed', 'limit'].includes(f) ? digits(t.value) : t.value;
            const note = editView.querySelector(`[data-ben-max="${t.dataset.ben}"]`);
            if (note) note.textContent = benMaxNote(b);
        }
    });
    // 금액 칸은 칸을 떠날 때 쉼표를 붙여 다시 보임
    editView.addEventListener('focusout', e => {
        const t = e.target;
        if (t.matches('input[inputmode="numeric"]') && !['e-day', 'e-payday'].includes(t.id)) t.value = digits(t.value) ? won(digits(t.value)) : '';
    });
    editView.addEventListener('change', e => {
        if (e.target.id === 'e-bank') st.draft.bank_id = e.target.value ? Number(e.target.value) : null;
        if (e.target.id === 'e-cancel') st.draft.minus_cancel = e.target.checked;
        if (e.target.id === 'e-skip') st.draft.skip_benefit = e.target.checked;
        if (e.target.id === 'e-always') st.draft.count_always = e.target.checked;
        if (e.target.dataset.benAll != null) { st.draft.benefits[Number(e.target.dataset.benAll)].all = e.target.checked; renderEdit(); }
    });
    function addChip(key) {
        const input = editView.querySelector(`[data-chip-in="${key}"]`);
        const v = input.value.trim().replace(/\s+/g, ' ');
        if (!v) { input.focus(); return; }
        const list = chipList(key);
        if (!list.includes(v)) list.push(v);
        renderEdit();
        const again = editView.querySelector(`[data-chip-in="${key}"]`);
        if (again) again.focus();
    }
    editView.addEventListener('keydown', e => {
        const k = e.target.dataset && e.target.dataset.chipIn;
        if (k && e.key === 'Enter') { e.preventDefault(); addChip(k); }
    });
    editView.addEventListener('click', e => {
        const d = st.draft, t = e.target;
        const btn = t.closest('button');
        if (!btn) return;
        const ui = st.ui;
        if (btn.dataset.manualOpen != null || btn.dataset.manualClose != null) { ui.manual = btn.dataset.manualOpen != null; renderEdit(); }
        else if (btn.dataset.tierOpen != null) { ui.tier = Number(btn.dataset.tierOpen); renderEdit(); }
        else if (btn.dataset.tierClose != null) { ui.tier = -1; renderEdit(); }
        else if (btn.dataset.benOpen != null) { ui.ben = Number(btn.dataset.benOpen); renderEdit(); }
        else if (btn.dataset.benClose != null) { ui.ben = -1; renderEdit(); }
        else if (btn.dataset.benAllV != null) { d.benefits[Number(btn.dataset.benAllV)].all = btn.dataset.v === '1'; renderEdit(); }
        else if (btn.dataset.manualClear != null) clearManual();
        else if (btn.dataset.color) { d.color = btn.dataset.color; renderEdit(); }
        else if (btn.dataset.chipAdd) addChip(btn.dataset.chipAdd);
        else if (btn.dataset.chipX) { chipList(btn.dataset.chipX).splice(Number(btn.dataset.i), 1); renderEdit(); }
        else if (btn.dataset.sugg) { d.aliases.push(btn.dataset.sugg); if (!d.name.trim()) d.name = btn.dataset.sugg; renderEdit(); }
        else if (btn.dataset.tierX) { d.tiers.splice(Number(btn.dataset.tierX), 1); ui.tier = -1; renderEdit(); }
        else if (btn.dataset.benX) { d.benefits.splice(Number(btn.dataset.benX), 1); ui.ben = -1; renderEdit(); }
        else if (btn.dataset.benBy != null) { d.benefits[Number(btn.dataset.benBy)].limit_by = btn.dataset.v; renderEdit(); }
        else if (btn.dataset.v && btn.closest('#e-basis')) { d.basis = btn.dataset.v; renderEdit(); }
        else if (btn.id === 'e-add-tier' || btn.id === 'e-add-ben') {
            const tier = btn.id === 'e-add-tier';
            // 새 구간·혜택은 펼친 채로 (다른 것은 접음)
            if (tier) { d.tiers.push({ amount: 0, note: '' }); ui.tier = d.tiers.length - 1; }
            else { d.benefits.push({ name: '', icon: '', min: 0, min_pay: 0, shops: [], all: false, rate: 0, fixed: 0, limit: 0, limit_by: 'discount' }); ui.ben = d.benefits.length - 1; }
            renderEdit();
            const ins = editView.querySelector(tier ? `[data-tier="${ui.tier}"][data-f="amount"]` : `[data-ben="${ui.ben}"][data-f="name"]`);
            if (ins) ins.focus();
        }
    });
    $('e-save').addEventListener('click', async () => {
        const d = st.draft;
        // 넣기를 누르지 않고 칸에 남긴 글자도 넣음
        editView.querySelectorAll('[data-chip-in]').forEach(i => { const v = i.value.trim(); const l = chipList(i.dataset.chipIn); if (v && !l.includes(v)) l.push(v); });
        const msg = $('edit-msg');
        if (!d.name.trim()) { msg.textContent = '카드 이름을 넣어 주세요.'; return; }
        if (!d.aliases.length) { msg.textContent = '결제 알림 속 카드 이름을 하나 이상 넣어 주세요. (예: 삼성카드)'; return; }
        const tiers = d.tiers.filter(t => t.amount > 0 || (t.note || '').trim());
        // 틀린 구간·혜택은 접혀 있으면 안 보이므로 펼쳐서 알림
        const bad = (msgText, key, i) => { st.ui[key] = i; renderEdit(); msg.textContent = msgText; };
        const badTier = d.tiers.findIndex(t => !t.amount && (t.note || '').trim());
        if (badTier >= 0) { bad('구간 금액을 넣어 주세요.', 'tier', badTier); return; }
        const benefits = d.benefits.filter(b => (b.name || '').trim() || b.min || b.shops.length);
        const badBen = d.benefits.findIndex(b => !(b.name || '').trim() && (b.min || b.shops.length));
        if (badBen >= 0) { bad('혜택 이름을 넣어 주세요.', 'ben', badBen); return; }
        const dup = d.benefits.findIndex((b, i) => (b.name || '').trim() && d.benefits.findIndex(x => (x.name || '').trim() === b.name.trim()) !== i);
        if (dup >= 0) { bad('같은 이름의 혜택이 있어요.', 'ben', dup); return; }
        const body = { action: d.id ? 'edit' : 'add', id: d.id || undefined, name: d.name.trim(), color: d.color, aliases: d.aliases, basis: d.basis,
                       start_day: d.start_day || 1, mode: benefits.length && !tiers.length ? 'benefit' : 'amount', tiers, benefits, excludes: d.excludes, exclude_words: d.exclude_words, minus_cancel: d.minus_cancel, skip_benefit: d.skip_benefit, count_always: d.count_always,
                       other_label: d.other_label.trim(),
                       pay_day: d.pay_day || 0, bank_id: d.bank_id };
        if (d.pay_day > 31) { msg.textContent = '결제일은 1~31일이에요.'; return; }
        $('e-save').disabled = true;
        // 금액 맞추기를 먼저 (지금 저장된 혜택 이름으로), 그다음 카드 설정
        const mc = d.id && findCard(d.id), mb = mc && d.manual ? manualBody(mc, d.manual) : null;
        if (mb) {
            const r = await act(mb);
            if (r.status !== 200) { $('e-save').disabled = false; msg.textContent = msgOf(r.data); return; }
        }
        const { status, data } = await act(body);
        $('e-save').disabled = false;
        if (status !== 200) { msg.textContent = msgOf(data) + (mb ? ' (금액 맞추기는 저장했어요)' : ''); return; }
        // 청구 금액 직접 넣기: 바뀌었을 때만 (비우면 지우고 청구서 알림대로)
        const ob = d.id && billOf(d.id);
        if (ob && digits(d.bill) !== (ob.manual || 0)) {
            const r = await act({ action: 'bill', id: d.id, month: ob.month, amount: String(d.bill).trim() ? digits(d.bill) : null });
            if (r.status !== 200) { msg.textContent = msgOf(r.data) + ' (카드 설정은 저장했어요)'; await load(); return; }
        }
        msg.textContent = '';
        const id = d.id || data.id;
        st.draft = null;
        history.replaceState({ cards: 1 }, '', `#c${id}`);
        await load();
    });
    $('e-delete').addEventListener('click', async () => {
        const d = st.draft;
        if (!confirm(`'${d.name}' 카드를 지울까요?\n카드 설정만 지워지고 읽은 결제는 그대로 남아요.`)) return;
        const { status, data } = await act({ action: 'delete', id: d.id });
        if (status !== 200) { $('edit-msg').textContent = msgOf(data); return; }
        st.draft = null;
        history.replaceState(null, '', location.pathname);
        await load();
    });

    // ==========================================
    // 설정
    // ==========================================
    function renderSet() {
        const s = st.data.settings;
        window.siteAlerts.set({ card: s });     // 알림 네 가지 (settings.js가 저장, s도 함께 바뀜)
        document.querySelectorAll('[data-set]').forEach(i => { i.checked = !!s[i.dataset.set]; });
        renderBanks();
        renderRules();
    }
    // 내 통장: 색 네모(누르면 다음 색) · 이름 칸(떠나면 저장) · 이 통장을 고른 카드 수 · ✕
    const BANK_COLORS = ['#B45309', '#0F6E56', '#1D3A8A', '#A32D2D', '#534AB7', '#378ADD', '#D4537E', '#111827'];
    function renderBanks() {
        $('banks').innerHTML = billData().banks.map(b => {
            const n = st.data.cards.filter(c => c.bank_id === b.id).length;
            return `<div class="set-row bank"><button type="button" class="bdot" data-bank-color="${b.id}" style="background:${esc(b.color)}" aria-label="${esc(b.name)} 색 바꾸기"></button>
                <input data-bank-name="${b.id}" maxlength="20" value="${esc(b.name)}" aria-label="통장 이름"><span class="v">카드 ${n}장</span>
                <button type="button" class="x" data-bank-x="${b.id}" aria-label="${esc(b.name)} 지우기">✕</button></div>`;
        }).join('');
    }
    async function bankSend(body) {
        const { status, data } = await act(body);
        $('set-msg').textContent = status === 200 ? '' : msgOf(data);
        await load();
        return status === 200;
    }
    // '＋ 통장 더하기'를 누르면 그 자리에 이름 칸이 나옴 (비운 채 떠나면 다시 닫힘)
    function openBankNew(on) {
        $('bank-open').hidden = on;
        $('bank-new-row').hidden = !on;
        if (on) $('bank-new').focus(); else $('bank-new').value = '';
    }
    async function addBank() {
        const name = $('bank-new').value.trim();
        if (!name) { $('bank-new').focus(); return; }
        if (await bankSend({ action: 'bank_add', name })) openBankNew(false);
    }
    $('bank-open').addEventListener('click', () => openBankNew(true));
    $('bank-add').addEventListener('click', addBank);
    $('bank-new').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); addBank(); } });
    $('bank-new-row').addEventListener('focusout', e => { if (!$('bank-new').value.trim() && !$('bank-new-row').contains(e.relatedTarget)) openBankNew(false); });
    $('banks').addEventListener('click', e => {
        const t = e.target.closest('button');
        if (!t) return;
        const id = Number(t.dataset.bankColor || t.dataset.bankX), b = bankOf(id);
        if (!b) return;
        if (t.dataset.bankColor) bankSend({ action: 'bank_edit', id, name: b.name, color: BANK_COLORS[(BANK_COLORS.indexOf(b.color) + 1) % BANK_COLORS.length] });
        else if (confirm(`'${b.name}' 통장을 지울까요?\n이 통장을 고른 카드는 '통장 안 정함'이 돼요.`)) bankSend({ action: 'bank_delete', id });
    });
    $('banks').addEventListener('change', e => {
        const id = Number(e.target.dataset.bankName), b = bankOf(id);
        if (!b) return;
        const name = e.target.value.trim();
        if (!name) { e.target.value = b.name; return; }
        if (name !== b.name) bankSend({ action: 'bank_edit', id, name, color: b.color });
    });

    // ==========================================
    // 청구서 알림 알아보기 (card_bills.py 규칙): 진짜 알림에서 낱말을 눌러 '이 낱말이 모두 든 알림은 청구서'
    // ==========================================
    const rnorm = v => String(v || '').replace(/\s+/g, '').toLowerCase();
    const rs = { open: false, id: null, sample: '', words: [], nth: 0, card: null, samples: null, test: null, seq: 0, timer: null };
    function amountText(r) { return r.amount_nth ? `${r.amount_nth}번째 금액` : "'결제예정금액' 같은 이름 뒤 금액 (없으면 첫 금액)"; }
    function renderRules() {
        const d = billData();
        $('rule-builtin').checked = d.builtin !== false;
        $('rules').innerHTML = (d.rules || []).map(r => `<div class="set-row rule"><div class="n">
                <div class="rwords">${r.words.map(w => `<span class="rw">${esc(w)}</span>`).join('')}</div>
                <small>카드: ${r.card_name ? esc(r.card_name) : '알림 속 카드 이름대로'} · 금액: ${esc(amountText(r))}</small>
                <small>${r.hits ? `지금까지 ${r.hits}번 맞음${r.last_hit ? ` · 마지막 ${md(r.last_hit)}` : ''}` : '아직 맞은 알림 없음'}</small></div>
            <button type="button" class="small" data-rule-edit="${r.id}">고치기</button>
            <button type="button" class="x" data-rule-x="${r.id}" aria-label="규칙 지우기">✕</button></div>`).join('');
    }
    $('rule-builtin').addEventListener('change', async e => {
        const { status, data } = await act({ action: 'bill_builtin', on: e.target.checked });
        $('set-msg').textContent = status === 200 ? '' : msgOf(data);
        await load();
    });
    $('rule-open').addEventListener('click', () => openRule({}));
    $('rules').addEventListener('click', async e => {
        const t = e.target.closest('button');
        if (!t) return;
        const r = (billData().rules || []).find(x => x.id === Number(t.dataset.ruleEdit || t.dataset.ruleX));
        if (!r) return;
        if (t.dataset.ruleEdit) { openRule({ id: r.id, sample: r.sample, words: r.words, nth: r.amount_nth, card: r.card_id }); return; }
        if (!confirm(`'${r.words.join(' + ')}' 규칙을 지울까요?\n이미 청구서로 넣은 알림은 그대로 있어요.`)) return;
        const { status, data } = await act({ action: 'bill_rule_delete', id: r.id });
        $('set-msg').textContent = status === 200 ? '' : msgOf(data);
        await load();
    });
    // 규칙 만들기 창: o {id?, sample?, words?, nth?, card?}
    async function openRule(o) {
        Object.assign(rs, { open: true, id: o.id || null, sample: o.sample || '', words: [...(o.words || [])], nth: o.nth || 0,
                            card: o.card == null ? null : o.card, test: null });
        $('rule-msg').textContent = '';
        $('rule-title').textContent = rs.id ? '청구서 알림 규칙 고치기' : '청구서 알림 규칙 만들기';
        $('rule-bg').hidden = $('rule-sheet').hidden = false;
        if (!rs.sample) await loadSamples(); else { renderRule(); testRule(); }
    }
    function closeRule() { rs.open = false; clearTimeout(rs.timer); $('rule-bg').hidden = $('rule-sheet').hidden = true; }
    async function loadSamples() {
        rs.sample = '';
        $('rule-body').innerHTML = '<p class="hint">최근 알림을 불러오는 중…</p>';
        const { status, data } = await act({ action: 'bill_rule_samples' });
        if (status !== 200) { $('rule-msg').textContent = msgOf(data); return; }
        rs.samples = data.items;
        renderRule();
    }
    // 낱말: 숫자 덩어리와 나머지 글자 (띄어쓰기·괄호에서 끊음). 'N원'의 숫자는 몇 번째 금액인지 (서버 AMOUNT_RE와 같은 차례)
    function ruleTokens(raw) {
        const amts = [...raw.matchAll(/(?<![\d,])(\d{1,3}(?:,\d{3})+|\d+)\s*원/g)].map(m => m.index);
        const toks = [...raw.matchAll(/\d[\d,]*(?:[/.:-]\d+)*|[^\s\d[\](){}<>]+/g)]
            .map(m => ({ t: m[0], num: /^\d/.test(m[0]), nth: /^\d/.test(m[0]) ? amts.indexOf(m.index) + 1 : 0 }));
        // 금액 단추가 '원'까지 보여 주니, 바로 뒤 낱말의 앞 '원'은 뗌 ('원입니다' → '입니다')
        toks.forEach((x, i) => { if (i && toks[i - 1].nth && !x.num && x.t.startsWith('원')) x.t = x.t.slice(1); });
        return toks.filter(x => x.t);
    }
    function renderRule() {
        if (!rs.sample) {
            const items = (rs.samples || []).map((it, i) => `<div class="pk-item${it.bill_like ? ' like' : ''}">
                <div class="pk-top"><span>${md(it.at.slice(0, 10))} ${esc((it.at || '').slice(11, 16))}${it.source ? ` · ${esc(it.source)}` : ''}</span>${it.bill_like ? '<span class="tag">청구서 같아요</span>' : ''}</div>
                <div class="pk-text">${esc(it.text)}</div><div class="pk-row"><span class="sp"></span><button type="button" class="small primary" data-rule-sample="${i}">이 알림으로</button></div></div>`).join('');
            $('rule-body').innerHTML = `<p class="hint">1. 청구서 알림을 하나 고르세요. 최근 30일에 받은 알림이에요.</p>${items || '<p class="none">고를 알림이 없어요. 청구서 알림을 한 번 받은 뒤에 만들어 주세요.</p>'}`;
            return;
        }
        const raw = rs.sample.replace(/\s*\n\s*/g, ' '), toks = ruleTokens(raw), on = new Set(rs.words.map(rnorm));
        const btns = toks.map(x => x.num
            ? (x.nth ? `<button type="button" class="w amt${rs.nth === x.nth ? ' on' : ''}" data-rule-nth="${x.nth}">${esc(x.t)}원</button>` : `<span class="w num">${esc(x.t)}</span>`)
            : (`<button type="button" class="w${on.has(rnorm(x.t)) ? ' on' : ''}" data-rule-word="${esc(x.t)}">${esc(x.t)}</button>`)).join('');
        const extra = rs.words.filter(w => !toks.some(x => !x.num && rnorm(x.t) === rnorm(w)));
        const t = rs.test;
        const test = !rs.words.length ? '<p class="note">알아볼 낱말을 하나 이상 눌러 주세요.</p>'
            : !t ? '<p class="note">최근 알림에 맞춰 보는 중…</p>'
            : `<div class="wprev"><b>최근 알림 ${t.total}개 중 ${t.hits}개가 맞아요</b>${t.samples.map(x => `<div><span>${md(x.at.slice(0, 10))} ${esc(x.text.slice(0, 40))}${x.text.length > 40 ? '…' : ''}</span><span>${x.amount ? won(x.amount) + '원' : '금액 없음'}</span></div>`).join('')}</div>
               ${t.pay_hits ? `<p class="warn">결제 알림 ${t.pay_hits}개도 맞아요. 저장하면 앞으로 이런 결제 알림도 청구서가 되니, 청구서에만 있는 낱말을 더 골라 주세요.</p>`
                 : t.hits > 10 ? '<p class="warn">맞는 알림이 많아요. 결제 알림까지 청구서가 될 수 있으니 낱말을 더 골라 주세요.</p>' : ''}`;
        const cardsOpt = st.data.cards.map(c => `<option value="${c.id}"${rs.card === c.id ? ' selected' : ''}>${esc(c.name)}</option>`).join('');
        $('rule-body').innerHTML = `<div class="wsheet rule-sheet">
            <b>1. 본보기 알림</b><div class="raw">${esc(raw)}</div><button type="button" class="pk-more" data-rule-resample>다른 알림 고르기</button>
            <b>2. 알아볼 낱말 누르기 <small>모두 들어 있어야 해요</small></b>
            <div class="words">${btns}</div>
            ${extra.length ? `<div class="words">${extra.map(w => `<button type="button" class="w on" data-rule-word="${esc(w)}">${esc(w)} ✕</button>`).join('')}</div>` : ''}
            <p class="note">고른 낱말: ${rs.words.length ? rs.words.map(esc).join(' + ') : '없음'} · 금액: ${rs.nth ? `${rs.nth}번째 금액 (초록 금액)` : "'결제예정금액' 같은 이름 뒤, 없으면 첫 금액"}. 초록 금액을 누르면 그 자리의 금액을 써요.</p>
            ${test}
            <b>3. 어느 카드의 청구서인가요</b>
            <select id="rule-card" aria-label="청구서 카드"><option value="">알림 속 카드 이름대로</option>${cardsOpt}</select>
            <div class="wacts">${rs.id ? '<button type="button" class="small" data-rule-del>지우기</button>' : ''}<button type="button" class="small" data-rule-cancel>취소</button>
                <button type="button" class="small primary" data-rule-save${rs.words.length ? '' : ' disabled'}>저장</button></div></div>`;
    }
    function testRule() {
        clearTimeout(rs.timer);
        rs.test = null;
        if (!rs.words.length) return;
        const seq = ++rs.seq;
        rs.timer = setTimeout(async () => {
            const { status, data } = await act({ action: 'bill_rule_test', words: rs.words, amount_nth: rs.nth, card_id: rs.card });
            if (seq !== rs.seq || !rs.open) return;
            if (status !== 200) { $('rule-msg').textContent = msgOf(data); return; }
            rs.test = data;
            renderRule();
        }, 250);
    }
    $('rule-close').addEventListener('click', closeRule);
    $('rule-bg').addEventListener('click', closeRule);
    $('rule-sheet').addEventListener('change', e => {
        if (e.target.id !== 'rule-card') return;
        rs.card = e.target.value ? Number(e.target.value) : null;
    });
    $('rule-sheet').addEventListener('click', async e => {
        const t = e.target.closest('button');
        if (!t) return;
        $('rule-msg').textContent = '';
        if (t.dataset.ruleSample != null) { rs.sample = rs.samples[Number(t.dataset.ruleSample)].text; rs.words = []; rs.nth = 0; renderRule(); return; }
        if (t.dataset.ruleResample != null) { loadSamples(); return; }
        if (t.dataset.ruleCancel != null) { closeRule(); return; }
        if (t.dataset.ruleWord != null) {
            const w = t.dataset.ruleWord, i = rs.words.findIndex(x => rnorm(x) === rnorm(w));
            if (i >= 0) rs.words.splice(i, 1); else if (rs.words.length >= 8) { $('rule-msg').textContent = '낱말은 8개까지 고를 수 있어요.'; return; } else rs.words.push(w);
            testRule(); renderRule(); return;
        }
        if (t.dataset.ruleNth != null) { const n = Number(t.dataset.ruleNth); rs.nth = rs.nth === n ? 0 : n; testRule(); renderRule(); return; }
        if (t.dataset.ruleDel != null) {
            if (!confirm('이 규칙을 지울까요?\n이미 청구서로 넣은 알림은 그대로 있어요.')) return;
            const { status, data } = await act({ action: 'bill_rule_delete', id: rs.id });
            if (status !== 200) { $('rule-msg').textContent = msgOf(data); return; }
            closeRule(); await load(); return;
        }
        if (t.dataset.ruleSave != null) {
            t.disabled = true;
            const body = { action: 'bill_rule_save', words: rs.words, amount_nth: rs.nth, card_id: rs.card, sample: rs.sample };
            if (rs.id) body.id = rs.id;
            const { status, data } = await act(body);
            t.disabled = false;
            if (status !== 200) { $('rule-msg').textContent = msgOf(data); return; }
            closeRule();
            await load();
            const m = data.moved ? `지난 알림 ${data.moved}개를 청구서로 넣었어요.` : '';
            if ($('set-msg')) $('set-msg').textContent = m;
            if (m && st.view === 'list') $('list-msg').textContent = m;
        }
    });

    $('set-view').addEventListener('change', e => {
        const k = e.target.dataset.set;
        if (k) send({ action: 'settings', [k]: e.target.checked });
    });

    // 앱의 뒤로 단추: 목록이 아니면 한 단계 뒤로
    window.appBusy = () => st.view === 'edit';
    window.ledgerBack = () => {
        if (rs.open) { closeRule(); return true; }
        if (pk.id != null) { closePick(); return true; }
        if (st.wordPay != null) { st.wordPay = null; st.picks = []; render(); return true; }
        if (st.openPay != null) { st.openPay = null; render(); return true; }
        if (st.view !== 'list') { back(); return true; }
        return false;
    };

    load();
})();
