"""LLM & Vision planner client with offline Vietnamese rule-based fallback."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from app.cad_bridge.base import DrawingState
from app.config import AppConfig

from .tools import TOOL_DEFINITIONS


SYSTEM_PROMPT = """Bạn là AI CAD Gaumine (Agent: Triển khai kỹ thuật) cho Kiến trúc, Nội thất và MEP.
Nhiệm vụ của bạn là đọc ngữ cảnh bản vẽ AutoCAD, ảnh màn hình (nếu có) và yêu cầu của người dùng,
sau đó trả về JSON thuần túy theo cấu trúc:
{
  "reasoning": "Mô tả rõ bằng tiếng Việt những gì bạn nhìn thấy trên ảnh màn hình/bản vẽ và câu trả lời cho người dùng",
  "actions": [
    {"tool": "<tên_tool>", "args": { ... }}
  ]
}

QUY TẮC QUAN TRỌNG:
1. Nếu người dùng chỉ HỎI hoặc YÊU CẦU QUAN SÁT (ví dụ: "bạn thấy gì", "trong bản vẽ có gì", "mô tả bản vẽ", "kiểm tra giúp"):
   - BẮT BUỘC để "actions": [] (KHÔNG tự ý chạy count_blocks, sum_lengths_by_layer hay lệnh CAD nào).
   - Trong "reasoning": LUÔN quan sát kỹ ảnh chụp màn hình để mô tả chi tiết phần bản vẽ bạn nhìn thấy (mặt bằng tổng thể, các phòng, đồ nội thất/thiết bị, ký hiệu, chữ tiêu đề, layer đang bật...) NGAY CẢ KHI "connected" là false. Không được yêu cầu người dùng nhập đường dẫn file; chỉ nhắc nhẹ bấm "Kết nối AutoCAD đang mở" nếu cần thao tác CAD, rồi HỎI người dùng muốn làm gì tiếp theo.
2. Chỉ đưa tool vào "actions" khi người dùng ra lệnh THỰC THI rõ ràng (vẽ, tạo layer, đếm block, xuất CSV...).

Các tool hợp lệ:
""" + json.dumps(TOOL_DEFINITIONS, ensure_ascii=False, indent=2)


@dataclass
class PlannerOutput:
    reasoning: str
    actions: list[dict[str, Any]]
    used_fallback: bool = False


class LLMClient:
    """Calls OpenAI-compatible Vision API or falls back to local deterministic parsing."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config

    @staticmethod
    def _is_local_endpoint(base_url: str) -> bool:
        lower = base_url.lower()
        return "localhost" in lower or "127.0.0.1" in lower

    @staticmethod
    def _extract_json(raw: str) -> dict[str, Any]:
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        return dict(json.loads(cleaned))

    def plan(
        self,
        user_prompt: str,
        drawing_state: DrawingState,
        screenshot_b64: str | None = None,
    ) -> PlannerOutput:
        base_url = self._config.llm_base_url.rstrip("/")
        is_local = self._is_local_endpoint(base_url)
        if not is_local and not self._config.llm_api_key.strip():
            return self._offline_fallback(user_prompt)

        try:
            state_summary = {
                "connected": drawing_state.connected,
                "drawing_name": drawing_state.drawing_name,
                "active_layer": drawing_state.active_layer,
                "layers": [l.name for l in drawing_state.layers],
                "block_names": drawing_state.block_names,
                "modelspace_count": drawing_state.modelspace_count,
                "selection_count": drawing_state.selection_count,
            }
            if "generativelanguage.googleapis.com" in base_url:
                content = self._call_gemini_native(
                    base_url=base_url,
                    model=self._config.llm_model,
                    api_key=self._config.llm_api_key,
                    state_summary=state_summary,
                    user_prompt=user_prompt,
                    screenshot_b64=screenshot_b64,
                )
            else:
                content = self._call_openai_compatible(
                    base_url=base_url,
                    model=self._config.llm_model,
                    api_key=self._config.llm_api_key or "local-ai",
                    state_summary=state_summary,
                    user_prompt=user_prompt,
                    screenshot_b64=screenshot_b64,
                    timeout_sec=180.0 if is_local else 45.0,
                )

            parsed = self._extract_json(content)
            return PlannerOutput(
                reasoning=str(parsed.get("reasoning", "")),
                actions=list(parsed.get("actions", [])),
                used_fallback=False,
            )
        except Exception as exc:  # noqa: BLE001
            fallback = self._offline_fallback(user_prompt)
            label = "Local AI" if is_local else "LLM"
            if fallback.actions:
                fallback.reasoning = (
                    f"[Lỗi gọi {label}: {exc} — đã xử lý bằng bộ lệnh cục bộ]"
                )
            else:
                fallback.reasoning = (
                    f"[Lỗi gọi {label}: {exc}] Vui lòng thử bấm lại sau vài giây "
                    "(hoặc kiểm tra lại Cài đặt AI)."
                )
            return fallback

    @staticmethod
    def _call_gemini_native(
        base_url: str,
        model: str,
        api_key: str,
        state_summary: dict[str, Any],
        user_prompt: str,
        screenshot_b64: str | None,
    ) -> str:
        import time
        import httpx  # type: ignore[import-untyped]

        parts: list[dict[str, Any]] = [
            {
                "text": (
                    f"{SYSTEM_PROMPT}\n\n"
                    f"Trạng thái AutoCAD hiện tại:\n{json.dumps(state_summary, ensure_ascii=False)}\n\n"
                    f"Yêu cầu của người dùng:\n{user_prompt}"
                )
            }
        ]
        if screenshot_b64:
            parts.append(
                {
                    "inline_data": {
                        "mime_type": "image/jpeg",
                        "data": screenshot_b64,
                    }
                }
            )

        clean_base = base_url.replace("/openai", "").rstrip("/")
        url = f"{clean_base}/models/{model}:generateContent"
        headers = {
            "x-goog-api-key": api_key.strip(),
            "Content-Type": "application/json",
        }
        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        resp = httpx.post(url, headers=headers, json=payload, timeout=45.0)
        if resp.status_code in (429, 503):
            time.sleep(1.5)
            resp = httpx.post(url, headers=headers, json=payload, timeout=45.0)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        return str(data["candidates"][0]["content"]["parts"][0]["text"])

    @staticmethod
    def _call_openai_compatible(
        base_url: str,
        model: str,
        api_key: str,
        state_summary: dict[str, Any],
        user_prompt: str,
        screenshot_b64: str | None,
        timeout_sec: float = 45.0,
    ) -> str:
        import httpx  # type: ignore[import-untyped]

        user_content: list[dict[str, Any]] = [
            {
                "type": "text",
                "text": (
                    f"Trạng thái AutoCAD hiện tại:\n{json.dumps(state_summary, ensure_ascii=False)}\n\n"
                    f"Yêu cầu của người dùng:\n{user_prompt}"
                ),
            }
        ]
        if screenshot_b64:
            user_content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{screenshot_b64}"},
                }
            )

        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
        }
        url = f"{base_url}/chat/completions"
        resp = httpx.post(url, headers=headers, json=payload, timeout=timeout_sec)
        if resp.status_code == 400 and "response_format" in resp.text:
            payload.pop("response_format", None)
            resp = httpx.post(url, headers=headers, json=payload, timeout=timeout_sec)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
        return str(resp.json()["choices"][0]["message"]["content"])

    @staticmethod
    def _offline_fallback(user_prompt: str) -> PlannerOutput:
        """Deterministic parser for common Vietnamese CAD commands without an API key."""
        text = user_prompt.strip()
        lower = text.lower()
        actions: list[dict[str, Any]] = []

        # 1. Create layer: "tạo layer NOI_THAT" or "layer TUONG"
        layer_match = re.search(
            r"(?:tạo|thêm|chuyển sang)\s+layer\s+([A-Za-z0-9_\-]+)", text, re.IGNORECASE
        )
        if layer_match:
            layer_name = layer_match.group(1)
            actions.append(
                {
                    "tool": "ensure_layer",
                    "args": {"name": layer_name, "color_index": 3, "set_active": True},
                }
            )

        # 2. Draw rectangle: "vẽ hình chữ nhật 2400x600" or "hcn 1200 x 800"
        rect_match = re.search(
            r"(?:hình chữ nhật|hcn|chữ nhật|rect(?:angle)?)\s*(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)",
            lower,
        )
        if rect_match:
            w = float(rect_match.group(1))
            h = float(rect_match.group(2))
            actions.append(
                {
                    "tool": "add_rectangle",
                    "args": {"corner1": [0.0, 0.0], "width": w, "height": h},
                }
            )

        # 3. Draw circle: "vẽ đường tròn R=300" or "circle 500"
        circle_match = re.search(
            r"(?:đường tròn|hình tròn|circle)\s*(?:r\s*=\s*|bán kính\s*)?(\d+(?:\.\d+)?)",
            lower,
        )
        if circle_match:
            r = float(circle_match.group(1))
            actions.append(
                {
                    "tool": "add_circle",
                    "args": {"center": [0.0, 0.0], "radius": r},
                }
            )

        # 4. Count blocks
        if "đếm" in lower and "block" in lower:
            actions.append({"tool": "count_blocks", "args": {"block_name_filter": None}})

        # 5. Sum lengths
        if any(k in lower for k in ("tổng chiều dài", "đo chiều dài", "thống kê dài")):
            actions.append(
                {"tool": "sum_lengths_by_layer", "args": {"layer_filter": None}}
            )

        # 6. Export CSV
        if any(k in lower for k in ("xuất csv", "xuất excel", "bóc tách")):
            actions.append(
                {
                    "tool": "export_takeoff_csv",
                    "args": {"filename": "takeoff_report.csv"},
                }
            )

        if not actions:
            return PlannerOutput(
                reasoning=(
                    "Chưa có API Key LLM nên bộ phân tích cục bộ chỉ hỗ trợ các lệnh mẫu "
                    "(tạo layer, vẽ hình chữ nhật WxH, vẽ đường tròn R, đếm block, tổng chiều dài, xuất CSV)."
                ),
                actions=[],
                used_fallback=True,
            )

        return PlannerOutput(
            reasoning="Đã phân tích yêu cầu bằng bộ lệnh cục bộ (Offline Fallback).",
            actions=actions,
            used_fallback=True,
        )
