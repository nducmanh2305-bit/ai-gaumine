"""Tab 4 builder: Triển khai Hồ sơ CAD (HVAC, QA ISO, AI settings, quick tools)."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Any

from app.agent_core import PlannedAction
from app.cad_bridge import run_ipc_doctor
from app.config import (
    DEFAULT_GEMINI_BASE_URL,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
    save_local_settings,
)
from app.project import check_drawing_against_iso, export_boq_xlsx, slugify_name
from app.screen_context import capture_primary_screen, save_capture_to_dir
from app.screen_context.reference_store import (
    add_reference_files,
    build_reference_context,
    clear_references,
    list_references,
)
from app.screen_context.suggestion_card import (
    extract_overlay_units,
    strip_overlay_json,
)

from .context import UiContext


def build_detail_tab(parent: Any, ctx: UiContext) -> None:
    # ---- TAB 4: TRIỂN KHAI HỒ SƠ CAD (ALL EXISTING TOOLS INTACT) ----
    doc_var = tk.StringVar(value="(Chưa có tab)")

    def on_select_doc(choice: str) -> None:
        if choice and choice != "(Chưa có tab)":
            res = ctx.cad.activate_document(choice)
            ctx.append_log(res.message)
            refresh_state()

    def refresh_state() -> None:
        state = ctx.cad.get_drawing_state()
        if state.connected:
            ctx.status_var.set(
                f"Đã nối: {state.drawing_name} | Layer: {state.active_layer} | Chọn: {state.selection_count}"
            )
            if ctx.status_dot is not None:
                ctx.status_dot.configure(text_color="#22c55e")
            connect_btn.configure(text="Làm mới CAD")
            disconnect_btn.configure(state="normal")
            docs = ctx.cad.list_open_documents() or [state.drawing_name]
            doc_menu.configure(values=docs, state="normal")
            doc_var.set(state.drawing_name)
        else:
            ctx.status_var.set("Chưa kết nối AutoCAD")
            if ctx.status_dot is not None:
                ctx.status_dot.configure(text_color="#f59e0b")
            connect_btn.configure(text="Kết nối AutoCAD đang mở")
            disconnect_btn.configure(state="disabled")
            doc_menu.configure(values=["(Chưa có tab)"], state="disabled")
            doc_var.set("(Chưa có tab)")

    def on_connect() -> None:
        res = ctx.cad.connect()
        ctx.append_log(res.message)
        refresh_state()

    def on_disconnect() -> None:
        res = ctx.cad.disconnect()
        ctx.append_log(res.message)
        refresh_state()

    def on_ipc_doctor() -> None:
        res = run_ipc_doctor(ctx.cad, ctx.config)
        ctx.append_log(res.message)
        if res.ok:
            messagebox.showinfo("IPC Doctor", res.message)
        else:
            messagebox.showwarning("IPC Doctor", res.message)

    conn_frame = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    conn_frame.pack(fill="x", padx=6, pady=4)

    connect_btn = ctx.ctk.CTkButton(
        conn_frame, text="Kết nối AutoCAD đang mở", command=on_connect, height=34
    )
    connect_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

    disconnect_btn = ctx.ctk.CTkButton(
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

    ipc_doctor_btn = ctx.ctk.CTkButton(
        conn_frame,
        text="IPC Doctor",
        command=on_ipc_doctor,
        width=92,
        height=34,
    )
    ipc_doctor_btn.pack(side="right", padx=(0, 6))

    doc_frame = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    doc_frame.pack(fill="x", padx=6, pady=(0, 4))
    ctx.ctk.CTkLabel(doc_frame, text="Tab CAD:", width=65, anchor="w").pack(side="left")
    doc_menu = ctx.ctk.CTkOptionMenu(
        doc_frame,
        variable=doc_var,
        values=["(Chưa có tab)"],
        command=on_select_doc,
        state="disabled",
    )
    doc_menu.pack(side="left", fill="x", expand=True)

    # --- Quick Actions & Screen Capture ---
    quick_frame = ctx.ctk.CTkFrame(parent)
    quick_frame.pack(fill="x", padx=6, pady=4)

    def on_capture_screen() -> None:
        import time

        ctx.root.withdraw()
        ctx.root.update()
        time.sleep(0.15)
        try:
            cap = capture_primary_screen(max_width=1600)
        finally:
            ctx.root.deiconify()
            ctx.root.lift()
        if not cap.ok:
            ctx.append_log(cap.message)
            messagebox.showerror("Chụp ảnh thất bại", cap.message)
            return
        ctx.latest_screenshot_b64["data"] = cap.image_base64
        export_dir = ctx.config.resolve_export_dir()
        ok, save_msg, _ = save_capture_to_dir(cap, export_dir)
        drive_note = (
            " (đồng bộ Google Drive AI_GAUMINE)"
            if ctx.config.drive_root is not None and not ctx.config.export_dir.strip()
            else ""
        )
        full_msg = f"{save_msg}{drive_note}" if ok else save_msg
        ctx.append_log(full_msg)
        if ok:
            messagebox.showinfo("Đã đẩy ảnh bản vẽ", full_msg)
        else:
            messagebox.showerror("Lưu ảnh thất bại", full_msg)

    def run_quick(tool_name: str) -> None:
        try:
            res = ctx.executor.execute_action(PlannedAction(tool=tool_name, args={}))
        except Exception as exc:  # noqa: BLE001
            err_msg = f"Lỗi thực thi '{tool_name}': {exc}"
            ctx.append_log(err_msg)
            messagebox.showerror("Thao tác thất bại", err_msg)
            return
        ctx.append_log(res.message)
        if tool_name == "export_takeoff_csv":
            if res.ok:
                messagebox.showinfo("Xuất CSV thành công", res.message)
            else:
                messagebox.showerror("Xuất CSV thất bại", res.message)
        refresh_state()

    def open_ai_settings() -> None:
        win = ctx.ctk.CTkToplevel(ctx.root)
        win.title("Cài đặt AI (Lưu cục bộ trên máy)")
        win.geometry("430x380")
        win.attributes("-topmost", True)

        preset_frame = ctx.ctk.CTkFrame(win)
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

        ctx.ctk.CTkButton(
            preset_frame, text="Local AI (Ollama)", command=apply_local_preset, width=180
        ).pack(side="left", padx=4, pady=6)
        ctx.ctk.CTkButton(
            preset_frame, text="Gemini (Cloud)", command=apply_gemini_preset, width=180
        ).pack(side="right", padx=4, pady=6)

        ctx.ctk.CTkLabel(
            win, text="API Key (để trống nếu dùng Local AI):", anchor="w"
        ).pack(fill="x", padx=14, pady=(6, 2))
        key_entry = ctx.ctk.CTkEntry(win, show="*")
        key_entry.insert(0, ctx.config.llm_api_key)
        key_entry.pack(fill="x", padx=14, pady=2)

        ctx.ctk.CTkLabel(win, text="Base URL:", anchor="w").pack(
            fill="x", padx=14, pady=(8, 2)
        )
        url_entry = ctx.ctk.CTkEntry(win)
        url_entry.insert(0, ctx.config.llm_base_url)
        url_entry.pack(fill="x", padx=14, pady=2)

        ctx.ctk.CTkLabel(win, text="Model:", anchor="w").pack(
            fill="x", padx=14, pady=(8, 2)
        )
        model_entry = ctx.ctk.CTkEntry(win)
        model_entry.insert(0, ctx.config.llm_model)
        model_entry.pack(fill="x", padx=14, pady=2)

        status_lbl = ctx.ctk.CTkLabel(win, text="", anchor="w", wraplength=390)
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
            ctx.config.llm_api_key = key_entry.get().strip()
            ctx.config.llm_base_url = url_entry.get().strip()
            ctx.config.llm_model = model_entry.get().strip()
            path = save_local_settings(
                ctx.config.llm_api_key, ctx.config.llm_base_url, ctx.config.llm_model
            )
            ctx.append_log(f"Đã lưu cấu hình AI cục bộ tại: {path}")
            win.destroy()

        btn_row = ctx.ctk.CTkFrame(win, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=10)
        ctx.ctk.CTkButton(btn_row, text="Kiểm tra AI", command=on_test, width=150).pack(
            side="left"
        )
        ctx.ctk.CTkButton(btn_row, text="Lưu cấu hình AI", command=on_save, width=220).pack(
            side="right"
        )

    def open_hvac_dialog() -> None:
        from app.hvac_designer import (
            AC_CATALOG,
            AcUnitSpec,
            draw_hvac_table,
            draw_split_ac_1_to_1,
            export_hvac_takeoff,
            find_model_spec,
            get_models_for_btu,
            rotation_from_direction,
        )

        win = ctx.ctk.CTkToplevel(ctx.root)
        win.title("Điều Hòa Cục bộ 1-1")
        win.geometry("420x535")
        win.attributes("-topmost", True)

        def parse_size(raw: str, fallback: tuple[float, float]) -> tuple[float, float]:
            parts = raw.lower().replace("×", "x").split("x")
            if len(parts) == 2:
                try:
                    w, h = float(parts[0].strip()), float(parts[1].strip())
                    if w > 0 and h > 0:
                        return (w, h)
                except ValueError:
                    pass
            return fallback

        def format_code_with_btu(base_code: str, btu: int) -> str:
            prefix = base_code.split("-")[0] if "-" in base_code else base_code
            suffix = f"{btu // 1000}K"
            return f"{prefix}-{suffix}"

        def increment_code(code: str, offset: int) -> str:
            import re

            if offset == 0:
                return code
            m_suffix = re.match(r"^(.*)_(\d+)$", code)
            if m_suffix:
                base, num_str = m_suffix.groups()
                new_num = int(num_str) + offset
                return f"{base}_{new_num:0{len(num_str)}d}"
            m = re.match(r"^([A-Za-z]+)(\d+)(.*)$", code)
            if m:
                prefix, num_str, rest = m.groups()
                new_num = int(num_str) + offset
                return f"{prefix}{new_num:0{len(num_str)}d}{rest}"
            m_end = re.match(r"^(.*?)(\d+)$", code)
            if m_end:
                base, num_str = m_end.groups()
                new_num = int(num_str) + offset
                return f"{base}{new_num:0{len(num_str)}d}"
            return f"{code}_{offset + 1}"

        btu_var = tk.StringVar(value="12000")
        count_var = tk.StringVar(value="1")

        lbl_btu = ctx.ctk.CTkLabel(win, text="1. Công suất (BTU):", anchor="w")
        lbl_model = ctx.ctk.CTkLabel(
            win, text="2. Tên / Mã hiệu máy (đồng bộ theo công suất):", anchor="w"
        )
        lbl_code = ctx.ctk.CTkLabel(win, text="3. Mã máy khởi đầu (tự tăng khi tạo nhiều):", anchor="w")

        model_entry = ctx.ctk.CTkComboBox(
            win, values=[m.model_name for m in get_models_for_btu(12000)]
        )
        code_entry = ctx.ctk.CTkComboBox(
            win,
            values=["AC01-12K", "AC02-12K", "AC03-12K", "ACPK-12K", "ACPN1-12K"],
        )

        size_frame = ctx.ctk.CTkFrame(win, fg_color="transparent")
        ctx.ctk.CTkLabel(size_frame, text="Dàn lạnh (RxS mm):", anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        ctx.ctk.CTkLabel(size_frame, text="Dàn nóng (RxS mm):", anchor="w").grid(
            row=0, column=1, sticky="w"
        )
        dl_size_entry = ctx.ctk.CTkEntry(size_frame, width=185)
        dn_size_entry = ctx.ctk.CTkEntry(size_frame, width=185)
        dl_size_entry.grid(row=1, column=0, padx=(0, 8), pady=2)
        dn_size_entry.grid(row=1, column=1, pady=2)

        batch_frame = ctx.ctk.CTkFrame(win, fg_color="transparent")
        ctx.ctk.CTkLabel(batch_frame, text="4. Số máy:", anchor="w").pack(
            side="left", padx=(0, 6)
        )
        ctx.ctk.CTkOptionMenu(
            batch_frame, values=["1", "2", "3", "4", "5", "6"], variable=count_var, width=68
        ).pack(side="left", padx=(0, 12))
        ctx.ctk.CTkLabel(batch_frame, text="Cao độ DL (m):", anchor="w").pack(
            side="left", padx=(0, 6)
        )
        elev_entry = ctx.ctk.CTkEntry(batch_frame, width=70)
        elev_entry.insert(0, "2.30")
        elev_entry.pack(side="right")

        ac_type_map = {
            "Treo tường (DL)": "indoor",
            "Cassette âm trần (CS)": "cassette",
            "Nối ống gió (OG)": "ducted",
        }
        ac_type_var = tk.StringVar(value="Treo tường (DL)")
        type_row = ctx.ctk.CTkFrame(win, fg_color="transparent")
        type_row.pack(fill="x", padx=14, pady=(2, 2))
        ctx.ctk.CTkLabel(type_row, text="Loại dàn lạnh:", anchor="w").pack(side="left", padx=(0, 8))
        ctx.ctk.CTkOptionMenu(
            type_row, variable=ac_type_var, values=list(ac_type_map.keys()), width=190
        ).pack(side="right")

        def sync_from_btu(choice: str) -> None:
            btu = int(choice)
            models = get_models_for_btu(btu)
            model_names = [m.model_name for m in models]
            model_entry.configure(values=model_names)
            first = models[0]
            model_entry.set(first.model_name)

            k = f"{btu // 1000}K"
            code_values = [f"AC01-{k}", f"AC02-{k}", f"AC03-{k}", f"ACPK-{k}", f"ACPN1-{k}"]
            code_entry.configure(values=code_values)
            code_entry.set(format_code_with_btu(code_entry.get().strip() or "AC01", btu))

            dl_size_entry.delete(0, "end")
            dl_size_entry.insert(0, f"{first.indoor_size[0]:.0f}x{first.indoor_size[1]:.0f}")
            dn_size_entry.delete(0, "end")
            dn_size_entry.insert(0, f"{first.outdoor_size[0]:.0f}x{first.outdoor_size[1]:.0f}")

        def sync_from_model(model_choice: str) -> None:
            for spec in AC_CATALOG:
                if spec.model_name == model_choice:
                    btu_var.set(str(spec.btu))
                    k = f"{spec.btu // 1000}K"
                    code_entry.configure(
                        values=[f"AC01-{k}", f"AC02-{k}", f"AC03-{k}", f"ACPK-{k}", f"ACPN1-{k}"]
                    )
                    code_entry.set(format_code_with_btu(code_entry.get().strip() or "AC01", spec.btu))
                    dl_size_entry.delete(0, "end")
                    dl_size_entry.insert(0, f"{spec.indoor_size[0]:.0f}x{spec.indoor_size[1]:.0f}")
                    dn_size_entry.delete(0, "end")
                    dn_size_entry.insert(0, f"{spec.outdoor_size[0]:.0f}x{spec.outdoor_size[1]:.0f}")
                    break

        btu_menu = ctx.ctk.CTkOptionMenu(
            win,
            values=["9000", "12000", "18000", "24000"],
            variable=btu_var,
            command=sync_from_btu,
        )
        model_entry.configure(command=sync_from_model)

        lbl_btu.pack(fill="x", padx=14, pady=(12, 2))
        btu_menu.pack(fill="x", padx=14, pady=2)
        lbl_model.pack(fill="x", padx=14, pady=(8, 2))
        model_entry.pack(fill="x", padx=14, pady=2)
        lbl_code.pack(fill="x", padx=14, pady=(8, 2))
        code_entry.pack(fill="x", padx=14, pady=2)
        size_frame.pack(fill="x", padx=14, pady=(8, 2))
        batch_frame.pack(fill="x", padx=14, pady=(10, 2))

        sync_from_btu("12000")

        ctx.ctk.CTkLabel(
            win,
            text="Mẹo: Khi đặt Dàn lạnh, kéo chuột chỉ hướng gió thổi ra phòng rồi click. Khi đi ống, click bẻ góc theo tường và nhấn Enter để xong.",
            anchor="w",
            wraplength=390,
            text_color="#9ec5fe",
        ).pack(fill="x", padx=14, pady=(8, 2))

        def on_ai_advise() -> None:
            win.withdraw()
            ctx.root.withdraw()
            ctx.root.update()
            cap = capture_primary_screen()
            ctx.root.deiconify()
            win.deiconify()
            if not cap.ok:
                ctx.append_log(cap.message)
                return
            ctx.latest_screenshot_b64["data"] = cap.image_base64
            adv_btn.configure(state="disabled", text="AI đang xem mặt bằng...")
            ctx.append_log("Đang gửi ảnh mặt bằng để AI đề xuất vị trí lắp đặt điều hòa...")
            cur_state = ctx.cad.get_drawing_state()
            ref_ctx = build_reference_context(store_dir=ctx.current_3dnt_dir())
            ref_section = f"\n\n{ref_ctx}\n" if ref_ctx else ""
            advisor_prompt = (
                "Hãy quan sát kỹ mặt bằng trong ảnh màn hình và chỉ ĐỀ XUẤT NGẮN GỌN phương án "
                "lắp đặt điều hòa (KHÔNG chạy tool nào, để actions=[]). "
                "Mỗi máy chỉ ghi 1 dòng súc tích (mã máy, BTU, vị trí dàn lạnh, hướng gió, dàn nóng, điểm thoát nước)."
                f"{ref_section}\n"
                "CUỐI CÙNG, trong trường 'reasoning', BẮT BUỘC thêm 1 khối JSON đánh dấu tọa độ "
                "tương đối trên ảnh (0.0 đến 1.0, gốc trên-trái) theo đúng mẫu:\n"
                "```json\n"
                '{"units":[{"code":"AC01","btu":12000,"note":"Trên cửa PN, thoát về WC","dl":[0.45,0.35],"blow_dir":[1,0],"dn":[0.15,0.20],"drain":[0.35,0.55]}]}\n'
                "```\n"
                "dl=[x,y] là tâm dàn lạnh, blow_dir=[dx,dy] là hướng thổi gió, "
                "dn=[x,y] là tâm dàn nóng ngoài ban công/logia, drain=[x,y] là điểm thoát nước ngưng."
            )

            def worker() -> None:
                plan = ctx.executor.plan(
                    advisor_prompt,
                    screenshot_b64=cap.image_base64,
                    drawing_state=cur_state,
                )

                def done() -> None:
                    adv_btn.configure(state="normal", text="AI Gợi ý vị trí mặt bằng")
                    units = extract_overlay_units(plan.reasoning)
                    ctx.latest_hvac_overlay["units"] = units
                    clean_text = strip_overlay_json(plan.reasoning)
                    ctx.append_log(f"[AI Tư vấn Điều hòa]:\n{clean_text}")
                    if units:
                        ctx.append_log(f"Đã nhận {len(units)} tọa độ gợi ý — đang mở ảnh đánh dấu trực tiếp trên mặt bằng...")
                        ctx.on_generate_suggestion_image()

                ctx.root.after(0, done)

            threading.Thread(target=worker, daemon=True).start()

        def on_pick_and_draw() -> None:
            if not ctx.cad.is_connected():
                ctx.append_log("Chưa kết nối AutoCAD. Hãy bấm 'Kết nối AutoCAD đang mở' trước.")
                return
            btu = int(btu_var.get())
            model_name = model_entry.get().strip() or get_models_for_btu(btu)[0].model_name
            base_code = code_entry.get().strip() or f"AC01-{btu // 1000}K"
            batch_count = int(count_var.get())
            default_spec = find_model_spec(model_name, btu)
            in_sz = parse_size(dl_size_entry.get(), default_spec.indoor_size)
            out_sz = parse_size(dn_size_entry.get(), default_spec.outdoor_size)
            try:
                elev_m = float(elev_entry.get().strip().replace(",", "."))
            except ValueError:
                elev_m = 2.30
            if elev_m <= 0:
                elev_m = 2.30
            selected_ac_type = ac_type_map.get(ac_type_var.get(), "indoor")
            win.destroy()

            hud = ctx.ctk.CTkToplevel(ctx.root)
            hud.title("Đang chọn điểm AutoCAD")
            hud.geometry("430x75+20+20")
            hud.attributes("-topmost", True)
            hud_var = tk.StringVar(value="")
            ctx.ctk.CTkLabel(
                hud, textvariable=hud_var, font=("Segoe UI", 12, "bold"), text_color="#ffd166"
            ).pack(expand=True, fill="both", padx=12, pady=12)

            ctx.root.iconify()
            hud.update()

            retry_hint = (
                " (do bạn bấm Esc hoặc AutoCAD đang kẹt lệnh dở). "
                "Hãy nhấn Esc trong AutoCAD rồi thử lại."
            )
            def prompt_next_unit(
                next_idx: int,
                cur_btu: int,
                cur_model: str,
                cur_code: str,
                cur_in_sz: tuple[float, float],
                cur_out_sz: tuple[float, float],
            ) -> tuple[bool, int, str, str, tuple[float, float], tuple[float, float]]:
                state: dict[str, object] = {
                    "go": True,
                    "btu": cur_btu,
                    "model": cur_model,
                    "code": increment_code(cur_code, 1),
                    "in_sz": cur_in_sz,
                    "out_sz": cur_out_sz,
                }
                dlg = ctx.ctk.CTkToplevel(ctx.root)
                dlg.title(f"Máy tiếp theo ({next_idx + 1}/{batch_count})")
                dlg.geometry("360x260")
                dlg.attributes("-topmost", True)
                dlg.grab_set()

                n_btu = tk.StringVar(value=str(cur_btu))
                n_model = ctx.ctk.StringVar(value=cur_model)
                n_code = tk.StringVar(value=str(state["code"]))

                ctx.ctk.CTkLabel(
                    dlg,
                    text=f"Chuẩn bị vẽ máy {next_idx + 1}/{batch_count} — đổi nhanh nếu khác phòng:",
                    anchor="w",
                    wraplength=330,
                ).pack(fill="x", padx=14, pady=(12, 6))

                m_menu = ctx.ctk.CTkOptionMenu(
                    dlg,
                    values=[m.model_name for m in get_models_for_btu(cur_btu)],
                    variable=n_model,
                )

                def on_n_btu(val: str) -> None:
                    b = int(val)
                    ms = get_models_for_btu(b)
                    m_menu.configure(values=[m.model_name for m in ms])
                    n_model.set(ms[0].model_name)
                    n_code.set(format_code_with_btu(n_code.get().strip(), b))

                ctx.ctk.CTkOptionMenu(
                    dlg,
                    values=["9000", "12000", "18000", "24000"],
                    variable=n_btu,
                    command=on_n_btu,
                ).pack(fill="x", padx=14, pady=4)
                m_menu.pack(fill="x", padx=14, pady=4)
                ctx.ctk.CTkEntry(dlg, textvariable=n_code).pack(fill="x", padx=14, pady=4)

                def on_next() -> None:
                    b = int(n_btu.get())
                    m = n_model.get().strip() or get_models_for_btu(b)[0].model_name
                    sp = find_model_spec(m, b)
                    state.update(
                        {
                            "go": True,
                            "btu": b,
                            "model": m,
                            "code": n_code.get().strip() or str(state["code"]),
                            "in_sz": sp.indoor_size,
                            "out_sz": sp.outdoor_size,
                        }
                    )
                    dlg.destroy()

                def on_stop() -> None:
                    state["go"] = False
                    dlg.destroy()

                row_b = ctx.ctk.CTkFrame(dlg, fg_color="transparent")
                row_b.pack(fill="x", padx=14, pady=(12, 8))
                ctx.ctk.CTkButton(
                    row_b, text="Dừng & Xuất bảng", command=on_stop, fg_color="#64748b", width=140
                ).pack(side="left")
                ctx.ctk.CTkButton(row_b, text="Vẽ máy tiếp", command=on_next, width=170).pack(
                    side="right"
                )
                dlg.protocol("WM_DELETE_WINDOW", on_stop)
                dlg.wait_window()
                return (
                    bool(state["go"]),
                    int(state["btu"]),  # type: ignore[arg-type]
                    str(state["model"]),
                    str(state["code"]),
                    state["in_sz"],  # type: ignore[return-value]
                    state["out_sz"],  # type: ignore[return-value]
                )

            drawn_items = []
            cur_btu = btu
            cur_model = model_name
            cur_code = base_code
            cur_in_sz = in_sz
            cur_out_sz = out_sz
            try:
                for idx in range(batch_count):
                    unit_code = cur_code
                    tag = f"Máy {idx + 1}/{batch_count} ({unit_code})"

                    hud_var.set(f"{tag} — BƯỚC 1/6: Click vị trí DÀN LẠNH")
                    hud.update()
                    p_in = ctx.cad.pick_point(f"[{unit_code} 1/6] Click vi tri DAN LANH")
                    if p_in is None:
                        ctx.append_log(f"{unit_code}: Chưa lấy được điểm Dàn lạnh" + retry_hint)
                        break

                    hud_var.set(f"{tag} — BƯỚC 2/6: Kéo chuột & click HƯỚNG GIÓ THỔI RA (DL)")
                    hud.update()
                    p_in_dir = ctx.cad.pick_point(
                        f"[{unit_code} 2/6] Click HUONG GIO THOI RA", base_point=p_in
                    )
                    in_rot = (
                        rotation_from_direction(p_in, p_in_dir)
                        if p_in_dir is not None
                        else 0.0
                    )

                    hud_var.set(f"{tag} — BƯỚC 3/6: Click vị trí DÀN NÓNG")
                    hud.update()
                    p_out = ctx.cad.pick_point(f"[{unit_code} 3/6] Click vi tri DAN NONG")
                    if p_out is None:
                        ctx.append_log(f"{unit_code}: Chưa lấy được điểm Dàn nóng" + retry_hint)
                        break

                    hud_var.set(f"{tag} — BƯỚC 4/6: Kéo chuột & click HƯỚNG QUẠT DÀN NÓNG (DN)")
                    hud.update()
                    p_out_dir = ctx.cad.pick_point(
                        f"[{unit_code} 4/6] Click HUONG QUAT DAN NONG", base_point=p_out
                    )
                    out_rot = (
                        rotation_from_direction(p_out, p_out_dir)
                        if p_out_dir is not None
                        else in_rot
                    )

                    hud_var.set(
                        f"{tag} — BƯỚC 5/6: Click bẻ góc ỐNG ĐỒNG (Enter = xong / nối thẳng)"
                    )
                    hud.update()
                    gas_pts = ctx.cad.pick_polyline_points(
                        f"[{unit_code} 5/6] Tuyen ONG DONG", p_in
                    )
                    gas_path = gas_pts if len(gas_pts) >= 2 else None

                    hud_var.set(
                        f"{tag} — BƯỚC 6/6: Click bẻ góc ỐNG NGƯNG (Enter = xong)"
                    )
                    hud.update()
                    drain_pts = ctx.cad.pick_polyline_points(
                        f"[{unit_code} 6/6] Tuyen THOAT NGUNG", p_in
                    )
                    drain_path = drain_pts if len(drain_pts) >= 2 else None
                    p_drain = drain_pts[-1] if len(drain_pts) >= 2 else p_out

                    spec = AcUnitSpec(
                        unit_code=unit_code,
                        model_name=cur_model,
                        btu=cur_btu,
                        indoor_size=cur_in_sz,
                        outdoor_size=cur_out_sz,
                        indoor_rotation=in_rot,
                        outdoor_rotation=out_rot,
                        indoor_elevation_m=elev_m,
                        ac_type=selected_ac_type,
                    )
                    res = draw_split_ac_1_to_1(
                        ctx.cad,
                        spec,
                        p_in,
                        p_out,
                        p_drain,
                        gas_path=gas_path,
                        drain_path=drain_path,
                    )
                    ctx.append_log(res.message)
                    if res.ok:
                        drawn_items.append((spec, res))

                    if idx + 1 < batch_count:
                        go_next, cur_btu, cur_model, cur_code, cur_in_sz, cur_out_sz = (
                            prompt_next_unit(
                                idx + 1, cur_btu, cur_model, cur_code, cur_in_sz, cur_out_sz
                            )
                        )
                        if not go_next:
                            break

                if drawn_items:
                    hud_var.set(
                        "XONG — Click 1 điểm trên bản vẽ để đặt BẢNG THỐNG KÊ (Esc = bỏ qua)"
                    )
                    hud.update()
                    p_tbl = ctx.cad.pick_point("Click vi tri dat BANG THONG KE (Esc de bo qua)")
                    if p_tbl is not None:
                        tbl_res = draw_hvac_table(ctx.cad, p_tbl, drawn_items)
                        ctx.append_log(tbl_res.message)
                    csv_p, json_p = export_hvac_takeoff(
                        drawn_items,
                        ctx.config.resolve_export_dir(),
                        project_slug=ctx.current_project.slug,
                    )
                    ctx.append_log(
                        f"Đã xuất bảng thống kê riêng Điều Hòa ({len(drawn_items)} cụm):\n- {csv_p}\n- {json_p}"
                    )
                refresh_state()
            finally:
                hud.destroy()
                ctx.root.deiconify()
                ctx.root.lift()

        def on_open_ref_store() -> None:
            ref_win = ctx.ctk.CTkToplevel(win)
            ref_win.title("Kho dữ liệu 3DNT (PDF) & 3D (SketchUp)")
            ref_win.geometry("460x390")
            ref_win.attributes("-topmost", True)

            ctx.ctk.CTkLabel(
                ref_win,
                text="Nạp file PDF 3DNT, file 3D (.skp), ảnh render (.png/.jpg) hoặc ghi chú\nđể AI lấy làm căn cứ khi gợi ý vị trí điều hòa:",
                anchor="w",
                justify="left",
            ).pack(fill="x", padx=14, pady=(12, 6))

            note_entry = ctx.ctk.CTkEntry(
                ref_win,
                placeholder_text="Ghi chú nhanh (VD: PN con gái lắp trên cửa sổ, thoát về WC)",
            )
            note_entry.pack(fill="x", padx=14, pady=(0, 6))

            list_box = ctx.ctk.CTkTextbox(ref_win, height=180)
            list_box.pack(fill="both", expand=True, padx=14, pady=4)

            def refresh_list() -> None:
                list_box.delete("1.0", "end")
                items = list_references(store_dir=ctx.current_3dnt_dir())
                if not items:
                    list_box.insert("end", "(Chưa có file tham chiếu nào.)\n")
                    return
                for it in items:
                    note_txt = f" — {it['note']}" if it.get("note") else ""
                    list_box.insert(
                        "end",
                        f"• [{it.get('kind')}] {it.get('name')} ({it.get('size_kb')} KB){note_txt}\n",
                    )

            def pick_files() -> None:
                from tkinter import filedialog

                paths = filedialog.askopenfilenames(
                    title="Chọn file 3DNT PDF / SketchUp / Ảnh 3D",
                    filetypes=[
                        ("Tài liệu 3DNT / SU", "*.pdf *.skp *.png *.jpg *.jpeg *.webp *.txt *.md"),
                        ("Tất cả file", "*.*"),
                    ],
                )
                if not paths:
                    return
                added = add_reference_files(
                    list(paths),
                    note=note_entry.get(),
                    store_dir=ctx.current_3dnt_dir(),
                )
                note_entry.delete(0, "end")
                refresh_list()
                ctx.append_log(f"Đã nạp {len(added)} file vào Kho 3DNT / SU làm căn cứ thiết kế.")

            def clear_all() -> None:
                clear_references(store_dir=ctx.current_3dnt_dir())
                refresh_list()
                ctx.append_log("Đã xóa danh sách file tham chiếu trong Kho 3DNT / SU.")

            row = ctx.ctk.CTkFrame(ref_win, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=(6, 12))
            ctx.ctk.CTkButton(row, text="Thêm file PDF / SU / Ảnh", command=pick_files).pack(
                side="left", fill="x", expand=True, padx=(0, 6)
            )
            ctx.ctk.CTkButton(
                row, text="Xóa kho", command=clear_all, width=82, fg_color="#8b2635", hover_color="#a83244"
            ).pack(side="right")

            refresh_list()

        adv_row = ctx.ctk.CTkFrame(win, fg_color="transparent")
        adv_row.pack(fill="x", padx=14, pady=(8, 4))
        adv_btn = ctx.ctk.CTkButton(
            adv_row,
            text="AI Gợi ý vị trí mặt bằng",
            command=on_ai_advise,
            fg_color="#2b6cb0",
            height=32,
        )
        adv_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctx.ctk.CTkButton(
            adv_row,
            text="Kho 3DNT / SU",
            command=on_open_ref_store,
            fg_color="#0f766e",
            hover_color="#115e59",
            width=120,
            height=32,
        ).pack(side="right")

        ctx.ctk.CTkButton(
            win, text="Chọn điểm trên AutoCAD & Vẽ", command=on_pick_and_draw, height=36
        ).pack(fill="x", padx=14, pady=(4, 12))

    ctx.ctk.CTkButton(
        quick_frame, text="Quét", command=on_capture_screen, width=65
    ).pack(side="left", padx=3, pady=6)
    ctx.ctk.CTkButton(
        quick_frame,
        text="Đếm Block",
        command=lambda: run_quick("count_blocks"),
        width=85,
    ).pack(side="left", padx=3, pady=6)
    ctx.ctk.CTkButton(
        quick_frame,
        text="Điều Hòa",
        command=open_hvac_dialog,
        width=85,
    ).pack(side="left", padx=3, pady=6)
    ctx.ctk.CTkButton(
        quick_frame,
        text="Xuất CSV",
        command=lambda: run_quick("export_takeoff_csv"),
        width=80,
    ).pack(side="left", padx=3, pady=6)
    ctx.ctk.CTkButton(
        quick_frame,
        text="Cài đặt AI",
        command=open_ai_settings,
        width=76,
    ).pack(side="left", padx=2, pady=6)

    def on_export_boq() -> None:
        export_dir = ctx.config.resolve_export_dir()
        proj_name = ctx.current_project.project_name if ctx.current_project else ""
        rooms = ctx.current_project.rooms if ctx.current_project else []
        slug = slugify_name(proj_name) if proj_name.strip() else "boq_report"
        out_path = export_dir / f"{slug}_BOQ.xlsx"
        res = export_boq_xlsx(ctx.cad, rooms, out_path, project_name=proj_name)
        ctx.append_log(res.message)
        if res.ok:
            messagebox.showinfo("Xuất BOQ thành công", res.message)
        else:
            messagebox.showerror("Xuất BOQ thất bại", res.message)
        refresh_state()

    ctx.ctk.CTkButton(
        quick_frame,
        text="Xuất BOQ",
        command=on_export_boq,
        width=76,
    ).pack(side="left", padx=2, pady=6)

    def on_qa_iso() -> None:
        res = check_drawing_against_iso(ctx.cad, ctx.company_iso_dir)
        ctx.append_log(res.message)
        if res.ok:
            messagebox.showinfo("QA ISO đạt chuẩn", res.message)
        else:
            messagebox.showwarning("Kết quả QA ISO", res.message)

    ctx.ctk.CTkButton(
        quick_frame,
        text="QA ISO",
        command=on_qa_iso,
        width=66,
        fg_color="#0f766e",
        hover_color="#115e59",
    ).pack(side="left", padx=2, pady=6)


    # Register cross-tab hooks on shared context
    ctx.refresh_state = refresh_state
