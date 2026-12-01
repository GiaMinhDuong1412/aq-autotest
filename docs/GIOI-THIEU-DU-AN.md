# AQ Auto Test: giới thiệu dự án cho người mới tham gia

Tài liệu này dành cho người mới vào code cùng. Đọc xong sẽ biết: lấy mã ở đâu, chạy thế nào, chương trình gồm những phần nào, đã làm được những gì qua từng phiên bản, và quy trình đưa code lên.

AQ Auto Test là công cụ quản lý và **chạy test tự động** cho phần mềm **Edusoft.NET** (bản Windows) và **Netweb** (cổng web) của AQTech. Luồng làm việc chính:

1. Người test lấy case coder đã xử lý từ **ACS** (hệ thống quản lý case).
2. App đọc và phân tích case, soạn plan test.
3. Máy tự thao tác trên Edusoft, chụp ảnh từng bước.
4. Người test duyệt ảnh, kết luận Đạt / Không đạt và ghi kết quả về ACS.

Mô tả kỹ thuật chi tiết hơn nằm ở [`docs/MO-TA-APP.md`](MO-TA-APP.md). Quy tắc làm việc với Claude Code nằm ở [`CLAUDE.md`](../CLAUDE.md).

---

## 1. Link source và cách tải

| Cần gì | Link |
|---|---|
| **Mã nguồn** (repo chính) | https://github.com/GiaMinhDuong1412/aq-autotest |
| Nhánh phát hành | `main`: merge vào là ra phiên bản app mới |
| **Bộ cài app** (repo public, không cần tài khoản) | https://github.com/GiaMinhDuong1412/aq-autotest-releases/releases/latest |
| Danh sách phiên bản kèm ghi chú thay đổi | https://github.com/GiaMinhDuong1412/aq-autotest/releases |
| Pull request đã làm (lịch sử thay đổi chi tiết) | https://github.com/GiaMinhDuong1412/aq-autotest/pulls?q=is%3Apr+is%3Amerged |
| GitHub Actions (kiểm tra, build, phát hành) | https://github.com/GiaMinhDuong1412/aq-autotest/actions |

### 1.1. Chỉ muốn dùng app (không code)

Vào link bộ cài, tải **`AQ-AutoTest-Setup-<phiên bản>.exe`** rồi bấm đúp để cài. Không cần quyền admin, không cần cài Python.

- Bản không cài: `AQ-AutoTest-Portable-<phiên bản>.exe`.
- Đăng nhập lần đầu bằng `admin` / `1234`, sau đó vào menu tài khoản › Hồ sơ để đổi mật khẩu.
- App tự kiểm tra bản mới khi mở và 4 giờ một lần.

### 1.2. Lấy mã nguồn để code

Cách 1: dùng Git (nên dùng).

```bash
git clone https://github.com/GiaMinhDuong1412/aq-autotest.git
```

```bash
cd aq-autotest
```

Cách 2: tải file zip mà không cần Git, tại https://github.com/GiaMinhDuong1412/aq-autotest/archive/refs/heads/main.zip. Bản zip không push ngược lên được, nên chỉ dùng để xem mã.

### 1.3. Cài môi trường phát triển

| Phần mềm | Bắt buộc? | Dùng để |
|---|---|---|
| **Python 3.10+** (nên dùng 3.12) | Có | Chạy `server.py` và các script trong `tools/`. Không cần cài thư viện nào thêm. |
| **Git** | Có | Lấy mã, tạo nhánh, push |
| **Node.js 22** | Khi sửa app desktop / JS | `node --check` trong bước kiểm tra; build Electron (`desktop/`) |
| Windows + một bản **Edusoft test/demo** | Khi sửa bộ test `kit/` | Chạy thử pywinauto trên Edusoft thật. Chỉ dùng bản test, **không** dùng bản production. |
| Obsidian | Không bắt buộc | Mở thư mục `kb/` (knowledge base nghiệp vụ) cho dễ đọc |
| Claude Code | Không bắt buộc | Mở thư mục repo rồi chạy `claude`; Claude tự đọc `CLAUDE.md` và các skill trong `.claude/skills/` |

### 1.4. Chạy thử từ mã nguồn

Console (trang web chạy trên localhost):

```bash
python server.py
```

Trình duyệt tự mở http://localhost:8787. Trên Windows có thể bấm `chay-console.bat`. Thêm `--port 8790` để đổi cổng, `--no-browser` để không mở trình duyệt.

App desktop (Electron):

```bash
cd desktop && npm install && npm start
```

Kiểm tra trước khi đẩy code (cũng là bước CI chạy):

```bash
python tools/kiem_tra.py
```

---

## 2. Gia nhập dự án và quy trình đưa code lên

### 2.1. Xin quyền

Repo đang ở chế độ public: ai cũng xem và clone được, nhưng muốn **push** thì cần chủ repo mời.

1. Người mới gửi tên tài khoản GitHub cho chủ repo.
2. Chủ repo vào **Settings › Collaborators › Add people** (https://github.com/GiaMinhDuong1412/aq-autotest/settings/access), chọn quyền **Write**.
3. Người mới chấp nhận lời mời qua email hoặc https://github.com/notifications.

Không muốn cấp quyền thì người mới có thể **Fork** repo, làm trên bản fork rồi mở Pull Request ngược về.

### 2.2. Quy trình mỗi thay đổi

```
tạo nhánh riêng ─▶ sửa code ─▶ python tools/kiem_tra.py ─▶ commit + push nhánh
      ─▶ mở Pull Request vào main ─▶ CI "Kiểm tra" (build thử app, chạy --smoke)
      ─▶ review ─▶ merge vào main ─▶ CI "Phát hành" tự tạo phiên bản v<năm>.<tháng>.<số>
```

- **Không push thẳng lên `main`.** Merge vào `main` là phát hành cho tất cả người dùng app.
- Thay đổi chỉ ở `*.md`, `data/runs|bugs|runners|assets` thì **không** ra phiên bản mới.
- Tên nhánh gợi ý: `<ten>/<viec>`, ví dụ `minh/kit-cot-khuat`.
- Tiêu đề PR viết tiếng Việt, nói rõ người dùng thấy gì thay đổi. Tiêu đề PR được đưa vào hộp "Có gì mới" trong app (`thay-doi.json`).

### 2.3. Việc riêng theo phần sửa

| Sửa phần nào | Phải làm thêm |
|---|---|
| `kit/*` (bộ test) | Tăng `KIT_VERSION` ở đầu `kit/aqrun.py` (dạng `2026.11.27-02`), chạy `python tools/embed_kit.py` để nhúng lại vào `web/index.html` |
| `web/index.html` | Nếu bản console trên claude.ai cũng cần: gộp sang `web/console-claudeai.html` bằng `git merge-file` (xem `CLAUDE.md`, mục "Đồng bộ sau mỗi thay đổi") |
| `server.py` | Chỉ dùng **thư viện chuẩn Python**; phải qua `py_compile`, vì server công ty tự kéo `main` về chạy |
| `kb/*.md` | Chạy `python tools/kb_kiem_lien_ket.py kb` để kiểm liên kết; nếu cần thì `python kb_graph.py kb --nhung web/index.html` |
| Trang dùng URL | Chỉ dùng đường dẫn **tương đối** (`api/…`, `_blob/…`), không viết `/api/…`, để chạy được dưới IIS ở đường dẫn con |

### 2.4. Quy tắc an toàn (bắt buộc)

- **Không** commit mật khẩu, token, chuỗi kết nối. Mật khẩu Edusoft nằm trong Windows Credential Manager; cấu hình riêng từng máy nằm ở `local/` (đã gitignore).
- Chỉ chạy bộ test trên bản Edusoft **test/demo**. Dữ liệu test mang tiền tố `AUTO…` / `TEST_…` và phải có bước dọn.
- **Không gửi phím Esc** trên màn hình Edusoft.
- Source Edusoft trên TFS: **chỉ đọc** (GET), không chép source vào repo này.
- ACS: các công cụ đọc của Claude chỉ dùng GET. Ghi lên ACS chỉ qua luồng có người test xác nhận trong app.
- Không đưa dữ liệu cá nhân sinh viên, khách hàng vào `kb/` hay `data/`.

---

## 3. Cấu trúc chương trình

### 3.1. Kiến trúc tổng thể

```
┌───────────────────────── App AQ Auto Test (Electron, Windows) ─────────────────────────┐
│  Cửa sổ app (Chromium) ──HTTP──▶ server.py (Python nhúng 3.12, chỉ nghe 127.0.0.1)      │
│  web/index.html (HTML+JS)         ├─ api/…        dữ liệu JSON (%APPDATA%\AQ Auto Test)  │
│                                    ├─ api/kit/…    điều khiển bộ test trên máy           │
│  acs.js ── phiên đăng nhập ACS ──▶ ├─ api/mcp      mcp_server.py (cho Claude Desktop)    │
│  tfs.js ── mở PR TFS để merge     └─ api/kb/…     KB nghiệp vụ (vault Obsidian kb/)     │
│  updater.js ── tự cập nhật từ repo public aq-autotest-releases                           │
└──────────────────────────────────────────────────────────────────────────────────────────┘
          │ file lệnh aq-autotest-update-run*.json             ▲ kết quả + ảnh (AQ-ket-qua-*.zip)
          ▼                                                    │
┌────────── Bộ test trên máy chạy test (Python riêng, quyền admin) ──────────┐
│  aq-agent.py (chạy nền, Task Scheduler) ─▶ aqrun.py (pywinauto / UIA)       │
│                                          ─▶ Edusoft.NET.exe (bản test/demo)  │
└─────────────────────────────────────────────────────────────────────────────┘
```

Cùng một trang `web/index.html` chạy được ở 4 nơi:

| Nơi chạy | Cách chạy | Ghi chú |
|---|---|---|
| App desktop | Electron chạy `server.py` bằng Python nhúng | Bắt đăng nhập, có điều khiển bộ test |
| localhost | `python server.py` | Dành cho dev |
| Server công ty | `aq-console-server.py` / `server-iis/` | Tự kéo `main` mỗi 2 phút; tắt `api/kit` |
| claude.ai artifact | `web/console-claudeai.html` | Dữ liệu ở DB artifact |

`web/claude-shim.js` làm lớp dữ liệu chung (API kiểu Firestore), nên trang không cần biết mình đang chạy ở đâu.

### 3.2. Cây thư mục

```
aq-autotest/
├── server.py               (~1.300 dòng) Server HTTP, chỉ thư viện chuẩn: API dữ liệu, ảnh /_blob, /api/kit, đăng nhập, MCP
├── aq-console-server.py    (~400)  Bản server một file: tự tải repo, tự cập nhật, quay lại bản cũ nếu lỗi
├── mcp_server.py           (~1.450) Công cụ MCP cho Claude Desktop: kb_*, acs_* (chỉ đọc), retest_*, case_*
├── aq_mcp.py               Cầu stdio cho Claude Desktop → POST api/mcp
├── kb_graph.py             (~360)  Dựng bản đồ KB (phân hệ, dữ liệu, menu, trang web) từ ghi chú Obsidian
├── app_update.py           Cập nhật bản launcher cũ
├── chay-console.bat, dong-bo.bat
│
├── web/
│   ├── index.html          (~12.800 dòng) TOÀN BỘ giao diện: HTML + CSS + JS thuần, không framework
│   │                       Các khối JS chính: SC (kịch bản), RT (Test case ACS), MH (Màn hình Edusoft),
│   │                       phân công release, máy chạy thử, KB. Có nhúng bản kit/* (<script id="kit-…">)
│   ├── claude-shim.js      Lớp dữ liệu (db/user/assets/downloads/mcp) thay window.claude của claude.ai
│   ├── console-claudeai.html  Biến thể cho artifact claude.ai (có cầu nối Claude app)
│   └── edusoft-catalog.json   Danh mục màn hình Edusoft: menu → lưới → cột / ô / nút / ràng buộc
│
├── kit/                    BỘ TEST (cài trên máy Windows có Edusoft)
│   ├── aqrun.py            (~5.250 dòng) Chạy kịch bản: mở Edusoft, đăng nhập, menu, gõ, bấm, đọc lưới, chụp ảnh,
│   │                       popup Đạt/Lỗi, gói kết quả .zip. KIT_VERSION ở đầu file
│   ├── aq-agent.py         Chạy nền quyền admin, nhận file lệnh, xếp hàng các lượt chạy
│   ├── cai-dat.bat         Cài Python + thư viện + Agent, tự chẩn đoán (--chan-doan)
│   ├── chay-test.bat, quen-mat-khau.bat, HUONG-DAN.txt
│
├── desktop/                APP ELECTRON
│   ├── package.json        electron 38, electron-builder 26, electron-updater 6
│   └── src/
│       ├── main.js         Cửa sổ app, chạy server.py, màn hình chờ, logo, thoát
│       ├── preload.js      window.aqDesktop (cầu nối trang ↔ app)
│       ├── updater.js      Tự cập nhật từ aq-autotest-releases
│       ├── acs.js          Mở ACS trong cửa sổ riêng, gọi API bằng phiên người dùng, tải ảnh case
│       ├── tfs.js          Mở PR TFS để người test tự Complete, tự chụp ảnh merge
│       └── mcp-relay.js    Cầu nối cho MCP đọc ACS (chỉ đọc)
│
├── tools/                  SCRIPT HỖ TRỢ
│   ├── kiem_tra.py         Kiểm tra trước khi merge (cú pháp Py/JS, kit đã nhúng, catalog, liên kết KB)
│   ├── embed_kit.py        Nhúng kit/* vào web/index.html
│   ├── dong_goi_app.py     Chuẩn bị desktop/res (mã + Python nhúng + dữ liệu mẫu) để build
│   ├── dong_goi_iis.py     Gói cài dưới IIS
│   ├── lap_danh_muc.py     Sinh danh mục màn hình Edusoft từ dữ liệu hệ thống AQ
│   ├── gan_form_tay.py, gan_bat_buoc.py   Bổ sung ô lọc / nút / ô bắt buộc / độ dài vào catalog
│   ├── trich_source.py, doc_aqdata.py, xem_goi.py   Trích thông tin từ source / CSDL / gói cài (đã che bí mật)
│   ├── kb_lien_ket.py, kb_logic_data.py, kb_phan_he_data.py, kb_kiem_lien_ket.py   Dựng / kiểm KB
│   └── acs_cloud.py        Claude trên cloud đọc ACS (chỉ GET)
│
├── data/                   DỮ LIỆU DÙNG CHUNG (mỗi bản ghi = data/<collection>/<id>.json)
│   ├── scenarios/ (221)    Kịch bản test (bước, lệnh auto, biến)
│   ├── testPlans/, releases/, releaseItems/, members/, runners/, runs/, bugs/
│
├── kb/                     KNOWLEDGE BASE nghiệp vụ (vault Obsidian, ~265 ghi chú)
│   ├── 00 *.md             Bản đồ phân hệ, logic "muốn có X phải có Y", cách phân tích case, quy trình xuyên phân hệ,
│   │                       liên kết Netweb ↔ Edusoft, mô hình trường
│   ├── Phan-he/  Du-lieu/  Menu/  Web/  Quy-trinh/  Tai-lieu/
│   ├── Cach-test/  Luong-test/  Dang-case/  Case-truong/  Truong/  San-pham/  Repo-coder/
│   └── _bases/  _templates/  *.canvas
│
├── .claude/skills/         Kiến thức cho Claude Code
│   ├── tailieu-edusoft/    Tài liệu Edusoft, nghiệp vụ từng phân hệ, lưu đồ, cách dựng kịch bản
│   ├── giaodien-edusoft/   Sổ tay nhận diện giao diện Edusoft (ô, nút, lưới, popup), danh mục màn hình
│   └── ghi-ket-qua-acs/    Quy trình điền kết quả test vào ACS
│
├── server-iis/             Gói cài console dưới IIS
├── docs/                   Tài liệu: MO-TA-APP.md, DE-XUAT-QUY-TRINH-TEST-CASE-ACS.md, file này
├── .github/workflows/      kiem-tra.yml (mỗi nhánh / PR), release.yml (merge main → phát hành)
└── local/                  (gitignore) cấu hình + bí mật riêng từng máy
```

### 3.3. Các trang của console

| Trang (menu) | Khối JS | Làm gì |
|---|---|---|
| Tổng quan | | Thẻ "Bắt đầu", số liệu nhanh, tìm nhanh Ctrl K |
| Kịch bản | `SC` | Danh sách kịch bản, bước, lệnh `auto`, chạy bằng máy hoặc tay |
| Phân công release | | Phân công test menu theo phiên bản, theo dõi lỗi |
| Máy chạy thử | | Khai báo đường dẫn Edusoft test, cài bộ test tự động, chạy, nhập kết quả |
| **Test case ACS** | `RT` | Lấy case từ ACS → phân tích → soạn bảng kiểm tra → chạy → kết luận → ghi về ACS (luồng 7 chặng) |
| Màn hình Edusoft | `MH` | Tra menu → lưới → cột / ô / nút; kiểm lệnh `auto` |
| Thiết lập ACS | | Query, cách ghi kết quả, kết nối Claude Desktop, chọn vault KB |

### 3.4. Lệnh của bộ test (`auto` trong kịch bản)

Danh sách đầy đủ ở docstring `Run.do_actions` trong `kit/aqrun.py`. Các nhóm chính:

| Nhóm | Lệnh |
|---|---|
| Điều hướng | `menu:`, `menu_time:`, `close:` |
| Nhập liệu | `type:`, `select:`, `choose:`, `date:`, `cell:`, `cellbtn:`, `fieldbtn:` |
| Bấm | `click:`, `save:`, `time_click:` |
| Dòng trên lưới | `find_row:`, `delete_row:`, `unique:`, `pick:`, `absent:` |
| Kiểm tra | `expect:`, `expect_dialog:`, `time_check:` |
| Đọc / so dữ liệu theo hồ sơ | `row:`, `row_base:`, `row_check:` (tự cuộn ngang tới cột khuất, đọc khung chi tiết bên phải) |
| Người làm | `tay:` (popup Đạt/Lỗi giữa bước) |
| Khác | `shot:`, `dump:`, `wait:`, `key:` (không dùng Esc) |

---

## 4. Cách đánh số phiên bản

Dự án có hai loại số phiên bản.

| Loại | Dạng | Ví dụ | Tăng khi |
|---|---|---|---|
| **App** (Release GitHub) | `v<năm>.<tháng>.<số lần chạy workflow>` | `v2026.11.67` | Mỗi lần merge vào `main` (trừ thay đổi chỉ ở tài liệu / dữ liệu chạy) |
| **Bộ test** (`KIT_VERSION`) | `<năm>.<tháng>.<ngày>-<số thứ tự trong ngày>` | `2026.11.27-02` | Mỗi lần sửa `kit/` |

Ba bản đầu dùng dạng `v2026.11.04-1..3`. Từ `v2026.11.4` trở đi đánh theo số lần chạy workflow; không có bản `.14`.

Ghi chú thay đổi của từng bản nằm ở trang Releases. App hiện tên các PR trong hộp "Có gì mới".

---

## 5. Lịch sử phiên bản

Tính tới 27/11/2026, dự án có **97 Pull Request**, **66 bản phát hành**, khoảng 260 commit, và bộ test ở bản `2026.11.27-02`.

Trong bảng dưới, cột Phiên bản chứa số PR. Muốn xem PR nào thì mở `https://github.com/GiaMinhDuong1412/aq-autotest/pull/<số>`.

### Tổng quan các giai đoạn lớn

| Giai đoạn | Thời gian | Phiên bản | Bước tiến lớn |
|---|---|---|---|
| **0. Console + bộ test** | 29–30/10 | PR 1–13 (chưa có release) | Console localhost, bộ test pywinauto chạy kịch bản thật, bản server, IIS |
| **1. Bộ test chạy được nghiệp vụ** | 02–03/11 | PR 14–28, kit `2026.11.03-1…11` | QLSV-001 chạy thật thêm–sửa–xóa, nhận hộp thoại AQ, thanh trạng thái |
| **2. App AQ Auto Test ra đời** | 04/11 | `v2026.11.04-1` → `v2026.11.7` | App Electron, bộ cài, tự cập nhật, đăng nhập, danh mục màn hình Edusoft, giao diện mới |
| **3. Desktop ẩn, Agent** | 05–09/11 | `v2026.11.8` → `.13` | Thử chạy trên desktop ẩn, Agent ổn định, theme |
| **4. Cài tự động + nghiệp vụ từ source** | 15–17/11 | `v2026.11.15` → `.22` | Cài bộ test một nút, ràng buộc từ source / CSDL, 218 kịch bản release |
| **5. Test sau sửa lỗi (ACS)** | 17–19/11 | `v2026.11.23` → `.29` | Module mới: case ACS → máy test → duyệt ảnh → ghi ACS |
| **6. Knowledge base + Claude** | 19–20/11 | `v2026.11.30` → `.42` | KB Obsidian, MCP Claude Desktop, phân tích case theo nghiệp vụ, đọc ảnh |
| **7. Plan test + chạy từ plan** | 20–23/11 | `v2026.11.43` → `.50` | Plan 4 phần, nút Chạy test từ plan, đo case chậm tự động |
| **8. Ghi ACS thật + giao diện AQTech** | 25/11 | `v2026.11.51` → `.58` | Ghi kết quả đúng API ACS, Merge Mức 1, logo / giao diện AQTech, KB Netweb |
| **9. Kiểm dữ liệu + luồng 7 chặng** | 25–27/11 | `v2026.11.59` → `.67` | Plan = bước thao tác, ma trận dòng test, máy tự đọc / so dữ liệu, luồng kiểm tra 7 chặng |

### Chi tiết từng giai đoạn

#### Giai đoạn 0: Console + bộ test (29–30/10, PR 1–13)

| Phiên bản | Nội dung |
|---|---|
| Commit đầu (29/10) | Console chạy localhost (`server.py`, shim), bộ test `2026.10.30-1`, dữ liệu chuyển từ console claude.ai |
| 30/10 | Phân công release (tách Edusoft / Netweb), bản server tự cập nhật từ GitHub (`aq-console-server.py`), gói cài IIS |
| PR 1–2 | Chạy test không cần cầu nối (file lệnh + nhập kết quả); chạy bằng máy cho mọi kịch bản (bán tự động) |
| PR 3–8 | Mở menu có dấu "/", hộp Đạt/Lỗi nổi cho bước tay, popup tiến trình, sửa treo "Đang gửi lệnh…", mỗi lần bấm là một lượt chạy |
| PR 9–13 | Chuẩn hoá QLSV-001; skill `giaodien-edusoft`; tìm dòng bằng ô tìm kiếm của cột (bỏ Ctrl+F / Esc) |

#### Giai đoạn 1: Bộ test chạy được nghiệp vụ (02–03/11, PR 14–28)

| Phiên bản | Nội dung |
|---|---|
| PR 14–16 (kit `2026.11.02-2`, `03-1`) | Tìm ô theo tên control (`#SoQDSV`), nhận hộp thoại AQ, chọn dòng ô tra cứu, nhập ô lưới, nút theo vùng |
| PR 17–22 (kit `03-2…7`) | Tắt màn hình bằng X, nút "…" của ô lưới, xóa qua form xác nhận, đọc thanh trạng thái sau Lưu / Xóa |
| PR 23–26 (kit `03-8…11`) | Popup viền màu, khung lỗi rộng, xóa phải tick chắc chắn, quét giao diện nhanh |
| PR 27–28 | Trang đăng nhập mới, 5 theme màu; quy tắc chỉ đọc source TFS |

#### Giai đoạn 2: App AQ Auto Test ra đời (04/11)

| Phiên bản | Nội dung |
|---|---|
| `v2026.11.04-1` (PR 29) | App bản đầu: launcher + Python nhúng, phát hành tự động khi merge `main`; trang **Màn hình Edusoft** (danh mục từ dữ liệu hệ thống AQ, 297 menu nối chắc), kiểm lệnh `auto`; công cụ `trich_source`, `doc_aqdata`, `xem_goi` |
| `v2026.11.04-2` (PR 30) | Bộ cài `AQ-AutoTest-Setup-<ver>.exe`, build trên Windows runner |
| `v2026.11.04-3` (PR 31) | App mở trong cửa sổ riêng |
| `v2026.11.4` (PR 32) | **Chuyển sang Electron**: tên / icon riêng, cập nhật từ repo public không cần token, đăng nhập tài khoản |
| `v2026.11.5` (PR 33) | Giao diện mới: Tổng quan, tìm nhanh Ctrl K, thanh bên xanh đậm, font Be Vietnam Pro |
| `v2026.11.6` | Bản build lại (không có ghi chú thay đổi) |
| `v2026.11.7` (PR 34) | Nhập / Xuất dữ liệu (.zip) để chuyển dữ liệu claude.ai sang app |

#### Giai đoạn 3: Desktop ẩn, Agent (05–09/11)

| Phiên bản | Nội dung |
|---|---|
| `v2026.11.8` → `.10` (PR 35–37) | Thử chạy Edusoft trên desktop ẩn, cửa sổ xem trực tiếp ở màn hình phụ, nút "Thử desktop ẩn" |
| `v2026.11.11` (PR 38) | Agent: cửa sổ test cũ không chặn lệnh mới; console hiện nhật ký Agent |
| `v2026.11.12` → `.13` (PR 39–40) | Thanh bên đổi màu theo theme; phân công release gọn hơn |

#### Giai đoạn 4: Cài tự động + nghiệp vụ từ source (15–17/11)

| Phiên bản | Nội dung |
|---|---|
| `v2026.11.15` (PR 41–42) | **Cài bộ test tự động** (một nút, tự xin admin), màn hình chờ, popup cập nhật / Có gì mới, hướng dẫn người mới; catalog ghép phần vẽ tay của form |
| `v2026.11.16` → `.17` (PR 43–44) | Sửa cửa sổ test tắt liền; mỗi người một đường dẫn Edusoft |
| `v2026.11.18` → `.19` (PR 45–46) | Trích ràng buộc nghiệp vụ từ source; ô bắt buộc và độ dài tối đa từ CSDL |
| `v2026.11.20` → `.21` (PR 47–49) | 14 lưu đồ nghiệp vụ vào skill; QLSV-001 dọn dữ liệu theo nghiệp vụ |
| `v2026.11.22` (PR 50) | **Soạn 218 kịch bản** theo sheet release Menu_NEW |

#### Giai đoạn 5: Test sau sửa lỗi / Test case ACS (17–19/11)

| Phiên bản | Nội dung |
|---|---|
| `v2026.11.23` (PR 51) | **Module mới**: lấy case ACS theo Query → giao máy test → duyệt ảnh → ghi về ACS |
| `v2026.11.24` → `.26` (PR 52–54) | Đúng "Query của tôi", tối đa 5 Query; khung chi tiết case; nội dung case dễ đọc (bỏ chào / chữ ký / thư trích) |
| `v2026.11.27` → `.28` (PR 55–56) | Ẩn cửa sổ đen, chạy xong tự đóng; tick ô chọn dòng trước khi Xóa |
| `v2026.11.29` (PR 57) | Luồng 4 bước: hiểu yêu cầu KH → plan test → test checklist + ảnh → kết luận |

#### Giai đoạn 6: Knowledge base + Claude (19–20/11)

| Phiên bản | Nội dung |
|---|---|
| `v2026.11.30` → `.31` (PR 58–61) | **KB dạng vault Obsidian** (`kb/`): phân hệ, dữ liệu (tạo ở / dùng ở), trường, cách test |
| `v2026.11.32` (PR 62) | Logic "muốn có X phải có Y", menu ↔ dữ liệu; trang test đọc case bằng sơ đồ liên kết |
| `v2026.11.33` (PR 63) | **MCP cho Claude Desktop**: đọc KB / ACS (chỉ đọc), ghi plan nháp vào app |
| `v2026.11.34` → `.35` (PR 64–65) | Phân tích case đúng nghiệp vụ: trường → phân hệ → KH → BA → Dev; mã trường 4 ký tự / phân cấp |
| `v2026.11.36` (PR 66) | Claude đọc được ảnh trong case ACS và trong KB |
| `v2026.11.37` → `.38` (PR 67–68) | Menu đổi tên "Test case ACS"; phiếu case đủ trường như ACS + kiểm tra đủ thông tin |
| `v2026.11.39` → `.40` (PR 69–70) | Plan theo luồng nghiệp vụ, xin tài khoản test; plan dạng dòng thời gian 4 nhóm |
| `v2026.11.41` → `.42` (PR 71–72) | KB tương quan: tài liệu nguồn, 12 quy trình xuyên phân hệ, mô hình trường; KB ghi được trong app |

#### Giai đoạn 7: Plan test + chạy từ plan (20–23/11)

| Phiên bản | Nội dung |
|---|---|
| `v2026.11.43` (PR 73) | Phiếu case gọn, "Đọc xong → cần kiểm gì", **Plan test 4 phần** (môi trường / tài khoản / thao tác / đầu ra) |
| `v2026.11.44` (PR 74) | **Nút Chạy test ngay từ plan**: kịch bản tạm `ACS-<case>` |
| `v2026.11.45` → `.46` (PR 75–76) | Nhận đúng Agent quyền admin, tự bật lại Agent, nút ⚡ Chạy ngay; luôn dùng Edusoft ghi trong plan |
| `v2026.11.47` → `.50` (PR 77–80) | **Case chậm**: Ctrl+Shift+T đọc "Thời gian mở form", đo như người dùng thao tác, tự so ≤ 10 giây, ảnh tự gắn vào plan |

#### Giai đoạn 8: Ghi ACS thật + giao diện AQTech (25/11)

| Phiên bản | Nội dung |
|---|---|
| `v2026.11.51` (PR 81) | Bộ test chờ Edusoft tự cập nhật rồi mới đăng nhập; thêm `docs/MO-TA-APP.md` |
| `v2026.11.52` (PR 82) | **Giao diện AQTech mặc định** + logo AQ tự vẽ; KB Netweb (19 trang web, liên kết Netweb ↔ Edusoft, cache) |
| `v2026.11.53` → `.54` (PR 83–84) | Ghi kết quả vào ACS theo quy trình người dùng; KB import Excel; Claude cloud đọc ACS (chỉ đọc) |
| `v2026.11.55` → `.57` (PR 85–87) | Ghi ACS **đúng API thật** (comments, attachments, PATCH case), sửa lỗi 422; xoá ảnh dư |
| `v2026.11.58` (PR 88) | **Merge Mức 1**: mở PR TFS trong app, người test tự Complete, app tự chụp và gửi ảnh vào ACS |

#### Giai đoạn 9: Kiểm dữ liệu + luồng 7 chặng (25–27/11)

| Phiên bản | Nội dung |
|---|---|
| `v2026.11.59` → `.60` (PR 89–90) | **Plan = bước thao tác** (soạn từ Chi tiết xử lý, Trả lời KH, lần test trước, KB Cach-test); sửa plan khi Chờ kết luận |
| `v2026.11.61` (PR 91) | **Bộ test tự kiểm dữ liệu theo hồ sơ**: `row:` / `row_base:` / `row_check:` / `tay:` |
| `v2026.11.62` (PR 92) | **Ma trận dòng test**: hồ sơ từng dòng, kiểm điều kiện trước, so giá trị cụ thể sau |
| `v2026.11.63` (PR 93) | Sửa soạn lại plan; đề xuất quy trình mới (`docs/DE-XUAT-QUY-TRINH-TEST-CASE-ACS.md`) |
| `v2026.11.64` (PR 94) | **Luồng kiểm tra 7 chặng**: Chụp case → Định tuyến → Soạn bảng → Chấm → Duyệt → Chạy → Kết luận; ô "Cần bạn"; đọc Phân tích case của EduSupport AI (chỉ GET) |
| `v2026.11.65` (PR 95) | Nhãn **Máy / Máy + bạn / Bạn** cho từng bước |
| `v2026.11.66` (PR 96) | Bộ test tự cuộn ngang lưới tìm cột đang khuất (kit `2026.11.27-01`) |
| `v2026.11.67` (PR 97) | Đọc cột khuất của dòng + khung chi tiết bên phải (kit `2026.11.27-02`) |

---

## 6. Việc đang mở (có thể nhận làm)

| Việc | Ghi chú |
|---|---|
| Chạy thật kit `2026.11.27-02` trên case #64781 | Mới kiểm bằng giả lập, chưa chạy trên Edusoft thật |
| Lệnh import Excel cho bộ test (`xlsx:` / `import:`) | Đề xuất trong `kb/Cach-test/Test - Import va cap nhat theo file Excel.md` |
| Kết nối EduSupport AI để phân tích case khó | Hiện chỉ đọc phân tích đã lưu; gọi agent mới (tốn phí) chờ quyết định |
| Công cụ `aq_chay` (code mode) cho MCP | Gộp nhiều lần gọi thành một để tiết kiệm token; đang chờ quyết định |
| 4 câu hỏi trong `docs/DE-XUAT-QUY-TRINH-TEST-CASE-ACS.md` | Chờ chốt quy trình |
| Chạy trên desktop ẩn | Đang ở mức thử nghiệm |

Nên bắt đầu từ đâu:

1. Đọc `CLAUDE.md`, rồi `docs/MO-TA-APP.md`.
2. Chạy `python server.py`, bấm qua các trang.
3. Mở kịch bản mẫu QLSV-001 để hiểu lệnh `auto`.
4. Đọc khối `RT` trong `web/index.html` (tìm `/* ---------- giao diện bàn làm việc ---------- */`) để hiểu trang Test case ACS.
