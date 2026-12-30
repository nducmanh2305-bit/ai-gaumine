"""Quick ISO standard QA checker comparing active AutoCAD drawing against company ISO."""

from __future__ import annotations

import re
from pathlib import Path

from app.cad_bridge.base import ActionResult, CadAdapter


_LAYER_LINE_RE = re.compile(r"^\s*-\s+(.+?)\s+\(màu\s+(\d+)\)\s*$", re.IGNORECASE)


def parse_iso_layers(iso_dir: Path) -> dict[str, int]:
    """Read expected {layer_name: color_index} rules from extracted *_iso.md files."""
    expected: dict[str, int] = {}
    if not iso_dir.is_dir():
        return expected
    for md_file in sorted(iso_dir.glob("*_iso.md")):
        try:
            text = md_file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for line in text.splitlines():
            m = _LAYER_LINE_RE.match(line)
            if m:
                expected[m.group(1).strip()] = int(m.group(2))
    return expected


def check_drawing_against_iso(cad: CadAdapter, iso_dir: Path) -> ActionResult:
    """Compare currently open AutoCAD drawing layers & colors against stored ISO rules."""
    if not cad.is_connected():
        return ActionResult(
            ok=False,
            message="Chưa kết nối AutoCAD. Hãy kết nối bản vẽ trước khi chạy kiểm tra ISO.",
        )
    expected = parse_iso_layers(iso_dir)
    if not expected:
        return ActionResult(
            ok=False,
            message="Chưa có quy chuẩn Layer ISO. Hãy vào tab '2. Concept' → 'Nạp ISO công ty' chọn file .dwg mẫu trước.",
        )

    state = cad.get_drawing_state()
    actual = {ly.name.lower(): (ly.name, int(ly.color_index)) for ly in state.layers}

    missing: list[str] = []
    wrong_color: list[str] = []
    matched = 0

    for exp_name, exp_color in expected.items():
        key = exp_name.lower()
        if key not in actual:
            missing.append(exp_name)
        else:
            act_name, act_color = actual[key]
            if act_color != exp_color:
                wrong_color.append(f"{act_name}: màu {act_color} (chuẩn {exp_color})")
            else:
                matched += 1

    lines = [
        f"KIỂM TRA ISO — {state.drawing_name}",
        f"- Đạt chuẩn: {matched}/{len(expected)} layer",
    ]
    if missing:
        lines.append(f"- Thiếu ({len(missing)}): " + ", ".join(missing[:12]) + (" ..." if len(missing) > 12 else ""))
    if wrong_color:
        lines.append(f"- Sai màu ({len(wrong_color)}): " + "; ".join(wrong_color[:8]) + (" ..." if len(wrong_color) > 8 else ""))
    if not missing and not wrong_color:
        lines.append("→ Bản vẽ khớp 100% quy chuẩn Layer & màu ISO công ty!")

    return ActionResult(
        ok=not missing and not wrong_color,
        message="\n".join(lines),
        data={
            "matched": matched,
            "total": len(expected),
            "missing": missing,
            "wrong_color": wrong_color,
        },
    )


def fix_drawing_iso_layers(cad: CadAdapter, iso_dir: Path) -> ActionResult:
    """Create missing layers and restore expected ACI colors per company ISO standards."""
    if not cad.is_connected():
        return ActionResult(
            ok=False,
            message="Chưa kết nối AutoCAD. Hãy kết nối bản vẽ trước khi tự sửa Layer ISO.",
        )
    expected = parse_iso_layers(iso_dir)
    if not expected:
        return ActionResult(
            ok=False,
            message="Chưa có quy chuẩn Layer ISO. Hãy nạp file .dwg ISO ở tab '2. Concept' trước.",
        )

    state = cad.get_drawing_state()
    actual = {ly.name.lower(): int(ly.color_index) for ly in state.layers}
    created: list[str] = []
    recolored: list[str] = []

    for exp_name, exp_color in expected.items():
        key = exp_name.lower()
        if key not in actual:
            cad.ensure_layer(exp_name, color_index=exp_color, set_active=False)
            created.append(exp_name)
        elif actual[key] != exp_color:
            cad.ensure_layer(exp_name, color_index=exp_color, set_active=False)
            recolored.append(exp_name)

    if not created and not recolored:
        return ActionResult(
            ok=True,
            message=f"Bản vẽ '{state.drawing_name}' đã đủ và đúng màu 100% ({len(expected)} layer ISO).",
            data={"created": [], "recolored": []},
        )

    parts = [f"Đã đồng bộ ISO cho '{state.drawing_name}':"]
    if created:
        parts.append(f"- Đã tạo mới ({len(created)}): " + ", ".join(created[:12]) + (" ..." if len(created) > 12 else ""))
    if recolored:
        parts.append(f"- Đã chỉnh lại màu ({len(recolored)}): " + ", ".join(recolored[:12]) + (" ..." if len(recolored) > 12 else ""))
    return ActionResult(
        ok=True,
        message="\n".join(parts),
        data={"created": created, "recolored": recolored},
    )
