"""Tab 3 builder: Vẽ 3DNT (kho PDF / SKP / ảnh riêng theo từng dự án)."""

from __future__ import annotations

import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Any

from app.project import project_dir, slugify_name
from app.screen_context.reference_store import (
    add_reference_files,
    build_3dnt_hvac_suggestion_prompt,
    build_reference_context,
    clear_references,
    export_3dnt_brief,
    extract_pdf_page_images,
    get_reference_image_paths,
    list_references,
    remove_reference_file,
)

from .context import UiContext


def build_3dnt_tab(parent: Any, ctx: UiContext) -> None:
    # ---- TAB 3: VẼ 3DNT (KHO RIÊNG THEO TỪNG DỰ ÁN: PDF 3DNT / SKETCHUP / ẢNH) ----
    approved_banner_var = tk.StringVar(value="Chưa chốt Concept Base (có thể chốt ở tab 2. Concept)")
    ctx.approved_banner_var = approved_banner_var
    ctx.ctk.CTkLabel(
        parent, textvariable=ctx.approved_banner_var, anchor="w", text_color="#9ec5fe"
    ).pack(fill="x", padx=6, pady=(4, 0))

    def current_3dnt_dir() -> Path:
        ctx.sync_project_fields()
        return ctx.projects_dir / slugify_name(ctx.current_project.project_name) / "refs_3dnt"

    ref3d_note_e = ctx.ctk.CTkEntry(
        parent,
        placeholder_text="Ghi chú nhanh (VD: PN con gái AC trên cửa sổ, thoát về WC)",
    )
    ref3d_note_e.pack(fill="x", padx=6, pady=(6, 4))
    ref3d_box = ctx.ctk.CTkTextbox(parent, height=118)
    ref3d_box.pack(fill="both", expand=True, padx=6, pady=4)

    ref3d_sel_var = tk.StringVar(value="(Chưa có file)")

    def refresh_3dnt_tab() -> None:
        ref3d_box.delete("1.0", "end")
        p_dir = current_3dnt_dir()
        items = list_references(store_dir=p_dir)
        ref3d_box.insert("end", f"[Kho riêng dự án: {ctx.current_project.project_name}]\n")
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
            ctx.append_log(f"Đã xóa file 3DNT: {name}")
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
        ctx.sync_project_fields()
        p_dir = current_3dnt_dir()
        pkg = ctx.history_map.get(ctx.history_var.get()) or ctx.latest_concept_pkg.get("pkg")
        brief_p = export_3dnt_brief(
            project_name=ctx.current_project.project_name,
            rooms=ctx.current_project.rooms,
            store_dir=p_dir,
            concept_pkg=pkg,
            client_note=ref3d_note_e.get(),
        )
        ctx.append_log(f"Đã xuất Brief bàn giao 3DNT:\n- {brief_p}")
        messagebox.showinfo("Đã xuất Brief 3DNT", f"Đã lưu file tóm tắt bàn giao 3D:\n{brief_p}")

    d_mid = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    d_mid.pack(fill="x", padx=6, pady=(0, 2))
    ref3d_sel_menu = ctx.ctk.CTkOptionMenu(
        d_mid, variable=ref3d_sel_var, values=["(Chưa có file)"], width=128, height=26, state="disabled"
    )
    ref3d_sel_menu.pack(side="left", padx=(0, 3))
    ctx.ctk.CTkButton(d_mid, text="Mở file", command=on_open_3dnt_file, width=56, height=26, fg_color="#3b4252").pack(side="left", padx=2)
    ctx.ctk.CTkButton(d_mid, text="Xóa 1", command=on_delete_one_3dnt_file, width=48, height=26, fg_color="#7f1d1d").pack(side="left", padx=2)
    ctx.ctk.CTkButton(d_mid, text="Mở thư mục", command=on_open_3dnt_dir, width=82, height=26, fg_color="#4c566a").pack(side="left", padx=2)
    ctx.ctk.CTkButton(d_mid, text="Xuất Brief", command=on_export_3dnt_brief_click, width=74, height=26, fg_color="#0f766e").pack(side="right")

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
        ctx.append_log(f"Đã nạp {len(added)} file vào Kho 3DNT riêng của '{ctx.current_project.project_name}'.")

    def on_extract_pdf_images() -> None:
        p_dir = current_3dnt_dir()
        pdfs = sorted(p_dir.glob("*.pdf")) if p_dir.is_dir() else []
        if not pdfs:
            messagebox.showinfo("Chưa có PDF 3DNT", "Hãy nạp ít nhất 1 file .pdf 3DNT vào dự án trước.")
            return
        pdf_btn.configure(state="disabled", text="Đang tách...")
        ctx.append_log(f"Đang tách ảnh từng trang từ {len(pdfs)} file PDF 3DNT...")

        def worker() -> None:
            results = [extract_pdf_page_images(p, p_dir) for p in pdfs]

            def finish() -> None:
                pdf_btn.configure(state="normal", text="Tách ảnh PDF")
                refresh_3dnt_tab()
                for ok, _imgs, msg in results:
                    ctx.append_log(msg)
                    if not ok:
                        messagebox.showwarning("Chưa tách được ảnh PDF", msg)

            ctx.root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    def on_clear_3dnt_files() -> None:
        if not messagebox.askyesno(
            "Xác nhận xóa kho 3DNT",
            f"Xóa toàn bộ file trong Kho 3DNT của '{ctx.current_project.project_name}'?",
        ):
            return
        clear_references(store_dir=current_3dnt_dir())
        refresh_3dnt_tab()
        ctx.append_log(f"Đã xóa Kho 3DNT của '{ctx.current_project.project_name}'.")

    def on_ai_suggest_hvac_from_3dnt() -> None:
        import base64

        ctx.sync_project_fields()
        p_dir = current_3dnt_dir()
        ref_ctx = build_reference_context(store_dir=p_dir)
        ref_imgs = get_reference_image_paths(p_dir) if p_dir.is_dir() else []
        if not ctx.current_project.rooms and not ref_ctx and not ref_imgs:
            messagebox.showinfo(
                "Thiếu dữ liệu 3DNT",
                "Hãy nhập ít nhất 1 phòng ở Tab 1 hoặc nạp ảnh/PDF vào kho 3DNT trước khi đề xuất điều hòa.",
            )
            return
        img_b64: str | None = None
        picked_img_name = ""
        if ref_imgs:
            try:
                img_b64 = base64.b64encode(ref_imgs[0].read_bytes()).decode("ascii")
                picked_img_name = ref_imgs[0].name
            except OSError:
                img_b64 = None
        prompt = build_3dnt_hvac_suggestion_prompt(
            project_name=ctx.current_project.project_name,
            rooms=ctx.current_project.rooms,
            ref_context=ref_ctx,
            extra_note=ref3d_note_e.get(),
        )
        ai_3d_btn.configure(state="disabled", text="Đang đọc...")
        img_hint = f" (kèm ảnh {picked_img_name})" if picked_img_name else ""
        ctx.append_log(f"Đang đọc dữ liệu 3DNT{img_hint} để đề xuất danh sách điều hòa sang Tab 4...")
        cur_state = ctx.cad.get_drawing_state()

        def worker() -> None:
            plan = ctx.executor.plan(prompt, screenshot_b64=img_b64, drawing_state=cur_state)

            def finish() -> None:
                ai_3d_btn.configure(state="normal", text="AI Đề xuất ĐH")
                reply = (plan.reasoning or "").strip() or "(AI chưa trả về đề xuất.)"
                p_dir.mkdir(parents=True, exist_ok=True)
                out_md = p_dir / "hvac_from_3dnt.md"
                out_md.write_text(
                    f"# ĐỀ XUẤT ĐIỀU HÒA TỪ 3DNT — {ctx.current_project.project_name}\n\n{reply}\n",
                    encoding="utf-8",
                )
                ctx.append_log(f"[AI Đề xuất ĐH từ 3DNT] (đã lưu {out_md.name}):\n{reply}")
                if ctx.prompt_box is not None:
                    ctx.prompt_box.delete("1.0", "end")
                    ctx.prompt_box.insert("1.0", f"Triển khai bản vẽ điều hòa theo đề xuất 3DNT:\n{reply[:1200]}")
                ctx.workflow_tabs.set("4. Hồ sơ CAD")

            ctx.root.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    d_act = ctx.ctk.CTkFrame(parent, fg_color="transparent")
    d_act.pack(fill="x", padx=6, pady=(4, 4))
    ctx.ctk.CTkButton(d_act, text="+ Nạp PDF/SU", command=on_add_3dnt_files, width=96, height=32, fg_color="#0f766e").pack(side="left", padx=(0, 2))
    pdf_btn = ctx.ctk.CTkButton(d_act, text="Tách ảnh", command=on_extract_pdf_images, width=68, height=32, fg_color="#2b6cb0")
    pdf_btn.pack(side="left", padx=2)
    ai_3d_btn = ctx.ctk.CTkButton(d_act, text="AI Đề xuất ĐH", command=on_ai_suggest_hvac_from_3dnt, height=32, fg_color="#6b46c1")
    ai_3d_btn.pack(side="left", fill="x", expand=True, padx=2)
    ctx.ctk.CTkButton(d_act, text="Xóa hết", command=on_clear_3dnt_files, width=58, height=32, fg_color="#8b2635").pack(side="left", padx=2)
    ctx.ctk.CTkButton(d_act, text="CAD →", command=lambda: ctx.workflow_tabs.set("4. Hồ sơ CAD"), width=56, height=32, fg_color="#1d4e89").pack(side="right", padx=(2, 0))
    refresh_3dnt_tab()


    # Register cross-tab hooks on shared context
    ctx.current_3dnt_dir = current_3dnt_dir
    ctx.refresh_3dnt_tab = refresh_3dnt_tab
