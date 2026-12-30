# Phân vai Agent (Mỗi đoạn chat = 1 nhân viên)

Dưới đây là cách chia vai gợi ý để nhiều đoạn chat cùng phát triển & bảo trì `agents/ai-cad-gaumine/` mà không giẫm chân nhau.

| Vai trò (Tên chat gợi ý) | Chức năng chính | Thư mục / file phụ trách | Nhánh mẫu |
|---|---|---|---|
| **Tab 1 — Hiện trạng & Khảo sát** | Xây mới / Cải tạo, đọc Sổ đỏ & phác thảo PDF/ảnh, AI gợi ý MB, kiểm tra QCVN, vẽ ranh đất & mặt bằng hiện trạng | `app/project/models.py`, `app/project/storage.py`, `app/project/survey_drawer.py`, `app/project/sketch_parser.py`, `app/project/sketch_markup.py`, `app/ui/tab_survey.py`, `tests/test_project_survey.py` | `feat/survey-*` / `fix/survey-*` |
| **Tab 2 & 3 — Concept & 3DNT** | Phương án Concept, moodboard, ISO công ty, kho tài liệu 3DNT, liên thông sang Tab 4 | `app/concept/*`, `app/screen_context/reference_store.py`, `app/ui/tab_concept.py`, `app/ui/tab_3dnt.py`, `tests/test_concept_engine.py`, `tests/test_reference_store.py` | `feat/concept-*` / `feat/3dnt-*` |
| **Tab 4 — Hồ sơ CAD & HVAC** | Thiết kế HVAC, gợi ý BTU/HP, xuất BOQ CSV/XLSX, kiểm tra QA ISO, thực thi lệnh AI | `app/hvac_designer/*`, `app/project/iso_qa.py`, `app/agent_core/*`, `app/ui/tab_detail.py`, `tests/test_hvac_layout.py`, `tests/test_iso_qa.py`, `tests/test_executor.py` | `feat/hvac-*` / `fix/detail-*` |
| **Plugin .NET & IPC Bridge** | Plugin AutoCAD 2027 (`.bundle`), Named Pipe IPC L0/L1, fallback COM | `cad_plugin/**`, `app/cad_bridge/*`, `tests/test_dotnet_ipc.py`, `tests/test_ipc_*.py`, `tests/test_mock_cad.py` | `feat/ipc-*` / `fix/plugin-*` |
| **QA, Review & Bảo trì** | Chạy test, review PR trước khi merge vào `develop`, kiểm tra `updater.py`, đóng gói & tài liệu | `tests/test_ui_startup_smoke.py`, `tests/test_updater.py`, `app/updater.py`, `docs/agent-hub/*` | `chore/*` / `fix/maint-*` |

## File dùng chung (cần báo trước khi sửa)

- `agents/ai-cad-gaumine/app/ui/context.py`
- `agents/ai-cad-gaumine/app/ui/main_window.py`
- `agents/ai-cad-gaumine/app/config.py`
- `agents/ai-cad-gaumine/requirements.txt`

Khi cần sửa các file này, ghi rõ trong `docs/agent-hub/HANDOFF.md` để các agent khác pull về sớm và tránh xung đột merge.
