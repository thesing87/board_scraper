/* 눈동자: 짙은 갈색 유리알. 아래쪽에 되비친 빛, 왼쪽 위에 큰 반짝임. rim: 짙은 과일에서는 옅은 테 */
function pupil(c, er, wide, rim) {
    const a = er * (wide ? .72 : 1), b = er * (wide ? .84 : 1.22), g = c.createRadialGradient(0, b * .55, 0, 0, b * .1, b * 1.15);
    g.addColorStop(0, '#9a5a2c'); g.addColorStop(.45, '#4a2014'); g.addColorStop(1, '#1d0b0e');
    if (rim && !wide) oval(c, 0, 0, a * 1.13, b * 1.11, 'rgba(255,240,230,.5)');
    oval(c, 0, 0, a, b, g);
    oval(c, -a * .32, -b * .4, a * .4, a * .44, '#fff');
    oval(c, a * .36, b * .34, a * .17, a * .17, 'rgba(255,255,255,.85)');
}
