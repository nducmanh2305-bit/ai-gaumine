# Agent Hub — Nhánh `develop` (Phát triển & Bảo trì AI CAD Gaumine)

Nhánh `develop` là **điểm kết nối chung** để phát triển, bảo trì và điều phối nhiều đoạn chat / agent cùng làm việc trên repo `nducmanh2305-bit/ai-gaumine`.

- **Gốc nhánh `develop`:** tách từ `agent/ai-cad-gaumine @ 5c5d710` (đã bao gồm toàn bộ lịch sử của `feat/hybrid-ipc-v0-ro @ 70d0198` và `main @ 66139a9`).
- **Tài liệu phối hợp:**
  - `docs/agent-hub/ROLES.md` — phân vai từng agent/chat và vùng file phụ trách.
  - `docs/agent-hub/HANDOFF.md` — trạng thái hiện tại, việc tồn đọng, nhật ký bàn giao giữa các phiên.

## Quy trình cho mỗi đoạn chat (1 chat = 1 nhân viên)

1. **Bắt đầu phiên:**
   - `git fetch origin && git checkout develop && git pull origin develop`
   - Đọc `docs/agent-hub/HANDOFF.md` và `docs/agent-hub/ROLES.md` để nắm việc đang mở và tránh đụng file của người khác.
2. **Khi làm tính năng / sửa lỗi:**
   - Tạo nhánh ngắn từ `develop` theo vai trò:
     - `feat/<module>-<mo-ta>` (tính năng mới)
     - `fix/<module>-<mo-ta>` (sửa lỗi / bảo trì)
     - Ví dụ: `feat/hvac-boq`, `feat/ipc-l1-write`, `fix/pdf-reader`.
   - Chỉ sửa trong phạm vi thư mục phụ trách (xem `ROLES.md`), hạn chế sửa chồng chéo file dùng chung (`app/ui/main_window.py`, `app/ui/context.py`) nếu không báo trước trong `HANDOFF.md`.
3. **Kiểm tra trước khi bàn giao:**
   - Python: `cd agents/ai-cad-gaumine && python3 -m unittest discover -s tests` và `python3 -m compileall -q app`
   - .NET (nếu sửa `cad_plugin/`): `dotnet test agents/ai-cad-gaumine/cad_plugin/tests/Gaumine.CadBridge.Core.Tests`
4. **Kết thúc phiên / bàn giao cho chat khác:**
   - Commit & push nhánh làm việc, mở Pull Request vào `develop` (hoặc merge khi đã qua review/test).
   - Cập nhật 1 mục mới vào `docs/agent-hub/HANDOFF.md` (đã làm gì, test ra sao, còn vướng gì, ai làm tiếp).
