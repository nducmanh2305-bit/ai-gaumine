# Design Doc — AI CAD Gaumine (MVP — Hướng 2: Python + AutoCAD COM API)

**Ngày:** 2026-12-26  
**Nhánh:** `agent/ai-cad-gaumine`  
**Trạng thái:** Chờ duyệt (Pending Approval)

---

## 1. Mục tiêu & Lý do (Intent & Why)
Xây dựng **AI CAD Gaumine** (*Agent: Triển khai kỹ thuật*) dạng app desktop riêng trên Windows, kết nối trực tiếp vào AutoCAD đang mở qua **AutoCAD COM API**. App có khả năng đọc ngữ cảnh màn hình máy tính + trạng thái bản vẽ hiện tại và tiếp nhận yêu cầu tự nhiên từ người dùng để thực thi các thao tác AutoCAD từ cơ bản đến nâng cao. Đây là module nền tảng đầu tiên trong hệ sinh thái cá nhân **AI Gaumine** (liên thông 3D – 2D – Dự toán – Marketing).

## 2. Phạm vi MVP (Goals, Non-Goals, Anti-Goals)
### Goals (Mục tiêu Giai đoạn 1)
1. **Kết nối AutoCAD sống (Live COM Connection):** Tự động bắt phiên AutoCAD đang chạy trên Windows, đọc tên file `.dwg`, danh sách Layer, danh sách Block và tập đối tượng đang chọn (`PickfirstSelectionSet`).
2. **Đọc ngữ cảnh màn hình (Screen & Context Awareness):** Chụp màn hình hoặc cửa sổ đang mở, gửi kèm trạng thái bản vẽ CAD hiện tại vào Vision LLM để hiểu người dùng đang nhìn gì và muốn làm gì.
3. **Thực thi thao tác cơ bản → kiểm tra/bóc tách sơ bộ:**
   - Quản lý Layer: tạo layer mới, đặt layer hiện hành, chuyển layer cho đối tượng đang chọn.
   - Vẽ hình học cơ bản: Line, Polyline khép kín (hình chữ nhật/khung), Circle, Text/MText, DimAligned.
   - Thống kê & kiểm tra cơ bản: đếm số lượng Block theo tên, tính tổng chiều dài Line/Polyline theo Layer, xuất bảng thống kê ra CSV/JSON.
   - Gửi lệnh native AutoCAD qua `SendCommand` khi cần thao tác linh hoạt.
4. **An toàn thao tác:** Hiển thị bản xem trước danh sách hành động trước khi thực thi các lệnh sửa/xóa hàng loạt.

### Non-Goals (Chưa làm ở Giai đoạn 1)
- Chưa viết plugin `.NET`/LISP cài vào bên trong AutoCAD (giữ đúng Hướng 2: Python thuần + COM).
- Chưa tự động xử lý làm sạch toàn bộ bản vẽ xuất từ SketchUp ở mức nâng cao (sẽ là Giai đoạn 2 sau khi nền tảng COM + Agent ổn định).
- Chưa xây dựng module Dự toán hoàn chỉnh, Marketing hay kết nối trực tiếp API SketchUp.

### Anti-Goals (Tránh tuyệt đối)
- Không tự ý chạy lệnh xóa/sửa hàng loạt trên bản vẽ thật mà không báo trước hoặc không cho Undo.
- Không khóa cứng vào một nhà cung cấp AI duy nhất (phải tách lớp AI Provider để dễ đổi model).

## 3. Ràng buộc kỹ thuật (Constraints)
- **Hệ điều hành đích:** Windows 10/11 + AutoCAD Desktop (có hỗ trợ COM Automation).
- **Ngôn ngữ & Stack:** Python 3.11+, `pywin32` / `comtypes` (AutoCAD COM), `CustomTkinter` (UI desktop gọn nhẹ, dark mode), `mss` + `Pillow` (chụp màn hình), `pytest` (kiểm thử).
- **Kiểm thử đa môi trường:** Mọi thao tác gọi AutoCAD COM phải đi qua interface `CadAdapter` để có thể chạy unit test và giao diện bằng `MockCadAdapter` ngay cả khi không có AutoCAD/Windows.

## 4. Các hướng đã cân nhắc (Approaches)
1. **Hướng 1 (Hybrid: Python ngoài + Bridge .NET/LISP trong CAD):** Tốc độ xử lý hàng loạt cao nhất nhưng phải cài thêm plugin vào AutoCAD.
2. **Hướng 2 (Python thuần + AutoCAD COM API) — ĐÃ CHỌN:** Chỉ cần 1 app Python duy nhất bên ngoài, không can thiệp cài đặt AutoCAD, ra bản chạy thử nhanh nhất và dễ tích hợp AI/Vision/Excel cho hệ sinh thái AI Gaumine.
3. **Hướng 3 (C# WPF + AutoCAD .NET API):** Mạnh về hiệu năng CAD nhưng chậm ra MVP và khó mở rộng nhanh phần AI/Vision.

## 5. Kiến trúc hệ thống (Architecture)

```text
ai-cad-gaumine/
├── app/
│   ├── main.py                  # Entry point khởi chạy Desktop UI
│   ├── config.py                # Cấu hình API key, model, AutoCAD settings
│   ├── cad_bridge/
│   │   ├── base.py              # Abstract CadAdapter + data models (LayerInfo, EntitySummary...)
│   │   ├── win32_com.py         # Triển khai thật kết nối AutoCAD qua pywin32 COM API
│   │   └── mock_adapter.py      # Adapter giả lập để test logic & UI không cần AutoCAD
│   ├── screen_context/
│   │   └── capture.py           # Chụp màn hình / cửa sổ đang active (mss + Pillow)
│   ├── agent_core/
│   │   ├── llm_client.py        # Giao tiếp Vision LLM (nhận ảnh màn hình + CAD state + prompt)
│   │   ├── tools.py             # Định nghĩa các tool CAD cơ bản Agent được phép gọi
│   │   └── executor.py          # Chuyển tool call thành lệnh trên CadAdapter + cơ chế xác nhận
│   └── ui/
│       └── main_window.py       # Giao diện CustomTkinter (Always-on-top, Chat, Screen Capture, Quick Actions, Log)
├── tests/
│   ├── test_mock_cad.py
│   └── test_executor.py
└── requirements.txt
```

### Luồng xử lý chính
1. Người dùng mở AutoCAD và mở app **AI CAD Gaumine** bên cạnh (có nút ghim luôn nổi trên cùng — *Always on top*).
2. Người dùng bấm **"Đọc màn hình"** (tùy chọn) và nhập yêu cầu bằng tiếng Việt (ví dụ: *"Tạo layer NOI_THAT_GO màu vàng và vẽ hình chữ nhật 2400x600 tại gốc 0,0"* hoặc *"Đếm các block cửa trong bản vẽ và xuất ra CSV"*).
3. `screen_context` lấy ảnh màn hình + `cad_bridge` đọc trạng thái bản vẽ hiện tại -> gửi vào `agent_core`.
4. `agent_core` trả về kế hoạch hành động (`tool_calls`) -> hiển thị lên khung xem trước.
5. Nếu là lệnh đọc/thống kê hoặc vẽ mới đơn giản: thực thi ngay (hoặc hỏi xác nhận nếu là thao tác sửa/xóa) qua `Win32ComCadAdapter` trực tiếp lên AutoCAD đang mở.

## 6. Phần để kỹ sư chủ động triển khai
- Chọn thư viện đóng gói `.exe` (`PyInstaller`) khi bàn giao chạy trên Windows.
- Tinh chỉnh prompt hệ thống cho `agent_core` theo thuật ngữ Kiến trúc/Nội thất Việt Nam.
