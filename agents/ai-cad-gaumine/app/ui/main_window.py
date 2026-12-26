"""CustomTkinter floating control panel for AI CAD Gaumine."""

from __future__ import annotations

import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from app.agent_core import AgentExecutor, PlannedAction
from app.cad_bridge.base import CadAdapter
from app.config import (
    DEFAULT_GEMINI_BASE_URL,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
    AppConfig,
    save_local_settings,
)
from app.screen_context import capture_primary_screen
from app.updater import update_from_github


def launch_app(cad: CadAdapter, config: AppConfig) -> None:
    import customtkinter as ctk  # type: ignore[import-untyped]

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    executor = AgentExecutor(cad=cad, config=config)
    latest_screenshot_b64: dict[str, str | None] = {"data": None}

    root = ctk.CTk()
    root.title(f"{config.app_name} v{config.version}")
    root.geometry("460x700")
    root.attributes("-topmost", config.always_on_top)

    # --- Top Status Bar ---
    top_frame = ctk.CTkFrame(root)
    top_frame.pack(fill="x", padx=12, pady=(12, 6))

    status_var = tk.StringVar(value="Chưa kết nối AutoCAD")
    status_label = ctk.CTkLabel(top_frame, textvariable=status_var, anchor="w")
    status_label.pack(side="left", padx=8, pady=6, expand=True, fill="x")

    def toggle_topmost() -> None:
        root.attributes("-topmost", bool(topmost_var.get()))

    topmost_var = tk.BooleanVar(value=config.always_on_top)
    topmost_sw = ctk.CTkSwitch(
        top_frame, text="Ghim", variable=topmost_var, command=toggle_topmost, width=60
    )
    topmost_sw.pack(side="right", padx=6)

    def on_update_app() -> None:
        update_btn.configure(state="disabled", text="Đang tải...")
        append_log("Đang tải bản cập nhật mới nhất từ GitHub...")

        def worker() -> None:
            res = update_from_github()

            def finish() -> None:
                update_btn.configure(state="normal", text="Cập nhật")
                append_log(res.message)
                if res.ok and messagebox.askyesno(
                    "Cập nhật hoàn tất",
                    f"{res.message}\n\nKhởi động lại AI CAD Gaumine ngay để áp dụng?",
                ):
                    app_dir = str(Path(__file__).resolve().parent.parent.parent)
                    subprocess.Popen(
                        [sys.executable, "-m", "app.main"], cwd=app_dir
                    )
                    root.destroy()

            root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    update_btn = ctk.CTkButton(
        top_frame, text="Cập nhật", command=on_update_app, width=80, height=28
    )
    update_btn.pack(side="right", padx=(4, 2), pady=4)

    def refresh_state() -> None:
        state = cad.get_drawing_state()
        if state.connected:
            status_var.set(
                f"Đã nối: {state.drawing_name} | Layer: {state.active_layer} | Chọn: {state.selection_count}"
            )
            connect_btn.configure(text="Làm mới CAD")
            disconnect_btn.configure(state="normal")
        else:
            status_var.set("Chưa kết nối AutoCAD")
            connect_btn.configure(text="Kết nối AutoCAD đang mở")
            disconnect_btn.configure(state="disabled")

    def on_connect() -> None:
        res = cad.connect()
        append_log(res.message)
        refresh_state()

    def on_disconnect() -> None:
        res = cad.disconnect()
        append_log(res.message)
        refresh_state()

    conn_frame = ctk.CTkFrame(root, fg_color="transparent")
    conn_frame.pack(fill="x", padx=12, pady=4)

    connect_btn = ctk.CTkButton(
        conn_frame, text="Kết nối AutoCAD đang mở", command=on_connect, height=34
    )
    connect_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

    disconnect_btn = ctk.CTkButton(
        conn_frame,
        text="Ngắt kết nối",
        command=on_disconnect,
        width=110,
        height=34,
        fg_color="#8b2635",
        hover_color="#a83244",
        state="disabled",
    )
    disconnect_btn.pack(side="right")

    # --- Quick Actions & Screen Capture ---
    quick_frame = ctk.CTkFrame(root)
    quick_frame.pack(fill="x", padx=12, pady=6)

    def on_capture_screen() -> None:
        cap = capture_primary_screen()
        if cap.ok:
            latest_screenshot_b64["data"] = cap.image_base64
        append_log(cap.message)

    def run_quick(tool_name: str) -> None:
        res = executor.execute_action(PlannedAction(tool=tool_name, args={}))
        append_log(res.message)
        refresh_state()

    def open_ai_settings() -> None:
        win = ctk.CTkToplevel(root)
        win.title("Cài đặt AI (Lưu cục bộ trên máy)")
        win.geometry("430x380")
        win.attributes("-topmost", True)

        preset_frame = ctk.CTkFrame(win)
        preset_frame.pack(fill="x", padx=14, pady=(12, 6))

        def apply_local_preset() -> None:
            key_entry.delete(0, "end")
            url_entry.delete(0, "end")
            url_entry.insert(0, DEFAULT_OLLAMA_BASE_URL)
            model_entry.delete(0, "end")
            model_entry.insert(0, DEFAULT_OLLAMA_MODEL)

        def apply_gemini_preset() -> None:
            url_entry.delete(0, "end")
            url_entry.insert(0, DEFAULT_GEMINI_BASE_URL)
            model_entry.delete(0, "end")
            model_entry.insert(0, DEFAULT_GEMINI_MODEL)

        ctk.CTkButton(
            preset_frame, text="Local AI (Ollama)", command=apply_local_preset, width=180
        ).pack(side="left", padx=4, pady=6)
        ctk.CTkButton(
            preset_frame, text="Gemini (Cloud)", command=apply_gemini_preset, width=180
        ).pack(side="right", padx=4, pady=6)

        ctk.CTkLabel(
            win, text="API Key (để trống nếu dùng Local AI):", anchor="w"
        ).pack(fill="x", padx=14, pady=(6, 2))
        key_entry = ctk.CTkEntry(win, show="*")
        key_entry.insert(0, config.llm_api_key)
        key_entry.pack(fill="x", padx=14, pady=2)

        ctk.CTkLabel(win, text="Base URL:", anchor="w").pack(
            fill="x", padx=14, pady=(8, 2)
        )
        url_entry = ctk.CTkEntry(win)
        url_entry.insert(0, config.llm_base_url)
        url_entry.pack(fill="x", padx=14, pady=2)

        ctk.CTkLabel(win, text="Model:", anchor="w").pack(
            fill="x", padx=14, pady=(8, 2)
        )
        model_entry = ctk.CTkEntry(win)
        model_entry.insert(0, config.llm_model)
        model_entry.pack(fill="x", padx=14, pady=2)

        status_lbl = ctk.CTkLabel(win, text="", anchor="w", wraplength=390)
        status_lbl.pack(fill="x", padx=14, pady=(4, 2))

        def on_test() -> None:
            import httpx

            url = url_entry.get().strip().rstrip("/")
            key = key_entry.get().strip()
            model = model_entry.get().strip()
            status_lbl.configure(text="Đang kiểm tra...")
            win.update_idletasks()
            try:
                if "localhost" in url or "127.0.0.1" in url:
                    base = url.replace("/v1", "")
                    r = httpx.get(f"{base}/api/tags", timeout=5.0)
                    r.raise_for_status()
                    models = [m.get("name", "") for m in r.json().get("models", [])]
                    if models:
                        status_lbl.configure(
                            text=f"Ollama OK! Model có sẵn: {', '.join(models[:5])}"
                        )
                    else:
                        status_lbl.configure(
                            text="Ollama đang chạy nhưng chưa tải model nào (chạy: ollama pull qwen2.5vl:3b)."
                        )
                else:
                    clean_base = url.replace("/openai", "").rstrip("/")
                    r = httpx.post(
                        f"{clean_base}/models/{model}:generateContent",
                        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                        json={"contents": [{"parts": [{"text": "Reply OK"}]}]},
                        timeout=15.0,
                    )
                    if r.status_code < 400 and "candidates" in r.json():
                        status_lbl.configure(text="Gemini OK! Kết nối thành công.")
                    else:
                        status_lbl.configure(
                            text=f"Lỗi Gemini HTTP {r.status_code}: {r.text[:140]}"
                        )
            except Exception as exc:  # noqa: BLE001
                status_lbl.configure(text=f"Không kết nối được: {exc}")

        def on_save() -> None:
            config.llm_api_key = key_entry.get().strip()
            config.llm_base_url = url_entry.get().strip()
            config.llm_model = model_entry.get().strip()
            path = save_local_settings(
                config.llm_api_key, config.llm_base_url, config.llm_model
            )
            append_log(f"Đã lưu cấu hình AI cục bộ tại: {path}")
            win.destroy()

        btn_row = ctk.CTkFrame(win, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=10)
        ctk.CTkButton(btn_row, text="Kiểm tra AI", command=on_test, width=150).pack(
            side="left"
        )
        ctk.CTkButton(btn_row, text="Lưu cấu hình AI", command=on_save, width=220).pack(
            side="right"
        )

    def open_hvac_dialog() -> None:
        win = ctk.CTkToplevel(root)
        win.title("Điều Hòa Cục bộ 1-1")
        win.geometry("390x345")
        win.attributes("-topmost", True)

        ctk.CTkLabel(win, text="Mã máy (chọn gợi ý hoặc tự gõ):", anchor="w").pack(
            fill="x", padx=14, pady=(12, 2)
        )
        code_entry = ctk.CTkComboBox(
            win,
            values=[
                "AC01",
                "AC02",
                "AC03",
                "AC04",
                "AC05",
                "AC-PK",
                "AC-PN1",
                "AC-PN2",
            ],
        )
        code_entry.set("AC01")
        code_entry.pack(fill="x", padx=14, pady=2)

        ctk.CTkLabel(
            win, text="Tên / Mã hiệu máy (chọn gợi ý hoặc tự gõ):", anchor="w"
        ).pack(fill="x", padx=14, pady=(8, 2))
        model_entry = ctk.CTkComboBox(
            win,
            values=[
                "DAIKIN_FTKB25",
                "DAIKIN_FTKB35",
                "DAIKIN_FTKB50",
                "PANASONIC_XU9ZKH",
                "PANASONIC_XU12ZKH",
                "LG_V10API1",
                "MITSUBISHI_MSY-JY25",
                "CASPER_GC09IS35",
            ],
        )
        model_entry.set("DAIKIN_FTKB25")
        model_entry.pack(fill="x", padx=14, pady=2)

        ctk.CTkLabel(win, text="Công suất (BTU):", anchor="w").pack(
            fill="x", padx=14, pady=(8, 2)
        )
        btu_var = tk.StringVar(value="12000")
        ctk.CTkOptionMenu(
            win, values=["9000", "12000", "18000", "24000"], variable=btu_var
        ).pack(fill="x", padx=14, pady=2)

        ctk.CTkLabel(
            win,
            text="Mẹo: Nhấn Esc trong AutoCAD trước, rồi bấm nút dưới và click 3 điểm: Dàn lạnh → Dàn nóng → Thoát ngưng.",
            anchor="w",
            wraplength=360,
            text_color="#9ec5fe",
        ).pack(fill="x", padx=14, pady=(10, 2))

        def on_pick_and_draw() -> None:
            unit_code = code_entry.get().strip() or "AC01"
            model_name = model_entry.get().strip() or "DAIKIN_FTKB25"
            btu = int(btu_var.get())
            win.destroy()
            append_log(
                f"Mời bạn sang AutoCAD click lần lượt 3 điểm cho {unit_code} "
                "(1. Dàn lạnh -> 2. Dàn nóng -> 3. Thoát nước ngưng)..."
            )
            root.iconify()
            root.update()
            try:
                res = executor.execute_action(
                    PlannedAction(
                        tool="design_split_ac_1_to_1",
                        args={"unit_code": unit_code, "model_name": model_name, "btu": btu},
                    )
                )
            finally:
                root.deiconify()
                root.lift()
            append_log(res.message)
            refresh_state()

        ctk.CTkButton(
            win, text="Chọn 3 điểm trên AutoCAD & Vẽ", command=on_pick_and_draw, height=36
        ).pack(fill="x", padx=14, pady=16)

    ctk.CTkButton(
        quick_frame, text="Quét", command=on_capture_screen, width=65
    ).pack(side="left", padx=3, pady=6)
    ctk.CTkButton(
        quick_frame,
        text="Đếm Block",
        command=lambda: run_quick("count_blocks"),
        width=85,
    ).pack(side="left", padx=3, pady=6)
    ctk.CTkButton(
        quick_frame,
        text="Điều Hòa",
        command=open_hvac_dialog,
        width=85,
    ).pack(side="left", padx=3, pady=6)
    ctk.CTkButton(
        quick_frame,
        text="Xuất CSV",
        command=lambda: run_quick("export_takeoff_csv"),
        width=80,
    ).pack(side="left", padx=3, pady=6)
    ctk.CTkButton(
        quick_frame,
        text="Cài đặt AI",
        command=open_ai_settings,
        width=85,
    ).pack(side="left", padx=3, pady=6)

    # --- Prompt Box ---
    ctk.CTkLabel(root, text="Yêu cầu kỹ thuật (Tiếng Việt / CAD):", anchor="w").pack(
        fill="x", padx=12, pady=(6, 2)
    )
    prompt_box = ctk.CTkTextbox(root, height=90)
    prompt_box.pack(fill="x", padx=12, pady=4)

    def on_run_prompt() -> None:
        text = prompt_box.get("1.0", "end").strip()
        if not text:
            return
        run_btn.configure(state="disabled", text="Đang phân tích...")
        append_log(f"> Yêu cầu: {text}\n(Đang gửi tới AI phân tích, vui lòng chờ...)")
        screenshot = latest_screenshot_b64["data"]
        current_state = cad.get_drawing_state()

        def worker() -> None:
            plan = executor.plan(
                text, screenshot_b64=screenshot, drawing_state=current_state
            )

            def finish() -> None:
                run_btn.configure(
                    state="normal", text="Phân tích & Thực thi trên AutoCAD"
                )
                append_log(f"[Agent hiểu]: {plan.reasoning}")
                if not plan.actions:
                    return

                needs_confirm = any(a.requires_confirmation for a in plan.actions)
                if needs_confirm:
                    summary = "\n".join(
                        f"- {a.tool}({a.args})" for a in plan.actions
                    )
                    if not messagebox.askyesno(
                        "Xác nhận thao tác CAD",
                        f"Agent chuẩn bị chạy các lệnh sau:\n{summary}\n\nBạn có đồng ý không?",
                    ):
                        append_log("Đã hủy thực thi theo yêu cầu người dùng.")
                        return

                for res in executor.execute_plan(plan.actions):
                    append_log(res.message)
                refresh_state()

            root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    run_btn = ctk.CTkButton(
        root, text="Phân tích & Thực thi trên AutoCAD", command=on_run_prompt, height=38
    )
    run_btn.pack(fill="x", padx=12, pady=6)

    # --- Execution Log ---
    ctk.CTkLabel(root, text="Nhật ký thực thi:", anchor="w").pack(
        fill="x", padx=12, pady=(6, 2)
    )
    log_box = ctk.CTkTextbox(root)
    log_box.pack(fill="both", expand=True, padx=12, pady=(4, 12))

    def append_log(msg: str) -> None:
        log_box.insert("end", msg + "\n\n")
        log_box.see("end")

    drive_msg = (
        f"Drive: Đã liên kết tới {config.resolve_export_dir()}"
        if config.drive_root is not None
        else f"Drive: Chưa thấy thư mục AI_GAUMINE (lưu tạm tại '{config.resolve_export_dir()}')"
    )
    append_log(f"AI CAD Gaumine đã sẵn sàng.\n{drive_msg}")

    def deferred_connect() -> None:
        auto_res = cad.connect()
        if auto_res.ok:
            append_log(auto_res.message)
        else:
            append_log(
                "Chưa tự nối được AutoCAD. Mở bản vẽ rồi bấm 'Kết nối AutoCAD đang mở'."
            )
        refresh_state()

    root.after(150, deferred_connect)
    root.mainloop()
