// 시안용: 장면으로 바로 가기, 지금 모습과 견주기
{
    const LOAD = { boy: [['flame', 0, 0, 0, 0], ['stone', 1, 0, 0, 0], ['potion', 1, 1, 0, 0], ['boots', 2, 0, 0, 0]], helm: [['thunder', 0, 0, 0, 1], ['stone', 2, 0, 0, 0], ['fang', 2, 1, 0, 1], ['potion', 3, 0, 0, 0], ['shield', 3, 1, 0, 0]], girl: [['icebow', 0, 0, 0, 2], ['stone', 1, 0, 0, 1], ['bolt', 2, 0, 0, 2], ['fire', 1, 1, 0, 0], ['potion', 3, 0, 0, 0], ['shield', 3, 1, 0, 0]] };
    const enterAt = (who, n) => { const d = play.fresh(who, 1, { smith: 3, herb: 5, pack: 3 }, 3); d.n = n; if (n > 2) d.items = LOAD[who]; enter({ id: 'mock' + n + Date.now(), seq: 0, data: d }); };
    const village = i => { FAKE.castle.sum = [120, 900, 3200, 6400][i]; FAKE.home = [{ smith: 0, herb: 0, pack: 0 }, { smith: 1, herb: 0, pack: 1 }, { smith: 3, herb: 1, pack: 2 }, { smith: 4, herb: 4, pack: 4 }][i]; learn(fake()); saved = null; home(); };
    const SCENES = [
        ['마을, 다 고친 모습', () => village(3)], ['마을, 고치는 중', () => village(2)], ['마을, 처음 모습', () => village(0)],
        ['숲에서 싸우기', () => enterAt('boy', 1)], ['임금 슬라임', () => enterAt('boy', 3)], ['수정 동굴에서 싸우기', () => enterAt('helm', 5)], ['수정 골렘', () => enterAt('helm', 7)],
        ['불의 성에서 싸우기', () => enterAt('girl', 9)], ['붉은 용', () => enterAt('girl', 11)], ['전리품 고르기', () => { enterAt('boy', 2); play.wave = play.plan.waves.length; play.foes.length = 0; play.treasure(500); }],
        ['마을 고치기', () => { village(2); fixing(); }], ['물건 도감', () => { village(3); book(); }], ['가족 순위', () => { village(3); ranks(); }],
    ];
    const s = $('scene'), v = $('seen'), b = $('cmp');
    s.innerHTML = '<option value="">장면 고르기</option>' + SCENES.map(([n], i) => `<option value="${i}">${n}</option>`).join('');
    const look = on => { v.classList.toggle('on', on); b.textContent = on ? '해 보기' : '지금과 견주기'; b.setAttribute('aria-expanded', on); if (on && live && !busy()) pause(); };
    window.goScene = i => { look(false); if (pack.open) pack.close(); SCENES[i][1](); };
    s.onchange = () => { if (s.value !== '') goScene(+s.value); s.value = ''; s.blur(); };
    b.onclick = () => look(!v.classList.contains('on'));
    b.hidden = !PAIRS.length;
    v.innerHTML = PAIRS.map(([n, a, c]) => `<section><h2>${n}</h2><div class="pair"><figure><img src="${a}" alt="지금 모습"><figcaption>지금</figcaption></figure><figure><img src="${c}" alt="새 모습"><figcaption>새 그림</figcaption></figure></div></section>`).join('');
}
