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
            message="Chưa có quy chuẩn Layer ISO. Hãy vào 'Cài đặt' → 'ISO' chọn file .dwg mẫu trước.",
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

    qa = cad.inspect_qa_issues()

    lines = [
        f"KIỂM TRA ISO — {state.drawing_name}",
        f"- Đạt chuẩn: {matched}/{len(expected)} layer",
    ]
    if missing:
        more_missing = len(missing) - 25
        suffix = f" ... (+{more_missing} layer nữa)" if more_missing > 0 else ""
        lines.append(f"- Thiếu ({len(missing)}): " + ", ".join(missing[:25]) + suffix)
    if wrong_color:
        more_wrong = len(wrong_color) - 25
        suffix = f" ... (+{more_wrong} layer nữa)" if more_wrong > 0 else ""
        lines.append(f"- Sai màu ({len(wrong_color)}): " + "; ".join(wrong_color[:25]) + suffix)
    if qa.dim_override_count > 0:
        samples = "; ".join(qa.dim_override_samples[:5])
        lines.append(f"- Dim sửa chữ ({qa.dim_override_count}): {samples}" + (" ..." if qa.dim_override_count > 5 else ""))
    if qa.non_bylayer_count > 0:
        samples = "; ".join(qa.non_bylayer_samples[:5])
        lines.append(f"- Màu không ByLayer ({qa.non_bylayer_count}): {samples}" + (" ..." if qa.non_bylayer_count > 5 else ""))
    if qa.duplicate_block_count > 0:
        samples = "; ".join(qa.duplicate_block_samples[:5])
        lines.append(f"- Block trùng tọa độ ({qa.duplicate_block_count}): {samples}" + (" ..." if qa.duplicate_block_count > 5 else ""))

    has_qa_issues = (
        qa.dim_override_count > 0
        or qa.non_bylayer_count > 0
        or qa.duplicate_block_count > 0
    )
    if not missing and not wrong_color and not has_qa_issues:
        lines.append("→ Bản vẽ khớp 100% quy chuẩn Layer, màu ISO & không có lỗi QA!")

    return ActionResult(
        ok=not missing and not wrong_color and not has_qa_issues,
        message="\n".join(lines),
        data={
            "matched": matched,
            "total": len(expected),
            "missing": missing,
            "wrong_color": wrong_color,
            "dim_overrides": {
                "count": qa.dim_override_count,
                "samples": list(qa.dim_override_samples),
            },
            "non_bylayer": {
                "count": qa.non_bylayer_count,
                "samples": list(qa.non_bylayer_samples),
            },
            "duplicate_blocks": {
                "count": qa.duplicate_block_count,
                "samples": list(qa.duplicate_block_samples),
            },
        },
    )
