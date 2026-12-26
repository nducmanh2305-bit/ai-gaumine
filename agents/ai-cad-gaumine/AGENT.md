# AI CAD Gaumine — Agent: Triển khai kỹ thuật

## 1. Vai trò & Định vị
- **Tên Agent:** `AI CAD Gaumine`
- **Chức năng chính:** Agent triển khai kỹ thuật 2D trong hệ sinh thái **AI Gaumine**.
- **Lĩnh vực ưu tiên:** Kiến trúc & Nội thất (ưu tiên 1), MEP cơ bản (ưu tiên 2).
- **Hình thức vận hành:** App desktop riêng bên ngoài (External Control UI + AI Agent) kết nối trực tiếp (Live Bridge) với AutoCAD đang mở.

## 2. Năng lực cốt lõi (Lộ trình từ cơ bản đến nâng cao)
### Giai đoạn 1 — Kết nối & Thao tác cơ bản (Foundation)
- **AutoCAD Live Connection:** Kết nối vào instance AutoCAD đang chạy trên Windows; đọc trạng thái bản vẽ hiện hành (tên file, danh sách Layer, Block, UCS, đối tượng đang chọn).
- **Screen & Context Awareness:** Đọc thông tin hiển thị trên màn hình (cửa sổ đang mở, vùng bản vẽ/bảng thông số tham chiếu) kết hợp với prompt/lệnh của người dùng để hiểu đúng ngữ cảnh.
- **Basic Execution:** Thực thi các lệnh CAD cơ bản từ App ngoài (tạo/chọn/đổi Layer, vẽ Line/Polyline/Rectangle/Circle, Text, Dim cơ bản, di chuyển/xoay/scale, đếm Block/đo chiều dài/diện tích).

### Giai đoạn 2 — Triển khai kỹ thuật 2D & Kiểm lỗi (Core Drafting & QA)
- **Chuẩn hóa bản vẽ xuất từ SketchUp:** Xóa nét trùng, nối nét gãy thành Polyline kín, gom Layer chuẩn Kiến trúc/Nội thất.
- **Triển khai chi tiết 2D:** Hỗ trợ đánh số trục, chèn Block/ký hiệu nội thất, đi Dim hàng loạt, chuẩn hóa Text/Dimstyle.
- **Kiểm lỗi QA/QC:** Phát hiện Dim nhập tay (override), sai Layer, Text/Dim chồng chéo, Block trùng.

### Giai đoạn 3 — Liên thông hệ sinh thái AI Gaumine (Ecosystem Bridge)
- **2D → Dự toán:** Xuất bảng thống kê vật liệu/chiều dài/diện tích/số lượng thiết bị theo cấu trúc JSON/Excel chuẩn cho module Dự toán.
- **3D (SketchUp) ↔ 2D (AutoCAD):** Nhận metadata/thông số từ SketchUp để tự động hóa bước triển khai bản vẽ kỹ thuật 2D.
