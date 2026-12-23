function face(c, l, mood = '', shut = false) {
    const F = FACE[l], { ex, ey, er } = F, my = ey + er * 1.5 + 4, wide = wideEyed(mood);
    for (const s of [-1, 1]) {
        c.save();     // 볼: 번지는 분홍
        c.translate(s * (ex + er * 1.05 + 3), ey + er * 1.55); c.scale(1, .62);
        const g = c.createRadialGradient(0, 0, 0, 0, 0, er * 1.55); g.addColorStop(0, `rgba(${F.b},.92)`); g.addColorStop(.45, `rgba(${F.b},.6)`); g.addColorStop(1, `rgba(${F.b},0)`);
        c.fillStyle = g; c.fillRect(-er * 1.6, -er * 1.6, er * 3.2, er * 3.2);
        c.restore();
        const x = s * ex, lid = d => { if (F.w) line(c, d, 'rgba(255,240,230,.5)', er * .62); line(c, d, '#2a1014', er * .38); };
        if (mood === 'sleep' || shut) lid(`M${x - er} ${ey}Q${x} ${ey + er * .95} ${x + er} ${ey}`);
        else if (mood === 'joy') lid(`M${x - er} ${ey + er * .4}Q${x} ${ey - er * 1.1} ${x + er} ${ey + er * .4}`);
        else if (wide) { const g = c.createLinearGradient(0, ey - er * 1.7, 0, ey + er * 1.7); g.addColorStop(0, '#d8dbe8'); g.addColorStop(.4, '#fff'); oval(c, x, ey, er * 1.5, er * 1.72, 'rgba(42,16,20,.75)'); oval(c, x, ey, er * 1.38, er * 1.6, g); }
        if (mood === 'worry') line(c, `M${x - er * s} ${ey - er * 2.3}L${x + er * s} ${ey - er * 1.8}`, INK, er * .36);
        else if (F.br && !mood && !shut) line(c, `M${x - er * s} ${ey - er * 1.6}L${x + er * s} ${ey - er * 2.1}`, INK, er * .36);
    }
    c.save();
    c.translate(0, my);
    c.scale(er / 11.5, er / 11.5);
    const m = mood === 'sleep' ? 'dot' : mood === 'joy' ? 'grin' : mood === 'fall' ? 'o' : mood === 'worry' ? 'wave' : F.m, dark = '#2a1014';
    if (m === 'grin') {
        const lips = shape('M-13 -1Q0 3 13 -1Q11 17 0 17Q-11 17 -13 -1Z'), g = c.createLinearGradient(0, 0, 0, 17); g.addColorStop(0, '#5a0f1e'); g.addColorStop(1, '#9c2438');
        fill(c, lips, g); fill(c, 'M-8 14Q-4 7 0 8.4Q4 7 8 14Q4 17 0 17Q-4 17 -8 14Z', '#ff8c98'); line(c, lips, dark, 2.2);
    } else if (m === 'o') { oval(c, 0, 5, 6.4, 8, dark); oval(c, 0, 6, 4.4, 5.8, '#a02a3c'); }
    else if (m === 'dot') oval(c, 0, 3, 3.6, 3, dark);
    else { if (F.w) line(c, MOUTH[m], 'rgba(255,240,230,.45)', 6.4); line(c, MOUTH[m], dark, 3.8); }
    c.restore();
}
