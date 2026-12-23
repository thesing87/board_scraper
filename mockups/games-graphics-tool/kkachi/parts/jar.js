function jarBack(c, T = hues()) {
    const g = c.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, T.glass[0]); g.addColorStop(1, T.glass[1]);
    c.fillStyle = g;
    c.fill(bowl);
    c.imageSmoothingQuality = 'high';
    c.drawImage(SHEET, ...JAR_BACK, -24, -30, W + 48, 40);
}
function jarFront(c, T = hues()) {     // 받은 그림은 유리의 빛뿐이라, 밝은 풍경에서도 보이게 옅은 색과 테를 먼저 깖
    c.fillStyle = T.rim; c.fill(rind, 'evenodd');
    c.strokeStyle = T.edge; c.lineWidth = 1.6; c.stroke(shell);
    c.imageSmoothingQuality = 'high';
    c.globalAlpha = .84; c.drawImage(SHEET, ...JAR, -24, -30, W + 48, H + 56); c.globalAlpha = 1;
}
/* 천 뚜껑. (0, 0)이 병 테두리 가운데 */
function lid(c) {
    c.imageSmoothingQuality = 'high';
    c.drawImage(SHEET, ...LID, -W / 2 - 28, -142, W + 56, 206);
}

