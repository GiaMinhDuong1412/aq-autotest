# -*- coding: utf-8 -*-
"""Thử trọn vòng "máy kiểm tra menu release": trang console thật + server.py thật trên thư mục tạm → nhập phân công → gửi lệnh →
kit (KiemMenu) chạy trên Edusoft giả / Netweb giả → kết quả về → từng menu tự tick; người test đã tick thì máy không sửa.
Không có Playwright thì bỏ qua (thoát mã 0).   python tools/thu_release.py [ảnh.png]"""
import http.server, json, os, socket, subprocess, sys, tempfile, threading, time, types, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("Bỏ qua thử release (máy này chưa có Playwright)")
    sys.exit(0)
if not os.environ.get("AQ_BROWSER") and Path("/opt/pw-browsers/chromium").exists():
    os.environ["AQ_BROWSER"] = "/opt/pw-browsers/chromium"
os.environ.update(AQ_WEB_AN="1", NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
for m in ("pywinauto", "pywinauto.timings", "PIL"):
    sys.modules.setdefault(m, types.ModuleType(m))
sys.modules["pywinauto"].Application = sys.modules["pywinauto"].Desktop = object
sys.modules["pywinauto"].keyboard = types.SimpleNamespace(send_keys=lambda *a, **k: None)
sys.modules["pywinauto.timings"].TimeoutError = TimeoutError
sys.modules["PIL"].ImageGrab = None
sys.path.insert(0, str(ROOT / "kit"))
import aqrun  # noqa: E402

LOI = []
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cfc0f01f0005050201a5f645400000000049454e44ae426082")


def can(dk, ten):
    print("[%s] %s" % ("OK" if dk else "LỖI", ten))
    if not dk:
        LOI.append(ten)


# ---------------------------------------------------------------- Edusoft giả (đủ những gì KiemMenu gọi)
class PT:
    def __init__(self, ct, ten):
        self.element_info, self.ten = types.SimpleNamespace(control_type=ct, automation_id="", name=ten), ten

    def window_text(self):
        return self.ten


class CuaSo:
    def __init__(self, h, loai, chu):
        self.handle, self.loai, self.chu = h, loai, chu

    def window_text(self):
        return "Thông báo"


class EduGia:
    exe, version, main, ui_map = "Edusoft.NET.exe", "thu", None, {}

    def __init__(self):
        self.song, self.tab, self.cs, self.map_notes, self.mo = True, ["Hệ thống", "Sinh viên"], [], [], []
        self.main = types.SimpleNamespace(descendants=lambda **k: [PT("TabItem", t) for t in self.tab])
        self.snap = set()

    alive = lambda self: self.song
    handles = lambda self: {d.handle for d in self.cs}
    new_windows = lambda self, b: [d for d in self.cs if d.handle not in b]
    dialogs = lambda self: list(self.cs)
    dialog_info = lambda self, d: (d.loai, d.chu)
    dialog_text = lambda self, d: d.chu
    is_error_dialog = lambda self, d, t=None: d.loai == "error"
    is_form = lambda self, d: False
    dialog_button = lambda self, d, *g: None
    wait_idle = lambda self, timeout=0, quiet=0: time.time()
    cac_tab = lambda self: list(self.tab)
    lang, cho_toi = (lambda self, *a: None), aqrun.Edusoft.cho_toi
    keep_open = dump_ui = lambda self, *a: 0

    def close_dialogs(self, t=0):
        self.cs = []

    def close_screen(self, t, timeout=0):
        if t == "Thông tin chung":
            raise LookupError("tab con không có nút X")
        self.tab = [x for x in self.tab if x not in (t, "Thông tin chung")]

    def open_menu(self, path, settle=True):
        ten = aqrun.menu_segs(path)[-1]
        self.mo.append((path, list(self.tab)))
        print("   mở", repr(path))
        if "Quyết định thôi học" in ten:
            raise LookupError("Không thấy \"%s\"" % ten)
        if "Hồ sơ sinh viên" in ten:
            self.cs = [CuaSo(7, "error", "Đã xảy ra lỗi khi xử lý nghiệp vụ. Object reference not set")]
        elif "Lớp sinh hoạt" in ten:
            self.cs = [CuaSo(8, "msg", "Chưa chọn học kỳ")]
        elif ten.lower() == "ngành":
            self.song = False
        else:
            self.tab += ["Thông tin chung", ten]


NETWEB = """<!doctype html><meta charset=utf-8><title>Netweb giả</title><div id=a></div><script>
function ve(){var h=location.hash,a=document.getElementById('a');a.innerHTML='<h2>'+h+'</h2><p>Trang thử có đủ chữ để không bị coi là trang trống.</p><a href="#/x">1</a><a href="#/x">2</a><button>Tìm</button>';
if(h.indexOf('hocphi')>0)fetch('/api/hocphi');if(h.indexOf('rutmonhoc')>0)location.hash='#/home';}
addEventListener('hashchange',ve);ve();</script>"""


class May(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(500 if self.path.startswith("/api/") else 200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(NETWEB.encode("utf-8"))


SHEET = [["Danh sách menu"], ["STT", "Menu"],
         [1, "Sinh viên / Hồ sơ/ Sinh viên học kỳ", "", "", "Minh", "x", "", "", "Nam", "", ""],
         [2, "Sinh viên/ Hồ sơ/ Hồ sơ sinh viên", "", "", "Minh", "", "", "", "Minh", "", ""],
         [3, "Sinh viên/ Hồ sơ/ Lớp sinh hoạt", "", "", "Minh", "o", "EX: 64361", "ex", "Minh", "", ""],
         [4, "Sinh viên/ Hồ sơ/ Quyết định thôi học", "", "", "Minh", "", "", "", "Nam", "", ""],
         [5, "Sinh viên/ Hồ sơ/ Ngành", "", "", "Minh", "", "", "", "Nam", "", ""],
         [6, "Sinh viên/ Hồ sơ/ Danh sách lớp", "", "", "Minh", "", "", "", "Nam", "", ""],
         [7, "Sinh viên/ Hồ sơ/ Khoa", "", "", "Nghĩa", "", "", "", "Nam", "", ""],
         [""], [1, "NetWEB sinh viên: Xem học phí", "", "", "Minh"], [2, "NetWEB sinh viên: Rút môn học", "", "", "Minh"],
         [3, "NetWEB: Tra cứu thông tin tốt nghiệp", "", "", "Minh"], [4, "NetWEB SV + GV: Đổi mật khẩu", "", "", "Minh"]]


def main():
    tmp = Path(tempfile.mkdtemp(prefix="aq-release-"))
    kit = tmp / "kit"
    for d in (tmp / "data/runners", tmp / "local", kit / "results"):
        d.mkdir(parents=True)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    cong = s.getsockname()[1]
    s.close()
    sv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), May)
    threading.Thread(target=sv.serve_forever, daemon=True).start()
    web = "http://127.0.0.1:%d/" % sv.server_address[1]
    (tmp / "local/config.json").write_text(json.dumps({"port": cong, "kitDir": str(kit), "userId": "minh", "userName": "Minh"}), "utf-8")
    (tmp / "data/runners/minh.json").write_text(json.dumps({"alias": "Minh", "path": "E:\\Test\\Edusoft.NET.exe", "account": "admindh", "netweb": {"url": web, "sv": {"code": "TEST_SV"}}}), "utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AQ_APP", "AQ_ACS"))}
    p = subprocess.Popen([sys.executable, str(ROOT / "server.py"), "--no-browser", "--port", str(cong), "--data", str(tmp / "data"), "--local", str(tmp / "local")], env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    goc = "http://127.0.0.1:%d/" % cong
    for _ in range(60):
        try:
            urllib.request.urlopen(goc, timeout=2).read(10)
            break
        except Exception:
            time.sleep(0.3)
    try:
        with sync_playwright() as pw:
            c = {"executable_path": os.environ["AQ_BROWSER"]} if os.environ.get("AQ_BROWSER") else {"channel": "msedge"}
            trang(pw.chromium.launch(**c), goc, tmp, kit)
    finally:
        p.kill()
    print("Máy kiểm tra menu release: " + ("OK" if not LOI else "LỖI %d mục" % len(LOI)))
    return 1 if LOI else 0


def trang(br, goc, tmp, kit):
    pg = br.new_page(viewport={"width": 1500, "height": 950}, device_scale_factor=2 if len(sys.argv) > 1 else 1)
    js, gui = [], []
    pg.on("pageerror", lambda e: js.append(str(e)))
    # file Excel: XLSX giả trả đúng dữ liệu sheet (thư viện thật tải từ mạng)
    pg.add_init_script("addEventListener('DOMContentLoaded',function(){var s=document.createElement('style');s.textContent='#tourModal{display:none!important}';document.head.appendChild(s);})")   # màn chào mừng người mới
    pg.add_init_script("window.XLSX={read:function(){return {Sheets:{Menu_NEW:1}}},utils:{sheet_to_json:function(){return %s}}};" % json.dumps(SHEET))
    pg.route("**/api/kit/status", lambda r: r.fulfill(json={"kitVersion": "thu", "kitDir": str(kit), "computer": "MAY-THU", "agent": {"running": True, "log": []}, "scenarios": 1}))

    def nhan(r):
        gui.append(r.request.post_data_json)
        r.fulfill(json={"ok": True, "agent": True})
    pg.route("**/api/kit/send", nhan)
    items = lambda: {d["menu"]: d for d in (json.loads(f.read_text("utf-8")) for f in (tmp / "data/releaseItems").glob("*.json"))}
    pg.goto(goc)
    pg.wait_for_function("()=>document.querySelector('#nv-scenarios-edusoft')")
    pg.set_default_timeout(8000)
    pg.wait_for_timeout(1500)
    pg.evaluate("document.querySelector('#nv-scenarios-edusoft').click()")
    pg.click("[data-rlact=new]")
    pg.fill("#rlNewVer", "2026.12K.40")
    pg.click("[data-rlact=newgo]")
    pg.click("[data-rlact=imp]")
    pg.set_input_files("#rlImpFile", {"name": "Release_TestMenu.xlsx", "mimeType": "application/octet-stream", "buffer": b"PK"})
    pg.wait_for_selector("#rlImpLan")
    can("Minh 10, Nghĩa 1" in pg.inner_text("#rlImpLan"), "xem trước phân công: " + pg.inner_text("#rlImpLan").replace("\n", " | "))
    pg.click("[data-rlact=impgo]")
    pg.wait_for_selector("[data-rlact=may]")
    pg.wait_for_timeout(1000)
    it = items()
    can(len(it) == 11 and all(x["r1"].get("assignee") and not x["r1"].get("res") for x in it.values()), "nhập từ Excel: 11 menu, có người phân công, bỏ kết quả cũ (%d)" % len(it))
    # --- người test tự tick một menu: không được mất phân công (trước 29/12 bị mất)
    khoa = "Sinh viên / Hồ sơ / Danh sách lớp"
    for _ in range(10):                                         # máy bận: trang còn vẽ lại sau khi mở nhóm → mở lại
        pg.evaluate("document.querySelectorAll('details.mgroup').forEach(function(d){d.open=true;})")
        pg.wait_for_timeout(400)
        if pg.is_visible('[data-rlres="%s:x"]' % ma(tmp, khoa)):
            break
    pg.click('[data-rlres="%s:x"]' % ma(tmp, khoa))
    pg.wait_for_timeout(1000)
    x = items()[khoa]["r1"]
    can(x.get("res") == "x" and x.get("assignee") == "Minh", "tick tay giữ người phân công: %s" % x)
    # --- máy kiểm tra: menu của tôi, chưa có kết quả
    pg.click("[data-rlact=may]")
    can(pg.is_checked("input[value=me]"), "mặc định chọn menu của tôi")
    can("Kiểm tra 5 menu" in pg.inner_text("[data-rlact=maygo]"), "chỉ menu của tôi chưa có kết quả: " + pg.inner_text("[data-rlact=maygo]"))
    pg.click("#rlMayLai")
    can("Kiểm tra 6 menu" in pg.inner_text("[data-rlact=maygo]"), "kiểm lại cả menu đã có kết quả")
    pg.click("[data-rlact=maygo]")
    chay(pg, gui, kit, 1)
    r = {k.split(" / ")[-1]: v["r1"] for k, v in items().items()}
    kq = {k: (v.get("res"), v.get("auto")) for k, v in r.items()}
    can(kq["Sinh viên học kỳ"] == ("x", True), "mở được → Không lỗi: %s" % r["Sinh viên học kỳ"].get("note"))
    can(kq["Hồ sơ sinh viên"] == ("o", True) and r["Hồ sơ sinh viên"].get("ex") is True and "Object reference" in r["Hồ sơ sinh viên"]["note"], "lỗi EX → Có lỗi: %s" % r["Hồ sơ sinh viên"].get("note"))
    can(kq["Lớp sinh hoạt"] == ("k", True) and "Chưa chọn học kỳ" in r["Lớp sinh hoạt"]["note"], "hiện thông báo → Xem lại: %s" % r["Lớp sinh hoạt"].get("note"))
    can(kq["Quyết định thôi học"] == ("k", True), "không thấy menu → Xem lại: %s" % r["Quyết định thôi học"].get("note"))
    can(kq["Ngành"] == ("o", True) and "tự tắt" in r["Ngành"]["note"], "Edusoft tắt → Có lỗi: %s" % r["Ngành"].get("note"))
    can(r["Danh sách lớp"]["res"] == "x" and not r["Danh sách lớp"].get("auto") and r["Danh sách lớp"]["may"]["res"] == "x", "người đã tick thì giữ, kết quả máy ghi riêng; Edusoft mở lại rồi chạy tiếp")
    can(all(v.get("assignee") for v in r.values()), "máy tick không làm mất phân công")
    can(r["Sinh viên học kỳ"]["may"]["shots"], "có ảnh máy chụp")
    can("res" not in r["Khoa"] or not r["Khoa"]["res"], "menu của người khác không đụng tới")
    b = [json.loads(f.read_text("utf-8")) for f in (tmp / "data/bugs").glob("*.json")]
    can(sorted(x["type"] for x in b) == ["ex", "func"] and all(x.get("releaseItemId") and "Hồ sơ" in x["menu"] for x in b), "ghi 2 lỗi vào trang Lỗi, gắn đúng menu")
    # --- xác nhận / sửa kết quả máy
    pg.click("[data-rlact=mayxn]")
    pg.wait_for_timeout(1000)
    pg.click('[data-rlres="%s:x"]' % ma(tmp, "Sinh viên / Hồ sơ / Ngành"))
    pg.wait_for_timeout(1200)
    r = {k.split(" / ")[-1]: v["r1"] for k, v in items().items()}
    can(r["Sinh viên học kỳ"]["auto"] is False and r["Sinh viên học kỳ"]["res"] == "x", "xác nhận một loạt")
    b = {json.loads(f.read_text("utf-8"))["type"]: json.loads(f.read_text("utf-8")) for f in (tmp / "data/bugs").glob("*.json")}
    can(r["Ngành"]["res"] == "x" and r["Ngành"]["assignee"] == "Minh" and b["func"]["status"] == "invalid" and b["ex"]["status"] == "open", "người test sửa lại thành Không lỗi, lỗi máy ghi thành Không phải lỗi")
    if len(sys.argv) > 1:
        for d in pg.query_selector_all("details.mgroup"):
            d.evaluate("d=>{d.open=true}")
        pg.screenshot(path=sys.argv[1])
        pg.click("[data-rlact=may]")
        pg.evaluate("document.querySelector('.rl-mayp').scrollIntoView()")
        pg.screenshot(path=sys.argv[1].replace(".png", "-2.png"))
    # --- Netweb
    pg.evaluate("document.querySelector('#nv-scenarios-netweb').click()")
    pg.click("[data-rlact=may]")
    pg.click("[data-rlact=maygo]")
    chay(pg, gui, kit, 2)
    r = {k: v["r1"] for k, v in items().items() if v["product"] == "netweb"}
    lay = lambda t: next(v for k, v in r.items() if t in k)
    can(lay("Xem học phí")["res"] == "o" and "500" in lay("Xem học phí")["note"], "web: API lỗi 500 → Có lỗi: %s" % lay("Xem học phí").get("note"))
    can(lay("Rút môn học")["res"] == "k" and "#/home" in lay("Rút môn học")["note"], "web: trang tự chuyển đi → Xem lại: %s" % lay("Rút môn học").get("note"))
    can(lay("tốt nghiệp")["res"] == "x", "web: trang mở được → Không lỗi: %s" % lay("tốt nghiệp").get("note"))
    can(lay("mật khẩu")["res"] == "k" and "tay" in lay("mật khẩu")["note"], "web: trang mật khẩu máy không làm: %s" % lay("mật khẩu").get("note"))
    can(not js, "trang không lỗi JS %s" % js[:3])


def ma(tmp, menu):
    return next(f.stem for f in (tmp / "data/releaseItems").glob("*.json") if json.loads(f.read_text("utf-8"))["menu"] == menu)


def chay(pg, gui, kit, n):
    """Chạy đúng kịch bản trang vừa gửi bằng kit thật, rồi để trang tự lấy kết quả."""
    for _ in range(50):
        if len(gui) >= n:
            break
        pg.wait_for_timeout(200)
    can(len(gui) == n, "trang gửi lệnh tới máy test")
    pl = gui[-1]["payload"]
    aqrun.BASE, aqrun.CFG = kit, dict(pl["config"], runnerId="minh")
    aqrun.con_show = lambda *a: None
    aqrun.web_mk, aqrun.Web.dang_nhap = (lambda *a: "x"), (lambda self, *a: {"ok": True, "loi": ""})      # đăng nhập web thử riêng ở thu_web.py
    for f in ("show", "begin", "at", "finish", "hidden", "unslide"):
        setattr(aqrun.CAP, f, lambda *a, **k: None)
    aqrun.time.sleep, ngu = (lambda s: ngu(min(s, 0.05))), time.sleep
    try:
        for code in pl["run"]["codes"]:
            sc = json.loads(pl["files"]["scenarios/%s.json" % code])
            es = EduGia()
            r = aqrun.Run(sc, es)
            r.dang_nhap_lai = lambda: es.__dict__.update(song=True, tab=["Hệ thống", "Sinh viên"], cs=[])
            r.ask_manual = lambda *a: "ok"
            r.dump = lambda *a: None
            es.main.rectangle = lambda: None
            if not sc.get("noEdusoft"):
                r.shot = lambda ten, r=r: ((r.dir / (ten + ".png")).write_bytes(PNG), ten + ".png")[1]
            t = threading.Thread(target=r.execute)              # Playwright của kit chạy ở luồng riêng
            t.start()
            t.join(180)
            if not sc.get("noEdusoft"):
                can(all(t0 == ["Hệ thống", "Sinh viên"] for _, t0 in es.mo), "mỗi menu xong thì tắt màn hình của nó trước khi mở menu sau")
    finally:
        aqrun.time.sleep = ngu
    pg.evaluate("document.querySelector('[data-page=runner]').click()")
    pg.click("button[data-br=sync]")
    pg.wait_for_timeout(2500)
    pg.evaluate("document.querySelector('#nv-scenarios-%s').click()" % ("edusoft" if n == 1 else "netweb"))
    pg.wait_for_timeout(500)


if __name__ == "__main__":
    sys.exit(main())
