# -*- coding: utf-8 -*-
"""Thử chế độ Antigravity tự test từ đầu đến cuối với `agy` GIẢ và Edusoft GIẢ: agy → aq_mcp.py (stdio) → server /api/mcp-lai → cổng của bộ test (Lai) → màn hình giả.
Kiểm: che dữ liệu cá nhân, hỏi quyền nút đổi dữ liệu, không nhận kết luận Đạt thiếu căn cứ, chặn lệnh lạ, lượt hỏng thì trả về cách chạy thường, báo cáo Word.
Không gọi Antigravity thật, không ra mạng.   python tools/thu_agy_lai.py"""
import io, json, os, stat, struct, sys, tempfile, threading, time, types, urllib.error, urllib.request, zipfile, zlib
import xml.dom.minidom
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
if os.name == "nt":
    print("Bỏ qua (agy giả là script Linux)")
    sys.exit(0)
for m in ("pywinauto", "pywinauto.timings", "PIL"):
    sys.modules.setdefault(m, types.ModuleType(m))
sys.modules["pywinauto"].Application = sys.modules["pywinauto"].Desktop = object
sys.modules["pywinauto"].keyboard = types.SimpleNamespace(send_keys=lambda *a, **k: None)
sys.modules["pywinauto.timings"].TimeoutError = TimeoutError
sys.modules["PIL"].ImageGrab = None
sys.path[:0] = [str(ROOT), str(ROOT / "kit")]
import agy, agy_lai, aqrun, bao_cao, server as S  # noqa: E402

LOI, N = [], [0]


def dung(ten, ok, them=""):
    N[0] += 1
    if not ok:
        LOI.append("%s %s" % (ten, them))


D = Path(tempfile.mkdtemp())
kit = D / "kit"
kit.mkdir()
aqrun.BASE = kit

# ---------- Edusoft giả: một lưới 2 sinh viên, ô Ghi chú, nút Lưu / Lọc / Xóa / Đăng xuất
TT = {"ghichu": "cũ", "luu": 0, "xoa": 0, "status": "", "hop": None, "ex": False}
SV = [("2411000001", "Nguyễn Văn Mẫu", "D25A"), ("2411000002", "Trần Thị Thử", "D25B")]


def nd(ct, ten, aid="", val="", rect=(10, 200, 60, 220), en=True):
    n = aqrun.Node(None, ct, ten, aid, "", rect, False, val, en)
    n._w = types.SimpleNamespace(nd=n)
    return n


def quet(root):
    if root.handle == 2:
        return [nd("Text", "Bạn có chắc chắn muốn xóa dòng này?"), nd("Button", "Có"), nd("Button", "Không")]
    l = [nd("TabItem", "Danh mục lớp", rect=(110, 100, 200, 115)), nd("Button", "Sinh viên học kỳ", rect=(10, 40, 60, 60)), nd("Button", "Lưu"), nd("Button", "Lọc dữ liệu"), nd("Button", "Xóa"), nd("Button", "Đăng xuất"), nd("Button", "Close", rect=(880, 5, 900, 25)), nd("Button", "Close", "tabX", rect=(200, 102, 212, 114)),
         nd("Edit", "", "txtGhiChu", TT["ghichu"]), nd("Edit", "Mật khẩu", "txtMatKhau", "BiMat#77"), nd("HeaderItem", "Mã SV"), nd("HeaderItem", "Niên khóa"), nd("Text", "Liên hệ mau@truong.edu.vn")]
    for i, (a, b, c) in enumerate(SV):
        for k, (t, v) in enumerate((("Mã SV", a), ("Họ tên", b), ("Lớp", c), ("Niên khóa", "2025-2029"))):
            l.append(nd("DataItem", "%s row %d" % (t, i), val=v, rect=(110 + 50 * k, 300 + 20 * i, 150 + 50 * k, 318 + 20 * i)))
    return l


aqrun.uia_scan = quet


class ES:
    main = types.SimpleNamespace(handle=1, window_text=lambda: "EduSoft.NET", rectangle=lambda: types.SimpleNamespace(top=0))
    ui_map = {"SV / Danh mục lớp": [["Ghi chú", "txtGhiChu"]]}
    last_menu = "SV / Danh mục lớp"

    def roots(self):
        return ([types.SimpleNamespace(handle=2, window_text=lambda: "Xác nhận")] if TT["hop"] else []) + [self.main]

    def mdi_rect(self, nodes):
        return (0, 90, 900, 700)

    def status_msg(self):
        return TT["status"]

    def dialogs(self):
        return [1] if TT["hop"] else []

    def dialog_text(self, d):
        return "Bạn có chắc chắn muốn xóa dòng này?"

    def click(self, w, double=False):
        t = w.nd.name
        if t == "Lưu":
            TT.update(luu=TT["luu"] + 1, status="Lưu dữ liệu thành công")
        elif t == "Xóa":
            TT["xoa"] += 1

    def set_field(self, w, v):
        TT["ghichu"] = v
        return True

    def field_value(self, w):
        return TT["ghichu"]


class RUN:
    def __init__(self, sc):
        self.sc, self.es, self.web, self.notes, self.bugs, self.log = sc, ES(), None, [], [], []
        self.steps = [{"res": "", "shots": [], "note": "", "at": None} for _ in sc["steps"]]
        self.dir, self._pending_shots, self.nguoi = D, [], "ok"

    expand = staticmethod(lambda t: t)

    def say(self, x):
        self.log.append(x)

    def shot(self, ten):
        return ten + ".png"

    def check_ex(self, *a):
        return TT["ex"]

    def ask_manual(self, l, t):
        self.log.append("hỏi người: " + t)
        return self.nguoi

    def ask_error(self, *a):
        pass

    def do_actions(self, acts, label):
        if acts[0].startswith("expect:") and "Niên khóa" not in acts[0]:
            raise LookupError("Không thấy chữ")
        self.log.append("lệnh: " + acts[0])
        return ["xong " + acts[0]]


HOI = []
aqrun.CAP = types.SimpleNamespace(show=lambda *a: None, at=lambda *a: None, ask=lambda k, l, p: HOI.append((k, p)) or TRA_QUYEN[0])
TRA_QUYEN = ["no"]
MUC = [dict(g="repro", t="Mở Danh mục lớp, sửa Ghi chú của SV 2411000001 rồi Lưu", noi="edusoft"), dict(g="check", t="Lưới có cột Niên khóa", noi="edusoft"), dict(g="check", t="Bản in có cột Niên khóa", noi="mau-in")]


def kich_ban(lan):
    return dict(code="ACS-1", tuLai=lan, steps=[m["t"] for m in MUC], nhom=[m["g"] for m in MUC])


# ---------- 1. Lai: từng công cụ (gọi thẳng)
r = RUN(kich_ban("x" * 10))
L = aqrun.Lai(r)


def loi_cua(f, **a):
    try:
        f(a)
        return ""
    except (aqrun.LoiLai, LookupError, RuntimeError) as e:
        return str(e)


m = L.f_xem({})
pt = m["cua_so"][0]["pt"]
ma = {x["t"] or x["nhan"]: x.get("r") for x in pt}
dung("xem: ô có nhãn từ bảng nhãn", "Ghi chú" in ma, ma)
dung("xem: ribbon không lẫn vào màn hình", "Sinh viên học kỳ" not in ma)
dung("xem: menu", any(x["t"] == "Sinh viên học kỳ" for x in L.f_xem({"vung": "menu"})["cua_so"][0]["pt"]))
m = L.f_xem({})
ma = {x["t"] or x["nhan"]: x.get("r") for x in m["cua_so"][0]["pt"]}
dung("xem: mật khẩu không ra", "BiMat" not in json.dumps(m, ensure_ascii=False))
dung("xem: không đưa nút X của cửa sổ chính", not any(x["t"] == "Close" for x in L.f_xem({"vung": "menu"})["cua_so"][0]["pt"]))
m = L.f_xem({})
ma = {x["t"] or x["nhan"]: x.get("r") for x in m["cua_so"][0]["pt"]}
dung("xem: 2 dòng lưới, đủ cột", [len(d["o"]) for d in m["cua_so"][0]["dong"]] == [4, 4])
lam = lambda muc, *l: L.f_lam({"muc": muc, "lenh": list(l)})["da_lam"]
for l, tu in (("bam: @" + ma["Đăng xuất"], "không dùng"), ("nhap: @" + ma["Mật khẩu"] + " = x", "mật khẩu"), ("powershell: dir", "Không có lệnh"), ("key: {ESC}", "Chỉ dùng phím"), ("key: %{F4}", "Chỉ dùng phím"),
              ("bam: @e999", "không còn"), ("click: Thoát", "không dùng"), ("click: Close", "không bấm nút X"), ("tep: ../../a.xlsx", "tên file"), ("type: Mật khẩu = 1", "mật khẩu"), ("type: Ghi chú = [MK1]", "đã che")):
    x = lam(1, l)[0]
    dung("chặn " + l, not x["ok"] and tu in x["loi"], x)
dung("chặn thì không bấm gì", TT["luu"] == TT["xoa"] == 0)
x = lam(1, "bam: @" + ma["Lưu"])[0]
dung("nút Lưu: người test không cho → không bấm", not x["ok"] and TT["luu"] == 0 and HOI[-1][0] == "__quyen__" and HOI[-1][1][1] is True, x)
TRA_QUYEN[0] = "all"
dung("cho suốt lượt → bấm", lam(1, "bam: @" + ma["Lưu"])[0]["ok"] and TT["luu"] == 1)
n = len(HOI)
lam(1, "save: Lưu")
dung("đã cho suốt lượt: Lưu không hỏi nữa", len(HOI) == n)
lam(1, "bam: @" + ma["Xóa"])
dung("Xóa vẫn hỏi, không có nút cho suốt lượt", len(HOI) == n + 1 and HOI[-1][1][1] is False)
n = len(HOI)
dung("Lọc: không hỏi", lam(1, "bam: @" + ma["Lọc dữ liệu"])[0]["ok"] and len(HOI) == n)
TT["hop"] = 1
mh = L.f_xem({})
dung("hộp thoại được đọc trước", mh["cua_so"][0]["loai"] == "phu" and len(mh["cua_so"]) == 1)
TRA_QUYEN[0] = "no"
co = next(x["r"] for x in mh["cua_so"][0]["pt"] if x["t"] == "Có")
dung("bấm Có ở hộp hỏi xóa: phải hỏi", not lam(1, "bam: @" + co)[0]["ok"] and len(HOI) == n + 1)
dung("Enter khi có hộp thoại bị chặn", "bấm đúng nút" in lam(1, "key: {ENTER}")[0]["loi"])
TT["hop"] = None
dung("Đạt không căn cứ bị trả", "cần bang_chung" in loi_cua(L.f_ket_qua, muc=2, ket_luan="dat", thay="Màn hình đúng như yêu cầu"))
dung("căn cứ bịa bị trả", "Không thấy trên màn hình" in loi_cua(L.f_ket_qua, muc=2, ket_luan="dat", thay="Có cột Năm học", bang_chung=["Năm học 2030"]))
dung("chưa đủ mục thì chưa xong", "Còn mục chưa kết luận" in loi_cua(L.f_xong, tom_tat="x"))
L.f_ket_qua(dict(muc=2, ket_luan="loi", thay="Cột Niên khóa trống ở cả hai dòng", bang_chung=["Niên khóa"], mong_doi="Có giá trị"))
dung("lỗi: ghi lỗi kèm ảnh", len(r.bugs) == 1 and r.steps[1]["res"] == "bad" and r.steps[1]["shots"])
L.f_ket_qua(dict(muc=2, ket_luan="dat", thay="Cột Niên khóa có 2025-2029", bang_chung=["2025-2029"]))
dung("sửa kết luận: bỏ lỗi cũ", not r.bugs and r.steps[1]["res"] == "ok")
r2 = RUN(kich_ban("y" * 10))
L2 = aqrun.Lai(r2)
L2.f_lam({"muc": 2, "lenh": ["expect: Niên khóa"]})
L2.f_ket_qua({"muc": 2, "ket_luan": "dat", "thay": "Máy tìm thấy cột"})
dung("lệnh so chạy được là căn cứ", r2.steps[1]["res"] == "ok" and "Máy đã so" in r2.steps[1]["note"])
r2.nguoi = "bad"
L2.f_nho_nguoi({"muc": 3, "viec": "Nhìn bản in có cột Niên khóa không"})
dung("nhờ người: lấy kết luận của người", r2.steps[2]["res"] == "bad")

# ---------- 2. Cả chuỗi: agy giả → aq_mcp → server → bộ test
gia = D / "agy"
gia.write_text('''#!%s
import json,os,re,subprocess,sys
a=sys.argv[1:]; D=%r
if a[:1]==['--version']: print('1.6.4'); sys.exit()
if a[:2]==['login','--status']: sys.exit(0)
kb=open(D+'/kieu').read()
if kb=='loi403': sys.stderr.write('AGY_ERROR: '+json.dumps({'message':'403 PERMISSION_DENIED'})); sys.exit(1)
if kb=='im': print(json.dumps({'status':'SUCCESS','response':'khong thay cong cu'})); sys.exit()
q=json.load(open(a[a.index('--settings')+1])); c=json.load(open('.agents/mcp_config.json'))['mcpServers']['aq-test']
p=subprocess.Popen([c['command']]+c['args'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding='utf-8'); n=[0]; ra=[]
def goi(m,**k):
    n[0]+=1; p.stdin.write(json.dumps({'jsonrpc':'2.0','id':n[0],'method':m,'params':k})+'\\n'); p.stdin.flush(); return json.loads(p.stdout.readline())['result']
def cc(ten,**k):
    r=goi('tools/call',name=ten,arguments=k); t=r['content'][0]['text']; ra.append([ten,k,t,r['isError']]); return t
goi('initialize',protocolVersion='2025-06-18'); tl=[x['name'] for x in goi('tools/list')['tools']]
t=cc('xem'); luu=re.search(r'@(e\\d+) nút "Lưu"',t).group(1); gc=re.search(r'@(e\\d+) ô "Ghi chú"',t).group(1); sv=re.search(r'Mã SV=(\\[\\w+\\])',t).group(1)
cc('lam',muc=1,lenh=['nhap: @%%s = AUTO1'%%gc,'bam: @'+luu,'find_row: %%s @ Mã SV'%%sv])
cc('ket_qua',muc=1,ket_luan='dat',thay='Lưu được, dòng '+sv,bang_chung=['Lưu dữ liệu thành công',sv])
cc('ket_qua',muc=2,ket_luan='dat',thay='Lưới có cột Niên khóa',bang_chung=['Niên khóa'])
cc('ket_qua',muc=3,ket_luan='chua_kiem',thay='Không đọc được bản in')
if kb=='dung':
    open(D+'/bam-dung','w').close()
    import time; time.sleep(1); cc('lam',muc=3,lenh=['bam: @'+luu]); time.sleep(20); cc('xem')
if kb!='dodang': cc('xong',tom_tat='Kiểm 2 mục cho '+sv)
json.dump({'a':a,'q':q,'tl':tl,'ra':ra,'cwd':os.getcwd()},open(D+'/goi.json','w'),ensure_ascii=False)
p.stdin.close(); p.wait()
print(json.dumps({'status':'SUCCESS','response':'Xong.'}))
''' % (sys.executable, str(D)), "utf-8")
gia.chmod(gia.stat().st_mode | stat.S_IXUSR)
agy.tim_agy = lambda: str(gia)
S.LOCAL, S.DATA, S.ASSETS = D / "local", D / "data", D / "data" / "assets"
S.ASSETS.mkdir(parents=True)
S.CFG["kitDir"] = str(kit)
srv = S.ThreadingHTTPServer(("127.0.0.1", 0), S.H)
S.MO["cong"] = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
CASE = "SV Nguyễn Văn Mẫu mã 2411000001, sđt 0912 000 111, nhờ thêm cột Niên khóa ở Danh mục lớp."


def luot(kieu, lan):
    (D / "kieu").write_text(kieu)
    TT.update(ghichu="cũ", luu=0, status="")
    ru = RUN(kich_ban(lan))
    ru.abort = False
    kq = []
    S.k_agy({"act": "lai", "id": "1", "ma": "ACS-1", "lan": lan, "muc": MUC, "text": CASE, "menu": [{"ten": "SV / Danh mục lớp"}]})
    time.sleep(0.3)
    t = threading.Thread(target=lambda: kq.append(aqrun.Lai(ru).chay()), daemon=True)
    t.start()
    for _ in range(200):
        if (D / "bam-dung").exists():                  # người test bấm nút Dừng trên popup / khung xem
            (D / "bam-dung").unlink()
            aqrun.DUNG.set()
        s = S.k_agy({"act": "lai_theo_doi", "id": "1"})
        if s["buoc"] not in ("cho", "lai"):
            break
        time.sleep(0.1)
    t.join(10)
    return ru, (kq or [None])[0], s


TRA_QUYEN[0] = "ok"
ru, kq, s = luot("tot", "a1b2c3d4e5")
g = json.loads((D / "goi.json").read_text("utf-8"))
gui = json.dumps([g["a"], [x[2] for x in g["ra"]]], ensure_ascii=False)
dung("chạy trọn lượt", kq is True and s["buoc"] == "xong" and s["ket_qua"] == ["ok", "ok", "skip"], (kq, s))
dung("không gửi thông tin cá nhân", not [x for x in ("Nguyễn Văn Mẫu", "Trần Thị Thử", "2411000001", "2411000002", "0912", "mau@truong", "BiMat") if x in gui], gui[:1500])
dung("lệnh được đổi lại chữ thật", "lệnh: find_row: 2411000001 @ Mã SV" in ru.log, ru.log)
dung("giá trị đã nhập, đã lưu", TT["ghichu"] == "AUTO1" and TT["luu"] == 1)
dung("căn cứ ghi bằng chữ thật", "2411000001" in ru.steps[0]["note"])
dung("chỉ cho 6 công cụ của bộ test", sorted(g["q"]["permissions"]["allow"]) == sorted("mcp(aq-test/%s)" % x for x in g["tl"]) and "command(*)" in g["q"]["permissions"]["deny"] and len(g["tl"]) == 6)
dung("agy chạy ở thư mục riêng", g["cwd"] == str(D / "local" / "agy" / "lai" / "lam"))
dung("tóm tắt có, đã đổi chữ thật", "2411000001" in s["tom_tat"], s["tom_tat"])
dung("dọn file khoá", not (kit / "lai.json").exists() and not (D / "local/agy/lai/ket-noi/mcp.json").exists())
try:
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/api/mcp-lai" % S.MO["cong"], data=b"{}", method="POST", headers={"X-AQ": "1", "Authorization": "Bearer ", "Content-Type": "application/json"}), timeout=5)
    dung("hết lượt: token hết hiệu lực", False)
except urllib.error.HTTPError as e:
    dung("hết lượt: token hết hiệu lực", e.code == 401, e.code)
ru, kq, s = luot("dodang", "b1b2c3d4e5")
dung("agy quên gọi xong: vẫn kết thúc", kq is True and s["buoc"] == "xong" and s["ket_qua"] == ["ok", "ok", "skip"], (kq, s))
ru, kq, s = luot("im", "c1b2c3d4e5")
dung("agy không gọi công cụ: báo rõ, bộ test chạy thường", kq is False and s["buoc"] == "loi" and "Trust" in s["loi"], (kq, s))
ru, kq, s = luot("loi403", "d1b2c3d4e5")
dung("403: dừng, bộ test chạy thường", kq is False and "từ chối tài khoản" in s["loi"], (kq, s))
t0 = time.time()
ru, kq, s = luot("dung", "e1b2c3d4e5")
dung("bấm Dừng: bộ test dừng cả lượt, không làm thêm lệnh nào", kq is True and ru.abort and TT["luu"] == 1, (kq, TT))
dung("bấm Dừng: agy được tắt ngay", s["buoc"] == "loi" and s["loi"] in ("Đã dừng.", "Bộ test đã dừng.") and time.time() - t0 < 15, (s, time.time() - t0))
aqrun.DUNG.clear()
S.k_agy({"act": "lai", "id": "1", "ma": "ACS-1", "lan": "f1b2c3d4e5", "muc": MUC, "text": CASE, "menu": []})
(kit / "lai.json").write_text(json.dumps({"ma": "ACS-1", "lan": "f1b2c3d4e5", "loi": "Chưa chạy: sai mật khẩu"}), "utf-8")
time.sleep(1.5)
s = S.k_agy({"act": "lai_theo_doi", "id": "1"})
dung("bộ test không đăng nhập được: app thôi chờ, nêu lý do", s["buoc"] == "loi" and s["loi"] == "Chưa chạy: sai mật khẩu", s)
e = aqrun.Edusoft()
e.exe, e.dialog_text, e.kill = "D:/x/Edusoft.NET.exe", lambda w: "EduSoft đang mở, đóng tự động?", lambda: HOI.append("đóng bản của bộ test")
e.hoi_dong(1)
dung("không có Edusoft của người dùng: hộp hỏi đó không liên quan", HOI[-1] != "đóng bản của bộ test")
e.cua_nguoi = {77}
try:
    e.hoi_dong(1)
    dung("người dùng đang mở cùng bản: phải dừng", False)
except RuntimeError as x:
    dung("người dùng đang mở cùng bản: dừng và báo, không trả lời Có", "đóng cửa sổ đó" in str(x) and HOI[-1] == "đóng bản của bộ test")
aqrun.DUNG.set()
for ten, goi in (("lệnh kịch bản", lambda: aqrun.Run.do_actions(types.SimpleNamespace(es=types.SimpleNamespace(), expand=str), ["wait: 1"])), ("chờ đăng nhập", lambda: aqrun.Edusoft.wait_main(None, 5))):
    try:
        goi()
        dung("đã bấm Dừng mà vẫn chạy " + ten, False)
    except aqrun.DungTest:
        dung("dừng ở " + ten, True)
c = aqrun.Caption()
c.root = True
c.bao_dung = lambda: HOI.append("báo sang bộ test ẩn")
threading.Timer(0.3, c.dung).start()
dung("Dừng lúc đang hỏi người test: câu hỏi tự đóng", c.ask("__err__", "", "") == {"stop": True} and HOI[-1] == "báo sang bộ test ẩn")
aqrun.DUNG.clear()

# ---------- 3. Báo cáo Word
png = b"\x89PNG\r\n\x1a\n" + b"".join(struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d)) for k, d in ((b"IHDR", struct.pack(">IIBBBBB", 40, 20, 8, 2, 0, 0, 0)), (b"IDAT", zlib.compress(b"".join(b"\0" + b"\x2b\x58\x98" * 40 for _ in range(20)))), (b"IEND", b"")))
(S.ASSETS / ("a" * 32 + ".png")).write_bytes(png)
mk = lambda *k: [dict(g=a, t="Mục <%s> & \x01" % i, noi="edusoft", res=b, note="n", lam=["menu: A / B"], shots=["a" * 32, "../../x"]) for i, (a, b) in enumerate(k)]
for v, k in (("ĐẠT", [("repro", "ok"), ("check", "ok")]), ("ĐẠT MỘT PHẦN", [("check", "ok"), ("check", "skip")]), ("ĐẠT MỘT PHẦN", [("check", "ok"), ("reg", "")]), ("KHÔNG ĐẠT", [("check", "ok"), ("check", "bad")]), ("CHƯA ĐỦ CĂN CỨ", [("repro", "ok"), ("check", "skip")])):
    dung("kết luận " + v, bao_cao.ket_luan(mk(*k))[0] == v, bao_cao.ket_luan(mk(*k)))
b = S.base64.b64decode(S.k_bao_cao({"doc": {"ma": "1", "tieu_de": "Thử", "thong_tin": [["Trường", "ABC"]], "muc": mk(("repro", "ok"), ("check", "ok"), ("check", "skip")), "tom_tat": "Xong", "hoi": ["Hỏi BA"], "lai": True}})["data"])
z = zipfile.ZipFile(io.BytesIO(b))
for f in z.namelist():
    if f.endswith((".xml", ".rels")):
        xml.dom.minidom.parseString(z.read(f))
dung("báo cáo có ảnh", sum(x.startswith("word/media/") for x in z.namelist()) == 3)
if "--ra" in sys.argv:
    Path(sys.argv[sys.argv.index("--ra") + 1]).write_bytes(b)
srv.shutdown()
print("Antigravity tự test: %d kiểm, %d lỗi" % (N[0], len(LOI)))
for x in LOI:
    print(" -", x)
sys.exit(1 if LOI else 0)
