/* (그라데이션의 안쪽 원은 바깥 원 안에 쏙 들어 있어야 함. 삐져나오면 온몸에 흰빛이 덮임)
   구르지 않는 빛: 뒤에 지는 옅은 그림자, 오른쪽 아래로 짙어지는 그늘, 바닥에서 되비친 테, 왼쪽 위에 비친 창문 빛 */
function light(c, l) {
    const { shade, soft = 1 } = LOOK[l], blur = (x, y, r0, X, Y, r1, stops, far = 101) => { const g = c.createRadialGradient(x, y, r0, X, Y, r1); for (const [at, f] of stops) g.addColorStop(at, f); c.fillStyle = g; c.fillRect(-far, -far, far * 2, far * 2); };
    c.save();     // 몸통 바깥으로만 지는 그림자. 겹친 과일이 또렷이 나뉘어 보임
    const ring = new Path2D(); ring.rect(-125, -125, 250, 250); ring.arc(0, 0, 99.6, 0, TAU); c.clip(ring, 'evenodd');
    blur(2, 4, 94, 2, 4, 114, [[0, `rgba(${shade},.42)`], [.4, `rgba(${shade},.16)`], [1, `rgba(${shade},0)`]], 125);
    c.restore();
    c.save();
    c.beginPath(); c.arc(0, 0, 100.4, 0, TAU); c.clip();
    blur(-30, -36, 30, -12, -14, 122, [[0, `rgba(${shade},0)`], [.5, `rgba(${shade},.03)`], [.8, `rgba(${shade},.22)`], [1, `rgba(${shade},.56)`]]);
    blur(-7, -8, 88, 0, 0, 101, [[0, 'rgba(255,255,255,0)'], [.7, `rgba(255,236,206,${.1 * soft})`], [1, `rgba(255,240,214,${.34 * soft})`]]);
    blur(-38, -46, 0, -38, -46, 58, [[0, `rgba(255,255,255,${.5 * soft})`], [.4, `rgba(255,255,255,${.2 * soft})`], [1, 'rgba(255,255,255,0)']]);
    c.restore();
    c.save();     // 창문 빛: 둥근 막대와 작은 점
    c.translate(-43, -58); c.rotate(-.64);
    const g = c.createLinearGradient(0, -10, 0, 11); g.addColorStop(0, `rgba(255,255,255,${.96 * soft})`); g.addColorStop(1, `rgba(255,255,255,${.3 * soft})`);
    c.fillStyle = g; c.beginPath(); c.ellipse(0, 0, 23, 10.5, 0, 0, TAU); c.fill();
    oval(c, -36, 4, 5.4, 4.6, `rgba(255,255,255,${.75 * soft})`);
    c.restore();
}
