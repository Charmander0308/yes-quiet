"""두부 아이콘(노랑 #FFD23F 바탕에 진회색 선 얼굴)을 PNG로 그린다. Pillow 없이 표준 라이브러리만 쓴다.
python make_icon.py  ->  icon.png(256), icon-32.png(32),
                         icon-day.png(256, 알림 ON: 노랑 바탕에 눈 뜬 두부), icon-night.png(256, 알림 OFF: 진회색 바탕에 자는 두부)
"""
import math
import struct
import zlib
from pathlib import Path

BRAND = (255, 210, 63)  # #FFD23F
INK = (48, 48, 54)


# 모양은 256x256 좌표 기준 "거리 함수"(0보다 작으면 안쪽)로 정의한다.
def ellipse(cx, cy, rx, ry):
    return lambda x, y: (math.hypot((x - cx) / rx, (y - cy) / ry) - 1) * min(rx, ry)


def segment(ax, ay, bx, by, w):
    def d(x, y):
        dx, dy = bx - ax, by - ay
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        return math.hypot(x - ax - t * dx, y - ay - t * dy) - w
    return d


def triangle(pts, r):
    def d(x, y):
        dist = min(segment(*pts[i], *pts[(i + 1) % 3], 0)(x, y) for i in range(3))
        cross = [(pts[(i + 1) % 3][0] - pts[i][0]) * (y - pts[i][1]) - (pts[(i + 1) % 3][1] - pts[i][1]) * (x - pts[i][0])
                 for i in range(3)]
        inside = all(c >= 0 for c in cross) or all(c <= 0 for c in cross)
        return (-dist if inside else dist) - r
    return d


def arc_bottom(cx, cy, rad, w):
    """아래쪽 반원 선 (입 모양 ω 한쪽)"""
    return lambda x, y: abs(math.hypot(x - cx, y - cy) - rad) - w if y >= cy else 99


def crescent(cx, cy, r):
    """초승달: 원에서 오른쪽 위로 비킨 원을 뺀다"""
    return lambda x, y: max(ellipse(cx, cy, r, r)(x, y), -ellipse(cx + r * 0.55, cy - r * 0.35, r * 0.85, r * 0.85)(x, y))


def rrect(x0, y0, x1, y1, r):
    cx, cy, hx, hy = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 - r, (y1 - y0) / 2 - r
    def d(x, y):
        qx, qy = abs(x - cx) - hx, abs(y - cy) - hy
        return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r
    return d


def stroke(f, w):
    return lambda x, y: abs(f(x, y)) - w


def union(*fs):
    return lambda x, y: min(f(x, y) for f in fs)


def mirror(make, *args):
    """왼쪽 모양과 좌우 대칭인 오른쪽 모양을 함께 만든다."""
    return union(make(*args), lambda x, y: make(*args)(256 - x, y))


ears = mirror(triangle, [(30, 122), (50, 46), (104, 80)], 13)
head = ellipse(128, 152, 114, 94)


def fit(layers, s, cx, cy):
    """256 좌표로 그린 얼굴을 (128, 150) 기준 s배로 줄여 (cx, cy)에 놓는다."""
    def t(f):
        return lambda x, y: f(128 + (x - cx) / s, 150 + (y - cy) / s) * s
    return [(t(f), c) for f, c in layers]


def line_face(col, closed=False, w=9):
    eyes = mirror(arc_bottom, 82, 138, 17, w * 0.5) if closed else mirror(ellipse, 82, 146, 15, 15)
    return [
        (stroke(union(ears, head), w), col),
        (eyes, col),
        (triangle([(116, 172), (140, 172), (128, 183)], 3), col),
        (union(arc_bottom(119, 189, 9, w * 0.4), arc_bottom(137, 189, 9, w * 0.4)), col),
        (mirror(segment, 22, 186, 64, 190, w * 0.35), col),  # 수염
        (mirror(segment, 26, 206, 66, 200, w * 0.35), col),
    ]


circle = ellipse(128, 128, 127, 127)
APP = [(rrect(8, 8, 248, 248, 52), BRAND)] + fit(line_face(INK), 0.74, 128, 138)
DAY = [(circle, BRAND)] + fit(line_face(INK), 0.78, 128, 136)
NIGHT = [(circle, INK), (crescent(126, 33, 15), BRAND)] + fit(line_face(BRAND, True), 0.78, 128, 136)


def render(size, layers, ss=3):
    rows = []
    for py in range(size):
        row = bytearray([0])  # PNG 줄마다 필터 바이트
        for px in range(size):
            r = g = b = a = 0
            for sy in range(ss):
                for sx in range(ss):
                    x = (px + (sx + 0.5) / ss) * 256 / size
                    y = (py + (sy + 0.5) / ss) * 256 / size
                    for f, c in reversed(layers):  # 위쪽 레이어부터 보고 처음 맞는 색
                        if f(x, y) < 0:
                            r, g, b, a = r + c[0], g + c[1], b + c[2], a + 1
                            break
            n = ss * ss
            row += bytes([r // a, g // a, b // a, 255 * a // n] if a else [0, 0, 0, 0])
        rows.append(bytes(row))
    return rows


def write_png(path, size, layers):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 8비트 RGBA
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                           + chunk(b"IDAT", zlib.compress(b"".join(render(size, layers)))) + chunk(b"IEND", b""))


def write_ico(path, pngs):
    """PNG를 그대로 담은 .ico (Windows Vista 이후 지원). exe 아이콘용."""
    datas = [Path(p).read_bytes() for p in pngs]
    out = struct.pack("<HHH", 0, 1, len(datas))
    offset = 6 + 16 * len(datas)
    for d in datas:
        w = struct.unpack(">I", d[16:20])[0]
        out += struct.pack("<BBBBHHII", w % 256, w % 256, 0, 0, 1, 32, len(d), offset)  # 256px는 0으로 적는 규칙
        offset += len(d)
    Path(path).write_bytes(out + b"".join(datas))


if __name__ == "__main__":
    here = Path(__file__).parent
    write_png(here / "icon.png", 256, APP)
    write_png(here / "icon-32.png", 32, APP)
    write_png(here / "icon-day.png", 256, DAY)
    write_png(here / "icon-night.png", 256, NIGHT)
    write_ico(here / "icon.ico", [here / "icon.png", here / "icon-32.png"])
    print("ok")
