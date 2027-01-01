# Phản biện Xây dựng & Ý tưởng Đợt 2 — AI CAD Gaumine (`#15`–`#20`)

- **Agent:** `agent ideal`
- **Ngày tạo:** 2027-01-01
- **Trạng thái:** `Approved` (đã qua subagent thẩm định độc lập & người dùng phê duyệt phương án 1)
- **Nguồn đối chiếu:**
  - `origin/agent/ideal @ 370c441` ([`docs/ideas/reviews/latest-idea-review.md`](./reviews/latest-idea-review.md))
  - `origin/agent/ai-cad-gaumine @ bd57c89` (đã xong `P0`: `#13` Undo Group, `#7 v1` QA/QC read-only, `#12` Xuất BOQ `.xlsx`)
  - `origin/develop @ 54a1a8b` (`docs/agent-hub/HANDOFF.md`, `ROLES.md`, `AGENTS.md`, `.github/workflows/python-tests.yml`)
  - GitHub Issues đang mở (`P1`): `#1` (Idea `#3`), `#2` (Idea `#4`), `#3` (Idea `#5`), `#4` (Idea `#9`)

---

## 1. Phân tích & Phản biện Xây dựng (hợp tác, không đối đầu)

### Điểm đã làm tốt (giữ nguyên)
- Báo cáo `latest-idea-review.md` bám sát code thật (`AutoCadWriteProvider.cs`, `iso_qa.py`, `INSUNITS`), phân loại `P0/P1/P2/Defer/Reject` rõ ràng và hợp lý.
- Cả 3 hạng mục `P0` (`#13`, `#7 v1`, `#12`) đã hoàn tất gọn trên `agent/ai-cad-gaumine @ bd57c89`.
- Mô hình Phương án C (`develop`, `AGENTS.md`, `HANDOFF.md`, `python-tests.yml`, 4 GitHub Issues cho `P1`) giúp các agent phối hợp rõ ràng.

### Điểm cần lưu ý / đề xuất điều chỉnh cùng nhau
1. **Rủi ro thứ tự khi mở song song `#4` & `#5` trên `.NET IPC` (mục A.2 — `P0/P1`):**
   - `HANDOFF.md` nêu rõ việc build lại `.bundle` trên Windows vẫn **chờ chạy trên Windows**.
   - `PingResult` (`BridgeProtocol.cs:90-97`) hiện chỉ trả `SessionId`, `DocumentId`, `ProcessId`, `AcadVersion`, `ReadOnly`, `BridgeLevel` — chưa có danh sách method/capability để biết `.bundle` đang nạp đã có hàm mới hay chưa.
   - *Đề xuất:* Bổ sung chẩn đoán **IPC Doctor** (`#16`) song song hoặc trước khi tích hợp sâu Issue `#2`/`#3` trên Windows.
2. **CI mới bảo vệ phía Python, chưa chạy test C# (mục A.3 — `P0/P1`):**
   - `.github/workflows/python-tests.yml` chỉ chạy `compileall` + `unittest` Python trên `ubuntu-latest`.
   - Trong khi đó `cad_plugin/tests/Gaumine.CadBridge.Core.Tests/` là pure xUnit test **`net10.0`**, không phụ thuộc Windows/AutoCAD DLL.
   - *Đề xuất:* Thêm CI workflow chạy `dotnet test` (`#15`) để khóa hợp đồng JSON-RPC trước khi triển khai Issue `#2` (`#4`) và `#3` (`#5`).
3. **BOQ `.xlsx` (`#12`) nên có hợp đồng JSON cho liên thông Dự toán sau này (mục A.4 — `P2`):**
   - Hiện `boq_exporter.py` xuất trực tiếp 3 sheet Excel (`Tong_Hop_Phong`, `Block_Thiet_Bi`, `Chieu_Dai_Layer`), chưa có JSON sidecar kèm `schema_version`.
   - Đây **chưa phải** blocker cho đợt `P1`, nên xếp **`P2`** (`#17`) để chuẩn bị sẵn khi khởi động module Dự toán.

---

## 2. Tổng hợp phán quyết thẩm định độc lập & phê duyệt

| Mã | Ý tưởng | Khả quan | Cần thiết | Trạng thái | Ghi chú chính |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **`#15`** | C# `.NET` CI Workflow (`Gaumine.CadBridge.Core.Tests`) | Cao | `P0/P1` | `Approved` | Chạy thuần cross-platform **`net10.0`** trên `ubuntu-latest`. |
| **`#16`** | IPC Doctor (1 nút kiểm tra sức khỏe cầu nối) | Trung bình | `P0/P1` | `Approved` | Tách bước 1 pure Python read-only; đặt nút trong `Cài đặt` hoặc `conn_frame`. |
| **`#17`** | BOQ JSON Sidecar Contract (`schema_version`) | Cao | `P2` | `Approved (P2)` | Mặc định `export_json_sidecar=False`; lưu ý `DrawingState` chưa có `insunits: int`. |
| **`#18`** | QA Safe Auto-Fix | Thấp | Trùng | `Rejected` | Trùng phạm vi `ByLayer` + Undo Group với Issue `#2` (`#4`); `InspectQaIssues` chưa trả handle/ID. |
| **`#19`** | Manual Survey Photo Pinning | Cao | Backlog | `Deferred` | Chờ test Windows Tab 1 & xong Issue `#4` (`#9`) để tránh phình `tab_survey.py`. |
| **`#20`** | Batch Preflight Checklist (1 chạm) | Cao | Backlog | `Deferred` | Trùng phần lớn nút `QA ISO` + guard `Xuất BOQ` sẵn có; `quick_frame` đã chật 7 nút. |

---

## 3. Chi tiết các ý tưởng ĐƯỢC DUYỆT (`#15`, `#16`, `#17`)

### `#15` — C# `.NET` CI Workflow cho `Gaumine.CadBridge.Core.Tests` (`P0/P1`)
- **Mục tiêu & Giá trị:** Chặn sớm lỗi vỡ giao thức JSON-RPC / allowlist C# khi nhiều agent cùng sửa `.NET IPC` trong các Issue `#2` (`#4`) và `#3` (`#5`).
- **Vị trí tác động:** `.github/workflows/dotnet-tests.yml` (hoặc thêm job vào workflow CI hiện có), không chạm code AutoCAD.
- **Dẫn chứng kỹ thuật:**
  - `Gaumine.CadBridge.Core.csproj` và `Gaumine.CadBridge.Core.Tests.csproj` đều target **`net10.0`**, SDK thuần `Microsoft.NET.Sdk`, **không** tham chiếu Windows hay AutoCAD DLL.
  - `BridgeDispatcherTests.cs` và `BridgeDispatcherL1Tests.cs` dùng fake provider trong bộ nhớ → chạy trực tiếp trên `ubuntu-latest` bằng `dotnet test agents/ai-cad-gaumine/cad_plugin/tests/Gaumine.CadBridge.Core.Tests/Gaumine.CadBridge.Core.Tests.csproj`.
- **Bước tiếp theo cho `develop`:** Mở Issue/PR nhỏ (~20 dòng YAML), kiểm tra xanh trên GitHub Actions.

### `#16` — IPC Doctor: Kiểm tra sức khỏe cầu nối 1 nút (`P0/P1`)
- **Mục tiêu & Giá trị:** Gỡ trực tiếp điểm nghẽn *"Build lại `.bundle` trên Windows"* trong `HANDOFF.md`, giúp chủ dự án biết ngay app đang thiếu package nào hay đang kết nối nhầm bản `.bundle` cũ.
- **Vị trí tác động:** `app/cad_bridge/`, `app/updater.py` (mở rộng kiểm tra ngoài `_ensure_pdf_dependencies`), UI đặt trong dialog **`Cài đặt`** hoặc **`conn_frame`** (lưu ý: **không** nhét nút thứ 8 vào thanh `quick_frame` trong `tab_detail.py:824-888` vì đã có 7 nút).
- **Thiết kế 2 bước (tránh phụ thuộc vòng):**
  - **Bước 1 (pure Python, read-only, làm ngay):** Kiểm tra Python env, gói bắt buộc (`openpyxl`, `pymupdf`, `customtkinter`), trạng thái kết nối COM vs `.NET IPC`, và probe read-only `cad.ping` / `cad.inspect_qa_issues` để phát hiện `.bundle` cũ (tương thích ngược khi `PingResult` chưa có trường `capabilities`).
  - **Bước 2 (tùy chọn khi rebuild `.bundle`):** Bổ sung trường tùy chọn `capabilities` / `methods` vào `PingResult` (`BridgeProtocol.cs:90-97`) để từ đó về sau luôn báo chính xác danh sách hàm IPC đang nạp.
- **Ràng buộc:** Hoàn toàn read-only, không tự sửa file hệ thống hay ghi vào bản vẽ CAD.

### `#17` — BOQ JSON Sidecar Contract (`schema_version`) (`P2`)
- **Mục tiêu & Giá trị:** Chuẩn bị hợp đồng dữ liệu ổn định để module Dự toán tương lai đọc trực tiếp từ kết quả `#12` mà không phải parse bố cục `.xlsx`.
- **Vị trí tác động:** `agents/ai-cad-gaumine/app/project/boq_exporter.py`, `agents/ai-cad-gaumine/tests/test_boq_exporter.py` (và tùy chọn bổ sung `insunits: int | None = None` vào `DrawingState` ở `app/cad_bridge/base.py:22-30`).
- **Ràng buộc:**
  - Giữ tham số **`export_json_sidecar: bool = False`** mặc định tắt để tương thích ngược hoàn toàn với `export_boq_xlsx`.
  - Vẫn giữ nguyên unitless guard: nếu `unit_status == "UNKNOWN"` thì chặn xuất cả `.xlsx` lẫn `.boq.json`.

---

## 4. Ghi chú ngắn về mục `Rejected` & `Deferred`
- **`#18` (`Rejected`):** Không mở Issue riêng vì trùng phạm vi `ByLayer` + xem trước + Undo Group với GitHub **Issue `#2`** (`#4` SketchUp Export Cleaner v1), và `InspectQaIssues` (`AutoCadReadProvider.cs:460-545`) hiện không trả entity handle/ID. *Gợi ý nhỏ:* nếu cần xóa Block trùng tọa độ giữ 1 bản gốc, có thể bổ sung thành tùy chọn v2 ngay dưới Issue `#2`.
- **`#19` (`Deferred`):** Giữ trong backlog sau khi hoàn tất test Windows Tab 1 và đóng Issue `#4` (`#9`), tránh phình `tab_survey.py` (~800 dòng) và migration JSON `ProjectData.site_photos` quá sớm.
- **`#20` (`Deferred`):** Giữ trong backlog UX nhỏ khi rà lại bố cục `tab_detail.py` sau đợt `P1` (phần lớn chức năng đã có ở nút `QA ISO` + guard trong `Xuất BOQ`).

---

## 5. Hành động tiếp theo đề xuất cho `develop` / `agent/ai-cad-gaumine`
1. **Quick win ngay:** Tạo Issue & PR cho **`#15`** (`.github/workflows/dotnet-tests.yml`, `net10.0`).
2. **Hỗ trợ test Windows:** Triển khai **`#16`** bước 1 (pure Python read-only) đặt trong `Cài đặt` hoặc `conn_frame`.
3. **Sau đợt `P1` (`#1`–`#4`):** Cân nhắc mở **`#17`** (`P2`) khi bắt đầu thiết kế module Dự toán.
