"""Windows AutoCAD COM API adapter using pywin32."""

from __future__ import annotations

from typing import Any

from .base import (
    ActionResult,
    BlockCount,
    CadAdapter,
    DrawingState,
    LayerInfo,
    LengthSummary,
    Point2D,
    QaIssuesSummary,
)


def _to_variant_3d(pt: Point2D) -> Any:
    import pythoncom  # type: ignore[import-untyped]
    import win32com.client  # type: ignore[import-untyped]

    return win32com.client.VARIANT(
        pythoncom.VT_ARRAY | pythoncom.VT_R8, (float(pt[0]), float(pt[1]), 0.0)
    )


def _to_variant_2d_flat(points: list[Point2D]) -> Any:
    import pythoncom  # type: ignore[import-untyped]
    import win32com.client  # type: ignore[import-untyped]

    flat: list[float] = []
    for x, y in points:
        flat.extend([float(x), float(y)])
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, flat)


class Win32ComCadAdapter(CadAdapter):
    """Connects directly to a running AutoCAD instance on Windows via COM."""

    def __init__(self) -> None:
        self._acad: Any = None

    def connect(self) -> ActionResult:
        try:
            import win32com.client  # type: ignore[import-untyped]

            self._acad = win32com.client.GetActiveObject("AutoCAD.Application")
            doc = self._acad.ActiveDocument
            return ActionResult(
                ok=True,
                message=f"Đã kết nối AutoCAD: {doc.Name}",
                data={"drawing_name": doc.Name},
            )
        except Exception as exc:  # noqa: BLE001
            self._acad = None
            return ActionResult(
                ok=False,
                message=(
                    "Không kết nối được AutoCAD đang chạy. Hãy đảm bảo AutoCAD đã mở "
                    f"một bản vẽ trên Windows. Chi tiết: {exc}"
                ),
            )

    def disconnect(self) -> ActionResult:
        self._acad = None
        return ActionResult(ok=True, message="Đã ngắt kết nối khỏi AutoCAD.")

    def _doc(self) -> Any:
        if self._acad is None:
            raise RuntimeError("Chưa kết nối AutoCAD.")
        return self._acad.ActiveDocument

    def is_connected(self) -> bool:
        try:
            return self._acad is not None and self._acad.ActiveDocument is not None
        except Exception:  # noqa: BLE001
            return False

    def get_drawing_state(self) -> DrawingState:
        if not self.is_connected():
            return DrawingState(connected=False)
        doc = self._doc()
        layers = [
            LayerInfo(
                name=layer.Name,
                color_index=int(layer.Color),
                is_on=bool(layer.LayerOn),
                is_frozen=bool(layer.Freeze),
            )
            for layer in doc.Layers
        ]
        blocks = sorted({blk.Name for blk in doc.Blocks if not blk.Name.startswith("*")})
        selection_count = 0
        try:
            selection_count = int(doc.PickfirstSelectionSet.Count)
        except Exception:  # noqa: BLE001
            selection_count = 0
        return DrawingState(
            connected=True,
            drawing_name=str(doc.Name),
            active_layer=str(doc.ActiveLayer.Name),
            layers=layers,
            block_names=blocks,
            modelspace_count=int(doc.ModelSpace.Count),
            selection_count=selection_count,
        )

    def ensure_layer(
        self, name: str, color_index: int = 7, set_active: bool = True
    ) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        doc = self._doc()
        layer = doc.Layers.Add(name)
        layer.Color = int(color_index)
        if set_active:
            doc.ActiveLayer = layer
        return ActionResult(
            ok=True,
            message=f"Đã thiết lập layer '{name}' (màu {color_index}).",
            data={"layer": name, "active": set_active},
        )

    def set_selection_layer(self, layer_name: str) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        doc = self._doc()
        doc.Layers.Add(layer_name)
        ss = doc.PickfirstSelectionSet
        changed = 0
        for ent in ss:
            ent.Layer = layer_name
            changed += 1
        return ActionResult(
            ok=True,
            message=f"Đã chuyển {changed} đối tượng đang chọn sang layer '{layer_name}'.",
            data={"changed_count": changed},
        )

    def add_line(
        self, start: Point2D, end: Point2D, layer: str | None = None
    ) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        doc = self._doc()
        ent = doc.ModelSpace.AddLine(_to_variant_3d(start), _to_variant_3d(end))
        if layer:
            doc.Layers.Add(layer)
            ent.Layer = layer
        return ActionResult(ok=True, message=f"Đã vẽ Line {start} -> {end}.")

    def add_polyline(
        self,
        points: list[Point2D],
        closed: bool = False,
        layer: str | None = None,
        constant_width: float | None = None,
        linetype: str | None = None,
    ) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        if len(points) < 2:
            return ActionResult(ok=False, message="Polyline cần ít nhất 2 điểm.")
        doc = self._doc()
        ent = doc.ModelSpace.AddLightWeightPolyline(_to_variant_2d_flat(points))
        ent.Closed = bool(closed)
        if layer:
            doc.Layers.Add(layer)
            ent.Layer = layer
        if constant_width is not None:
            try:
                ent.ConstantWidth = float(constant_width)
            except Exception:  # noqa: BLE001
                pass
        if linetype:
            try:
                try:
                    doc.Linetypes.Item(linetype)
                except Exception:  # noqa: BLE001
                    doc.Linetypes.Load(linetype, "acad.lin")
                ent.Linetype = linetype
            except Exception:  # noqa: BLE001
                pass
        return ActionResult(
            ok=True,
            message=f"Đã vẽ Polyline ({len(points)} đỉnh, closed={closed}).",
        )

    def add_rectangle(
        self, corner1: Point2D, width: float, height: float, layer: str | None = None
    ) -> ActionResult:
        x, y = corner1
        pts = [(x, y), (x + width, y), (x + width, y + height), (x, y + height)]
        return self.add_polyline(pts, closed=True, layer=layer)

    def add_circle(
        self, center: Point2D, radius: float, layer: str | None = None
    ) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        doc = self._doc()
        ent = doc.ModelSpace.AddCircle(_to_variant_3d(center), float(radius))
        if layer:
            doc.Layers.Add(layer)
            ent.Layer = layer
        return ActionResult(ok=True, message=f"Đã vẽ Circle tâm {center}, R={radius}.")

    def add_text(
        self,
        text: str,
        position: Point2D,
        height: float = 150.0,
        layer: str | None = None,
    ) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        doc = self._doc()
        ent = doc.ModelSpace.AddText(text, _to_variant_3d(position), float(height))
        if layer:
            doc.Layers.Add(layer)
            ent.Layer = layer
        return ActionResult(ok=True, message=f"Đã thêm Text '{text}'.")

    def add_dim_aligned(
        self,
        p1: Point2D,
        p2: Point2D,
        text_position: Point2D,
        layer: str | None = None,
    ) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        doc = self._doc()
        ent = doc.ModelSpace.AddDimAligned(
            _to_variant_3d(p1), _to_variant_3d(p2), _to_variant_3d(text_position)
        )
        if layer:
            doc.Layers.Add(layer)
            ent.Layer = layer
        return ActionResult(ok=True, message=f"Đã ghi DimAligned {p1} -> {p2}.")

    @staticmethod
    def _select_by_dxf_type(doc: Any, dxf_type: str) -> list[Any]:
        import pythoncom  # type: ignore[import-untyped]
        import win32com.client  # type: ignore[import-untyped]

        ss_name = "GAUMINE_TEMP_SS"
        try:
            doc.SelectionSets.Item(ss_name).Delete()
        except Exception:  # noqa: BLE001
            pass

        ss = doc.SelectionSets.Add(ss_name)
        try:
            filter_type = win32com.client.VARIANT(
                pythoncom.VT_ARRAY | pythoncom.VT_I2, [0]
            )
            filter_data = win32com.client.VARIANT(
                pythoncom.VT_ARRAY | pythoncom.VT_VARIANT, [dxf_type]
            )
            # 5 = acSelectionSetAll (runs natively in AutoCAD C++ engine)
            ss.Select(5, None, None, filter_type, filter_data)
            return list(ss)
        finally:
            try:
                ss.Delete()
            except Exception:  # noqa: BLE001
                pass

    def count_blocks(self, block_name_filter: str | None = None) -> list[BlockCount]:
        if not self.is_connected():
            return []
        doc = self._doc()
        counts: dict[str, int] = {}
        needle = block_name_filter.lower() if block_name_filter else None

        entities: list[Any] = []
        try:
            ss = doc.PickfirstSelectionSet
            if int(ss.Count) > 0:
                entities = [
                    ent
                    for ent in ss
                    if getattr(ent, "ObjectName", "") == "AcDbBlockReference"
                ]
        except Exception:  # noqa: BLE001
            entities = []

        if not entities:
            try:
                entities = self._select_by_dxf_type(doc, "INSERT")
            except Exception:  # noqa: BLE001
                entities = [
                    ent
                    for ent in doc.ModelSpace
                    if getattr(ent, "ObjectName", "") == "AcDbBlockReference"
                ]

        for ent in entities:
            try:
                name = str(getattr(ent, "EffectiveName", ent.Name))
            except Exception:  # noqa: BLE001
                continue
            if name.startswith("*"):
                continue
            if needle and needle not in name.lower():
                continue
            counts[name] = counts.get(name, 0) + 1
        return sorted(
            (BlockCount(name=k, count=v) for k, v in counts.items()),
            key=lambda b: (-b.count, b.name),
        )

    def sum_lengths_by_layer(
        self, layer_filter: str | None = None
    ) -> list[LengthSummary]:
        if not self.is_connected():
            return []
        doc = self._doc()
        grouped: dict[str, tuple[int, float]] = {}
        needle = layer_filter.lower() if layer_filter else None

        entities: list[Any] = []
        try:
            ss = doc.PickfirstSelectionSet
            if int(ss.Count) > 0:
                entities = [
                    ent
                    for ent in ss
                    if getattr(ent, "ObjectName", "")
                    in ("AcDbLine", "AcDbPolyline", "AcDb2dPolyline")
                ]
        except Exception:  # noqa: BLE001
            entities = []

        if not entities:
            try:
                entities = self._select_by_dxf_type(doc, "LINE,LWPOLYLINE,POLYLINE")
            except Exception:  # noqa: BLE001
                entities = [
                    ent
                    for ent in doc.ModelSpace
                    if getattr(ent, "ObjectName", "")
                    in ("AcDbLine", "AcDbPolyline", "AcDb2dPolyline")
                ]

        for ent in entities:
            try:
                layer = str(ent.Layer)
                if needle and needle not in layer.lower():
                    continue
                length = float(getattr(ent, "Length", 0.0))
            except Exception:  # noqa: BLE001
                continue
            cnt, total = grouped.get(layer, (0, 0.0))
            grouped[layer] = (cnt + 1, total + length)
        return sorted(
            (
                LengthSummary(
                    layer=layer, entity_count=cnt, total_length=round(total, 2)
                )
                for layer, (cnt, total) in grouped.items()
            ),
            key=lambda s: (-s.total_length, s.layer),
        )

    def send_command(self, command: str) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        doc = self._doc()
        cmd = command if command.endswith("\n") else f"{command}\n"
        doc.SendCommand(cmd)
        return ActionResult(ok=True, message=f"Đã gửi lệnh: {command.strip()}")

    def begin_undo_group(self, label: str = "AI_GAUMINE") -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        doc = self._doc()
        self._with_com_retry(lambda: doc.StartUndoMark())
        return ActionResult(ok=True, message=f"Đã mở Undo Group '{label}' (COM).")

    def end_undo_group(self) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        doc = self._doc()
        self._with_com_retry(lambda: doc.EndUndoMark())
        return ActionResult(ok=True, message="Đã đóng Undo Group (COM).")

    def pick_point(
        self, prompt: str, base_point: Point2D | None = None
    ) -> Point2D | None:
        if not self.is_connected():
            return None
        doc = self._doc()
        try:
            import ctypes

            hwnd = int(self._acad.HWND)
            ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        except Exception:  # noqa: BLE001
            pass

        import time

        for attempt in range(2):
            try:
                if base_point is not None:
                    pt = doc.Utility.GetPoint(
                        _to_variant_3d(base_point), f"\n{prompt}: "
                    )
                else:
                    pt = doc.Utility.GetPoint(Prompt=f"\n{prompt}: ")
                return (float(pt[0]), float(pt[1]))
            except Exception:  # noqa: BLE001
                if attempt == 0:
                    time.sleep(0.25)
        return None

    def pick_polyline_points(
        self, prompt: str, start_point: Point2D
    ) -> list[Point2D]:
        pts: list[Point2D] = [start_point]
        while True:
            nxt = self.pick_point(
                f"{prompt} (Click diem tiep theo, Enter/Esc de xong)",
                base_point=pts[-1],
            )
            if nxt is None:
                break
            pts.append(nxt)
        return pts

    def insert_named_box_block(
        self,
        block_name: str,
        position: Point2D,
        width: float,
        height: float,
        layer: str | None = None,
    ) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        doc = self._doc()
        clean_name = "".join(
            ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in block_name.strip()
        )
        if not clean_name:
            return ActionResult(ok=False, message="Tên Block không hợp lệ.")

        try:
            doc.Blocks.Item(clean_name)
        except Exception:  # noqa: BLE001
            blk = doc.Blocks.Add(_to_variant_3d((0.0, 0.0)), clean_name)
            hw, hh = width / 2.0, height / 2.0
            pts = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
            poly = blk.AddLightWeightPolyline(_to_variant_2d_flat(pts))
            poly.Closed = True
            # Add diagonal orientation tick so unit direction is visible
            blk.AddLine(_to_variant_3d((-hw, 0.0)), _to_variant_3d((hw, 0.0)))

        ref = doc.ModelSpace.InsertBlock(
            _to_variant_3d(position), clean_name, 1.0, 1.0, 1.0, 0.0
        )
        if layer:
            doc.Layers.Add(layer)
            ref.Layer = layer
        return ActionResult(
            ok=True,
            message=f"Đã chèn Block '{clean_name}' tại {position}.",
            data={"block_name": clean_name},
        )

    def insert_hvac_block(
        self,
        block_name: str,
        position: Point2D,
        width: float,
        height: float,
        kind: str = "indoor",
        rotation_deg: float = 0.0,
        layer: str | None = None,
    ) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        import math

        doc = self._doc()
        clean_name = "".join(
            ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in block_name.strip()
        )
        if not clean_name:
            return ActionResult(ok=False, message="Tên Block không hợp lệ.")

        try:
            doc.Blocks.Item(clean_name)
        except Exception:  # noqa: BLE001
            blk = doc.Blocks.Add(_to_variant_3d((0.0, 0.0)), clean_name)
            hw, hh = width / 2.0, height / 2.0
            pts = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
            poly = blk.AddLightWeightPolyline(_to_variant_2d_flat(pts))
            poly.Closed = True

            if kind == "outdoor":
                # Vỏ cục nóng bo góc màu xanh lá (ACI 3) theo mẫu chuẩn bản vẽ người dùng
                r_c = min(hw, hh) * 0.14
                shell = [
                    (-hw + r_c, -hh),
                    (hw - r_c, -hh),
                    (hw, -hh + r_c),
                    (hw, hh - r_c),
                    (hw - r_c, hh),
                    (-hw + r_c, hh),
                    (-hw, hh - r_c),
                    (-hw, -hh + r_c),
                ]
                poly.Delete()
                shell_poly = blk.AddLightWeightPolyline(_to_variant_2d_flat(shell))
                shell_poly.Closed = True
                shell_poly.Color = 3  # Green

                # Vách ngăn khoang máy nén màu đỏ (ACI 1)
                div_x = -hw * 0.42
                div_pts = [
                    (div_x - 20.0, -hh),
                    (div_x, -hh + hh * 0.25),
                    (div_x, hh),
                ]
                div_poly = blk.AddLightWeightPolyline(_to_variant_2d_flat(div_pts))
                div_poly.Color = 1  # Red

                # 4 chân đế bulong (2 trên, 2 dưới)
                foot_w, foot_h = 34.0, 22.0
                for fx in (-hw * 0.68, hw * 0.68):
                    for fy, sign in ((hh, 1.0), (-hh, -1.0)):
                        fy2 = fy + sign * foot_h
                        fpts = [
                            (fx - foot_w / 2.0, min(fy, fy2)),
                            (fx + foot_w / 2.0, min(fy, fy2)),
                            (fx + foot_w / 2.0, max(fy, fy2)),
                            (fx - foot_w / 2.0, max(fy, fy2)),
                        ]
                        fp = blk.AddLightWeightPolyline(_to_variant_2d_flat(fpts))
                        fp.Closed = True
                        fp.Color = 7
                        blk.AddCircle(_to_variant_3d((fx, (fy + fy2) / 2.0)), 6.0).Color = 7

                # Khoang trái: máy nén tròn + tâm chữ thập + 3 tai bắt bulong
                cx_c, cy_c = -hw * 0.70, hh * 0.08
                r_comp = min(hw * 0.21, hh * 0.42)
                blk.AddCircle(_to_variant_3d((cx_c, cy_c)), r_comp).Color = 7
                blk.AddLine(
                    _to_variant_3d((cx_c - r_comp * 1.15, cy_c)),
                    _to_variant_3d((cx_c + r_comp * 1.15, cy_c)),
                ).Color = 7
                blk.AddLine(
                    _to_variant_3d((cx_c, cy_c - r_comp * 1.15)),
                    _to_variant_3d((cx_c, cy_c + r_comp * 1.15)),
                ).Color = 7
                for ang in (30.0, 150.0, 270.0):
                    rad = math.radians(ang)
                    tx = cx_c + math.cos(rad) * r_comp * 1.18
                    ty = cy_c + math.sin(rad) * r_comp * 1.18
                    blk.AddCircle(_to_variant_3d((tx, ty)), r_comp * 0.14).Color = 7

                # Khoang phải: mô-tơ + 2 cánh quạt đối xứng
                mx, my = hw * 0.28, -hh * 0.18
                mw, mh = hw * 0.26, hh * 0.42
                motor = [
                    (mx - mw / 2.0, my - mh / 2.0),
                    (mx + mw / 2.0, my - mh / 2.0),
                    (mx + mw / 2.0, my + mh / 2.0),
                    (mx - mw / 2.0, my + mh / 2.0),
                ]
                mp = blk.AddLightWeightPolyline(_to_variant_2d_flat(motor))
                mp.Closed = True
                mp.Color = 7
                shaft_y = my + mh / 2.0 + hh * 0.28
                blk.AddLine(_to_variant_3d((mx, my + mh / 2.0)), _to_variant_3d((mx, shaft_y))).Color = 7
                for side in (-1.0, 1.0):
                    bpts = [
                        (mx + side * 12.0, shaft_y - 12.0),
                        (mx + side * hw * 0.56, shaft_y - 22.0),
                        (mx + side * hw * 0.56, shaft_y + 22.0),
                        (mx + side * 12.0, shaft_y + 12.0),
                    ]
                    bp = blk.AddLightWeightPolyline(_to_variant_2d_flat(bpts))
                    bp.Closed = True
                    bp.Color = 7

                # Cửa lưới mặt sau / trên
                grille_pts = [
                    (-hw * 0.26, hh),
                    (-hw * 0.18, hh + 24.0),
                    (hw * 0.72, hh + 24.0),
                    (hw * 0.80, hh),
                ]
                blk.AddLightWeightPolyline(_to_variant_2d_flat(grille_pts)).Color = 7

                # Nhãn công suất gọn bên trong
                blk.AddText("DN", _to_variant_3d((div_x + 24.0, -hh + 28.0)), 48.0).Color = 7
            elif kind == "cassette":
                # Âm trần cassette 4 hướng thổi: mặt nạ vuông kép + lưới hồi trung tâm + 4 mũi tên thổi gió
                inner_r = min(hw, hh) * 0.62
                inner_pts = [(-inner_r, -inner_r), (inner_r, -inner_r), (inner_r, inner_r), (-inner_r, inner_r)]
                ip = blk.AddLightWeightPolyline(_to_variant_2d_flat(inner_pts))
                ip.Closed = True
                blk.AddLine(_to_variant_3d((-hw, -hh)), _to_variant_3d((-inner_r, -inner_r)))
                blk.AddLine(_to_variant_3d((hw, -hh)), _to_variant_3d((inner_r, -inner_r)))
                blk.AddLine(_to_variant_3d((hw, hh)), _to_variant_3d((inner_r, inner_r)))
                blk.AddLine(_to_variant_3d((-hw, hh)), _to_variant_3d((-inner_r, inner_r)))
                # 4 mũi tên hướng thổi ra 4 phía
                for dx, dy in ((0.0, -1.0), (0.0, 1.0), (-1.0, 0.0), (1.0, 0.0)):
                    sx, sy = dx * (hw + 20.0), dy * (hh + 20.0)
                    tx, ty = dx * (hw + 140.0), dy * (hh + 140.0)
                    px, py = -dy * 38.0, dx * 38.0
                    blk.AddLine(_to_variant_3d((sx, sy)), _to_variant_3d((tx, ty)))
                    blk.AddLine(_to_variant_3d((tx - dx * 52.0 + px, ty - dy * 52.0 + py)), _to_variant_3d((tx, ty)))
                    blk.AddLine(_to_variant_3d((tx - dx * 52.0 - px, ty - dy * 52.0 - py)), _to_variant_3d((tx, ty)))
                blk.AddText("CS", _to_variant_3d((-62.0, -28.0)), 62.0)
            elif kind == "ducted":
                # Dàn lạnh âm trần nối ống gió: thân hộp chữ X + 2 cổ ống gió cấp (-Y) + hồi (+Y)
                blk.AddLine(_to_variant_3d((-hw, -hh)), _to_variant_3d((hw, hh)))
                blk.AddLine(_to_variant_3d((-hw, hh)), _to_variant_3d((hw, -hh)))
                # Cổ nối ống gió cấp (-Y) & hồi (+Y)
                for y_base, y_out in ((-hh, -hh - 140.0), (hh, hh + 120.0)):
                    duct_pts = [
                        (-hw * 0.72, y_base),
                        (hw * 0.72, y_base),
                        (hw * 0.72, y_out),
                        (-hw * 0.72, y_out),
                    ]
                    dp = blk.AddLightWeightPolyline(_to_variant_2d_flat(duct_pts))
                    dp.Closed = True
                # Mũi tên cấp gió (-Y)
                blk.AddLine(_to_variant_3d((0.0, -hh - 140.0)), _to_variant_3d((0.0, -hh - 260.0)))
                blk.AddLine(_to_variant_3d((-40.0, -hh - 205.0)), _to_variant_3d((0.0, -hh - 260.0)))
                blk.AddLine(_to_variant_3d((40.0, -hh - 205.0)), _to_variant_3d((0.0, -hh - 260.0)))
                blk.AddText("OG", _to_variant_3d((-56.0, -28.0)), 58.0)
            else:
                # Dàn lạnh chi tiết: mặt nạ trước, lưới hồi gió trên, đèn báo, đầu chờ ống & 3 mũi tên thổi (-Y)
                panel = [
                    (-hw * 0.94, -hh * 0.82),
                    (hw * 0.94, -hh * 0.82),
                    (hw * 0.94, hh * 0.78),
                    (-hw * 0.94, hh * 0.78),
                ]
                pp = blk.AddLightWeightPolyline(_to_variant_2d_flat(panel))
                pp.Closed = True
                # Lưới hồi gió & khe thổi đảo gió
                blk.AddLine(_to_variant_3d((-hw * 0.88, hh * 0.46)), _to_variant_3d((hw * 0.88, hh * 0.46)))
                blk.AddLine(_to_variant_3d((-hw * 0.88, hh * 0.24)), _to_variant_3d((hw * 0.88, hh * 0.24)))
                blk.AddLine(_to_variant_3d((-hw * 0.86, -hh * 0.42)), _to_variant_3d((hw * 0.86, -hh * 0.42)))
                blk.AddLine(_to_variant_3d((-hw * 0.86, -hh * 0.62)), _to_variant_3d((hw * 0.86, -hh * 0.62)))
                # Đèn hiển thị góc phải & 2 đầu chờ ống góc sau trái
                blk.AddCircle(_to_variant_3d((hw * 0.76, -hh * 0.15)), 18.0)
                blk.AddCircle(_to_variant_3d((-hw * 0.82, hh * 0.62)), 14.0)
                blk.AddCircle(_to_variant_3d((-hw * 0.72, hh * 0.62)), 14.0)
                # 3 mũi tên hướng gió thổi ra phòng (-Y)
                for ax in (-hw * 0.55, 0.0, hw * 0.55):
                    blk.AddLine(_to_variant_3d((ax, -hh * 0.65)), _to_variant_3d((ax, -hh - 150.0)))
                    blk.AddLine(_to_variant_3d((ax - 36.0, -hh - 92.0)), _to_variant_3d((ax, -hh - 150.0)))
                    blk.AddLine(_to_variant_3d((ax + 36.0, -hh - 92.0)), _to_variant_3d((ax, -hh - 150.0)))
                blk.AddText("DL", _to_variant_3d((-hw * 0.12, -hh * 0.20)), 55.0)

        rot_rad = math.radians(rotation_deg)
        ref = doc.ModelSpace.InsertBlock(
            _to_variant_3d(position), clean_name, 1.0, 1.0, 1.0, rot_rad
        )
        if layer:
            doc.Layers.Add(layer)
            ref.Layer = layer
        return ActionResult(
            ok=True,
            message=f"Đã chèn Block '{clean_name}' tại {position} (xoay {rotation_deg}°).",
            data={"block_name": clean_name},
        )

    def list_open_documents(self) -> list[str]:
        if not self.is_connected():
            return []
        try:
            return [str(d.Name) for d in self._acad.Documents]
        except Exception:  # noqa: BLE001
            return []

    def activate_document(self, drawing_name: str) -> ActionResult:
        if not self.is_connected():
            return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
        try:
            for d in self._acad.Documents:
                if str(d.Name) == drawing_name:
                    d.Activate()
                    return ActionResult(
                        ok=True, message=f"Đã chuyển sang tab '{drawing_name}'."
                    )
            return ActionResult(
                ok=False, message=f"Không tìm thấy tab '{drawing_name}' đang mở."
            )
        except Exception as exc:  # noqa: BLE001
            return ActionResult(ok=False, message=f"Không chuyển được tab: {exc}")

    def inspect_qa_issues(self) -> QaIssuesSummary:
        """Read-only ModelSpace scan via COM for dim overrides, non-ByLayer, and duplicate blocks."""
        if not self.is_connected():
            return QaIssuesSummary()
        doc = self._doc()
        max_samples = 10
        dim_override_count = 0
        dim_override_samples: list[str] = []
        non_bylayer_count = 0
        non_bylayer_samples: list[str] = []
        block_locations: dict[tuple[str, float, float], int] = {}

        for ent in doc.ModelSpace:
            try:
                obj_name = str(getattr(ent, "ObjectName", ""))
                layer = str(getattr(ent, "Layer", ""))
            except Exception:  # noqa: BLE001
                continue

            if "Dimension" in obj_name:
                try:
                    override_text = str(getattr(ent, "TextOverride", "") or "").strip()
                    if override_text and override_text != "<>":
                        dim_override_count += 1
                        if len(dim_override_samples) < max_samples:
                            dim_override_samples.append(f"{layer}: '{override_text}'")
                except Exception:  # noqa: BLE001
                    pass

            try:
                color = int(getattr(ent, "Color", 256))
                if color != 256:  # 256 = acByLayer
                    non_bylayer_count += 1
                    if len(non_bylayer_samples) < max_samples:
                        non_bylayer_samples.append(f"{obj_name}@{layer} (ACI {color})")
            except Exception:  # noqa: BLE001
                pass

            if obj_name == "AcDbBlockReference":
                try:
                    name = str(getattr(ent, "EffectiveName", getattr(ent, "Name", "")))
                    if name and not name.startswith("*"):
                        pos = getattr(ent, "InsertionPoint", None)
                        if pos is not None:
                            key = (name, round(float(pos[0]), 1), round(float(pos[1]), 1))
                            block_locations[key] = block_locations.get(key, 0) + 1
                except Exception:  # noqa: BLE001
                    pass

        duplicate_block_count = 0
        duplicate_block_samples: list[str] = []
        for (name, rx, ry), cnt in sorted(block_locations.items()):
            if cnt > 1:
                duplicate_block_count += cnt - 1
                if len(duplicate_block_samples) < max_samples:
                    duplicate_block_samples.append(f"{name} @ ({rx:.1f}, {ry:.1f}) x{cnt}")

        return QaIssuesSummary(
            dim_override_count=dim_override_count,
            dim_override_samples=dim_override_samples,
            non_bylayer_count=non_bylayer_count,
            non_bylayer_samples=non_bylayer_samples,
            duplicate_block_count=duplicate_block_count,
            duplicate_block_samples=duplicate_block_samples,
        )
