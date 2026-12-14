'use strict';

// 오늘의 밈 화면: 날짜(#YYYY-MM-DD, 없으면 오늘)의 급상승 말 → 그 말이 들어간 글 링크.
// 서버(memes.py)가 디시 실베·싱갤 개념글 제목을 모아 계산한 것을 /api/memes에서 받아 그리기만 함. 오늘은 5분마다 새로 받음
const $ = id => document.getElementById(id);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const WEEK = '일월화수목금토';
const POSTS_SHOWN = () => (window.matchMedia('(max-width: 640px)').matches ? 2 : 3);
const REFRESH_MS = 5 * 60 * 1000;

const state = { data: null, open: new Set() };

function dayLabel(iso) {
    const d = new Date(iso + 'T00:00:00');
    return `${d.getMonth() + 1}/${d.getDate()} (${WEEK[d.getDay()]})`;
}
function shortDay(iso) { return `${Number(iso.slice(5, 7))}/${Number(iso.slice(8, 10))}`; }
function shiftDay(iso, n) {
    const d = new Date(iso + 'T00:00:00');
    d.setDate(d.getDate() + n);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
function hashDay() {
    const m = location.hash.match(/^#(\d{4}-\d{2}-\d{2})$/);
    return m ? m[1] : '';
}

// 제목 속 그 말(어절마다)에 형광펜
function highlight(title, term) {
    let html = esc(title);
    for (const word of term.split(' ').filter(Boolean)) {
        html = html.replace(new RegExp(esc(word).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), m => `<mark>${m}</mark>`);
    }
    return html;
}

function sparkHtml(counts) {
    const max = Math.max(1, ...counts);
    return `<span class="spark" title="최근 ${counts.length}일 (${counts.join(' · ')})">`
        + counts.map((c, i) => `<i${i === counts.length - 1 ? ' class="t"' : ''} style="height:${Math.max(1, Math.round(c / max * 16))}px"></i>`).join('')
        + '</span>';
}

// Gemini 풀이 칸: 뜻(짐작이면 '추정') + 유래. 풀이를 켰는데 아직 없으면 기다리는 중
function noteHtml(m) {
    const n = m.note;
    if (!n) return state.data && state.data.explain ? '<div class="mean is-wait">뜻 풀이를 기다리는 중 (3시간마다 새로 뜬 말을 물어봐요)</div>' : '';
    return `<div class="mean"><b>${n.sure ? '뜻' : '뜻(추정)'}</b>${esc(n.meaning)}${n.sure ? '' : ' <span class="low">· 제목만 보고 짐작</span>'}`
        + (n.origin ? `<span class="origin">↳ ${esc(n.origin)}</span>` : '') + '</div>';
}

function memeHtml(m, i) {
    const shown = state.open.has(m.term) ? m.posts.length : POSTS_SHOWN();
    const where = (m.boards || []).map(([b, n]) => `${esc(b)} ${n}`);
    if (m.trend) where.push('구글 트렌드');
    const rest = m.post_total - Math.min(shown, m.posts.length);
    return `<div class="meme" data-term="${esc(m.term)}">
        <div class="rank">${i + 1}</div>
        <div class="head">
            <span class="word">${esc(m.term)}</span>
            ${m.new ? '<span class="newb">🆕 새로 등장</span>' : ''}
            ${m.days > 1 ? `<span class="streak">${m.days}일째</span>` : ''}
            <span class="x">×${m.ratio}</span>
            <span class="cnt">오늘 ${m.count}회${where.length ? ' · ' + where.join(' · ') : ''}</span>
            ${sparkHtml(m.spark)}
        </div>
        ${noteHtml(m)}
        <ul class="posts">${m.posts.slice(0, shown).map(p => `<li>
            ${p.board ? `<span class="src">${esc(p.board)}</span>` : ''}
            <a href="${esc(p.link)}" target="_blank" rel="noopener noreferrer">${highlight(p.title, m.term)}</a>
            <span class="at">${esc(p.at)}</span></li>`).join('')}</ul>
        ${rest > 0 ? `<button type="button" class="more" data-more="${esc(m.term)}">글 ${rest}개 더 보기 ▾</button>`
            : (state.open.has(m.term) && m.posts.length > POSTS_SHOWN() ? `<button type="button" class="more" data-more="${esc(m.term)}">접기 ▴</button>` : '')}
    </div>`;
}

function render() {
    const d = state.data;
    if (!d) return;
    const isToday = d.day === d.today;
    $('day-label').textContent = dayLabel(d.day);
    $('day-today').hidden = !isToday;
    $('prev').disabled = !d.oldest || d.day <= d.oldest;
    $('next').disabled = d.day >= d.today;
    // 마지막 확인: 디시 목록 중 가장 늦게 확인한 것, 실패는 디시 목록 중 하나라도
    const dcStatus = (d.sources || []).map(x => ({ ...((d.status || {})[x.key] || {}), name: x.name })).filter(x => x.at);
    const st = dcStatus.reduce((a, b) => (a.at || '') > b.at ? a : b, {});
    const failed = dcStatus.find(x => x.error);
    // 뒤늦게 넣은 곳(루리웹·유튜브) 중 아직 기록이 짧아 세지 않는 곳
    const late = key => { const x = (d.late || {})[key]; return x && !x.counted ? x : null; };
    $('day-stat').innerHTML = `제목 <b>${d.titles.toLocaleString('ko-KR')}</b>개`
        + (d.sources || []).filter(x => x.count).map(x => ` · ${esc(x.name)} ${x.count.toLocaleString('ko-KR')}`
                        + (late(x.key) ? ` <span class="wait" title="지난 기록이 쌓이면 순위 계산에 넣어요. 그전에는 디시에서 뜬 말에 글만 같이 보여 줘요.">(${late(x.key).wait_days}일 뒤부터 계산)</span>` : '')).join('')
        + (d.trend_count ? ` · 구글 트렌드 ${d.trend_count}` : '')
        + (d.baseline_days ? ` · 지난 ${d.baseline_days}일과 비교` : '')
        + (isToday && st.at ? ` · 마지막 확인 ${esc(st.at.slice(11, 16))}` : '');

    const notes = [];
    if (!d.baseline_days) notes.push('아직 비교할 지난 기록이 없어요. 하루치가 쌓이면 다음 날부터 급상승 말을 찾아요.');
    else if (d.baseline_days < d.rules.baseline_days) notes.push(`아직 기록이 ${d.baseline_days}일치라 결과가 부정확할 수 있어요.`);
    const gem = (d.status || {}).gemini;
    if (isToday && d.explain && gem && gem.error) notes.push(`뜻 풀이 실패 (${esc(gem.at.slice(11, 16))}): ${esc(gem.error)}`);
    if (isToday && failed) notes.push(`${esc(failed.name)} 마지막 모으기 실패 (${esc(failed.at.slice(11, 16))}): ${esc(failed.error)}`);
    $('notice').hidden = !notes.length;
    $('notice').innerHTML = notes.join('<br>');

    $('rules').textContent = `오늘 ${d.rules.min_count}회 이상 · 평소보다 ${d.rules.min_ratio}배 이상`;
    $('hot').innerHTML = d.hot.length ? d.hot.map(memeHtml).join('')
        : `<p class="empty">${(d.issues || []).length || (d.others || []).length ? '밈으로 보이는 말은 없어요. 많이 나온 말은 아래 오늘의 화제와 그 밖에 많이 나온 말에 있어요.' : d.baseline_days ? (isToday ? '아직 기준을 넘은 말이 없어요. 30분마다 새 글을 모아 다시 계산해요.' : '이날은 기준을 넘은 말이 없었어요.') : '지난 기록이 쌓이면 여기에 보여요.'}</p>`;

    const issues = d.issues || [];
    $('issue-card').hidden = !issues.length;
    $('issues').innerHTML = issues.map(x => `<div><b>${esc(x.term)}</b><span class="tag">×${x.ratio} · ${x.count}회</span>`
        + `<span class="m">${esc(x.note.meaning)}</span>`
        + (x.posts[0] ? ` <a href="${esc(x.posts[0].link)}" target="_blank" rel="noopener noreferrer">글 보기</a>` : '') + '</div>').join('');

    const others = d.others || [];
    $('other-card').hidden = !others.length;
    $('others').innerHTML = others.map(x => `<div><b>${esc(x.term)}</b><span class="tag">×${x.ratio} · ${x.count}회</span>`
        + (x.note.meaning ? `<span class="m">${esc(x.note.meaning)}</span>` : '') + '</div>').join('');

    $('cont-card').hidden = !d.continuing.length;
    $('cont').innerHTML = d.continuing.map(c => `<div><b>${esc(c.term)}</b><span>${c.days}일째 · 오늘 ${c.count}회</span>`
        + (c.note && c.note.meaning ? `<span class="m">${esc(c.note.meaning)}</span>` : '') + '</div>').join('');
    $('cool-card').hidden = !d.cooling.length;
    $('cool').innerHTML = d.cooling.map(c => `<div><b>${esc(c.term)}</b><span>최고 ${shortDay(c.peak_day)} ${c.peak_count}회 → 오늘 ${c.count}회</span><span class="down">−${c.drop}%</span></div>`).join('');

    $('near-card').hidden = !(d.show_near_miss && d.near_miss.length);
    $('near').innerHTML = `<table><tr><th>말</th><th class="n">오늘</th><th class="n">평소(하루 평균)</th><th class="n">배수</th><th>빠진 이유</th></tr>`
        + d.near_miss.map(n => `<tr><td>${esc(n.term)}</td><td class="n">${n.count}</td><td class="n">${n.base_avg}</td><td class="n">×${n.ratio}</td><td class="why">${esc(n.why)}</td></tr>`).join('')
        + '</table>';

    $('foot').textContent = '디시 실시간 베스트·싱글벙글 개념글·국내야구 갤러리·오늘의유머 유머베스트는 30분마다, 구글 트렌드는 3시간마다 확인해요 · 같은 제목은 한 번만, 뉴스 퍼 온 글(속보·단독 등)은 세지 않아요';
}

async function load(day) {
    try {
        const res = await fetch('/api/memes' + (day ? `?day=${encodeURIComponent(day)}` : ''), { headers: { 'Accept': 'application/json' } });
        if (!res.ok) throw new Error(res.status);
        const data = await res.json();
        if (state.data && state.data.day !== data.day) state.open.clear();
        state.data = data;
        render();
    } catch (e) {
        $('notice').hidden = false;
        $('notice').textContent = '불러오지 못했어요. 잠시 뒤 다시 열어 주세요.';
    }
}

function go(day) {
    if (!state.data) return;
    location.hash = day && day !== state.data.today ? day : '';
    if (!location.hash) load('');
}

$('prev').addEventListener('click', () => state.data && go(shiftDay(state.data.day, -1)));
$('next').addEventListener('click', () => state.data && go(shiftDay(state.data.day, 1)));
$('hot').addEventListener('click', e => {
    const btn = e.target.closest('[data-more]');
    if (!btn) return;
    const term = btn.dataset.more;
    state.open.has(term) ? state.open.delete(term) : state.open.add(term);
    render();
});
window.addEventListener('hashchange', () => load(hashDay()));
setInterval(() => {
    if (state.data && state.data.day === state.data.today && !document.hidden) load(hashDay());
}, REFRESH_MS);
load(hashDay());
