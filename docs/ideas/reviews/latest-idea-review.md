# Báo cáo Thẩm định & Phê duyệt Ý tưởng — AI CAD Gaumine (Latest)

- **Ngày kiểm tra:** 2026-12-31
- **Nhánh ý tưởng đối chiếu:** `agent/ideal` (`a70bfd9`)
- **Nhánh code đối chiếu:** `agent/ai-cad-gaumine` (`5c5d710`)
- **Nhánh `main`:** `66139a9` *(không chỉnh sửa)*
- **Nguồn backlog:** [`docs/ideas/2026-12-30-ai-cad-gaumine-backlog.md`](../2026-12-30-ai-cad-gaumine-backlog.md)

---

## 1. Tổng kết phân loại

| Quyết định | Số lượng | Danh sách ID |
| :--- | :---: | :--- |
| **DUYỆT (`P0` — làm ngay)** | 3 | `#13`, `#7` *(bước 1)*, `#12` |
| **DUYỆT (`P1` — tiếp theo)** | 4 | `#3`, `#4`, `#5`, `#9` |
| **DUYỆT (`P2` — mở rộng gọn)** | 2 | `#11`, `#14` *(thu gọn thành multi-profile ISO)* |
| **TRÌ HOÃN (Defer / Backlog)** | 4 | `#1`, `#6`, `#8`, `#10` |
| **LOẠI BỎ (Reject)** | 1 | `#2` |

---

## 2. Chi tiết thẩm định (có dẫn chứng code)

### A. DUYỆT — `P0` (Làm ngay, nền tảng & ROI cao nhất)
1. **`#13` — Undo Transaction / Group an toàn cho lệnh hàng loạt**
   - **Dẫn chứng:** `AutoCadWriteProvider.cs` hiện chỉ có 4 hàm ghi rời rạc (`EnsureLayer`, `AddLine`, `AddPolyline`, `AddText`), mỗi hàm mở 1 `Transaction` riêng → chạy chuỗi lệnh thì `Ctrl+Z` 1 lần không hoàn tác sạch được.
   - **Quyết định:** Bắt buộc làm trước `#4` (SketchUp Cleaner) và `#5` (Auto-Dim).
2. **`#7` — QA/QC thông minh hơn (mở rộng `iso_qa.py`) — tách 2 bước**
   - **Dẫn chứng:** `iso_qa.py` hiện mới kiểm tra `{layer_name: color_index}` đối chiếu `*_iso.md` (và thông báo lỗi vẫn ghi chữ cũ `'Nạp ISO công ty'` dù commit `df090a8` đã đổi nút thành `'ISO'` trong `Cài đặt`). `AutoCadReadProvider.cs` chưa có API đọc entity/dimension/text.
   - **Phạm vi `P0`:** Read-only phát hiện **Dim override**, **nét sai `ByLayer`**, **Block trùng tọa độ**. Phần va chạm bounding box Text/Dim dễ báo nhầm → tách sang bước 2 (`P1`).
3. **`#12` — Xuất BOQ / Bóc tách `.xlsx` chuẩn cho Dự toán (bản v1)**
   - **Dẫn chứng:** Đã có sẵn `CountBlocks`, `SumLengthsByLayer` (có `INSUNITS` guard) và dữ liệu phòng Tab 1.
   - **Ràng buộc:** Chặn xuất tự động nếu `unit_status == UNKNOWN`.

### B. DUYỆT — `P1` (Triển khai sau khi xong `P0`)
4. **`#3` — Sinh Checklist hồ sơ chi tiết từ 3DNT:** Tái sử dụng luồng Vision LLM sẵn có trên `refs_3dnt` ở Tab 3 (`tab_3dnt.py`).
5. **`#4` — SketchUp Export Cleaner (1 nút):** Đúng mục tiêu Giai đoạn 2 trong `AGENT.md`. Điều kiện: **chỉ làm sau `#13`**, giới hạn v1 ở xóa nét trùng + chuyển `ByLayer` + gom Layer + purge Block rác (chưa nối nét gãy phức tạp).
6. **`#5` — Auto-Dim dây chuyền 3 lớp:** Cần bổ sung `add_dim_aligned` vào `AutoCadWriteProvider.cs` trước; chỉ áp dụng cho dữ liệu phòng/cửa chuẩn từ Tab 1 (`RoomMeasurement`).
7. **`#9` — Kiểm tra QCVN mở rộng (Xây mới):** Nối tiếp tốt trên `5c5d710` (thêm tỷ lệ cửa sổ/sàn cho phòng ngủ và cảnh báo tầng cao/lộ giới theo JSON tham khảo, ghi chú rõ đối chiếu quy hoạch địa phương).

### C. DUYỆT — `P2` (Làm gọn, chưa gấp)
8. **`#11` — Ước tính ngân sách sơ bộ ở Tab 2 Concept:** Đơn giản (`diện tích Tab 1 × đơn giá gói JSON`). Ghi rõ là **ước tính tham khảo**, không thay thế module Dự toán thật.
9. **`#14` — Drafting Style Memory (thu gọn):** Repo đã có `import_iso_from_dwg`. Không cần cơ chế "AI học" phức tạp — chỉ cần hỗ trợ **nhiều profile ISO** theo loại công trình (`căn hộ` / `nhà phố` / `văn phòng`).

### D. TRÌ HOÃN (Defer / Backlog)
- **`#1` — SketchUp ↔ AutoCAD Metadata Bridge:** Chưa có script phía SketchUp để xuất JSON; nên hoàn thiện Tab 4 (`#4`, `#12`) trước khi ôm cả 2 phía.
- **`#6` — Mở rộng MEP (Đèn / Công tắc / Ổ cắm):** `AGENT.md` xếp MEP là ưu tiên 2; cần hoàn tất BOQ/BTU/HP + `insert_hvac_block` cho điều hòa trước.
- **`#8` — Auto-Sheet Set & Mục lục bản vẽ:** Phụ thuộc chặt template khung tên/CTB công ty; chỉ nên làm bảng mục lục đơn giản trước.
- **`#10` — Snag / Defect Log từ ảnh hiện trạng:** Vision LLM dễ nhầm bóng đổ/vết bẩn thành thấm/nứt → ghi thẳng vào CAD gây rủi ro trách nhiệm kỹ thuật. Nếu làm sau này chỉ nên lưu ghi chú nháp nội bộ.

### E. LOẠI BỎ (Reject — phi logic kỹ thuật)
- **`#2` — Kiểm tra lệch 3D vs 2D (Drift Detector qua ảnh/PDF 3DNT):**
  - **Lý do loại:** Ảnh phối cảnh 3D có độ méo perspective, góc che khuất và **không có tỷ lệ đo**, không thể đối chiếu tin cậy với mặt bằng 2D CAD (tỷ lệ 1:1) bằng Vision LLM (dễ báo động giả & bỏ sót lỗi thật).
  - **Hướng đúng duy nhất (nếu sau này làm):** Khi `#1` (SketchUp JSON metadata có tọa độ thật) hoàn tất thì mới so sánh lệch bằng dữ liệu hình học có cấu trúc.

---

## 3. Gói bàn giao (Handoff Brief) cho `agent/ai-cad-gaumine` — Đợt `P0`

1. **`#13` — Undo Group an toàn (`AutoCadWriteProvider.cs`, `executor.py`):**
   - Bổ sung cơ chế gom chuỗi thao tác ghi của Agent vào 1 Undo Group trong AutoCAD để `Ctrl+Z` hoàn tác sạch 1 lần.
   - Bắt buộc đóng group trong `finally` kể cả khi lệnh giữa chừng lỗi.
2. **`#7` — QA/QC v1 read-only (`AutoCadReadProvider.cs`, `iso_qa.py`):**
   - Thêm kiểm tra read-only cho **Dim override**, **nét sai `ByLayer`**, **Block trùng tọa độ** (không tự sửa bản vẽ).
   - Sửa thông báo lỗi cũ `'Nạp ISO công ty'` → `'ISO'` trong `Cài đặt` ở `iso_qa.py`.
3. **`#12` — Xuất BOQ `.xlsx` v1 (Tab 1 / Tab 4):**
   - Kết hợp `CountBlocks` + `SumLengthsByLayer` + diện tích phòng Tab 1 để xuất Excel chia sheet (Cửa, Sàn/Trần/Tường, Chiều dài theo Layer, Thiết bị/HVAC).
   - Chặn xuất nếu `unit_status == UNKNOWN`.

**Ràng buộc:** Không triển khai `#2` (bị loại). Giữ nguyên nhánh `agent/ai-cad-gaumine`, chạy đủ unit test + mock adapter trước khi bàn giao.
