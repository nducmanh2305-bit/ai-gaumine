# Backlog 14 Ý tưởng Phát triển — AI CAD Gaumine

- **Agent:** `agent ideal`
- **Ngày tạo:** 2026-12-30
- **Trạng thái:** `Proposed`
- **Nguồn đối chiếu:** Repo `nducmanh2305-bit/ai-gaumine`, nhánh `agent/ai-cad-gaumine` (commit `5c5d710`, ngày `2026-12-30`)

## 1. Mục tiêu & Giá trị cho hệ sinh thái AI Gaumine
Tăng tốc độ triển khai bản vẽ kỹ thuật 2D, giảm thao tác lặp lại trên AutoCAD và nối liền chuỗi dữ liệu **3D (SketchUp) ↔ 2D (AutoCAD) ↔ Dự toán ↔ Marketing** theo mô hình *one-person company*. Toàn bộ 14 ý tưởng dưới đây được lọc kỹ để **không trùng** với các phần đã hoàn thiện trong `agent/ai-cad-gaumine`.

## 2. Tóm tắt hiện trạng đã đối chiếu (`agent/ai-cad-gaumine`)
- **Core & Bridge:** Desktop CustomTkinter (Always-on-top) + AutoCAD COM API + **.NET IPC Named Pipe Plugin** (`L0 read-only`, `L1 write`, bảo vệ đơn vị `INSUNITS`, `list_open_documents`, `pick_point`, `pick_polyline_points`) + **MCP Server** + Auto-updater GitHub.
- **Tab 1 (`tab_survey.py`):** Chế độ **Xây mới** (đọc Sổ đỏ/PDF, `KT-HT-RANHDAT`, mật độ XD theo QCVN 01:2021/BXD, lùi trước/sau, AI gợi ý MB phòng, sửa/xóa phòng, cảnh báo vượt ranh/chồng lấn) & **Cải tạo** (`Vẽ tay`, phòng L/T, cột/dầm/hộp kỹ thuật, tag cửa `D1/S1/VK01`, `cos.t/cos.d`, thoát nước `KT-HT-MEP`, khung tên A3 + `GHI CHU`).
- **Tab 2 (`tab_concept.py`):** PA1 Base / PA2 Phụ, phân loại công trình, diff phiên bản, Moodboard card, xuất PDF, ISO công ty.
- **Tab 3 (`tab_3dnt.py`):** Kho tham chiếu riêng theo dự án (`refs_3dnt`: PDF/SKP/ảnh) + nút `AI Đề xuất ĐH`.
- **Tab 4 (`tab_detail.py`):** Chụp màn hình + Vision LLM, kiểm tra ISO (`iso_qa.py`), `hvac_designer/layout_engine.py`, công cụ nhanh (layer, vẽ cơ bản, đếm block, tổng dài, CSV).

---

## 3. Chi tiết 14 Ý tưởng Đề xuất

### A. Nâng cấp Tab 3 (`tab_3dnt.py`) — Mắt xích 3D → 2D đang mỏng nhất
1. **SketchUp ↔ AutoCAD Metadata Bridge**
   - **Tác động:** Tab 3 (`tab_3dnt.py`), `cad_bridge`, có thể thêm script xuất JSON nhỏ từ SketchUp.
   - **Nội dung:** Đọc JSON metadata xuất từ SketchUp (danh sách Tag/Layer, Scene, kích thước đồ nội thất, cao độ trần) để tự động map sang Layer/Block chuẩn của AutoCAD.
   - **Lưu ý / Rủi ro:** Cần quy ước schema JSON thống nhất giữa SketchUp và AI CAD Gaumine để tránh lệch đơn vị (`mm`/`cm`/`m`).

2. **Kiểm tra lệch 3D vs 2D (Drift Detector)**
   - **Tác động:** Tab 3 (`tab_3dnt.py`), Tab 1/Tab 4.
   - **Nội dung:** AI đối chiếu ảnh/PDF 3DNT với mặt bằng Tab 1/Tab 4 để cảnh báo sớm khi vị trí cửa, tủ, máy lạnh ở bản 3DNT khác với bản CAD hiện hành.
   - **Lưu ý / Rủi ro:** Nên trả về danh sách cảnh báo theo mức độ (Cao/Trung bình/Thấp) để người dùng tự quyết định cập nhật 2D hay 3D.

3. **Sinh Checklist Hồ sơ chi tiết tự động từ 3DNT**
   - **Tác động:** Tab 3 (`tab_3dnt.py`) → bàn giao sang Tab 4 (`tab_detail.py`).
   - **Nội dung:** AI đọc các view 3DNT và tự sinh danh sách các bản vẽ chi tiết cần triển khai theo từng phòng (tủ bếp, vách TV, trần thạch cao, chiếu sáng, ổ cắm…).
   - **Lưu ý / Rủi ro:** Cho phép người dùng tick bỏ/thêm đầu mục trước khi lưu vào dự án.

### B. Tự động hóa mạnh Tab 4 (`tab_detail.py`) & `.NET IPC`
4. **SketchUp Export Cleaner (1 nút)**
   - **Tác động:** Tab 4 (`tab_detail.py`), `.NET IPC` (`AutoCadWriteProvider.cs`).
   - **Nội dung:** Dọn nét trùng, nối nét gãy thành Polyline kín, đưa thuộc tính về `ByLayer`, gom Layer chuẩn KT/NT, purge Block rác cho file `.dwg` xuất từ SketchUp.
   - **Lưu ý / Rủi ro:** Bắt buộc bọc trong 1 Undo Group và có xem trước số lượng đối tượng sẽ xóa/nối.

5. **Auto-Dim dây chuyền 3 lớp**
   - **Tác động:** Tab 4 (`tab_detail.py`), `survey_drawer.py`, `.NET IPC`.
   - **Nội dung:** Tự động đi 3 đường dim chuẩn kỹ thuật (chi tiết mảng tường/cửa → tim cột/vách → tổng kích thước) từ dữ liệu phòng và cửa đã có.
   - **Lưu ý / Rủi ro:** Cần thuật toán tránh chồng chữ dim cho các mảng tường nhỏ (< 300mm).

6. **Mở rộng MEP từ `hvac_designer`**
   - **Tác động:** `app/hvac_designer/`, Tab 4 (`tab_detail.py`).
   - **Nội dung:** Bổ sung **Auto-Layout Đèn / Công tắc / Ổ cắm** theo loại phòng (khách, ngủ, bếp, WC) và tiêu chuẩn công suất/độ rọi, tự gán đúng layer MEP.
   - **Lưu ý / Rủi ro:** Đọc cấu hình block ký hiệu từ ISO công ty để khớp thư viện thực tế.

7. **QA/QC thông minh hơn (mở rộng `iso_qa.py`)**
   - **Tác động:** `app/project/iso_qa.py`, `.NET IPC` (`AutoCadReadProvider.cs`).
   - **Nội dung:** Phát hiện **Dim override** (nhập tay giả số kích thước), **Text/Dim đè nhau** (va chạm bounding box), nét vẽ sai `ByLayer`, Block trùng tọa độ.
   - **Lưu ý / Rủi ro:** Chỉ đọc (read-only), không tự ý sửa dim/text khi chưa có xác nhận.

8. **Auto-Sheet Set & Mục lục bản vẽ**
   - **Tác động:** Tab 4 (`tab_detail.py`), `.NET IPC`.
   - **Nội dung:** Tự động xếp các mặt bằng vào layout A3/A4 PaperSpace, đánh mã (`KT-01`, `NT-01`, `DH-01`…), xuất PDF gộp kèm bảng mục lục tự động.
   - **Lưu ý / Rủi ro:** Phụ thuộc template khung tên A3/A4 chuẩn của công ty.

### C. Tăng giá trị Tab 1 (`tab_survey.py`) & Tab 2 (`tab_concept.py`)
9. **Kiểm tra QCVN mở rộng cho chế độ Xây mới**
   - **Tác động:** Tab 1 (`tab_survey.py`), `app/project/models.py`.
   - **Nội dung:** Ngoài mật độ XD (`QCVN 01:2021/BXD`), bổ sung kiểm tra khoảng lùi tối thiểu theo lộ giới đường, tầng cao tối đa, tỷ lệ thông gió/chiếu sáng tự nhiên cho phòng ngủ (diện tích cửa sổ / diện tích sàn).
   - **Lưu ý / Rủi ro:** Ghi rõ điều khoản/bảng tra quy chuẩn để người dùng đối chiếu khi có quy hoạch riêng địa phương.

10. **Snag / Defect Log từ ảnh hiện trạng cải tạo**
    - **Tác động:** Tab 1 (`tab_survey.py`), `video_frames.py`, khung `GHI CHU` trong CAD.
    - **Nội dung:** AI đọc ảnh/video khảo sát hiện trạng để liệt kê khiếm khuyết (thấm, nứt, cột lệch, vị trí ổ điện/ống cũ) rồi đổ thẳng thành bảng ghi chú cải tạo trong bản vẽ CAD.
    - **Lưu ý / Rủi ro:** Cho phép sửa/duyệt danh sách lỗi trước khi chèn vào CAD.

11. **Ước tính ngân sách sơ bộ ngay ở Tab 2 Concept**
    - **Tác động:** Tab 2 (`tab_concept.py`), `app/concept/`.
    - **Nội dung:** Gắn định mức gói hoàn thiện (Cơ bản / Khá / Cao cấp) × diện tích phòng từ Tab 1 để hiện khoảng chi phí dự kiến cho PA1/PA2, giúp khách chốt phương án nhanh hơn.
    - **Lưu ý / Rủi ro:** Đơn giá nên lưu thành file JSON cấu hình cục bộ để dễ cập nhật theo thị trường.

### D. Liên thông hệ sinh thái AI Gaumine (One-person Company)
12. **Xuất BOQ / Bóc tách `.xlsx` chuẩn cho Dự toán**
    - **Tác động:** `cad_bridge` (`.NET IPC` unit guard), Tab 1, Tab 4.
    - **Nội dung:** Kết hợp `count_blocks` + `sum_lengths_by_layer` (đã có kiểm soát đơn vị `INSUNITS`) + diện tích phòng Tab 1 để xuất file Excel chia sẵn sheet Cửa, Sàn/Trần/Tường, Len chân tường, Điều hòa/MEP.
    - **Lưu ý / Rủi ro:** Nếu `unit_status == UNKNOWN`, chặn xuất tự động và yêu cầu người dùng xác nhận đơn vị trước.

13. **Undo Transaction an toàn cho lệnh hàng loạt**
    - **Tác động:** `.NET IPC` (`AutoCadWriteProvider.cs`), `agent_core/executor.py`.
    - **Nội dung:** Gom mọi thao tác sửa/xóa hàng loạt của Agent vào 1 Undo Group trong AutoCAD để bấm `Ctrl+Z` 1 lần là hoàn tác sạch.
    - **Lưu ý / Rủi ro:** Đảm bảo luôn đóng transaction/undo group kể cả khi lệnh giữa chừng bị lỗi.

14. **Drafting Style Memory (Học thói quen vẽ riêng)**
    - **Tác động:** `reference_store.py` (`import_iso_from_dwg`), `agent_core`.
    - **Nội dung:** Lưu thư viện quy tắc đặt tên Layer, Dimstyle, Textstyle, Block từ các file `.dwg` mẫu đẹp nhất của chủ dự án làm chuẩn mặc định cho mọi dự án sau.
    - **Lưu ý / Rủi ro:** Tách riêng hồ sơ ISO theo loại công trình (căn hộ / nhà phố / văn phòng) nếu có khác biệt.

---

## 4. Hành động tiếp theo đề xuất cho `agent/ai-cad-gaumine`
1. **Ưu tiên ngắn hạn (Quick Win):** Ý tưởng #13 (Undo Group an toàn), #7 (bắt Dim override & sai `ByLayer`), #12 (xuất Excel BOQ cơ bản từ dữ liệu sẵn có).
2. **Ưu tiên trung hạn (High Leverage):** Ý tưởng #4 (SketchUp Export Cleaner), #5 (Auto-Dim 3 lớp), #3 (Checklist từ 3DNT).
3. Khi chọn ý tưởng nào để triển khai, viết spec ngắn trong `docs/superpowers/specs/` trên nhánh `agent/ai-cad-gaumine` và cập nhật trạng thái tương ứng trong `docs/ideas/README.md`.
