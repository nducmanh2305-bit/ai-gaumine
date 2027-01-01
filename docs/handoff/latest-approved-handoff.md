# Báo cáo Bàn giao Đã Duyệt — AI CAD Gaumine (Latest)

- **Ngày cập nhật:** 2027-01-01
- **Nguồn kiểm duyệt:** `agent/ideal` (`e6d37a1`) → [`docs/ideas/reviews/latest-idea-review.md`](https://github.com/nducmanh2305-bit/ai-gaumine/blob/agent/ideal/docs/ideas/reviews/latest-idea-review.md)
- **Nhánh code hiện hành:** `agent/ai-cad-gaumine` (`bd57c89`) | `develop` (`54a1a8b`)
- **Lưu ý quy trình (`AGENTS.md`):** Phương án C — mỗi task 1 Issue, PR vào `develop`, chờ CI xanh. **Không push vào `main`.**

---

## 1. Đợt `P0` Wave 1 — ĐÃ HOÀN THÀNH
- `#13` Undo Group an toàn — `6758cf9`
- `#7` QA/QC v1 read-only — `0901a2a`
- `#12` Xuất BOQ `.xlsx` v1 (unitless guard) — `bd57c89`

---

## 2. Hàng đợi DUYỆT triển khai tiếp theo

### `P0` — Làm ngay (Quick Win bảo vệ CI)
1. **`#15` — C# `.NET` CI Workflow (`.github/workflows/dotnet-tests.yml`)**
   - Chạy `dotnet test agents/ai-cad-gaumine/cad_plugin/tests/Gaumine.CadBridge.Core.Tests/Gaumine.CadBridge.Core.Tests.csproj` trên `ubuntu-latest` (đã xác nhận thuần `net10.0`, không phụ thuộc Windows/AutoCAD).
   - Mục tiêu: khóa hợp đồng JSON-RPC trước khi merge Issue `#2` (`#4`) và `#3` (`#5`).

### `P1` — Triển khai theo GitHub Issues đang mở
2. **Issue `#1` (`#3`)** — Sinh Checklist hồ sơ chi tiết tự động từ 3DNT (Tab 3 → Tab 4).
3. **Issue `#2` (`#4`)** — SketchUp Export Cleaner v1 (1 nút, bắt buộc bọc Undo Group `#13` + preview; giới hạn v1: xóa nét trùng, `ByLayer`, gom Layer, purge Block rác).
4. **Issue `#3` (`#5`)** — Auto-Dim dây chuyền 3 lớp (bổ sung `add_dim_aligned` vào `.NET IPC` trước; chỉ dùng dữ liệu phòng/cửa sạch từ Tab 1).
5. **Issue `#4` (`#9`)** — Kiểm tra QCVN mở rộng cho chế độ Xây mới (Tab 1).
6. **`#16` (bước 1)** — **IPC Doctor** (pure Python, read-only, kiểm tra env/packages/COM vs IPC/probe `cad.ping` + `cad.inspect_qa_issues`). Đặt nút trong **`Cài đặt`** hoặc **`conn_frame`** — **không** thêm vào `quick_frame`.

### `P2` — Sau khi xong `P1`
- `#11` Ước tính ngân sách sơ bộ ở Tab 2 Concept *(ghi rõ chỉ tham khảo)*.
- `#14` Multi-profile ISO *(thu gọn từ Drafting Style Memory)*.
- `#17` BOQ JSON Sidecar Contract *(`export_json_sidecar=False` mặc định, giữ unitless guard)*.

---

## 3. Ràng buộc CẤM triển khai (Đã `LOẠI BỎ`)
- **KHÔNG làm `#2`** (Drift Detector so ảnh phối cảnh 3D với mặt bằng 2D CAD bằng Vision LLM).
- **KHÔNG mở Issue/triển khai riêng `#18`** (QA Safe Auto-Fix — trùng phạm vi `ByLayer` + Undo Group với Issue `#2` / `#4`).

## 4. Tạm giữ ở Backlog (`TRÌ HOÃN`)
- `#1`, `#6`, `#8`, `#10`, `#19`, `#20`.

## 5. Tiêu chí nghiệm thu chung
- Chạy đủ Python unit tests (`python -m unittest discover -s tests`) + `dotnet test` (sau `#15`).
- PR nhắm vào `develop`, không sửa file dùng chung (`app/ui/context.py`, `app/ui/main_window.py`, `app/config.py`, `requirements.txt`) mà không ghi chú trong `docs/agent-hub/HANDOFF.md`.
