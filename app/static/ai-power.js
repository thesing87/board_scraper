// 로컬 AI의 상태 글과 전원 단추, 외출 모드 줄: 대시보드 카드(dashboard.js)와 로컬 AI 화면(ai.js)이 함께 씀 (/api/ai, localai.py)
'use strict';

(function () {
    const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const PC = { on: '켜짐', off: '꺼짐', waking: '켜는 중', leaving: '끄는 중' };
    const AWAY = [3, 5, 10, 30];      // 외출 모드의 분 (localai.py의 AWAY_MINUTES와 같게)
    const AI = { on: '켜짐', off: '꺼짐', starting: '켜는 중', stopping: '끄는 중', partial: '일부만 켜짐' };

    async function request(body) {
        const res = await fetch('/api/ai', { method: 'POST', credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' }, body: JSON.stringify(body) });
        let data = {};
        try { data = await res.json(); } catch (e) { /* 답이 JSON이 아님 */ }
        if (!res.ok) {
            const error = new Error((data.message || '서버에 닿지 않아요.').replace(/^❌\s*/, ''));
            error.status = res.status;
            throw error;
        }
        return data;
    }

    const aiState = s => s.pc === 'on' && s.ai ? s.ai.state : 'off';
    const pcLabel = s => s.pc === 'off' && s.power === 'sleep' ? '절전' : PC[s.pc];
    // 곧 바뀔 상태: 화면이 더 자주 확인함
    const changing = s => s.pc === 'waking' || s.pc === 'leaving' || ['starting', 'stopping'].includes(aiState(s));

    function summary(s) {
        if (!s.paired) return 'PC와 아직 연결하지 않았어요';
        if (s.problem) return s.problem;
        const parts = [`PC ${pcLabel(s)}`];
        if (s.pc === 'on') {
            parts.push(`AI ${AI[aiState(s)]}`);
            const left = s.ai && s.ai.off_in;
            if (s.busy) parts.push('일하는 중');
            else if (left != null && !(s.away && s.away.on)) parts.push(`안 쓰면 ${Math.max(1, Math.ceil(left / 60))}분 뒤 꺼짐`);
        }
        return parts.join(' · ');
    }

    // 지금 할 수 있는 것만 보임
    function buttons(s) {
        if (!s.paired || s.pc === 'waking' || s.pc === 'leaving' || s.problem) return '';
        const b = (act, label, cls = '') => `<button type="button" class="ai-act ${cls}" data-ai-act="${act}">${label}</button>`;
        if (s.pc !== 'on') return b('ai_on', 'PC와 AI 켜기', 'is-main') + b('pc_on', 'PC만 켜기');
        const ai = aiState(s);
        return (ai === 'off' || ai === 'partial' ? b('ai_on', 'AI 켜기', 'is-main') : ai === 'stopping' ? '' : b('ai_off', 'AI 끄기'))
            + b('sleep', '절전') + b('shutdown', '종료');
    }

    function pills(s) {
        const pill = (name, text, on) => `<div class="ai-row"><span>${esc(name)}</span><span class="ai-pill ${on === 'on' ? 'is-on' : on === 'off' ? '' : 'is-busy'}">${esc(text)}</span></div>`;
        const ai = aiState(s), gpu = s.gpu && s.gpu.total ? ` · 그래픽 메모리 ${(s.gpu.used / 1024).toFixed(1)}/${Math.round(s.gpu.total / 1024)}GB` : '';
        return pill('내 PC', pcLabel(s), s.pc) + pill(`AI${gpu}`, AI[ai], ai);
    }

    // 외출 모드 줄
    function awayRow(s) {
        if (!s.paired || s.problem || !s.away) return '';
        const { on, minutes, problem } = s.away;
        const say = !on ? '안 쓰면 PC를 재우고, AI를 맡기면 깨워요' : problem ? problem
            : s.pc !== 'off' ? `PC와 AI를 안 쓰면 ${minutes}분 뒤에 재워요`
            : s.power === 'shutdown' ? '꺼져 있어요. AI를 맡기면 저절로 켜져요' : '자는 중이에요. AI를 맡기면 저절로 깨어나요';
        return `<span class="ai-away-text">외출 모드<small>${esc(say)}</small></span>`
            + (on ? `<select data-ai-away="minutes" aria-label="몇 분 안 쓰면 재울까요">${AWAY.map(m => `<option value="${m}"${m === minutes ? ' selected' : ''}>${m}분</option>`).join('')}</select>` : '')
            + `<button type="button" class="ai-switch" role="switch" aria-checked="${on}" aria-label="외출 모드" data-ai-away="on"></button>`;
    }

    // box에 외출 모드 줄을 그리고, 바꾸면 보냄. show(바뀐 상태)와 fail(오류)은 부르는 화면이 정함.
    // 상태를 되풀이해 확인하는 동안 열어 둔 시간 목록이 닫히지 않게 글이 바뀐 때만 다시 그림 (innerHTML과 견주면 브라우저가 고쳐 적은 것과 늘 다름)
    function awayBox(box, show, fail) {
        let now = null, drawn = null;
        const focused = () => box.contains(document.activeElement) ? document.activeElement.dataset.aiAway : '';
        function draw(s, at = focused(), again = false) {
            now = s;
            const html = awayRow(s);
            if (html === drawn && !again) return;
            box.innerHTML = drawn = html;
            const same = at && box.querySelector(`[data-ai-away="${at}"]`);
            if (same) same.focus();
        }
        async function send(on, minutes) {
            const at = focused();
            box.querySelectorAll('[data-ai-away]').forEach(el => { el.disabled = true; });
            try {
                const next = (await request({ action: 'away', on, minutes })).status;
                draw(next, at, true);
                show(next);
            } catch (e) {
                draw(now, at, true);
                fail(e);
            }
        }
        box.addEventListener('click', e => { if (e.target.closest('[data-ai-away="on"]')) send(!now.away.on, now.away.minutes); });
        box.addEventListener('change', e => { if (e.target.dataset.aiAway === 'minutes') send(true, Number(e.target.value)); });
        return s => draw(s);
    }

    // 단추를 눌렀을 때. 바뀐 상태를 돌려줌 (취소하면 null)
    async function act(name, s) {
        if (name === 'sleep' || name === 'shutdown') {
            const warn = (s.user_active ? '지금 PC에 로그인된 화면이 열려 있어요.\n' : '') + (s.busy ? 'AI가 하던 일은 취소돼요.\n' : '');
            if (!window.confirm(warn + (name === 'sleep' ? 'PC를 절전으로 바꿀까요?' : 'PC를 종료할까요? 저장하지 않은 작업이 있으면 종료가 멈출 수 있어요.'))) return null;
            return (await request({ action: 'power_off', mode: name })).status;
        }
        if (name === 'ai_off') {
            if (s.busy && !window.confirm('AI가 하던 일이 취소돼요. 끌까요?')) return null;
            await request({ action: 'ai_off' });
            return { ...s, busy: false, ai: { ...s.ai, state: 'stopping', off_in: null } };
        }
        const got = (await request({ action: 'power_on', ai: name === 'ai_on' })).status;
        if (got.pc === 'on' && name === 'ai_on') got.ai = { ...got.ai, state: 'starting' };
        return got;
    }

    window.aiPower = { request, summary, buttons, pills, act, awayBox, changing, aiState, esc };
})();
