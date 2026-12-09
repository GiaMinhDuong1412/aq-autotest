# MCP đọc ACS cho Antigravity (tự đăng nhập)

`tools/acs_mcp.py` – máy chủ MCP (stdio, chỉ thư viện chuẩn Python) đọc ACS (AQ Support Hub). **Chỉ đọc**, không cần mở app AQ Auto Test.

## Cài (một lần, trên máy chạy Antigravity)

1. Có Python 3 và Microsoft Edge (hoặc Google Chrome). Máy vào được `acs.aqtech.io.vn`.
2. Đăng nhập lần đầu – mở cửa sổ trình duyệt riêng, đăng nhập Microsoft, hỏi **"Duy trì đăng nhập?" chọn Có**:

   ```
   python tools/acs_mcp.py dang-nhap
   ```

3. Đăng ký vào Antigravity (ghi `~/.gemini/antigravity/mcp_config.json`, sao lưu `.bak-aq`):

   ```
   python tools/acs_mcp.py dang-ky
   ```

   Rồi trong Antigravity: Agent › … › MCP Servers › Manage MCP Servers › Refresh. Hoặc tự dán vào "View raw config":

   ```json
   { "mcpServers": { "aq-acs": { "command": "C:\\...\\python.exe", "args": ["C:\\...\\aq-autotest\\tools\\acs_mcp.py"] } } }
   ```

4. Kiểm tra đăng nhập im lặng: `python tools/acs_mcp.py kiem-tra`.

## Tự đăng nhập hoạt động thế nào

- Phiên Microsoft nằm trong hồ sơ trình duyệt riêng `~/.aq-acs/trinh-duyet` (không đụng hồ sơ Edge hằng ngày). Không lưu mật khẩu.
- Phiên ACS (cookie `kb_token`, ~5 giờ) ở `~/.aq-acs/cookies.txt`. Hết hạn (ACS trả 401) → MCP mở Edge **ẩn** bằng hồ sơ đó,
  vào `/auth/microsoft/login`, Microsoft cho qua không hỏi → chép cookie ACS mới (qua DevTools) → gọi lại. Mất ~2–5 giây.
- Microsoft bắt nhập lại (đổi mật khẩu, MFA định kỳ, quá ~90 ngày không dùng) → im lặng không được sau 20 giây → hiện cửa sổ đăng nhập
  (chờ tối đa 3 phút). `AQ_ACS_HIEN=0` = không bao giờ hiện cửa sổ, chỉ báo lỗi.
- Nếu tổ chức tắt "Duy trì đăng nhập", phiên Microsoft mất khi trình duyệt đóng → mỗi lần hết hạn sẽ hiện cửa sổ.

## Công cụ

| Công cụ | Việc |
|---|---|
| `acs_toi` | Tài khoản đang đăng nhập |
| `acs_tim_case` | Tìm case (`POST /cs/query`, điều kiện eq/neq/in trên cột case) – mặc định "Đã xử lý" chưa test đạt |
| `acs_case` | Nội dung case: thông tin, KH, BA, Dev, trả lời KH, trao đổi test, phân tích EduSupport AI, lịch sử |
| `acs_anh` | Ảnh `/cs/att/<mã>` trong case |
| `acs_phan_tich_agent`, `acs_case_tuong_tu` | Phân tích đã lưu của EduSupport AI, case tương tự |
| `acs_get` | GET JSON thô trong phạm vi chỉ đọc (`/auth/me`, `/cs/…`, …) |
| `acs_dang_nhap` | Đăng nhập (thường không cần gọi) |

Biến môi trường: `AQ_ACS_BROWSER` (đường dẫn msedge.exe / chrome.exe), `AQ_ACS_DIR` (thư mục phiên), `AQ_ACS_HIEN=0`.
