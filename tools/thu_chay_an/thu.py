"""Thử chạy ẩn trên Windows (CI): bộ test chạy một "Edusoft giả" trên desktop ẩn, trong khi đo chuột / cửa sổ của người dùng.
  python tools/thu_chay_an/thu.py <thư mục tạm>"""
import ctypes, gc, io, json, os, shutil, subprocess, sys, threading, time
from ctypes import wintypes as W
from pathlib import Path

goc, d = Path(__file__).resolve().parents[2], Path(sys.argv[1]).resolve()
PHAN = {int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "123")}        # CI chạy ba phần song song: 1 thao tác + Antigravity + Dừng, 2 menu release + đăng nhập, 3 giữ Edusoft mở sẵn
shutil.rmtree(d, ignore_errors=True)
shutil.copytree(goc / "kit", d / "kit")
csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
exe = d / "app" / "Edusoft.NET.exe"
exe.parent.mkdir()
subprocess.check_call([str(csc), "/nologo", "/codepage:65001", "/target:winexe", "/out:" + str(exe), str(goc / "tools/thu_chay_an/EdusoftGia.cs")])
(d / "kit/config.json").write_text(json.dumps({"exe": str(exe), "account": "thu01", "openResults": False, "giuEdusoft": False, "demo": {"stepDelay": 0.2, "typePause": 0.01, "actionDelay": 0.1}}), "utf-8")
gc.disable()                                               # nhiều lượt chung một tiến trình: bộ dọn rác hủy cửa sổ Tk của lượt trước từ luồng khác là Tcl dừng cả bài thử (máy thật mỗi lượt một tiến trình)
os.environ["AQ_UPDATED"] = "1"
os.environ["USERPROFILE"] = str(d)                         # file .zip kết quả không rơi vào Tải về của máy
(d / "Downloads").mkdir()
sys.path.insert(0, str(d / "kit"))
sys.argv = ["aqrun.py"]
import aqrun

aqrun.ask_password = lambda *a, **k: "Mk@Thu 9"
aqrun.input = lambda *a: ""                                 # không chờ Enter trên CI

def do_lenh():
    """Đo từng cách gọi lệnh của nút vẽ (nút không làm gì) mất bao lâu – để biết chậm ở đâu khi chạy ẩn chậm."""
    (exe.parent / "cach-nut.txt").write_text("khong", "utf-8")
    es = aqrun.Edusoft()
    es.launch()
    es.wait_login()
    b = es.login_button()
    for ten, f in (("quét khung", lambda: es.login.descendants()), ("mặc định", lambda: aqrun.Nen.mau_msaa(b).DoDefaultAction()), ("Invoke", lambda: b.iface_invoke.Invoke()),
                   ("mặc định, luồng riêng", lambda: aqrun.Nen.goi_lenh(b, "Mac dinh", 8)), ("Invoke, luồng riêng", lambda: aqrun.Nen.goi_lenh(b, "Invoke", 8))):
        t = time.time()
        try:
            r = f()
        except Exception as e:
            r = "lỗi %s" % str(e)[:150]
        print("ĐO LỆNH %s: %.2f giây %s" % (ten, time.time() - t, r if isinstance(r, (str, tuple)) else ""))
    es.kill()
    (exe.parent / "cach-nut.txt").unlink()


try:
    do_lenh()
except Exception as e:
    print("ĐO LỆNH lỗi:", e)

# --- người dùng đang làm việc khác: một cửa sổ có ô chữ đang được chọn
u = ctypes.windll.user32
nd = subprocess.Popen([sys.executable, "-c", """
import tkinter as tk
r=tk.Tk();r.title('NGUOI DUNG');r.geometry('300x120+40+40');e=tk.Entry(r);e.pack();r.update();r.focus_force();e.focus_set()
e.bind('<Key>',lambda v:open('phim-nguoi-dung.txt','a').write(repr(v.keysym)+'\\n'));r.bind('<Button>',lambda v:open('phim-nguoi-dung.txt','a').write('chuot\\n'));r.mainloop()"""], cwd=str(d))
time.sleep(3)
u.SetCursorPos(333, 222)


def truoc():
    h = u.GetForegroundWindow()
    b = ctypes.create_unicode_buffer(200)
    u.GetWindowTextW(h, b, 200)
    return h, b.value


for _ in range(10):                                        # máy CI đôi khi để cửa sổ của chính nó nằm trước từ đầu → thu nhỏ, đưa cửa sổ người dùng lên rồi mới đo
    if truoc()[1] == "NGUOI DUNG":
        break
    print("Đang nằm trước:", truoc()[1])
    u.ShowWindow(truoc()[0], 6)
    u.SetForegroundWindow(u.FindWindowW(None, "NGUOI DUNG"))
    time.sleep(0.5)
print("Cửa sổ trước khi đo:", truoc()[1])
do = {"chuot": set(), "cua_so": {}, "dung": False}


def canh():
    while not do["dung"]:
        p = W.POINT()
        u.GetCursorPos(ctypes.byref(p))
        do["chuot"].add((p.x, p.y))
        h = u.GetForegroundWindow()
        b = ctypes.create_unicode_buffer(200)
        u.GetWindowTextW(h, b, 200)
        if do.get("hoi"):                                  # đang chờ người test làm: khung xem được phép nổi lên
            time.sleep(0.05)
            continue
        do["cua_so"][b.value] = do["cua_so"].get(b.value, 0) + 1
        for ten in ("Edusoft.NET - Đăng nhập", "EduSoft.NET [v2026.12K.1]"):
            if u.FindWindowW(None, ten):
                do["cua_so"]["LỘ RA MÀN HÌNH NGƯỜI DÙNG: " + ten] = 1
        time.sleep(0.05)


# --- bước cần người làm: "người test" bấm vào ô Ghi chú (nền hồng) ngay trong khung xem rồi gõ
xem = {}
goc_init, goc_hinh = aqrun.KhungXem.__init__, aqrun.KhungXem.hinh


def init(self, *a):
    goc_init(self, *a)
    xem["k"] = self


def hinh(self, xy, jpg):
    xem.update(xy=xy, jpg=jpg)
    goc_hinh(self, xy, jpg)


aqrun.KhungXem.__init__, aqrun.KhungXem.hinh = init, hinh
aqrun.KhungXem.RONG_CHINH = 300                              # cửa sổ Edusoft giả nhỏ hơn bản thật


def ask(kind, label, payload):
    from PIL import Image
    print("HỎI:", kind, label, payload)
    if kind != "__step__":
        return {}
    k = xem["k"]
    do["hoi"] = True
    threading.Timer(6, lambda: do.pop("hoi", None)).start()
    time.sleep(1.5)
    im = Image.open(io.BytesIO(xem["jpg"])).convert("RGB")
    im.save(d / "khung-xem.png")
    diem = [(x, y) for y in range(0, im.height, 3) for x in range(0, im.width, 3) if im.getpixel((x, y))[0] > 200 and im.getpixel((x, y))[1] < 80 and im.getpixel((x, y))[2] > 200]
    x, y = diem[len(diem) // 2]

    class E:
        pass
    e = E()
    e.x, e.y = int(x * k.tl) + k.le[0], int(y * k.tl) + k.le[1]
    k.chuot(e)
    time.sleep(0.5)
    for c in ("đã xem ổn", "BackSpace"):
        for ch in ([c] if c == "BackSpace" else c):
            e = E()
            e.keysym, e.char, e.state = (ch, "\b", 0) if ch == "BackSpace" else ("x", ch, 0)
            k.go(e)
    time.sleep(1)
    return "ok"


aqrun.CAP.ask = ask
buoc = [["menu: Sinh viên/ Hồ sơ/ Sinh viên học kỳ", "shot: mo"], ["absent: ZZ99 @ Mã SV", "shot: loc"], ["find_row: SV002 @ Mã SV", "shot: thay"],
        ["key: ^+t", "click: Xem thông báo", "expect_dialog: Đã xem xong", "shot: hop"], ["tay: Gõ ghi chú"], ["click: Lưu", "expect: Đã lưu lần 1", "click: In thử", "expect: Đã in lần 1"], ["close: Sinh viên học kỳ"]]
sc = {"id": "thu-an", "code": "THU-AN", "title": "Thử chạy ẩn", "menu": "Sinh viên/ Hồ sơ/ Sinh viên học kỳ", "scriptReady": True, "altFlows": [], "steps": ["Bước %d" % (i + 1) for i in range(len(buoc))], "auto": buoc}
(d / "kit/scenarios").mkdir(exist_ok=True)
(d / "kit/scenarios/THU-AN.json").write_text(json.dumps(sc, ensure_ascii=False), "utf-8")
threading.Thread(target=canh, daemon=True).start()
t0 = time.time()
kq = aqrun.nen_ngoai(["THU-AN"], "Mk@Thu 9") if 1 in PHAN else None
# --- Antigravity tự test (phía gọi là giả, bộ test + Edusoft giả là thật): đọc màn hình ẩn → làm theo mã phần tử → kết luận
sc2 = {"id": "thu-lai", "code": "THU-LAI", "title": "Thử Antigravity lái", "menu": "", "scriptReady": True, "altFlows": [], "tuLai": "lan00001", "nhom": ["repro", "check", "check"],
       "steps": ["Mở Sinh viên học kỳ, ghi chú", "Lưới có SV002", "Mục để trống"], "auto": [[], [], []]}
(d / "kit/scenarios/THU-LAI.json").write_text(json.dumps(sc2, ensure_ascii=False), "utf-8")
lai = {"ra": [], "loi": ""}


def agy_gia():
    from multiprocessing.connection import Client
    import re
    f = d / "kit/lai.json"
    try:
        for _ in range(240):
            if f.exists():
                break
            time.sleep(0.5)
        kn = json.loads(f.read_text("utf-8"))

        def goi(ten, **a):
            c = Client(("127.0.0.1", kn["cong"]), authkey=bytes.fromhex(kn["khoa"]))
            c.send_bytes(json.dumps({"f": ten, "a": a}).encode("utf-8"))
            r = json.loads(c.recv_bytes().decode("utf-8"))
            c.close()
            lai["ra"].append((ten, a, r))
            print("LAI", ten, json.dumps(a, ensure_ascii=False)[:200], "=>", json.dumps(r, ensure_ascii=False)[:1500], flush=True)
            return r
        goi("lam", muc=1, lenh=["menu: Sinh viên/ Hồ sơ/ Sinh viên học kỳ"])
        m = goi("xem")
        pt = [x for w in m["cua_so"] for x in w["pt"]]
        gc = next(x["r"] for x in pt if x["id"] == "txtGhiChu")
        goi("lam", muc=1, lenh=["nhap: @%s = AUTO lai" % gc])
        tb = next(x["r"] for x in pt if x["t"] == "Xem thông báo")
        goi("lam", muc=1, lenh=["bam: @" + tb, "ok"])
        goi("ket_qua", muc=1, ket_luan="dat", thay="Ô ghi chú nhận chữ", bang_chung=["AUTO lai"])
        lai["bia"] = goi("ket_qua", muc=2, ket_luan="dat", thay="Có dòng SV999 trên lưới", bang_chung=["SV999"])
        goi("ket_qua", muc=2, ket_luan="dat", thay="Có dòng SV002 trên lưới", bang_chung=["SV002"])
        goi("ket_qua", muc=3, ket_luan="chua_kiem", thay="Mục này không có gì để kiểm")
        goi("xong", tom_tat="Xong lượt thử")
    except Exception as e:
        lai["loi"] = repr(e)
        print("LAI LỖI", repr(e), flush=True)


if 1 in PHAN:
    threading.Thread(target=agy_gia, daemon=True).start()
    kq2 = aqrun.nen_ngoai(["THU-LAI"], "Mk@Thu 9")
# --- máy kiểm tra menu release: menu mở được / lỗi EX / hiện thông báo / không có / làm Edusoft tắt / mở được sau khi mở lại
MN = ["Danh sách khoa", "Báo lỗi hệ thống", "Hỏi học kỳ", "Menu không có thật", "Tự đóng chương trình", "Danh sách ngành"]
(d / "kit/scenarios/REL-THU.json").write_text(json.dumps({"id": "rel-thu", "code": "REL-THU", "kind": "release", "title": "Kiểm tra menu release", "menu": "", "altFlows": [], "steps": MN,
    "auto": [["menu: Sinh viên/ Kiểm tra menu/ " + x] for x in MN], "release": {"releaseId": "r", "version": "1", "round": 1, "items": MN}}, ensure_ascii=False), "utf-8")
t_rel = time.time()
kq_rel = aqrun.nen_ngoai(["REL-THU"], "Mk@Thu 9") if 2 in PHAN else None
t_rel = time.time() - t_rel
# --- đăng nhập vướng: sai mật khẩu đã lưu → hỏi lại rồi chạy tiếp; OTP → người test gõ trong khung xem; không ai trả lời được thì nói đúng lý do và đóng Edusoft
(d / "kit/scenarios/THU-DN.json").write_text(json.dumps({"id": "thu-dn", "code": "THU-DN", "title": "Thử đăng nhập vướng", "menu": "", "scriptReady": True, "altFlows": [], "steps": ["Mở"],
                                                         "auto": [["menu: Sinh viên/ Hồ sơ/ Sinh viên học kỳ"]]}, ensure_ascii=False), "utf-8")
cf_goc, dn, mk_that, ask_that, go_that = json.loads((d / "kit/config.json").read_text("utf-8")), {}, aqrun.ask_password, aqrun.CAP.ask, aqrun.go_duoc


def dang_nhap(ten, tk, mk, hoi_lai=""):
    (d / "kit/config.json").write_text(json.dumps(dict(cf_goc, account=tk)), "utf-8")
    aqrun.CFG["account"] = tk
    aqrun.ask_password, aqrun.go_duoc = (lambda *a, **k: hoi_lai), (lambda: True)      # CI không có cửa sổ gõ phím
    t = time.time()
    dn[ten] = (aqrun.nen_ngoai(["THU-DN"], mk), round(time.time() - t), aqrun.cung_ban(str(exe)))
    print("ĐĂNG NHẬP", ten, dn[ten], flush=True)


def dang_nhap_nut(cach):
    """Nút Đăng nhập chỉ nhận một số cách bấm: bộ test phải tự tìm ra cách được, không được thì báo sớm."""
    (exe.parent / "cach-nut.txt").write_text(cach, "utf-8")
    dang_nhap("nut:" + cach, "thu01", "Mk@Thu 9")
    (exe.parent / "cach-nut.txt").unlink()


def ask_otp(kind, label, payload):
    print("HỎI:", kind, label, payload)
    do["hoi"] = True
    time.sleep(1.5)
    k = xem["k"]
    for ch in "123456":
        e = type("E", (), dict(keysym="x", char=ch, state=0))()
        k.go(e)
    time.sleep(0.5)
    k.go(type("E", (), dict(keysym="Return", char="", state=0))())
    time.sleep(1)
    threading.Timer(4, lambda: do.pop("hoi", None)).start()
    dn["hoi_otp"] = payload
    return "ok"


if 2 in PHAN:
    dang_nhap("sai-hoi-lai", "thu-sai", "cu", "Mk@Thu 9")
    dang_nhap("sai-bo-trong", "thu-sai", "cu")
    for c in ("invoke", "chuot", "enter-hut,invoke", "khong"):
        dang_nhap_nut(c)
    aqrun.CAP.ask = ask_otp
    dang_nhap("otp", "thu-otp", "Mk@Thu 9")
    aqrun.CAP.ask, aqrun.ask_password, aqrun.go_duoc = ask_that, mk_that, go_that
    (d / "kit/config.json").write_text(json.dumps(cf_goc), "utf-8")
    aqrun.CFG["account"] = cf_goc["account"]
# --- bấm Dừng ngay trên khung xem khi bước 2 đang chờ 90 giây: dừng ngay, bước 3 và kịch bản sau không chạy
for ma in ("THU-DUNG", "THU-DUNG2"):
    (d / ("kit/scenarios/%s.json" % ma)).write_text(json.dumps({"id": ma.lower(), "code": ma, "title": "Thử nút Dừng", "menu": "", "scriptReady": True, "altFlows": [], "steps": ["Mở", "Chờ lâu", "Sau khi dừng"],
                                                              "auto": [["menu: Sinh viên/ Hồ sơ/ Sinh viên học kỳ"], ["wait: 90"], ["shot: khong-duoc-chay"]]}, ensure_ascii=False), "utf-8")


def bam_dung():
    for _ in range(240):
        if aqrun.CAP.st["code"] == "THU-DUNG" and aqrun.CAP.st["cur"] == ("step", 1):
            break
        time.sleep(0.5)
    time.sleep(2)
    k = xem["k"]                                               # người test kéo khung xem dẹt ra: khung tự khít theo hình, không thừa khoảng đen
    aqrun.CAP.q.put(("__call__", lambda: k.hinh(xem["xy"], xem["jpg"])))
    aqrun.CAP.q.put(("__call__", lambda: k.w.geometry("900x290+20+20")))
    time.sleep(2)
    aqrun.CAP.q.put(("__call__", lambda: do.update(khung=(k.p.winfo_width(), k.p.winfo_height(), k.anh.width(), k.anh.height(), k.w.geometry()))))
    time.sleep(0.5)
    aqrun.CAP.q.put(("__call__", xem["k"].b_dung.bam))
    time.sleep(1)
    do["chua_dung"] = not aqrun.DUNG.is_set()                 # bấm một lần chỉ hỏi lại
    do["luc_dung"] = time.time()
    aqrun.CAP.q.put(("__call__", xem["k"].b_dung.bam))


if 1 in PHAN:
    threading.Thread(target=bam_dung, daemon=True).start()
    kq3 = aqrun.nen_ngoai(["THU-DUNG", "THU-DUNG2"], "Mk@Thu 9")
    do["giay_dung"] = time.time() - do.get("luc_dung", 0)
    aqrun.DUNG.clear()
# --- giữ Edusoft mở sẵn: lượt sau dùng lại, không đăng nhập lại; không hợp thì đóng và mở mới; hết giờ / bấm Đóng ngay thì tự đóng
(d / "kit/scenarios/THU-GIU.json").write_text(json.dumps({"id": "thu-giu", "code": "THU-GIU", "title": "Thử giữ Edusoft", "menu": "", "scriptReady": True, "altFlows": [], "steps": ["Mở, để nguyên màn hình"],
                                                         "auto": [["menu: Sinh viên/ Hồ sơ/ Sinh viên học kỳ", "find_row: SV002 @ Mã SV"]]}, ensure_ascii=False), "utf-8")
(d / "kit/scenarios/THU-HOP.json").write_text(json.dumps({"id": "thu-hop", "code": "THU-HOP", "title": "Để lại hộp báo hẹn giờ", "menu": "", "scriptReady": True, "altFlows": [], "steps": ["Mở"],
                                                         "auto": [["menu: Sinh viên/ Kiểm tra menu/ Mất phiên sau 9 giây"]]}, ensure_ascii=False), "utf-8")
giu = {}


def cau_hinh(**k):
    c = dict(cf_goc, **k)
    (d / "kit/config.json").write_text(json.dumps(c), "utf-8")
    aqrun.CFG.update(c)


def luot(ten, ma="THU-GIU"):
    n0, t = doc_nk().count("dang-nhap " + aqrun.CFG["account"] + " dung"), time.time()
    kq = aqrun.nen_ngoai([ma], "Mk@Thu 9")
    log = (d / "kit/nen-log.txt").read_text("utf-8", "replace")
    giu[ten] = dict(kq=kq, giay=round(time.time() - t, 1), dn=doc_nk().count("dang-nhap " + aqrun.CFG["account"] + " dung") - n0, pid=aqrun.cung_ban(str(exe)), log=log)
    print("GIỮ", ten, {k: v for k, v in giu[ten].items() if k != "log"}, "\n" + log[-1500:], flush=True)


def doc_nk():
    f = exe.parent / "nhat-ky.txt"
    return f.read_text("utf-8").splitlines() if f.exists() else []


def cho_dong(gio):
    t = time.time()
    while aqrun.cung_ban(str(exe)) and time.time() - t < gio:
        time.sleep(0.5)
    return round(time.time() - t, 1), aqrun.cung_ban(str(exe))


if 3 in PHAN:
    cau_hinh(giuEdusoft=True)
    luot("mo-moi")
    luot("dung-lai")
    cau_hinh(giuEdusoft=True, account="thu02")
    luot("doi-tk")
    luot("mat-phien-1", "THU-HOP")
    time.sleep(9)                                              # hộp "mất kết nối" tự hiện trên Edusoft đang để mở
    luot("mat-phien-2")
    (d / "kit/dong-edusoft.txt").write_text("dong", "utf-8")
    giu["dong-ngay"] = cho_dong(15)
    cau_hinh(giuEdusoft=True, giuPhut=0.2)
    luot("het-gio")
    giu["het-gio-dong"] = cho_dong(30)
    cau_hinh(giuEdusoft=False)
    aqrun.CFG.pop("giuPhut", None)
do["dung"] = True
# --- người dùng đang mở Edusoft để làm việc khác: một cửa sổ ở thư mục khác (bản của trường), một cửa sổ mở từ chính file của bản test
if 1 in PHAN:
    truong = d / "truong" / "Edusoft.NET.exe"
    truong.parent.mkdir()
    shutil.copy(exe, truong)
    rieng = [subprocess.Popen([str(x)], cwd=str(x.parent)) for x in (truong, exe)]
    time.sleep(3)
    do["cung_ban"] = aqrun.cung_ban(str(exe)), aqrun.cung_ban(str(truong))
    aqrun.kiem_an("Sinh viên/ Hồ sơ/ Sinh viên học kỳ")
    do["con_mo"] = [p.poll() is None for p in rieng]
    do["con_lai"] = aqrun.cung_ban(str(exe))
    for p in rieng:
        p.kill()
nd.kill()
nk = (exe.parent / "nhat-ky.txt").read_text("utf-8").splitlines() if (exe.parent / "nhat-ky.txt").exists() else []
print("KẾT QUẢ", kq, "%.0f giây" % (time.time() - t0), "\nNHẬT KÝ APP:", nk, "\nCHUỘT:", do["chuot"], "\nCỬA SỔ TRƯỚC:", do["cua_so"])
for f in (d / "kit/results").rglob("result.json"):
    r = json.loads(f.read_text("utf-8"))
    print(f.parent.name, r.get("status"), json.dumps(r.get("steps"), ensure_ascii=False)[:3000])
loi = []


def can(dk, ten):
    print("[%s] %s" % ("OK" if dk else "LỖI", ten))
    if not dk:
        loi.append(ten)


if 1 in PHAN:
    can(kq == [("THU-AN", "pass")], "kịch bản đạt trên desktop ẩn")
    can(json.loads((d / "kit/kiem-an.json").read_text("utf-8"))["ok"], "bài kiểm tra chạy ẩn đạt khi người dùng đang mở hai Edusoft khác")
    for x in ("dang-nhap thu01 dung", "mo Sinh viên học kỳ", "loc [ZZ99]", "loc [SV002]", "phim Ctrl+Shift+T", "bam Xem thông báo", "dong thong bao", "ghi chu [đã xem ổ]", "dong Sinh viên học kỳ", "luu", "in thu"):
        can(x in nk, "Edusoft giả nhận: " + x)
    k2 = [json.loads(f.read_text("utf-8")) for f in (d / "kit/results").rglob("result.json")]
    k2 = next((r for r in k2 if r["scenarioCode"] == "THU-LAI"), {"steps": []})
    can(not lai["loi"] and [x["res"] for x in k2["steps"]] == ["ok", "ok", "skip"], "Antigravity lái trên desktop ẩn: %s %s" % (kq2, lai["loi"]))
    can(not any(x["t"] == "Maximize" for t, a, r in lai["ra"] if t == "xem" for w in r["cua_so"] for x in w["pt"]), "không đưa nút của thanh tiêu đề")
    can(any("ghi chu [AUTO lai]" in x for x in nk), "gõ theo mã phần tử tới đúng ô")
    can(lai.get("bia", {}).get("ok") is False, "căn cứ không có trên màn hình bị trả về")
    can(not (d / "kit/lai.json").exists(), "dọn lai.json")
    can(do["cung_ban"] == ({rieng[1].pid}, {rieng[0].pid}), "phân biệt Edusoft theo thư mục %s" % (do["cung_ban"],))
    can(do["con_mo"] == [True, True] and do["con_lai"] == {rieng[1].pid} and not (truong.parent / "nhat-ky.txt").exists(),
        "Edusoft người dùng đang mở vẫn nguyên, bộ test không đụng vào, bản của bộ test đã đóng")
    k3 = [json.loads(f.read_text("utf-8")) for f in (d / "kit/results").rglob("result.json")]
    k3 = next((r for r in k3 if r["scenarioCode"] == "THU-DUNG"), {"steps": []})
    can([x["res"] for x in k3["steps"]] == ["ok", "skip", "skip"] and k3["status"] == "blocked", "nút Dừng: bước đang chạy và bước sau không chạy tiếp %s" % kq3)
if 2 in PHAN:
    kr = [json.loads(f.read_text("utf-8")) for f in (d / "kit/results").rglob("result.json")]
    kr = next((r for r in kr if r["scenarioCode"] == "REL-THU"), {"steps": []})
    for t, x in zip(MN, kr["steps"]):
        print("   ", t, "→", x["res"], "(xem lại)" if x.get("xem") else "", x["note"][:200], x["shots"], x.get("sec"))
    can([("xem" if x.get("xem") else x["res"]) for x in kr["steps"]] == ["ok", "bad", "xem", "xem", "bad", "ok"] and (kr.get("release") or {}).get("items") == MN,
        "máy kiểm tra menu release: tick đúng từng menu, menu lỗi không làm dừng menu sau (%s, %.0f giây)" % (kq_rel, t_rel))
    can(all(x["shots"] for i, x in enumerate(kr["steps"]) if i != 4) and "dong Danh sách khoa" in nk and "dong Danh sách ngành" in nk, "mỗi menu có ảnh, xong thì tắt màn hình")
if 1 in PHAN:
    kh = do.get("khung") or (0, 0, 9, 9, "")
    can(abs(kh[0] - kh[2]) <= 3 and abs(kh[1] - kh[3]) <= 3 and (d / "kit/khung-xem.json").exists(), "kéo khung xem: hình đầy khung, nhớ cỡ cho lần sau %s" % (kh,))
    can(dict(kq3).get("THU-DUNG2", "").startswith("chưa chạy") and do.get("chua_dung") and do["giay_dung"] < 45, "nút Dừng: phải bấm hai lần, dừng sau %.0f giây, kịch bản sau không chạy" % do["giay_dung"])
if 2 in PHAN:
    can(dn["sai-hoi-lai"][0] == [("THU-DN", "pass")], "mật khẩu đã lưu sai: hỏi lại rồi chạy tiếp %s" % (dn["sai-hoi-lai"],))
    kd = sorted((json.loads(f.read_text("utf-8")) for f in (d / "kit/results").rglob("result.json") if "THU-DN" in f.read_text("utf-8")), key=lambda r: str(r.get("startedAt") or r.get("at") or ""))
    kd = [r for r in kd if r["scenarioCode"] == "THU-DN" and r["status"] == "blocked"]
    can("Đăng nhập không thành công" in str(dn["sai-bo-trong"][0]) and dn["sai-bo-trong"][1] < 60 and len([r for r in kd if "Đăng nhập không thành công" in r["steps"][0]["note"]]) == 1 and "Đăng nhập không thành công" in kd[0]["steps"][0]["note"] and kd[0]["steps"][0]["shots"],
        "không cho vào: nói đúng câu Edusoft báo, có ảnh, không chờ hết giờ %s" % (dn["sai-bo-trong"],))
if 1 in PHAN:
    can(nk.count("luu") == 1 and nk.count("in thu") == 1, "nút vẽ trên thanh nút: bấm đúng một lần (lưu %d, in %d)" % (nk.count("luu"), nk.count("in thu")))
if 2 in PHAN:
    for c in ("invoke", "chuot", "enter-hut,invoke"):
        can(dn["nut:" + c][0] == [("THU-DN", "pass")] and dn["nut:" + c][1] < 45, "đăng nhập khi nút chỉ nhận '%s' %s" % (c, dn["nut:" + c]))
    kc = [r for r in (json.loads(f.read_text("utf-8")) for f in (d / "kit/results").rglob("result.json")) if r["scenarioCode"] == "THU-DN" and "đã thử" in r["steps"][0]["note"]]
    can(dn["nut:khong"][1] < 45 and len(kc) == 1 and "Invoke" in kc[0]["steps"][0]["note"], "không cách nào bấm được: báo sớm, kể các cách đã thử %s %s" % (dn["nut:khong"], [r["steps"][0]["note"][:300] for r in kc]))
print((d / "kit/nen-log.txt").read_text("utf-8", "replace")[-1500:])
if 3 in PHAN:
    g = giu
    can(all(g[k]["kq"][0][1] == "pass" for k in g if isinstance(g[k], dict)), "giữ Edusoft: lượt nào cũng đạt %s" % {k: v["kq"] for k, v in g.items() if isinstance(v, dict)})
    can(g["mo-moi"]["dn"] == 1 and g["dung-lai"]["dn"] == 0 and len(g["mo-moi"]["pid"]) == 1 and g["mo-moi"]["pid"] == g["dung-lai"]["pid"] and "Dùng lại Edusoft" in g["dung-lai"]["log"],
        "lượt sau dùng lại đúng Edusoft đó, không đăng nhập lại (%s → %s giây)" % (g["mo-moi"]["giay"], g["dung-lai"]["giay"]))
    can(g["doi-tk"]["dn"] == 1 and len(g["doi-tk"]["pid"]) == 1 and g["doi-tk"]["pid"] != g["dung-lai"]["pid"], "đổi tài khoản: đóng bản cũ, đăng nhập mới")
    can(g["mat-phien-2"]["dn"] == 1 and "Mất kết nối" in g["mat-phien-2"]["log"] and len(g["mat-phien-2"]["pid"]) == 1, "mất phiên khi để mở: nhận ra hộp báo, đóng và đăng nhập mới")
    can(not g["dong-ngay"][1] and not g["het-gio-dong"][1] and not (d / "kit/edusoft-san.json").exists(), "Đóng ngay / hết giờ: tự đóng %s %s" % (g["dong-ngay"], g["het-gio-dong"]))
if 2 in PHAN:
    can(dn["otp"][0] == [("THU-DN", "pass")] and "otp 123456" in nk and "OTP" in dn.get("hoi_otp", ""), "OTP: nhờ người test nhập trong khung xem rồi chạy tiếp %s" % (dn["otp"],))
if 2 in PHAN:
    can(not any(dn[k][2] for k in dn if k != "hoi_otp"), "lượt nào xong cũng đóng Edusoft chạy ngầm")
can("phim Esc" not in nk, "không gửi phím Esc")
can(do["chuot"] == {(333, 222)}, "chuột của người dùng không nhúc nhích")
la = {k: v for k, v in do["cua_so"].items() if k != "NGUOI DUNG"}
can(sum(la.values()) <= 6 and not any(k.startswith("LỘ") for k in la), "cửa sổ người dùng đang làm vẫn ở trước (cửa sổ khác: %s lần đo)" % la)
can(not (d / "phim-nguoi-dung.txt").exists(), "không phím / cú bấm nào rơi vào cửa sổ người dùng")
from PIL import Image                                       # một ảnh nhỏ trong log để xem từ xa
fs = [f for f in sorted((d / "kit/results").rglob("*.png"), key=lambda f: f.stat().st_mtime)][:4] + [d / "khung-xem.png"]
ims = [Image.open(f).convert("RGB").resize((500, 320)) for f in fs if f.exists()]
if ims:
    import base64
    c = Image.new("RGB", (1000, 320 * ((len(ims) + 1) // 2)))
    for i, im in enumerate(ims):
        c.paste(im, (i % 2 * 500, i // 2 * 320))
    b = io.BytesIO()
    c.save(b, "JPEG", quality=45)
    print("ANH64", base64.b64encode(b.getvalue()).decode())
sys.stdout.flush()
os._exit(1 if loi else 0)
