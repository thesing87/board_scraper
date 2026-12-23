// 로컬 AI의 상태 글과 전원 단추: 대시보드 카드(dashboard.js)와 로컬 AI 화면(ai.js)이 함께 씀 (/api/ai, localai.py)
'use strict';

(function () {
    const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
    const PC = { on: '켜짐', off: '꺼짐', waking: '켜는 중', leaving: '끄는 중' };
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
            else if (left != null) parts.push(`안 쓰면 ${Math.max(1, Math.ceil(left / 60))}분 뒤 꺼짐`);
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

    window.aiPower = { request, summary, buttons, pills, act, changing, aiState, esc };
})();
