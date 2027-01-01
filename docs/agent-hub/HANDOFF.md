# Bảng bàn giao & trạng thái (`develop`)

> **Cập nhật lần cuối:** 2027-01-01  
> **Commit nền:** `bd57c89` (tách từ `agent/ai-cad-gaumine`, đã gồm toàn bộ `feat/hybrid-ipc-v0-ro @ 70d0198`)  
> **Mô hình vận hành:** Phương án C — **GitHub Issues / PR vào `develop` + CI (`python-tests.yml`)**

## 1. Trạng thái tổng quan

Ứng dụng **AI CAD Gaumine** (`agents/ai-cad-gaumine/`) là app desktop Windows (Python 3.12 + CustomTkinter + plugin .NET IPC cho AutoCAD 2027, fallback COM) với 4 tab:

```text
1. Hiện trạng  →  2. Concept  →  3. 3DNT  →  4. Hồ sơ CAD (HVAC / QA ISO)
```

### Đã hoàn thành tới `bd57c89`
- **Tab 1 (`survey`)**: Chế độ Xây mới & Cải tạo, AI gợi ý MB, cảnh báo QCVN/chồng lấn, khoảng lùi trước/sau, `cos.t`/`cos.d`, ký hiệu thoát nước `KT-HT-MEP`, tag cửa `D1`/`S1`/`VK01`, khung tên A3 + `GHI CHU`, QA audit fixes (`27be46a`).
- **Đợt `P0` đã hoàn thành trên `agent/ai-cad-gaumine`:**
  - `6758cf9`: **#13** Safe Undo Group xuyên suốt C# IPC L1, COM, Mock và `finally`-guarded `execute_plan`.
  - `0901a2a`: **#7 (bước 1)** Read-only QA/QC v1 (Dim override, sai `ByLayer`, Block trùng tọa độ) + cập nhật gợi ý `'ISO'` trong `Cài đặt`.
  - `bd57c89`: **#12** Xuất BOQ Excel `.xlsx` đa sheet kèm `INSUNITS` unitless guard (`openpyxl`).
- **Thẩm định ý tưởng (`agent/ideal @ 370c441`):** 9 duyệt (`P0`: #13, #7, #12; `P1`: #3, #4, #5, #9; `P2`: #11, #14), 4 trì hoãn (#1, #6, #8, #10), 1 loại bỏ (#2).

## 2. Việc tồn đọng & Đợt `P1` (theo dõi bằng GitHub Issues)

| Ưu tiên | Hạng mục | Vai trò phụ trách | Trạng thái |
|---|---|---|---|
| Cao (Windows) | Xác nhận đọc PDF (`Thua_dat_100m2.pdf`) & bản vẽ Cải tạo trên máy Windows | QA / Tab 1 | Chờ test trên Windows |
| Cao (Windows) | Build lại `.bundle` trên Windows (`Cài Plugin`) để AutoCAD nạp các hàm IPC mới (kể cả Undo Group `#13` và QA read `#7`) | Plugin .NET | Chờ chạy trên Windows |
| **P1** | **#3** — Sinh Checklist hồ sơ chi tiết tự động từ 3DNT (Tab 3 → Tab 4) | Tab 2 & 3 | GitHub Issue mở |
| **P1** | **#4** — SketchUp Export Cleaner v1 (1 nút, bọc Undo Group) | Tab 4 & Plugin .NET | GitHub Issue mở |
| **P1** | **#5** — Auto-Dim dây chuyền 3 lớp (bổ sung `add_dim_aligned` vào `AutoCadWriteProvider.cs`) | Tab 4 & Plugin .NET | GitHub Issue mở |
| **P1** | **#9** — Kiểm tra QCVN mở rộng cho chế độ Xây mới | Tab 1 — Survey | GitHub Issue mở |

## 3. Nhật ký bàn giao (mới nhất ở trên)

### 2027-01-01 — Triển khai Phương án C (Project + `develop` + CI + P1 Issues)
- **Người thực hiện:** Đầu não (`gaumine-project-manager`)
- **Nội dung:**
  - Gắn repo `nducmanh2305-bit/ai-gaumine` vào Project `AI CAD Gaumine`.
  - Rebase `develop` lên `origin/agent/ai-cad-gaumine @ bd57c89` (cập nhật đủ đợt `P0`: `#13`, `#7 v1`, `#12`).
  - Thêm `.github/workflows/python-tests.yml` tự chạy `compileall` + `unittest` trên PR/push.
  - Tạo 4 GitHub Issues cho đợt `P1` (`#3`, `#4`, `#5`, `#9`).
- **Kiểm thử local:** `test_boq_exporter.py` cần `openpyxl` (đã có trong `requirements.txt`); 80/81 test không phụ thuộc `openpyxl` chạy sạch. CI cài đầy đủ `requirements.txt`.
- **Việc kế tiếp:** Các agent nhận Issue đợt `P1`, tạo nhánh riêng từ `develop`, mở PR vào `develop` để CI kiểm tra và đầu não tổng hợp báo cáo phê duyệt.

---

### Mẫu ghi bàn giao mới
```markdown
### YYYY-MM-DD — [Tên vai trò / Chat] — [Issue # / Tên việc ngắn]
- **Nhánh / PR:** `feat/...` (Closes #...)
- **Đã làm:** ...
- **Kiểm thử:** CI / local `...` (PASS/FAIL)
- **Còn vướng / Lưu ý cho agent khác:** ...
```
