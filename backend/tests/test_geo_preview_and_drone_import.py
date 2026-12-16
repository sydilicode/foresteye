"""大影像预览生成与无人机航次 Excel 导入的测试。"""

import io
import struct

from openpyxl import Workbook


def _rgb_tif(width: int = 64, height: int = 32) -> bytes:
    """构造最小可解析的 RGB 未压缩 GeoTIFF（WGS84，含定位信息）。"""
    pixels = bytes(b for y in range(height) for x in range(width) for b in (x * 4 % 256, y * 8 % 256, 128))
    pixel_scale = struct.pack("<3d", 0.001, 0.001, 0.0)
    tie_point = struct.pack("<6d", 0.0, 0.0, 0.0, 108.7, 34.0, 0.0)
    geo_keys = struct.pack(
        "<16h", 1, 1, 0, 3, 1024, 0, 1, 2, 1025, 0, 1, 1, 2048, 0, 1, 4326
    )
    short, double, long_t = 3, 12, 4
    ifd_offset = 8
    n_entries = 13
    values_offset = ifd_offset + 2 + n_entries * 12 + 4
    offsets, pos = {}, values_offset
    for tag, blob in ((33550, pixel_scale), (33922, tie_point), (34735, geo_keys)):
        offsets[tag] = pos
        pos += len(blob)
    strip_offset = pos

    def sv(v):
        return struct.pack("<H", v) + b"\x00\x00"

    entries = {
        256: (short, 1, sv(width)),
        257: (short, 1, sv(height)),
        258: (short, 1, sv(8)),
        259: (short, 1, sv(1)),
        262: (short, 1, sv(2)),
        273: (long_t, 1, struct.pack("<I", strip_offset)),
        277: (short, 1, sv(3)),
        278: (short, 1, sv(height)),
        279: (long_t, 1, struct.pack("<I", len(pixels))),
        284: (short, 1, sv(1)),
        33550: (double, 3, struct.pack("<I", offsets[33550])),
        33922: (double, 6, struct.pack("<I", offsets[33922])),
        34735: (short, 16, struct.pack("<I", offsets[34735])),
    }
    ifd = struct.pack("<H", len(entries))
    for tag in sorted(entries):
        typ, count, value = entries[tag]
        ifd += struct.pack("<HHI", tag, typ, count) + value
    ifd += struct.pack("<I", 0)
    blob = b"II*\x00" + struct.pack("<I", ifd_offset) + ifd
    for tag in (33550, 33922, 34735):
        blob += {33550: pixel_scale, 33922: tie_point, 34735: geo_keys}[tag]
    return blob + pixels


def _dataset_xlsx() -> bytes:
    """模拟《无人机数据集统计》的结构：按年分表 + 相同列名。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "2025年"
    ws.append(["飞行日期（年/月/日）", "样地位置（省市区/县）", "PC DJI TERRA项目名称", "遥控器航线名称", "样地测区面积(m²)", "样地类别", "天气", "样地名称", "三维倾斜分辨率", "正射分辨率（cm/pixel）", "飞行高度", "航向重叠率", "旁向重叠率", "是否含有多光谱", "飞行人员", "备注"])
    ws.append([45914, "示例省云岭市青岚县", "914 示例航线A 多光谱", "示例航线A", 29310.5, "草方格", "晴", "示例样地A", 1.3, 1.26, "21m", 70, 70, "是", "演示调查员甲、演示调查员乙", "测试航次一"])
    ws.append([45915, "示例省云岭市青岚县", "915 打坑2", "打坑2", 140000, "沙漠", "", "打坑2", "", 1.5, "30m", "", "", "无", "演示调查员乙", ""])
    ws.append(["", "", "", "", "", "", "", "", "", "", "", "", "", "", "", ""])  # 空行跳过
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_large_tif_gets_server_preview(client, auth_headers, seeded, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "geo_preview_threshold_mb", 0)
    response = client.post(
        "/api/geo-files",
        data={"project_id": seeded["project"].id, "note": "大影像预览"},
        files={"file": ("ortho.tif", _rgb_tif(), "image/tiff")},
        headers=auth_headers,
    )
    assert response.status_code == 201
    geo = response.json()["data"]
    assert geo["preview_ready"] is True
    assert geo["image_width"] == 64
    assert geo["image_height"] == 32
    assert geo["preview_epsg"] == 4326
    bounds = geo["preview_bounds"]
    assert abs(bounds["xmin"] - 108.7) < 1e-6
    assert abs(bounds["ymax"] - 34.0) < 1e-6

    preview = client.get(f"/api/geo-files/{geo['id']}/preview", headers=auth_headers)
    assert preview.status_code == 200
    assert preview.content.startswith(b"\x89PNG")


def test_small_tif_skips_preview_and_still_parses(client, auth_headers, seeded):
    response = client.post(
        "/api/geo-files",
        data={"project_id": seeded["project"].id},
        files={"file": ("small.tif", _rgb_tif(), "image/tiff")},
        headers=auth_headers,
    )
    assert response.status_code == 201
    geo = response.json()["data"]
    assert geo["preview_ready"] is False
    download = client.get(f"/api/geo-files/{geo['id']}/download", headers=auth_headers)
    assert download.status_code == 200
    assert download.content.startswith(b"II*\x00")


def test_drone_flight_excel_import(client, auth_headers, seeded):
    project_id = seeded["project"].id
    response = client.post(
        "/api/drone-flights/import",
        data={"project_id": project_id},
        files={"file": ("无人机数据集统计.xlsx", _dataset_xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers,
    )
    assert response.status_code == 200
    result = response.json()["data"]
    assert result["created"] == 2
    assert result["skipped"] == 0

    listing = client.get(f"/api/drone-flights?project_id={project_id}", headers=auth_headers).json()["data"]
    codes = {item["flight_code"] for item in listing}
    assert "示例航线A-20250914" in codes
    flight = next(item for item in listing if item["flight_code"] == "示例航线A-20250914")
    assert flight["flight_date"] == "2025-09-14"
    assert flight["sensor_type"] == "多光谱"
    assert flight["altitude_m"] == 21.0
    assert flight["gsd_cm"] == 1.26
    assert abs(flight["area_ha"] - 2.93105) < 1e-4
    assert flight["pilot"] == "演示调查员甲、演示调查员乙"
    assert "草方格" in flight["remarks"]

    # 再次导入：全部按“已存在同编码”跳过
    again = client.post(
        "/api/drone-flights/import",
        data={"project_id": project_id},
        files={"file": ("无人机数据集统计.xlsx", _dataset_xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers,
    )
    assert again.json()["data"]["created"] == 0
    assert again.json()["data"]["skipped"] == 2


def test_drone_flight_import_requires_project(client, auth_headers):
    response = client.post(
        "/api/drone-flights/import",
        data={"project_id": "00000000-0000-0000-0000-000000000000"},
        files={"file": ("无人机数据集统计.xlsx", _dataset_xlsx(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers,
    )
    assert response.status_code == 404
