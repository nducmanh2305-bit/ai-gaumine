# Báo cáo Thẩm định & Phê duyệt Ý tưởng — AI CAD Gaumine (Latest)

- **Ngày kiểm tra:** 2027-01-01
- **Nhánh ý tưởng đối chiếu:** `agent/ideal` (`e6d37a1`)
- **Nhánh code đối chiếu:** `agent/ai-cad-gaumine` (`bd57c89`) & `develop` (`54a1a8b`)
- **Nhánh `main`:** `66139a9` *(không chỉnh sửa)*
- **Nguồn backlog:**
  - Wave 1: [`docs/ideas/2026-12-30-ai-cad-gaumine-backlog.md`](../2026-12-30-ai-cad-gaumine-backlog.md)
  - Wave 2: [`docs/ideas/2027-01-01-ai-cad-gaumine-ideas-wave2.md`](../2027-01-01-ai-cad-gaumine-ideas-wave2.md)

---

## 1. Tiến độ Đợt 1 (`P0` đã hoàn thành trên `agent/ai-cad-gaumine`)

| Mã | Ý tưởng | Trạng thái | Commit |
| :--- | :--- | :---: | :--- |
| **`#13`** | Undo Group an toàn (C# IPC L1, COM, Mock, `finally`-guarded `execute_plan`) | **DONE** | `6758cf9` |
| **`#7` (v1)** | QA/QC v1 read-only + sửa gợi ý `'ISO'` trong `Cài đặt` | **DONE** | `0901a2a` |
| **`#12` (v1)** | Xuất BOQ `.xlsx` nhiều sheet kèm unitless guard | **DONE** | `bd57c89` |

---

## 2. Tổng kết phân loại hiện tại (Wave 1 còn lại + Wave 2 `#15`–`#20`)

| Quyết định | Số lượng | Danh sách |
| :--- | :---: | :--- |
| **DUYỆT (`P0` — làm ngay)** | 1 | **`#15`** *(Wave 2: C# `.NET` CI Workflow)* |
| **DUYỆT (`P1` — đang mở Issue / kế tiếp)** | 5 | **`#3`** (Issue `#1`), **`#4`** (Issue `#2`), **`#5`** (Issue `#3`), **`#9`** (Issue `#4`), **`#16`** *(bước 1 pure Python)* |
| **DUYỆT (`P2` — mở rộng gọn)** | 3 | **`#11`**, **`#14`** *(multi-profile ISO)*, **`#17`** *(BOQ JSON sidecar)* |
| **TRÌ HOÃN (Defer / Backlog)** | 6 | **`#1`**, **`#6`**, **`#8`**, **`#10`**, **`#19`**, **`#20`** |
| **LOẠI BỎ (Reject)** | 2 | **`#2`** *(Drift Detector ảnh 3D vs 2D)*, **`#18`** *(QA Safe Auto-Fix — trùng Issue `#2`)* |

---

## 3. Chi tiết thẩm định Wave 2 (`#15`–`#20`, có dẫn chứng code)

### A. DUYỆT — `P0`
1. **`#15` — C# `.NET` CI Workflow (`Gaumine.CadBridge.Core.Tests`)**
   - **Dẫn chứng xác thực:** `Gaumine.CadBridge.Core.csproj` và `Gaumine.CadBridge.Core.Tests.csproj` trên `develop` (`54a1a8b`) đều target thuần **`net10.0`** (`Microsoft.NET.Sdk`, không tham chiếu Windows/AutoCAD DLL). `.github/workflows/python-tests.yml` hiện mới chạy Python `compileall` + `unittest`.
   - **Quyết định:** Làm ngay (PR nhỏ ~20 dòng YAML `.github/workflows/dotnet-tests.yml` vào `develop`) để khóa hợp đồng JSON-RPC trước khi triển khai Issue `#2` (`#4`) và Issue `#3` (`#5`).

### B. DUYỆT — `P1`
2. **`#16` — IPC Doctor (1 nút kiểm tra sức khỏe cầu nối) — bước 1**
   - **Lý do:** Gỡ trực tiếp điểm nghẽn kiểm tra `.bundle` cũ vs mới trên máy Windows người dùng.
   - **Ràng buộc:** Bước 1 pure Python, **read-only**, đặt trong dialog **`Cài đặt`** hoặc **`conn_frame`** (không thêm nút vào `quick_frame` đã chật).

### C. DUYỆT — `P2`
3. **`#17` — BOQ JSON Sidecar Contract (`schema_version`)**
   - **Ràng buộc:** Mặc định `export_json_sidecar: bool = False`, giữ nguyên unitless guard (`unit_status == "UNKNOWN"` thì chặn cả `.xlsx` lẫn `.boq.json`).

### D. TRÌ HOÃN (Defer)
- **`#19` — Manual Survey Photo Pinning:** Chờ test Windows Tab 1 và đóng Issue `#4` (`#9`), tránh phình `tab_survey.py`.
- **`#20` — Batch Preflight Checklist:** Trùng phần lớn nút `QA ISO` + guard `Xuất BOQ`; `quick_frame` đã đủ 7 nút.

### E. LOẠI BỎ (Reject)
- **`#18` — QA Safe Auto-Fix:** Trùng phạm vi `ByLayer` + preview + Undo Group với GitHub **Issue `#2`** (`#4` SketchUp Export Cleaner v1), và `InspectQaIssues` hiện chưa trả entity handle/ID.
- **`#2` — Drift Detector qua ảnh 3D vs 2D** *(giữ nguyên phán quyết loại từ Wave 1)*.

---

## 4. Quy trình bàn giao (theo `AGENTS.md` — Phương án C)
- Mọi task đi qua **GitHub Issue** → **nhánh tính năng / PR vào `develop`** → **CI xanh + duyệt**.
- Báo cáo bàn giao doc-only cho agent triển khai được đồng bộ tại `docs/handoff/latest-approved-handoff.md` trên nhánh `agent/ai-cad-gaumine`.
