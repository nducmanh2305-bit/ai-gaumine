"""Tab 2 builder: Triển khai Concept (PA1 Base / PA2 Phụ + ISO + Moodboard)."""

from __future__ import annotations

import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Any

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
from app.project import project_dir, save_project
from app.screen_context.reference_store import (
    add_reference_files,
    build_reference_context,
    import_iso_from_dwg,
    list_references,
)

from .context import UiContext


def build_concept_tab(parent: Any, ctx: UiContext) -> None:
    # ---- TAB 2: TRIỂN KHAI CONCEPT (PA1 CHÍNH / PA2 PHỤ + ISO + MOODBOARD) ----
    company_iso_dir = Path(__file__).resolve().parent.parent.parent / "data" / "company_iso"

    c_top = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    c_top.pack(fill="x", padx=6, pady=(4, 2))
    proj_type_var = tk.StringVar(value="Đa công trình")
    ctx.ctk.CTkComboBox(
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
                ok, msg = import_iso_from_dwg(p, cad=ctx.cad, iso_dir=ctx.company_iso_dir)
                messages.append(msg)
                ctx.append_log(msg)
                if not ok:
                    messagebox.showwarning("Chưa trích được ISO .dwg", msg)
            else:
                normal_paths.append(p)
        if normal_paths:
            added = add_reference_files(normal_paths, note="ISO công ty", store_dir=ctx.company_iso_dir)
            msg = f"Đã nạp {len(added)} tài liệu ISO công ty làm quy chuẩn Concept."
            messages.append(msg)
            ctx.append_log(msg)
        iso_btn.configure(text=f"ISO ({len(list_references(ctx.company_iso_dir))})")
        if messages:
            messagebox.showinfo("Kho ISO công ty", "\n\n".join(messages))

    iso_count = len(list_references(ctx.company_iso_dir))
    iso_btn = ctx.ctk.CTkButton(
        c_top,
        text=f"ISO ({iso_count})" if iso_count else "Nạp ISO công ty",
        command=on_load_company_iso,
        width=118,
        height=28,
        fg_color="#3b4252",
    )
    iso_btn.pack(side="left", padx=2)

    base_var = tk.StringVar(value="PA1")
    ctx.ctk.CTkOptionMenu(c_top, variable=base_var, values=["PA1", "PA2"], width=72, height=28).pack(side="right")
    ctx.ctk.CTkLabel(c_top, text="Base:", width=38, anchor="e").pack(side="right", padx=(4, 2))

    concept_note_box = ctx.ctk.CTkTextbox(parent, height=82)
    concept_note_box.pack(fill="x", padx=6, pady=(4, 2))
    concept_note_box.insert("1.0", "Đề bài: công năng, phong cách, ngân sách dự kiến...")

    client_fb_entry = ctx.ctk.CTkEntry(
        parent,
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
        ctx.append_log(f"Đã chọn {len(concept_swatches)} ảnh vật liệu thực tế cho Moodboard.")

    c_mid = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    c_mid.pack(fill="x", padx=6, pady=(2, 2))
    swatch_btn = ctx.ctk.CTkButton(
        c_mid, text="Ảnh vật liệu", command=on_pick_swatches, width=90, height=26, fg_color="#0f766e"
    )
    swatch_btn.pack(side="left", padx=(0, 4))

    history_var = tk.StringVar(value="(Chưa có bản)")
    ctx.history_var = history_var
    ctx.history_map.clear()
    history_list: list[ConceptPackage] = []

    def refresh_concept_history() -> None:
        concepts_dir = ctx.config.resolve_export_dir() / "CONCEPTS"
        pkgs = [
            p for p in list_concept_packages(concepts_dir)
            if p.project_name.strip().lower() == ctx.current_project.project_name.strip().lower()
        ]
        ctx.history_map.clear()
        history_list.clear()
        history_list.extend(pkgs)
        if not pkgs:
            history_menu.configure(values=["(Chưa có bản)"], state="disabled")
            ctx.history_var.set("(Chưa có bản)")
            return
        labels: list[str] = []
        for p in pkgs:
            tag = " ★" if p.status == "APPROVED" else ""
            lbl = f"{p.version} ({p.selected_base}){tag}"
            ctx.history_map[lbl] = p
            labels.append(lbl)
        history_menu.configure(values=labels, state="normal")
        ctx.history_var.set(labels[-1])

    def on_view_history_concept() -> None:
        pkg = ctx.history_map.get(ctx.history_var.get()) or ctx.latest_concept_pkg.get("pkg")
        if pkg is None:
            messagebox.showinfo("Chưa có Concept", "Hãy bấm 'AI Lập 2 PA (PA1/PA2)' để tạo bản V1 trước.")
            return
        ctx.latest_concept_pkg["pkg"] = pkg
        base_var.set(pkg.selected_base)
        concepts_dir = ctx.config.resolve_export_dir() / "CONCEPTS"
        sw = [Path(x) for x in pkg.swatch_files if Path(x).is_file()] or concept_swatches or None
        json_p, _ = save_concept_package(pkg, concepts_dir)
        png_p = concepts_dir / f"{json_p.stem}.png"
        render_concept_board(pkg, png_p, swatch_paths=sw)
        show_concept_board_popup(pkg, png_p)

    def on_compare_concept_versions() -> None:
        if len(history_list) < 2:
            messagebox.showinfo("Chưa đủ bản", "Cần ít nhất 2 phiên bản Concept (VD: V1, V2) để so sánh.")
            return
        cur_pkg = ctx.history_map.get(ctx.history_var.get()) or history_list[-1]
        idx = next((i for i, p in enumerate(history_list) if p.version == cur_pkg.version), len(history_list) - 1)
        prev_pkg = history_list[idx - 1] if idx > 0 else history_list[-2]
        if prev_pkg.version == cur_pkg.version:
            messagebox.showinfo("Không có bản khác", "Hãy chọn 1 bản mới hơn để so sánh với bản trước đó.")
            return
        report = diff_concept_packages(prev_pkg, cur_pkg)
        ctx.append_log(report)
        messagebox.showinfo(f"So sánh {prev_pkg.version} → {cur_pkg.version}", report)

    def on_delete_concept_version() -> None:
        pkg = ctx.history_map.get(ctx.history_var.get())
        if pkg is None:
            messagebox.showinfo("Chưa chọn bản", "Chưa có phiên bản Concept nào để xóa.")
            return
        if not messagebox.askyesno(
            "Xác nhận xóa Concept",
            f"Xóa phiên bản {pkg.version} ({pkg.project_name})?\n(Sẽ xóa file .json/.md/.png/.pdf của bản này.)",
        ):
            return
        concepts_dir = ctx.config.resolve_export_dir() / "CONCEPTS"
        removed = delete_concept_package(pkg, concepts_dir)
        if ctx.latest_concept_pkg.get("pkg") and ctx.latest_concept_pkg["pkg"].version == pkg.version:
            ctx.latest_concept_pkg["pkg"] = None
        refresh_concept_history()
        ctx.append_log(f"Đã xóa Concept {pkg.version} ({removed} file).")

    def on_export_concept_pdf_click() -> None:
        pkg = ctx.history_map.get(ctx.history_var.get()) or ctx.latest_concept_pkg.get("pkg")
        if pkg is None:
            messagebox.showinfo("Chưa có Concept", "Hãy tạo hoặc chọn 1 phiên bản Concept trước khi xuất PDF.")
            return
        concepts_dir = ctx.config.resolve_export_dir() / "CONCEPTS"
        sw = [Path(x) for x in pkg.swatch_files if Path(x).is_file()] or concept_swatches or None
        json_p, _ = save_concept_package(pkg, concepts_dir)
        pdf_p = concepts_dir / f"{json_p.stem}.pdf"
        export_concept_pdf(pkg, pdf_p, swatch_paths=sw)
        ctx.append_log(f"Đã xuất PDF Concept trình khách hàng:\n- {pdf_p}")
        messagebox.showinfo("Đã xuất PDF Concept", f"Đã xuất file PDF:\n{pdf_p}")

    history_menu = ctx.ctk.CTkOptionMenu(
        c_mid, variable=ctx.history_var, values=["(Chưa có bản)"], width=112, height=26, state="disabled"
    )
    history_menu.pack(side="left", padx=(0, 3))
    ctx.ctk.CTkButton(c_mid, text="Xem", command=on_view_history_concept, width=44, height=26, fg_color="#3b4252").pack(side="left", padx=2)
    ctx.ctk.CTkButton(c_mid, text="So sánh", command=on_compare_concept_versions, width=62, height=26, fg_color="#4c566a").pack(side="left", padx=2)
    ctx.ctk.CTkButton(c_mid, text="Xóa", command=on_delete_concept_version, width=42, height=26, fg_color="#7f1d1d").pack(side="left", padx=2)
    ctx.ctk.CTkButton(c_mid, text="Xuất PDF", command=on_export_concept_pdf_click, width=72, height=26, fg_color="#8b2635").pack(side="right")

    def show_concept_board_popup(pkg: ConceptPackage, png_path: Path) -> None:
        from PIL import Image  # type: ignore[import-untyped]

        preview = ctx.ctk.CTkToplevel(ctx.root)
        preview.title(f"Concept {pkg.version} — {pkg.project_name}")
        preview.geometry("900x610")
        preview.attributes("-topmost", True)
        with Image.open(png_path) as raw_im:
            pil_img = raw_im.copy()
        scale = min(860 / pil_img.width, 520 / pil_img.height, 1.0)
        disp = (max(1, int(pil_img.width * scale)), max(1, int(pil_img.height * scale)))
        ctk_img = ctx.ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=disp)
        lbl = ctx.ctk.CTkLabel(preview, image=ctk_img, text="")
        lbl.image = ctk_img  # type: ignore[attr-defined]
        lbl.pack(padx=12, pady=(10, 6), expand=True)

        brow = ctx.ctk.CTkFrame(preview, fg_color="transparent")
        brow.pack(fill="x", padx=12, pady=(0, 10))

        def open_board() -> None:
            import os

            if sys.platform == "win32":
                os.startfile(str(png_path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(png_path)])

        ctx.ctk.CTkButton(brow, text="Mở ảnh full", command=open_board, width=102).pack(side="left", padx=(0, 6))
        ctx.ctk.CTkButton(
            brow, text="Xuất PDF", command=on_export_concept_pdf_click, width=88, fg_color="#8b2635"
        ).pack(side="left", padx=(0, 6))
        ctx.ctk.CTkLabel(brow, text=str(png_path), anchor="w").pack(side="left", fill="x", expand=True)
        ctx.ctk.CTkButton(brow, text="Đóng", command=preview.destroy, width=76, fg_color="#3b4252").pack(side="right")

    def on_ai_generate_2_options() -> None:
        ctx.sync_project_fields()
        concepts_dir = ctx.config.resolve_export_dir() / "CONCEPTS"
        existing = [p.version for p in list_concept_packages(concepts_dir) if p.project_name == ctx.current_project.project_name]
        version = next_version_label(existing)
        rooms_sum = "\n".join(
            f"- {r.name}: {r.length_mm:.0f}x{r.width_mm:.0f}x{r.height_mm:.0f}mm ({r.area_m2:.1f}m2) {r.note}"
            for r in ctx.current_project.rooms
        )
        iso_ctx = build_reference_context(store_dir=ctx.company_iso_dir)
        brief_txt = concept_note_box.get("1.0", "end").strip()
        fb_txt = client_fb_entry.get().strip()
        prompt = build_concept_prompt(
            project_name=ctx.current_project.project_name,
            project_type=proj_type_var.get().strip() or "Đa công trình",
            brief=brief_txt,
            rooms_summary=rooms_sum,
            iso_context=iso_ctx,
            client_feedback=fb_txt,
        )
        c_ai_btn.configure(state="disabled", text="Đang lập 2 PA...")
        ctx.append_log(f"Đang lập Concept {version} (PA1 chính / PA2 phụ) theo ISO công ty...")
        cur_state = ctx.cad.get_drawing_state()
        shot = ctx.latest_screenshot_b64.get("data")

        def worker() -> None:
            plan = ctx.executor.plan(prompt, screenshot_b64=shot, drawing_state=cur_state)

            def done() -> None:
                c_ai_btn.configure(state="normal", text="AI Lập 2 PA")
                pkg = parse_concept_reply(
                    plan.reasoning,
                    project_name=ctx.current_project.project_name,
                    project_type=proj_type_var.get().strip() or "Đa công trình",
                    version=version,
                    brief=brief_txt,
                    iso_note=f"{len(list_references(ctx.company_iso_dir))} file ISO" if iso_ctx else "",
                    client_feedback=fb_txt,
                )
                pkg.swatch_files = copy_concept_swatches(concept_swatches, concepts_dir) if concept_swatches else []
                ctx.latest_concept_pkg["pkg"] = pkg
                base_var.set(pkg.selected_base)
                json_p, md_p = save_concept_package(pkg, concepts_dir)
                png_p = concepts_dir / f"{json_p.stem}.png"
                render_concept_board(pkg, png_p, swatch_paths=pkg.swatch_files or None)
                refresh_concept_history()
                ctx.append_log(
                    f"Đã xuất Concept {version} ({pkg.selected_base} là Base):\n"
                    f"- Ảnh trình khách: {png_p}\n- Bản tóm tắt: {md_p}"
                )
                show_concept_board_popup(pkg, png_p)

            ctx.root.after(0, done)

        threading.Thread(target=worker, daemon=True).start()

    def on_approve_base_to_3dnt() -> None:
        pkg = ctx.history_map.get(ctx.history_var.get()) or ctx.latest_concept_pkg.get("pkg")
        if pkg is not None:
            pkg.selected_base = base_var.get()
            pkg.status = "APPROVED"
            concepts_dir = ctx.config.resolve_export_dir() / "CONCEPTS"
            sw = [Path(x) for x in pkg.swatch_files if Path(x).is_file()] or concept_swatches or None
            json_p, _ = save_concept_package(pkg, concepts_dir)
            render_concept_board(pkg, concepts_dir / f"{json_p.stem}.png", swatch_paths=sw)
            ctx.current_project.stage = "3DNT"
            base_opt = next((o for o in pkg.options if o.code == pkg.selected_base), None)
            summary_txt = f"{pkg.project_name} — {pkg.version} • Base {pkg.selected_base}"
            if base_opt is not None:
                summary_txt += f": {base_opt.title}"
            ctx.approved_banner_var.set(f"Concept đã chốt: {summary_txt}")
            save_project(ctx.current_project, ctx.projects_dir)
            refresh_concept_history()
            ctx.append_log(f"ĐÃ CHỐT BASE {pkg.selected_base} (Concept {pkg.version}) — chuyển dữ liệu sang 3. 3DNT!")
        ctx.workflow_tabs.set("3. 3DNT")

    def on_edit_concept_options() -> None:
        pkg = ctx.history_map.get(ctx.history_var.get()) or ctx.latest_concept_pkg.get("pkg")
        if pkg is None:
            messagebox.showinfo("Chưa có Concept", "Hãy bấm 'AI Lập 2 PA (PA1/PA2)' để tạo bản V1 trước khi sửa.")
            return
        editor = ctx.ctk.CTkToplevel(ctx.root)
        editor.title(f"Sửa Concept {pkg.version} — {pkg.project_name}")
        editor.geometry("680x620")
        editor.attributes("-topmost", True)
        editor.grab_set()

        scroll = ctx.ctk.CTkScrollableFrame(editor)
        scroll.pack(fill="both", expand=True, padx=10, pady=(10, 6))

        top_r = ctx.ctk.CTkFrame(scroll, fg_color="transparent")
        top_r.pack(fill="x", pady=(0, 6))
        ctx.ctk.CTkLabel(top_r, text="Phương án Base:", width=110, anchor="w").pack(side="left")
        ed_base_var = tk.StringVar(value=pkg.selected_base)
        ctx.ctk.CTkOptionMenu(top_r, variable=ed_base_var, values=["PA1", "PA2"], width=86, height=28).pack(side="left", padx=4)

        opt_widgets: list[dict[str, Any]] = []
        for opt in pkg.options:
            card = ctx.ctk.CTkFrame(scroll, corner_radius=8)
            card.pack(fill="x", pady=5)
            ctx.ctk.CTkLabel(
                card, text=f"{opt.code} — {opt.role}", font=ctx.ctk.CTkFont(weight="bold"), anchor="w"
            ).pack(fill="x", padx=8, pady=(6, 2))
            title_e = ctx.ctk.CTkEntry(card, placeholder_text="Tiêu đề phương án")
            title_e.pack(fill="x", padx=8, pady=2)
            title_e.insert(0, opt.title)

            ctx.ctk.CTkLabel(card, text="Mặt bằng công năng:", anchor="w").pack(fill="x", padx=8, pady=(4, 0))
            layout_tb = ctx.ctk.CTkTextbox(card, height=54)
            layout_tb.pack(fill="x", padx=8, pady=2)
            layout_tb.insert("1.0", opt.functional_layout)

            ctx.ctk.CTkLabel(card, text="Moodboard vật liệu:", anchor="w").pack(fill="x", padx=8, pady=(4, 0))
            mat_tb = ctx.ctk.CTkTextbox(card, height=54)
            mat_tb.pack(fill="x", padx=8, pady=2)
            mat_tb.insert("1.0", opt.moodboard_materials)

            pn_row = ctx.ctk.CTkFrame(card, fg_color="transparent")
            pn_row.pack(fill="x", padx=8, pady=(4, 6))
            pn_left = ctx.ctk.CTkFrame(pn_row, fg_color="transparent")
            pn_left.pack(side="left", fill="both", expand=True, padx=(0, 4))
            ctx.ctk.CTkLabel(pn_left, text="Ưu điểm (mỗi dòng 1 ý):", anchor="w").pack(fill="x")
            pros_tb = ctx.ctk.CTkTextbox(pn_left, height=56)
            pros_tb.pack(fill="x")
            pros_tb.insert("1.0", "\n".join(opt.pros))

            pn_right = ctx.ctk.CTkFrame(pn_row, fg_color="transparent")
            pn_right.pack(side="left", fill="both", expand=True, padx=(4, 0))
            ctx.ctk.CTkLabel(pn_right, text="Nhược điểm (mỗi dòng 1 ý):", anchor="w").pack(fill="x")
            cons_tb = ctx.ctk.CTkTextbox(pn_right, height=56)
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

        ctx.ctk.CTkLabel(scroll, text="Góp ý khách sửa:", anchor="w").pack(fill="x", padx=2, pady=(6, 0))
        fb_e = ctx.ctk.CTkEntry(scroll, placeholder_text="Góp ý của khách hàng...")
        fb_e.pack(fill="x", padx=2, pady=2)
        fb_e.insert(0, pkg.client_feedback)

        ctx.ctk.CTkLabel(scroll, text="Kịch bản thuyết phục khách:", anchor="w").pack(fill="x", padx=2, pady=(6, 0))
        persuade_tb = ctx.ctk.CTkTextbox(scroll, height=62)
        persuade_tb.pack(fill="x", padx=2, pady=(2, 6))
        persuade_tb.insert("1.0", pkg.persuasion_script)

        def save_edited(as_new_version: bool) -> None:
            concepts_dir = ctx.config.resolve_export_dir() / "CONCEPTS"
            target = ConceptPackage.from_dict(pkg.to_dict())
            if as_new_version:
                existing = [
                    p.version for p in list_concept_packages(concepts_dir)
                    if p.project_name.strip().lower() == ctx.current_project.project_name.strip().lower()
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
            ctx.latest_concept_pkg["pkg"] = target
            base_var.set(target.selected_base)
            client_fb_entry.delete(0, "end")
            if target.client_feedback:
                client_fb_entry.insert(0, target.client_feedback)
            refresh_concept_history()
            mode_txt = "lưu bản mới" if as_new_version else "cập nhật"
            ctx.append_log(f"Đã {mode_txt} Concept {target.version} (Base {target.selected_base}).")
            editor.destroy()
            show_concept_board_popup(target, png_p)

        brow = ctx.ctk.CTkFrame(editor, fg_color="transparent")
        brow.pack(fill="x", padx=10, pady=(0, 10))
        ctx.ctk.CTkButton(brow, text=f"Lưu đè {pkg.version}", command=lambda: save_edited(False), width=118, fg_color="#2b6cb0").pack(side="left", padx=(0, 6))
        ctx.ctk.CTkButton(brow, text="Lưu bản mới", command=lambda: save_edited(True), width=112, fg_color="#2d6a4f").pack(side="left", padx=2)
        ctx.ctk.CTkButton(brow, text="Hủy", command=editor.destroy, width=72, fg_color="#3b4252").pack(side="right")

    c_act = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    c_act.pack(fill="x", padx=6, pady=(4, 4))
    c_ai_btn = ctx.ctk.CTkButton(
        c_act, text="AI Lập 2 PA", command=on_ai_generate_2_options, height=32, fg_color="#2b6cb0"
    )
    c_ai_btn.pack(side="left", fill="x", expand=True, padx=(0, 3))
    ctx.ctk.CTkButton(c_act, text="Sửa PA", command=on_edit_concept_options, width=64, height=32, fg_color="#4c566a").pack(side="left", padx=2)
    ctx.ctk.CTkButton(c_act, text="Lưu", command=ctx.on_save_project, width=48, height=32, fg_color="#3b4252").pack(side="left", padx=2)
    ctx.ctk.CTkButton(c_act, text="Chốt Base → 3DNT", command=on_approve_base_to_3dnt, width=136, height=32, fg_color="#2d6a4f").pack(side="right", padx=(3, 0))
    refresh_concept_history()


    def restore_concept_state() -> int:
        # Sync Concept & 3DNT derived state from the opened project's saved packages
        latest_pkg = history_list[-1] if history_list else None
        ctx.latest_concept_pkg["pkg"] = latest_pkg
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
            ctx.approved_banner_var.set(f"Concept đã chốt: {summary_txt}")
        else:
            ctx.approved_banner_var.set("Chưa chốt Concept Base (có thể chốt ở tab 2. Concept)")
        return len(history_list)


    # Register cross-tab hooks on shared context
    ctx.concept_note_box = concept_note_box
    ctx.refresh_concept_history = refresh_concept_history
    ctx.restore_concept_state = restore_concept_state
