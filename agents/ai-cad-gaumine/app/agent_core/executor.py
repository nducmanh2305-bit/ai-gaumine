"""Plans and executes CAD actions safely against a CadAdapter."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.cad_bridge.base import ActionResult, CadAdapter
from app.config import AppConfig

from .llm_client import LLMClient
from .tools import MUTATING_BATCH_TOOLS


@dataclass
class PlannedAction:
    tool: str
    args: dict[str, Any]
    requires_confirmation: bool = False


@dataclass
class PlanResult:
    reasoning: str
    actions: list[PlannedAction] = field(default_factory=list)
    used_fallback: bool = False


class AgentExecutor:
    """Coordinates planning (LLM/fallback) and safe execution on CadAdapter."""

    def __init__(
        self,
        cad: CadAdapter,
        config: AppConfig,
        ipc_read_adapter: CadAdapter | None = None,
    ) -> None:
        self._cad = cad
        self._config = config
        self._ipc_read = ipc_read_adapter
        self._llm = LLMClient(config)

    def _read_with_ipc_fallback(self, fn: Any) -> tuple[Any, str]:
        """Try read-only L0 IPC first when available; fall back to default adapter."""
        ipc = self._ipc_read
        transient = False
        if ipc is None and type(self._cad).__name__ == "Win32ComCadAdapter":
            from app.cad_bridge.dotnet_ipc import try_connect_latest_ipc

            ipc = try_connect_latest_ipc()
            transient = ipc is not None
        if ipc is not None:
            try:
                return fn(ipc), "dotnet_ipc"
            except Exception:  # noqa: BLE001
                pass
            finally:
                if transient:
                    try:
                        ipc.disconnect()
                    except Exception:  # noqa: BLE001
                        pass
        return fn(self._cad), "com"

    def _write_with_ipc_fallback(self, fn: Any) -> ActionResult:
        """Try typed atomic IPC L1 write first when available; fall back to default adapter."""
        ipc = self._ipc_read
        transient = False
        if ipc is None and type(self._cad).__name__ == "Win32ComCadAdapter":
            from app.cad_bridge.dotnet_ipc import try_connect_latest_ipc

            ipc = try_connect_latest_ipc(allow_l1_write=True)
            transient = ipc is not None
        if ipc is not None and getattr(ipc, "bridge_level", "L0") == "L1":
            try:
                res: ActionResult = fn(ipc)
                if res.ok:
                    return res
            except Exception:  # noqa: BLE001
                pass
            finally:
                if transient:
                    try:
                        ipc.disconnect()
                    except Exception:  # noqa: BLE001
                        pass
        elif transient and ipc is not None:
            try:
                ipc.disconnect()
            except Exception:  # noqa: BLE001
                pass
        return fn(self._cad)



    def plan(
        self,
        user_prompt: str,
        screenshot_b64: str | None = None,
        drawing_state: Any | None = None,
    ) -> PlanResult:
        state = (
            drawing_state
            if drawing_state is not None
            else self._cad.get_drawing_state()
        )
        output = self._llm.plan(
            user_prompt=user_prompt,
            drawing_state=state,
            screenshot_b64=screenshot_b64,
        )
        planned = [
            PlannedAction(
                tool=str(item.get("tool", "")),
                args=dict(item.get("args", {})),
                requires_confirmation=str(item.get("tool", "")) in MUTATING_BATCH_TOOLS,
            )
            for item in output.actions
            if item.get("tool")
        ]
        return PlanResult(
            reasoning=output.reasoning,
            actions=planned,
            used_fallback=output.used_fallback,
        )

    def execute_action(self, action: PlannedAction) -> ActionResult:
        tool = action.tool
        args = action.args

        if tool == "ensure_layer":
            layer_name = str(args["name"])
            color_idx = int(args.get("color_index", 7))
            set_active = bool(args.get("set_active", True))
            return self._write_with_ipc_fallback(
                lambda a: a.ensure_layer(
                    name=layer_name,
                    color_index=color_idx,
                    set_active=set_active,
                )
            )
        if tool == "set_selection_layer":
            return self._cad.set_selection_layer(layer_name=str(args["layer_name"]))
        if tool == "add_line":
            s = args["start"]
            e = args["end"]
            start_pt = (float(s[0]), float(s[1]))
            end_pt = (float(e[0]), float(e[1]))
            layer = args.get("layer")
            return self._write_with_ipc_fallback(
                lambda a: a.add_line(start=start_pt, end=end_pt, layer=layer)
            )
        if tool == "add_rectangle":
            c = args.get("corner1", [0.0, 0.0])
            return self._cad.add_rectangle(
                corner1=(float(c[0]), float(c[1])),
                width=float(args["width"]),
                height=float(args["height"]),
                layer=args.get("layer"),
            )
        if tool == "add_circle":
            c = args.get("center", [0.0, 0.0])
            return self._cad.add_circle(
                center=(float(c[0]), float(c[1])),
                radius=float(args["radius"]),
                layer=args.get("layer"),
            )
        if tool == "add_text":
            p = args.get("position", [0.0, 0.0])
            text_val = str(args["text"])
            pos_pt = (float(p[0]), float(p[1]))
            text_h = float(args.get("height", 150.0))
            layer = args.get("layer")
            return self._write_with_ipc_fallback(
                lambda a: a.add_text(
                    text=text_val,
                    position=pos_pt,
                    height=text_h,
                    layer=layer,
                )
            )
        if tool == "add_dim_aligned":
            p1 = args["p1"]
            p2 = args["p2"]
            tp = args["text_position"]
            return self._cad.add_dim_aligned(
                p1=(float(p1[0]), float(p1[1])),
                p2=(float(p2[0]), float(p2[1])),
                text_position=(float(tp[0]), float(tp[1])),
                layer=args.get("layer"),
            )
        if tool == "count_blocks":
            block_filter = args.get("block_name_filter")
            blocks, backend = self._read_with_ipc_fallback(
                lambda a: a.count_blocks(block_filter)
            )
            total_blocks = sum(b.count for b in blocks)
            badge = " [IPC L0]" if backend == "dotnet_ipc" else ""
            lines = [f"- {b.name}: {b.count}" for b in blocks] or ["(Không có Block nào)"]
            return ActionResult(
                ok=True,
                message=f"Thống kê Block{badge} ({len(blocks)} loại, tổng {total_blocks} block):\n"
                + "\n".join(lines),
                data={
                    "blocks": [{"name": b.name, "count": b.count} for b in blocks],
                    "read_backend": backend,
                },
            )
        if tool == "sum_lengths_by_layer":
            layer_filter = args.get("layer_filter")
            lengths, backend = self._read_with_ipc_fallback(
                lambda a: a.sum_lengths_by_layer(layer_filter)
            )
            badge = " [IPC L0]" if backend == "dotnet_ipc" else ""
            lines = [
                f"- {s.layer}: {s.entity_count} nét | {s.total_length:,.1f} mm ({s.total_length / 1000.0:,.2f} m)"
                for s in lengths
            ] or ["(Không có Line/Polyline nào)"]
            return ActionResult(
                ok=True,
                message=f"Độ dài{badge}:\n" + "\n".join(lines),
                data={
                    "lengths": [
                        {
                            "layer": s.layer,
                            "entity_count": s.entity_count,
                            "total_length": s.total_length,
                        }
                        for s in lengths
                    ],
                    "read_backend": backend,
                },
            )
        if tool == "export_takeoff_csv":
            return self._export_takeoff_csv(str(args.get("filename", "takeoff_report.csv")))
        if tool == "design_split_ac_1_to_1":
            from app.hvac_designer import AcUnitSpec, draw_split_ac_1_to_1

            if not self._cad.is_connected():
                return ActionResult(ok=False, message="Chưa kết nối AutoCAD.")
            retry_hint = (
                " (do bạn bấm Esc hoặc AutoCAD đang kẹt lệnh dở). "
                "Hãy nhấn Esc trong AutoCAD, đảm bảo đang ở tab Model rồi thử lại."
            )
            p_in = self._cad.pick_point("Click chon vi tri DAN LANH")
            if p_in is None:
                return ActionResult(
                    ok=False, message="Chưa lấy được điểm Dàn lạnh" + retry_hint
                )
            p_out = self._cad.pick_point("Click chon vi tri DAN NONG")
            if p_out is None:
                return ActionResult(
                    ok=False, message="Chưa lấy được điểm Dàn nóng" + retry_hint
                )
            p_drain = self._cad.pick_point("Click chon vi tri THOAT NUOC NGUNG")
            if p_drain is None:
                return ActionResult(
                    ok=False, message="Chưa lấy được điểm Thoát nước ngưng" + retry_hint
                )
            indoor_sz = args.get("indoor_size")
            outdoor_sz = args.get("outdoor_size")
            spec = AcUnitSpec(
                unit_code=str(args.get("unit_code", "AC01")),
                model_name=str(args.get("model_name", "DAIKIN_FTKB35YVMV")),
                btu=int(args.get("btu", 12000)),
                indoor_size=(float(indoor_sz[0]), float(indoor_sz[1]))
                if indoor_sz
                else None,
                outdoor_size=(float(outdoor_sz[0]), float(outdoor_sz[1]))
                if outdoor_sz
                else None,
                indoor_rotation=float(args.get("indoor_rotation", 0.0)),
                outdoor_rotation=float(args.get("outdoor_rotation", 0.0)),
            )
            res = draw_split_ac_1_to_1(self._cad, spec, p_in, p_out, p_drain)
            return ActionResult(ok=res.ok, message=res.message)
        if tool == "send_command":
            return self._cad.send_command(str(args["command"]))

        return ActionResult(ok=False, message=f"Tool không hỗ trợ: {tool}")

    def execute_plan(self, actions: list[PlannedAction]) -> list[ActionResult]:
        if not actions:
            return []
        read_only_tools = {
            "count_blocks",
            "sum_lengths_by_layer",
            "export_takeoff_csv",
            "get_drawing_state",
            "list_open_documents",
        }
        mutating_count = sum(1 for a in actions if a.tool not in read_only_tools)
        if mutating_count <= 1:
            return [self.execute_action(a) for a in actions]

        self._write_with_ipc_fallback(lambda a: a.begin_undo_group("AI_GAUMINE_BATCH"))
        results: list[ActionResult] = []
        try:
            for action in actions:
                results.append(self.execute_action(action))
        finally:
            try:
                self._write_with_ipc_fallback(lambda a: a.end_undo_group())
            except Exception:  # noqa: BLE001
                pass
        return results

    def _export_takeoff_csv(self, filename: str) -> ActionResult:
        if not self._cad.is_connected():
            return ActionResult(
                ok=False,
                message="Xuất CSV thất bại: Chưa kết nối AutoCAD. Hãy mở bản vẽ rồi bấm 'Kết nối AutoCAD đang mở'.",
            )
        try:
            export_dir = self._config.resolve_export_dir()
            export_dir.mkdir(parents=True, exist_ok=True)
            out_path = export_dir / Path(filename).name
            json_path = export_dir / "AI_GAUMINE_CAD_LATEST.json"

            (state, blocks, lengths), backend = self._read_with_ipc_fallback(
                lambda a: (
                    a.get_drawing_state(),
                    a.count_blocks(),
                    a.sum_lengths_by_layer(),
                )
            )

            with out_path.open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(
                    ["Loai", "Ten / Layer", "So luong", "Tong chieu dai (mm)", "Tong chieu dai (m)"]
                )
                for b in blocks:
                    writer.writerow(["Block", b.name, b.count, "", ""])
                for s in lengths:
                    writer.writerow(
                        [
                            "LayerLength",
                            s.layer,
                            s.entity_count,
                            s.total_length,
                            round(s.total_length / 1000.0, 2),
                        ]
                    )

            payload = {
                "source": "AI_CAD_GAUMINE",
                "read_backend": backend,
                "drawing_name": state.drawing_name,
                "active_layer": state.active_layer,
                "exported_at": datetime.now(timezone.utc).isoformat(),
                "blocks": [{"name": b.name, "count": b.count} for b in blocks],
                "lengths_by_layer": [
                    {
                        "layer": s.layer,
                        "entity_count": s.entity_count,
                        "total_length_mm": s.total_length,
                        "total_length_m": round(s.total_length / 1000.0, 2),
                    }
                    for s in lengths
                ],
            }
            json_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except PermissionError as exc:
            return ActionResult(
                ok=False,
                message=(
                    f"Xuất CSV thất bại (file đang bị khóa / đang mở): {exc}. "
                    "Hãy đóng file CSV trong Excel (hoặc kiểm tra quyền ghi Google Drive) rồi thử lại."
                ),
            )
        except OSError as exc:
            return ActionResult(
                ok=False,
                message=(
                    f"Xuất CSV thất bại (lỗi ổ đĩa / đường dẫn): {exc}. "
                    "Hãy kiểm tra thư mục lưu (hoặc Google Drive Desktop đã bật chưa) rồi thử lại."
                ),
            )
        except Exception as exc:  # noqa: BLE001
            return ActionResult(
                ok=False,
                message=(
                    f"Xuất CSV thất bại: {exc}. "
                    "Hãy nhấn Esc trong AutoCAD, bấm 'Làm mới CAD' rồi thử lại."
                ),
            )

        ipc_note = " [IPC L0]" if backend == "dotnet_ipc" else ""
        drive_note = (
            " (đồng bộ Google Drive AI_GAUMINE)"
            if self._config.drive_root is not None and not self._config.export_dir.strip()
            else ""
        )
        return ActionResult(
            ok=True,
            message=(
                f"Đã xuất CSV & JSON{ipc_note}{drive_note} ({len(blocks)} loại block, {len(lengths)} layer):\n"
                f"- {out_path}\n- {json_path}"
            ),
            data={
                "path": str(out_path),
                "json_path": str(json_path),
                "read_backend": backend,
            },
        )
