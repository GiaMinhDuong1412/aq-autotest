"""Thử chạy ẩn trên Windows (CI): bộ test chạy một "Edusoft giả" trên desktop ẩn, trong khi đo chuột / cửa sổ của người dùng.
  python tools/thu_chay_an/thu.py <thư mục tạm>"""
import ctypes, io, json, os, shutil, subprocess, sys, threading, time
from ctypes import wintypes as W
from pathlib import Path

goc, d = Path(__file__).resolve().parents[2], Path(sys.argv[1]).resolve()
shutil.rmtree(d, ignore_errors=True)
shutil.copytree(goc / "kit", d / "kit")
csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
exe = d / "app" / "Edusoft.NET.exe"
exe.parent.mkdir()
subprocess.check_call([str(csc), "/nologo", "/codepage:65001", "/target:winexe", "/out:" + str(exe), str(goc / "tools/thu_chay_an/EdusoftGia.cs")])
(d / "kit/config.json").write_text(json.dumps({"exe": str(exe), "account": "thu01", "openResults": False, "demo": {"stepDelay": 0.2, "typePause": 0.01, "actionDelay": 0.1}}), "utf-8")
os.environ["AQ_UPDATED"] = "1"
os.environ["USERPROFILE"] = str(d)                         # file .zip kết quả không rơi vào Tải về của máy
(d / "Downloads").mkdir()
sys.path.insert(0, str(d / "kit"))
sys.argv = ["aqrun.py"]
import aqrun

aqrun.ask_password = lambda *a, **k: "Mk@Thu 9"
aqrun.input = lambda *a: ""                                 # không chờ Enter trên CI
aqrun.edusoft_running = lambda: False

# --- người dùng đang làm việc khác: một cửa sổ có ô chữ đang được chọn
u = ctypes.windll.user32
nd = subprocess.Popen([sys.executable, "-c", """
import tkinter as tk
r=tk.Tk();r.title('NGUOI DUNG');r.geometry('300x120+40+40');e=tk.Entry(r);e.pack();r.update();r.focus_force();e.focus_set()
e.bind('<Key>',lambda v:open('phim-nguoi-dung.txt','a').write(repr(v.keysym)+'\\n'));r.bind('<Button>',lambda v:open('phim-nguoi-dung.txt','a').write('chuot\\n'));r.mainloop()"""], cwd=str(d))
time.sleep(3)
u.SetCursorPos(333, 222)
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
    e.x, e.y = int(x * k.tl), int(y * k.tl)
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
        ["key: ^+t", "click: Xem thông báo", "expect_dialog: Đã xem xong", "shot: hop"], ["tay: Gõ ghi chú"], ["close: Sinh viên học kỳ"]]
sc = {"id": "thu-an", "code": "THU-AN", "title": "Thử chạy ẩn", "menu": "Sinh viên/ Hồ sơ/ Sinh viên học kỳ", "scriptReady": True, "altFlows": [], "steps": ["Bước %d" % (i + 1) for i in range(len(buoc))], "auto": buoc}
(d / "kit/scenarios").mkdir(exist_ok=True)
(d / "kit/scenarios/THU-AN.json").write_text(json.dumps(sc, ensure_ascii=False), "utf-8")
threading.Thread(target=canh, daemon=True).start()
t0 = time.time()
kq = aqrun.nen_ngoai(["THU-AN"], "Mk@Thu 9")
aqrun.kiem_an("Sinh viên/ Hồ sơ/ Sinh viên học kỳ")
do["dung"] = True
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


can(kq == [("THU-AN", "pass")], "kịch bản đạt trên desktop ẩn")
can(json.loads((d / "kit/kiem-an.json").read_text("utf-8"))["ok"], "bài kiểm tra chạy ẩn đạt")
for x in ("dang-nhap thu01 dung", "mo Sinh viên học kỳ", "loc [ZZ99]", "loc [SV002]", "phim Ctrl+Shift+T", "bam Xem thông báo", "dong thong bao", "ghi chu [đã xem ổ]", "dong Sinh viên học kỳ"):
    can(x in nk, "Edusoft giả nhận: " + x)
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
