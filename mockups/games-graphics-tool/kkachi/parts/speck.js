/* k: 네 가지 가운데 몇 번째 */
const speck = (c, k) => stamp(c, `speck ${k} ${dark}`, ...(FLY && !dark ? [-24, -24, 48, 48, 1] : [-13, -13, 26, 26, 1]), q => {
    if (SNOW) { if (k === 3) bit(q, BITS.winter, 12, false); else glow(q, 0, 0, 11, dark ? 'rgba(226,236,255,.95)' : '#fff'); }
    else if (!FLY) bit(q, BITS[SEASON][k], 12, dark);
    else if (dark) { glow(q, 0, 0, 12, 'rgba(226,255,130,.95)', 'rgba(190,255,90,0)'); oval(q, 0, 0, 2.6, 2.6, '#fbffd8'); }
    else { q.rotate(Math.PI / 2); bit(q, BITS.summer, 22, false); }     // 위를 보는 그림이라 오른쪽을 보게 돌림
});
