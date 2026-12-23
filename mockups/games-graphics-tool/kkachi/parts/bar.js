/* 시안 위쪽 줄: 철과 낮밤 고르기, 지금 모습과 견주기 */
const $s = id => document.getElementById(id);
function season(k) { SEASON = k; SNOW = k === 'winter'; FLY = k === 'summer'; airWas = null; repaint(); }
$s('season').value = SEASON;
$s('season').addEventListener('change', e => { season(e.target.value); e.target.blur(); });
$s('day').addEventListener('click', e => { const on = document.documentElement.classList.toggle('theme-dark'); e.currentTarget.textContent = on ? '낮으로' : '밤으로'; e.currentTarget.blur(); });
$s('cmp').addEventListener('click', e => { const on = $s('seen').classList.toggle('on'); e.currentTarget.textContent = on ? '게임으로' : '지금과 견주기'; e.currentTarget.setAttribute('aria-expanded', on); if (on) leave(); else wakeUp(); });
$s('seen').innerHTML = PAIRS.map(([n, a, b]) => `<section><h2>${n}</h2><div class="pair"><figure><img src="${a}" alt="지금 ${n}"><figcaption>지금</figcaption></figure><figure><img src="${b}" alt="새 그림 ${n}"><figcaption>새 그림</figcaption></figure></div></section>`).join('');
