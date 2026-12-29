# -*- coding: utf-8 -*-
"""Thử đối chiếu số liệu web với CSDL test (kit/aqrun.py: DoiChieu, dc_so, csdl_ok, csdl_chay).
  python tools/thu_csdl.py             so sánh + chọn điều kiện + (có Playwright) trang giả gọi API, CSDL = SQLite
  python tools/thu_csdl.py --windows   chạy PowerShell + SqlClient thật trên SQL Server LocalDB (CI Windows)"""
import http.server, json, os, re, sqlite3, subprocess, sys, tempfile, threading, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.stdout.reconfigure(encoding="utf-8")
if not os.environ.get("AQ_BROWSER") and Path("/opt/pw-browsers/chromium").exists():
    os.environ["AQ_BROWSER"] = "/opt/pw-browsers/chromium"
os.environ["AQ_WEB_AN"] = "1"
TMP = Path(tempfile.mkdtemp())
os.environ["AQ_BASE"] = str(TMP)
for m in ("pywinauto", "pywinauto.timings", "PIL"):
    sys.modules.setdefault(m, types.ModuleType(m))
sys.modules["pywinauto"].Application = sys.modules["pywinauto"].Desktop = object
sys.modules["pywinauto"].keyboard = types.SimpleNamespace(send_keys=lambda *a, **k: None)
sys.modules["pywinauto.timings"].TimeoutError = TimeoutError
sys.modules["PIL"].ImageGrab = None
sys.path.insert(0, str(ROOT / "kit"))
import aqrun  # noqa: E402

LOI = []


def dung(ten, dk, them=""):
    print(("  đạt  " if dk else "  SAI  ") + ten + ("" if dk else " → %s" % (them,)))
    if not dk:
        LOI.append(ten)


class Kho:                                       # thay Windows Credential Manager
    def __init__(self):
        self.d = {}

    def get_password(self, k, u):
        return self.d.get((k, u))

    def set_password(self, k, u, p):
        self.d[(k, u)] = p


SQL = ("SELECT TOP 200 dk.[NHHK] AS [hoc_ky],\n       mh.[MaMH] AS [ma_mon],\n       mh.[TenMH],\n       dk.[Diem] AS [diem],\n       dk.[NgayThi] AS [ngay_thi]\nFROM MKQDK dk\n"
       "JOIN KDMMH mh ON dk.[IDMH] = mh.[IDMH]\nWHERE dk.[IDSV] = @IDSV\n  AND dk.[NHHK] = @nhhk\n  AND dk.[TrangThai] = @kyHieu")
API = {"loai": "netweb-api", "api": {
    "api/srm/w-locdsdiem": {"ng": {"nhhk": "body:filter.hoc_ky"}, "doi": {"tenmh": ["ten_mon"]}, "cau": [{"sql": SQL, "bang": ["MKQDK", "KDMMH"]}]},
    "api/srm/w-xau": {"ng": {}, "doi": {}, "cau": [{"sql": "SELECT 1; DROP TABLE SDMSV", "bang": ["SDMSV"]}]}}}
TAO = ["CREATE TABLE SDMSV(IDSV bigint, MaSV varchar(20))", "CREATE TABLE KDMMH(IDMH int, MaMH varchar(20), TenMH varchar(100))", "CREATE TABLE KToHoc(IDToHoc int)", "CREATE TABLE NDMNV(IDNV bigint, MaNV varchar(20))",
       "CREATE TABLE MKQDK(IDSV bigint, IDMH int, NHHK int, Diem float, NgayThi datetime, TrangThai int)",
       "INSERT INTO SDMSV VALUES(-5183792393383320145,'TEST_SV')", "INSERT INTO NDMNV VALUES(77,'TEST_GV')", "INSERT INTO KDMMH VALUES(1,'TEST_M1','Toan'),(2,'TEST_M2','Ly'),(3,'TEST_M3','Hoa')",
       "INSERT INTO MKQDK VALUES(-5183792393383320145,1,20261,7.5,'2026-12-01T00:00:00',0),(-5183792393383320145,2,20261,8,NULL,0),(-5183792393383320145,3,20261,4,NULL,1),(-5183792393383320145,1,20252,9,NULL,0)"]


def trang(diem1, **k):
    m = [{"ma_mon": "TEST_M1", "ten_mon": "Toan", "diem": diem1, "ngay_thi": "01/12/2026"}, {"ma_mon": "TEST_M2", "ten_mon": "Ly", "diem": "8.0", "ngay_thi": ""}]
    m[1].update(k)
    return {"data": {"total_items": 1, "ds_hoc_ky": [{"hoc_ky": 20261, "ds_mon": m}]}, "result": True}


def so_sanh():
    ok = aqrun.csdl_ok
    dung("chỉ nhận SELECT", ok(SQL) and ok("SELECT a.[Update] FROM X a WHERE a.B = N'drop; --' /* set */"))
    dung("chặn câu ghi / nhiều câu", not any(map(ok, ("DELETE FROM X", "SELECT 1; DELETE FROM X", "SELECT * INTO Y FROM X", "SELECT 1 -- x", "EXEC sp_who", "WITH a AS (SELECT 1) DELETE FROM a", "SELECT * FROM OPENROWSET('a','b','c')"))))
    g = aqrun.dc_gt
    dung("cùng giá trị khác cách ghi", g("7.50") == g(7.5) == "7.5" and g("01/12/2026") == g("2026-12-01T00:00:00") and g(True) == g("1") and g(None) == g(" ") == "" and g("0105") == "0105" and g("100") == "100" and g(-0.5) == "-0.5")
    dung("ID dài giữ nguyên chữ số", g("-5183792393383320145") != g("-5183792393383320146"))
    kq = {"cot": ["hoc_ky", "ma_mon", "TenMH", "diem", "ngay_thi"], "dong": [["20261", "TEST_M1", "Toan", "7.5", "2026-12-01T00:00:00"], ["20261", "TEST_M2", "Ly", "8", None], ["20252", "TEST_M1", "Toan", "9", None]], "loi": ""}
    s = lambda j: aqrun.dc_so(next(v for k, v in aqrun.dc_dong(j).items() if k.endswith("ds_mon")), kq, {"tenmh": ["ten_mon"]})      # noqa: E731
    a = s(trang("7.50"))
    dung("khớp đủ dòng, web ít dòng hơn CSDL vẫn khớp", a["khop"] == 2 and not a["lech"] and not a["thieu"] and "ten_mon" in a["cot"], a)
    a = s(trang("7.0"))
    dung("lệch một ô nêu đúng dòng, cột", a["khop"] == 1 and a["lech"] == [{"dong": "hoc_ky=20261, ma_mon=TEST_M1", "cot": "diem", "web": "7", "csdl": "7.5"}], a)
    a = s(trang(""))
    dung("web để trống: không tính là lệch", a["khop"] == 2 and a["an"] == 1, a)
    a = s(trang("7.5", ma_mon="TEST_LA"))
    dung("dòng có trên web, không có trong CSDL", len(a["thieu"]) == 1, a)
    dung("không đủ cột chung → không so", aqrun.dc_so([{"ten": "a", "ma_mon": "x"}], kq, {}) is None)


def gia(cf, mk, cau):
    """Thay SQL Server bằng SQLite (cùng dạng trả về của csdl_chay)."""
    gia.mk, gia.cau = mk, gia.cau + [c for c, _ in cau]
    out = []
    for q, ts in cau:
        try:
            c = gia.db.execute(aqrun.re.sub(r"TOP \d+ |N(?=')", "", q), {a: (int(b) if aqrun.re.fullmatch(r"-?\d+", str(b)) else b) for a, b in ts})
            out.append({"cot": [x[0] for x in c.description], "dong": [[None if v is None else str(v) for v in d] for d in c.fetchall()], "loi": ""})
        except sqlite3.Error as e:
            out.append({"cot": [], "dong": [], "loi": str(e)})
    return out


def tren_web():
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("Bỏ qua phần trên trình duyệt (máy này chưa có Playwright)")
        return
    diem = {"v": "7.50"}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def ra(self, b, k):
            self.send_response(200)
            self.send_header("Content-Type", k + "; charset=utf-8")
            self.end_headers()
            self.wfile.write(b.encode())

        def do_GET(self):
            self.ra("<!doctype html><meta charset=utf-8><title>Xem điểm</title><a href=#>A</a><a href=#>B</a><button onclick='tai()'>Tải lại</button><table><tbody id=t></table><script>function tai(){fetch('api/srm/w-locdsdiem',{method:'POST',"
                    "body:JSON.stringify({filter:{hoc_ky:20261}})}).then(r=>r.json()).then(j=>{t.innerHTML=j.data.ds_hoc_ky[0].ds_mon.map(x=>'<tr><td>'+x.ma_mon+'<td>'+x.diem).join('')});fetch('api/srm/w-xau',{method:'POST',body:'{}'})}tai()</script>", "text/html")

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.ra(json.dumps(trang(diem["v"])), "application/json")
    sv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=sv.serve_forever, daemon=True).start()
    goc = "http://127.0.0.1:%d/dhxx.netweb/" % sv.server_port
    gia.db, gia.cau = sqlite3.connect(":memory:"), []
    for x in TAO:
        gia.db.execute(x)
    aqrun.csdl_chay, aqrun.keyring = gia, Kho()
    cf = {"server": "may", "db": "TEST", "user": "chidoc", "web": goc, "bat": True, "thu": {"ok": True}}
    aqrun.csdl_mk(cf, "mk-gia")
    aqrun.web_mk(goc.split("/")[2], "TEST_SV", "x")
    (TMP / "netweb-api.json").write_text(json.dumps(API), "utf-8")

    def lan(cf, ma="TEST_SV"):
        (TMP / "csdl.json").write_text(json.dumps(cf), "utf-8")
        r = aqrun.Run.__new__(aqrun.Run)
        r.sc, r.dir = {"code": "THU", "webUrl": goc, "webTk": {"sv": ma, "dung": "sv"}}, TMP
        r.web = aqrun.Web(goc)
        r.web.start()
        r.web.mo(goc)
        return r
    r = lan(cf)
    try:
        ghi, ly = r.dc_buoc(None, "Bước 1")
        dung("trang khớp CSDL", ghi == "Đối chiếu CSDL: 2/2 dòng khớp" and not ly, (ghi, ly))
        dung("câu SQL: điền SV + học kỳ, bỏ điều kiện chưa biết", "@IDSV" in gia.cau[-1] and "@nhhk" in gia.cau[-1] and "@kyHieu" not in gia.cau[-1], gia.cau[-1])
        dung("câu lạ trong bản đồ không được chạy", not any("DROP" in c for c in gia.cau))
        dung("không có gì mới thì không so lại", r.dc_buoc(None, "Bước 1") == ("", ""))
        diem["v"] = "9.9"
        r.web.page.click("button")
        r.web.cho_yen(3)
        ghi, _ = r.dc_buoc(None, "Bước 2")
        dung("sai số liệu → cảnh báo nêu cột, giá trị", ghi.startswith("⚠") and 'web "9.9", CSDL "7.5"' in ghi, ghi)
        r.web.page.click("button")
        r.web.cho_yen(3)
        try:
            r.web_verb("web_db", "")
            dung("web_db: lệch → bước Lỗi", False)
        except RuntimeError as e:
            dung("web_db: lệch → bước Lỗi", "lệch 1 chỗ" in str(e), e)
        csv = (TMP / "doi-chieu-csdl.csv").read_text("utf-8-sig")
        dung("ghi file doi-chieu-csdl.csv, không có mật khẩu", "LỆCH" in csv and "mk-gia" not in csv)
    finally:
        r.web.dong()
    for ten, c, ma, mong in (("CSDL khai cho trang khác → không so", dict(cf, web="http://127.0.0.1:9/khac.netweb"), "TEST_SV", "không phải trang đang test"),
                             ("tài khoản không có trong CSDL → báo nối nhầm", cf, "TEST_LA", "nối nhầm CSDL")):
        aqrun.web_mk(goc.split("/")[2], ma, "x")
        r = lan(c, ma)
        try:
            ghi, ly = r.dc_buoc(None, "Bước", "", True)
            dung(ten, not ghi and mong in ly, (ghi, ly))
        finally:
            r.web.dong()
    sv.shutdown()


def windows():
    may, db = r"(localdb)\MSSQLLocalDB", "AQ_THU_CSDL"
    ps = lambda t: subprocess.run(["powershell", "-NoProfile", "-Command", t], capture_output=True, text=True, timeout=180)      # noqa: E731
    subprocess.run(["sqllocaldb", "start", "MSSQLLocalDB"], capture_output=True, timeout=180)
    p = ps("$ErrorActionPreference='Stop';$c=New-Object Data.SqlClient.SqlConnection 'Server=%s;Integrated Security=true;Connect Timeout=60';$c.Open();foreach($q in @('CREATE DATABASE %s','USE %s',%s)){$m=$c.CreateCommand();$m.CommandText=$q;[void]$m.ExecuteNonQuery()};$c.Close()"
           % (may, db, db, ",".join("'" + x.replace("'", "''") + "'" for x in TAO)))
    print(p.stdout, p.stderr)
    aqrun.keyring = Kho()
    cf = {"server": may, "db": db, "win": True}
    d = aqrun.csdl_chay(cf, "", [(SQL.replace("\n  AND dk.[TrangThai] = @kyHieu", ""), [("IDSV", "-5183792393383320145"), ("nhhk", 20261)]), ("SELECT x FROM KhongCo", []), ("SELECT N'Tiếng Việt' AS chu, CAST(1 AS bit) AS b, CAST(7.5 AS decimal(9,2)) AS s", [])])
    dung("SQL Server: tham số, cột, NULL, ngày", d[0]["cot"] == ["hoc_ky", "ma_mon", "TenMH", "diem", "ngay_thi"] and ["20261", "TEST_M1", "Toan", "7.5", "2026-12-01T00:00:00"] in d[0]["dong"] and len(d[0]["dong"]) == 3 and any(x[4] is None for x in d[0]["dong"]), d[0])
    dung("câu lỗi không làm hỏng câu khác", d[1]["loi"] and d[2]["dong"] == [["Tiếng Việt", "True", "7.50"]], d[1:])
    d = aqrun.csdl_chay(cf, "", [("UPDATE SDMSV SET MaSV = 'HONG'", [])])
    dung("lỡ có câu ghi thì cũng bị huỷ (ROLLBACK)", aqrun.csdl_chay(cf, "", [("SELECT MaSV FROM SDMSV", [])])[0]["dong"] == [["TEST_SV"]])

    def thu(o):
        e = dict(os.environ, PYTHONIOENCODING="utf-8")
        q = subprocess.run([sys.executable, str(ROOT / "kit" / "aqrun.py"), "--csdl-thu"], input=json.dumps(o) + "\n", capture_output=True, text=True, encoding="utf-8", env=e, timeout=150)
        print(q.stdout[-400:], q.stderr[-400:])
        return next(json.loads(x[3:]) for x in q.stdout.splitlines() if x.startswith("KQ "))
    a = thu(cf)
    dung("--csdl-thu nối được, báo tài khoản có quyền ghi", a["ok"] and a["ghi"], a)
    a = thu({"server": may, "db": db, "user": "khong_co", "mk": "Sai-123"})
    dung("tài khoản SQL sai → câu báo dễ hiểu", not a["ok"] and "Sai tài khoản" in a["loi"] and "Sai-123" not in a["loi"], a)
    ds = [thu({"server": may, "db": "KHONG_CO_DB", "win": True}) for _ in range(5)]          # 29/12: từng có lúc báo nhầm "không tới được máy chủ" khi máy chậm
    dung("sai tên CSDL (5 lần)", all(not a["ok"] and "không vào được CSDL" in a["loi"] for a in ds), ds)
    a = thu({"server": "127.0.0.1,14999", "db": db, "win": True})
    dung("không tới được máy chủ", not a["ok"] and re.search("Không tới được máy chủ|không trả lời kịp", a["loi"]), a)
    # tài khoản SQL chỉ đọc (cách khuyên dùng): nối được, không báo quyền ghi, đọc được, ghi bị SQL Server từ chối
    chay = lambda t: ps("$ErrorActionPreference='Stop';$c=New-Object Data.SqlClient.SqlConnection 'Server=%s;Integrated Security=true';$c.Open();foreach($q in @(%s)){$m=$c.CreateCommand();$m.CommandText=$q;[void]$m.ExecuteNonQuery()};$c.Close()" % (may, ",".join("'" + x.replace("'", "''") + "'" for x in t)))      # noqa: E731
    p = chay(["CREATE LOGIN [aq_thu_doc] WITH PASSWORD = N'Thu;\"x y''-%d', CHECK_POLICY = OFF" % os.getpid(), "USE " + db, "CREATE USER [aq_thu_doc] FOR LOGIN [aq_thu_doc]", "ALTER ROLE [db_datareader] ADD MEMBER [aq_thu_doc]", "ALTER ROLE [db_denydatawriter] ADD MEMBER [aq_thu_doc]"])
    print(p.stdout, p.stderr)
    cd, mk = {"server": may, "db": db, "user": "aq_thu_doc"}, "Thu;\"x y'-%d" % os.getpid()
    a = thu(dict(cd, mk=mk))
    dung("tài khoản SQL chỉ đọc: nối được, không có quyền ghi", a["ok"] and not a["ghi"], a)
    if a["ok"]:
        d = aqrun.csdl_chay(cd, mk, [("SELECT MaSV FROM SDMSV", []), ("UPDATE SDMSV SET MaSV = 'HONG'", [])])
        dung("tài khoản chỉ đọc: đọc được, ghi bị từ chối", d[0]["dong"] == [["TEST_SV"]] and d[1]["loi"], d)
    ps("$c=New-Object Data.SqlClient.SqlConnection 'Server=%s;Integrated Security=true';$c.Open();$m=$c.CreateCommand();$m.CommandText='ALTER DATABASE %s SET SINGLE_USER WITH ROLLBACK IMMEDIATE;DROP DATABASE %s;IF SUSER_ID(''aq_thu_doc'') IS NOT NULL DROP LOGIN [aq_thu_doc]';[void]$m.ExecuteNonQuery()" % (may, db, db))


if __name__ == "__main__":
    so_sanh()
    if "--windows" in sys.argv:
        windows()
    else:
        tren_web()
    print("Đối chiếu CSDL: " + ("SAI %d mục" % len(LOI) if LOI else "OK"))
    sys.exit(bool(LOI))
