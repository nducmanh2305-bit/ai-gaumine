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
from app.concept import (
    ConceptPackage,
    build_concept_prompt,
    copy_concept_swatches,
    delete_concept_package,
    diff_concept_packages,
    export_concept_pdf,
    list_concept_packages,
    next_version_label,
    parse_concept_reply,
    render_concept_board,
    save_concept_package,
)
from app.project import (
    ProjectData,
    RoomMeasurement,
    VIDEO_EXTENSIONS,
    build_sketch_prompt,
    check_drawing_against_iso,
    draw_survey_floorplan,
    encode_image_file_b64,
    export_survey_report,
    import_site_photos,
    import_site_video,
    list_projects,
    load_project,
    parse_sketch_rooms,
    project_dir,
    resolve_projects_dir,
    save_project,
    slugify_name,
)
from app.screen_context import capture_primary_screen, save_capture_to_dir
from app.screen_context.reference_store import (
    add_reference_files,
    build_reference_context,
    clear_references,
    export_3dnt_brief,
    extract_pdf_page_images,
    import_iso_from_dwg,
    list_references,
    remove_reference_file,
)
from app.screen_context.suggestion_card import (
    extract_overlay_units,
    render_suggestion_preview,
    strip_overlay_json,
)
from app.updater import install_autocad_bundle, launch_autocad, update_from_github


def launch_app(cad: CadAdapter, config: AppConfig) -> None:
    import customtkinter as ctk  # type: ignore[import-untyped]

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    executor = AgentExecutor(cad=cad, config=config)
    latest_screenshot_b64: dict[str, str | None] = {"data": None}
    latest_hvac_overlay: dict[str, list[dict]] = {"units": []}

    root = ctk.CTk()
    root.title(f"{config.app_name} v{config.version}")
    root.geometry("520x770")
    root.minsize(480, 690)
    root.attributes("-topmost", config.always_on_top)

    # --- Row 1: Top Status Bar ---
    top_frame = ctk.CTkFrame(root)
    top_frame.pack(fill="x", padx=12, pady=(12, 4))

    status_var = tk.StringVar(value="Chưa kết nối AutoCAD")
    status_label = ctk.CTkLabel(
        top_frame, textvariable=status_var, anchor="w", font=("", 12, "bold")
    )
    status_label.pack(side="left", padx=10, pady=7, expand=True, fill="x")

    def toggle_topmost() -> None:
        root.attributes("-topmost", bool(topmost_var.get()))

    topmost_var = tk.BooleanVar(value=config.always_on_top)
    topmost_sw = ctk.CTkSwitch(
        top_frame, text="Ghim", variable=topmost_var, command=toggle_topmost, width=60
    )
    topmost_sw.pack(side="right", padx=(4, 10), pady=7)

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
        height=32,
        fg_color="#1d4e89",
        hover_color="#163b66",
    )
    open_cad_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4))

    def on_install_plugin() -> None:
        plugin_btn.configure(state="disabled", text="Đang cài...")
        append_log("Đang build và cài đặt Plugin AutoCAD 2027 (.bundle)...")

        def worker() -> None:
            res = install_autocad_bundle()

            def finish() -> None:
                plugin_btn.configure(state="normal", text="Cài Plugin")
                append_log(res.message)
                if res.ok:
                    messagebox.showinfo("Cài Plugin hoàn tất", res.message)
                else:
                    messagebox.showerror("Chưa cài được Plugin", res.message)

            root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    plugin_btn = ctk.CTkButton(
        sys_frame,
        text="Cài Plugin",
        command=on_install_plugin,
        height=32,
        fg_color="#2d6a4f",
        hover_color="#1b4332",
    )
    plugin_btn.grid(row=0, column=1, sticky="ew", padx=4)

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
        height=32,
        fg_color="#3b4252",
        hover_color="#4c566a",
    )
    update_btn.grid(row=0, column=2, sticky="ew", padx=(4, 0))

    # --- 4-Stage Studio Workflow Tabs ---
    current_project = ProjectData(project_name="Du an moi")
    projects_dir = resolve_projects_dir(config)

    workflow_tabs = ctk.CTkTabview(root, height=340)
    workflow_tabs.pack(fill="x", padx=12, pady=(4, 2))
    tab_survey = workflow_tabs.add("1. Hiện trạng")
    tab_concept = workflow_tabs.add("2. Concept")
    tab_3dnt = workflow_tabs.add("3. 3DNT")
    tab_detail = workflow_tabs.add("4. Hồ sơ CAD")
    workflow_tabs.set("1. Hiện trạng")

    # ---- TAB 1: HIỆN TRẠNG & ĐO ĐẠC -> MẶT BẰNG CAD ----
    p_row = ctk.CTkFrame(tab_survey, fg_color="transparent")
    p_row.pack(fill="x", padx=6, pady=(4, 2))
    proj_name_entry = ctk.CTkEntry(p_row, placeholder_text="Tên dự án / công trình")
    proj_name_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
    client_entry = ctk.CTkEntry(p_row, placeholder_text="Khách hàng", width=150)
    client_entry.pack(side="right")

    rm_row = ctk.CTkFrame(tab_survey, fg_color="transparent")
    rm_row.pack(fill="x", padx=6, pady=(4, 2))
    rm_name_e = ctk.CTkEntry(rm_row, placeholder_text="Tên phòng", width=115)
    rm_name_e.pack(side="left", padx=(0, 3))
    rm_len_e = ctk.CTkEntry(rm_row, placeholder_text="Dài mm", width=70)
    rm_len_e.pack(side="left", padx=2)
    rm_wid_e = ctk.CTkEntry(rm_row, placeholder_text="Rộng mm", width=70)
    rm_wid_e.pack(side="left", padx=2)
    rm_h_e = ctk.CTkEntry(rm_row, placeholder_text="Cao", width=55)
    rm_h_e.insert(0, "3000")
    rm_h_e.pack(side="left", padx=2)
    rm_note_e = ctk.CTkEntry(rm_row, placeholder_text="Cửa đi/cửa sổ/hộp KT/cột/dầm")
    rm_note_e.pack(side="left", fill="x", expand=True, padx=(2, 0))

    rm_opts_row = ctk.CTkFrame(tab_survey, fg_color="transparent")
    rm_opts_row.pack(fill="x", padx=6, pady=(2, 2))
    ctk.CTkLabel(rm_opts_row, text="Tường:", width=40, anchor="w").pack(side="left")
    wall_var = tk.StringVar(value="110")
    ctk.CTkOptionMenu(rm_opts_row, variable=wall_var, values=["110", "220"], width=58, height=26).pack(side="left", padx=(0, 4))
    ctk.CTkLabel(rm_opts_row, text="Ghép:", width=34, anchor="w").pack(side="left")
    attach_map = {"Phải": "RIGHT", "Trái": "LEFT", "Trên": "TOP", "Dưới": "BOTTOM"}
    attach_var = tk.StringVar(value="Phải")
    ctk.CTkOptionMenu(rm_opts_row, variable=attach_var, values=list(attach_map.keys()), width=60, height=26).pack(side="left", padx=(0, 4))
    ctk.CTkLabel(rm_opts_row, text="Cửa:", width=28, anchor="w").pack(side="left")
    door_edge_var = tk.StringVar(value="Dưới")
    ctk.CTkOptionMenu(rm_opts_row, variable=door_edge_var, values=list(attach_map.keys()), width=58, height=26).pack(side="left", padx=(0, 4))
    ctk.CTkLabel(rm_opts_row, text="Sổ:", width=22, anchor="w").pack(side="left")
    window_edge_var = tk.StringVar(value="Trên")
    ctk.CTkOptionMenu(rm_opts_row, variable=window_edge_var, values=list(attach_map.keys()), width=58, height=26).pack(side="left", padx=(0, 4))

    def on_read_sketch() -> None:
        from tkinter import filedialog

        path = filedialog.askopenfilename(
            title="Chọn ảnh chụp phác thảo tay",
            filetypes=[("Ảnh phác thảo", "*.jpg *.jpeg *.png *.webp *.bmp"), ("Tất cả file", "*.*")],
        )
        if not path:
            return
        try:
            sketch_b64 = encode_image_file_b64(path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Lỗi đọc ảnh", f"Không mở được ảnh phác thảo: {exc}")
            return
        sketch_btn.configure(state="disabled", text="Đang đọc...")
        append_log(f"Đang gửi ảnh phác thảo '{Path(path).name}' để AI đọc số đo phòng...")
        cur_state = cad.get_drawing_state()

        def worker() -> None:
            plan = executor.plan(
                build_sketch_prompt(),
                screenshot_b64=sketch_b64,
                drawing_state=cur_state,
            )

            def finish() -> None:
                sketch_btn.configure(state="normal", text="Đọc phác thảo")
                parsed = parse_sketch_rooms(plan.reasoning)
                if not parsed:
                    msg = (
                        "AI chưa trích được bảng số đo từ ảnh phác thảo. "
                        "Hãy kiểm tra Cài đặt AI (model có hỗ trợ ảnh) hoặc nhập phòng thủ công."
                    )
                    append_log(msg)
                    messagebox.showwarning("Chưa đọc được phác thảo", msg)
                    return
                if current_project.rooms:
                    choice = messagebox.askyesnocancel(
                        "Thay thế hay Cộng thêm?",
                        f"AI đọc được {len(parsed)} phòng mới (đang có {len(current_project.rooms)} phòng).\n\n"
                        "• Chọn YES = Thay thế toàn bộ danh sách cũ\n"
                        "• Chọn NO = Cộng thêm vào cuối danh sách\n"
                        "• Chọn Cancel = Hủy bỏ",
                    )
                    if choice is None:
                        append_log("Đã hủy nhập phòng từ ảnh phác thảo.")
                        return
                    if choice:
                        current_project.rooms = parsed
                        action_lbl = "Thay thế bằng"
                    else:
                        current_project.rooms.extend(parsed)
                        action_lbl = "Cộng thêm"
                else:
                    current_project.rooms.extend(parsed)
                    action_lbl = "Đã đọc"
                _reset_room_form()
                refresh_rooms_box()
                append_log(f"{action_lbl} {len(parsed)} phòng từ ảnh phác thảo — bạn rà lại số đo rồi bấm 'Dựng mặt bằng hiện trạng CAD'.")

            root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    sketch_btn = ctk.CTkButton(
        rm_opts_row,
        text="Đọc phác thảo",
        command=on_read_sketch,
        height=26,
        width=92,
        fg_color="#2b6cb0",
        hover_color="#1d4e89",
    )
    sketch_btn.pack(side="right")

    rooms_box = ctk.CTkTextbox(tab_survey, height=84)
    rooms_box.pack(fill="x", padx=6, pady=(4, 2))

    editing_room_idx: dict[str, int | None] = {"i": None}
    room_pick_var = tk.StringVar(value="(Chưa có phòng)")
    room_pick_row = ctk.CTkFrame(tab_survey, fg_color="transparent")
    room_pick_row.pack(fill="x", padx=6, pady=(0, 3))
    room_pick_menu = ctk.CTkOptionMenu(
        room_pick_row,
        variable=room_pick_var,
        values=["(Chưa có phòng)"],
        height=26,
        state="disabled",
    )
    room_pick_menu.pack(side="left", fill="x", expand=True, padx=(0, 4))

    def _selected_room_index() -> int | None:
        val = room_pick_var.get().strip()
        if not val or val.startswith("("):
            return None
        try:
            idx = int(val.split(".", 1)[0]) - 1
        except ValueError:
            return None
        return idx if 0 <= idx < len(current_project.rooms) else None

    def _reset_room_form() -> None:
        editing_room_idx["i"] = None
        add_room_btn.configure(text="+ Thêm phòng", fg_color="#1f6aa5")
        rm_name_e.delete(0, "end")
        rm_len_e.delete(0, "end")
        rm_wid_e.delete(0, "end")
        rm_note_e.delete(0, "end")

    def sync_project_fields() -> None:
        p_name = proj_name_entry.get().strip()
        if p_name:
            current_project.project_name = p_name
        current_project.client_name = client_entry.get().strip()

    def refresh_rooms_box() -> None:
        rooms_box.delete("1.0", "end")
        if not current_project.rooms:
            rooms_box.insert("end", "(Chưa có phòng nào. Nhập thông số hoặc bấm 'Đọc phác thảo'.)\n")
            room_pick_menu.configure(values=["(Chưa có phòng)"], state="disabled")
            room_pick_var.set("(Chưa có phòng)")
        else:
            total = sum(r.area_m2 for r in current_project.rooms)
            pick_labels: list[str] = []
            for idx, r in enumerate(current_project.rooms, start=1):
                note_txt = f" | {r.note}" if r.note else ""
                pos_txt = f"T{r.wall_mm:.0f}•{r.attach_dir}" if idx > 1 else f"T{r.wall_mm:.0f}"
                rooms_box.insert(
                    "end",
                    f"{idx}. {r.name}: {r.length_mm:.0f}×{r.width_mm:.0f}×{r.height_mm:.0f} ({r.area_m2:.1f}m²) [{pos_txt}]{note_txt}\n",
                )
                pick_labels.append(f"{idx}. {r.name}")
            rooms_box.insert("end", f"→ Tổng: {total:.1f} m² | Ảnh hiện trạng: {len(current_project.site_photos)} file\n")
            cur_val = room_pick_var.get()
            room_pick_menu.configure(values=pick_labels, state="normal")
            room_pick_var.set(cur_val if cur_val in pick_labels else pick_labels[-1])

    def on_add_room() -> None:
        edit_i = editing_room_idx["i"]
        fallback_num = (edit_i + 1) if edit_i is not None else (len(current_project.rooms) + 1)
        name = rm_name_e.get().strip() or f"Phòng {fallback_num}"
        try:
            length = float(rm_len_e.get().strip())
            width = float(rm_wid_e.get().strip())
            height = float(rm_h_e.get().strip() or 3000.0)
        except ValueError:
            messagebox.showwarning("Sai định dạng số", "Dài, Rộng, Cao phải là số (đơn vị mm).")
            return
        if length <= 0 or width <= 0:
            messagebox.showwarning("Sai kích thước", "Chiều Dài và Rộng phải lớn hơn 0.")
            return
        room_obj = RoomMeasurement(
            name=name,
            length_mm=length,
            width_mm=width,
            height_mm=height,
            note=rm_note_e.get().strip(),
            wall_mm=float(wall_var.get() or 110.0),
            attach_dir=attach_map.get(attach_var.get(), "RIGHT"),
            door_edge=attach_map.get(door_edge_var.get(), "BOTTOM"),
            window_edge=attach_map.get(window_edge_var.get(), "TOP"),
        )
        if edit_i is not None and 0 <= edit_i < len(current_project.rooms):
            current_project.rooms[edit_i] = room_obj
            append_log(f"Đã cập nhật phòng #{edit_i + 1}: {room_obj.name}.")
        else:
            current_project.rooms.append(room_obj)
        _reset_room_form()
        refresh_rooms_box()

    def on_edit_room() -> None:
        idx = _selected_room_index()
        if idx is None:
            messagebox.showinfo("Chưa chọn phòng", "Hãy chọn 1 phòng trong danh sách để sửa.")
            return
        r = current_project.rooms[idx]
        rm_name_e.delete(0, "end")
        rm_name_e.insert(0, r.name)
        rm_len_e.delete(0, "end")
        rm_len_e.insert(0, f"{r.length_mm:g}")
        rm_wid_e.delete(0, "end")
        rm_wid_e.insert(0, f"{r.width_mm:g}")
        rm_h_e.delete(0, "end")
        rm_h_e.insert(0, f"{r.height_mm:g}")
        rm_note_e.delete(0, "end")
        rm_note_e.insert(0, r.note)
        wall_var.set("220" if r.wall_mm >= 180 else "110")
        inv_attach = {v: k for k, v in attach_map.items()}
        attach_var.set(inv_attach.get(r.attach_dir, "Phải"))
        door_edge_var.set(inv_attach.get(r.door_edge, "Dưới"))
        window_edge_var.set(inv_attach.get(r.window_edge, "Trên"))
        editing_room_idx["i"] = idx
        add_room_btn.configure(text="Lưu sửa", fg_color="#d97706")

    def on_delete_one_room() -> None:
        idx = _selected_room_index()
        if idx is None:
            messagebox.showinfo("Chưa chọn phòng", "Hãy chọn 1 phòng trong danh sách để xóa.")
            return
        removed = current_project.rooms.pop(idx)
        _reset_room_form()
        refresh_rooms_box()
        append_log(f"Đã xóa phòng #{idx + 1}: {removed.name}.")

    def on_clear_rooms() -> None:
        if not current_project.rooms:
            return
        if not messagebox.askyesno("Xóa hết phòng?", f"Xóa toàn bộ {len(current_project.rooms)} phòng khỏi danh sách?"):
            return
        current_project.rooms.clear()
        _reset_room_form()
        refresh_rooms_box()

    def _move_room(delta: int) -> None:
        idx = _selected_room_index()
        if idx is None:
            return
        new_idx = idx + delta
        if not (0 <= new_idx < len(current_project.rooms)):
            return
        rooms = current_project.rooms
        rooms[idx], rooms[new_idx] = rooms[new_idx], rooms[idx]
        _reset_room_form()
        refresh_rooms_box()
        room_pick_var.set(f"{new_idx + 1}. {rooms[new_idx].name}")
        append_log(f"Đã chuyển '{rooms[new_idx].name}' sang vị trí #{new_idx + 1}.")

    ctk.CTkButton(room_pick_row, text="↑", command=lambda: _move_room(-1), width=28, height=26, fg_color="#3b4252").pack(side="left", padx=1)
    ctk.CTkButton(room_pick_row, text="↓", command=lambda: _move_room(1), width=28, height=26, fg_color="#3b4252").pack(side="left", padx=1)
    ctk.CTkButton(room_pick_row, text="Sửa", command=on_edit_room, width=48, height=26, fg_color="#d97706", hover_color="#b45309").pack(side="left", padx=2)
    ctk.CTkButton(room_pick_row, text="Xóa 1", command=on_delete_one_room, width=52, height=26, fg_color="#8b2635", hover_color="#a83244").pack(side="left", padx=2)
    ctk.CTkButton(room_pick_row, text="Xóa hết", command=on_clear_rooms, width=60, height=26, fg_color="#3b4252").pack(side="right", padx=(2, 0))

    def on_import_site_photos() -> None:
        from tkinter import filedialog

        sync_project_fields()
        paths = filedialog.askopenfilenames(
            title="Chọn ảnh hoặc video hiện trạng",
            filetypes=[
                ("Ảnh & Video hiện trạng", "*.jpg *.jpeg *.png *.webp *.bmp *.mp4 *.mov *.avi *.mkv *.webm *.m4v"),
                ("Ảnh", "*.jpg *.jpeg *.png *.webp *.bmp"),
                ("Video", "*.mp4 *.mov *.avi *.mkv *.webm *.m4v"),
                ("Tất cả file", "*.*"),
            ],
        )
        if not paths:
            return
        photos = [p for p in paths if Path(p).suffix.lower() not in VIDEO_EXTENSIONS]
        videos = [p for p in paths if Path(p).suffix.lower() in VIDEO_EXTENSIONS]
        if photos:
            added = import_site_photos(current_project, photos, projects_dir)
            refresh_rooms_box()
            append_log(f"Đã lưu {len(added)} ảnh hiện trạng vào dự án '{current_project.project_name}'.")
        if videos:
            append_log(f"Đang tách khung hình từ {len(videos)} video hiện trạng...")

            def worker() -> None:
                results = [import_site_video(current_project, v, projects_dir) for v in videos]

                def finish() -> None:
                    refresh_rooms_box()
                    for ok, _frames, msg in results:
                        append_log(msg)
                        if not ok:
                            messagebox.showwarning("Chưa tách được video", msg)

                root.after(0, finish)

            threading.Thread(target=worker, daemon=True).start()

    def on_save_project() -> None:
        sync_project_fields()
        current_project.concept_notes = concept_note_box.get("1.0", "end").strip()
        p_path = save_project(current_project, projects_dir)
        append_log(f"Đã lưu hồ sơ dự án: {p_path}")

    def _apply_loaded_project(loaded: ProjectData) -> None:
        current_project.project_name = loaded.project_name
        current_project.client_name = loaded.client_name
        current_project.stage = loaded.stage
        current_project.brief = loaded.brief
        current_project.rooms = loaded.rooms
        current_project.site_photos = loaded.site_photos
        current_project.concept_notes = loaded.concept_notes
        proj_name_entry.delete(0, "end")
        proj_name_entry.insert(0, loaded.project_name)
        client_entry.delete(0, "end")
        client_entry.insert(0, loaded.client_name)
        concept_note_box.delete("1.0", "end")
        if loaded.concept_notes:
            concept_note_box.insert("1.0", loaded.concept_notes)
        _reset_room_form()
        refresh_rooms_box()
        refresh_concept_history()
        # Sync Concept & 3DNT derived state from the opened project's saved packages
        latest_pkg = history_list[-1] if history_list else None
        latest_concept_pkg["pkg"] = latest_pkg
        client_fb_entry.delete(0, "end")
        concept_swatches.clear()
        if latest_pkg is not None:
            proj_type_var.set(latest_pkg.project_type or "Đa công trình")
            base_var.set(latest_pkg.selected_base or "PA1")
            if latest_pkg.client_feedback:
                client_fb_entry.insert(0, latest_pkg.client_feedback)
            valid_sw = [x for x in latest_pkg.swatch_files if Path(x).is_file()]
            concept_swatches.extend(valid_sw[:6])
            swatch_btn.configure(
                text=f"Swatch ({len(concept_swatches)})" if concept_swatches else "Ảnh vật liệu"
            )
        else:
            proj_type_var.set("Đa công trình")
            base_var.set("PA1")
            swatch_btn.configure(text="Ảnh vật liệu")
        approved_pkg = next((p for p in reversed(history_list) if p.status == "APPROVED"), None)
        if approved_pkg is not None:
            base_opt = next((o for o in approved_pkg.options if o.code == approved_pkg.selected_base), None)
            summary_txt = f"{approved_pkg.project_name} — {approved_pkg.version} • Base {approved_pkg.selected_base}"
            if base_opt is not None:
                summary_txt += f": {base_opt.title}"
            approved_banner_var.set(f"Concept đã chốt: {summary_txt}")
        else:
            approved_banner_var.set("Chưa chốt Concept Base (có thể chốt ở tab 2. Concept)")
        refresh_3dnt_tab()
        photo_note = f", {len(loaded.site_photos)} ảnh" if loaded.site_photos else ""
        c_note = f", {len(history_list)} bản Concept" if history_list else ""
        append_log(f"Đã mở dự án: {loaded.project_name} ({len(loaded.rooms)} phòng{photo_note}{c_note}).")

    def on_open_project() -> None:
        from tkinter import filedialog

        saved = list_projects(projects_dir)
        if not saved:
            path = filedialog.askopenfilename(
                title="Mở file project.json",
                filetypes=[("Project JSON", "project.json *.json")],
            )
            if path:
                _apply_loaded_project(load_project(Path(path)))
            return

        picker = ctk.CTkToplevel(root)
        picker.title("Chọn dự án đã lưu")
        picker.geometry("430x300")
        picker.attributes("-topmost", True)
        ctk.CTkLabel(picker, text="Danh sách dự án hiện có:", anchor="w").pack(
            fill="x", padx=14, pady=(12, 4)
        )
        proj_labels = {
            f"{p.project_name} ({len(p.rooms)} phòng • {sum(r.area_m2 for r in p.rooms):.1f} m²)": p
            for p in saved
        }
        pick_var = tk.StringVar(value=next(iter(proj_labels)))
        ctk.CTkOptionMenu(picker, variable=pick_var, values=list(proj_labels.keys())).pack(
            fill="x", padx=14, pady=6
        )

        def load_selected() -> None:
            _apply_loaded_project(proj_labels[pick_var.get()])
            picker.destroy()

        def browse_other() -> None:
            path = filedialog.askopenfilename(
                title="Mở file project.json",
                filetypes=[("Project JSON", "project.json *.json")],
            )
            if path:
                _apply_loaded_project(load_project(Path(path)))
                picker.destroy()

        brow = ctk.CTkFrame(picker, fg_color="transparent")
        brow.pack(fill="x", padx=14, pady=(12, 12))
        ctk.CTkButton(brow, text="Mở dự án này", command=load_selected, fg_color="#2d6a4f").pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ctk.CTkButton(brow, text="File khác...", command=browse_other, width=96, fg_color="#3b4252").pack(
            side="right"
        )

    def on_draw_survey_cad() -> None:
        sync_project_fields()
        res = draw_survey_floorplan(
            cad,
            current_project.rooms,
            project_name=current_project.project_name,
            client_name=current_project.client_name,
        )
        append_log(res.message)
        if res.ok:
            messagebox.showinfo("Đã dựng mặt bằng hiện trạng", res.message)
        else:
            messagebox.showwarning("Chưa dựng được mặt bằng", res.message)

    def on_open_site_photos_dir() -> None:
        import os

        sync_project_fields()
        photos_dir = project_dir(current_project.project_name, projects_dir) / "site_photos"
        if not photos_dir.is_dir():
            messagebox.showinfo(
                "Chưa có ảnh hiện trạng",
                "Dự án chưa có thư mục site_photos/. Hãy bấm 'Ảnh / Video' để nạp ảnh trước.",
            )
            return
        try:
            if sys.platform == "win32":
                os.startfile(str(photos_dir))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(photos_dir)])
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Không mở được thư mục ảnh", str(exc))

    def on_export_survey_report_click() -> None:
        sync_project_fields()
        if not current_project.rooms:
            messagebox.showwarning("Chưa có phòng", "Hãy thêm ít nhất 1 phòng trước khi xuất phiếu khảo sát.")
            return
        md_p, csv_p = export_survey_report(current_project, projects_dir)
        msg = f"Đã xuất phiếu khảo sát hiện trạng:\n- Markdown: {md_p}\n- Excel CSV: {csv_p}"
        append_log(msg)
        messagebox.showinfo("Đã xuất phiếu khảo sát", msg)

    rm_btn_row = ctk.CTkFrame(tab_survey, fg_color="transparent")
    rm_btn_row.pack(fill="x", padx=6, pady=(2, 4))
    add_room_btn = ctk.CTkButton(rm_btn_row, text="+ Thêm phòng", command=on_add_room, width=98, height=28)
    add_room_btn.pack(side="left", padx=(0, 3))
    ctk.CTkButton(rm_btn_row, text="Ảnh/Video", command=on_import_site_photos, width=76, height=28, fg_color="#0f766e").pack(side="left", padx=2)
    ctk.CTkButton(rm_btn_row, text="Mở ảnh", command=on_open_site_photos_dir, width=62, height=28, fg_color="#3b4252").pack(side="left", padx=2)
    ctk.CTkButton(rm_btn_row, text="Xuất KS", command=on_export_survey_report_click, width=64, height=28, fg_color="#2b6cb0").pack(side="left", padx=2)
    ctk.CTkButton(rm_btn_row, text="Mở", command=on_open_project, width=42, height=28, fg_color="#3b4252").pack(side="right", padx=(2, 0))
    ctk.CTkButton(rm_btn_row, text="Lưu", command=on_save_project, width=46, height=28, fg_color="#2d6a4f").pack(side="right", padx=2)

    s1_act = ctk.CTkFrame(tab_survey, fg_color="transparent")
    s1_act.pack(fill="x", padx=6, pady=(2, 4))
    ctk.CTkButton(s1_act, text="Dựng mặt bằng hiện trạng CAD", command=on_draw_survey_cad, height=32).pack(side="left", fill="x", expand=True, padx=(0, 4))
    ctk.CTkButton(s1_act, text="Sang Concept →", command=lambda: workflow_tabs.set("2. Concept"), width=124, height=32, fg_color="#1d4e89").pack(side="right")
    refresh_rooms_box()

    # ---- TAB 2: TRIỂN KHAI CONCEPT (PA1 CHÍNH / PA2 PHỤ + ISO + MOODBOARD) ----
    company_iso_dir = Path(__file__).resolve().parent.parent.parent / "data" / "company_iso"
    latest_concept_pkg: dict[str, ConceptPackage | None] = {"pkg": None}

    c_top = ctk.CTkFrame(tab_concept, fg_color="transparent")
    c_top.pack(fill="x", padx=6, pady=(4, 2))
    proj_type_var = tk.StringVar(value="Đa công trình")
    ctk.CTkComboBox(
        c_top,
        variable=proj_type_var,
        values=["Đa công trình", "Căn hộ", "Nhà phố", "Biệt thự", "Văn phòng", "Showroom / F&B", "Khác"],
        width=145,
        height=28,
    ).pack(side="left", padx=(0, 6))

    def on_load_company_iso() -> None:
        from tkinter import filedialog

        paths = filedialog.askopenfilenames(
            title="Chọn file bộ ISO công ty (.dwg / .pdf / .txt / .md)",
            filetypes=[("ISO / Quy chuẩn", "*.dwg *.pdf *.txt *.md *.png *.jpg *.jpeg *.webp"), ("Tất cả file", "*.*")],
        )
        if not paths:
            return
        normal_paths: list[str] = []
        messages: list[str] = []
        for p in paths:
            if str(p).lower().endswith(".dwg"):
                ok, msg = import_iso_from_dwg(p, cad=cad, iso_dir=company_iso_dir)
                messages.append(msg)
                append_log(msg)
                if not ok:
                    messagebox.showwarning("Chưa trích được ISO .dwg", msg)
            else:
                normal_paths.append(p)
        if normal_paths:
            added = add_reference_files(normal_paths, note="ISO công ty", store_dir=company_iso_dir)
            msg = f"Đã nạp {len(added)} tài liệu ISO công ty làm quy chuẩn Concept."
            messages.append(msg)
            append_log(msg)
        iso_btn.configure(text=f"ISO ({len(list_references(company_iso_dir))})")
        if messages:
            messagebox.showinfo("Kho ISO công ty", "\n\n".join(messages))

    iso_count = len(list_references(company_iso_dir))
    iso_btn = ctk.CTkButton(
        c_top,
        text=f"ISO ({iso_count})" if iso_count else "Nạp ISO công ty",
        command=on_load_company_iso,
        width=118,
        height=28,
        fg_color="#3b4252",
    )
    iso_btn.pack(side="left", padx=2)

    base_var = tk.StringVar(value="PA1")
    ctk.CTkOptionMenu(c_top, variable=base_var, values=["PA1", "PA2"], width=72, height=28).pack(side="right")
    ctk.CTkLabel(c_top, text="Base:", width=38, anchor="e").pack(side="right", padx=(4, 2))

    concept_note_box = ctk.CTkTextbox(tab_concept, height=82)
    concept_note_box.pack(fill="x", padx=6, pady=(4, 2))
    concept_note_box.insert("1.0", "Đề bài: công năng, phong cách, ngân sách dự kiến...")

    client_fb_entry = ctk.CTkEntry(
        tab_concept,
        placeholder_text="Góp ý khách sửa (nếu có) — AI sẽ phân tích ưu/nhược & thuyết phục khách",
    )
    client_fb_entry.pack(fill="x", padx=6, pady=(2, 2))

    concept_swatches: list[str] = []

    def on_pick_swatches() -> None:
        from tkinter import filedialog

        paths = filedialog.askopenfilenames(
            title="Chọn ảnh vật liệu mẫu (tối đa 6 ảnh)",
            filetypes=[("Ảnh vật liệu", "*.jpg *.jpeg *.png *.webp *.bmp"), ("Tất cả file", "*.*")],
        )
        if not paths:
            return
        concept_swatches.clear()
        concept_swatches.extend(list(paths)[:6])
        swatch_btn.configure(text=f"Swatch ({len(concept_swatches)})")
        append_log(f"Đã chọn {len(concept_swatches)} ảnh vật liệu thực tế cho Moodboard.")

    c_mid = ctk.CTkFrame(tab_concept, fg_color="transparent")
    c_mid.pack(fill="x", padx=6, pady=(2, 2))
    swatch_btn = ctk.CTkButton(
        c_mid, text="Ảnh vật liệu", command=on_pick_swatches, width=90, height=26, fg_color="#0f766e"
    )
    swatch_btn.pack(side="left", padx=(0, 4))

    history_var = tk.StringVar(value="(Chưa có bản)")
    history_map: dict[str, ConceptPackage] = {}
    history_list: list[ConceptPackage] = []

    def refresh_concept_history() -> None:
        concepts_dir = config.resolve_export_dir() / "CONCEPTS"
        pkgs = [
            p for p in list_concept_packages(concepts_dir)
            if p.project_name.strip().lower() == current_project.project_name.strip().lower()
        ]
        history_map.clear()
        history_list.clear()
        history_list.extend(pkgs)
        if not pkgs:
            history_menu.configure(values=["(Chưa có bản)"], state="disabled")
            history_var.set("(Chưa có bản)")
            return
        labels: list[str] = []
        for p in pkgs:
            tag = " ★" if p.status == "APPROVED" else ""
            lbl = f"{p.version} ({p.selected_base}){tag}"
            history_map[lbl] = p
            labels.append(lbl)
        history_menu.configure(values=labels, state="normal")
        history_var.set(labels[-1])

    def on_view_history_concept() -> None:
        pkg = history_map.get(history_var.get()) or latest_concept_pkg.get("pkg")
        if pkg is None:
            messagebox.showinfo("Chưa có Concept", "Hãy bấm 'AI Lập 2 PA (PA1/PA2)' để tạo bản V1 trước.")
            return
        latest_concept_pkg["pkg"] = pkg
        base_var.set(pkg.selected_base)
        concepts_dir = config.resolve_export_dir() / "CONCEPTS"
        sw = [Path(x) for x in pkg.swatch_files if Path(x).is_file()] or concept_swatches or None
        json_p, _ = save_concept_package(pkg, concepts_dir)
        png_p = concepts_dir / f"{json_p.stem}.png"
        render_concept_board(pkg, png_p, swatch_paths=sw)
        show_concept_board_popup(pkg, png_p)

    def on_compare_concept_versions() -> None:
        if len(history_list) < 2:
            messagebox.showinfo("Chưa đủ bản", "Cần ít nhất 2 phiên bản Concept (VD: V1, V2) để so sánh.")
            return
        cur_pkg = history_map.get(history_var.get()) or history_list[-1]
        idx = next((i for i, p in enumerate(history_list) if p.version == cur_pkg.version), len(history_list) - 1)
        prev_pkg = history_list[idx - 1] if idx > 0 else history_list[-2]
        if prev_pkg.version == cur_pkg.version:
            messagebox.showinfo("Không có bản khác", "Hãy chọn 1 bản mới hơn để so sánh với bản trước đó.")
            return
        report = diff_concept_packages(prev_pkg, cur_pkg)
        append_log(report)
        messagebox.showinfo(f"So sánh {prev_pkg.version} → {cur_pkg.version}", report)

    def on_delete_concept_version() -> None:
        pkg = history_map.get(history_var.get())
        if pkg is None:
            messagebox.showinfo("Chưa chọn bản", "Chưa có phiên bản Concept nào để xóa.")
            return
        if not messagebox.askyesno(
            "Xác nhận xóa Concept",
            f"Xóa phiên bản {pkg.version} ({pkg.project_name})?\n(Sẽ xóa file .json/.md/.png/.pdf của bản này.)",
        ):
            return
        concepts_dir = config.resolve_export_dir() / "CONCEPTS"
        removed = delete_concept_package(pkg, concepts_dir)
        if latest_concept_pkg.get("pkg") and latest_concept_pkg["pkg"].version == pkg.version:
            latest_concept_pkg["pkg"] = None
        refresh_concept_history()
        append_log(f"Đã xóa Concept {pkg.version} ({removed} file).")

    def on_export_concept_pdf_click() -> None:
        pkg = history_map.get(history_var.get()) or latest_concept_pkg.get("pkg")
        if pkg is None:
            messagebox.showinfo("Chưa có Concept", "Hãy tạo hoặc chọn 1 phiên bản Concept trước khi xuất PDF.")
            return
        concepts_dir = config.resolve_export_dir() / "CONCEPTS"
        sw = [Path(x) for x in pkg.swatch_files if Path(x).is_file()] or concept_swatches or None
        json_p, _ = save_concept_package(pkg, concepts_dir)
        pdf_p = concepts_dir / f"{json_p.stem}.pdf"
        export_concept_pdf(pkg, pdf_p, swatch_paths=sw)
        append_log(f"Đã xuất PDF Concept trình khách hàng:\n- {pdf_p}")
        messagebox.showinfo("Đã xuất PDF Concept", f"Đã xuất file PDF:\n{pdf_p}")

    history_menu = ctk.CTkOptionMenu(
        c_mid, variable=history_var, values=["(Chưa có bản)"], width=112, height=26, state="disabled"
    )
    history_menu.pack(side="left", padx=(0, 3))
    ctk.CTkButton(c_mid, text="Xem", command=on_view_history_concept, width=44, height=26, fg_color="#3b4252").pack(side="left", padx=2)
    ctk.CTkButton(c_mid, text="So sánh", command=on_compare_concept_versions, width=62, height=26, fg_color="#4c566a").pack(side="left", padx=2)
    ctk.CTkButton(c_mid, text="Xóa", command=on_delete_concept_version, width=42, height=26, fg_color="#7f1d1d").pack(side="left", padx=2)
    ctk.CTkButton(c_mid, text="Xuất PDF", command=on_export_concept_pdf_click, width=72, height=26, fg_color="#8b2635").pack(side="right")

    def show_concept_board_popup(pkg: ConceptPackage, png_path: Path) -> None:
        from PIL import Image  # type: ignore[import-untyped]

        preview = ctk.CTkToplevel(root)
        preview.title(f"Concept {pkg.version} — {pkg.project_name}")
        preview.geometry("900x610")
        preview.attributes("-topmost", True)
        with Image.open(png_path) as raw_im:
            pil_img = raw_im.copy()
        scale = min(860 / pil_img.width, 520 / pil_img.height, 1.0)
        disp = (max(1, int(pil_img.width * scale)), max(1, int(pil_img.height * scale)))
        ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=disp)
        lbl = ctk.CTkLabel(preview, image=ctk_img, text="")
        lbl.image = ctk_img  # type: ignore[attr-defined]
        lbl.pack(padx=12, pady=(10, 6), expand=True)

        brow = ctk.CTkFrame(preview, fg_color="transparent")
        brow.pack(fill="x", padx=12, pady=(0, 10))

        def open_board() -> None:
            import os

            if sys.platform == "win32":
                os.startfile(str(png_path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(png_path)])

        ctk.CTkButton(brow, text="Mở ảnh full", command=open_board, width=102).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            brow, text="Xuất PDF", command=on_export_concept_pdf_click, width=88, fg_color="#8b2635"
        ).pack(side="left", padx=(0, 6))
        ctk.CTkLabel(brow, text=str(png_path), anchor="w").pack(side="left", fill="x", expand=True)
        ctk.CTkButton(brow, text="Đóng", command=preview.destroy, width=76, fg_color="#3b4252").pack(side="right")

    def on_ai_generate_2_options() -> None:
        sync_project_fields()
        concepts_dir = config.resolve_export_dir() / "CONCEPTS"
        existing = [p.version for p in list_concept_packages(concepts_dir) if p.project_name == current_project.project_name]
        version = next_version_label(existing)
        rooms_sum = "\n".join(
            f"- {r.name}: {r.length_mm:.0f}x{r.width_mm:.0f}x{r.height_mm:.0f}mm ({r.area_m2:.1f}m2) {r.note}"
            for r in current_project.rooms
        )
        iso_ctx = build_reference_context(store_dir=company_iso_dir)
        brief_txt = concept_note_box.get("1.0", "end").strip()
        fb_txt = client_fb_entry.get().strip()
        prompt = build_concept_prompt(
            project_name=current_project.project_name,
            project_type=proj_type_var.get().strip() or "Đa công trình",
            brief=brief_txt,
            rooms_summary=rooms_sum,
            iso_context=iso_ctx,
            client_feedback=fb_txt,
        )
        c_ai_btn.configure(state="disabled", text="Đang lập 2 PA...")
        append_log(f"Đang lập Concept {version} (PA1 chính / PA2 phụ) theo ISO công ty...")
        cur_state = cad.get_drawing_state()
        shot = latest_screenshot_b64.get("data")

        def worker() -> None:
            plan = executor.plan(prompt, screenshot_b64=shot, drawing_state=cur_state)

            def done() -> None:
                c_ai_btn.configure(state="normal", text="AI Lập 2 PA")
                pkg = parse_concept_reply(
                    plan.reasoning,
                    project_name=current_project.project_name,
                    project_type=proj_type_var.get().strip() or "Đa công trình",
                    version=version,
                    brief=brief_txt,
                    iso_note=f"{len(list_references(company_iso_dir))} file ISO" if iso_ctx else "",
                    client_feedback=fb_txt,
                )
                pkg.swatch_files = copy_concept_swatches(concept_swatches, concepts_dir) if concept_swatches else []
                latest_concept_pkg["pkg"] = pkg
                base_var.set(pkg.selected_base)
                json_p, md_p = save_concept_package(pkg, concepts_dir)
                png_p = concepts_dir / f"{json_p.stem}.png"
                render_concept_board(pkg, png_p, swatch_paths=pkg.swatch_files or None)
                refresh_concept_history()
                append_log(
                    f"Đã xuất Concept {version} ({pkg.selected_base} là Base):\n"
                    f"- Ảnh trình khách: {png_p}\n- Bản tóm tắt: {md_p}"
                )
                show_concept_board_popup(pkg, png_p)

            root.after(0, done)

        threading.Thread(target=worker, daemon=True).start()

    def on_approve_base_to_3dnt() -> None:
        pkg = history_map.get(history_var.get()) or latest_concept_pkg.get("pkg")
        if pkg is not None:
            pkg.selected_base = base_var.get()
            pkg.status = "APPROVED"
            concepts_dir = config.resolve_export_dir() / "CONCEPTS"
            sw = [Path(x) for x in pkg.swatch_files if Path(x).is_file()] or concept_swatches or None
            json_p, _ = save_concept_package(pkg, concepts_dir)
            render_concept_board(pkg, concepts_dir / f"{json_p.stem}.png", swatch_paths=sw)
            current_project.stage = "3DNT"
            base_opt = next((o for o in pkg.options if o.code == pkg.selected_base), None)
            summary_txt = f"{pkg.project_name} — {pkg.version} • Base {pkg.selected_base}"
            if base_opt is not None:
                summary_txt += f": {base_opt.title}"
            approved_banner_var.set(f"Concept đã chốt: {summary_txt}")
            save_project(current_project, projects_dir)
            refresh_concept_history()
            append_log(f"ĐÃ CHỐT BASE {pkg.selected_base} (Concept {pkg.version}) — chuyển dữ liệu sang 3. 3DNT!")
        workflow_tabs.set("3. 3DNT")

    def on_edit_concept_options() -> None:
        pkg = history_map.get(history_var.get()) or latest_concept_pkg.get("pkg")
        if pkg is None:
            messagebox.showinfo("Chưa có Concept", "Hãy bấm 'AI Lập 2 PA (PA1/PA2)' để tạo bản V1 trước khi sửa.")
            return
        editor = ctk.CTkToplevel(root)
        editor.title(f"Sửa Concept {pkg.version} — {pkg.project_name}")
        editor.geometry("680x620")
        editor.attributes("-topmost", True)
        editor.grab_set()

        scroll = ctk.CTkScrollableFrame(editor)
        scroll.pack(fill="both", expand=True, padx=10, pady=(10, 6))

        top_r = ctk.CTkFrame(scroll, fg_color="transparent")
        top_r.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(top_r, text="Phương án Base:", width=110, anchor="w").pack(side="left")
        ed_base_var = tk.StringVar(value=pkg.selected_base)
        ctk.CTkOptionMenu(top_r, variable=ed_base_var, values=["PA1", "PA2"], width=86, height=28).pack(side="left", padx=4)

        opt_widgets: list[dict[str, Any]] = []
        for opt in pkg.options:
            card = ctk.CTkFrame(scroll, corner_radius=8)
            card.pack(fill="x", pady=5)
            ctk.CTkLabel(
                card, text=f"{opt.code} — {opt.role}", font=ctk.CTkFont(weight="bold"), anchor="w"
            ).pack(fill="x", padx=8, pady=(6, 2))
            title_e = ctk.CTkEntry(card, placeholder_text="Tiêu đề phương án")
            title_e.pack(fill="x", padx=8, pady=2)
            title_e.insert(0, opt.title)

            ctk.CTkLabel(card, text="Mặt bằng công năng:", anchor="w").pack(fill="x", padx=8, pady=(4, 0))
            layout_tb = ctk.CTkTextbox(card, height=54)
            layout_tb.pack(fill="x", padx=8, pady=2)
            layout_tb.insert("1.0", opt.functional_layout)

            ctk.CTkLabel(card, text="Moodboard vật liệu:", anchor="w").pack(fill="x", padx=8, pady=(4, 0))
            mat_tb = ctk.CTkTextbox(card, height=54)
            mat_tb.pack(fill="x", padx=8, pady=2)
            mat_tb.insert("1.0", opt.moodboard_materials)

            pn_row = ctk.CTkFrame(card, fg_color="transparent")
            pn_row.pack(fill="x", padx=8, pady=(4, 6))
            pn_left = ctk.CTkFrame(pn_row, fg_color="transparent")
            pn_left.pack(side="left", fill="both", expand=True, padx=(0, 4))
            ctk.CTkLabel(pn_left, text="Ưu điểm (mỗi dòng 1 ý):", anchor="w").pack(fill="x")
            pros_tb = ctk.CTkTextbox(pn_left, height=56)
            pros_tb.pack(fill="x")
            pros_tb.insert("1.0", "\n".join(opt.pros))

            pn_right = ctk.CTkFrame(pn_row, fg_color="transparent")
            pn_right.pack(side="left", fill="both", expand=True, padx=(4, 0))
            ctk.CTkLabel(pn_right, text="Nhược điểm (mỗi dòng 1 ý):", anchor="w").pack(fill="x")
            cons_tb = ctk.CTkTextbox(pn_right, height=56)
            cons_tb.pack(fill="x")
            cons_tb.insert("1.0", "\n".join(opt.cons))

            opt_widgets.append({
                "code": opt.code,
                "role": opt.role,
                "title": title_e,
                "layout": layout_tb,
                "mat": mat_tb,
                "pros": pros_tb,
                "cons": cons_tb,
            })

        ctk.CTkLabel(scroll, text="Góp ý khách sửa:", anchor="w").pack(fill="x", padx=2, pady=(6, 0))
        fb_e = ctk.CTkEntry(scroll, placeholder_text="Góp ý của khách hàng...")
        fb_e.pack(fill="x", padx=2, pady=2)
        fb_e.insert(0, pkg.client_feedback)

        ctk.CTkLabel(scroll, text="Kịch bản thuyết phục khách:", anchor="w").pack(fill="x", padx=2, pady=(6, 0))
        persuade_tb = ctk.CTkTextbox(scroll, height=62)
        persuade_tb.pack(fill="x", padx=2, pady=(2, 6))
        persuade_tb.insert("1.0", pkg.persuasion_script)

        def save_edited(as_new_version: bool) -> None:
            concepts_dir = config.resolve_export_dir() / "CONCEPTS"
            target = ConceptPackage.from_dict(pkg.to_dict())
            if as_new_version:
                existing = [
                    p.version for p in list_concept_packages(concepts_dir)
                    if p.project_name.strip().lower() == current_project.project_name.strip().lower()
                ]
                target.version = next_version_label(existing)
                target.status = "DRAFT"
            target.selected_base = ed_base_var.get()
            target.client_feedback = fb_e.get().strip()
            target.persuasion_script = persuade_tb.get("1.0", "end").strip()
            for opt_obj, w in zip(target.options, opt_widgets):
                opt_obj.title = w["title"].get().strip() or opt_obj.title
                opt_obj.functional_layout = w["layout"].get("1.0", "end").strip()
                opt_obj.moodboard_materials = w["mat"].get("1.0", "end").strip()
                opt_obj.pros = [ln.strip() for ln in w["pros"].get("1.0", "end").splitlines() if ln.strip()]
                opt_obj.cons = [ln.strip() for ln in w["cons"].get("1.0", "end").splitlines() if ln.strip()]

            if concept_swatches and not target.swatch_files:
                target.swatch_files = copy_concept_swatches(concept_swatches, concepts_dir)
            sw = [Path(x) for x in target.swatch_files if Path(x).is_file()] or concept_swatches or None
            json_p, _ = save_concept_package(target, concepts_dir)
            png_p = concepts_dir / f"{json_p.stem}.png"
            render_concept_board(target, png_p, swatch_paths=sw)
            latest_concept_pkg["pkg"] = target
            base_var.set(target.selected_base)
            client_fb_entry.delete(0, "end")
            if target.client_feedback:
                client_fb_entry.insert(0, target.client_feedback)
            refresh_concept_history()
            mode_txt = "lưu bản mới" if as_new_version else "cập nhật"
            append_log(f"Đã {mode_txt} Concept {target.version} (Base {target.selected_base}).")
            editor.destroy()
            show_concept_board_popup(target, png_p)

        brow = ctk.CTkFrame(editor, fg_color="transparent")
        brow.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkButton(brow, text=f"Lưu đè {pkg.version}", command=lambda: save_edited(False), width=118, fg_color="#2b6cb0").pack(side="left", padx=(0, 6))
        ctk.CTkButton(brow, text="Lưu bản mới", command=lambda: save_edited(True), width=112, fg_color="#2d6a4f").pack(side="left", padx=2)
        ctk.CTkButton(brow, text="Hủy", command=editor.destroy, width=72, fg_color="#3b4252").pack(side="right")

    c_act = ctk.CTkFrame(tab_concept, fg_color="transparent")
    c_act.pack(fill="x", padx=6, pady=(4, 4))
    c_ai_btn = ctk.CTkButton(
        c_act, text="AI Lập 2 PA", command=on_ai_generate_2_options, height=32, fg_color="#2b6cb0"
    )
    c_ai_btn.pack(side="left", fill="x", expand=True, padx=(0, 3))
    ctk.CTkButton(c_act, text="Sửa PA", command=on_edit_concept_options, width=64, height=32, fg_color="#4c566a").pack(side="left", padx=2)
    ctk.CTkButton(c_act, text="Lưu", command=on_save_project, width=48, height=32, fg_color="#3b4252").pack(side="left", padx=2)
    ctk.CTkButton(c_act, text="Chốt Base → 3DNT", command=on_approve_base_to_3dnt, width=136, height=32, fg_color="#2d6a4f").pack(side="right", padx=(3, 0))
    refresh_concept_history()

    # ---- TAB 3: VẼ 3DNT (KHO RIÊNG THEO TỪNG DỰ ÁN: PDF 3DNT / SKETCHUP / ẢNH) ----
    approved_banner_var = tk.StringVar(value="Chưa chốt Concept Base (có thể chốt ở tab 2. Concept)")
    ctk.CTkLabel(
        tab_3dnt, textvariable=approved_banner_var, anchor="w", text_color="#9ec5fe"
    ).pack(fill="x", padx=6, pady=(4, 0))

    def current_3dnt_dir() -> Path:
        sync_project_fields()
        return projects_dir / slugify_name(current_project.project_name) / "refs_3dnt"

    ref3d_note_e = ctk.CTkEntry(
        tab_3dnt,
        placeholder_text="Ghi chú nhanh (VD: PN con gái AC trên cửa sổ, thoát về WC)",
    )
    ref3d_note_e.pack(fill="x", padx=6, pady=(6, 4))
    ref3d_box = ctk.CTkTextbox(tab_3dnt, height=118)
    ref3d_box.pack(fill="both", expand=True, padx=6, pady=4)

    ref3d_sel_var = tk.StringVar(value="(Chưa có file)")

    def refresh_3dnt_tab() -> None:
        ref3d_box.delete("1.0", "end")
        p_dir = current_3dnt_dir()
        items = list_references(store_dir=p_dir)
        ref3d_box.insert("end", f"[Kho riêng dự án: {current_project.project_name}]\n")
        if not items:
            ref3d_box.insert("end", "(Chưa có file 3DNT / SketchUp nào. Bấm '+ Nạp PDF / SU'.)\n")
            ref3d_sel_menu.configure(values=["(Chưa có file)"], state="disabled")
            ref3d_sel_var.set("(Chưa có file)")
            return
        names: list[str] = []
        for it in items:
            note_txt = f" — {it['note']}" if it.get("note") else ""
            name = str(it.get("name", ""))
            ref3d_box.insert("end", f"• [{it.get('kind')}] {name} ({it.get('size_kb')} KB){note_txt}\n")
            if name:
                names.append(name)
        if names:
            ref3d_sel_menu.configure(values=names, state="normal")
            if ref3d_sel_var.get() not in names:
                ref3d_sel_var.set(names[-1])

    def on_open_3dnt_file() -> None:
        name = ref3d_sel_var.get()
        p = current_3dnt_dir() / name
        if not name or name == "(Chưa có file)" or not p.is_file():
            messagebox.showinfo("Chưa chọn file", "Hãy nạp hoặc chọn 1 file tham chiếu 3DNT trước.")
            return
        import os

        if sys.platform == "win32":
            os.startfile(str(p))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(p)])

    def on_delete_one_3dnt_file() -> None:
        name = ref3d_sel_var.get()
        if not name or name == "(Chưa có file)":
            return
        if not messagebox.askyesno("Xác nhận xóa file", f"Xóa file '{name}' khỏi kho 3DNT dự án?"):
            return
        if remove_reference_file(name, store_dir=current_3dnt_dir()):
            append_log(f"Đã xóa file 3DNT: {name}")
        refresh_3dnt_tab()

    def on_open_3dnt_dir() -> None:
        import os

        p_dir = current_3dnt_dir()
        p_dir.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(p_dir))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(p_dir)])

    def on_export_3dnt_brief_click() -> None:
        sync_project_fields()
        p_dir = current_3dnt_dir()
        pkg = history_map.get(history_var.get()) or latest_concept_pkg.get("pkg")
        brief_p = export_3dnt_brief(
            project_name=current_project.project_name,
            rooms=current_project.rooms,
            store_dir=p_dir,
            concept_pkg=pkg,
            client_note=ref3d_note_e.get(),
        )
        append_log(f"Đã xuất Brief bàn giao 3DNT:\n- {brief_p}")
        messagebox.showinfo("Đã xuất Brief 3DNT", f"Đã lưu file tóm tắt bàn giao 3D:\n{brief_p}")

    d_mid = ctk.CTkFrame(tab_3dnt, fg_color="transparent")
    d_mid.pack(fill="x", padx=6, pady=(0, 2))
    ref3d_sel_menu = ctk.CTkOptionMenu(
        d_mid, variable=ref3d_sel_var, values=["(Chưa có file)"], width=128, height=26, state="disabled"
    )
    ref3d_sel_menu.pack(side="left", padx=(0, 3))
    ctk.CTkButton(d_mid, text="Mở file", command=on_open_3dnt_file, width=56, height=26, fg_color="#3b4252").pack(side="left", padx=2)
    ctk.CTkButton(d_mid, text="Xóa 1", command=on_delete_one_3dnt_file, width=48, height=26, fg_color="#7f1d1d").pack(side="left", padx=2)
    ctk.CTkButton(d_mid, text="Mở thư mục", command=on_open_3dnt_dir, width=82, height=26, fg_color="#4c566a").pack(side="left", padx=2)
    ctk.CTkButton(d_mid, text="Xuất Brief", command=on_export_3dnt_brief_click, width=74, height=26, fg_color="#0f766e").pack(side="right")

    def on_add_3dnt_files() -> None:
        from tkinter import filedialog

        paths = filedialog.askopenfilenames(
            title="Chọn file 3DNT PDF / SketchUp / Ảnh 3D",
            filetypes=[("Tài liệu 3DNT / SU", "*.pdf *.skp *.png *.jpg *.jpeg *.webp *.txt *.md"), ("Tất cả file", "*.*")],
        )
        if not paths:
            return
        added = add_reference_files(list(paths), note=ref3d_note_e.get(), store_dir=current_3dnt_dir())
        ref3d_note_e.delete(0, "end")
        refresh_3dnt_tab()
        append_log(f"Đã nạp {len(added)} file vào Kho 3DNT riêng của '{current_project.project_name}'.")

    def on_extract_pdf_images() -> None:
        p_dir = current_3dnt_dir()
        pdfs = sorted(p_dir.glob("*.pdf")) if p_dir.is_dir() else []
        if not pdfs:
            messagebox.showinfo("Chưa có PDF 3DNT", "Hãy nạp ít nhất 1 file .pdf 3DNT vào dự án trước.")
            return
        pdf_btn.configure(state="disabled", text="Đang tách...")
        append_log(f"Đang tách ảnh từng trang từ {len(pdfs)} file PDF 3DNT...")

        def worker() -> None:
            results = [extract_pdf_page_images(p, p_dir) for p in pdfs]

            def finish() -> None:
                pdf_btn.configure(state="normal", text="Tách ảnh PDF")
                refresh_3dnt_tab()
                for ok, _imgs, msg in results:
                    append_log(msg)
                    if not ok:
                        messagebox.showwarning("Chưa tách được ảnh PDF", msg)

            root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    def on_clear_3dnt_files() -> None:
        if not messagebox.askyesno(
            "Xác nhận xóa kho 3DNT",
            f"Xóa toàn bộ file trong Kho 3DNT của '{current_project.project_name}'?",
        ):
            return
        clear_references(store_dir=current_3dnt_dir())
        refresh_3dnt_tab()
        append_log(f"Đã xóa Kho 3DNT của '{current_project.project_name}'.")

    d_act = ctk.CTkFrame(tab_3dnt, fg_color="transparent")
    d_act.pack(fill="x", padx=6, pady=(4, 4))
    ctk.CTkButton(d_act, text="+ Nạp PDF / SU", command=on_add_3dnt_files, height=32, fg_color="#0f766e").pack(side="left", fill="x", expand=True, padx=(0, 3))
    pdf_btn = ctk.CTkButton(d_act, text="Tách ảnh PDF", command=on_extract_pdf_images, width=96, height=32, fg_color="#2b6cb0")
    pdf_btn.pack(side="left", padx=3)
    ctk.CTkButton(d_act, text="Xóa hết", command=on_clear_3dnt_files, width=62, height=32, fg_color="#8b2635").pack(side="left", padx=2)
    ctk.CTkButton(d_act, text="Sang CAD →", command=lambda: workflow_tabs.set("4. Hồ sơ CAD"), width=98, height=32, fg_color="#1d4e89").pack(side="right", padx=(3, 0))
    refresh_3dnt_tab()

    # ---- TAB 4: TRIỂN KHAI HỒ SƠ CAD (ALL EXISTING TOOLS INTACT) ----
    doc_var = tk.StringVar(value="(Chưa có tab)")

    def on_select_doc(choice: str) -> None:
        if choice and choice != "(Chưa có tab)":
            res = cad.activate_document(choice)
            append_log(res.message)
            refresh_state()

    def refresh_state() -> None:
        state = cad.get_drawing_state()
        if state.connected:
            status_var.set(
                f"Đã nối: {state.drawing_name} | Layer: {state.active_layer} | Chọn: {state.selection_count}"
            )
            connect_btn.configure(text="Làm mới CAD")
            disconnect_btn.configure(state="normal")
            docs = cad.list_open_documents() or [state.drawing_name]
            doc_menu.configure(values=docs, state="normal")
            doc_var.set(state.drawing_name)
        else:
            status_var.set("Chưa kết nối AutoCAD")
            connect_btn.configure(text="Kết nối AutoCAD đang mở")
            disconnect_btn.configure(state="disabled")
            doc_menu.configure(values=["(Chưa có tab)"], state="disabled")
            doc_var.set("(Chưa có tab)")

    def on_connect() -> None:
        res = cad.connect()
        append_log(res.message)
        refresh_state()

    def on_disconnect() -> None:
        res = cad.disconnect()
        append_log(res.message)
        refresh_state()

    conn_frame = ctk.CTkFrame(tab_detail, fg_color="transparent")
    conn_frame.pack(fill="x", padx=6, pady=4)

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

    doc_frame = ctk.CTkFrame(tab_detail, fg_color="transparent")
    doc_frame.pack(fill="x", padx=6, pady=(0, 4))
    ctk.CTkLabel(doc_frame, text="Tab CAD:", width=65, anchor="w").pack(side="left")
    doc_menu = ctk.CTkOptionMenu(
        doc_frame,
        variable=doc_var,
        values=["(Chưa có tab)"],
        command=on_select_doc,
        state="disabled",
    )
    doc_menu.pack(side="left", fill="x", expand=True)

    # --- Quick Actions & Screen Capture ---
    quick_frame = ctk.CTkFrame(tab_detail)
    quick_frame.pack(fill="x", padx=6, pady=4)

    def on_capture_screen() -> None:
        import time

        root.withdraw()
        root.update()
        time.sleep(0.15)
        try:
            cap = capture_primary_screen(max_width=1600)
        finally:
            root.deiconify()
            root.lift()
        if not cap.ok:
            append_log(cap.message)
            messagebox.showerror("Chụp ảnh thất bại", cap.message)
            return
        latest_screenshot_b64["data"] = cap.image_base64
        export_dir = config.resolve_export_dir()
        ok, save_msg, _ = save_capture_to_dir(cap, export_dir)
        drive_note = (
            " (đồng bộ Google Drive AI_GAUMINE)"
            if config.drive_root is not None and not config.export_dir.strip()
            else ""
        )
        full_msg = f"{save_msg}{drive_note}" if ok else save_msg
        append_log(full_msg)
        if ok:
            messagebox.showinfo("Đã đẩy ảnh bản vẽ", full_msg)
        else:
            messagebox.showerror("Lưu ảnh thất bại", full_msg)

    def run_quick(tool_name: str) -> None:
        try:
            res = executor.execute_action(PlannedAction(tool=tool_name, args={}))
        except Exception as exc:  # noqa: BLE001
            err_msg = f"Lỗi thực thi '{tool_name}': {exc}"
            append_log(err_msg)
            messagebox.showerror("Thao tác thất bại", err_msg)
            return
        append_log(res.message)
        if tool_name == "export_takeoff_csv":
            if res.ok:
                messagebox.showinfo("Xuất CSV thành công", res.message)
            else:
                messagebox.showerror("Xuất CSV thất bại", res.message)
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

        win = ctk.CTkToplevel(root)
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
            m = re.match(r"^([A-Za-z]+)(\d+)(.*)$", code)
            if m:
                prefix, num_str, rest = m.groups()
                new_num = int(num_str) + offset
                return f"{prefix}{new_num:0{len(num_str)}d}{rest}"
            return f"{code}_{offset + 1}"

        btu_var = tk.StringVar(value="12000")
        count_var = tk.StringVar(value="1")

        lbl_btu = ctk.CTkLabel(win, text="1. Công suất (BTU):", anchor="w")
        lbl_model = ctk.CTkLabel(
            win, text="2. Tên / Mã hiệu máy (đồng bộ theo công suất):", anchor="w"
        )
        lbl_code = ctk.CTkLabel(win, text="3. Mã máy khởi đầu (tự tăng khi tạo nhiều):", anchor="w")

        model_entry = ctk.CTkComboBox(
            win, values=[m.model_name for m in get_models_for_btu(12000)]
        )
        code_entry = ctk.CTkComboBox(
            win,
            values=["AC01-12K", "AC02-12K", "AC03-12K", "ACPK-12K", "ACPN1-12K"],
        )

        size_frame = ctk.CTkFrame(win, fg_color="transparent")
        ctk.CTkLabel(size_frame, text="Dàn lạnh (RxS mm):", anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        ctk.CTkLabel(size_frame, text="Dàn nóng (RxS mm):", anchor="w").grid(
            row=0, column=1, sticky="w"
        )
        dl_size_entry = ctk.CTkEntry(size_frame, width=185)
        dn_size_entry = ctk.CTkEntry(size_frame, width=185)
        dl_size_entry.grid(row=1, column=0, padx=(0, 8), pady=2)
        dn_size_entry.grid(row=1, column=1, pady=2)

        batch_frame = ctk.CTkFrame(win, fg_color="transparent")
        ctk.CTkLabel(batch_frame, text="4. Số máy:", anchor="w").pack(
            side="left", padx=(0, 6)
        )
        ctk.CTkOptionMenu(
            batch_frame, values=["1", "2", "3", "4", "5", "6"], variable=count_var, width=68
        ).pack(side="left", padx=(0, 12))
        ctk.CTkLabel(batch_frame, text="Cao độ DL (m):", anchor="w").pack(
            side="left", padx=(0, 6)
        )
        elev_entry = ctk.CTkEntry(batch_frame, width=70)
        elev_entry.insert(0, "2.30")
        elev_entry.pack(side="right")

        ac_type_map = {
            "Treo tường (DL)": "indoor",
            "Cassette âm trần (CS)": "cassette",
            "Nối ống gió (OG)": "ducted",
        }
        ac_type_var = tk.StringVar(value="Treo tường (DL)")
        type_row = ctk.CTkFrame(win, fg_color="transparent")
        type_row.pack(fill="x", padx=14, pady=(2, 2))
        ctk.CTkLabel(type_row, text="Loại dàn lạnh:", anchor="w").pack(side="left", padx=(0, 8))
        ctk.CTkOptionMenu(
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

        btu_menu = ctk.CTkOptionMenu(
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

        ctk.CTkLabel(
            win,
            text="Mẹo: Khi đặt Dàn lạnh, kéo chuột chỉ hướng gió thổi ra phòng rồi click. Khi đi ống, click bẻ góc theo tường và nhấn Enter để xong.",
            anchor="w",
            wraplength=390,
            text_color="#9ec5fe",
        ).pack(fill="x", padx=14, pady=(8, 2))

        def on_ai_advise() -> None:
            win.withdraw()
            root.withdraw()
            root.update()
            cap = capture_primary_screen()
            root.deiconify()
            win.deiconify()
            if not cap.ok:
                append_log(cap.message)
                return
            latest_screenshot_b64["data"] = cap.image_base64
            adv_btn.configure(state="disabled", text="AI đang xem mặt bằng...")
            append_log("Đang gửi ảnh mặt bằng để AI đề xuất vị trí lắp đặt điều hòa...")
            cur_state = cad.get_drawing_state()
            ref_ctx = build_reference_context(store_dir=current_3dnt_dir())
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
                plan = executor.plan(
                    advisor_prompt,
                    screenshot_b64=cap.image_base64,
                    drawing_state=cur_state,
                )

                def done() -> None:
                    adv_btn.configure(state="normal", text="AI Gợi ý vị trí mặt bằng")
                    units = extract_overlay_units(plan.reasoning)
                    latest_hvac_overlay["units"] = units
                    clean_text = strip_overlay_json(plan.reasoning)
                    append_log(f"[AI Tư vấn Điều hòa]:\n{clean_text}")
                    if units:
                        append_log(f"Đã nhận {len(units)} tọa độ gợi ý — đang mở ảnh đánh dấu trực tiếp trên mặt bằng...")
                        on_generate_suggestion_image()

                root.after(0, done)

            threading.Thread(target=worker, daemon=True).start()

        def on_pick_and_draw() -> None:
            if not cad.is_connected():
                append_log("Chưa kết nối AutoCAD. Hãy bấm 'Kết nối AutoCAD đang mở' trước.")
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

            hud = ctk.CTkToplevel(root)
            hud.title("Đang chọn điểm AutoCAD")
            hud.geometry("430x75+20+20")
            hud.attributes("-topmost", True)
            hud_var = tk.StringVar(value="")
            ctk.CTkLabel(
                hud, textvariable=hud_var, font=("Segoe UI", 12, "bold"), text_color="#ffd166"
            ).pack(expand=True, fill="both", padx=12, pady=12)

            root.iconify()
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
                dlg = ctk.CTkToplevel(root)
                dlg.title(f"Máy tiếp theo ({next_idx + 1}/{batch_count})")
                dlg.geometry("360x260")
                dlg.attributes("-topmost", True)
                dlg.grab_set()

                n_btu = tk.StringVar(value=str(cur_btu))
                n_model = ctk.StringVar(value=cur_model)
                n_code = tk.StringVar(value=str(state["code"]))

                ctk.CTkLabel(
                    dlg,
                    text=f"Chuẩn bị vẽ máy {next_idx + 1}/{batch_count} — đổi nhanh nếu khác phòng:",
                    anchor="w",
                    wraplength=330,
                ).pack(fill="x", padx=14, pady=(12, 6))

                m_menu = ctk.CTkOptionMenu(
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

                ctk.CTkOptionMenu(
                    dlg,
                    values=["9000", "12000", "18000", "24000"],
                    variable=n_btu,
                    command=on_n_btu,
                ).pack(fill="x", padx=14, pady=4)
                m_menu.pack(fill="x", padx=14, pady=4)
                ctk.CTkEntry(dlg, textvariable=n_code).pack(fill="x", padx=14, pady=4)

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

                row_b = ctk.CTkFrame(dlg, fg_color="transparent")
                row_b.pack(fill="x", padx=14, pady=(12, 8))
                ctk.CTkButton(
                    row_b, text="Dừng & Xuất bảng", command=on_stop, fg_color="#64748b", width=140
                ).pack(side="left")
                ctk.CTkButton(row_b, text="Vẽ máy tiếp", command=on_next, width=170).pack(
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
                    p_in = cad.pick_point(f"[{unit_code} 1/6] Click vi tri DAN LANH")
                    if p_in is None:
                        append_log(f"{unit_code}: Chưa lấy được điểm Dàn lạnh" + retry_hint)
                        break

                    hud_var.set(f"{tag} — BƯỚC 2/6: Kéo chuột & click HƯỚNG GIÓ THỔI RA (DL)")
                    hud.update()
                    p_in_dir = cad.pick_point(
                        f"[{unit_code} 2/6] Click HUONG GIO THOI RA", base_point=p_in
                    )
                    in_rot = (
                        rotation_from_direction(p_in, p_in_dir)
                        if p_in_dir is not None
                        else 0.0
                    )

                    hud_var.set(f"{tag} — BƯỚC 3/6: Click vị trí DÀN NÓNG")
                    hud.update()
                    p_out = cad.pick_point(f"[{unit_code} 3/6] Click vi tri DAN NONG")
                    if p_out is None:
                        append_log(f"{unit_code}: Chưa lấy được điểm Dàn nóng" + retry_hint)
                        break

                    hud_var.set(f"{tag} — BƯỚC 4/6: Kéo chuột & click HƯỚNG QUẠT DÀN NÓNG (DN)")
                    hud.update()
                    p_out_dir = cad.pick_point(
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
                    gas_pts = cad.pick_polyline_points(
                        f"[{unit_code} 5/6] Tuyen ONG DONG", p_in
                    )
                    gas_path = gas_pts if len(gas_pts) >= 2 else None

                    hud_var.set(
                        f"{tag} — BƯỚC 6/6: Click bẻ góc ỐNG NGƯNG (Enter = xong)"
                    )
                    hud.update()
                    drain_pts = cad.pick_polyline_points(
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
                        cad,
                        spec,
                        p_in,
                        p_out,
                        p_drain,
                        gas_path=gas_path,
                        drain_path=drain_path,
                    )
                    append_log(res.message)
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
                    p_tbl = cad.pick_point("Click vi tri dat BANG THONG KE (Esc de bo qua)")
                    if p_tbl is not None:
                        tbl_res = draw_hvac_table(cad, p_tbl, drawn_items)
                        append_log(tbl_res.message)
                    csv_p, json_p = export_hvac_takeoff(
                        drawn_items, config.resolve_export_dir()
                    )
                    append_log(
                        f"Đã xuất bảng thống kê riêng Điều Hòa ({len(drawn_items)} cụm):\n- {csv_p}\n- {json_p}"
                    )
                refresh_state()
            finally:
                hud.destroy()
                root.deiconify()
                root.lift()

        def on_open_ref_store() -> None:
            ref_win = ctk.CTkToplevel(win)
            ref_win.title("Kho dữ liệu 3DNT (PDF) & 3D (SketchUp)")
            ref_win.geometry("460x390")
            ref_win.attributes("-topmost", True)

            ctk.CTkLabel(
                ref_win,
                text="Nạp file PDF 3DNT, file 3D (.skp), ảnh render (.png/.jpg) hoặc ghi chú\nđể AI lấy làm căn cứ khi gợi ý vị trí điều hòa:",
                anchor="w",
                justify="left",
            ).pack(fill="x", padx=14, pady=(12, 6))

            note_entry = ctk.CTkEntry(
                ref_win,
                placeholder_text="Ghi chú nhanh (VD: PN con gái lắp trên cửa sổ, thoát về WC)",
            )
            note_entry.pack(fill="x", padx=14, pady=(0, 6))

            list_box = ctk.CTkTextbox(ref_win, height=180)
            list_box.pack(fill="both", expand=True, padx=14, pady=4)

            def refresh_list() -> None:
                list_box.delete("1.0", "end")
                items = list_references()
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
                added = add_reference_files(list(paths), note=note_entry.get())
                note_entry.delete(0, "end")
                refresh_list()
                append_log(f"Đã nạp {len(added)} file vào Kho 3DNT / SU làm căn cứ thiết kế.")

            def clear_all() -> None:
                clear_references()
                refresh_list()
                append_log("Đã xóa danh sách file tham chiếu trong Kho 3DNT / SU.")

            row = ctk.CTkFrame(ref_win, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=(6, 12))
            ctk.CTkButton(row, text="Thêm file PDF / SU / Ảnh", command=pick_files).pack(
                side="left", fill="x", expand=True, padx=(0, 6)
            )
            ctk.CTkButton(
                row, text="Xóa kho", command=clear_all, width=82, fg_color="#8b2635", hover_color="#a83244"
            ).pack(side="right")

            refresh_list()

        adv_row = ctk.CTkFrame(win, fg_color="transparent")
        adv_row.pack(fill="x", padx=14, pady=(8, 4))
        adv_btn = ctk.CTkButton(
            adv_row,
            text="AI Gợi ý vị trí mặt bằng",
            command=on_ai_advise,
            fg_color="#2b6cb0",
            height=32,
        )
        adv_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(
            adv_row,
            text="Kho 3DNT / SU",
            command=on_open_ref_store,
            fg_color="#0f766e",
            hover_color="#115e59",
            width=120,
            height=32,
        ).pack(side="right")

        ctk.CTkButton(
            win, text="Chọn điểm trên AutoCAD & Vẽ", command=on_pick_and_draw, height=36
        ).pack(fill="x", padx=14, pady=(4, 12))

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
        width=76,
    ).pack(side="left", padx=2, pady=6)

    def on_qa_iso() -> None:
        res = check_drawing_against_iso(cad, company_iso_dir)
        append_log(res.message)
        if res.ok:
            messagebox.showinfo("QA ISO đạt chuẩn", res.message)
        else:
            messagebox.showwarning("Kết quả QA ISO", res.message)

    ctk.CTkButton(
        quick_frame,
        text="QA ISO",
        command=on_qa_iso,
        width=66,
        fg_color="#0f766e",
        hover_color="#115e59",
    ).pack(side="left", padx=2, pady=6)

    # --- Prompt Box ---
    ctk.CTkLabel(tab_detail, text="Yêu cầu kỹ thuật (Tiếng Việt / CAD):", anchor="w").pack(
        fill="x", padx=6, pady=(6, 2)
    )
    prompt_box = ctk.CTkTextbox(tab_detail, height=82)
    prompt_box.pack(fill="x", padx=6, pady=4)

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
        text="Tạo ảnh gợi ý",
        command=on_generate_suggestion_image,
        width=112,
        height=26,
        fg_color="#0f766e",
        hover_color="#115e59",
    ).pack(side="right")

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
