"""Vision-assisted parser for hand-drawn site-survey floorplan sketches."""

from __future__ import annotations

import base64
import io
import json
import re
from pathlib import Path
from typing import Any

from PIL import Image

from .models import ATTACH_DIRS, PlotInfo, RoomMeasurement


def _pil_to_b64(im: Image.Image, max_width: int = 1600) -> str:
    rgb = im.convert("RGB")
    if rgb.width > max_width:
        scale = max_width / float(rgb.width)
        rgb = rgb.resize((max_width, max(1, int(rgb.height * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _pdf_first_page_to_b64(pdf_path: Path, max_width: int = 1600) -> tuple[str | None, list[str]]:
    """Best-effort render of PDF page 1 to base64 JPEG (PyMuPDF -> pypdfium2 -> pdftoppm/pypdf)."""
    errors: list[str] = []

    # 1. PyMuPDF (pymupdf or legacy fitz) — crispest cross-platform PDF renderer on Windows
    try:
        try:
            import pymupdf as fitz  # type: ignore[import-untyped]
        except ImportError:
            import fitz  # type: ignore[import-untyped]

        with fitz.open(str(pdf_path)) as doc:
            if len(doc) > 0:
                pix = doc[0].get_pixmap(dpi=150)
                mode = "RGBA" if pix.alpha else "RGB"
                im = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
                return _pil_to_b64(im, max_width=max_width), errors
            errors.append("pymupdf: PDF không có trang nào")
    except ImportError:
        errors.append("pymupdf: chưa cài")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"pymupdf: {exc}")

    # 2. pypdfium2 — lightweight pure-wheel PDF renderer
    try:
        import pypdfium2 as pdfium  # type: ignore[import-untyped]

        pdf = pdfium.PdfDocument(str(pdf_path))
        if len(pdf) > 0:
            im = pdf[0].render(scale=2.0).to_pil()
            return _pil_to_b64(im, max_width=max_width), errors
    except ImportError:
        errors.append("pypdfium2: chưa cài")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"pypdfium2: {exc}")

    # 3. Reuse existing repo helper (Poppler pdftoppm -> pypdf embedded images)
    try:
        import tempfile

        from app.screen_context.reference_store import extract_pdf_page_images

        with tempfile.TemporaryDirectory() as tmp:
            ok, imgs, msg = extract_pdf_page_images(pdf_path, Path(tmp), max_pages=1, dpi=150)
            if ok and imgs:
                with Image.open(imgs[0]) as im:
                    return _pil_to_b64(im, max_width=max_width), errors
            if msg:
                errors.append(f"fallback: {msg}")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"fallback: {exc}")

    return None, errors


def _pdf_extract_text(pdf_path: Path, max_pages: int = 2) -> str:
    """Extract embedded text from PDF pages when no image renderer is available."""
    try:
        from pypdf import PdfReader  # type: ignore[import-untyped]

        reader = PdfReader(str(pdf_path))
        chunks = [(page.extract_text() or "").strip() for page in reader.pages[:max_pages]]
        return "\n".join(c for c in chunks if c)
    except Exception:  # noqa: BLE001
        return ""


def load_document_for_vision(
    file_path: Path | str, max_width: int = 1600
) -> tuple[str | None, str]:
    """Load an image or PDF file for AI analysis.

    Returns ``(image_b64, extracted_text)``. PDFs try rendering page 1 first,
    and also extract embedded text if available.
    """
    import sys

    src = Path(file_path)
    if src.suffix.lower() == ".pdf":
        render_res = _pdf_first_page_to_b64(src, max_width=max_width)
        if isinstance(render_res, tuple):
            b64, errors = render_res
        else:
            b64, errors = render_res, []
        text = _pdf_extract_text(src)
        if b64 is None and not text:
            detail = "; ".join(errors) if errors else "thiếu thư viện PDF"
            raise ValueError(
                f"Không đọc được nội dung PDF '{src.name}' ({detail}).\n"
                f"Python đang chạy: {sys.executable}\n"
                "Hãy cài 'pymupdf' (pip install pymupdf) hoặc 'pypdf', "
                "hoặc xuất trang Sổ đỏ sang ảnh .jpg/.png rồi chọn lại."
            )
        return b64, text
    with Image.open(src) as im:
        return _pil_to_b64(im, max_width=max_width), ""


def encode_image_file_b64(image_path: Path | str, max_width: int = 1600) -> str:
    """Load, resize, and base64-encode a photo or PDF page 1 for Vision AI."""
    b64, _ = load_document_for_vision(image_path, max_width=max_width)
    if b64 is None:
        raise ValueError(
            f"File PDF '{Path(image_path).name}' chưa render được thành ảnh "
            "(thiếu pymupdf / pypdfium2 / pdftoppm). Hãy xuất sang .jpg/.png."
        )
    return b64


def build_sketch_prompt() -> str:
    """Build a crisp Vietnamese prompt to extract room measurements and (x, y) layout from a sketch or PDF."""
    return (
        "Hãy đọc kỹ ảnh / PDF mặt bằng hiện trạng này (KHÔNG chạy tool CAD, để actions=[]). "
        "Trích xuất danh sách từng phòng với kích thước (đổi sang đơn vị mm; nếu ghi 4.5m thì ghi 4500), "
        "VỊ TRÍ TỌA ĐỘ GÓC DƯỚI-TRÁI (x_mm, y_mm) của từng phòng tính từ gốc (0, 0) là góc dưới-trái mặt bằng tổng thể, "
        "chiều cao trần (mặc định 3000 nếu không ghi), độ dày tường (110 hoặc 220 mm), "
        "cạnh đặt cửa đi/cửa sổ (door_edge, window_edge: TOP / BOTTOM / LEFT / RIGHT), "
        "và ghi chú cửa đi, cửa sổ, cột, dầm, hộp kỹ thuật kèm kích thước nếu có (VD: 'cột 220x400', 'dầm 200x350', 'hkt 400x600').\n"
        "Trong trường 'reasoning', BẮT BUỘC trả về đúng 1 khối JSON:\n"
        "```json\n"
        "{\n"
        '  "rooms": [\n'
        '    {"name": "Phòng khách", "x_mm": 0, "y_mm": 0, "length_mm": 5000, "width_mm": 4000, "height_mm": 3000, "wall_mm": 110, "door_edge": "BOTTOM", "window_edge": "TOP", "note": "cửa đi chính, cửa sổ"},\n'
        '    {"name": "PN Master", "x_mm": 5110, "y_mm": 0, "length_mm": 4000, "width_mm": 3500, "height_mm": 3000, "wall_mm": 110, "door_edge": "LEFT", "window_edge": "TOP", "note": "cửa đi, hkt 400x600"}\n'
        "  ]\n"
        "}\n"
        "```"
    )


def _to_mm(val: Any, fallback: float) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return fallback
    if num <= 0:
        return fallback
    # Common hand-sketch shorthand: values < 50 are usually in meters (e.g., 4.5 -> 4500mm)
    if num < 50.0:
        return round(num * 1000.0, 1)
    return round(num, 1)


def parse_sketch_rooms(raw_text: str) -> list[RoomMeasurement]:
    """Extract RoomMeasurement list from Vision AI JSON output."""
    candidates: list[str] = [
        m.group(1) for m in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL)
    ]
    bare = re.search(r'\{\s*"rooms"\s*:\s*\[.*?\]\s*\}', raw_text, flags=re.DOTALL)
    if bare:
        candidates.append(bare.group(0))

    for raw in candidates:
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        raw_rooms = obj.get("rooms")
        if not isinstance(raw_rooms, list):
            continue
        rooms: list[RoomMeasurement] = []
        for idx, item in enumerate(raw_rooms, start=1):
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or f"Phòng {idx}").strip()
            length_mm = _to_mm(item.get("length_mm"), 4000.0)
            width_mm = _to_mm(item.get("width_mm"), 3500.0)
            height_mm = _to_mm(item.get("height_mm"), 3000.0)
            try:
                wall_mm = float(item.get("wall_mm", 110.0))
            except (TypeError, ValueError):
                wall_mm = 110.0
            if wall_mm <= 0:
                wall_mm = 110.0
            attach = str(item.get("attach_dir", "RIGHT")).strip().upper()
            if attach not in ATTACH_DIRS:
                attach = "RIGHT"
            door_edge = str(item.get("door_edge", "BOTTOM")).strip().upper()
            if door_edge not in ATTACH_DIRS:
                door_edge = "BOTTOM"
            window_edge = str(item.get("window_edge", "TOP")).strip().upper()
            if window_edge not in ATTACH_DIRS:
                window_edge = "TOP"
            raw_len = item.get("length_mm")
            raw_wid = item.get("width_mm")
            is_meters = False
            for rv in (raw_len, raw_wid):
                try:
                    fv = float(rv)  # type: ignore[arg-type]
                    if 0 < fv < 50.0:
                        is_meters = True
                        break
                except (TypeError, ValueError):
                    pass
            coord_scale = 1000.0 if is_meters else 1.0

            def _opt_coord(val: Any) -> float | None:
                if val is None or val == "":
                    return None
                try:
                    return round(float(val) * coord_scale, 1)
                except (TypeError, ValueError):
                    return None

            rooms.append(
                RoomMeasurement(
                    name=name,
                    length_mm=length_mm,
                    width_mm=width_mm,
                    height_mm=height_mm,
                    note=str(item.get("note", "")).strip(),
                    wall_mm=wall_mm,
                    attach_dir=attach,
                    door_edge=door_edge,
                    window_edge=window_edge,
                    anchor_room=str(item.get("anchor_room", "")).strip(),
                    x_mm=_opt_coord(item.get("x_mm")),
                    y_mm=_opt_coord(item.get("y_mm")),
                )
            )
        if rooms:
            return rooms
    return []


def build_land_title_prompt() -> str:
    """Build a crisp Vietnamese prompt to extract rectangular plot dimensions from a Sổ đỏ photo."""
    return (
        "Hãy đọc kỹ ảnh chụp SỔ ĐỎ / GIẤY CHỨNG NHẬN QSDĐ này (KHÔNG chạy tool CAD, để actions=[]). "
        "Trích xuất kích thước thửa đất (nếu ghi mét như 5.0m x 20.0m thì đổi sang mm hoặc giữ mét để app tự đổi), "
        "diện tích đất ghi trên sổ (area_m2), hướng/cạnh mặt tiền giáp đường (frontage_edge: BOTTOM / TOP / LEFT / RIGHT), "
        "và ghi chú quan trọng (hướng Bắc, ngõ/đường rộng mấy mét, số thửa/tờ bản đồ nếu thấy).\n"
        "Nếu không thấy đủ 2 cạnh nhưng biết diện tích, trả 0 cho cạnh thiếu để người dùng nhập lại.\n"
        "Trong trường 'reasoning', BẮT BUỘC trả về đúng 1 khối JSON:\n"
        "```json\n"
        "{\n"
        '  "plot": {\n'
        '    "length_mm": 20000,\n'
        '    "width_mm": 5000,\n'
        '    "target_build_m2": 0,\n'
        '    "floors": 1,\n'
        '    "front_setback_mm": 0,\n'
        '    "rear_setback_mm": 0,\n'
        '    "frontage_edge": "BOTTOM",\n'
        '    "note": "Thửa đất chữ nhật 100m2, mặt tiền giáp đường BT"\n'
        "  }\n"
        "}\n"
        "```"
    )


def parse_land_title(raw_text: str) -> PlotInfo | None:
    """Extract PlotInfo from Vision AI JSON output for a Vietnamese Sổ đỏ image."""
    candidates: list[str] = [
        m.group(1) for m in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, flags=re.DOTALL)
    ]
    bare = re.search(r'\{\s*"plot"\s*:\s*\{.*?\}\s*\}', raw_text, flags=re.DOTALL)
    if bare:
        candidates.append(bare.group(0))

    for raw in candidates:
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        item = obj.get("plot") if isinstance(obj.get("plot"), dict) else None
        if item is None:
            continue
        length_mm = _to_mm(item.get("length_mm"), 0.0) if item.get("length_mm") else 0.0
        width_mm = _to_mm(item.get("width_mm"), 0.0) if item.get("width_mm") else 0.0
        front_sb = _to_mm(item.get("front_setback_mm"), 0.0) if item.get("front_setback_mm") else 0.0
        rear_sb = _to_mm(item.get("rear_setback_mm"), 0.0) if item.get("rear_setback_mm") else 0.0
        try:
            target_build = max(0.0, float(item.get("target_build_m2", 0.0) or 0.0))
        except (TypeError, ValueError):
            target_build = 0.0
        try:
            floors = max(1, int(item.get("floors", 1) or 1))
        except (TypeError, ValueError):
            floors = 1
        edge = str(item.get("frontage_edge", "BOTTOM")).strip().upper()
        if edge not in ATTACH_DIRS:
            edge = "BOTTOM"
        note = str(item.get("note", "")).strip()
        if length_mm <= 0 and width_mm <= 0 and not note:
            continue
        return PlotInfo(
            length_mm=length_mm,
            width_mm=width_mm,
            target_build_m2=target_build,
            floors=floors,
            front_setback_mm=front_sb,
            rear_setback_mm=rear_sb,
            frontage_edge=edge,
            note=note,
        )
    return None


def build_program_layout_prompt(plot: PlotInfo, brief: str) -> str:
    """Build a crisp Vietnamese prompt asking AI to propose a non-overlapping (x_mm, y_mm) floorplan."""
    target_m2 = plot.target_build_m2 if plot.target_build_m2 > 0 else plot.max_build_m2
    note_part = f"\n- Ghi chú khu đất: {plot.note}" if plot.note else ""
    setback_part = ""
    if plot.front_setback_mm > 0 or plot.rear_setback_mm > 0:
        setback_part = (
            f"\n- Khoảng lùi bắt buộc (chỉ giới xây dựng): Lùi trước {plot.front_setback_mm:.0f} mm, "
            f"Lùi sau {plot.rear_setback_mm:.0f} mm tính từ cạnh mặt tiền {plot.frontage_edge}"
        )
    return (
        "Bạn là kiến trúc sư thiết kế nhà dân Việt Nam. Hãy đề xuất MẶT BẰNG CÔNG NĂNG SƠ BỘ "
        "dạng tọa độ (x_mm, y_mm) cho công trình XÂY MỚI (KHÔNG chạy tool CAD, để actions=[]).\n"
        f"- Khu đất chữ nhật: Dài {plot.length_mm:.0f} mm × Rộng {plot.width_mm:.0f} mm = {plot.area_m2:.1f} m²\n"
        f"- Diện tích xây dựng mục tiêu (tầng 1): ≈ {target_m2:.1f} m² "
        f"(tối đa QCVN 01:2021: {plot.max_build_m2:.1f} m² / {plot.max_coverage_pct:.0f}%)\n"
        f"- Số tầng: {max(1, plot.floors)} | Cạnh mặt tiền: {plot.frontage_edge}"
        f"{setback_part}{note_part}\n"
        f"- Yêu cầu công năng: {brief.strip()}\n\n"
        "QUY TẮC BẮT BUỘC:\n"
        "1. Mọi phòng nằm lọt trong khung đất (0 <= x_mm, x_mm + length_mm <= "
        f"{plot.length_mm:.0f}; 0 <= y_mm, y_mm + width_mm <= {plot.width_mm:.0f}).\n"
        "2. Tuyệt đối KHÔNG chồng lấn phòng (2 phòng liền kề cách nhau đúng độ dày tường 110 hoặc 220 mm).\n"
        "3. Bố trí hợp lý: Phòng khách gần mặt tiền, Bếp nối Khách, WC cạnh Bếp để chung hộp kỹ thuật (ghi 'hkt'), "
        "Phòng ngủ yên tĩnh có cửa sổ.\n"
        "Trong trường 'reasoning', BẮT BUỘC trả về đúng 1 khối JSON:\n"
        "```json\n"
        "{\n"
        '  "rooms": [\n'
        '    {"name": "Phòng khách", "x_mm": 220, "y_mm": 220, "length_mm": 4500, "width_mm": 4560, "height_mm": 3200, "wall_mm": 220, "door_edge": "LEFT", "window_edge": "LEFT", "note": "cửa đi chính, cửa sổ"},\n'
        '    {"name": "Bếp", "x_mm": 4940, "y_mm": 220, "length_mm": 3500, "width_mm": 4560, "height_mm": 3200, "wall_mm": 110, "door_edge": "LEFT", "window_edge": "TOP", "note": "cửa sổ"},\n'
        '    {"name": "Phòng ngủ", "x_mm": 8550, "y_mm": 220, "length_mm": 3600, "width_mm": 3200, "height_mm": 3200, "wall_mm": 110, "door_edge": "LEFT", "window_edge": "RIGHT", "note": "cửa đi, cửa sổ"},\n'
        '    {"name": "WC", "x_mm": 8550, "y_mm": 3530, "length_mm": 2000, "width_mm": 1250, "height_mm": 2800, "wall_mm": 110, "door_edge": "LEFT", "window_edge": "TOP", "note": "cửa đi, hkt 400x400"}\n'
        "  ]\n"
        "}\n"
        "```"
    )
