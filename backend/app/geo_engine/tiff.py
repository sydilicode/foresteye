"""极简 GeoTIFF 解析与预览图生成。

仅处理无人机正射影像最常见的基线格式：未压缩（compression=1）、
条带存储、PlanarConfig=1（RGB 交织）或单波段灰度。压缩或分块（tiled）
影像不支持服务端采样，返回 None，由前端给出明确提示。
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

from PIL import Image

TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 12: 8}


def _parse_ifd(f: Any) -> dict[int, list[Any]] | None:
    """解析第一个 IFD，返回 tag → 值列表；失败返回 None。"""
    head = f.read(4)
    if len(head) < 4:
        return None
    if head[:2] not in (b"II", b"MM"):
        return None
    fmt = "<" if head[:2] == b"II" else ">"
    f.seek(4)
    ifd_off = struct.unpack(fmt + "I", f.read(4))[0]
    if not ifd_off:
        return None
    f.seek(ifd_off)
    (count,) = struct.unpack(fmt + "H", f.read(2))
    tags: dict[int, list[Any]] = {}
    for _ in range(count):
        raw = f.read(12)
        if len(raw) < 12:
            return None
        tag, typ, cnt = struct.unpack(fmt + "HHI", raw[:8])
        size = TYPE_SIZE.get(typ, 1) * cnt
        if size <= 4:
            data = raw[8:8 + size]
        else:
            (offset,) = struct.unpack(fmt + "I", raw[8:12])
            current = f.tell()
            f.seek(offset)
            data = f.read(size)
            f.seek(current)
        if typ == 3:
            vals = list(struct.unpack(fmt + f"{cnt}H", data))
        elif typ == 4:
            vals = list(struct.unpack(fmt + f"{cnt}I", data))
        elif typ == 5:
            vals = []
            for i in range(cnt):
                num, den = struct.unpack_from(fmt + "II", data, i * 8)
                vals.append(num / den if den else 0.0)
        elif typ == 12:
            vals = list(struct.unpack(fmt + f"{cnt}d", data))
        elif typ == 2:
            vals = [data.split(b"\x00", 1)[0].decode("ascii", "ignore")]
        else:
            vals = [data]
        tags[tag] = vals
    return tags


def read_geo_info(path: Path) -> dict[str, Any] | None:
    """读取尺寸与地理配准信息；不支持的格式返回 None。"""
    try:
        with path.open("rb") as f:
            tags = _parse_ifd(f)
    except OSError:
        return None
    if not tags:
        return None

    def first(tag: int) -> Any:
        return tags.get(tag, [None])[0]

    width, height = first(256), first(257)
    compression, planar = first(259), first(284)
    samples, bits = first(277), first(258)
    if not width or not height:
        return None
    if compression != 1 or planar != 1 or bits not in (8,):
        return None
    if samples not in (1, 3):
        return None

    scale = tags.get(33550)  # ModelPixelScale: sx, sy, sz
    tie = tags.get(33922)    # ModelTiepoint: i, j, k, x, y, z
    geokeys = tags.get(34735)  # GeoKeyDirectory
    epsg: int | None = None
    if geokeys and len(geokeys) >= 4 and geokeys[0] == 1:
        num_keys = geokeys[3]
        for k in range(num_keys):
            base = 4 + k * 4
            key_id, loc, cnt, value = geokeys[base:base + 4]
            if key_id == 2048 and loc == 0:  # GeographicTypeGeoKey
                epsg = value if value != 32767 else None
            elif key_id == 3072 and loc == 0:  # ProjectedCSTypeGeoKey
                epsg = value if value != 32767 else None
    bounds = None
    if scale and len(scale) >= 2 and tie and len(tie) >= 6:
        sx, sy = abs(scale[0]), abs(scale[1])
        x0, y0 = tie[3], tie[4]
        bounds = {
            "xmin": x0,
            "ymax": y0,
            "xmax": x0 + width * sx,
            "ymin": y0 - height * sy,
        }
    return {
        "width": width,
        "height": height,
        "samples": samples,
        "epsg": epsg,
        "bounds": bounds,
    }


def _row_content_span(line: bytes, samples: int, threshold: int = 14) -> tuple[int, int] | None:
    """找一行采样像素中首个/末个非近黑像素的列号；整行近黑返回 None。"""
    first = last = -1
    for col in range(len(line) // samples):
        base = col * samples
        if max(line[base:base + samples]) > threshold:
            if first < 0:
                first = col
            last = col
    return (first, last) if first >= 0 else None


def build_preview(path: Path, target_path: Path, long_side: int = 4096) -> dict[str, Any] | None:
    """按稀疏行采样生成预览 JPEG；返回与 read_geo_info 相同的结构（含预览尺寸），失败返回 None。

    只读取输出所需的行：对 1.4 GB 级未压缩影像通常只需读几百 MB 中的数十 MB。
    自动检测并裁掉无数据的黑边：先稀疏扫描确定有效内容的行列范围，
    仅对该范围生成预览，并把返回的 bounds 同步收缩到内容区。
    """
    info = read_geo_info(path)
    if not info:
        return None
    width, height, samples = info["width"], info["height"], info["samples"]
    try:
        with path.open("rb") as f:
            tags = _parse_ifd(f)
            if not tags:
                return None
            rows_per_strip = tags.get(278, [height])[0]
            strip_offsets = tags.get(273)
            if not strip_offsets:
                return None
            row_bytes = width * samples

            def read_line(sy: int) -> bytes | None:
                strip_idx = sy // rows_per_strip
                if strip_idx >= len(strip_offsets):
                    return None
                f.seek(strip_offsets[strip_idx] + (sy % rows_per_strip) * row_bytes)
                return f.read(row_bytes)

            # 第一遍：粗扫描内容范围（黑边检测）
            scan_steps = 64
            scan_step = max(1, height // scan_steps)
            col_min, col_max = width, -1
            row_min, row_max = height, -1
            for sy in range(0, height, scan_step):
                line = read_line(sy)
                if not line or len(line) < row_bytes:
                    continue
                span = _row_content_span(line, samples)
                if span:
                    col_min, col_max = min(col_min, span[0]), max(col_max, span[1])
                    row_min, row_max = min(row_min, sy), max(row_max, sy)
            if col_max < 0:
                col_min, col_max, row_min, row_max = 0, width - 1, 0, height - 1
            # 扩一个采样步长的余量，避免裁到内容
            row_min = max(0, row_min - scan_step)
            row_max = min(height - 1, row_max + scan_step)
            col_min = max(0, col_min - 2)
            col_max = min(width - 1, col_max + 2)

            # 第二遍：仅对内容范围生成预览
            src_w = col_max - col_min + 1
            src_h = row_max - row_min + 1
            out_w = min(long_side, src_w)
            out_h = max(1, round(src_h * out_w / src_w))
            step_x = src_w / out_w
            step_y = src_h / out_h
            canvas = bytearray(out_w * out_h * samples)
            src_y = float(row_min)
            for out_row in range(out_h):
                sy = min(height - 1, int(src_y))
                line = read_line(sy)
                if not line or len(line) < row_bytes:
                    break
                base = out_row * out_w * samples
                if samples == 3:
                    for out_col in range(out_w):
                        sx = col_min + int(out_col * step_x)
                        dst = base + out_col * 3
                        src = sx * 3
                        canvas[dst:dst + 3] = line[src:src + 3]
                else:
                    for out_col in range(out_w):
                        canvas[base + out_col] = line[col_min + int(out_col * step_x)]
                src_y += step_y
        # 无数据黑边自动消除：逐像素生成 Alpha（近黑→透明，带羽化过渡），输出 PNG
        alpha = bytearray(out_w * out_h)
        for i in range(out_w * out_h):
            if samples == 3:
                mx = max(canvas[i * 3], canvas[i * 3 + 1], canvas[i * 3 + 2])
            else:
                mx = canvas[i]
            alpha[i] = max(0, min(255, (mx - 10) * 30))
        rgba = Image.frombytes("RGBA", (out_w, out_h), bytes(canvas) + bytes(alpha))
        target_path.parent.mkdir(parents=True, exist_ok=True)
        rgba.save(target_path, "PNG", optimize=True)
    except (OSError, struct.error, ValueError):
        return None

    # bounds 收缩到裁剪后的内容区
    if info.get("bounds"):
        sx, sy = None, None
        try:
            with path.open("rb") as f:
                tags = _parse_ifd(f)
                scale = (tags or {}).get(33550)
                if scale and len(scale) >= 2:
                    sx, sy = abs(scale[0]), abs(scale[1])
        except OSError:
            sx = None
        if sx is not None:
            b = info["bounds"]
            info["bounds"] = {
                "xmin": b["xmin"] + col_min * sx,
                "ymax": b["ymax"] - row_min * sy,
                "xmax": b["xmin"] + (col_max + 1) * sx,
                "ymin": b["ymax"] - (row_max + 1) * sy,
            }
    return {**info, "preview_width": out_w, "preview_height": out_h}
