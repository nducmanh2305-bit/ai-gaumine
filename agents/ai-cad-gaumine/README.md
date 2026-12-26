# AI CAD Gaumine — Hướng dẫn chạy MVP (Windows + AutoCAD)

## 1. Cài đặt trên Windows
```powershell
cd agents\ai-cad-gaumine
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 2. Cấu hình AI Vision (tùy chọn)
Nếu muốn Agent dùng AI đọc ảnh màn hình và hiểu ngôn ngữ tự nhiên nâng cao, thiết lập biến môi trường (hỗ trợ API chuẩn OpenAI-compatible):
```powershell
set GAUMINE_LLM_API_KEY=your_api_key_here
set GAUMINE_LLM_MODEL=gpt-4o-mini
```
Nếu chưa đặt API key, app vẫn chạy được bộ lệnh tiếng Việt cục bộ (tạo layer, vẽ hình chữ nhật/đường tròn, đếm block, đo tổng dài, xuất CSV).

## 3. Chạy App
1. Mở AutoCAD trên Windows và mở sẵn một bản vẽ `.dwg`.
2. Chạy app **AI CAD Gaumine**:
```powershell
python -m app.main
```
3. Bấm **Kết nối AutoCAD đang mở**, sau đó thử **Đọc màn hình**, **Đếm Block**, **Tổng dài**, hoặc nhập lệnh tiếng Việt.

## 4. Chạy Unit Test
```powershell
python -m unittest discover -s tests -v
```

## 5. Dùng làm MCP Server (nối trực tiếp AutoCAD với Antigravity / Claude / Cursor)
Cấu hình MCP Client trên Windows (dùng `python.exe` trong `.venv` của thư mục `agents\ai-cad-gaumine`):
```json
{
  "mcpServers": {
    "ai-cad-gaumine": {
      "command": "D:\\ai-gaumine\\ai-gaumine-agent-ai-cad-gaumine\\agents\\ai-cad-gaumine\\.venv\\Scripts\\python.exe",
      "args": ["-m", "app.mcp_server"],
      "cwd": "D:\\ai-gaumine\\ai-gaumine-agent-ai-cad-gaumine\\agents\\ai-cad-gaumine"
    }
  }
}
```

