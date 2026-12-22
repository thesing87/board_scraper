// 서고의 밤: 붓. 그림과 납작한 도형을 캔버스에 찍음. 무엇을 어디에 그릴지는 seogo-draw.js
// - WebGL2로 한 장면을 모아 한꺼번에 보냄 (하나씩 보내면 적이 많을 때 휴대폰에서 끊김). WebGL2가 없으면 같은 일을 2D 캔버스로 함
// - 자리와 길이는 게임 안의 것, 색은 '#rrggbb', 투명도는 0~1
'use strict';

const $ = id => document.getElementById(id);
const cv = $('cv');
let ATLAS = null;         // 구운 그림을 모두 모은 큰 한 장. 그릴 준비가 되면 있음
let ox = 0, oy = 0;       // 화면 왼쪽 위의 자리
let ratio = 1;            // 그림을 구운 배율과 지금 배율의 비 (화질을 낮출 때는 다시 굽지 않고 줄여 그림)
const outside = (px, py, reach) => px < -reach || py < -reach || px > cv.width + reach || py > cv.height + reach;

/* 그래픽 장치를 잃었다가 되돌려 받지 못한 적이 있으면 이 창에서는 2D로 */
const FLAT = 'seogo-flat';
let gl = null;
try { gl = sessionStorage.getItem(FLAT) ? null : cv.getContext('webgl2', { alpha: false, antialias: false, depth: false, stencil: false }); } catch (e) { /* 저장이 막힌 곳에서도 2D로 */ }

function glPen() {
    const MOST = 4000, data = new ArrayBuffer(MOST * 80), F = new Float32Array(data), C = new Uint32Array(data);     // 네모마다 꼭짓점 넷, 꼭짓점마다 자리 둘 · 그림 속 자리 둘 · 색 하나
    let n = 0, tile = null, size = null;     // 모아 둔 네모 수, 바닥 그림, 캔버스 크기를 넘기는 곳
    let wu = 0, wv = 0;                      // 큰 한 장 속의 흰 점 (도형은 흰 점에 색을 입힘)
    function setup() {
        const p = gl.createProgram();
        for (const [type, code] of [
            [gl.VERTEX_SHADER, 'in vec2 p; in vec2 t; in vec4 c; uniform vec2 size; out vec2 at; out vec4 ink; void main() { gl_Position = vec4(p.x / size.x * 2. - 1., 1. - p.y / size.y * 2., 0., 1.); at = t; ink = c; }'],
            [gl.FRAGMENT_SHADER, 'in vec2 at; in vec4 ink; uniform sampler2D art; out vec4 o; void main() { o = texture(art, at) * ink; }'],
        ]) {
            const s = gl.createShader(type);
            gl.shaderSource(s, '#version 300 es\nprecision highp float;\n' + code);
            gl.compileShader(s);
            gl.attachShader(p, s);
        }
        gl.linkProgram(p);
        gl.useProgram(p);
        size = gl.getUniformLocation(p, 'size');
        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
        for (const [name, count, type, from] of [['p', 2, gl.FLOAT, 0], ['t', 2, gl.FLOAT, 8], ['c', 4, gl.UNSIGNED_BYTE, 16]]) {
            const a = gl.getAttribLocation(p, name);
            gl.enableVertexAttribArray(a);
            gl.vertexAttribPointer(a, count, type, type === gl.UNSIGNED_BYTE, 20, from);
        }
        const corners = new Uint16Array(MOST * 6);
        for (let i = 0; i < MOST; i++) corners.set([i * 4, i * 4 + 1, i * 4 + 2, i * 4, i * 4 + 2, i * 4 + 3], i * 6);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, corners, gl.STATIC_DRAW);
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);     // 색에 투명도를 미리 곱해 둠
        gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    }
    function picture(old, image, wrap) {
        if (old) gl.deleteTexture(old);
        const t = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, t);
        for (const [k, v] of [[gl.TEXTURE_WRAP_S, wrap], [gl.TEXTURE_WRAP_T, wrap], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
        image.width = image.height = 0;     // 다 옮긴 캔버스는 바로 돌려줌
        return t;
    }
    function flush() {
        if (!n) return;
        gl.bufferData(gl.ARRAY_BUFFER, F, gl.STREAM_DRAW, 0, n * 20);
        gl.drawElements(gl.TRIANGLES, n * 6, gl.UNSIGNED_SHORT, 0);
        n = 0;
    }
    const room = () => { if (n === MOST) flush(); return n++ * 20; };     // 네모 하나 넣을 자리
    function dot(i, x, y, u, v, c) { F[i] = x; F[i + 1] = y; F[i + 2] = u; F[i + 3] = v; C[i + 4] = c; }
    const RGB = {};
    function ink(color, alpha) {
        const v = RGB[color] ??= parseInt(color.slice(1), 16), a = clamp(alpha, 0, 1);
        return (a * 255 << 24 | (v & 255) * a << 16 | (v >> 8 & 255) * a << 8 | (v >> 16) * a) >>> 0;
    }
    /* 반지름 r0에서 r1까지의 둥근 띠를 곧은 조각 k개로. c0은 안쪽, c1은 바깥쪽 색 */
    function band(px, py, r0, r1, c0, c1, from, to, k) {
        const dc = Math.cos((to - from) / k), ds = Math.sin((to - from) / k);
        for (let c = Math.cos(from), s = Math.sin(from); k > 0; k--) {
            const c2 = c * dc - s * ds, s2 = s * dc + c * ds, i = room();
            dot(i, px + c * r0, py + s * r0, wu, wv, c0);
            dot(i + 5, px + c * r1, py + s * r1, wu, wv, c1);
            dot(i + 10, px + c2 * r1, py + s2 * r1, wu, wv, c1);
            dot(i + 15, px + c2 * r0, py + s2 * r0, wu, wv, c0);
            c = c2;
            s = s2;
        }
    }
    const SIGN = [1, 1, -1, -1, 1];     // 네모의 k번째 꼭짓점은 (SIGN[k], SIGN[k + 1]) 쪽
    const pieces = (r, turn) => Math.max(3, Math.ceil(4.4 * Math.sqrt(r) * Math.abs(turn) / TAU));     // 둥근 티가 안 깨질 만큼
    setup();
    cv.addEventListener('webglcontextlost', e => {     // 휴대폰이 그래픽 장치를 거둬 감: 되돌려 받을 때까지 판이 멈춰 있음
        e.preventDefault();
        ATLAS = tile = null;
        n = 0;
        let left = 5;     // 보고 있는데도 이만큼(초) 안 돌아오면 2D로 다시 엶 (하던 판은 저장돼 있음)
        const wait = () => {
            if (ATLAS) return;
            if (document.hidden) left = 5;
            else if (!left--) { sessionStorage.setItem(FLAT, '1'); location.reload(); return; }
            setTimeout(wait, 1000);
        };
        wait();
    });
    cv.addEventListener('webglcontextrestored', () => { setup(); resize(true); dirty = true; });
    return {
        limit: gl.getParameter(gl.MAX_TEXTURE_SIZE),
        load(big, white) {
            if (gl.isContextLost()) return;
            wu = (white.u0 + white.u1) / 2;
            wv = (white.v0 + white.v1) / 2;
            ATLAS = picture(ATLAS, big, gl.CLAMP_TO_EDGE);
        },
        lay(planks) { if (!gl.isContextLost()) tile = picture(tile, planks, gl.REPEAT); },
        floor(mx, my, side) {
            const W = cv.width, H = cv.height, i = room();
            gl.viewport(0, 0, W, H);
            gl.uniform2f(size, W, H);
            gl.bindTexture(gl.TEXTURE_2D, tile);
            dot(i, 0, 0, mx / side, my / side, 0xffffffff);
            dot(i + 5, W, 0, (mx + W) / side, my / side, 0xffffffff);
            dot(i + 10, W, H, (mx + W) / side, (my + H) / side, 0xffffffff);
            dot(i + 15, 0, H, mx / side, (my + H) / side, 0xffffffff);
            flush();
            gl.bindTexture(gl.TEXTURE_2D, ATLAS);
        },
        put(im, x, y, sx = 1, sy = 1, rot = 0, alpha = 1) {
            const z = view.z, px = (x - ox) * z, py = (y - oy) * z, w = im.width * sx * ratio / 2, h = im.height * sy * ratio / 2;
            if (outside(px, py, Math.abs(w) + Math.abs(h))) return;
            const c = rot ? Math.cos(rot) : 1, s = rot ? Math.sin(rot) : 0, ax = c * w, ay = s * w, bx = -s * h, by = c * h;
            const k = alpha < 1 ? (Math.max(0, alpha) * 255 | 0) * 0x01010101 >>> 0 : 0xffffffff, i = room();
            dot(i, px - ax - bx, py - ay - by, im.u0, im.v0, k);
            dot(i + 5, px + ax - bx, py + ay - by, im.u1, im.v0, k);
            dot(i + 10, px + ax + bx, py + ay + by, im.u1, im.v1, k);
            dot(i + 15, px - ax + bx, py - ay + by, im.u0, im.v1, k);
        },
        fan(x, y, r, from, to, color, alpha = 1) {
            const z = view.z, px = (x - ox) * z, py = (y - oy) * z, c = ink(color, alpha), k = pieces(r *= z, to - from);
            if (!(r > .5) || outside(px, py, r)) return;
            band(px, py, 0, r - .5, c, c, from, to, k);
            band(px, py, r - .5, r + .5, c, 0, from, to, k);     // 가장자리를 부드럽게
        },
        hoop(x, y, r, width, color, alpha = 1) {
            const z = view.z, px = (x - ox) * z, py = (y - oy) * z, c = ink(color, alpha), w = width * z / 2, k = pieces(r *= z, TAU);
            if (!(r > w + .5) || outside(px, py, r + w)) return;
            band(px, py, r - w - .5, r - w + .5, 0, c, 0, TAU, k);
            band(px, py, r - w + .5, r + w - .5, c, c, 0, TAU, k);
            band(px, py, r + w - .5, r + w + .5, c, 0, 0, TAU, k);
        },
        slab(x, y, ax, ay, bx, by, color, alpha = 1) {
            const z = view.z, px = (x - ox) * z, py = (y - oy) * z, c = ink(color, alpha), la = Math.hypot(ax, ay) * z, lb = Math.hypot(bx, by) * z;
            if (!(la * lb > 0) || outside(px, py, la + lb)) return;
            const soft = ay || bx ? .5 : 0;     // 기울어진 것은 가장자리를 부드럽게
            const corner = (i, k, grow, c) => {
                const s = SIGN[k] * (1 + soft * grow / la) * z, t = SIGN[k + 1] * (1 + soft * grow / lb) * z;
                dot(i, px + ax * s + bx * t, py + ay * s + by * t, wu, wv, c);
            };
            const i = room();
            for (let k = 0; k < 4; k++) corner(i + k * 5, k, -1, c);
            if (soft) for (let k = 0; k < 4; k++) {
                const j = room(), next = (k + 1) % 4;
                corner(j, k, -1, c);
                corner(j + 5, k, 1, 0);
                corner(j + 10, next, 1, 0);
                corner(j + 15, next, -1, c);
            }
        },
        done: flush,
    };
}

/* 같은 일을 2D 캔버스로 */
function flatPen() {
    const ctx = cv.getContext('2d', { alpha: false });
    let pattern = null, plain = false;     // 바닥 무늬, 지금 좌표 변환이 없는 상태인지
    function brush(color, alpha) {
        const z = view.z;
        plain = false;
        ctx.setTransform(z, 0, 0, z, -ox * z, -oy * z);
        ctx.globalAlpha = clamp(alpha, 0, 1);
        ctx.fillStyle = ctx.strokeStyle = color;
        ctx.beginPath();
    }
    return {
        limit: Infinity,
        load(big) { ATLAS = big; },
        lay(planks) { pattern = ctx.createPattern(planks, 'repeat'); },
        floor(mx, my) {
            plain = false;
            ctx.globalAlpha = 1;
            ctx.setTransform(1, 0, 0, 1, -mx, -my);
            ctx.fillStyle = pattern;
            ctx.fillRect(mx, my, cv.width, cv.height);
        },
        put(im, x, y, sx = 1, sy = 1, rot = 0, alpha = 1) {
            const z = view.z, px = (x - ox) * z, py = (y - oy) * z, w = im.width, h = im.height;
            sx *= ratio;
            sy *= ratio;
            if (outside(px, py, (w * Math.abs(sx) + h * Math.abs(sy)) / 2)) return;
            ctx.globalAlpha = clamp(alpha, 0, 1);
            if (!rot && sx > 0 && sy > 0) {
                if (!plain) { ctx.setTransform(1, 0, 0, 1, 0, 0); plain = true; }
                ctx.drawImage(ATLAS, im.x, im.y, w, h, px - w * sx / 2, py - h * sy / 2, w * sx, h * sy);
                return;
            }
            const c = Math.cos(rot), s = Math.sin(rot);
            plain = false;
            ctx.setTransform(c * sx, s * sx, -s * sy, c * sy, px, py);
            ctx.drawImage(ATLAS, im.x, im.y, w, h, -w / 2, -h / 2, w, h);
        },
        fan(x, y, r, from, to, color, alpha = 1) {
            if (!(r > 0)) return;
            brush(color, alpha);
            if (Math.abs(to - from) < TAU) ctx.moveTo(x, y);
            ctx.arc(x, y, r, from, to);
            ctx.fill();
        },
        hoop(x, y, r, width, color, alpha = 1) {
            if (!(r > 0)) return;
            brush(color, alpha);
            ctx.lineWidth = width;
            ctx.arc(x, y, r, 0, TAU);
            ctx.stroke();
        },
        slab(x, y, ax, ay, bx, by, color, alpha = 1) {
            brush(color, alpha);
            ctx.moveTo(x + ax + bx, y + ay + by);
            ctx.lineTo(x + ax - bx, y + ay - by);
            ctx.lineTo(x - ax - bx, y - ay - by);
            ctx.lineTo(x - ax + bx, y - ay + by);
            ctx.fill();
        },
        done() {},
    };
}

const pen = gl ? glPen() : flatPen();
/* put 그림 · disc 원 · hoop 고리 · fan 부채꼴 · slab 기울거나 누운 네모 (가운데와 두 변의 절반) · box 반듯한 네모 · dash 끊긴 줄 */
const { put, hoop, fan, slab } = pen;
const disc = (x, y, r, color, alpha) => fan(x, y, r, 0, TAU, color, alpha);
const box = (x, y, w, h, color, alpha) => slab(x + w / 2, y + h / 2, w / 2, 0, 0, h / 2, color, alpha);
function dash(x, y, dx, dy, length, width, color, alpha) {     // (dx, dy) 쪽으로 9만큼 긋고 7만큼 쉼
    for (let d = 0; d < length; d += 16) {
        const l = Math.min(9, length - d) / 2, m = d + l;
        slab(x + dx * m, y + dy * m, dx * l, dy * l, -dy * width / 2, dx * width / 2, color, alpha);
    }
}
