/* 꽃잎·낙엽·눈송이·잠자리. (0, 0)이 가운데, 큰 쪽이 2r. night: 밤에는 남색을 덧입힘 */
function bit(c, at, r, night) {
    const [x, y, w, h] = at, k = 2 * r / Math.max(w, h);
    c.imageSmoothingQuality = 'high';
    c.drawImage(SHEET, x, y, w, h, -w * k / 2, -h * k / 2, w * k, h * k);
    if (night) { c.save(); c.globalCompositeOperation = 'source-atop'; c.fillStyle = 'rgba(24,36,88,.42)'; c.fillRect(-r, -r, r * 2, r * 2); c.restore(); }
}
