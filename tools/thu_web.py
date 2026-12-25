# -*- coding: utf-8 -*-
"""Thử lệnh test web của kit/aqrun.py (class Web, web_…) trên trang GIẢ giống Netweb (Angular) và app web mới (Mantine).
Không có Playwright / trình duyệt thì bỏ qua (thoát mã 0).   python tools/thu_web.py"""
import http.server, os, sys, tempfile, threading, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
try:
    import playwright  # noqa: F401
except ImportError:
    print("Bỏ qua thử test web (máy này chưa có Playwright)")
    sys.exit(0)
if not os.environ.get("AQ_BROWSER") and Path("/opt/pw-browsers/chromium").exists():
    os.environ["AQ_BROWSER"] = "/opt/pw-browsers/chromium"
os.environ["AQ_WEB_AN"] = "1"
for m in ("pywinauto", "pywinauto.timings", "PIL"):
    sys.modules.setdefault(m, types.ModuleType(m))
sys.modules["pywinauto"].Application = sys.modules["pywinauto"].Desktop = object
sys.modules["pywinauto"].keyboard = types.SimpleNamespace(send_keys=lambda *a, **k: None)
sys.modules["pywinauto.timings"].TimeoutError = TimeoutError
sys.modules["PIL"].ImageGrab = None
sys.path.insert(0, str(ROOT / "kit"))
import aqrun  # noqa: E402

TRANG = """<!doctype html><meta charset=utf-8><title>Netweb thử</title><style>.an{display:none}.modal{position:fixed;top:60px;left:60px;background:#fff;border:1px solid}</style>
<div class=card id=c1><div class=card-header>Xem học phí</div><div class=card-body>
 <div class=form-group><label>Học kỳ</label><select name=hk><option>HK1 2026-2027<option>HK2 2026-2027</select></div>
 <div class=form-group><label for=msv>Mã sinh viên *</label><input id=msv formControlName=masv></div>
 <div><label><input type=checkbox id=tk> Chỉ hiện còn nợ</label></div>
 <button onclick="kq.textContent='Đã tìm '+msv.value+' '+document.querySelector('[name=hk]').value">Tìm</button><button>Xuất Excel</button><button disabled>In</button>
 <button onclick="kq.textContent='DA LUU'">Lưu</button><button onclick="kq.textContent='DA XOA'">Xóa</button><p id=kq></p>
 <table><thead><tr><th rowspan=2>MSSV<th colspan=2>Học phí<th rowspan=2>Hạn đăng ký</tr><tr><th>Phải thu<th>Đã thu</tr></thead><tbody><tr><td>TEST_01<td>100<td>40<td></tr><tr><td>TEST_011<td>5<td>5<td>31/12</tr></tbody></table></div></div>
<div class=card><div class=card-header>Tin nhắn</div><button onclick="kq.textContent='TIM 2'">Tìm</button><button onclick="mo()">Mở hộp</button></div>
<div class="mantine-Select-root"><label class=mantine-Select-label id=lb>Khoa quản lý</label><input role=combobox aria-labelledby=lb id=cb onclick="ds.classList.toggle('an')"><div id=ds class=an><div role=option onclick="cb.value=this.textContent;ds.classList.add('an')">Công nghệ thông tin</div><div role=option onclick="cb.value=this.textContent;ds.classList.add('an')">Kinh tế</div></div></div>
<div class="modal an" role=dialog id=hop><button onclick="kq.textContent='TRONG HOP';hop.classList.add('an')">Tìm</button></div><script>function mo(){hop.classList.remove('an')}</script>"""
DANG_NHAP = "<!doctype html><meta charset=utf-8><label>Tên đăng nhập<input name=u></label><label>Mật khẩu<input type=password name=p></label><button>Đăng nhập</button>"


class H(http.server.BaseHTTPRequestHandler):
    vao = False

    def do_GET(self):
        b = (TRANG if H.vao or not self.path.startswith("/kin") else DANG_NHAP).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    goc = "http://127.0.0.1:%d/" % srv.server_address[1]
    loi, hoi = [], []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        aqrun.BASE = Path(tmp)
        r = aqrun.Run.__new__(aqrun.Run)
        r.sc, r.dir, r._pending_shots, r.say = {"code": "THU", "webUrl": goc}, Path(tmp), [], print

        def hoi_tay(label, text):
            hoi.append(text)
            H.vao = True
            return "ok"
        r.ask_manual = hoi_tay

        def chay(lenh, sai=None):
            v, _, a = lenh.partition(":")
            try:
                n = " · ".join(r.web_verb(v.strip(), a.strip()))
                if sai:
                    loi.append("%s: đáng lẽ báo lỗi, lại được: %s" % (lenh, n))
                return n
            except Exception as e:
                if not sai or sai not in str(e):
                    loi.append("%s: %s" % (lenh, str(e)[:200]))
                return ""

        def kiem(dk, ten):
            if not dk:
                loi.append(ten)
        kq = lambda: r.web.page.inner_text("#kq")
        chay("web: /kin")
        kiem(len(hoi) == 1 and "Đăng nhập" in hoi[0], "gặp trang đăng nhập phải nhờ người test tự đăng nhập")
        chay("web: https://example.com/", "chỉ test trên")
        chay("web: #/home/hocphi")
        kiem(r.web.page.url.endswith("/#/home/hocphi"), "đường dẫn #/… của Netweb: " + r.web.page.url)
        chay("web_type: Mã sinh viên = TEST_01")
        chay("web_choose: Học kỳ = HK2 2026-2027")
        chay("web_tick: Chỉ hiện còn nợ")
        chay("web_click: Tìm @ Xem học phí")
        kiem(kq() == "Đã tìm TEST_01 HK2 2026-2027", "nhập + chọn + bấm: " + kq())
        chay("web_choose: Khoa quản lý = Kinh te")
        kiem(r.web.page.input_value("#cb") == "Kinh tế", "ô chọn kiểu Mantine")
        chay("web_click: Tìm @ Tin nhắn")
        kiem(kq() == "TIM 2", "nút trùng tên theo vùng: " + kq())
        kiem("ngang nhau" in chay("web_click: Tìm"), "nút trùng tên không ghi vùng phải cảnh báo")
        chay("web_click: Mở hộp")
        chay("web_click: Tìm")
        kiem(kq() == "TRONG HOP", "hộp thoại đang mở được ưu tiên: " + kq())
        chay("web_has: Phải thu; Hạn đăng ký; Xuất Excel; Mã sinh viên")
        chay("web_has: Cột không có", "Không thấy")
        chay("web_click: In", "đang mờ")
        chay("web_row: TEST_01 => Phải thu = 100; Đã thu = 40; Hạn đăng ký = trống")
        chay("web_row: TEST_01 => Đã thu = 41", "cần =")
        chay("web_expect: Xem học phí")
        chay("web_expect: chữ không có đâu", "không có chữ")
        n = len(hoi)
        chay("web_click: Lưu")
        chay("web_save: Xóa")
        kiem(len(hoi) == n + 2 and kq() == "TRONG HOP", "nút Lưu (web_click) / Xóa phải do người test bấm")
        chay("web_save: Lưu")
        kiem(kq() == "DA LUU", "web_save bấm Lưu")
        kiem("web-hoc-phi.json" in chay("web_scan: Học phí") and (Path(tmp) / "web-hoc-phi.json").exists(), "web_scan ghi file component")
        kiem(r.shot("Bước 1") and (Path(tmp) / "buoc-1.png").exists(), "chụp ảnh trang web")
        r.web.dong()
    if loi:
        print("Test web: %d lỗi\n- %s" % (len(loi), "\n- ".join(loi)))
        return 1
    print("Test web: OK (trang giả kiểu Netweb + Mantine)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
