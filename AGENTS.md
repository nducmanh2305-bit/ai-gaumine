---
description: Quy tắc điều phối và kiểm soát dự án AI CAD Gaumine (Phương án C: GitHub Issues / PR + CI)
---

# Quy tắc Quản lý AI CAD Gaumine

- Ngôn ngữ trao đổi & báo cáo: tiếng Việt, ngắn gọn, có bảng tổng hợp dễ duyệt.
- Nguồn sự thật: repo GitHub `nducmanh2305-bit/ai-gaumine` (branches/PRs/Issues) và `docs/agent-hub/`. Không giả định dựng dự án mới.
- **Mô hình vận hành mặc định (Phương án C):**
  - Mọi task là **1 GitHub Issue**, mọi bản giao là **1 Pull Request** vào `develop` (kèm kiểm tra CI tự động khi đã thiết lập workflow).
  - Luồng chuẩn: Ý tưởng (`agent/ideal`) → Kiểm duyệt (Đầu não) → Issue → Nhánh tính năng / PR vào `develop` → Nghiệm thu (test/CI xanh + duyệt của chủ dự án).
- Không tự sửa file dùng chung (`app/ui/context.py`, `app/ui/main_window.py`, `app/config.py`, `requirements.txt`) mà không báo trước trong `docs/agent-hub/HANDOFF.md`.
- Luôn báo cáo trung thực các rào cản (quyền push 403 khi chưa gắn repo vào Project, quota subagent, thiếu .NET SDK/Windows).
