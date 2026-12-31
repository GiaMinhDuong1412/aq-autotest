# AQ Autotest – hướng dẫn cho Claude Code

Console quản lý kịch bản test Edusoft.NET / Netweb của AQTech, chạy trên **localhost**, kèm **bộ test** (Python + pywinauto)
chạy kịch bản thật trên Edusoft ở máy Windows. Người dùng nói tiếng Việt – trả lời tiếng Việt, ngắn gọn.

## Cấu trúc
- `server.py` – server Python **chỉ thư viện chuẩn** (không thêm dependency). Phục vụ `web/index.html`, API dữ liệu,
  ảnh (`/_blob/<id>`) và thao tác thư mục bộ test (`/api/kit/<tool>`: status, send, list_results, read_result,
  read_file, set_kit_dir, install). Chỉ nghe `127.0.0.1`; POST/PUT/PATCH/DELETE phải có header `X-AQ: 1`.
- `web/index.html` – trang console (một file, cũng là bản artifact trên claude.ai). Mã JS nằm trong `<script>` cuối file.
  Các khối `<script type="text/plain" id="kit-…">` là bản nhúng của `kit/*`; server tự nhúng lại khi phục vụ,
  trước khi commit chạy `python tools/embed_kit.py` để file luôn khớp.
- `web/claude-shim.js` – thay `window.claude` của claude.ai: db (Firestore-like: collection/doc/get/set/update/delete/add/
  orderBy/where/limit/onSnapshot), user, assets, downloads, permissions, mcp (`host:aq-autotest` → `/api/kit`).
  Biến `window.AQ_LOCAL` có nghĩa đang chạy localhost.
- `kit/` – bộ test cài trên máy chạy test: `aqrun.py` (chạy kịch bản, `KIT_VERSION` ở đầu file – **tăng mỗi lần sửa kit**),
  `aq-agent.py` (chạy nền quyền admin, nhận file lệnh `aq-autotest-update-run*.json` trong thư mục bộ test / Tải về:
  chuyển ngay vào `lenh-da-xu-ly/` với tên kèm thời gian, xử lý lần lượt – đang chạy thì xếp hàng; không đổi sang tên cố định),
  `cai-dat.bat` (tự xin quyền admin nhưng giữ APPDATA/LOCALAPPDATA/USERPROFILE gốc qua `AQ_USER_*`; chép bộ test vào thư mục cài
  cố định – `thu-muc-cai.txt` từ ô "Thư mục cài bộ test" trên console, trống = `%USERPROFILE%\AQ-Autotest`; cuối chạy
  `aqrun.py --chan-doan` in bảng kiểm tra + `chan-doan.txt`, bản claude.ai hỏi rồi tự khởi động lại Claude app),
  `chay-test.bat`, `quen-mat-khau.bat`, `HUONG-DAN.txt`. Cửa sổ đen của lượt test: Agent mở ẨN (STARTUPINFO), `aqrun.con_show` chỉ hiện
  khi cần nhập (mật khẩu, thiếu popup) hoặc lỗi script; chạy xong không lỗi script thì tự đóng (không chờ Enter). Chạy xong `aqrun.py` gói các lượt vừa chạy thành `AQ-ket-qua-<giờ>.zip`
  trong Tải về – cách chạy không cần cầu nối: console tải file lệnh → Agent/`chay-test.bat` chạy → "Nhập kết quả…" chọn file .zip.
  **Chạy ẩn – không chiếm chuột (25/12)**: `nen_ngoai` (tiến trình ngoài, màn hình người dùng: popup + khung xem `KhungXem`) tạo desktop riêng (CreateDesktop), mở `aqrun.py --nen-trong` trên đó; class `Nen` thay hàm nhập liệu của pywinauto
  bằng thông điệp cửa sổ (PostMessage / SendMessage, SetKeyboardState), chụp bằng PrintWindow. Hai tiến trình nói chuyện qua cổng 127.0.0.1 có khoá ngẫu nhiên (mật khẩu chỉ đi qua đây). Bước `tay:` = người test bấm / gõ ngay trong khung xem. Khung xem giữ tỉ lệ hình Edusoft theo cỡ người dùng kéo (`co_khung`), nhớ ở `<bộ test>/khung-xem.json`.
  `chay_an()`: chỉ chạy ẩn khi máy đã đạt bài kiểm tra (`chay-test.bat --thu-desktop-an` → `kiem_an` → `kiem-an.json`, `status.kiemAn`) và không tắt trên console (`chayNen:false`); video, kịch bản có lệnh `web…` thì không. Chạy thường vẫn giữ nguyên.
  Thử trên Windows: CI `chay-an-windows` (`tools/thu_chay_an/`, Edusoft giả + đo chuột / cửa sổ / phím của người dùng). **Quay video hướng dẫn (HDSD)** (config `video`: enabled/module/dir/voice – console: Máy chạy thử › Thêm › "Quay video hướng dẫn"):
  `Recorder` quay màn hình chứa Edusoft bằng ffmpeg gdigrab (chưa có thì `ffmpeg_exe` cài winget Gyan.FFmpeg), demo chậm hơn, `glide_to` đưa chuột tới phần tử,
  popup bộ test `exclude_from_capture` (WDA_EXCLUDEFROMCAPTURE), mỗi bước `vid_mark` → `phu-de.srt` ghép cứng (+ giọng edge-tts nếu `voice`) →
  `Tải về\AQ-Video-HDSD\<MODULE>\<MODULE>_<STT>_<tên menu>.mp4` (result `videoFile`); `chay-test.bat --chi-quay` = chỉ quay (phần web tự thao tác).
  **Trang Video HDSD** (`page-video`, khối JS `VH`, collection `videoScripts/<mã video>`): nhập file kịch bản video `.xlsx` (sheet "Danh sach video" + mỗi phần
  một sheet, cột Thao tác = từ khoá MO_MENU/BAM/NHAP/CHON/TICK/KEO_THA/IMPORT/CHI_VAO/DANG_NHAP_WEB/CHO/SLIDE, Lời thoại = TTS, Chú thích = phụ đề, Ghi chú khi quay)
  hoặc `.json` cùng nội dung (`phan[].videos[].steps[]`) – nhập lại giữ trạng thái / link upload, video đã sửa bước trên console (`stepsEdited`) giữ bước cũ.
  `vhCmd` đổi bước → lệnh kit: MO_MENU→`menu:`, BAM→`click: Nút @ vùng` / `save: Lưu`, NHAP→`type:`, CHON→`choose:`, CHI_VAO→`point:`, SLIDE→`slide: tiêu đề | nội dung`,
  DANG_NHAP_WEB→`rec_pause` + `tay:` + `rec_resume` (không quay mật khẩu); bước NetWEB, dữ liệu "(…)"/"Cần xác nhận", trình soạn thảo, Xóa, nút đổi dữ liệu khi tắt
  "Bộ test tự bấm Lưu" (mặc định bật chỉ khi video nhập dữ liệu TEST_ và không có "Không đổi giá trị") → `tay:`; SLIDE "Ghi chú quay" không lời thoại = ghi chú cho người quay
  (không vào video). Quay → kịch bản tạm `VID-<MÃ>` (`kind:'video'`, `video:{module,name}`, `caps`/`voice`/`secs`, `noEdusoft` khi không bước nào trên Edusoft – kit không
  mở Edusoft, quay màn hình dưới con trỏ) qua `kitRunReq(codes,{files,cfg})`; kit tạo trước giọng đọc (`speak_all`, đo độ dài) để bước giữ đủ lâu, `Recorder.pause/resume`
  (nhiều đoạn → concat). Kết quả về `importRun` → `vhAfterRun` (status `da-quay`, `videoFile`), không ghi lỗi vào menu Lỗi. Trạng thái: chua / da-quay / da-upload (link upload).
  **Nút Dừng test (28/12)** trên popup và khung xem (`Caption.nut_dung`, bấm hai lần): cờ `DUNG` → `xem_dung()` ném `DungTest` (BaseException, không bị `except Exception` nuốt) trước mỗi lệnh và trong các vòng chờ dài; bước còn lại = Bỏ qua,
  kịch bản sau không chạy, luồng dọn dữ liệu cũng không chạy. Vòng chờ mới viết phải gọi `xem_dung()`; chạy ẩn báo qua cổng `hinh` (`{"k":"dung"}`), Antigravity nhận `dung` thì `LuotLai.huy`.
  **Người dùng mở Edusoft khác trong lúc test (28/12)**: Edusoft không giới hạn số cửa sổ, máy chủ không đá phiên cũ; bộ test nhận tiến trình theo **đường dẫn exe + pid** (`cung_ban`, `Edusoft.cua_nguoi`), không theo tên.
  Không bám / đóng Edusoft người dùng mở; hộp "EduSoft đang mở, đóng tự động?" (chỉ khi cùng file exe và có bản cập nhật) → không trả lời, dừng và báo (`hoi_dong`).
  Mã trong kit dùng `pkb.send_keys` / `mouse.click` / `click_input` như thường (`Nen.gan` đã thay); **không** gọi thẳng SendInput / SetCursorPos / SetForegroundWindow.
- `data/` – dữ liệu dùng chung, đồng bộ qua git: `scenarios/`, `runs/`, `bugs/`, `runners/`, `releases/`, `releaseItems/`,
  `testPlans/`, `settings/`, `members/` (Danh mục user: tên gọi = tên ở cột Phân công, `modules` = phân hệ phụ trách dạng
  `edusoft:QLSV`, menu mới đưa vào phân công tự giao cho người phụ trách), `assets/` (ảnh). Mỗi bản ghi = `data/<collection>/<doc_id>.json`.
- `local/` – riêng từng máy, **gitignore**: `config.json` (`port`, `kitDir`, `userId`, `userName`), `users/<id>/secrets.json`.
- `aq-console-server.py` – bản server một file: tải zip repo (nhánh `branch`, token chỉ-đọc) về `aq-console/app`, chạy
  `server.py --public` (bắt đăng nhập, tài khoản ở `<local>/auth.json`, trang `/login`, `/quan-tri`; tắt `/api/kit`),
  2 phút kiểm tra commit mới → tự thay, lỗi thì quay lại bản cũ. Code đẩy lên `main` là server tự cập nhật – **giữ `server.py`
  chạy được bằng thư viện chuẩn và qua `py_compile`**. Dữ liệu server ở `aq-console/du-lieu`, không nằm trong git.
  Dưới IIS: `server-iis/` (CAI-DAT.cmd), `--iis` lấy cổng `ASPNETCORE_PORT`, đường dẫn con `ASPNETCORE_APPL_PATH` → `server.py --base`;
  vì vậy trang/shim chỉ dùng URL **tương đối** (`api/…`, `_blob/…`, `login`), không dùng `/api/…`.
- **App AQ Auto Test** (máy cá nhân, `desktop/`, Electron – làm theo mẫu repo `aq-case-widget`): `src/main.js` chạy `server.py`
  bằng Python nhúng (`resources/python`, mã ở `resources/app` do `tools/dong_goi_app.py` chuẩn bị vào `desktop/res/`), dữ liệu ở
  `%APPDATA%\AQ Auto Test\{du-lieu,rieng}`, cửa sổ riêng (đóng = thoát), file tải về vào Downloads; `--smoke` để CI chạy thử.
  App bắt **đăng nhập** (`MODE["auth"]`, tài khoản ở `rieng/auth.json`, mặc định `admin`/`1234`, trang `/quan-tri`), trang nhận
  `window.AQ_AUTH`; vẫn là máy chạy test (có `/api/kit`, khác `--public`). Cập nhật: `src/updater.js` (electron-updater) đọc
  repo **public** `aq-autotest-releases` – không token; trang nhận trạng thái qua `window.aqDesktop` và hiện hộp "Có phiên bản mới".
  **Merge vào `main` = phát hành**: `.github/workflows/release.yml` (Windows) kiểm tra, build Setup/Portable, chạy `--smoke`, tạo
  Release `v<năm>.<tháng>.<run>` ở repo này + repo public (secret `RELEASES_TOKEN`); nhánh khác/PR chạy `kiem-tra.yml` (build thử).
  Trước khi merge chạy `python tools/kiem_tra.py`.
  Dữ liệu console claude.ai (DB artifact + ảnh) **không** tự sang app: chuyển bằng gói `.zip` (`<collection>/<id>.json` + `assets/<id>.<đuôi>`)
  → menu tài khoản **Nhập dữ liệu (.zip)…** (`POST api/data/import`, gộp theo `updatedAt`, chỉ quản trị); **Xuất dữ liệu (.zip)** = `GET api/data/export`.
  App chỉ chép sẵn từ repo các collection mẫu (`DATA_MAU` trong `tools/dong_goi_app.py`), không có lượt chạy/lỗi/ảnh.
  **Cài bộ test tự động** (app/localhost trên Windows): nút "Cài tự động" → `api/kit/auto_setup` chép kit vào thư mục cài (trống =
  `%USERPROFILE%\AQ-Autotest`) rồi chạy `cai-dat.bat --tu-dong` (không hỏi, không pause, tự xin admin – người dùng chỉ bấm Yes; thiếu
  Python thì winget, không có winget thì tải bộ cài python.org) – tiến độ ghi `cai-dat-trang-thai.txt` (`<bước>|<mã>`, lỗi `loi|<mã>`),
  trang đọc qua `status.setup`. Bước 1 có "Chọn file…" (`aqDesktop.pickFile`) và gợi ý bản HVNG - Copy nếu máy có (`find_edusoft`); bấm Lưu = ghi
  `config.json` của bộ test ngay (`api/kit/save_config`), "Cài tự động" cũng gửi kèm cấu hình.
  **Popup app**: màn hình chờ khi mở (`showSplash` trong `desktop/src/main.js`), hộp cập nhật giữ mở có thanh tiến trình, "Có gì mới"
  sau khi cập nhật (`thay-doi.json` = tên các PR, `dong_goi_app.py` tạo lúc build; `aqDesktop.getInfo` → bản trước), hướng dẫn người mới
  (màn chào mừng 4 bước lần đầu, thẻ "Bắt đầu" trên Tổng quan, menu tài khoản: Hướng dẫn sử dụng / Có gì mới).
- **Giao diện "Bàn test"** (24/12, thay mọi theme cũ; CSS khối cuối `<style>` "GIAO DIỆN BÀN TEST"): chỉ hai màu Sáng (mặc định) / Tối (`data-theme="dark"`), xanh logo `#2B5898`, phông Be Vietnam Pro.
  Dải biểu tượng trái (`.rail [data-g]`: ban, kb, ed, video, may, nd; logo = Tổng quan) → trang con ở `.subnav .nav-item[data-g][data-page]` (`railSync`/`navSync`); mở app vào Bàn test. Trang mới: `runs` Lượt chạy, `users`, `build`, `tfs`.
  **Bàn test** (`btCases` + `rtWork`): 3 tab – *Đọc & lập plan* (hai bên: Nội dung case / Ảnh / Code đã sửa / Phiếu ACS | Cần đạt / Bảng kiểm tra / Duyệt / Chấm / Luồng), *Chạy*, *Kết luận*; khoá chặng cũ (`RT_STG`: cap, soan, cham, duyet, tuyen, chay, ket) vẫn dùng.
  **Trình xem bước** `tvHtml(khoá, bước, {edit})` dùng chung cho Chạy và Lượt chạy: danh sách bước, ảnh lớn, so trước / sau, dải ảnh, phím ↑ ↓; sự kiện qua `data-tvc` (`data-tv` là của hộp hướng dẫn).
  Vẽ bằng `paint(el, html)`: không đổi thì không vẽ, giữ vị trí cuộn (`data-sk`) và `<details>` đang mở.
- **Dữ liệu theo người (24/12)**: chủ bản ghi = `owner` → `createdBy` → `assignedBy` → `runnerId` → `updatedBy` (`server.owner_of`, trang `ownOf`); người thường chỉ thấy / sửa của mình (server chặn), quản trị thấy hết + ô "Dữ liệu của" (`VU.uid`).
  Danh mục màn hình, KB, thiết lập, người test, video dùng chung. Trang **Người dùng** (`api/users/stats`, `api/account`), **Dọn dữ liệu test** (`POST api/data/clear {confirm:"XOA"}`, sao lưu .zip vào `<local>/sao-luu`). Trên claude.ai chỉ lọc ở trang (chủ artifact = quản trị).
  Hai người cùng làm một case thì mỗi người một phiếu (`c<case>-<lần>-<mã người>`). `CHUNG-001` dựng sẵn trong trang (`LOGIN_SCEN`), kho trống vẫn chạy thử đăng nhập được.
- **ACS qua MCP (24/12, đối chiếu với ACS thật 25/12)**: `acs_mcp.py` (OAuth, mỗi người một phiên, chỉ công cụ đọc) ← `api/acs-mcp/*`; trang: khối `AM`, `amRoute` đổi lời gọi đọc của trang sang công cụ MCP:
  danh sách case = `run_sql` trên `kb.cases` (`amWhere` dựng WHERE từ clauses, hiểu `mo`/`dong`, `@Me` `@Today±n` `@None`, cột cố định `AM_F`), Query đã lưu = `cs.queries` (chung + của mình), trao đổi `cs.case_comments`, lịch sử `cs.case_history`,
  **Hai dạng chi tiết case**: MCP để ô chữ ở tầng ngoài, phiên ACS trong app để trong mục con `values` → lấy chữ qua `rtVals` (trang) / `case_vals` (`mcp_server.py`), không đọc thẳng `det.raw.<ô>`.
  nội dung = `doc_case {ma}` (chữ, tách mục `[Tên mục]` – `amCaseOf`), ảnh = `xem_anh_case` (`mcp-anh/<case>/<TÊN_ẢNH>.png`). `chay_query {ten, ma}` chỉ chạy Query có sẵn, tối đa 50 dòng → chỉ dùng khi không dựng được điều kiện.
  Mỗi kết quả bị ACS cắt ở 20.000 ký tự (đọc theo trang, lỗi `cut` thì chia nhỏ). Email / tên dạng email bị che `[email]`: so trong câu lệnh, **không** tìm cách hiện ra. `acs_mcp.sql_ok` chỉ cho SELECT trên bảng trong `BANG`.
  `rtCall` = đọc (MCP trước, phiên ACS trong app sau); **ghi luôn qua `rtCallS`** (phiên trong app, người dùng bấm) – không gọi công cụ ghi của MCP (`case_sua`, `case_tao`, `case_binh_luan`…). Tự đọc lại mỗi 60 giây khi đang mở trang.
  claude.ai dùng connector `Aqtech MCP` của người xem (khai báo capability, xin phép `mcp:Aqtech MCP`). App: ACS chưa cho tự đăng ký → cần Client ID / Secret do người quản lý ACS cấp.
- **Đọc ngược bản đang cài** (`doc_nguoc.py`, `api/kit/doc_nguoc`, trang Bản đang cài): đọc metadata / tài nguyên của Edusoft .exe / .dll do người dùng khai báo (chỉ đọc, bỏ `*.config`, chuỗi kết nối) → màn hình, ô, nút, cột, câu báo; so với danh mục source; `kitAddUiMap` lấy id của bản cài.
  Loại điều khiển riêng của AQ (AQButton, AQLockUpEdit, RangeDateControl, UHocKy…) khai ở `LOAI` / `RE_*`; đổi cách đọc thì tăng `BAN_DOC`. **Nhãn ô ghép theo vị trí** (`gom()`): sau `gan_form_tay.py` phải chạy
  `python tools/nhan_theo_vi_tri.py <src>` (gan_form_tay ghép theo thứ tự khai báo nên gán chéo nhãn → bộ test gõ nhầm ô).
  **Công cụ ngoài** (tuỳ chọn, không gắn vào app): `tools/cai-rea-agent-desktop.bat` (CRLF, CI `thu-cong-cu.yml` chạy thử trên Windows) cài REA + agent-desktop bản đã ghim, nối REA (chỉ nhóm `managed`) với Claude Desktop,
  quét màn hình Edusoft đang mở (chỉ đọc, không ghi giá trị ô / dòng lưới). **Không** nối agent-desktop vào Claude: nó bấm được mọi cửa sổ.
  Kết quả ở máy người dùng, **không** đưa vào repo. **TFS mới nhất** (`code_case.moi_nhat`, `api/kit/tfs_moi`): PR và nhánh vừa đẩy, gọi TFS lúc xem (chỉ GET).
  **Logo AQ tự vẽ**: popup cập nhật (`AQ_LOGO_BIG`, lớp `.aq-logo.loop` khi đang tải, `.draw` khi có bản / đã tải xong – giữ nguyên nút logo khi chỉ đổi %);
  app (`desktop/src/main.js`): màn hình chờ `SPLASH_HTML` (vẽ, tối thiểu `SPLASH_MIN_MS`), tắt app / Thoát / cài bản mới → `showBye` (logo thu nét ~1,4 giây) rồi mới đóng;
  `updater.act` chờ `beforeInstall` (async) trước `quitAndInstall`.
  Bản thảo các mẫu cũ: artifact https://claude.ai/artifact/SdGBW2x1oNZLUGFZPxG6VV.
  Bản thảo các mẫu: artifact https://claude.ai/artifact/SdGBW2x1oNZLUGFZPxG6VV.
- **Test release – máy kiểm tra menu (29/12)**: trang Phân công Edusoft / Netweb, nút "Máy kiểm tra menu" (`rlMayRun`): menu được chia cho mình → kịch bản tạm `REL-<phân hệ>` (`kind:'release'`, mỗi menu một bước, tối đa 25 menu / kịch bản,
  `release:{releaseId,version,round,items}`) → kit `KiemMenu`: mở menu, xem lỗi EX / thông báo, chụp ảnh, tắt màn hình; **chỉ mở và xem, không nhập / lưu**, không hỏi người test. Web: `RL_WEB` (tên menu → trang), nghe HTTP ≥ 500 và lỗi JS.
  Kết quả `importRun` → `rlMayNhan` tick `r<lần>.res`: `x` Không lỗi, `o` Có lỗi (ghi vào trang Lỗi), `k` Xem lại (không thấy menu, hiện thông báo, chưa đăng nhập…); `may` = kết quả máy, `auto:true` = máy tick chưa ai xác nhận. **Người đã tick thì máy không sửa.**
  `update()` trên app chỉ gộp trường cấp 1 → ghi `r<lần>` luôn qua `rlUpdateItem` / `rlGhiR` (ghép trọn `r<lần>`), gửi thiếu là mất người phân công. Nhập phân công: chọn thẳng file Excel (sheet Menu_NEW), mặc định không lấy kết quả cũ. File phân công thật có tên người → **không** commit.
  Thử: `python tools/thu_release.py` (trang + server + kit thật, Edusoft / Netweb giả), CI `chay-an-windows` (REL-THU).
- **Chuẩn kịch bản + trang Phân công (30/12)**: `web/kich-ban.js` (`KBT`, nhúng ở `#kb-js` bằng `tools/embed_kit.py`): `kiemKichBan` K1–K10, `thongKe` theo phân hệ, `ghep` bản soạn lại vào kịch bản đang có
  (khớp theo **menu** đã chuẩn hóa `khoa()` – không phân biệt hoa thường, dấu, khoảng trắng; bỏ ký tự ngoặc nhưng **giữ chữ trong ngoặc** vì "(HK)" / "(CC)" là menu khác nhau). Giữ id, mã, trạng thái, lượt chạy; mã nhắc trong nội dung đổi theo mã đang dùng;
  kịch bản có lệnh `auto` thì giữ bước cũ. Dòng lệnh: `node tools/kiem_kich_ban.js <file | thư mục> [--menu …] [--phan-he QLHT] [--chi-tiet] [--ghep <thư mục cũ>]`.
  Trường mới của kịch bản: `precondition`, `menuCode`, `risk` (an-toan / ghi-du-lieu / dung-chung), `cleanup`, `docRef`, `needConfirm[]`, `banTruoc` (bản trước khi nhập, để hoàn tác). **Câu chưa có căn cứ để ở `needConfirm`, không tự trả lời.**
  Nhập trong app: Phân công › "Kiểm / nhập kịch bản" (`KBI`): xem trước, nhập từng phân hệ, hoàn tác. `dung-chung` chỉ chạy khi ô Môi trường / đường dẫn của Máy chạy thử có chữ copy / test / demo (`dcChan`) và người test bấm đồng ý.
  Phân công: bộ đếm `rlStats` tính trên **mọi menu**, `chưa = n − không lỗi − có lỗi` (xem lại `k` nằm trong số chưa), % chia cho `n`; ảnh kết quả `r<lần>.shots`; "Có lỗi" cần mã case **hoặc** mô tả; nút ▶ gửi kèm đúng dòng menu (`data-kitrel`).
  File kịch bản người dùng gửi (nội dung nghiệp vụ nội bộ) **không** commit, không gắn vào app. Thử: `python tools/thu_kich_ban.py`.
- Trang **Test case ACS** (menu, trước đây "Test sau sửa lỗi"; `page-retest`, khối JS `RT`, collection `retests/c<caseId>-<lần>`): lấy case coder đã xử lý từ ACS theo
  Query của người dùng → giao máy test (máy chạy thử / máy ảo khai báo ở Máy chạy thử) → chạy kịch bản (script: `kitRunReq`, tay: `startRun`,
  lượt chạy gắn phiếu qua `SC.run.retest` / `rtLink`) → duyệt ảnh từng bước → **Đạt**: điền nội dung test vào case; **Không đạt**: mở lại case,
  gán `tiepnhanadmin`, điền nội dung test lỗi.
  **Ghi ACS theo quy trình người dùng (25/11, skill `ghi-ket-qua-acs`, `kb/Cach-test/Test - Ghi ket qua vao ACS.md`; CST = tên cũ ACS)**: Đạt = Nội dung Tester test → Gửi (lời gọi `write.n`),
  Kết quả test = Đúng → Save (`write.method/path/f`, `full` = GET rồi ghép), link merge (pullrequest TFS trong case, `rtPrLinks`), người test tự Complete PR → dán ảnh bước 4 → `rtMergeSend`;
  **API thật (đọc từ mã giao diện ACS)**: Gửi = `POST /cs/cases/{id}/comments {html, kenh:"test"}` (ảnh: `POST /cs/attachments?name=` octet-stream → `/cs/att/<id>`, IPC `acs-upload`), Save = `PATCH /cs/cases/{id} {rev, fields:{test_state, assignee_raw}, state, reason∈transitions[state]}` – `rtW().api2` tự dùng, không cần xác nhận (`rtSaveCase2`, `rtUpShot`, `rtDetail`; Save lỗi bấm lại không gửi trùng nội dung – `acsWrite.noteKey`).
  Không đạt = Mở lại case + tiepnhanadmin + Mở Case → Save. Khảo sát ACS dùng mã `AQTEST-xxxxx` để nhận lời gọi Gửi (`rtSuggest`). Đạt mà còn mục lỗi / bước kịch bản chưa đạt → `rtPassWarn` chặn,
  phải tick "Vẫn kết luận Đạt". App/Claude **không** thao tác TFS (không Approve / Complete). **Merge Mức 1** (chốt 25/11): nút "Mở PR trong app" → `desktop/src/tfs.js` (IPC `tfs-merge-open`, sự kiện `tfs`) mở PR trong cửa sổ riêng (`persist:tfs`, NTLM / hộp đăng nhập không lưu mật khẩu), người test tự Complete, app GET trạng thái PR 3 giây/lần → `completed` thì `capturePage` → `rtTfsEv` lưu ảnh merge → `rtMergeSend` tự gửi.
  **Claude trên cloud đọc ACS** (`tools/acs_cloud.py`, chỉ GET – không có lệnh ghi): ACS đăng nhập Microsoft (tài khoản ACS của người dùng)
  → `start <email>` in link đăng nhập (10 phút) → người dùng đăng nhập trên trình duyệt, bắt mã ở F12 › Network › `callback` (trang tự chuyển sang
  `?loi_dang_nhap=het_han`, kệ nó) rồi dán → `finish <code|url>` → phiên `kb_token` ~5 giờ ở `~/.aq-acs/` (ngoài repo); `case <id>` (thông tin, KH, BA, Dev,
  trao đổi test `/comments`, lịch sử), `att <id>` (ảnh `/cs/att/<id>`). Môi trường cloud phải cho phép host `acs.aqtech.io.vn`. Không in cookie / mã ra log.
  **Case import / cập nhật theo file Excel**: `kb/Cach-test/Test - Import va cap nhat theo file Excel.md` (Tool Import: Xuất cấu trúc import, giữ 2 dòng đầu, cột vàng bắt buộc, map cột,
  các loại lỗi khi Tiếp tục, ma trận dòng test, 87 menu "theo file" từ catalog); bộ test chưa có lệnh import (đề xuất `xlsx:` / `import:`). Kết nối ACS "cách 2" như app `aq-case-widget`: `desktop/src/acs.js` mở cửa sổ ACS (partition
  `persist:acs`), người dùng tự đăng nhập, app gọi API cùng phiên (`/auth/me`, `/cs/lookups`, `/cs/query`…) qua `aqDesktop.acs.call`
  (chỉ đường dẫn `/auth/me`, `/cs/…`). **Hai cửa sổ cùng phiên (29/12)**: `acsWin` người dùng thấy (đăng nhập, mở case, khảo sát), `viecWin` ẩn chỉ để gọi API – không gọi API từ `acsWin`
  (trước dùng chung nên trang `/auth/providers` đè lên trang đăng nhập); thử bằng `desktop/thu-acs.js` (Electron thật + ACS giả, CI `build-app`). Cách ghi kết quả (`settings/acs.write`: method, path `{id}`, tên trường, giá trị) và đường dẫn Query đã lưu
  (`settings/acs.queriesPath`) cấu hình ở tab Thiết lập ACS, có **Khảo sát ACS** ghi lại lời gọi khi người dùng tự thao tác; chỉ ghi thẳng lên ACS
  khi `write.verified` (chưa xác nhận thì chép nội dung + mở case để dán tay). Bản claude.ai/không có app: chỉ xem phiếu.
  **Query của tôi** (`rtNormQ`): nhận người tạo từ các trường `RT_QOWN` (owner, created_by…), cờ `mine/is_owner`, nhóm `mine`/`shared` trong
  phản hồi, đường dẫn dò dạng `…/mine` trả ít hơn, hoặc thử `?mine=true|scope=mine|owner=me` – so với `RT.users` + `/auth/me`. Thanh Query chỉ hiện
  **tối đa 5** (`RT_QMAX`, `rtShownQ`): Query ghim (☆, localStorage `aq-rt-qpin:<user>`) trước, còn lại tự chọn theo `rtQScore` (của tôi, có tên tôi,
  tester_raw/test_state, "Đã xử lý"); Query đang chọn luôn có mặt; còn lại ở nút "Query khác" (tìm + nhóm Của tôi / Chia sẻ / Dựng sẵn).
  Danh sách case (`rtCaseList`): ô lọc, sắp xếp (mới xử lý / hạn gần / mã), nhóm theo trạng thái ACS (Đã xử lý trước), dòng gọn `rtTicket`, 40 dòng rồi "Xem thêm".
  **Bố cục**: trái = danh sách case (tab Chờ test / Đang test / Đã xong), phải = bàn làm việc 4 bước (`rtWork`, chọn case → `RT.cur`):
  **1 Hiểu yêu cầu** (`rtW1`): nội dung case từ `GET ACS.casePath` (mặc định dò `/cs/cases/{id}`; trường chia nhóm `RT_SEC`: KH yêu cầu / BA / coder;
  `rtCleanMail` bỏ chào, chữ ký, thư trích dẫn; diễn biến từ `/history`) + khung **"AQ hiểu case này"** (`rtAnalyze`): **cần test trên** Web / Edusoft /
  App / API / Mẫu in – chấm điểm theo `RT_PFR` (phân hệ ACS, lời KH, ghi chú coder) kèm lý do, người test đổi được, lựa chọn khi nhận test cộng vào
  `settings/retest.pf[phân hệ]` để lần sau đoán đúng hơn; **loại sửa** (`RT_KR`); **KH cần** = câu yêu cầu trích từ lời KH. Nguyên tắc nghiệp vụ: case
  sửa giao diện web thì test trên web – **không** gán kịch bản Edusoft chỉ vì trùng phân hệ.
  **Bước 1 gọn** (PR 73): Phiếu case ACS = dòng đầu (trạng thái / phân công / hạn; CST, liên quan chỉ khi có) + 5 bước + một dòng Khách hàng (`.rt2-khl`, liên hệ thu gọn) + khung
  Kiểm tra đủ chỉ liệt kê mục thiếu (`.rt2-chk2`, đủ 9 mục trong details); cuối bước 1 **Đọc xong case → cần kiểm gì** (`rtOutcome`/`rtOutHtml`: kiểm ở đâu + **đầu ra cần đạt**;
  `RT_PERF` = case chậm / mở lâu → đo thời gian mở menu). **Plan test 4 phần** (`rtW2`): 1 Môi trường (Edusoft: `Edusoft.NET.exe` từ Máy chạy thử `myRunner().path`, đổi / Chọn file;
  web: URL trang web test – nhớ localStorage `aq-rt-url:<trường>`, hoặc `web_test` của Truong/) → 2 Tài khoản (Edusoft: `myRunner().account`; web: `inputs`) → 3 Thao tác (repro)
  → 4 Đầu ra cần đạt (check); dải `.rt2-ready` ✓/○ (`rtEnvOf`, `rtReadyUpd` cập nhật tại chỗ, không vẽ lại) + nút **Bắt đầu test** (chỉ bật khi đủ); không tự sinh prep / reg nữa.
  **Chạy test từ plan** (`rtRunPlan`, nút `data-rtrun` ở bước 2 sau khi nhận + thanh `.rt2-runbar` bước 3): Edusoft → kịch bản tạm `ACS-<case>` (`rtAdhoc`: mục "Mở menu X" → `menu_time:`/`menu:` + `shot:`,
  mục khác / đầu ra = bước tay, bộ test hỏi Đạt/Lỗi) gửi qua `kitRunReq(codes,{files,runner})` (exe / tài khoản lấy từ phiếu `envPath`/`acct` – phiếu cũ đọc lại từ chữ `plan.env` "Edusoft: …exe" / `inputs['Tài khoản Edusoft']`, `rtEnvOfDoc`; bước 3 chỉ hiện phiên bản Edusoft của Máy chạy thử khi plan dùng đúng file đó); `rtLink` chép kết quả từng bước (res/note/ảnh) vào plan khi `rt.adhoc`;
  **Agent**: `server.agent_running` = nhịp tim `agent-song.json` (Agent ghi ~10 giây/lần, kèm `base`) hoặc mutex – mở mutex bị từ chối (lỗi 5, Agent quyền admin) = đang chạy;
  `k_send` ghi file vào đúng thư mục Agent đọc, Agent tắt thì `start_agent` (`schtasks /run /tn "AQ Autotest Agent"`); vẫn không được → nút **⚡ Chạy ngay** (`api/kit/run_direct` → `chay-test.bat <mã>`, UAC).
  web → mở `envUrl`. **Case chậm = đo như người dùng thao tác** (người dùng dạy 23/11): plan "Nhấn Ctrl+Shift+T rồi mở menu X" → thao tác ra dữ liệu (`RT_SVPICK` – màn hình theo SV: `RT_SVSTEP`
  "Bấm nút … cạnh ô Mã SV → chọn mã SV {Mã SV} → bấm Chọn – bấm giờ…", ô `Mã SV` tuỳ chọn `opt`) → đọc "Thời gian mở form: Ns" ở thanh dưới đáy; `rtAdhoc` → `fieldbtn: Mã SV` + `find_row`/`pick:` + `time_click: Chọn`;
  "Sửa plan" trên phiếu đo cũ (chỉ mở menu) tự soạn lại theo cách này; **chạy phiếu cũ không cần sửa**: `rtAdhoc` gắn luôn thao tác chọn SV vào bước mở menu (`svOld`, giữ đúng số bước để `rtLink` khớp),
  mục **Đầu ra** của case chậm → `time_check: RT_PERF_MAX` (10 giây – bộ test tự so, **không bắt người test làm tay**). Kết quả kịch bản tạm `ACS-<case>` được `importRun` nhận (gắn vào phiếu `adhoc`, không cập nhật danh sách kịch bản), `rtLink` khớp theo `scenarioCode`
  rồi chép ảnh / ghi chú từng bước vào plan. Bộ test: `time_click:` (bấm nút → `wait_idle` → `form_time_label` quét cả cây UIA (`uia_scan`, tên + Value – nhãn là mục thanh DevExpress, không phải StatusBar/Text) tìm "Thời gian mở form: Ns" → chụp ảnh; không đọc được thì `dump_once` ghi ui-thoi-gian-mo-form.txt), `time_check: N` (lần đo gần nhất `last_time`, `secs_of`), `fieldbtn:` (nút … của ô nhập; nhãn không có trong UIA thì lấy ô nhập đầu form),
  lệnh `menu_time:` (nhấn **Ctrl+Shift+T** một lần mỗi lượt `press_ctrl_t` – Edusoft hiện thời gian mở form, `form_time_text` đọc nhãn thanh dưới đáy trước, rồi hộp thông báo / thanh trạng thái / tiêu đề, chụp ảnh, `close_info` bấm OK; mở menu không chờ + `wait_idle` – không treo, cửa sổ / số dòng lưới ổn định 2 giây → ghi "Mở menu X: N giây").
  **Plan = bước thao tác** (chốt 25/11, #64781): không chép câu KH thành bước / đầu ra. `rtFixOf` đọc Chi tiết xử lý ("Nội dung:" từng LẦN), Trả lời KH, BA (`symptom_html`),
  trao đổi kênh test (`/comments` – lỗi lần trước + mã hồ sơ) và cách test KB `kb/Cach-test` (Properties `dau_hieu`/`buoc`/`kiem_tra`/`khong_anh_huong`/`thu_tu`, chữ `{Menu}` `{Ô mới}` `{Ô cũ}` `{Danh mục}` → `g.tests`)
  → `rtFixPlan` (menu, bước KB, đồng bộ, cột / xuất Excel, làm lại chỗ lỗi trước, phân cấp → trường gốc); MCP `acs_case` trả `cach_test` + `trao_doi_test`. Phiếu đã nhận: Sửa plan → soạn lại từ case.
  **Bộ test tự kiểm dữ liệu theo hồ sơ đầu vào** (chốt 25/11): `rtDataOf`/`rtDataAct` gắn lệnh vào mục plan khi chạy (`rtAdhoc`) – "Hồ sơ test: <mã>" → `menu:` + `row:` từng mã
  (đọc cột ô mới / ô cũ trên lưới, cột khoá `Mã SV`), "Ghi lại giá trị" / trước Đồng bộ / làm lại lỗi cũ → `row_base:` + `tay:` (người test tự bấm), đầu ra "giữ nguyên" / "Không còn lỗi lần trước" → `row_check:`.
  **Ma trận dòng test** (chốt 25/11, #64781): `Cach-test` có `ma_tran` (dòng | điều kiện hồ sơ | giá trị trong file | sau Thực hiện | ghi chú) + `ma_tran_buoc` → `rtFixPlan` (case thêm cột mới cạnh cột cũ cùng danh mục)
  hỏi mã hồ sơ từng dòng (`SV dòng A`…, dòng "tuỳ chọn" để trống thì `rtTake` bỏ) + `Mã 1`/`Mã 2`/`Mã sai`; mục "Dòng X – hồ sơ <mã>: Cột = giá trị; …" – Chuẩn bị → `row_base:` + `row_check:` (kiểm điều kiện),
  Đầu ra → `row_check:` (giá trị cụ thể / giữ nguyên so với lúc ngay trước cập nhật).
  Kit: `row:`/`row_base:`/`row_check:` (`Run.row_verb`, `row_cells` đọc mọi ô "<cột> row N" của dòng – kể cả cột khuất; sai thì tắt, mở lại màn hình đọc lần nữa), `tay:` (popup Đạt/Lỗi giữa bước).
  **2 Plan test** (`rtGenPlan`, nháp `RT.draft`): **luồng test** `kb/Luong-test/*.md` (Properties `dau_hieu`, `can_cung_cap`, `buoc` có `{Tên}`, `khong_anh_huong`; `kb_graph` → `flows`, `rtFlow`) khớp case → plan ngắn theo luồng; khung **Tài khoản test cần có** (`rtInputsFor`: từ luồng hoặc vai trò GV/SV/CVHT/quản trị trong lời KH – chỉ mã, không mật khẩu, bắt buộc nhập trước khi Nhận test, `rtSub` thay `{Tên}`, lưu `inputs` vào phiếu; MCP `retest_ghi_plan.can_cung_cap`, `acs_case.luong_test`). Không có luồng: Chuẩn bị (môi trường theo nền tảng + trường + bản sửa trích từ ghi chú coder) → Tái hiện như KH (menu/bước
  KH nêu) → Kiểm tra theo yêu cầu KH (mỗi câu yêu cầu một mục) → Kiểm tra không ảnh hưởng (theo loại sửa); hiển thị dạng **dòng thời gian 4 nhóm** (Chuẩn bị / Làm như KH / Kết quả phải đúng / Không ảnh hưởng – `RT_GV`, đánh số liên tục bằng CSS counter, lớp `.rt2-pst`), chữ thường dễ đọc; bấm vào bước = sửa tại chỗ (`RT.pe`, `rtPEdit`, Enter/Esc xong, bước trống tự bỏ), "+ thêm bước" theo nhóm, × khi rê chuột; `{Tên}` hiện thành nhãn (đã nhập = giá trị, chưa nhập = viền đứt – `rtPTxt`); môi trường test là dải `.rt2-envbar` bấm để sửa; kịch bản có sẵn chỉ gợi ý khi
  cùng nền tảng và khớp thật (`rtScenRel`: trùng tên menu hoặc nhiều từ khoá) – tuỳ chọn chạy kèm (khung thu gọn, ẩn hẳn khi không có kịch bản khớp). **Nhận test** (`rtTake`) tạo phiếu `state:'testing'`,
  `platform`, `kind`, `build`, `plan:{env,items:[{g,t,res,note,shots}]}`.
  **3 Test** (`rtW3`): từng mục Đạt / Lỗi / Bỏ qua + ghi chú + ảnh (chọn file hoặc Ctrl+V vào mục đang chọn, `rtAddShots`); kịch bản chạy kèm (nếu có) chọn máy
  rồi chạy như cũ (`rtStart`); đủ kết quả → `review`. **4 Kết luận** (`rtW4`): tổng hợp + ảnh, tự đề xuất Đạt/Không đạt, nội dung test soạn từ checklist
  (`rtDraft2`), ghi về ACS như trên (`rtVerdict`).
- Trang **Màn hình Edusoft** (`page-screens`, khối JS `MH`): tra menu → lưới → cột/ô/nút từ `web/edusoft-catalog.json` và kiểm tra
  lệnh `auto` của kịch bản; sinh lại bằng `tools/lap_danh_muc.py <aqdata> --lien-ket … --truong … --ra .claude/skills/giaodien-edusoft/man-hinh --json web/edusoft-catalog.json`.
  Phần vẽ tay của form (ô lọc, nút, **ràng buộc**: ô bắt buộc / điều kiện chặn + câu báo) ghép từ bản trích source:
  `tools/gan_form_tay.py <trich-tat-ca.zip>` (chạy sau `lap_danh_muc.py`); ô bắt buộc (*) + độ dài tối đa của lưới dựng từ CSDL:
  `tools/gan_bat_buoc.py <aqdata>` (AQFileField.AllowNull = 0). Nghiệp vụ từng phân hệ: skill `tailieu-edusoft/nghiep-vu/`.
  Bản claude.ai publish kèm file này (`files`: `edusoft-catalog.json` và `web-catalog.json` từ `web/`).
- **Đọc source (24/12)** – source thật trên TFS (chỉ GET; từ cloud dùng `https://portal.aqtech.vn/tfs/AQ` cổng 443, gọi repo theo **id**):
  `tools/lien_ket_view.py <src> --trich <zip> --json web/edusoft-catalog.json` (chạy sau `gan_form_tay.py`) nối menu → view từ `CallSourceView` / `ViewList.X` / lớp cha, ghi `khung`;
  `tools/danh_muc_web.py <src>` → `web/web-catalog.json` (Netweb Angular + app web Next.js: trang → đường dẫn, tiêu đề, ô, nút, cột, tab; tab "Trang web" ở Màn hình Edusoft).
  **Không** chép source vào repo, chỉ nhãn / tên điều khiển.
  `tools/api_netweb.py` (29/12): Netweb trang → API (`ApiList` trong `netweb/projects/libs`) → hàm ở `trunk2/Edusoft.NET/Edusoft.Api/Controllers` → bảng (`AQData.Entity/Entities`) → câu SELECT dựng từ LINQ (thử trên SQLite trống; ghi rõ số điều kiện
  chưa đổi được; bỏ cột mật khẩu). Ra Excel / .sql / .json ở thư mục ngoài repo – **không** commit, không gắn vào app (app phát hành công khai, đây là sơ đồ API + CSDL). Câu SELECT cho dữ liệu gốc, web còn lọc theo chỉnh định.
  **Đối chiếu web với CSDL test (29/12)**: thẻ "Netweb · đối chiếu CSDL" ở Máy chạy thử (`dbCardHtml`, khối `DB`) → `api/kit/csdl` (`k_csdl`: xem / ban_do / thu / bat / xoa) ghi `<bộ test>/csdl.json` (không mật khẩu) + `netweb-api.json` (người dùng tự nạp file
  do `tools/api_netweb.py` ra; **không** kèm trong app). Kit: `DoiChieu` bắt JSON các API có trong bản đồ khi test web, điền tham số (`ng`: sv / nv / user / `body:filter.hoc_ky` / `url:`), điều kiện chưa biết giá trị thì bỏ, chạy SELECT rồi `dc_so` so từng dòng.
  Web ít dòng hơn hoặc để trống ô = không sai (web lọc theo chỉnh định); chỉ báo khi web hiện giá trị khác CSDL / dòng không có trong CSDL; quá nửa dòng không thấy = không kết luận. Cuối mỗi bước web tự so và chỉ **ghi chú ⚠** (không tự đánh Lỗi), lệnh `web_db: [tên API]` thì lệch = Lỗi;
  chi tiết ở `doi-chieu-csdl.csv` của lượt chạy, không gửi Antigravity. CSDL đọc bằng PowerShell + SqlClient có sẵn (`CSDL_PS`): **chỉ SELECT** (`csdl_ok`), giao dịch luôn ROLLBACK, mật khẩu qua stdin + Credential Manager (`AQ-Autotest:csdl:<máy>/<db>`), chỉ dùng cho đúng trang web đã khai báo và phải tick là CSDL test.
  Thử: `python tools/thu_csdl.py` (SQLite giả), CI `csdl-windows` (SQL Server LocalDB thật).
  **Code theo case**: `code_case.py` (CLI `python code_case.py <mã case>`; MCP `case_code`; `api/kit/case_code`) tìm nhánh / PR mang mã case ở Source.NET, AQNewWeb, edunetcore → phần đã sửa, menu, trang web
  (`trang_mo`), chữ mới, đã merge chưa. App gọi TFS bằng phiên đăng nhập của người dùng (`desktop/src/tfs.js` `get`, chỉ `/_apis/git/`), máy chủ / cloud dùng `TFS_TOKEN`. Bỏ qua `*.config`, che dòng giống mật khẩu.
  Trang Test case ACS: khung "Code đã sửa" (`rtCodeHtml`), nguồn S từ code, luật L8, chấm C9; MCP `case_ghi_phan_tich` bắt buộc `dau_ra` [{noi_dung, cach_kiem, nguon}]; MCP `man_hinh` tra ô / nút / cột có thật.
- **Quy tắc phân tích case (25/12)** – **kết quả cần đạt lấy từ NỘI DUNG CASE, code chỉ để tham khảo**: `plan_rules.py` (nguồn, có mẫu regex) và `web/plan-rules.js` (bản JS cho trang) phải ra **cùng kết quả**
  (`tools/thu_plan_rules.py` so hai bên bằng case giả); sửa xong chạy `tools/embed_kit.py` để nhúng `#plan-rules` + `#plan-js`. Trả: nơi test kèm câu bằng chứng, menu + vai trò (thao-tac / chuan-bi / tham-chieu), đầu ra, thao tác, bản sửa cuối, câu hỏi mở.
  Mỗi mục: `noi` (edusoft|web|mau-in|app|api), `kieu` (dung-yeu-cau|doi-chung|bien|chan|khong-doi), `cum`, `nguon {phan, trich}` (hoặc `{tu:'kb'|'nguoi-test'}` = miễn kiểm, chỉ trang đặt được, MCP không nhận).
  Cổng G0–G8 (G7 chỉ nhắc) khoá nút Bắt đầu test, bỏ qua phải ghi lý do ≥ 10 ký tự (`plan.boQua`); MCP `retest_ghi_plan` / `case_ghi_phan_tich` bị trả lại nếu trượt; `acs_case.tu_noi_dung_case` = điểm bắt đầu cho Claude.
  Cách test trong KB chỉ thay bảng khi có **ma trận dòng test**; còn lại lấy từ case. `code_case` đọc từng commit của PR, bỏ commit của case khác (`loc_commit`), sai phân hệ → `lan` (không dùng). Mục Bỏ qua **không** tính là đã test.
  Lượt chạy theo **cụm** (`cum`/`nhom` trong kịch bản, class `Cum` của kit): bước thao tác lỗi chỉ bỏ các bước sau cùng cụm, cụm 0 (Chuẩn bị) lỗi thì dừng hết, mục kiểm sai không dừng gì. Một kịch bản chạy được cả Edusoft lẫn web (`webUrl`).
  `tools/gop_menu_bo_sung.py` (chạy sau `lap_danh_muc.py`) thêm menu từ bảng phân quyền: `bs` = bổ sung, `xn` = đường dẫn cần xác nhận.
- **Antigravity phân tích case (25/12)**: `agy.py` gọi chương trình `agy` chính thức trên máy người dùng (`agy -p … --output-format json --json-schema`, chặn mọi công cụ, chạy ở thư mục trống `<local>/agy`) ← `api/kit/agy`
  (status / dang_nhap / xem / chay / theo_doi / huy; mỗi lúc một case). `che()` thay tên người, mã SV, email, SĐT, mật khẩu, đường dẫn bằng nhãn **trước khi gửi**, `mo_che` đổi lại (mật khẩu không bao giờ); không gửi ảnh, code. **Không** đọc token, không gọi API Antigravity, không tự gọi lại khi 403.
  Kết quả qua `soat`: dòng phải có câu trích trong case (không thì vào `bo`), bù đầu ra thiếu theo `plan_rules`, `lenh` chỉ gồm lệnh kit trong danh sách cho phép với nhãn có thật – nút đổi dữ liệu → người làm (`tay_vi`). Lưu `retestDrafts` (`by:'antigravity'`).
  Trang: khối `AG` (`agHtml` trên tab Đọc & lập plan, chỉ khi `AQ_LOCAL`), `rtHow` = "Máy mở menu… / Bạn làm…", `rtLenh` đưa `lenh` thẳng vào kịch bản tạm. Đủ thông tin (`agThieu` rỗng) → đếm 10 giây → `rtTake` + `rtRunPlan`; sửa chữ một dòng thì bỏ `lenh` của dòng đó.
  Thử: `python tools/thu_agy.py` (agy giả).
- **Antigravity tự test (25/12)**: nó xem màn hình → chọn thao tác → bộ test làm → xem lại → kết luận từng mục. Một lượt `agy -p` duy nhất, chỉ có 6 công cụ MCP (`xem`, `lam`, `ket_qua`, `nho_nguoi`, `cho`, `xong`):
  `agy` ⇄ `aq_mcp.py` ⇄ `POST api/mcp-lai` (token riêng của lượt, `agy_lai.LuotLai`) ⇄ cổng 127.0.0.1 có khoá (`<bộ test>/lai.json`, xoá khi xong) ⇄ `aqrun.Lai`. Bật bằng `tuLai: <mã lượt>` trong kịch bản tạm; bước = mục của bảng kiểm tra nên `rtLink` chép kết quả như thường.
  Cấu hình MCP đặt ở `<local>/agy/lai/lam/.agents/mcp_config.json`, quyền ở `quyen.json` (`mcp(aq-test/<công cụ>)`), **không** đụng cấu hình Antigravity của người dùng. Vòng "xem gọn → bấm theo mã @e… → xem lại" học từ agent-desktop, **không** cài agent-desktop.
  An toàn nằm ở kit (`Lai._quyen`): chỉ cửa sổ của Edusoft / web test đang mở, chỉ lệnh trong `LAI_LENH`, không Esc, không ô mật khẩu, không Đăng xuất / Thoát; nút ngoài danh sách chỉ xem (`LAI_XEM`) → popup `__quyen__` hỏi người test, Xóa / Thanh toán hỏi từng lần. `tep:` chỉ đọc / ghi trong thư mục lượt chạy.
  Kết luận Đạt của mục cần đạt phải có chữ đang thật sự hiện (kit quét lại màn hình) hoặc lệnh so đã chạy được. Chữ trên màn hình che ở `LuotLai._o` / `_che` trước khi gửi; ảnh không gửi.
  **Một nút làm trọn (28/12)**: `data-ag="chay"` "Phân tích và test luôn" (`agRun(id,true)`, cờ `agTu(id)` trong sessionStorage) / "Chỉ phân tích"; hỏi đồng ý một lần lúc bấm (`agDongY`), xong thì `agTiep` đếm 10 giây rồi chạy;
  đang ở case khác thì `AG.cho[id]` đợi quay lại, thiếu thông tin thì điền đủ là chạy. Vẫn giữ cổng G0–G8.
  `agy` hỏng / không gọi công cụ → bộ test chạy tiếp theo kịch bản như cũ. Trang: khối `LAI` (thẻ tiến độ `laiHtml`, nút "Antigravity tự test"). **Báo cáo Word**: `bao_cao.py` (`api/kit/bao_cao`), kết luận tính từ kết quả từng mục, còn mục chưa kiểm thì chỉ "Đạt một phần".
  Thử: `python tools/thu_agy_lai.py` (agy giả + Edusoft giả), CI `chay-an-windows` (kịch bản THU-LAI trên Windows thật). Chưa thử với `agy` thật.
- **ILSpy (25/12)**: `ilspy.py`, `api/kit/ilspy` (status/tai/tim/dich/co_sua), khung "Đọc mã trong DLL" ở trang Bản đang cài, MCP `doc_ma_nguon`: tải `ilspycmd` đã ghim từ nuget.org (kiểm sha256) về `<local>/ilspy/`, dịch từng lớp của bản **người dùng khai báo**
  ra C#. Mã chỉ ở bộ nhớ, không ghi file, không đưa vào repo / KB / case; dòng mật khẩu / chuỗi kết nối bị che. Bàn test › Code đã sửa có nút kiểm bản đang cài đã có phần sửa của PR chưa (so chữ mới).
- **Test web** (kit, class `Web`; `noEdusoft` + `webUrl` trong kịch bản): lệnh `web:`, `web_click:`, `web_save:`, `web_type:`, `web_choose:`, `web_tick:`, `web_has:`, `web_expect:`, `web_absent:`, `web_row:`, `web_scan:`
  (đọc mọi component trang đang mở → `web-<tên>.json`), `web_shot:`. Dùng Playwright + Edge / Chrome có sẵn (tự `pip install` lần đầu), hồ sơ trình duyệt riêng `<bộ test>/web-ho-so`;
  **tự đăng nhập** (25/12) bằng tài khoản test khai báo ở Máy chạy thử › Netweb (mật khẩu trong Windows Credential Manager, chỉ điền vào đúng máy chủ đã khai báo, không ghi file / log; `web_login: sv|gv` đổi tài khoản);
  nút "Kiểm tra đăng nhập" chạy `aqrun.py --web-dang-nhap` (không gọi Claude); captcha / SSO → chờ người test tự làm; chỉ mở cùng máy chủ với `webUrl`; nút đổi dữ liệu → nhờ người test bấm (`web_save` tự bấm Lưu của dữ liệu test, Xóa / Thanh toán luôn do người). Plan web → `rtAdhocWeb`. Thử: `python tools/thu_web.py` (trang giả kiểu Netweb + Mantine; `AQ_WEB_HIEN=1` = hiện cửa sổ),
  CI `web-windows` (Edge thật, `--bat-buoc`: thiếu Playwright là lỗi – trước 29/12 CI bỏ qua phần này mà vẫn báo đạt). Bộ cài cài sẵn Playwright, `--chan-doan` có dòng "Test web" (`web_kiem`).
- `kb/` – **knowledge base nghiệp vụ** (vault Obsidian): phân hệ **liên kết qua dữ liệu** – `00 Bản đồ phân hệ.md` (chuỗi + sơ đồ mermaid),
  `Phan-he/<mã ACS>.md` (Properties `nhan_tu`/`dua_sang`, mục Nhận dữ liệu từ / Tạo ra / Đưa sang / Sửa ở đây → kiểm lại, phần Edusoft / web),
  `Du-lieu/<tên>.md` (`tao_o`, `dung_o`, menu, trên web), `San-pham/`, `Truong/`, `Repo-coder/`, `Cach-test/`; `test_tren`: web|edusoft|app|api|mau-in;
  `trang_thai`: can-xac-nhan < tu-tai-lieu < da-xac-nhan. Ghi chú là nguồn (sửa trong Obsidian); script `tools/kb_lien_ket.py` chỉ để dựng lần đầu.
  **Logic "muốn có X phải có Y"**: `Du-lieu/` có `can_co` / `la_dieu_kien_cho` / `tang`, trang `00 Logic nghiệp vụ.md`; `Menu/<phân hệ>.md` = menu Edusoft (từ catalog)
  nối tới dữ liệu, menu tạo dữ liệu có ghi chú riêng. Nguồn: `tools/kb_phan_he_data.py` (phân hệ), `tools/kb_logic_data.py` (REQ = phải có trước, KW = nhận ra
  dữ liệu trong menu / lời KH, KEYMA = menu tạo dữ liệu); `python tools/kb_lien_ket.py kb` sinh lại kb/ (ghi đè Phan-he, Du-lieu, Menu, 2 trang 00) **và** nhúng
  bản đồ vào `web/index.html` (`<script type="application/json" id="kb-graph">`). Trang Test sau sửa lỗi đọc bản đồ này (`kbG`, `rtMap`): case → menu (catalog) →
  dữ liệu (focus; dữ liệu là đầu vào của dữ liệu khác trong case thì bỏ) → **phải có trước** (mục Chuẩn bị của plan) / **ảnh hưởng tới** (mục Không ảnh hưởng khi sửa
  số liệu; sửa giao diện web thì kiểm trang web khác hiện cùng dữ liệu) / **case liên quan** (cùng dữ liệu hoặc dữ liệu cha – con); sửa số liệu của dữ liệu tạo ở phân hệ
  Edusoft mà KH không nhắc web → nghiêng về test trên Edusoft. Bước 1 hiện **Thông tin case trên ACS** (`rtAcsGrid`, nhãn `RT_CL` theo cột `RT_COLS`).
  **Ghi chú là nguồn** (từ PR MCP): `kb_graph.py` (gốc repo) dựng bản đồ từ Properties + mục "Muốn có… / Dùng ở / Trên web" của `Du-lieu/*.md`
  (`tu_khoa` = regex nhận ra dữ liệu, `tu_khoa_ph`) và `Phan-he/*.md`; `python kb_graph.py kb --nhung web/index.html` nhúng lại; app/localhost đọc thẳng vault
  qua `GET api/kb/graph` (`kbLive`, thư mục `kbDir` trong config – chọn ở Thiết lập ACS); build app tự nhúng từ ghi chú. `tools/kb_lien_ket.py` chỉ để dựng lần đầu (ghi đè).
  **MCP cho Claude Desktop**: `aq_mcp.py` (stdio, Claude Desktop chạy bằng python.exe của app) → `POST api/mcp` (token trong `<local>/mcp.json`, server ghi lúc
  khởi động; `mcp-tools.json` để trả lời khi app tắt) → `mcp_server.py`: `kb_tim/kb_doc/kb_ghi/kb_phan_tich/kb_du_lieu`, `acs_toi/acs_tim_case/acs_case`
  (**chỉ đọc**, qua cầu nối `desktop/src/mcp-relay.js` – GET /auth/me, GET /cs/…, POST /cs/query; env `AQ_ACS_RELAY/AQ_ACS_TOKEN`),
  **ảnh**: `acs_anh` (ảnh trong case – `<img>` trong nội dung, đính kèm; app tải bằng phiên ACS qua `image()` trong `acs.js`, chỉ GET, chỉ image/*, thu nhỏ bằng nativeImage), `kb_doc` trả kèm ảnh nhúng của ghi chú, `kb_anh`,
  `kb_luu_anh` (ảnh case → `kb/Anh/` – file ảnh gitignore, mô tả .md lên git), `kb_tim` tìm cả file ảnh + phiếu `caseAnalyses` (mục `anh` = Claude mô tả từng ảnh); bước 1 có khung **Ảnh trong case** (`rtImgs`/`rtImgHtml`, `aqDesktop.acs.image`),
  `retest_ds/retest_doc_plan/retest_ghi_plan` (plan nháp → collection `retestDrafts/c<caseId>`, trang hiện "Plan do Claude soạn", xoá khi Nhận test).
  Đăng ký: nút "Kết nối Claude Desktop" (tab Thiết lập ACS) → `api/kit/mcp_register` ghi mục `aq-auto-test` vào `claude_desktop_config.json` (sao lưu `.bak-aq`).
  `kb_ghi` chỉ ghi `.md` trong vault, từ chối nội dung giống mật khẩu/token/chuỗi kết nối; không có công cụ ghi lên ACS – giữ nguyên như vậy.
  **Phân tích case – đúng trước, test sau** (`kb/00 Cách phân tích case.md`): trường (`school_code` 4 ký tự = trường, dài hơn = **phân cấp** của trường đó – vd DHMOTX = DHMO từ xa – case theo phân cấp chỉ hiệu lực trên phân cấp đó; `Truong/<4 ký tự>` có `phan_cap: ["MÃ: tên"]`; `AQ` = nội bộ; mã chưa có → không đoán)
  → phân hệ → yêu cầu KH → BA chốt → Dev xử lý (VersionSchool/<trường> = bản riêng) → đối chiếu → dạng case (`Dang-case/`, Properties `dau_hieu_kh/ba/dev`
  = regex gợi ý, chỉ gợi ý khi có dấu hiệu ở KH/BA) → dữ liệu → case liên quan (case gốc `[mã]` trong tiêu đề, cùng trường + phân hệ, cùng dữ liệu / dạng ở trường khác).
  MCP: `acs_case` tách KH / BA / Dev + trường / phân hệ / bản sửa / case gốc / gợi ý dạng; `acs_case_lien_quan`; `case_ghi_phan_tich` → `caseAnalyses/c<id>` (bước 1 hiện
  "Phiếu phân tích"). Bước 1 (`rtW1`): `rtCtx` (Trường / Phân hệ / Dạng case) → **Phiếu case ACS** (`rtSheetHtml`: đầu case, quy trình 5 bước, khách hàng – loại hợp đồng, tab Gửi mail / Lịch sử / Đính kèm (`RT_APROBE`/`RT_MPROBE`), **Kiểm tra đủ thông tin** `rtCheck`; trường dò theo tên `RT_AF` – tên thật của API chưa biết hết, nút "chép cấu trúc case" gửi tên trường để chỉnh; MCP: `phieu_acs` + `kiem_tra_du` trong `acs_case`, `ACS_FIELDS`) → Đọc case 1-2-3 → Phiếu phân tích → Nơi test (AQ đoán nhanh
  khi chưa có phiếu); **bản đồ KB không hiện cho người dùng** (Claude dùng ở phía sau); case liên quan lấy thêm từ ACS (`rtRelAcs`). `Cach-test/` (đổi tên "Test - …") để dành cho phần test.
  **Tương quan nghiệp vụ (PR KB 20/11)**: `Tai-lieu/` (`00 Tài liệu nguồn.md` – HDSD SharePoint "1. Tài liệu EduSoft/DOC/<phân hệ>" từng file nói gì + biến chỉnh định, lưu đồ, sheet,
  catalog, TFS, ACS, thứ tự tin cậy); `Quy-trinh/` (`00 Quy trình xuyên phân hệ.md`, 12 quy trình 01–12: bảng bước – phân hệ – menu – phải có trước, callout "Hay gây case",
  Properties `phan_he`/`du_lieu`/`truoc`/`sau`/`thu_tu`; kb_graph → `qts`); `Phan-he/*` có `aliases`, `quy_trinh`, mục **Chuỗi phân hệ (bắc cầu)** (tính từ `can_co` theo tầng dữ liệu,
  "Ràng buộc quay ngược" = dữ liệu sinh sau nhưng chặn lại, vd nợ học phí → ĐKMH), **Nằm trong quy trình**, **Tài liệu**; **mô hình trường** `Case-truong/<mã 4 ký tự>.md`
  (`00 Mô hình trường.md`): phần *Nhận xét* viết tay + phần tự động giữa `<!-- tu-dong:… -->` (theo phân hệ / phân cấp / dạng / dữ liệu / chủ đề `TERMS` / case tiếp nối / danh sách,
  tiêu đề che PII bằng `mask`) – MCP `truong_hoc_case` (ACS chỉ đọc, `learn_cases`) hoặc nút **Học case → KB** (thẻ Kết nối Claude Desktop, `rtHocCase` → `api/kit/kb_hoc_case`);
  **KB của app** (`server.app_kb`, `KB_APP`): app / bản không có git và chưa chọn vault → KB ghi được ở `<thư mục dữ liệu>/../kb` (vd `%APPDATA%\AQ Auto Test\kb`), chép từ KB đi kèm,
  manifest `.aq-goc.json` (file chưa sửa thì cập nhật theo app, đã sửa thì giữ); `mcp_server.kb_dir`: kbDir đã chọn > repo `kb/` > KB của app > chỉ đọc; nút "Mở thư mục" (`api/kit/open_kb`); app đóng gói cả `.canvas`/`.base`.
  **Netweb ↔ Edusoft (25/11)**: `Web/*.md` = từng trang Netweb (Properties `loai: trang-web`, `vai_tro`, `du_lieu` đọc, `ghi` ghi ngược về Edusoft, `chinh_dinh` = biến / menu Edusoft
  quyết định trang, `tu_khoa` regex) – từ tài liệu triển khai (SharePoint sp › ALL DOCS › TaiLieuTrienKhai_EduSoft.NET › NetWeb) + DOC/NETWEB; tổng hợp `00 Liên kết Netweb - Edusoft.md`
  (chung 1 CSDL, web chưa đổi = **cache**: `url_netweb`/BaseUrl tự clear, đăng xuất / đăng nhập lại, Clear cache ở `/admin`). kb_graph → `webs`, dữ liệu → `wp`; trang Test case ACS
  `rtWebLinks` thêm mục **Kiểm thêm** (case Edusoft: trang web đọc dữ liệu đó; case web: trang ghi ngược → kiểm Edusoft, chỉnh định của trang, nhắc cache); MCP `acs_case.trang_web` (`kb_graph.webs_of`).
  Kiểm liên kết KB: `python tools/kb_kiem_lien_ket.py kb` (liên kết hỏng, Properties của Web/, dữ liệu có "Trên web" chưa có trang) – `kiem_tra.py` chạy kèm `--strict`.
  kb_graph đọc `Case-truong` vào `schools[ma].mh` → bước 1 hiện "Trường hay có case…", `acs_case.truong.mo_hinh`. Obsidian: `_bases/*.base` (Bases), `00 Vòng đời đào tạo.canvas`,
  `00 Bản đồ phân hệ.canvas`, template `_templates/{Quy trinh,Tai lieu,Case truong}.md`; **không** commit `.obsidian/graph.json` (máy người dùng có sẵn → xung đột) – nhóm màu hướng dẫn trong `00 Bắt đầu.md`.
  **Đọc kb/ trước khi phân tích / soạn plan test cho case ACS** (sửa phân hệ nào → kiểm lại phân hệ `dua_sang`). Không có thư mục từng case (chỉ `Case-truong/` gom theo trường, không chép dữ liệu cá nhân). Không ghi mật khẩu vào kb/.
- `.claude/skills/tailieu-edusoft/` – kiến thức nghiệp vụ: tài liệu Edusoft, cách dựng kịch bản, schema dữ liệu, release.
- `.claude/skills/giaodien-edusoft/` – sổ tay nhận diện giao diện Edusoft (button, ô tìm kiếm, lưới…) do người dùng dạy;
  đọc trước khi viết/sửa `auto`, ghi thêm mỗi khi người dùng dạy.

## Đồng bộ sau mỗi thay đổi (người dùng yêu cầu)
- Mỗi lần sửa: commit + push nhánh đang làm **và** cập nhật console trên claude.ai
  (artifact https://claude.ai/artifact/7pKLZXYm4eqELvrqs8P6QG). Dữ liệu sửa tay cũng làm cả hai nơi: `data/` và DB của artifact (ArtifactData).
- Bản claude.ai là biến thể của `web/index.html`: có cầu nối Claude app (khối `kit-mcp`, `aqrun.py` tự **đăng ký** cầu nối,
  ảnh ở `/_blob/`), còn bản repo/localhost gỡ cầu nối. Bản claude.ai lưu ở `web/console-claudeai.html`; cập nhật bằng gộp ba chiều
  `git merge-file web/console-claudeai.html <index.html cũ> web/index.html`, giữ phần cầu nối và `/_blob/`, rồi publish file đó lên artifact.

## Chạy & kiểm tra
- Chạy console: `python server.py` (hoặc `chay-console.bat`) → http://localhost:8787. `--port`, `--no-browser`.
- Kiểm tra: `python tools/kiem_tra.py` (cú pháp Python, `node --check` JS trang, kit đã nhúng, có danh mục màn hình).
- Đồng bộ 2 máy: `dong-bo.bat` (commit tất cả → `git pull --rebase --autostash` → `git push`). Gặp xung đột trong
  `data/*.json`: giữ bản có `updatedAt` mới hơn, hoặc gộp trường nếu hai máy sửa trường khác nhau.

## Kịch bản chạy bằng script
- Kịch bản có `scriptReady: true` (và CHUNG-001) mới hiện ở mục "Kịch bản chạy bằng script" trên trang Máy chạy thử.
- `vars` – biến dùng trong bước, vd `{"MSSV": "AUTO{ddHHMM}"}` (có sẵn `{ddHHMM}`, `{yymmdd}`, `{HHMMSS}`, `{ddmmyyyy}`).
- `auto[i]` – danh sách lệnh cho bước i (xem docstring `Run.do_actions` trong `kit/aqrun.py`): `menu:`, `click:`, `type:`,
  `select:`, `choose:`, `cell:`, `cellbtn:`, `close:`, `date:`, `save:`, `expect:`, `expect_dialog:`, `find_row:`, `delete_row:`, `cancel`, `dump:`, `key:`, `wait:`,
  `unique:` (giá trị test có sẵn thì tự đổi), `pick:` (chọn ngẫu nhiên một dòng danh mục, ghi vào biến), `absent:`, `shot:`;
  lệnh tìm dòng (`find_row`/`delete_row`/`unique`/`absent`) ghi cột sau `@` để gõ vào ô tìm kiếm (dòng lọc) của cột đó;
  ô tra cứu phải **chọn** dòng trong danh sách thả xuống: `choose: #Ô = giá trị` (mở rồi chọn) / `select: #Ô = giá trị` (gõ rồi chọn);
  gỡ dòng khỏi lưới con bằng nút riêng `delete_row: {MSSV} @ Mã SV => Xóa sinh viên @ Danh sách sinh viên` (vẫn kiểm mã khi xác nhận,
  không đòi thanh trạng thái – sau đó `save: Lưu`); nhập trên lưới `cell: Cột = giá trị @ Lưới`, nút "…" của ô `cellbtn: Cột @ Lưới`; nút trùng tên ghi vùng `click: Thêm @ Danh sách sinh viên`;
  test xong chức năng nào tắt màn hình đó bằng nút X trên tab: `close: Tên màn hình`;
  thêm `?` sau tên lệnh (vd `select?:`) để bỏ qua khi không thấy phần tử. Nhiều tên thay thế cách nhau `|`.
- **Chọn phần tử** (kit `2026.12.02-…`): `find_any` gom mọi ứng viên rồi xếp (hộp thoại trước cửa sổ chính → khớp đúng > bỏ dấu > đầu tên
  → nút đang bật → loại → vị trí: thao tác form ưu tiên trong màn hình đang mở `MDICLIENT`, `open_menu` (`mdi_pref=-1`) ưu tiên ribbon /
  cây chức năng; dừng ở cửa sổ đầu tiên có ứng viên); ngang điểm thì ghi "⚠ … chỗ ngang nhau" vào ghi chú bước;
  `@ Vùng` thử lần lượt mọi vùng cùng tên; `Edusoft.click` kiểm cửa sổ trên cùng tại điểm bấm (`WindowFromPoint`) – popup bộ test thì
  ẩn tạm, hộp thoại khác che thì báo lỗi, không bấm nhầm. **Bảng nhãn → AutomationId** (`uiMap` trong file kịch bản gửi đi, console
  `kitUiMap` tra `edusoft-catalog.json` theo menu của kịch bản: ô = `views.luoi.o` + nhãn cột, `forms.o`; nút = `forms.nut`): lệnh ghi
  nhãn tìm theo id trước (`Edusoft.map_ids`, hiểu viết tắt `ABBR` – QĐ, SV…; menu đang mở trước; khớp đầu nhãn ra nhiều id thì bỏ),
  ghi "Ô nhãn → #Id" vào ghi chú bước. Kiểm bằng `python tools/thu_chon_phan_tu.py` (cây giao diện giả, `kiem_tra.py` chạy kèm).
- Mỗi bước tự mở menu của nó (`menu:`) – có `menu:` trong `auto` thì không mở trước menu chính; quy trình chuẩn thêm–sửa–xóa
  (kiểm tra trùng → thu thập danh mục → thêm → kiểm tra → sửa → xóa) ở skill `tailieu-edusoft`, mẫu QLSV-001.
- Luồng thay thế: `auto`, `needs: "main"` (chỉ chạy khi luồng chính đạt), `always: true`, `after: [lệnh dọn]`.
- Giao diện Edusoft HVNG: ribbon (TabItem "Sinh viên"…) → nút ribbon (vd "Sinh viên học kỳ") → cây "Danh mục chức năng"
  bên trái (TreeItem tên `NodeN`, chữ nằm ở Value) → màn hình mở trong tab MDI. Khi script dừng, nó ghi `ui-*.txt`
  (cây UI Automation) vào thư mục lượt chạy – đọc file đó để sửa tên ô/nút trong `auto`.
- Ô nhập DevExpress: phải gõ phím thật sau khi đặt focus bằng UIA (`set_field`); xóa bằng End + Backspace (Ctrl+A không chạy);
  không dùng Invoke cho nút mở hộp thoại; Edusoft chạy quyền admin nên bộ test phải chạy quyền admin (Agent lo việc này).
- **Edusoft tự cập nhật khi mở** (bản client cũ hơn máy chủ): hiện cửa sổ dòng lệnh "Starting client update… / Updating version 2026.11K.39…".
  `Edusoft.launch` chụp danh sách cửa sổ dòng lệnh có sẵn (`console_handles`, trừ cửa sổ của bộ test); `wait_login` → `wait_update` thấy cửa sổ
  dòng lệnh mới thì **chờ** (không gõ/bấm gì, tối đa 15 phút, popup tiến trình báo số giây, đọc bản mới qua TextPattern), xong thì `reattach`
  (bám tiến trình Edusoft mở lại bằng `connect(path=exe)`, không thấy thì tự mở lại) và tính lại thời gian chờ khung đăng nhập – không coi là "khung đen".
- **Đăng nhập Edusoft** (`start_and_login` → `wait_enter`, 30/12): sau khi bấm Đăng nhập, đọc đúng cửa sổ đang hiện (`vuong`): Edusoft báo không cho vào → `SaiMatKhau` kèm nguyên câu báo, hỏi lại mật khẩu **một lần** ở cửa sổ đen
  (câu báo giống nhau khi sai mật khẩu và khi máy chủ lỗi); OTP / 2FA, email, đổi mật khẩu, chọn đơn vị → nhờ người test làm rồi chạy tiếp (không lưu, không đoán mã). Dừng ở đăng nhập thì có ảnh `khong-dang-nhap-duoc`; chạy ẩn xong luôn đóng Edusoft của bộ test.
  **Bấm Đăng nhập (30/12, kit -03)**: nút Đăng nhập / Lưu / Thêm… là mục vẽ trên thanh nút DevExpress (không có cửa sổ riêng). `click_login` thử lần lượt Enter trong ô Mật khẩu → Invoke → chuột → Space, mỗi cách một lần;
  `login_reacted` chỉ tin Windows (`khung_dn`: dong / ban / ranh) – **không** gọi `exists()` trên wrapper (không có hàm này, lỗi bị nuốt thành "đã phản hồi"). Khung đứng yên 4 giây thì `wait_enter` tự thử cách kế.
  Chạy ẩn: `Nen.bam_el` gọi thẳng lệnh của nút vẽ (`goi_lenh`), không có tác dụng mới gửi chuột; chuột gửi liền một mạch, không nghỉ giữa nhấn và nhả. File .zip kết quả có `nhat-ky-chay-an.txt`.
- **Giữ Edusoft mở sẵn (30/12, kit -04)**: chạy ẩn xong, không lỗi script, không bấm Dừng → `don_sach` tắt mọi màn hình kịch bản để lại; sạch thì `giu_san` ghi `edusoft-san.json` (pid + lúc tạo tiến trình, exe, tài khoản, desktop) và để mở 30 phút
  (`giuEdusoft` / `giuPhut`, tắt ở Máy chạy thử › bước 1); còn sót gì thì đóng như cũ. Lượt sau `lay_san` (khớp exe, tài khoản, bản exe, dưới 3 giờ; `CHUNG-001`, `KIEM-AN` luôn mở mới) → `dung_lai`: treo hoặc đang hiện hộp thoại (mất phiên) thì đóng, đăng nhập mới.
  `aqrun.py --canh-san` ngồi canh trên desktop đó: hết giờ / `dong-edusoft.txt` (nút Đóng ngay, `api/kit/dong_san`) / tắt chế độ → đóng. Quyền sở hữu = ai đổi được tên `edusoft-san.json`. Chỉ đóng đúng pid + lúc tạo đã ghi, không đụng Edusoft người dùng.
  Nhật ký chạy ẩn có số giây đầu dòng, thời gian từng đoạn đăng nhập và từng menu.
- **Tốc độ**: `quet_nhanh` thay `descendants()` (đọc sẵn mọi thuộc tính một lần, dùng trong 0,6 giây); chờ bằng `Edusoft.lang` / `cho_toi` (xong là đi tiếp), **không** thêm `time.sleep` cứng; chạy ẩn tự bỏ các khoảng nghỉ trình diễn.
- **Không gửi phím Esc** trên màn hình Edusoft: Esc đóng màn hình chức năng, ở cửa sổ chính hỏi "Thoát khỏi chương trình?"
  (kit tự bấm Không). Tìm dòng bằng ô tìm kiếm của cột, không dùng Ctrl+F.
- Kết quả Lưu/Xóa thường hiện ở **thanh trạng thái** dưới đáy (vd "Xóa dữ liệu thành công"), không phải hộp thoại; xóa xong
  lưới có thể chưa nạp lại – `absent:` tự tắt màn hình (X), mở lại menu rồi kiểm tra lần nữa.

## Quy tắc an toàn (bắt buộc)
- Tài khoản test `admindh` chỉ dùng cho môi trường demo/test. **Không** ghi mật khẩu vào `data/`, kịch bản, log hay commit;
  mật khẩu Edusoft nằm trong Windows Credential Manager trên máy chạy test (do `aqrun.py` hỏi), mật khẩu Netweb ở `local/`.
- Không đọc/hiển thị mật khẩu email SMTP trong `client.config` của Edusoft.
- Chỉ thao tác bản Edusoft **test/demo** mà người dùng khai báo ở bước 1 trang Máy chạy thử – **mỗi người/máy một đường dẫn**
  (vd máy gốc `E:\AQ - Works\EDUSOFT_ALL_ENV\EDUSOFT - HVNG - Copy\Edusoft.NET.exe`), không cứng một đường dẫn; không đụng
  môi trường Edusoft thật (production). Dữ liệu test có tiền tố rõ ràng (`AUTO…`, `TEST_…`) và có luồng dọn dữ liệu; xóa chỉ khi hộp
  thoại xác nhận nêu đúng mã dữ liệu test (hoặc danh sách xác nhận xóa "Danh sách đang chọn để xóa" chỉ có dòng mang mã test).
- Hỏi người dùng trước khi thêm thao tác làm thay đổi dữ liệu ngoài phạm vi kịch bản. Không sửa file Excel gốc trừ khi được yêu cầu.
- Source Edusoft trên TFS (`$TFS_URL` = https://portal.aqtech.vn:1443/tfs/AQ, repo Git `Source.NET`, token ở biến môi trường `TFS_TOKEN`,
  quyền Code (Read)): **chỉ đọc** qua REST API (GET) để lấy tên điều khiển, câu thông báo, ràng buộc nghiệp vụ cho `auto`/kịch bản.
  Không push/commit/sửa gì trên TFS; không chép source vào repo này (chỉ ghi tên điều khiển, câu thông báo vào skill `giaodien-edusoft`);
  bỏ qua chuỗi kết nối, mật khẩu, file `*.config`. Không in token ra log/chat; người dùng dán token vào chat thì nhắc thu hồi.
- Gõ phím thật nên chuỗi nhập tránh tổ hợp Telex (dd, aa, s/f/r/x/j sau nguyên âm…) và nhắc tắt Unikey/EVKey khi chạy.
