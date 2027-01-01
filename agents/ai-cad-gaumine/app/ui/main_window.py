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
from app.cad_bridge.ipc_doctor import run_ipc_doctor
from app.config import AppConfig
from app.project import ProjectData, resolve_projects_dir
from app.screen_context.reference_store import (
    add_reference_files,
    clear_references,
    import_iso_from_dwg,
    list_references,
)
from app.screen_context.suggestion_card import render_suggestion_preview
from app.updater import install_autocad_bundle, launch_autocad, update_from_github

from .context import UiContext
from .tab_3dnt import build_3dnt_tab
from .tab_concept import build_concept_tab
from .tab_detail import build_detail_tab
from .tab_survey import build_survey_tab


def launch_app(cad: CadAdapter, config: AppConfig) -> None:
    import customtkinter as ctk  # type: ignore[import-untyped]

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    executor = AgentExecutor(cad=cad, config=config)
    latest_screenshot_b64: dict[str, str | None] = {"data": None}
    latest_hvac_overlay: dict[str, list[dict]] = {"units": []}

    root = ctk.CTk()
    root.title(f"{config.app_name} v{config.version}")
    root.geometry("540x780")
    root.minsize(500, 700)
    root.configure(fg_color="#0f172a")
    root.attributes("-topmost", config.always_on_top)

    # --- Row 1: Top Status Bar ---
    top_frame = ctk.CTkFrame(root, fg_color="#1e293b", corner_radius=10, border_width=1, border_color="#334155")
    top_frame.pack(fill="x", padx=12, pady=(10, 4))

    status_dot = ctk.CTkLabel(
        top_frame, text="●", width=16, text_color="#f59e0b", font=("", 14, "bold")
    )
    status_dot.pack(side="left", padx=(10, 2), pady=6)

    status_var = tk.StringVar(value="Chưa kết nối AutoCAD")
    status_label = ctk.CTkLabel(
        top_frame, textvariable=status_var, anchor="w", font=("", 12, "bold"), text_color="#e2e8f0"
    )
    status_label.pack(side="left", padx=(2, 8), pady=6, expand=True, fill="x")

    def toggle_topmost() -> None:
        root.attributes("-topmost", bool(topmost_var.get()))

    def on_quick_connect() -> None:
        conn_res = cad.connect()
        ctx.append_log(conn_res.message)
        ctx.refresh_state()
        if not conn_res.ok:
            messagebox.showwarning("Chưa kết nối được AutoCAD", conn_res.message)

    topmost_var = tk.BooleanVar(value=config.always_on_top)
    topmost_sw = ctk.CTkSwitch(
        top_frame, text="Ghim", variable=topmost_var, command=toggle_topmost, width=56
    )
    topmost_sw.pack(side="right", padx=(4, 10), pady=6)

    ctk.CTkButton(
        top_frame,
        text="Kết nối",
        command=on_quick_connect,
        width=66,
        height=24,
        corner_radius=6,
        fg_color="#0f766e",
        hover_color="#115e59",
        font=("", 11, "bold"),
    ).pack(side="right", padx=(2, 4), pady=6)

    # --- Row 2: System Action Bar (3 equal columns, never clips) ---
    sys_frame = ctk.CTkFrame(root, fg_color="transparent")
    sys_frame.pack(fill="x", padx=12, pady=(2, 4))
    for col in range(3):
        sys_frame.grid_columnconfigure(col, weight=1, uniform="sysbtn")

    def on_open_cad() -> None:
        res = launch_autocad()
        append_log(res.message)
        if not res.ok:
            messagebox.showerror("Không mở được AutoCAD", res.message)

    open_cad_btn = ctk.CTkButton(
        sys_frame,
        text="Mở AutoCAD",
        command=on_open_cad,
        height=30,
        corner_radius=8,
        fg_color="#2563eb",
        hover_color="#1d4ed8",
    )
    open_cad_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4))

    def open_setup_dialog() -> None:
        win = ctk.CTkToplevel(root)
        win.title("Cài đặt & Thiết lập ban đầu")
        win.geometry("460x320")
        win.attributes("-topmost", True)

        ctk.CTkLabel(
            win,
            text="Thiết lập ban đầu (dùng 1 lần)",
            font=("", 14, "bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 8))

        # --- Section 1: Kho ISO công ty ---
        iso_card = ctk.CTkFrame(win, fg_color="#1e293b", corner_radius=8)
        iso_card.pack(fill="x", padx=16, pady=(0, 8))

        iso_status_var = tk.StringVar()

        def _refresh_iso_label() -> None:
            cnt = len(list_references(ctx.company_iso_dir))
            iso_status_var.set(f"Kho ISO công ty: {cnt} tài liệu")

        _refresh_iso_label()
        ctk.CTkLabel(iso_card, textvariable=iso_status_var, anchor="w", font=("", 12, "bold")).pack(
            fill="x", padx=12, pady=(8, 4)
        )
        iso_btns = ctk.CTkFrame(iso_card, fg_color="transparent")
        iso_btns.pack(fill="x", padx=12, pady=(0, 10))

        def _load_iso() -> None:
            from tkinter import filedialog

            paths = filedialog.askopenfilenames(
                title="Chọn file bộ ISO công ty (.dwg / .pdf / .txt / .md)",
                filetypes=[("ISO / Quy chuẩn", "*.dwg *.pdf *.txt *.md *.png *.jpg *.jpeg *.webp"), ("Tất cả file", "*.*")],
                parent=win,
            )
            if not paths:
                return
            normal_paths: list[str] = []
            messages: list[str] = []
            for p in paths:
                if str(p).lower().endswith(".dwg"):
                    ok, msg = import_iso_from_dwg(p, cad=cad, iso_dir=ctx.company_iso_dir)
                    messages.append(msg)
                    append_log(msg)
                    if not ok:
                        messagebox.showwarning("Chưa trích được ISO .dwg", msg, parent=win)
                else:
                    normal_paths.append(p)
            if normal_paths:
                added = add_reference_files(normal_paths, note="ISO công ty", store_dir=ctx.company_iso_dir)
                msg = f"Đã nạp {len(added)} tài liệu ISO công ty làm quy chuẩn Concept."
                messages.append(msg)
                append_log(msg)
            _refresh_iso_label()
            if messages:
                messagebox.showinfo("Kho ISO công ty", "\n\n".join(messages), parent=win)

        def _open_iso_dir() -> None:
            import os

            ctx.company_iso_dir.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(str(ctx.company_iso_dir))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(ctx.company_iso_dir)])

        def _clear_iso() -> None:
            if messagebox.askyesno("Xóa kho ISO", "Xóa toàn bộ tài liệu trong kho ISO công ty?", parent=win):
                clear_references(ctx.company_iso_dir)
                _refresh_iso_label()
                append_log("Đã xóa kho ISO công ty.")

        ctk.CTkButton(iso_btns, text="Nạp ISO", command=_load_iso, width=96, height=28, fg_color="#2563eb").pack(side="left", padx=(0, 6))
        ctk.CTkButton(iso_btns, text="Mở thư mục", command=_open_iso_dir, width=96, height=28, fg_color="#334155").pack(side="left", padx=(0, 6))
        ctk.CTkButton(iso_btns, text="Xóa kho", command=_clear_iso, width=78, height=28, fg_color="#8b2635").pack(side="left")

        # --- Section 2: Plugin AutoCAD ---
        plug_card = ctk.CTkFrame(win, fg_color="#1e293b", corner_radius=8)
        plug_card.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkLabel(plug_card, text="AutoCAD 2027 Plugin (.bundle IPC)", anchor="w", font=("", 12, "bold")).pack(
            fill="x", padx=12, pady=(8, 4)
        )

        def _install_plugin() -> None:
            inst_btn.configure(state="disabled", text="Đang cài...")
            append_log("Đang build và cài đặt Plugin AutoCAD 2027 (.bundle)...")

            def worker() -> None:
                res = install_autocad_bundle()

                def finish() -> None:
                    inst_btn.configure(state="normal", text="Cài Plugin")
                    append_log(res.message)
                    if res.ok:
                        messagebox.showinfo("Cài Plugin hoàn tất", res.message, parent=win)
                    else:
                        messagebox.showerror("Chưa cài được Plugin", res.message, parent=win)

                root.after(0, finish)

            threading.Thread(target=worker, daemon=True).start()

        def _run_doctor() -> None:
            report = run_ipc_doctor(cad)
            text = report.format_report()
            append_log(text)
            if report.ok:
                messagebox.showinfo("IPC Doctor", text, parent=win)
            else:
                messagebox.showwarning("IPC Doctor — Cần xử lý", text, parent=win)

        plug_btns = ctk.CTkFrame(plug_card, fg_color="transparent")
        plug_btns.pack(fill="x", padx=12, pady=(0, 10))
        inst_btn = ctk.CTkButton(plug_btns, text="Cài Plugin", command=_install_plugin, width=120, height=28, fg_color="#0f766e")
        inst_btn.pack(side="left", padx=(0, 8))
        ctk.CTkButton(plug_btns, text="Kiểm tra (Doctor)", command=_run_doctor, width=140, height=28, fg_color="#334155").pack(side="left")

        # --- Section 3: Environment paths ---
        info_txt = (
            f"Python: {sys.executable}\n"
            f"Thư mục xuất: {config.resolve_export_dir()}\n"
            f"Kho ISO: {ctx.company_iso_dir}"
        )
        ctk.CTkLabel(win, text=info_txt, anchor="w", justify="left", text_color="#94a3b8", font=("", 11)).pack(
            fill="x", padx=16, pady=(2, 10)
        )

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
        sys_frame,
        text="Cập nhật",
        command=on_update_app,
        height=30,
        corner_radius=8,
        fg_color="#334155",
        hover_color="#475569",
    )
    update_btn.grid(row=0, column=1, sticky="ew", padx=4)

    ctk.CTkButton(
        sys_frame,
        text="Cài đặt",
        command=open_setup_dialog,
        height=30,
        corner_radius=8,
        fg_color="#475569",
        hover_color="#64748b",
    ).grid(row=0, column=2, sticky="ew", padx=(4, 0))

    # --- 4-Stage Studio Workflow Tabs ---
    current_project = ProjectData(project_name="Du an moi")
    projects_dir = resolve_projects_dir(config)

    workflow_tabs = ctk.CTkTabview(
        root,
        height=344,
        corner_radius=10,
        fg_color="#1e293b",
        border_width=1,
        border_color="#334155",
        segmented_button_fg_color="#0f172a",
        segmented_button_selected_color="#2563eb",
        segmented_button_selected_hover_color="#1d4ed8",
        segmented_button_unselected_color="#1e293b",
        segmented_button_unselected_hover_color="#334155",
    )
    workflow_tabs.pack(fill="x", padx=12, pady=(4, 2))
    tab_survey = workflow_tabs.add("1. Hiện trạng")
    tab_concept = workflow_tabs.add("2. Concept")
    tab_3dnt = workflow_tabs.add("3. 3DNT")
    tab_detail = workflow_tabs.add("4. Hồ sơ CAD")
    workflow_tabs.set("1. Hiện trạng")

    company_iso_dir = Path(__file__).resolve().parent.parent.parent / "data" / "company_iso"
    ctx = UiContext(
        root=root,
        ctk=ctk,
        cad=cad,
        config=config,
        executor=executor,
        status_var=status_var,
        workflow_tabs=workflow_tabs,
        status_dot=status_dot,
        current_project=current_project,
        projects_dir=projects_dir,
        company_iso_dir=company_iso_dir,
        latest_screenshot_b64=latest_screenshot_b64,
        latest_hvac_overlay=latest_hvac_overlay,
    )

    # --- Prompt Box ---
    ctk.CTkLabel(tab_detail, text="Yêu cầu kỹ thuật (Tiếng Việt / CAD):", anchor="w").pack(
        fill="x", padx=6, pady=(6, 2)
    )
    prompt_box = ctk.CTkTextbox(tab_detail, height=82)
    prompt_box.pack(fill="x", padx=6, pady=4)
    ctx.prompt_box = prompt_box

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
                ctx.refresh_state()

            root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    run_btn = ctk.CTkButton(
        tab_detail, text="Phân tích & Thực thi trên AutoCAD", command=on_run_prompt, height=36
    )
    run_btn.pack(fill="x", padx=6, pady=4)

    # --- Execution Log ---
    log_header = ctk.CTkFrame(root, fg_color="transparent")
    log_header.pack(fill="x", padx=12, pady=(6, 2))
    ctk.CTkLabel(log_header, text="Nhật ký thực thi:", anchor="w").pack(
        side="left", fill="x", expand=True
    )

    def on_generate_suggestion_image() -> None:
        from PIL import Image  # type: ignore[import-untyped]

        text = log_box.get("1.0", "end").strip()
        try:
            out_dir = config.resolve_export_dir()
            out_path = out_dir / "AI_GAUMINE_GOI_Y_VI_TRI.png"
            render_suggestion_preview(
                log_text=text,
                output_path=out_path,
                screenshot_b64=latest_screenshot_b64.get("data"),
                overlay_units=latest_hvac_overlay.get("units") or None,
            )
            append_log(f"Đã tạo ảnh gợi ý vị trí:\n- {out_path}")

            preview = ctk.CTkToplevel(root)
            preview.title("Ảnh gợi ý vị trí — AI CAD Gaumine")
            preview.geometry("820x640")
            preview.attributes("-topmost", True)

            pil_img = Image.open(out_path)
            max_w, max_h = 780, 540
            scale = min(max_w / pil_img.width, max_h / pil_img.height, 1.0)
            disp_size = (max(1, int(pil_img.width * scale)), max(1, int(pil_img.height * scale)))
            ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=disp_size)
            img_label = ctk.CTkLabel(preview, image=ctk_img, text="")
            img_label.image = ctk_img  # type: ignore[attr-defined]
            img_label.pack(padx=14, pady=(12, 8), expand=True)

            btn_row = ctk.CTkFrame(preview, fg_color="transparent")
            btn_row.pack(fill="x", padx=14, pady=(0, 12))

            def open_file() -> None:
                import os

                if sys.platform == "win32":
                    os.startfile(str(out_path))  # type: ignore[attr-defined]
                else:
                    subprocess.Popen(["xdg-open", str(out_path)])

            ctk.CTkButton(btn_row, text="Mở file ảnh", command=open_file, width=120).pack(
                side="left", padx=(0, 8)
            )
            ctk.CTkLabel(btn_row, text=str(out_path), anchor="w").pack(
                side="left", fill="x", expand=True
            )
            ctk.CTkButton(
                btn_row, text="Đóng", command=preview.destroy, width=80, fg_color="#3b4252"
            ).pack(side="right")
        except Exception as exc:  # noqa: BLE001
            err_msg = f"Không tạo được ảnh gợi ý: {exc}"
            append_log(err_msg)
            messagebox.showerror("Lỗi tạo ảnh", err_msg)

    ctk.CTkButton(
        log_header,
        text="Xóa log",
        command=lambda: log_box.delete("1.0", "end"),
        width=66,
        height=26,
        corner_radius=6,
        fg_color="#334155",
        hover_color="#475569",
    ).pack(side="right", padx=(0, 6))
    ctk.CTkButton(
        log_header,
        text="Tạo ảnh gợi ý",
        command=on_generate_suggestion_image,
        width=112,
        height=26,
        corner_radius=6,
        fg_color="#0f766e",
        hover_color="#115e59",
    ).pack(side="right")

    log_box = ctk.CTkTextbox(
        root,
        fg_color="#0b1120",
        border_width=1,
        border_color="#1e293b",
        corner_radius=8,
        text_color="#cbd5e1",
    )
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
        ctx.refresh_state()

    ctx.append_log = append_log
    ctx.on_generate_suggestion_image = on_generate_suggestion_image

    build_survey_tab(tab_survey, ctx)
    build_concept_tab(tab_concept, ctx)
    build_3dnt_tab(tab_3dnt, ctx)
    build_detail_tab(tab_detail, ctx)

    root.after(150, deferred_connect)
    root.mainloop()
