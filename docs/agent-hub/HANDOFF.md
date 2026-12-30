# Bảng bàn giao & trạng thái (`develop`)

> **Cập nhật lần cuối:** 2026-12-30  
> **Commit nền:** `5c5d710` (tách từ `agent/ai-cad-gaumine`, đã gồm toàn bộ `feat/hybrid-ipc-v0-ro @ 70d0198`)

## 1. Trạng thái tổng quan

Ứng dụng **AI CAD Gaumine** (`agents/ai-cad-gaumine/`) là app desktop Windows (Python 3.12 + CustomTkinter + plugin .NET IPC cho AutoCAD 2027, fallback COM) với 4 tab:

```text
1. Hiện trạng  →  2. Concept  →  3. 3DNT  →  4. Hồ sơ CAD (HVAC / QA ISO)
```

### Đã hoàn thành sau báo cáo `a6a45d3` (tới `5c5d710`)
- `e2fa32f`: Cảnh báo chồng lấn phòng + tự động tóm tắt liên thông Tab 1 → Tab 2 Concept.
- `3a40617` – `52f692d`: AI gợi ý MB cho chế độ **Xây mới**, cảnh báo phòng vượt ranh/vượt QCVN, cho phép sửa/xóa phòng gợi ý.
- `ea7892c`: Khoảng lùi trước/sau và cạnh mặt tiền trong UI, prompt và CAD.
- `c61d680` – `5c5d710`: Cos cao độ `cos.t`/`cos.d`, ký hiệu thoát nước MEP (`KT-HT-MEP`), ký hiệu cửa `D1`/`S1`/`VK01` kèm kích thước, khung tên A3 và `GHI CHU`.

## 2. Việc tồn đọng & ưu tiên gợi ý

| Ưu tiên | Hạng mục | Vai trò phụ trách | Trạng thái |
|---|---|---|---|
| Cao | Xác nhận đọc PDF (`Thua_dat_100m2.pdf`) trên máy Windows (đã có tự cài `pymupdf`/`pypdf` và chẩn đoán `sys.executable`) | QA / Tab 1 | Chờ test trên Windows |
| Cao | Build lại `.bundle` trên Windows (`Cài Plugin`) để AutoCAD nạp 3 hàm IPC mới (`list_open_documents`, `pick_point`, `pick_polyline_points`) | Plugin .NET | Chờ chạy trên Windows |
| Trung bình | Xuất **BOQ sơ bộ HVAC** (ống đồng, nước ngưng, số dàn lạnh/nóng) ra `.csv`/`.xlsx` | Tab 4 — HVAC | Mở |
| Trung bình | Gợi ý công suất lạnh **BTU/HP tự động** theo diện tích phòng từ Tab 1 | Tab 4 — HVAC | Mở |
| Trung bình | Bổ sung IPC L1 cho `add_circle`, `add_dim_aligned`, `insert_hvac_block` (hiện đang fallback COM) | Plugin .NET | Mở |
| Trung bình | Test đọc PDF/ảnh **Cải tạo** thực tế để tinh chỉnh prompt tọa độ `(x, y)` và đục lỗ cửa trên vách chung | Tab 1 — Survey | Mở |

## 3. Nhật ký bàn giao (mới nhất ở trên)

### 2026-12-30 — Khởi tạo nhánh `develop` & Agent Hub
- **Người thực hiện:** Điều phối viên
- **Nội dung:** Tạo nhánh `develop` từ `agent/ai-cad-gaumine @ 5c5d710` (chứa đủ lịch sử `feat/hybrid-ipc-v0-ro`), thêm bộ tài liệu phối hợp tại `docs/agent-hub/` (`README.md`, `ROLES.md`, `HANDOFF.md`).
- **Thay đổi code:** Không (chỉ thêm tài liệu phối hợp).
- **Việc kế tiếp:** Mở từng chat theo vai trò trong `ROLES.md`, mỗi chat tạo nhánh ngắn từ `develop`, làm xong mở PR vào `develop` và cập nhật bảng này.

---

### Mẫu ghi bàn giao mới
```markdown
### YYYY-MM-DD — [Tên vai trò / Chat] — [Tên việc ngắn]
- **Nhánh / PR:** `feat/...`
- **Đã làm:** ...
- **Kiểm thử:** `...` (PASS/FAIL)
- **Còn vướng / Lưu ý cho agent khác:** ...
```
