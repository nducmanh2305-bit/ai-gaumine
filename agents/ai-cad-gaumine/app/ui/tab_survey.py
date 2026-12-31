"""Tab 1 builder: Hiện trạng & đo đạc -> mặt bằng CAD."""

from __future__ import annotations

import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Any

from app.project import (
    MarkupStroke,
    PlotInfo,
    ProjectData,
    RoomMeasurement,
    VIDEO_EXTENSIONS,
    build_concept_handoff_summary,
    build_land_title_prompt,
    build_program_layout_prompt,
    build_sketch_prompt,
    detect_out_of_bounds_rooms,
    detect_room_overlaps,
    draw_survey_floorplan,
    export_survey_report,
    import_site_photos,
    import_site_video,
    list_projects,
    load_document_for_vision,
    load_project,
    parse_land_title,
    parse_sketch_rooms,
    project_dir,
    render_markup_png,
    save_markup_to_project,
    save_project,
    slugify_name,
)

from .context import UiContext


def build_survey_tab(parent: Any, ctx: UiContext) -> None:
    # ---- TAB 1: HIỆN TRẠNG & ĐO ĐẠC -> MẶT BẰNG CAD ----
    p_row = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    p_row.pack(fill="x", padx=6, pady=(4, 2))
    proj_name_entry = ctx.ctk.CTkEntry(p_row, placeholder_text="Tên dự án / công trình")
    proj_name_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
    client_entry = ctx.ctk.CTkEntry(p_row, placeholder_text="Khách hàng", width=150)
    client_entry.pack(side="right")

    mode_row = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    mode_row.pack(fill="x", padx=6, pady=(2, 2))
    ctx.ctk.CTkLabel(mode_row, text="Hạng mục:", width=62, anchor="w").pack(side="left")
    mode_var = tk.StringVar(value="Xây mới" if ctx.current_project.project_mode == "NEW" else "Cải tạo")

    plot_row = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    setback_row = ctx.ctk.CTkFrame(parent, fg_color="transparent")

    def _apply_project_mode(label: str | None = None) -> None:
        chosen = label or mode_var.get()
        is_new = chosen == "Xây mới"
        ctx.current_project.project_mode = "NEW" if is_new else "RENOVATE"
        mode_var.set("Xây mới" if is_new else "Cải tạo")
        rm_row_w = _ui_refs.get("rm_row")
        rm_opts_w = _ui_refs.get("rm_opts_row")
        rm_pick_w = _ui_refs.get("room_pick_row")
        add_rm_w = _ui_refs.get("add_room_btn")
        ai_lay_w = _ui_refs.get("ai_layout_btn")
        imp_w = _ui_refs.get("import_photos_btn")
        draw_btn_w = _ui_refs.get("draw_cad_btn")
        if is_new:
            plot_row.pack(fill="x", padx=6, pady=(2, 2), after=mode_row)
            setback_row.pack(fill="x", padx=6, pady=(0, 2), after=plot_row)
            if rm_row_w is not None:
                rm_row_w.pack_forget()
            if rm_opts_w is not None:
                rm_opts_w.pack_forget()
            if rm_pick_w is not None:
                rm_pick_w.pack_forget()
            if add_rm_w is not None:
                add_rm_w.pack_forget()
            if ai_lay_w is not None:
                pack_kw = {"side": "left", "padx": (0, 3)}
                if imp_w is not None:
                    pack_kw["before"] = imp_w
                ai_lay_w.pack(**pack_kw)
            if draw_btn_w is not None:
                draw_btn_w.configure(text="Dựng ranh đất CAD")
        else:
            plot_row.pack_forget()
            setback_row.pack_forget()
            rooms_box_w = _ui_refs.get("rooms_box")
            if rm_row_w is not None:
                rm_row_w.pack(fill="x", padx=6, pady=(4, 2), after=mode_row)
            if rm_opts_w is not None and rm_row_w is not None:
                rm_opts_w.pack(fill="x", padx=6, pady=(2, 2), after=rm_row_w)
            if rm_pick_w is not None and rooms_box_w is not None:
                rm_pick_w.pack(fill="x", padx=6, pady=(0, 3), after=rooms_box_w)
            if ai_lay_w is not None:
                ai_lay_w.pack_forget()
            if add_rm_w is not None:
                pack_kw = {"side": "left", "padx": (0, 3)}
                if imp_w is not None:
                    pack_kw["before"] = imp_w
                add_rm_w.pack(**pack_kw)
            if draw_btn_w is not None:
                draw_btn_w.configure(text="Dựng mặt bằng CAD")
        # Refresh summary text lazily once rooms_box exists
        if "refresh_rooms_box_ref" in _ui_refs:
            _ui_refs["refresh_rooms_box_ref"]()

    _ui_refs: dict[str, Any] = {}
    mode_switch = ctx.ctk.CTkSegmentedButton(
        mode_row,
        values=["Xây mới", "Cải tạo"],
        variable=mode_var,
        command=_apply_project_mode,
        height=26,
    )
    mode_switch.pack(side="left", padx=(2, 6))
    ctx.ctk.CTkLabel(
        mode_row,
        text="Xây mới: Sổ đỏ • Cải tạo: MB tổng thể",
        text_color="#94a3b8",
        font=("", 11),
    ).pack(side="left")

    if ctx.current_project.project_mode == "NEW":
        plot_row.pack(fill="x", padx=6, pady=(2, 2), after=mode_row)
    ctx.ctk.CTkLabel(plot_row, text="Đất:", width=28, anchor="w").pack(side="left")
    plot_len_e = ctx.ctk.CTkEntry(plot_row, placeholder_text="Dài mm", width=72, height=26)
    plot_len_e.pack(side="left", padx=2)
    plot_wid_e = ctx.ctk.CTkEntry(plot_row, placeholder_text="Rộng mm", width=72, height=26)
    plot_wid_e.pack(side="left", padx=2)
    plot_xd_e = ctx.ctk.CTkEntry(plot_row, placeholder_text="XD m²", width=56, height=26)
    plot_xd_e.pack(side="left", padx=2)
    plot_floors_e = ctx.ctk.CTkEntry(plot_row, placeholder_text="Tầng", width=44, height=26)
    plot_floors_e.insert(0, "1")
    plot_floors_e.pack(side="left", padx=2)

    def on_auto_calc_xd() -> None:
        sync_project_fields()
        p = ctx.current_project.plot
        if not p.is_set:
            messagebox.showinfo("Chưa có số đo đất", "Hãy nhập Dài × Rộng đất (mm) hoặc bấm 'Check' trước.")
            return
        p.target_build_m2 = p.max_build_m2
        plot_xd_e.delete(0, "end")
        plot_xd_e.insert(0, f"{p.target_build_m2:g}")
        refresh_rooms_box()
        ctx.append_log(
            f"Đã tự tính XD tối đa theo QCVN 01:2021/BXD: {p.target_build_m2:.1f} m² "
            f"({p.max_coverage_pct:.1f}% trên đất {p.area_m2:.1f} m²)."
        )

    ctx.ctk.CTkButton(
        plot_row,
        text="QCVN",
        command=on_auto_calc_xd,
        height=26,
        width=48,
        fg_color="#334155",
        hover_color="#475569",
    ).pack(side="left", padx=(3, 2))

    if ctx.current_project.project_mode == "NEW":
        setback_row.pack(fill="x", padx=6, pady=(0, 2), after=plot_row)
    ctx.ctk.CTkLabel(setback_row, text="Lùi trước:", width=56, anchor="w").pack(side="left")
    plot_front_sb_e = ctx.ctk.CTkEntry(setback_row, placeholder_text="mm", width=62, height=26)
    plot_front_sb_e.pack(side="left", padx=(0, 6))
    ctx.ctk.CTkLabel(setback_row, text="Lùi sau:", width=48, anchor="w").pack(side="left")
    plot_rear_sb_e = ctx.ctk.CTkEntry(setback_row, placeholder_text="mm", width=62, height=26)
    plot_rear_sb_e.pack(side="left", padx=(0, 6))
    ctx.ctk.CTkLabel(setback_row, text="Mặt tiền:", width=52, anchor="w").pack(side="left")
    plot_front_var = tk.StringVar(value=ctx.current_project.plot.frontage_edge or "BOTTOM")
    ctx.ctk.CTkOptionMenu(
        setback_row,
        variable=plot_front_var,
        values=["BOTTOM", "TOP", "LEFT", "RIGHT"],
        width=92,
        height=26,
    ).pack(side="left", padx=2)

    def _populate_plot_entries(p: PlotInfo) -> None:
        plot_len_e.delete(0, "end")
        if p.length_mm > 0:
            plot_len_e.insert(0, f"{p.length_mm:g}")
        plot_wid_e.delete(0, "end")
        if p.width_mm > 0:
            plot_wid_e.insert(0, f"{p.width_mm:g}")
        plot_xd_e.delete(0, "end")
        if p.target_build_m2 > 0:
            plot_xd_e.insert(0, f"{p.target_build_m2:g}")
        plot_floors_e.delete(0, "end")
        plot_floors_e.insert(0, str(max(1, p.floors)))
        plot_front_sb_e.delete(0, "end")
        if p.front_setback_mm > 0:
            plot_front_sb_e.insert(0, f"{p.front_setback_mm:g}")
        plot_rear_sb_e.delete(0, "end")
        if p.rear_setback_mm > 0:
            plot_rear_sb_e.insert(0, f"{p.rear_setback_mm:g}")
        edge = (p.frontage_edge or "BOTTOM").strip().upper()
        plot_front_var.set(edge if edge in {"BOTTOM", "TOP", "LEFT", "RIGHT"} else "BOTTOM")

    def on_read_land_title() -> None:
        from tkinter import filedialog

        path = filedialog.askopenfilename(
            title="Chọn ảnh hoặc PDF Sổ đỏ / Giấy chứng nhận QSDĐ",
            filetypes=[("Ảnh / PDF Sổ đỏ", "*.jpg *.jpeg *.png *.webp *.bmp *.pdf"), ("Tất cả file", "*.*")],
        )
        if not path:
            return
        try:
            img_b64, doc_text = load_document_for_vision(path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Lỗi đọc file", f"Không mở được file Sổ đỏ: {exc}")
            return
        land_btn.configure(state="disabled", text="Đang đọc...")
        ctx.append_log(f"Đang gửi Sổ đỏ '{Path(path).name}' để AI đọc kích thước khu đất...")
        cur_state = ctx.cad.get_drawing_state() if ctx.cad.is_connected() else None
        prompt_text = build_land_title_prompt()
        if doc_text:
            prompt_text += f"\n\nNội dung chữ trích được từ PDF:\n{doc_text[:4000]}"

        def worker() -> None:
            plan = ctx.executor.plan(
                prompt_text,
                screenshot_b64=img_b64,
                drawing_state=cur_state,
            )

            def finish() -> None:
                land_btn.configure(state="normal", text="Check")
                parsed = parse_land_title(plan.reasoning)
                if parsed is None:
                    msg = (
                        "AI chưa trích được kích thước thửa đất từ ảnh Sổ đỏ. "
                        "Hãy kiểm tra Cài đặt AI (model có hỗ trợ ảnh) hoặc nhập Dài/Rộng đất thủ công."
                    )
                    ctx.append_log(msg)
                    messagebox.showwarning("Chưa đọc được Sổ đỏ", msg)
                    return
                if ctx.current_project.plot.target_build_m2 > 0 and parsed.target_build_m2 <= 0:
                    parsed.target_build_m2 = ctx.current_project.plot.target_build_m2
                elif parsed.target_build_m2 <= 0 and parsed.is_set:
                    parsed.target_build_m2 = parsed.max_build_m2
                ctx.current_project.plot = parsed
                _populate_plot_entries(parsed)
                refresh_rooms_box()
                info_msg = (
                    f"Đã đọc Sổ đỏ: {parsed.length_mm / 1000.0:.2f}m × {parsed.width_mm / 1000.0:.2f}m "
                    f"= {parsed.area_m2:.1f} m²"
                )
                if parsed.target_build_m2 > 0:
                    info_msg += f" | Gợi ý XD tối đa (QCVN): {parsed.target_build_m2:.1f} m² ({parsed.coverage_pct:.1f}%)"
                info_msg += "."
                if parsed.note:
                    info_msg += f" ({parsed.note})"
                ctx.append_log(info_msg)
                messagebox.showinfo("Đã đọc Sổ đỏ", info_msg + "\n\nBạn kiểm tra lại số đo trước khi dựng CAD nhé!")

            ctx.root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    land_btn = ctx.ctk.CTkButton(
        plot_row,
        text="Check",
        command=on_read_land_title,
        height=26,
        width=82,
        fg_color="#8b2635",
        hover_color="#a83244",
    )
    land_btn.pack(side="right")

    rm_row = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    rm_row.pack(fill="x", padx=6, pady=(4, 2))
    rm_name_e = ctx.ctk.CTkEntry(rm_row, placeholder_text="Tên phòng", width=115)
    rm_name_e.pack(side="left", padx=(0, 3))
    rm_len_e = ctx.ctk.CTkEntry(rm_row, placeholder_text="Dài mm", width=70)
    rm_len_e.pack(side="left", padx=2)
    rm_wid_e = ctx.ctk.CTkEntry(rm_row, placeholder_text="Rộng mm", width=70)
    rm_wid_e.pack(side="left", padx=2)
    rm_h_e = ctx.ctk.CTkEntry(rm_row, placeholder_text="Cao", width=55)
    rm_h_e.insert(0, "3000")
    rm_h_e.pack(side="left", padx=2)
    rm_note_e = ctx.ctk.CTkEntry(
        rm_row,
        placeholder_text="Cửa đi/sổ, hkt, cột, dầm, cos.d 2.85, thoát mưa/sàn",
    )
    rm_note_e.pack(side="left", fill="x", expand=True, padx=(2, 0))

    rm_opts_row = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    rm_opts_row.pack(fill="x", padx=6, pady=(2, 2))
    ctx.ctk.CTkLabel(rm_opts_row, text="Tường:", width=44, anchor="w").pack(side="left")
    wall_var = tk.StringVar(value="110")
    ctx.ctk.CTkOptionMenu(rm_opts_row, variable=wall_var, values=["110", "220"], width=62, height=26).pack(side="left", padx=(0, 6))
    ctx.ctk.CTkLabel(
        rm_opts_row,
        text="AI đọc tọa độ (x, y) từ phác thảo / PDF",
        text_color="#94a3b8",
        font=("", 11),
    ).pack(side="left", padx=(2, 4))

    def on_read_sketch() -> None:
        from tkinter import filedialog

        path = filedialog.askopenfilename(
            title="Chọn ảnh hoặc PDF phác thảo tay",
            filetypes=[("Ảnh / PDF phác thảo", "*.jpg *.jpeg *.png *.webp *.bmp *.pdf"), ("Tất cả file", "*.*")],
        )
        if not path:
            return
        try:
            sketch_b64, doc_text = load_document_for_vision(path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Lỗi đọc file", f"Không mở được file phác thảo: {exc}")
            return
        sketch_btn.configure(state="disabled", text="Đang đọc...")
        ctx.append_log(f"Đang gửi phác thảo '{Path(path).name}' để AI đọc số đo phòng...")
        cur_state = ctx.cad.get_drawing_state() if ctx.cad.is_connected() else None
        prompt_text = build_sketch_prompt()
        if doc_text:
            prompt_text += f"\n\nNội dung chữ trích được từ PDF:\n{doc_text[:4000]}"

        def worker() -> None:
            plan = ctx.executor.plan(
                prompt_text,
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
                    ctx.append_log(msg)
                    messagebox.showwarning("Chưa đọc được phác thảo", msg)
                    return
                if ctx.current_project.rooms:
                    choice = messagebox.askyesnocancel(
                        "Thay thế hay Cộng thêm?",
                        f"AI đọc được {len(parsed)} phòng mới (đang có {len(ctx.current_project.rooms)} phòng).\n\n"
                        "• Chọn YES = Thay thế toàn bộ danh sách cũ\n"
                        "• Chọn NO = Cộng thêm vào cuối danh sách\n"
                        "• Chọn Cancel = Hủy bỏ",
                    )
                    if choice is None:
                        ctx.append_log("Đã hủy nhập phòng từ ảnh phác thảo.")
                        return
                    if choice:
                        ctx.current_project.rooms = parsed
                        action_lbl = "Thay thế bằng"
                    else:
                        ctx.current_project.rooms.extend(parsed)
                        action_lbl = "Cộng thêm"
                else:
                    ctx.current_project.rooms.extend(parsed)
                    action_lbl = "Đã đọc"
                _reset_room_form()
                refresh_rooms_box()
                ctx.append_log(f"{action_lbl} {len(parsed)} phòng từ ảnh phác thảo — bạn rà lại số đo rồi bấm 'Dựng mặt bằng hiện trạng CAD'.")

            ctx.root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    sketch_btn = ctx.ctk.CTkButton(
        rm_opts_row,
        text="Đọc phác thảo",
        command=on_read_sketch,
        height=26,
        width=92,
        fg_color="#2b6cb0",
        hover_color="#1d4e89",
    )
    sketch_btn.pack(side="right")

    rooms_box = ctx.ctk.CTkTextbox(parent, height=84)
    rooms_box.pack(fill="x", padx=6, pady=(4, 2))

    editing_room_idx: dict[str, int | None] = {"i": None}
    room_pick_var = tk.StringVar(value="(Chưa có phòng)")
    room_pick_row = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    room_pick_row.pack(fill="x", padx=6, pady=(0, 3))
    room_pick_menu = ctx.ctk.CTkOptionMenu(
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
        return idx if 0 <= idx < len(ctx.current_project.rooms) else None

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
            ctx.current_project.project_name = p_name
        ctx.current_project.client_name = client_entry.get().strip()

        def _fnum(raw: str) -> float:
            try:
                v = float(raw.strip())
            except ValueError:
                return 0.0
            return v if v > 0 else 0.0

        def _fint(raw: str) -> int:
            try:
                return max(1, int(raw.strip()))
            except ValueError:
                return 1

        ctx.current_project.plot.length_mm = _fnum(plot_len_e.get())
        ctx.current_project.plot.width_mm = _fnum(plot_wid_e.get())
        ctx.current_project.plot.target_build_m2 = _fnum(plot_xd_e.get())
        ctx.current_project.plot.floors = _fint(plot_floors_e.get())
        ctx.current_project.plot.front_setback_mm = _fnum(plot_front_sb_e.get())
        ctx.current_project.plot.rear_setback_mm = _fnum(plot_rear_sb_e.get())
        ctx.current_project.plot.frontage_edge = plot_front_var.get().strip().upper() or "BOTTOM"

    def refresh_rooms_box() -> None:
        rooms_box.delete("1.0", "end")
        p = ctx.current_project.plot
        is_new = ctx.current_project.project_mode == "NEW"
        if is_new:
            if p.is_set:
                p_line = f"[KHU ĐẤT] {p.length_mm / 1000.0:.2f}×{p.width_mm / 1000.0:.2f}m = {p.area_m2:.1f} m²"
                if p.target_build_m2 > 0:
                    chk = "✓" if p.is_coverage_valid else f"⚠ VƯỢT QCVN {p.max_coverage_pct:.0f}%"
                    p_line += f" | XD: {p.target_build_m2:.1f}m² ({p.coverage_pct:.1f}% {chk}) | Sân: {p.yard_m2:.1f}m²"
                else:
                    p_line += f" | Tối đa QCVN: {p.max_build_m2:.1f}m² ({p.max_coverage_pct:.0f}%)"
                rooms_box.insert("end", p_line + "\n")
                if p.front_setback_mm > 0 or p.rear_setback_mm > 0:
                    rooms_box.insert(
                        "end",
                        f"Mặt tiền: {p.frontage_edge} | Lùi trước: {p.front_setback_mm / 1000.0:g}m • Lùi sau: {p.rear_setback_mm / 1000.0:g}m\n",
                    )
                if p.floors > 1 and p.total_floor_m2 > 0:
                    rooms_box.insert("end", f"Tổng sàn ≈ {p.total_floor_m2:.1f} m² ({p.floors} tầng)\n")
                elif p.floors > 1:
                    rooms_box.insert("end", f"Quy mô: {p.floors} tầng\n")
                if p.note:
                    rooms_box.insert("end", f"Ghi chú đất: {p.note}\n")
            else:
                rooms_box.insert("end", "(Chưa có số đo đất. Nhập Dài × Rộng hoặc bấm 'Check'.)\n")
            if ctx.current_project.rooms:
                total = sum(r.area_m2 for r in ctx.current_project.rooms)
                rooms_box.insert("end", f"MB gợi ý ({len(ctx.current_project.rooms)} phòng, {total:.1f} m²):\n")
                pick_labels: list[str] = []
                for idx, r in enumerate(ctx.current_project.rooms, start=1):
                    pos_txt = (
                        f" • ({r.x_mm / 1000.0:.1f},{r.y_mm / 1000.0:.1f})m"
                        if r.x_mm is not None and r.y_mm is not None
                        else ""
                    )
                    rooms_box.insert(
                        "end",
                        f"  {idx}. {r.name}: {r.length_mm / 1000.0:.2f}×{r.width_mm / 1000.0:.2f}m ({r.area_m2:.1f}m²){pos_txt}\n",
                    )
                    pick_labels.append(f"{idx}. {r.name}")
                overlaps = detect_room_overlaps(ctx.current_project.rooms)
                if overlaps:
                    pair_txt = ", ".join(f"{a} ↔ {b}" for a, b in overlaps[:3])
                    rooms_box.insert("end", f"⚠ Chồng lấn phòng: {pair_txt}\n")
                out_rooms = detect_out_of_bounds_rooms(ctx.current_project.rooms, p)
                if out_rooms:
                    sb_label = "Vượt ranh đất / chỉ giới lùi" if (p.front_setback_mm > 0 or p.rear_setback_mm > 0) else "Vượt ranh đất"
                    rooms_box.insert("end", f"⚠ {sb_label}: {', '.join(out_rooms[:4])}\n")
                if p.is_set and p.max_build_m2 > 0 and total > p.max_build_m2 + 0.05:
                    rooms_box.insert(
                        "end",
                        f"⚠ Tổng MB gợi ý ({total:.1f} m²) > tối đa QCVN ({p.max_build_m2:.1f} m²)\n",
                    )
                cur_val = room_pick_var.get()
                room_pick_menu.configure(values=pick_labels, state="normal")
                room_pick_var.set(cur_val if cur_val in pick_labels else pick_labels[0])
                room_pick_row.pack(fill="x", padx=6, pady=(0, 3), after=rooms_box)
            else:
                room_pick_menu.configure(values=["(Chưa có phòng)"], state="disabled")
                room_pick_var.set("(Chưa có phòng)")
                room_pick_row.pack_forget()
            rooms_box.insert("end", f"→ File đính kèm hiện trạng: {len(ctx.current_project.site_photos)} file\n")
            return

        if not ctx.current_project.rooms:
            rooms_box.insert("end", "(Chưa có mặt bằng. Bấm 'Đọc phác thảo' (ảnh/PDF) hoặc '+ Thêm phòng'.)\n")
            room_pick_menu.configure(values=["(Chưa có phòng)"], state="disabled")
            room_pick_var.set("(Chưa có phòng)")
        else:
            total = sum(r.area_m2 for r in ctx.current_project.rooms)
            pick_labels: list[str] = []
            for idx, r in enumerate(ctx.current_project.rooms, start=1):
                note_txt = f" | {r.note}" if r.note else ""
                if r.x_mm is not None and r.y_mm is not None:
                    pos_txt = f"T{r.wall_mm:.0f}•({r.x_mm / 1000.0:.1f},{r.y_mm / 1000.0:.1f})m"
                else:
                    pos_txt = f"T{r.wall_mm:.0f}"
                rooms_box.insert(
                    "end",
                    f"{idx}. {r.name}: {r.length_mm:.0f}×{r.width_mm:.0f}×{r.height_mm:.0f} ({r.area_m2:.1f}m²) [{pos_txt}]{note_txt}\n",
                )
                pick_labels.append(f"{idx}. {r.name}")
            rooms_box.insert("end", f"→ Tổng: {total:.1f} m² | File hiện trạng: {len(ctx.current_project.site_photos)} file\n")
            overlaps = detect_room_overlaps(ctx.current_project.rooms)
            if overlaps:
                pair_txt = ", ".join(f"{a} ↔ {b}" for a, b in overlaps[:3])
                rooms_box.insert("end", f"⚠ Chồng lấn phòng: {pair_txt}\n")
            cur_val = room_pick_var.get()
            room_pick_menu.configure(values=pick_labels, state="normal")
            room_pick_var.set(cur_val if cur_val in pick_labels else pick_labels[-1])

    def on_add_room() -> None:
        edit_i = editing_room_idx["i"]
        fallback_num = (edit_i + 1) if edit_i is not None else (len(ctx.current_project.rooms) + 1)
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
        prev = (
            ctx.current_project.rooms[edit_i]
            if edit_i is not None and 0 <= edit_i < len(ctx.current_project.rooms)
            else None
        )
        room_obj = RoomMeasurement(
            name=name,
            length_mm=length,
            width_mm=width,
            height_mm=height,
            note=rm_note_e.get().strip(),
            wall_mm=float(wall_var.get() or 110.0),
            attach_dir=prev.attach_dir if prev else "RIGHT",
            door_edge=prev.door_edge if prev else "BOTTOM",
            window_edge=prev.window_edge if prev else "TOP",
            anchor_room=prev.anchor_room if prev else "",
            x_mm=prev.x_mm if prev else None,
            y_mm=prev.y_mm if prev else None,
        )
        if prev is not None and edit_i is not None:
            ctx.current_project.rooms[edit_i] = room_obj
            ctx.append_log(f"Đã cập nhật phòng #{edit_i + 1}: {room_obj.name}.")
        else:
            ctx.current_project.rooms.append(room_obj)
        _reset_room_form()
        refresh_rooms_box()

    def on_edit_room() -> None:
        idx = _selected_room_index()
        if idx is None:
            messagebox.showinfo("Chưa chọn phòng", "Hãy chọn 1 phòng trong danh sách để sửa.")
            return
        r = ctx.current_project.rooms[idx]
        if ctx.current_project.project_mode == "NEW":
            dlg = ctx.ctk.CTkToplevel(ctx.root)
            dlg.title(f"Sửa phòng gợi ý #{idx + 1}")
            dlg.geometry("420x270")
            dlg.attributes("-topmost", True)

            def _labeled_entry(parent_f: Any, label: str, val: str, w: int = 120) -> Any:
                ctx.ctk.CTkLabel(parent_f, text=label, width=62, anchor="w").pack(side="left")
                e = ctx.ctk.CTkEntry(parent_f, width=w, height=26)
                e.insert(0, val)
                e.pack(side="left", padx=(0, 8))
                return e

            r1 = ctx.ctk.CTkFrame(dlg, fg_color="transparent")
            r1.pack(fill="x", padx=14, pady=(12, 4))
            e_name = _labeled_entry(r1, "Tên:", r.name, w=180)
            e_wall = tk.StringVar(value="220" if r.wall_mm >= 180 else "110")
            ctx.ctk.CTkOptionMenu(r1, variable=e_wall, values=["110", "220"], width=68, height=26).pack(side="left")

            r2 = ctx.ctk.CTkFrame(dlg, fg_color="transparent")
            r2.pack(fill="x", padx=14, pady=4)
            e_len = _labeled_entry(r2, "Dài mm:", f"{r.length_mm:g}", w=95)
            e_wid = _labeled_entry(r2, "Rộng mm:", f"{r.width_mm:g}", w=95)

            r3 = ctx.ctk.CTkFrame(dlg, fg_color="transparent")
            r3.pack(fill="x", padx=14, pady=4)
            e_x = _labeled_entry(r3, "X mm:", "" if r.x_mm is None else f"{r.x_mm:g}", w=95)
            e_y = _labeled_entry(r3, "Y mm:", "" if r.y_mm is None else f"{r.y_mm:g}", w=95)

            r4 = ctx.ctk.CTkFrame(dlg, fg_color="transparent")
            r4.pack(fill="x", padx=14, pady=4)
            e_h = _labeled_entry(r4, "Cao mm:", f"{r.height_mm:g}", w=95)

            r5 = ctx.ctk.CTkFrame(dlg, fg_color="transparent")
            r5.pack(fill="x", padx=14, pady=4)
            e_note = _labeled_entry(r5, "Ghi chú:", r.note, w=300)

            def _save_edit() -> None:
                try:
                    n_len = float(e_len.get().strip())
                    n_wid = float(e_wid.get().strip())
                    n_h = float(e_h.get().strip() or 3000.0)
                    raw_x = e_x.get().strip()
                    raw_y = e_y.get().strip()
                    n_x = float(raw_x) if raw_x != "" else None
                    n_y = float(raw_y) if raw_y != "" else None
                except ValueError:
                    messagebox.showwarning("Sai định dạng số", "Kích thước và tọa độ X/Y phải là số (mm).", parent=dlg)
                    return
                if n_len <= 0 or n_wid <= 0:
                    messagebox.showwarning("Sai kích thước", "Dài và Rộng phải lớn hơn 0.", parent=dlg)
                    return
                ctx.current_project.rooms[idx] = RoomMeasurement(
                    name=e_name.get().strip() or r.name,
                    length_mm=n_len,
                    width_mm=n_wid,
                    height_mm=n_h,
                    note=e_note.get().strip(),
                    wall_mm=float(e_wall.get() or 110.0),
                    attach_dir=r.attach_dir,
                    door_edge=r.door_edge,
                    window_edge=r.window_edge,
                    anchor_room=r.anchor_room,
                    x_mm=n_x,
                    y_mm=n_y,
                )
                dlg.destroy()
                refresh_rooms_box()
                ctx.append_log(f"Đã cập nhật phòng gợi ý #{idx + 1}: {ctx.current_project.rooms[idx].name}.")

            brow = ctx.ctk.CTkFrame(dlg, fg_color="transparent")
            brow.pack(fill="x", padx=14, pady=(12, 10))
            ctx.ctk.CTkButton(brow, text="Lưu sửa", command=_save_edit, fg_color="#d97706", hover_color="#b45309").pack(
                side="left", fill="x", expand=True, padx=(0, 6)
            )
            ctx.ctk.CTkButton(brow, text="Hủy", command=dlg.destroy, width=72, fg_color="#3b4252").pack(side="right")
            return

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
        editing_room_idx["i"] = idx
        add_room_btn.configure(text="Lưu sửa", fg_color="#d97706")

    def on_delete_one_room() -> None:
        idx = _selected_room_index()
        if idx is None:
            messagebox.showinfo("Chưa chọn phòng", "Hãy chọn 1 phòng trong danh sách để xóa.")
            return
        removed = ctx.current_project.rooms.pop(idx)
        _reset_room_form()
        refresh_rooms_box()
        ctx.append_log(f"Đã xóa phòng #{idx + 1}: {removed.name}.")

    def on_clear_rooms() -> None:
        if not ctx.current_project.rooms:
            return
        if not messagebox.askyesno("Xóa hết phòng?", f"Xóa toàn bộ {len(ctx.current_project.rooms)} phòng khỏi danh sách?"):
            return
        ctx.current_project.rooms.clear()
        _reset_room_form()
        refresh_rooms_box()

    def _move_room(delta: int) -> None:
        idx = _selected_room_index()
        if idx is None:
            return
        new_idx = idx + delta
        if not (0 <= new_idx < len(ctx.current_project.rooms)):
            return
        rooms = ctx.current_project.rooms
        rooms[idx], rooms[new_idx] = rooms[new_idx], rooms[idx]
        _reset_room_form()
        refresh_rooms_box()
        room_pick_var.set(f"{new_idx + 1}. {rooms[new_idx].name}")
        ctx.append_log(f"Đã chuyển '{rooms[new_idx].name}' sang vị trí #{new_idx + 1}.")

    ctx.ctk.CTkButton(room_pick_row, text="↑", command=lambda: _move_room(-1), width=28, height=26, fg_color="#3b4252").pack(side="left", padx=1)
    ctx.ctk.CTkButton(room_pick_row, text="↓", command=lambda: _move_room(1), width=28, height=26, fg_color="#3b4252").pack(side="left", padx=1)
    ctx.ctk.CTkButton(room_pick_row, text="Sửa", command=on_edit_room, width=48, height=26, fg_color="#d97706", hover_color="#b45309").pack(side="left", padx=2)
    ctx.ctk.CTkButton(room_pick_row, text="Xóa 1", command=on_delete_one_room, width=52, height=26, fg_color="#8b2635", hover_color="#a83244").pack(side="left", padx=2)
    ctx.ctk.CTkButton(room_pick_row, text="Xóa hết", command=on_clear_rooms, width=60, height=26, fg_color="#3b4252").pack(side="right", padx=(2, 0))

    def on_import_site_photos() -> None:
        from tkinter import filedialog

        sync_project_fields()
        paths = filedialog.askopenfilenames(
            title="Chọn file hiện trạng (Ảnh / PDF / Video)",
            filetypes=[
                ("Hiện trạng (Ảnh / PDF / Video)", "*.jpg *.jpeg *.png *.webp *.bmp *.pdf *.mp4 *.mov *.avi *.mkv *.webm *.m4v"),
                ("PDF", "*.pdf"),
                ("Ảnh", "*.jpg *.jpeg *.png *.webp *.bmp"),
                ("Video", "*.mp4 *.mov *.avi *.mkv *.webm *.m4v"),
                ("Tất cả file", "*.*"),
            ],
        )
        if not paths:
            return
        files = [p for p in paths if Path(p).suffix.lower() not in VIDEO_EXTENSIONS]
        videos = [p for p in paths if Path(p).suffix.lower() in VIDEO_EXTENSIONS]
        if files:
            added = import_site_photos(ctx.current_project, files, ctx.projects_dir)
            refresh_rooms_box()
            ctx.append_log(f"Đã lưu {len(added)} file hiện trạng vào dự án '{ctx.current_project.project_name}'.")
        if videos:
            ctx.append_log(f"Đang tách khung hình từ {len(videos)} video hiện trạng...")

            def worker() -> None:
                results = [import_site_video(ctx.current_project, v, ctx.projects_dir) for v in videos]

                def finish() -> None:
                    refresh_rooms_box()
                    for ok, _frames, msg in results:
                        ctx.append_log(msg)
                        if not ok:
                            messagebox.showwarning("Chưa tách được video", msg)

                ctx.root.after(0, finish)

            threading.Thread(target=worker, daemon=True).start()

    def on_save_project() -> None:
        sync_project_fields()
        ctx.current_project.concept_notes = ctx.concept_note_box.get("1.0", "end").strip()
        p_path = save_project(ctx.current_project, ctx.projects_dir)
        ctx.append_log(f"Đã lưu hồ sơ dự án: {p_path}")

    def _apply_loaded_project(loaded: ProjectData) -> None:
        ctx.current_project.project_name = loaded.project_name
        ctx.current_project.client_name = loaded.client_name
        ctx.current_project.stage = loaded.stage
        ctx.current_project.brief = loaded.brief
        ctx.current_project.rooms = loaded.rooms
        ctx.current_project.site_photos = loaded.site_photos
        ctx.current_project.concept_notes = loaded.concept_notes
        ctx.current_project.plot = loaded.plot
        ctx.current_project.project_mode = loaded.project_mode
        proj_name_entry.delete(0, "end")
        proj_name_entry.insert(0, loaded.project_name)
        client_entry.delete(0, "end")
        client_entry.insert(0, loaded.client_name)
        _populate_plot_entries(loaded.plot)
        _apply_project_mode("Xây mới" if loaded.project_mode == "NEW" else "Cải tạo")
        ctx.concept_note_box.delete("1.0", "end")
        if loaded.concept_notes:
            ctx.concept_note_box.insert("1.0", loaded.concept_notes)
        _reset_room_form()
        refresh_rooms_box()
        ctx.refresh_concept_history()
        concept_count = ctx.restore_concept_state()
        ctx.refresh_3dnt_tab()
        photo_note = f", {len(loaded.site_photos)} ảnh" if loaded.site_photos else ""
        c_note = f", {concept_count} bản Concept" if concept_count else ""
        ctx.append_log(f"Đã mở dự án: {loaded.project_name} ({len(loaded.rooms)} phòng{photo_note}{c_note}).")

    def on_open_project() -> None:
        from tkinter import filedialog

        saved = list_projects(ctx.projects_dir)
        if not saved:
            path = filedialog.askopenfilename(
                title="Mở file project.json",
                filetypes=[("Project JSON", "project.json *.json")],
            )
            if path:
                _apply_loaded_project(load_project(Path(path)))
            return

        picker = ctx.ctk.CTkToplevel(ctx.root)
        picker.title("Chọn dự án đã lưu")
        picker.geometry("430x300")
        picker.attributes("-topmost", True)
        ctx.ctk.CTkLabel(picker, text="Danh sách dự án hiện có:", anchor="w").pack(
            fill="x", padx=14, pady=(12, 4)
        )
        proj_labels = {
            f"{p.project_name} ({len(p.rooms)} phòng • {sum(r.area_m2 for r in p.rooms):.1f} m²)": p
            for p in saved
        }
        pick_var = tk.StringVar(value=next(iter(proj_labels)))
        ctx.ctk.CTkOptionMenu(picker, variable=pick_var, values=list(proj_labels.keys())).pack(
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

        brow = ctx.ctk.CTkFrame(picker, fg_color="transparent")
        brow.pack(fill="x", padx=14, pady=(12, 12))
        ctx.ctk.CTkButton(brow, text="Mở dự án này", command=load_selected, fg_color="#2d6a4f").pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ctx.ctk.CTkButton(brow, text="File khác...", command=browse_other, width=96, fg_color="#3b4252").pack(
            side="right"
        )

    def on_draw_survey_cad() -> None:
        sync_project_fields()
        if not ctx.cad.is_connected():
            conn_res = ctx.cad.connect()
            ctx.append_log(conn_res.message)
            ctx.refresh_state()
            if not conn_res.ok or not ctx.cad.is_connected():
                messagebox.showwarning(
                    "Chưa kết nối AutoCAD",
                    f"{conn_res.message}\n\nHãy mở AutoCAD kèm 1 bản vẽ trống (hoặc bấm 'Mở AutoCAD') rồi thử lại.",
                )
                return
        res = draw_survey_floorplan(
            ctx.cad,
            ctx.current_project.rooms,
            project_name=ctx.current_project.project_name,
            client_name=ctx.current_project.client_name,
            plot=ctx.current_project.plot if ctx.current_project.project_mode == "NEW" else None,
        )
        ctx.append_log(res.message)
        if res.ok:
            messagebox.showinfo("Đã dựng mặt bằng hiện trạng", res.message)
        else:
            messagebox.showwarning("Chưa dựng được mặt bằng", res.message)

    def on_open_site_photos_dir() -> None:
        import os

        sync_project_fields()
        photos_dir = project_dir(ctx.current_project.project_name, ctx.projects_dir) / "site_photos"
        if not photos_dir.is_dir():
            messagebox.showinfo(
                "Chưa có file hiện trạng",
                "Dự án chưa có thư mục site_photos/. Hãy bấm '+ Hiện trạng' để nạp ảnh/PDF/video trước.",
            )
            return
        try:
            if sys.platform == "win32":
                os.startfile(str(photos_dir))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(photos_dir)])
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Không mở được thư mục file hiện trạng", str(exc))

    def on_export_survey_report_click() -> None:
        sync_project_fields()
        p = ctx.current_project
        has_data = bool(p.rooms) or (p.project_mode == "NEW" and p.plot.is_set)
        if not has_data:
            msg = (
                "Hãy nhập số đo đất (Dài × Rộng) hoặc bấm 'Check' trước khi xuất file."
                if p.project_mode == "NEW"
                else "Hãy thêm ít nhất 1 phòng trước khi xuất file."
            )
            messagebox.showwarning("Chưa có dữ liệu", msg)
            return
        md_p, csv_p = export_survey_report(p, ctx.projects_dir)
        msg = f"Đã xuất file hiện trạng:\n- Markdown: {md_p}\n- Excel CSV: {csv_p}"
        ctx.append_log(msg)
        messagebox.showinfo("Đã xuất file", msg)

    def on_ai_suggest_layout() -> None:
        sync_project_fields()
        plot = ctx.current_project.plot
        if not plot.is_set:
            messagebox.showinfo(
                "Chưa có số đo đất",
                "Hãy nhập Dài × Rộng đất (mm) hoặc bấm 'Check' Sổ đỏ trước khi dùng AI gợi ý MB.",
            )
            return

        dlg = ctx.ctk.CTkToplevel(ctx.root)
        dlg.title("AI gợi ý mặt bằng (Xây mới)")
        dlg.geometry("460x210")
        dlg.attributes("-topmost", True)
        target_m2 = plot.target_build_m2 if plot.target_build_m2 > 0 else plot.max_build_m2
        ctx.ctk.CTkLabel(
            dlg,
            text=(
                f"Đất: {plot.length_mm / 1000.0:.2f}×{plot.width_mm / 1000.0:.2f}m = {plot.area_m2:.1f} m² "
                f"| XD mục tiêu: {target_m2:.1f} m² | {max(1, plot.floors)} tầng"
            ),
            anchor="w",
            text_color="#94a3b8",
            font=("", 11),
        ).pack(fill="x", padx=14, pady=(12, 4))
        ctx.ctk.CTkLabel(dlg, text="Yêu cầu công năng (phòng cần bố trí):", anchor="w").pack(
            fill="x", padx=14, pady=(2, 2)
        )
        brief_box = ctx.ctk.CTkTextbox(dlg, height=64)
        brief_box.pack(fill="x", padx=14, pady=(0, 8))
        brief_box.insert("1.0", "1 phòng khách, 1 phòng ngủ, 1 khu bếp, 1 WC")

        def _submit() -> None:
            brief = brief_box.get("1.0", "end").strip()
            if not brief:
                messagebox.showwarning("Thiếu yêu cầu", "Hãy nhập công năng cần bố trí.", parent=dlg)
                return
            dlg.destroy()
            if ctx.current_project.rooms and not messagebox.askyesno(
                "Thay thế mặt bằng gợi ý?",
                f"Đang có {len(ctx.current_project.rooms)} phòng gợi ý. Thay thế bằng phương án AI mới?",
            ):
                return
            ai_layout_btn.configure(state="disabled", text="Đang gợi ý...")
            ctx.append_log(f"Đang yêu cầu AI gợi ý MB trên đất {plot.area_m2:.1f} m²: {brief}")
            cur_state = ctx.cad.get_drawing_state() if ctx.cad.is_connected() else None
            prompt_text = build_program_layout_prompt(plot, brief)

            def worker() -> None:
                plan = ctx.executor.plan(prompt_text, drawing_state=cur_state)

                def finish() -> None:
                    ai_layout_btn.configure(state="normal", text="AI gợi ý")
                    rooms = parse_sketch_rooms(plan.reasoning)
                    if not rooms:
                        msg = (
                            "AI chưa trả được danh sách phòng hợp lệ. "
                            "Hãy kiểm tra Cài đặt AI hoặc thử mô tả công năng rõ hơn."
                        )
                        ctx.append_log(msg)
                        messagebox.showwarning("Chưa gợi ý được MB", msg)
                        return
                    ctx.current_project.rooms = rooms
                    refresh_rooms_box()
                    total = sum(r.area_m2 for r in rooms)
                    overlaps = detect_room_overlaps(rooms)
                    out_rooms = detect_out_of_bounds_rooms(rooms, plot)
                    info = f"AI đã gợi ý {len(rooms)} phòng ({total:.1f} m² trên đất {plot.area_m2:.1f} m²)."
                    if overlaps:
                        pair_txt = ", ".join(f"{a} ↔ {b}" for a, b in overlaps[:3])
                        info += f"\n⚠ Cảnh báo chồng lấn: {pair_txt}"
                    if out_rooms:
                        info += f"\n⚠ Cảnh báo vượt ranh đất: {', '.join(out_rooms[:4])}"
                    if plot.is_set and plot.max_build_m2 > 0 and total > plot.max_build_m2 + 0.05:
                        info += f"\n⚠ Tổng diện tích gợi ý vượt mức QCVN tối đa ({plot.max_build_m2:.1f} m²)."
                    ctx.append_log(info)
                    messagebox.showinfo(
                        "Đã gợi ý mặt bằng",
                        info + "\n\nBạn có thể bấm 'Vẽ tay' để xem/ghi chú hoặc 'Dựng ranh đất CAD' để vẽ lên AutoCAD.",
                    )

                ctx.root.after(0, finish)

            threading.Thread(target=worker, daemon=True).start()

        btn_row = ctx.ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=(0, 10))
        ctx.ctk.CTkButton(btn_row, text="Gợi ý MB", command=_submit, fg_color="#6b46c1", hover_color="#553c9a").pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ctx.ctk.CTkButton(btn_row, text="Hủy", command=dlg.destroy, width=72, fg_color="#3b4252").pack(side="right")

    rm_btn_row = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    rm_btn_row.pack(fill="x", padx=6, pady=(2, 4))
    ai_layout_btn = ctx.ctk.CTkButton(
        rm_btn_row,
        text="AI gợi ý",
        command=on_ai_suggest_layout,
        width=84,
        height=28,
        fg_color="#6b46c1",
        hover_color="#553c9a",
    )
    add_room_btn = ctx.ctk.CTkButton(rm_btn_row, text="+ Thêm phòng", command=on_add_room, width=96, height=28)
    add_room_btn.pack(side="left", padx=(0, 3))
    import_photos_btn = ctx.ctk.CTkButton(rm_btn_row, text="+ Hiện trạng", command=on_import_site_photos, width=88, height=28, fg_color="#0f766e")
    import_photos_btn.pack(side="left", padx=2)
    ctx.ctk.CTkButton(rm_btn_row, text="Mở file", command=on_open_site_photos_dir, width=58, height=28, fg_color="#3b4252").pack(side="left", padx=2)
    ctx.ctk.CTkButton(rm_btn_row, text="Xuất file", command=on_export_survey_report_click, width=64, height=28, fg_color="#2b6cb0").pack(side="left", padx=2)
    ctx.ctk.CTkButton(rm_btn_row, text="Mở", command=on_open_project, width=42, height=28, fg_color="#3b4252").pack(side="right", padx=(2, 0))
    ctx.ctk.CTkButton(rm_btn_row, text="Lưu", command=on_save_project, width=46, height=28, fg_color="#2d6a4f").pack(side="right", padx=2)

    def on_open_markup_pad() -> None:
        import tempfile
        from tkinter import simpledialog

        from PIL import Image, ImageTk

        sync_project_fields()
        canvas_w, canvas_h = 900, 570
        strokes: list[MarkupStroke] = []
        active_tool = tk.StringVar(value="Bút")
        active_color = tk.StringVar(value="#ef4444")
        tool_map = {"Bút": "pen", "Đường": "line", "Mũi tên": "arrow", "Chữ": "text"}
        color_map = {"Đỏ": "#ef4444", "Xanh": "#38bdf8", "Vàng": "#facc15", "Trắng": "#f8fafc"}

        win = ctx.ctk.CTkToplevel(ctx.root)
        win.title("Vẽ tay / Ghi chú trực tiếp lên hiện trạng")
        win.geometry(f"{canvas_w + 28}x{canvas_h + 76}")
        win.attributes("-topmost", True)

        bar = ctx.ctk.CTkFrame(win, fg_color="transparent")
        bar.pack(fill="x", padx=12, pady=(8, 4))
        ctx.ctk.CTkSegmentedButton(
            bar, values=list(tool_map.keys()), variable=active_tool, height=28
        ).pack(side="left", padx=(0, 8))

        def _pick_color(label: str) -> None:
            active_color.set(color_map.get(label, "#ef4444"))

        color_var = tk.StringVar(value="Đỏ")
        ctx.ctk.CTkOptionMenu(
            bar, variable=color_var, values=list(color_map.keys()), command=_pick_color, width=74, height=28
        ).pack(side="left", padx=(0, 8))

        canvas = tk.Canvas(
            win,
            width=canvas_w,
            height=canvas_h,
            bg="#0f172a",
            highlightthickness=1,
            highlightbackground="#334155",
            cursor="crosshair",
        )
        canvas.pack(padx=12, pady=4)

        # Render current floorplan/plot as crisp background image
        plot_arg = ctx.current_project.plot if ctx.current_project.project_mode == "NEW" else None
        with tempfile.TemporaryDirectory() as tmp:
            bg_path = Path(tmp) / "bg.png"
            render_markup_png(
                rooms=ctx.current_project.rooms,
                plot=plot_arg,
                strokes=[],
                output_path=bg_path,
                size=(canvas_w, canvas_h),
                project_name=ctx.current_project.project_name,
            )
            bg_img = Image.open(bg_path).copy()
        bg_photo = ImageTk.PhotoImage(bg_img)
        canvas._bg_photo = bg_photo  # type: ignore[attr-defined]
        canvas.create_image(0, 0, anchor="nw", image=bg_photo, tags=("bg",))

        drag_state: dict[str, Any] = {"stroke": None, "item_ids": []}

        def _redraw_all() -> None:
            canvas.delete("markup")
            for st in strokes:
                pts = [(x * canvas_w, y * canvas_h) for x, y in st.points]
                if not pts:
                    continue
                if st.kind == "text" and st.text:
                    canvas.create_text(
                        pts[0][0], pts[0][1], text=st.text, fill=st.color,
                        anchor="nw", font=("Arial", 13, "bold"), tags=("markup",),
                    )
                elif st.kind == "pen" and len(pts) >= 2:
                    flat = [c for p in pts for c in p]
                    canvas.create_line(*flat, fill=st.color, width=st.width, capstyle="round", smooth=True, tags=("markup",))
                elif st.kind == "line" and len(pts) >= 2:
                    canvas.create_line(pts[0][0], pts[0][1], pts[-1][0], pts[-1][1], fill=st.color, width=st.width, tags=("markup",))
                elif st.kind == "arrow" and len(pts) >= 2:
                    canvas.create_line(pts[0][0], pts[0][1], pts[-1][0], pts[-1][1], fill=st.color, width=st.width, arrow="last", tags=("markup",))

        def _on_press(ev: Any) -> None:
            kind = tool_map.get(active_tool.get(), "pen")
            nx, ny = ev.x / canvas_w, ev.y / canvas_h
            if kind == "text":
                txt = simpledialog.askstring("Ghi chú trên bản vẽ", "Nhập nội dung ghi chú:", parent=win)
                if txt and txt.strip():
                    strokes.append(MarkupStroke(kind="text", color=active_color.get(), width=3, points=[(nx, ny)], text=txt.strip()))
                    _redraw_all()
                return
            st = MarkupStroke(kind=kind, color=active_color.get(), width=3, points=[(nx, ny)])
            drag_state["stroke"] = st
            drag_state["preview_id"] = None

        def _on_drag(ev: Any) -> None:
            st = drag_state.get("stroke")
            if st is None:
                return
            nx, ny = ev.x / canvas_w, ev.y / canvas_h
            if st.kind == "pen":
                prev = st.points[-1]
                st.points.append((nx, ny))
                canvas.create_line(
                    prev[0] * canvas_w, prev[1] * canvas_h, ev.x, ev.y,
                    fill=st.color, width=st.width, capstyle="round", tags=("markup",),
                )
            else:
                if drag_state.get("preview_id") is not None:
                    canvas.delete(drag_state["preview_id"])
                p0 = st.points[0]
                arrow_opt = "last" if st.kind == "arrow" else "none"
                drag_state["preview_id"] = canvas.create_line(
                    p0[0] * canvas_w, p0[1] * canvas_h, ev.x, ev.y,
                    fill=st.color, width=st.width, arrow=arrow_opt, tags=("markup",),
                )

        def _on_release(ev: Any) -> None:
            st = drag_state.get("stroke")
            if st is None:
                return
            nx, ny = ev.x / canvas_w, ev.y / canvas_h
            if st.kind != "pen":
                st.points.append((nx, ny))
            if len(st.points) >= 2:
                strokes.append(st)
            drag_state["stroke"] = None
            drag_state["preview_id"] = None
            _redraw_all()

        canvas.bind("<ButtonPress-1>", _on_press)
        canvas.bind("<B1-Motion>", _on_drag)
        canvas.bind("<ButtonRelease-1>", _on_release)

        def _undo() -> None:
            if strokes:
                strokes.pop()
                _redraw_all()

        def _clear() -> None:
            if strokes and messagebox.askyesno("Xóa nét vẽ", "Xóa toàn bộ nét vẽ tay hiện tại?", parent=win):
                strokes.clear()
                _redraw_all()

        def _save_markup() -> None:
            out_path = save_markup_to_project(ctx.current_project, strokes, ctx.projects_dir)
            refresh_rooms_box()
            msg = f"Đã lưu ảnh vẽ tay hiện trạng: {out_path.name}"
            ctx.append_log(msg)
            messagebox.showinfo("Đã lưu ghi chú vẽ tay", f"{msg}\n\nThư mục: {out_path.parent}", parent=win)

        ctx.ctk.CTkButton(bar, text="Lưu ảnh", command=_save_markup, width=82, height=28, fg_color="#2d6a4f").pack(side="right", padx=(4, 0))
        ctx.ctk.CTkButton(bar, text="Xóa nét", command=_clear, width=68, height=28, fg_color="#8b2635").pack(side="right", padx=2)
        ctx.ctk.CTkButton(bar, text="Hoàn tác", command=_undo, width=72, height=28, fg_color="#3b4252").pack(side="right", padx=2)

    def on_go_to_concept() -> None:
        sync_project_fields()
        cur_note = ctx.concept_note_box.get("1.0", "end").strip()
        is_placeholder = (not cur_note) or cur_note.startswith("Đề bài: công năng, phong cách")
        if is_placeholder:
            summary = build_concept_handoff_summary(ctx.current_project)
            ctx.concept_note_box.delete("1.0", "end")
            ctx.concept_note_box.insert("1.0", summary)
            ctx.append_log("Đã tự động chuyển tóm tắt từ Tab 1 sang đề bài Concept.")
        ctx.workflow_tabs.set("2. Concept")

    s1_act = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    s1_act.pack(fill="x", padx=6, pady=(2, 4))
    draw_cad_btn = ctx.ctk.CTkButton(s1_act, text="Dựng mặt bằng CAD", command=on_draw_survey_cad, height=32)
    draw_cad_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))
    ctx.ctk.CTkButton(s1_act, text="Vẽ tay", command=on_open_markup_pad, width=72, height=32, fg_color="#b45309", hover_color="#92400e").pack(side="left", padx=(0, 4))
    ctx.ctk.CTkButton(s1_act, text="Sang Concept →", command=on_go_to_concept, width=118, height=32, fg_color="#1d4e89").pack(side="right")

    _ui_refs.update(
        {
            "rm_row": rm_row,
            "rm_opts_row": rm_opts_row,
            "rooms_box": rooms_box,
            "room_pick_row": room_pick_row,
            "add_room_btn": add_room_btn,
            "ai_layout_btn": ai_layout_btn,
            "import_photos_btn": import_photos_btn,
            "draw_cad_btn": draw_cad_btn,
            "refresh_rooms_box_ref": refresh_rooms_box,
        }
    )
    _apply_project_mode("Xây mới" if ctx.current_project.project_mode == "NEW" else "Cải tạo")


    # Register cross-tab hooks on shared context
    ctx.sync_project_fields = sync_project_fields
    ctx.on_save_project = on_save_project
