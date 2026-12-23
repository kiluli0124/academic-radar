#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成「双雷达学术工作台」高清多尺寸 Windows 桌面图标 (scripts/dual_radar.ico)
融合 H∞ 靛蓝与知微青绿双雷达视觉语言
"""
from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

OUT_ICO = Path(__file__).resolve().parent / "dual_radar.ico"


def build_with_pillow() -> bool:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False

    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 1. 圆角深色曜石渐变底板
    for y in range(16, size - 16):
        t = (y - 16) / (size - 32)
        r = int(15 * (1 - t) + 11 * t)
        g = int(23 * (1 - t) + 34 * t)
        b = int(46 * (1 - t) + 56 * t)
        draw.line([(16, y), (size - 16, y)], fill=(r, g, b, 255))

    # 利用圆角蒙版裁切为圆角矩形 (Squircle 风格)
    mask = Image.new("L", (size, size), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([12, 12, size - 13, size - 13], radius=56, fill=255)
    base = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    base.paste(img, (0, 0), mask)
    draw = ImageDraw.Draw(base)

    # 外边框微光
    draw.rounded_rectangle([13, 13, size - 14, size - 14], radius=55, outline=(99, 102, 241, 160), width=3)

    cx, cy = size // 2, size // 2

    # 2. 雷达扫描扇区光晕 (青绿 + 靛紫双扇面)
    overlay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.pieslice([38, 38, size - 38, size - 38], start=210, end=285, fill=(79, 70, 229, 85))
    odraw.pieslice([38, 38, size - 38, size - 38], start=30, end=105, fill=(13, 148, 136, 90))
    base = Image.alpha_composite(base, overlay)
    draw = ImageDraw.Draw(base)

    # 3. 同心双雷达环与十字坐标轴
    for rad, col, w in [
        (88, (129, 140, 248, 150), 3),
        (62, (45, 212, 191, 165), 3),
        (36, (148, 163, 184, 120), 2),
    ]:
        draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=col, width=w)

    draw.line([(cx - 94, cy), (cx + 94, cy)], fill=(148, 163, 184, 65), width=2)
    draw.line([(cx, cy - 94), (cx, cy + 94)], fill=(148, 163, 184, 65), width=2)

    # 4. 两条扫描指针 + 信号亮点
    ang1 = math.radians(-75)
    draw.line([(cx, cy), (cx + int(88 * math.cos(ang1)), cy + int(88 * math.sin(ang1)))], fill=(165, 180, 252, 240), width=4)
    ang2 = math.radians(105)
    draw.line([(cx, cy), (cx + int(88 * math.cos(ang2)), cy + int(88 * math.sin(ang2)))], fill=(94, 234, 212, 240), width=4)

    # 两个雷达捕获脉冲点 (H∞ 靛紫点 & 知微青绿点)
    pts = [
        (cx - 38, cy - 50, (129, 140, 248, 255), (199, 210, 254, 110)),
        (cx + 42, cy + 44, (45, 212, 191, 255), (153, 246, 228, 110)),
    ]
    for px, py, core_c, halo_c in pts:
        draw.ellipse([px - 12, py - 12, px + 12, py + 12], fill=halo_c)
        draw.ellipse([px - 6, py - 6, px + 6, py + 6], fill=core_c)

    # 中心核心发光圆点
    draw.ellipse([cx - 13, cy - 13, cx + 13, cy + 13], fill=(255, 255, 255, 245))
    draw.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], fill=(79, 70, 229, 255))

    base.save(
        str(OUT_ICO),
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    return True


def build_stdlib_ico() -> None:
    """零依赖 PNG-in-ICO 生成兜底。"""
    w = h = 64
    rows = []
    cx = cy = 31.5
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            dx, dy = x - cx, y - cy
            # 圆角框判断
            ax, ay = abs(dx), abs(dy)
            in_box = ax <= 28 and ay <= 28 and (max(ax - 18, 0) ** 2 + max(ay - 18, 0) ** 2 <= 100)
            if not in_box:
                row.extend((0, 0, 0, 0))
                continue
            dist = math.hypot(dx, dy)
            if abs(dist - 22) < 1.3:
                row.extend((129, 140, 248, 255))
            elif abs(dist - 14) < 1.3:
                row.extend((45, 212, 191, 255))
            elif dist < 3.5:
                row.extend((255, 255, 255, 255))
            else:
                row.extend((15, 23, 42, 255))
        rows.append(bytes(row))

    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )
    ico_hdr = struct.pack("<HHH", 0, 1, 1)
    ico_dir = struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(png), 6 + 16)
    OUT_ICO.write_bytes(ico_hdr + ico_dir + png)


if __name__ == "__main__":
    if build_with_pillow():
        print(f"[图标生成] 已通过 Pillow 生成多尺寸高清图标: {OUT_ICO}")
    else:
        build_stdlib_ico()
        print(f"[图标生成] 已通过标准库生成图标: {OUT_ICO}")
