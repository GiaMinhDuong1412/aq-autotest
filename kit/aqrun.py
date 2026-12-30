# -*- coding: utf-8 -*-
"""
AQ Autotest – bộ chạy kịch bản Edusoft ở CHẾ ĐỘ TRÌNH DIỄN.
Thao tác hiện rõ trên màn hình (chuột di chuyển thật, khung đỏ quanh ô/nút,
dòng chú thích bước đang chạy) để support quan sát; mỗi bước chụp ảnh,
có thể quay video bằng OBS. Kết quả ghi ra thư mục results\\<mã lượt chạy>\\,
sau đó vào AQ Autotest Console → Máy chạy thử → "Nhập kết quả chạy".

Cách chạy:  chay-test.bat              (chạy tất cả kịch bản trong thư mục scenarios)
            chay-test.bat KLGD-003     (chỉ chạy các mã được liệt kê)
            chay-test.bat --chi-quay   (chỉ quay màn hình – phần web người dùng tự thao tác, bấm Dừng quay để lưu)
            do-giao-dien.bat           (ghi cây giao diện Edusoft đang mở ra file dump-*.txt)
Quay video hướng dẫn: config.json "video": {"enabled": true, "module": "DKMH_OFF"} – ffmpeg quay màn hình chứa
Edusoft, phụ đề từng bước, video <MODULE>_<STT>_<tên menu>.mp4 trong Tải về\\AQ-Video-HDSD\\<MODULE>\\.
Kịch bản video (trang Video HDSD của console, "kind": "video"): mỗi bước có chú thích (caps), lời thoại (voice – đọc
bằng edge-tts, tạo sẵn trước khi quay) và số giây tối thiểu (secs); lệnh slide: / point: / rec_pause / rec_resume;
"noEdusoft": true = video chỉ trên web / slide, không mở Edusoft.
"kind": "release" = máy kiểm tra menu của bảng phân công release (class KiemMenu): mỗi bước một menu, chỉ mở – xem lỗi – chụp – tắt.
"""
import json, os, sys, time, datetime, threading, queue, re, traceback, getpass, shutil, base64, unicodedata

KIT_VERSION = "2026.12.30-04"
from pathlib import Path


def con_show(on=True):
    """Cửa sổ đen (console) của lượt test: ẩn trong lúc chạy (popup tiến trình đã hiện đủ), chỉ hiện khi cần nhập
    (mật khẩu, bước làm tay khi không có popup) hoặc khi có lỗi. Không phải Windows / không có console thì bỏ qua."""
    try:
        import ctypes
        h = ctypes.windll.kernel32.GetConsoleWindow()
        if h:
            ctypes.windll.user32.ShowWindow(h, 9 if on else 0)      # 9 = hiện lại, 0 = ẩn
            if on:
                ctypes.windll.user32.SetForegroundWindow(h)
    except Exception:
        pass

BASE = Path(os.environ.get("AQ_BASE") or Path(__file__).resolve().parent)     # AQ_BASE: app chạy bản kit đi kèm nhưng dùng thư mục cài

# Toạ độ đúng trên máy nhiều màn hình / tỉ lệ hiển thị khác 100%: bật DPI-aware TRƯỚC khi nạp pywinauto, tkinter.
if os.name == "nt":
    import ctypes
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def load_cfg():
    """config.json do console gửi kèm lệnh chạy. Máy vừa "Cài tự động" chưa có file này – coi như rỗng để lần cập nhật
    đầu tiên (aqrun.py --cap-nhat) vẫn ghi được cấu hình, thay vì chết ngay khi nạp script (cửa sổ test tắt liền)."""
    try:
        return json.loads((BASE / "config.json").read_text("utf-8-sig"))
    except FileNotFoundError:
        return {}
    except Exception as e:
        print("(config.json lỗi, bỏ qua: %s)" % e)
        return {}


CFG = load_cfg()
DEMO = CFG.get("demo", {})
STEP_DELAY = float(DEMO.get("stepDelay", 1.0))         # nghỉ giữa các bước test (~1 giây, người dùng yêu cầu 03/11)
TYPE_PAUSE = float(DEMO.get("typePause", 0.03))
ACTION_DELAY = float(DEMO.get("actionDelay", 0.3))     # nghỉ ngắn giữa hai lệnh thao tác (các lệnh tìm phần tử đã tự chờ)

try:
    from pywinauto import Application, Desktop, keyboard as pkb
    from pywinauto.timings import TimeoutError as PwTimeout
    from PIL import ImageGrab
except Exception:  # pragma: no cover
    if not {"--chan-doan", "--cap-nhat", "--web-dang-nhap", "--csdl-thu"} & set(sys.argv):   # kiểm tra / cập nhật vẫn chạy được khi thiếu thư viện
        print("Thiếu thư viện. Hãy chạy cai-dat.bat trước (cài pywinauto, pillow, keyboard, keyring).")
        con_show(True)
        input("Nhấn Enter để thoát…")
        sys.exit(1)

try:
    import keyboard as hotkeys
except Exception:
    hotkeys = None
try:
    import keyring
except Exception:
    keyring = None


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def stamp():
    return datetime.datetime.now().strftime("%d/%m/%Y %H:%M")


def esc_keys(s):
    """Thoát ký tự đặc biệt của pywinauto.send_keys để gõ đúng nguyên văn."""
    return "".join("{%s}" % c if c in "+^%~(){}[]" else c for c in str(s))


def nfc(s):
    """Edusoft có chỗ lưu chữ Việt dạng Unicode TỔ HỢP (vd nút "Thêm mới 1 SV": ơ + dấu sắc rời) – đưa về dạng dựng sẵn."""
    return unicodedata.normalize("NFC", str(s or ""))


def norm(s):
    return re.sub(r"\s+", " ", nfc(s)).strip().lower()


def norm_label(s):
    """Chuẩn hoá nhãn giao diện: bỏ &, dấu * bắt buộc, dấu : cuối, khoảng trắng thừa."""
    return norm(str(s or "").replace("&", "").replace("*", "")).rstrip(":").strip()


def fold(s):
    """Bỏ dấu tiếng Việt để so khớp mềm ("Xoa" ~ "Xóa"); chỉ dùng khi không có tên khớp đúng."""
    x = unicodedata.normalize("NFD", norm_label(s).replace("đ", "d"))
    return "".join(c for c in x if unicodedata.category(c) != "Mn")


# Chữ viết tắt hay gặp trên nhãn Edusoft ("Lý do QĐ", "Mã SV") – so nhãn kịch bản với nhãn danh mục màn hình sau khi viết đủ
ABBR = {"qđ": "quyết định", "qd": "quyết định", "sv": "sinh viên", "gv": "giảng viên", "hk": "học kỳ", "nh": "năm học",
        "đv": "đơn vị", "dv": "đơn vị", "cb": "cán bộ", "hp": "học phần", "mh": "môn học", "sl": "số lượng"}


def expand_abbr(s):
    """norm_label rồi viết đủ chữ viết tắt từng từ ("lý do qđ" → "lý do quyết định")."""
    return " ".join(ABBR.get(w, w) for w in norm_label(s).replace(".", " ").split())


def match_q(names, wants):
    """Mức khớp tốt nhất giữa tên phần tử và tên cần tìm (đã norm_label):
    (3 = đúng nguyên văn · 2 = đúng khi bỏ dấu · 1 = tên bắt đầu bằng chữ cần tìm (≥ 3 ký tự) · 0 = không khớp, số ký tự thừa)."""
    best = (0, 999)
    for n in names:
        for w in wants:
            if n == w:
                q = (3, 0)
            elif fold(n) == fold(w):
                q = (2, 0)
            elif len(w) >= 3 and n.startswith(w):
                q = (1, len(n) - len(w))
            else:
                continue
            if q[0] > best[0] or (q[0] == best[0] and q[1] < best[1]):
                best = q
    return best


def split_col(arg):
    """"giá trị @ Cột|Cột" → ("giá trị", "Cột|Cột"); không có @ thì cột rỗng."""
    m = re.match(r"^(.*?)\s+@\s+(.+)$", str(arg or ""))
    return (m.group(1).strip(), m.group(2).strip()) if m else (str(arg or "").strip(), "")


def menu_segs(path):
    """Tách đường dẫn menu "A/ B/ C". Tài liệu ngăn cấp bằng "/ " (có khoảng trắng) nên tên có "/" liền như
    "QĐ vào/ra sinh viên" giữ nguyên; đường dẫn không có khoảng trắng quanh "/" thì tách ở mọi "/"."""
    p = str(path or "")
    parts = re.split(r"\s+/\s*|/\s+", p) if re.search(r"\s/|/\s", p) else p.split("/")
    return [x.strip() for x in parts if x.strip()]


def alts_of(text):
    return [x.strip() for x in str(text or "").split("|") if x.strip()]


# Câu lỗi lấy theo danh mục Resources\Languages.xml của Edusoft (skill giaodien-edusoft/thong-bao.md), vd "Import dữ liệu thất bại",
# "Ngày ra phải lớn hơn ngày vào", "Mã … không tồn tại trong danh mục", "Nhóm thi này đã bị khóa".
ERR_PAT = re.compile(r"lỗi|không (được|thể|hợp lệ|thành công|tồn tại|đúng|cho phép)|thất bại|trùng|đã tồn tại|đã có|bắt buộc|"
                     r"chưa nhập|chưa chọn|vui lòng|thiếu|phải (lớn|nhỏ) hơn|vượt quá|(đã|bị) khóa|sai định dạng|"
                     r"invalid|error|not allowed", re.I)
OK_PAT = re.compile(r"thành công|đã lưu|hoàn tất|successful", re.I)


# ---------------------------------------------------------------- chú thích trên màn hình
def alt_at(alt, n):
    """Bước của luồng chính nơi luồng con rẽ nhánh (tính từ 0): atStep, hoặc "bước N" trong điều kiện/tên, mặc định bước cuối."""
    if not n:
        return 0
    k = alt.get("atStep") if isinstance(alt, dict) else None
    if isinstance(k, int) and k >= 0:
        return min(k, n - 1)
    m = re.search(r"bước\s*(\d+)", "%s %s" % ((alt or {}).get("condition", ""), (alt or {}).get("name", "")), re.I)
    if m and 0 < int(m.group(1)) <= n:
        return int(m.group(1)) - 1
    return n - 1


def cua_so_truoc():
    """Cửa sổ người dùng đang làm việc (None khi không đọc được)."""
    try:
        import ctypes
        return ctypes.windll.user32.GetForegroundWindow() or None
    except Exception:
        return None


def tra_cua_so(h):
    """Trả lại cửa sổ người dùng đang làm nếu cửa sổ của bộ test vừa giành mất."""
    try:
        import ctypes
        u, pid = ctypes.windll.user32, ctypes.c_ulong()
        n = u.GetForegroundWindow()
        u.GetWindowThreadProcessId(n, ctypes.byref(pid))
        if h and n != h and (not n or pid.value == os.getpid()):
            u.SetForegroundWindow(h)
    except Exception:
        pass


DUNG = threading.Event()        # người test bấm Dừng (popup / khung xem): xong thao tác đang làm thì dừng cả lượt


class DungTest(BaseException):
    """Người test bấm Dừng. Không kế thừa Exception để các chỗ "except Exception: bỏ qua" không nuốt mất."""


def xem_dung():
    if DUNG.is_set():
        raise DungTest()


class Caption:
    """Popup tiến trình nổi ở góc phải dưới màn hình (tkinter, chạy ở luồng chính): kịch bản, menu đang test,
    thao tác của bước đang chạy và danh sách bước kèm trạng thái. Người test trả lời ngay trên popup
    (bước làm tay, bước gặp lỗi, ghi lỗi) – không phải gõ vào cửa sổ đen. Không có tkinter thì chạy không popup."""
    C = dict(bg="#ffffff", line="#d5dce8", fg="#111726", dim="#4a5368", mute="#8a93a6", acc="#5b4cf0",
             ok="#1f9d55", bad="#d64545", skip="#8a93a6", soft="#f3f5fa", badbg="#fdeeee", okbg="#e9f7ef")
    W = 460
    W_WIDE = 720          # khi hiện khung lỗi / ghi lỗi: rộng hơn để đọc đủ chi tiết lỗi EX
    BORDER = 3            # viền màu làm nổi popup: tím = đang chạy · đỏ = gặp lỗi · xanh = xong
    HOLD = 0.6            # dòng trạng thái giữ ít nhất 0,6 giây rồi mới đổi chữ
    ROWS = 5

    def __init__(self):
        self.q = queue.Queue()
        self.root = None
        self.nhe = False      # True = hiện popup không giành cửa sổ đang dùng (chạy ẩn)
        self.st = dict(code="", title="", menu="", text="", steps=[], alts=[], srec=[], arec=[], cur=None, status="",
                       t0=None, t_end=None, t_step=None, durs={})
        self.small = False
        self.wide = False
        self.bkey = None      # màu viền đang giữ (bad/ok khi có khung lỗi / kết quả), None = theo trạng thái chạy
        self.moved = None
        self._pending = None
        self._hold = 0.0
        self._rq = None       # câu đang hỏi người test: (loại, hàng đợi trả lời)
        self.bao_dung = None  # chạy ẩn: hàm báo Dừng sang tiến trình đang chạy trên desktop ẩn

    def dung(self):
        """Dừng cả lượt. Đang hỏi người test thì trả lời thay để bộ test đi tiếp tới chỗ dừng."""
        DUNG.set()
        if self.bao_dung:
            self.bao_dung()
        q = self._rq
        if q:
            q[1].put({"__step__": "skip", "__err__": {"stop": True}, "__quyen__": "no"}.get(q[0], {}))
        self.show("Đang dừng", "xong thao tác đang làm thì dừng hẳn")

    def nut_dung(self, cha, bg, fg):
        """Nút Dừng: bấm lần 1 hỏi lại ngay trên nút, bấm lần 2 trong 4 giây mới dừng."""
        b = self.tk.Label(cha, text="■ Dừng test", fg=fg, bg=bg, font=("Segoe UI", 9, "bold"), cursor="hand2", padx=8)
        hoi = {"luc": 0.0}

        def ve():
            if b.winfo_exists() and not DUNG.is_set() and time.time() - hoi["luc"] >= 3.9:
                b.config(text="■ Dừng test", bg=bg, fg=fg)

        def bam(e=None):
            if DUNG.is_set() or self.st["t_end"]:
                return
            if time.time() - hoi["luc"] < 4:
                self.dung()
                b.config(text="Đang dừng…", bg=bg, fg=fg, cursor="arrow")
                return
            hoi["luc"] = time.time()
            b.config(text="Bấm lần nữa để dừng", bg=self.C["bad"], fg="#ffffff")
            b.after(4000, ve)
        b.bind("<Button-1>", bam)
        b.bam = bam
        return b

    # ---------- luồng chạy test gọi
    def start(self, worker):
        try:
            import tkinter as tk
        except Exception:
            worker()
            return
        self.tk = tk
        truoc = cua_so_truoc() if self.nhe else None
        r = self.root = tk.Tk()
        if self.nhe:
            r.withdraw()
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.configure(bg=self.C["acc"])
        self._build()
        if VIDEO_ON:                                  # quay video hướng dẫn: popup không lọt vào video
            r.update_idletasks()
            exclude_from_capture(r)

        jobs = {}

        def stop():
            for j in list(jobs.values()):           # huỷ hẹn giờ trước khi đóng – tránh lỗi "invalid command name …tick"
                try:
                    r.after_cancel(j)
                except Exception:
                    pass
            jobs.clear()
            try:
                r.destroy()
            except Exception:
                pass

        def pump():
            try:
                while True:
                    a, b = self.q.get_nowait()
                    if a is None:
                        stop()
                        return
                    if a == "__state__":
                        self._render()
                    elif a == "__close__":
                        self._act_clear()
                    elif a == "__call__":
                        try:
                            b()
                        except Exception as e:          # khung xem lỗi không được làm dừng popup
                            print("(khung xem: %s)" % e)
                    elif a in ("__hide__", "__unhide__"):
                        r.attributes("-alpha", 0.0 if a == "__hide__" else 1.0)
                    elif a in ("__step__", "__bug__", "__err__", "__quyen__"):
                        getattr(self, "_act" + a[1:-2])(*b)
                    elif a == "__slide__":
                        self._slide_show(*b)
                    elif a == "__unslide__":
                        self._slide_hide()
                    else:
                        self._pending = (a, b)
            except queue.Empty:
                pass
            if self._pending and time.time() >= self._hold:
                a, b = self._pending
                self._pending = None
                self._hold = time.time() + self.HOLD
                self.st["status"] = (a + (": " + b if b else ""))[:150]
                self._render()
            jobs["pump"] = r.after(120, pump)

        def tick():
            if "tick" not in jobs:
                return
            self._render()
            jobs["tick"] = r.after(500, tick)

        jobs["pump"] = r.after(120, pump)
        jobs["tick"] = r.after(500, tick)
        jobs["style"] = r.after(60, lambda: self._style(False))
        if self.nhe:                                  # chạy ẩn: popup hiện ra mà không giành cửa sổ người dùng đang làm
            r.update_idletasks()
            self._style(False)
            r.deiconify()
            r.update_idletasks()
            tra_cua_so(truoc)
        threading.Thread(target=self._run, args=(worker,), daemon=True).start()
        r.mainloop()

    def _run(self, worker):
        try:
            worker()
        finally:
            self.q.put((None, None))

    def show(self, title, sub=""):
        print("»", title, ("— " + sub) if sub else "")
        self.q.put((title, sub))

    def begin(self, sc, srec, arec, texts=None):
        """Bắt đầu một kịch bản: popup hiện mã, tên, menu và danh sách bước (trạng thái đọc thẳng từ srec/arec)."""
        steps = texts or [str(x) for x in (sc.get("steps") or [])]
        self.st.update(code=sc.get("code", ""), title=sc.get("title", ""), menu=" › ".join(menu_segs(sc.get("menu", ""))),
                       steps=steps, alts=[a.get("name", "") for a in (sc.get("altFlows") or [])], srec=srec, arec=arec, cur=None, text="",
                       t0=time.time(), t_end=None, t_step=None, durs={})
        self.q.put(("__state__", None))

    def finish(self):
        """Kịch bản chạy xong: dừng đồng hồ (tổng thời gian giữ nguyên trên popup)."""
        s, now = self.st, time.time()
        if s["cur"] and s["t_step"]:
            s["durs"][s["cur"]] = now - s["t_step"]
        s.update(t_end=now, t_step=None)
        self.q.put(("__state__", None))

    def _border(self, key=None):
        """key = "bad"/"ok" giữ màu viền tới khi khung hỏi đóng; None = tím khi đang chạy, xanh khi xong."""
        if key is not None:
            self.bkey = key
        try:
            self.root.configure(bg=self.C[self.bkey or ("ok" if self.st["t_end"] else "acc")])
        except Exception:
            pass

    def at(self, kind, idx, text):
        """Bước / luồng con bắt đầu chạy – chỉ gọi khi bước trước đã xong, nên chữ "Thao tác" không nhảy giữa chừng."""
        s, now = self.st, time.time()
        if s["cur"] and s["t_step"] and s["cur"] != (kind, idx):
            s["durs"][s["cur"]] = now - s["t_step"]        # thời gian thực hiện bước vừa xong
        if s["cur"] != (kind, idx) or not s["t_step"]:
            s["t_step"] = now
        self.st.update(cur=(kind, idx), text=str(text or ""), status="")
        self._pending = None
        self.q.put(("__state__", None))

    def slide(self, title, body="", rect=None):
        """Video hướng dẫn: cảnh tĩnh (tiêu đề / lưu đồ / lưu ý) phủ kín màn hình đang quay – nằm dưới popup bộ test."""
        if self.root is not None:
            self.q.put(("__slide__", (title, body, rect)))
            time.sleep(0.4)
            return True
        return False

    def unslide(self):
        if self.root is not None and getattr(self, "_slide", None) is not None:
            self.q.put(("__unslide__", None))
            time.sleep(0.3)

    def _slide_show(self, title, body, rect):
        tk = self.tk
        w = getattr(self, "_slide", None)
        if w is None:
            w = self._slide = tk.Toplevel(self.root)
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.configure(bg="#14305c")
            self._slide_t = tk.Label(w, fg="#ffffff", bg="#14305c", font=("Segoe UI", 34, "bold"), justify="center")
            self._slide_b = tk.Label(w, fg="#dce7f7", bg="#14305c", font=("Segoe UI", 22), justify="center")
            self._slide_f = tk.Label(w, text="AQTech · Edusoft.NET – Video hướng dẫn sử dụng", fg="#8fa9d1", bg="#14305c", font=("Segoe UI", 12))
            self._slide_t.place(relx=0.5, rely=0.40, anchor="center")
            self._slide_b.place(relx=0.5, rely=0.56, anchor="center")
            self._slide_f.place(relx=0.5, rely=0.93, anchor="center")
        l, t, ww, hh = rect or (0, 0, w.winfo_screenwidth(), w.winfo_screenheight())
        w.geometry("%dx%d+%d+%d" % (ww, hh, l, t))
        self._slide_t.config(text=title or "", wraplength=int(ww * 0.8))
        self._slide_b.config(text=(body or "").replace(" → ", "  →  "), wraplength=int(ww * 0.8))
        w.deiconify()
        w.lift()
        self.root.lift()

    def _slide_hide(self):
        w, self._slide = getattr(self, "_slide", None), None
        if w is not None:
            try:
                w.destroy()
            except Exception:
                pass

    def hidden(self, on):
        """Ẩn popup trong lúc chụp ảnh màn hình để ảnh Edusoft không bị che."""
        if self.root is not None:
            self.q.put(("__hide__" if on else "__unhide__", None))
            time.sleep(0.35 if on else 0)

    def ask(self, kind, label, payload):
        """Hỏi người test trên popup và chờ trả lời. kind: __step__ (Đạt/Lỗi/Bỏ qua), __bug__ (ghi lỗi), __quyen__ (Antigravity xin phép),
        __err__ (bước gặp lỗi script chưa xác định). Không có popup → None."""
        if self.root is None:
            return None
        rq = queue.Queue()
        hk = []
        if kind == "__step__" and hotkeys is not None:
            for key, val in (("f8", "ok"), ("f9", "bad"), ("f10", "skip")):
                try:
                    hk.append(hotkeys.add_hotkey(key, lambda v=val: rq.put(v)))
                except Exception:
                    pass
        self._rq = (kind, rq)
        if DUNG.is_set():
            self.dung()
        self.q.put((kind, (label, payload, rq)))
        try:
            return rq.get()
        finally:
            self._rq = None
            for h in hk:
                try:
                    hotkeys.remove_hotkey(h)
                except Exception:
                    pass
            self.q.put(("__close__", None))

    # ---------- giao diện (luồng tkinter)
    def _lbl(self, parent, text="", size=9, color=None, bold=False, wrap=0, bg=None):
        return self.tk.Label(parent, text=text, fg=color or self.C["fg"], bg=bg or self.C["bg"], anchor="w", justify="left",
                             font=("Segoe UI", size, "bold" if bold else "normal"), wraplength=wrap)

    def _btn(self, parent, text, cmd, color=None, solid=True):
        c = color or self.C["acc"]
        return self.tk.Button(parent, text=text, command=cmd, relief="flat", bd=0, cursor="hand2", padx=12, pady=4,
                              font=("Segoe UI", 9, "bold"), bg=c if solid else self.C["soft"], fg="#ffffff" if solid else self.C["dim"],
                              activebackground=c if solid else self.C["line"], activeforeground="#ffffff" if solid else self.C["fg"])

    def _build(self):
        tk, C, r = self.tk, self.C, self.root
        box = self.box = tk.Frame(r, bg=C["bg"])
        box.pack(fill="both", expand=True, padx=self.BORDER, pady=self.BORDER)
        hd = tk.Frame(box, bg=C["bg"])
        hd.pack(fill="x", padx=14, pady=(10, 0))
        self.l_app = self._lbl(hd, "AQ AUTOTEST", 8, C["mute"], True)
        self.l_app.pack(side="left")
        self.b_small = tk.Label(hd, text="–", fg=C["mute"], bg=C["bg"], font=("Segoe UI", 11, "bold"), cursor="hand2")
        self.b_small.pack(side="right")
        self.b_small.bind("<Button-1>", lambda e: self._toggle())
        self.b_dung = self.nut_dung(hd, C["bg"], C["bad"])
        self.b_dung.pack(side="right", padx=(0, 6))
        self.l_count = self._lbl(hd, "", 9, C["acc"], True)
        self.l_count.pack(side="right", padx=(0, 10))
        for w in (hd, self.l_app):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag)
        self.l_title = self._lbl(box, "Đang chuẩn bị…", 11, C["fg"], True, self.W - 30)
        self.l_title.pack(fill="x", padx=14, pady=(2, 2))
        self.l_timer = self._lbl(box, "", 9, C["acc"], True, self.W - 30)      # ⏱ tổng thời gian · thời gian bước đang chạy
        self.l_timer.pack(fill="x", padx=14, pady=(0, 6))
        self.info = tk.Frame(box, bg=C["bg"])
        self.info.pack(fill="x", padx=14)
        self._lbl(self.info, "Menu", 8, C["mute"], True).grid(row=0, column=0, sticky="nw", padx=(0, 10))
        self.l_menu = self._lbl(self.info, "—", 9, C["dim"], False, self.W - 100)
        self.l_menu.grid(row=0, column=1, sticky="w")
        self._lbl(self.info, "Thao tác", 8, C["mute"], True).grid(row=1, column=0, sticky="nw", padx=(0, 10), pady=(4, 0))
        self.l_text = self._lbl(self.info, "—", 10, C["fg"], False, self.W - 100)
        self.l_text.grid(row=1, column=1, sticky="w", pady=(4, 0))
        self.l_status = self._lbl(box, "", 8, C["mute"], False, self.W - 30)
        self.l_status.pack(fill="x", padx=14, pady=(6, 0))
        self.lst = tk.Frame(box, bg=C["soft"])
        self.lst.pack(fill="x", padx=14, pady=(8, 0))
        self.rows = [self._lbl(self.lst, "", 9, C["dim"], bg=C["soft"]) for _ in range(self.ROWS)]
        self.act = tk.Frame(box, bg=C["bg"])
        tk.Frame(box, bg=C["bg"], height=12).pack(fill="x", side="bottom")
        self._render()

    def _items(self):
        s = self.st
        out = [("step", i, "Bước %d" % (i + 1), t, s["srec"][i] if i < len(s["srec"]) else {}) for i, t in enumerate(s["steps"])]
        out += [("alt", j, "Luồng A%d" % (j + 1), n, s["arec"][j] if j < len(s["arec"]) else {}) for j, n in enumerate(s["alts"])]
        return out

    def _render(self):
        if self.root is None:
            return
        C, s = self.C, self.st
        items = self._items()
        cur = s["cur"]
        pos = next((k for k, it in enumerate(items) if cur and (it[0], it[1]) == cur), -1)
        n = len(s["steps"])
        self.l_count.config(text=("Bước %d/%d" % (cur[1] + 1, n)) if cur and cur[0] == "step" else ("Luồng con A%d" % (cur[1] + 1)) if cur else "")
        self.l_title.config(text=("%s · %s" % (s["code"], s["title"])) if s["code"] else "Đang chuẩn bị…")
        self.l_menu.config(text=s["menu"] or "—")
        t = s["text"] or "—"
        self.l_text.config(text=t if len(t) <= 260 else t[:257] + "…")
        self.l_status.config(text=s["status"])
        self.l_timer.config(text=self._timer_text())
        self._border()
        w = self.W_WIDE if self.wide else self.W
        self.l_title.config(wraplength=w - 30)
        self.l_text.config(wraplength=w - 100)
        self.l_menu.config(wraplength=w - 100)
        if self.small:
            self.lst.pack_forget()
        else:
            if not self.lst.winfo_ismapped():
                self.lst.pack(fill="x", padx=14, pady=(8, 0), before=self.act if self.act.winfo_ismapped() else None)
            start = max(0, min(pos - 2, len(items) - self.ROWS)) if pos >= 0 else 0
            vis = items[start:start + self.ROWS]
            for k, row in enumerate(self.rows):
                if k >= len(vis):
                    row.pack_forget()
                    continue
                kind, idx, lab, txt, rec = vis[k]
                res = (rec or {}).get("res")
                now = (kind, idx) == cur and res is None
                icon, color = ("●", C["acc"]) if now else {"ok": ("✓", C["ok"]), "bad": ("✗", C["bad"]), "skip": ("–", C["skip"])}.get(res, ("○", C["mute"]))
                short = " ".join(str(txt).split())
                short = short if len(short) <= 44 else short[:42] + "…"
                d = s["durs"].get((kind, idx))
                tail = ("  · " + self._fmt(d)) if (d is not None and res) else ""
                row.config(text="%s  %s · %s%s" % (icon, lab, short, tail), fg=color if (now or res) else C["dim"],
                           font=("Segoe UI", 9, "bold" if now else "normal"))
                if not row.winfo_ismapped():
                    row.pack(fill="x", padx=8, pady=1)
        self._place()

    @staticmethod
    def _fmt(sec):
        sec = int(round(sec or 0))
        h, m, x = sec // 3600, sec // 60 % 60, sec % 60
        return ("%d:%02d:%02d" % (h, m, x)) if h else ("%d:%02d" % (m, x))

    def _timer_text(self):
        s = self.st
        if not s["t0"]:
            return ""
        now = time.time()
        txt = "⏱ Tổng %s" % self._fmt((s["t_end"] or now) - s["t0"])
        if s["t_end"]:
            return txt + " · đã xong"
        if s["cur"] and s["t_step"]:
            lab = ("Bước %d" % (s["cur"][1] + 1)) if s["cur"][0] == "step" else ("Luồng A%d" % (s["cur"][1] + 1))
            txt += "  ·  %s: %s" % (lab, self._fmt(now - s["t_step"]))
        return txt

    def _place(self):
        r = self.root
        r.update_idletasks()
        w = self.W_WIDE if self.wide else self.W
        h = self.box.winfo_reqheight() + 2 * self.BORDER
        if self.moved:
            x, y = self.moved
            x = min(x, max(0, r.winfo_screenwidth() - w))
        else:
            x, y = r.winfo_screenwidth() - w - 18, max(0, r.winfo_screenheight() - h - 70)
        y = min(y, max(0, r.winfo_screenheight() - h - 40))
        r.geometry("%dx%d+%d+%d" % (w, h, x, y))

    def _toggle(self):
        self.small = not self.small
        self.b_small.config(text="+" if self.small else "–")
        self._render()

    def _drag_start(self, e):
        self._dx, self._dy = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()

    def _drag(self, e):
        self.moved = (e.x_root - self._dx, e.y_root - self._dy)
        self._place()

    def _style(self, activate):
        """Bình thường popup không giành focus của Edusoft (bấm nút vẫn được); khi cần gõ (ghi lỗi) thì cho nhận focus."""
        try:
            import ctypes
            u = ctypes.windll.user32
            h = u.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            ex = u.GetWindowLongW(h, -20) | 0x80                     # WS_EX_TOOLWINDOW: không hiện trên thanh tác vụ
            ex = (ex & ~0x08000000) if activate else (ex | 0x08000000)
            u.SetWindowLongW(h, -20, ex)
        except Exception:
            pass

    def _focus(self, entry):
        try:
            import ctypes
            u, k = ctypes.windll.user32, ctypes.windll.kernel32
            h = u.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            self._prev = u.GetForegroundWindow()
            t1, t2 = u.GetWindowThreadProcessId(self._prev, None), k.GetCurrentThreadId()
            u.AttachThreadInput(t1, t2, True)
            u.BringWindowToTop(h)
            u.SetForegroundWindow(h)
            u.AttachThreadInput(t1, t2, False)
        except Exception:
            pass
        try:
            self.root.focus_force()
            entry.focus_set()
        except Exception:
            pass

    def _unfocus(self):
        self._style(False)
        try:
            import ctypes
            if getattr(self, "_prev", None):
                ctypes.windll.user32.SetForegroundWindow(self._prev)     # trả focus cho Edusoft
        except Exception:
            pass
        self._prev = None

    def _act_clear(self):
        for w in self.act.winfo_children():
            w.destroy()
        self.act.pack_forget()
        self.wide = False
        self.bkey = None
        self._border()
        self._place()

    def _textbox(self, parent, text="", height=6, bg=None, readonly=False):
        """Ô chữ nhiều dòng có thanh cuộn – chi tiết lỗi EX (stack trace) dài, ô một dòng không xem/dán đủ."""
        tk, C = self.tk, self.C
        fr = tk.Frame(parent, bg=bg or C["bg"])
        sb = tk.Scrollbar(fr, orient="vertical")
        t = tk.Text(fr, height=height, wrap="word", font=("Consolas", 9), relief="solid", bd=1, yscrollcommand=sb.set,
                    bg="#fbfbfd" if readonly else "#ffffff", fg=C["fg"], padx=4, pady=3)
        sb.config(command=t.yview)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        if text:
            t.insert("1.0", text)
        if readonly:
            t.config(state="disabled")
        return fr, t

    def _act_new(self, bg=None, wide=False):
        self._act_clear()
        self.wide = wide
        if self.small:
            self._toggle()
        self.act.config(bg=bg or self.C["bg"])
        self.act.pack(fill="x", padx=14, pady=(10, 0))
        return self.act

    def _act_step(self, label, text, rq):
        C = self.C
        a = self._act_new()
        self._lbl(a, "Bước này làm tay trên Edusoft, xong thì chọn kết quả:", 9, C["dim"]).pack(fill="x")
        f = self.tk.Frame(a, bg=C["bg"])
        f.pack(fill="x", pady=(6, 0))
        self._btn(f, "Đạt  F8", lambda: rq.put("ok"), C["ok"]).pack(side="left", padx=(0, 6))
        self._btn(f, "Lỗi  F9", lambda: rq.put("bad"), C["bad"]).pack(side="left", padx=(0, 6))
        self._btn(f, "Bỏ qua  F10", lambda: rq.put("skip"), solid=False).pack(side="left")
        self._place()

    def _act_quyen(self, label, payload, rq):
        """Antigravity xin bấm nút có thể đổi dữ liệu. payload = (việc, có nút cho phép suốt lượt không)."""
        cau, het = payload
        a = self._act_new()
        self._lbl(a, "Antigravity xin phép:", 9, self.C["dim"]).pack(fill="x")
        self._lbl(a, cau, 10, self.C["fg"], True, self.W - 40).pack(fill="x", pady=(2, 0))
        f = self.tk.Frame(a, bg=self.C["bg"])
        f.pack(fill="x", pady=(8, 0))
        self._btn(f, "Cho làm", lambda: rq.put("ok"), self.C["ok"]).pack(side="left", padx=(0, 6))
        if het:
            self._btn(f, "Cho suốt lượt này", lambda: rq.put("all"), solid=False).pack(side="left", padx=(0, 6))
        self._btn(f, "Không cho", lambda: rq.put("no"), solid=False).pack(side="left")
        self._place()

    def _act_err(self, label, payload, rq):
        C = self.C
        text, err = payload
        a = self._act_new(C["badbg"], wide=True)
        self._border("bad")
        self._lbl(a, "⚠  %s gặp lỗi – test đang tạm dừng" % label, 10, C["bad"], True, bg=C["badbg"]).pack(fill="x", padx=10, pady=(8, 2))
        fr, _ = self._textbox(a, err, height=min(12, max(3, err.count("\n") + len(err) // 90 + 1)), bg=C["badbg"], readonly=True)
        fr.pack(fill="x", padx=10)
        self._lbl(a, "Xem màn hình Edusoft rồi chọn. Luồng này sẽ dừng, các luồng khác vẫn test tiếp.", 8, C["dim"], False, self.W_WIDE - 60,
                  bg=C["badbg"]).pack(fill="x", padx=10, pady=(6, 0))
        f = self.tk.Frame(a, bg=C["badbg"])
        f.pack(fill="x", padx=10, pady=(8, 10))
        self._btn(f, "Tạo lỗi", lambda: self._act_bug(label, dict(type="func", exp=text, act=err), rq, True), C["bad"]).pack(side="left", padx=(0, 6))
        self._btn(f, "Không phải lỗi", lambda: self._act_done("Không ghi lỗi. Luồng này dừng lại.", rq, {}), solid=False).pack(side="left", padx=(0, 6))
        self._btn(f, "Dừng test", lambda: rq.put({"stop": True}), solid=False).pack(side="left")
        self._place()

    def _act_bug(self, label, prefill, rq, cont=False):
        tk, C = self.tk, self.C
        prefill = prefill if isinstance(prefill, dict) else dict(type="func", exp=str(prefill or ""))
        a = self._act_new(wide=True)
        self._border("bad")
        self._lbl(a, "Ghi lỗi · %s" % label, 10, C["fg"], True).pack(fill="x")
        kind = tk.StringVar(value=prefill.get("type", "func"))
        rf = tk.Frame(a, bg=C["bg"])
        rf.pack(fill="x", pady=(4, 2))
        body = tk.Frame(a, bg=C["bg"])
        body.pack(fill="x")
        ents = {}

        def row(key, lab, lines=0):
            fr = tk.Frame(body, bg=C["bg"])
            self._lbl(fr, lab, 8, C["mute"], True).pack(fill="x")
            if lines:                                   # chi tiết lỗi EX / menu code: dán nhiều dòng, có thanh cuộn
                tf, e = self._textbox(fr, str(prefill.get(key, "")), height=lines)
                tf.pack(fill="x", pady=(1, 5))
            else:
                e = tk.Entry(fr, font=("Segoe UI", 10), relief="solid", bd=1)
                e.insert(0, str(prefill.get(key, ""))[:1000])
                e.pack(fill="x", pady=(1, 5), ipady=2)
            ents[key] = (fr, e)

        def val(e):
            return e.get("1.0", "end-1c") if isinstance(e, tk.Text) else e.get()

        def swap():
            ex = kind.get() == "ex"
            for fr, e in ents.values():
                fr.pack_forget()
            for k in (("detail", "code") if ex else ("action", "exp", "act")):
                ents[k][0].pack(fill="x")
            self._place()
            ents["detail" if ex else "action"][1].focus_set()

        for t, v in (("Lỗi chức năng / dữ liệu", "func"), ("Lỗi EX – hệ thống", "ex")):
            tk.Radiobutton(rf, text=t, value=v, variable=kind, command=swap, bg=C["bg"], fg=C["fg"], activebackground=C["bg"],
                           selectcolor=C["bg"], font=("Segoe UI", 9)).pack(side="left", padx=(0, 10))
        row("action", "Thao tác (Lưu / Thêm / Sửa / Xóa / Import / …)")
        row("exp", "Dữ liệu mong đợi")
        row("act", "Dữ liệu thực tế")
        row("detail", "Chi tiết lỗi EX (Ctrl+Shift+E rồi dán – dán được nhiều dòng)", 12)
        row("code", "Menu code (Ctrl+Shift+F)", 4)

        def save():
            out = dict(type=kind.get(), **{k: val(e).strip() for k, (fr, e) in ents.items()})
            self._unfocus()
            if cont:
                self._act_done("Đã ghi lỗi – lỗi vào menu Lỗi khi kết quả về console. Luồng này dừng lại.", rq, out)
            else:
                rq.put(out)

        def back():
            self._unfocus()
            if cont:
                self._act_err(label, (prefill.get("exp", ""), prefill.get("act", "")), rq)
            else:
                rq.put(None)

        f = tk.Frame(a, bg=C["bg"])
        f.pack(fill="x", pady=(4, 0))
        self._btn(f, "Lưu lỗi", save, C["bad"]).pack(side="left", padx=(0, 6))
        self._btn(f, "Quay lại" if cont else "Không ghi chi tiết", back, solid=False).pack(side="left")
        for fr, e in ents.values():
            if not isinstance(e, tk.Text):              # ô nhiều dòng: Enter xuống dòng, không lưu
                e.bind("<Return>", lambda ev: save())
        swap()
        self._style(True)
        self.root.after(80, lambda: self._focus(ents["action"][1] if kind.get() != "ex" else ents["detail"][1]))

    def _act_done(self, msg, rq, result):
        C = self.C
        a = self._act_new(C["okbg"])
        self._border("ok")
        self._lbl(a, msg, 9, C["fg"], False, self.W - 60, bg=C["okbg"]).pack(fill="x", padx=10, pady=(8, 4))
        f = self.tk.Frame(a, bg=C["okbg"])
        f.pack(fill="x", padx=10, pady=(2, 10))
        self._btn(f, "Tiếp tục  ▸", lambda: rq.put(result), C["acc"]).pack(side="left")
        self._place()


CAP = Caption()


class Node:
    """Phần tử UIA đọc sẵn bằng MỘT lần gọi (CacheRequest): loại, tên, id, lớp, toạ độ, ẩn/hiện, giá trị.
    Duyệt cây kiểu cũ (descendants(control_type=…) nhiều lần + hỏi từng thuộc tính) tốn hàng nghìn lần gọi chéo tiến trình
    – mỗi lần tìm vài giây; bản này một lần quét cả cây. `wrap()` mới tạo wrapper pywinauto khi cần bấm/gõ."""
    __slots__ = ("ct", "name", "aid", "cls", "rect", "off", "val", "en", "_e", "_w")

    def __init__(self, e, ct, name, aid, cls, rect, off, val, en=True):
        self._e, self.ct, self.name, self.aid, self.cls, self.rect, self.off, self.val, self._w = e, ct, name, aid, cls, rect, off, val, None
        self.en = en                # IsEnabled – nút đang mờ thì không ưu tiên

    @property
    def visible(self):
        l, t, r, b = self.rect
        return not self.off and r > l and b > t

    def inside(self, rc):
        l, t, r, b = self.rect
        cx, cy = (l + r) / 2, (t + b) / 2
        return rc[0] <= cx <= rc[2] and rc[1] <= cy <= rc[3]

    def wrap(self):
        if self._w is None:
            from pywinauto.controls.uiawrapper import UIAWrapper
            from pywinauto.uia_element_info import UIAElementInfo
            self._w = UIAWrapper(UIAElementInfo(self._e))
        return self._w


_SCAN = {}


def uia_scan(root):
    """Mọi phần tử con của `root` (wrapper UIA) dưới dạng Node – một lần FindAllBuildCache. Lỗi → None (dùng cách cũ)."""
    try:
        if "cr" not in _SCAN:
            from pywinauto.uia_defines import IUIA
            u = IUIA()
            cr = u.iuia.CreateCacheRequest()
            for pid in (30005, 30003, 30011, 30012, 30001, 30022, 30045, 30010):   # Name, ControlType, AutomationId, ClassName,
                cr.AddProperty(pid)                                       # BoundingRectangle, IsOffscreen, Value, IsEnabled
            _SCAN.update(u=u, cr=cr, ids=dict(u.known_control_type_ids))
        u, cr, ids = _SCAN["u"], _SCAN["cr"], _SCAN["ids"]
        arr = root.element_info.element.FindAllBuildCache(4, u.true_condition, cr)     # 4 = TreeScope_Descendants
        out = []
        for i in range(arr.Length):
            e = arr.GetElement(i)
            try:
                rc = e.CachedBoundingRectangle
                rect = (rc.left, rc.top, rc.right, rc.bottom)
            except Exception:
                rect = (0, 0, 0, 0)
            try:
                val = e.GetCachedPropertyValue(30045)
                val = val if isinstance(val, str) else ""
            except Exception:
                val = ""
            try:
                en = bool(e.CachedIsEnabled)
            except Exception:
                en = True
            try:
                out.append(Node(e, ids.get(e.CachedControlType, ""), nfc(e.CachedName or ""), e.CachedAutomationId or "",
                                e.CachedClassName or "", rect, bool(e.CachedIsOffscreen), nfc(val), en))
            except Exception:
                continue
        return out
    except Exception as e:
        if not _SCAN.get("warned"):
            _SCAN["warned"] = True
            print("   (quét nhanh UIA không dùng được – tìm theo cách cũ: %s)" % e)
        return None


_NHANH = []


def quet_nhanh():
    """Thay `descendants()` của pywinauto: đọc sẵn tên, loại, id, lớp, toạ độ, ẩn / hiện, bật / mờ của mọi phần tử trong MỘT lần gọi.
    Bản gốc hỏi Edusoft từng thuộc tính của từng phần tử (màn hình 2.000 phần tử = hàng chục nghìn lượt hỏi chéo tiến trình, vài giây mỗi lần tìm).
    Giá trị đọc sẵn chỉ dùng trong HAN giây, sau đó hỏi lại Edusoft. Không quét được thì dùng bản gốc."""
    if _NHANH:
        return
    _NHANH.append(1)
    try:
        from pywinauto.controls.uiawrapper import UIAWrapper
        from pywinauto.uia_defines import IUIA
        from pywinauto.uia_element_info import UIAElementInfo
        from pywinauto.win32structures import RECT
        u = IUIA()
        loai_ten, loai_so = dict(u.known_control_type_ids), dict(u.known_control_types)
        cr = u.iuia.CreateCacheRequest()
        for pid in (30005, 30003, 30011, 30012, 30001, 30022, 30010, 30020):
            cr.AddProperty(pid)
    except Exception as e:
        print("   (không bật được quét nhanh: %s)" % e)
        return
    HAN, goc = 0.6, UIAWrapper.descendants

    class DocSan(UIAElementInfo):
        def __init__(self, e, t):
            self._t = t
            super(DocSan, self).__init__(e)

        def _con(self):
            return time.time() - self._t < HAN

        def _lay(self, ten, sau):
            if self._con():
                try:
                    return sau(getattr(self._element, "Cached" + ten))
                except Exception:
                    pass
            return None

        def _thay(self, ten, sau, cu):
            v = self._lay(ten, sau)
            return cu() if v is None else v
        name = property(lambda s: s._thay("Name", lambda v: v or "", s._get_current_name))
        class_name = property(lambda s: s._thay("ClassName", lambda v: v or "", s._get_current_class_name))
        control_type = property(lambda s: s._thay("ControlType", lambda v: loai_ten[v], s._get_current_control_type))
        handle = property(lambda s: s._thay("NativeWindowHandle", int, s._get_current_handle))
        visible = property(lambda s: s._thay("IsOffscreen", lambda v: not v, s._get_current_visible))
        enabled = property(lambda s: s._thay("IsEnabled", bool, lambda: bool(s._element.CurrentIsEnabled)))
        automation_id = property(lambda s: s._thay("AutomationId", lambda v: v or "", lambda: UIAElementInfo.automation_id.fget(s)))

        @property
        def rectangle(self):
            def doi(b):
                r = RECT()
                r.left, r.top, r.right, r.bottom = b.left, b.top, b.right, b.bottom
                return r
            return self._thay("BoundingRectangle", doi, lambda: UIAElementInfo.rectangle.fget(self))

        @property
        def rich_text(self):                              # chỉ ô nhập / văn bản mới có chữ khác tên
            if self._con() and self.control_type not in ("Edit", "Document"):
                return self.name
            return self._get_current_rich_text()

    def con(self, **k):
        if set(k) - {"control_type"}:
            return goc(self, **k)
        try:
            ct = k.get("control_type")
            dk = u.iuia.CreatePropertyCondition(30003, loai_so[ct]) if ct else u.true_condition
            arr = self.element_info.element.FindAllBuildCache(4, dk, cr)
            t = time.time()
            return [UIAWrapper(DocSan(arr.GetElement(i), t)) for i in range(arr.Length)]
        except Exception:
            return goc(self, **k)
    UIAWrapper.descendants = con


def cua_so_pid(pid):
    """Handle các cửa sổ cấp cao đang hiện của tiến trình: [(handle, rộng, cao)], trên cùng trước. Hỏi thẳng Windows, không qua UI Automation."""
    u, W, ct, out = Nen.nap(), Nen.W, Nen.ct, []

    def cb(h, _):
        if u.IsWindowVisible(h):
            p, r = W.DWORD(), W.RECT()
            u.GetWindowThreadProcessId(h, ct.byref(p))
            if p.value == pid:
                u.GetWindowRect(h, ct.byref(r))
                out.append((h, r.right - r.left, r.bottom - r.top))
        return True
    u.EnumWindows(ct.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)(cb), 0)
    return out


def chu_cua_so(h):
    b = Nen.nap() and Nen.ct.create_unicode_buffer(300)
    Nen.u.GetWindowTextW(h, b, 300)
    return nfc(b.value)


def dap_ung(h, ms=250):
    """Cửa sổ có đang rảnh không (trả lời ngay một thông điệp trống). Không hỏi được → coi là rảnh."""
    try:
        return bool(Nen.nap().SendMessageTimeoutW(h, 0, 0, 0, 2, ms, None)) or not Nen.u.IsWindow(h)
    except Exception:
        return True


CONSOLE_CLS = ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS")


def console_handles():
    """Cửa sổ dòng lệnh đang hiện (cmd/conhost hoặc Windows Terminal), trừ cửa sổ của chính bộ test."""
    own = 0
    try:
        import ctypes
        own = ctypes.windll.kernel32.GetConsoleWindow() or 0
    except Exception:
        pass
    out = set()
    for cls in CONSOLE_CLS:
        try:
            for w in Desktop(backend="win32").windows(class_name=cls, visible_only=True):
                if w.handle != own:
                    out.add(w.handle)
        except Exception:
            continue
    return out


def cung_ban(exe):
    """Số tiến trình (pid) của các Edusoft đang mở từ ĐÚNG file exe này. Edusoft mở từ thư mục khác (bản của trường, bản khác) không tính:
    Edusoft cho mở nhiều cửa sổ cùng lúc, bộ test chỉ đụng tiến trình do nó mở."""
    try:
        import ctypes, subprocess
        from ctypes import wintypes as W
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype, k.OpenProcess.argtypes = W.HANDLE, [W.DWORD, W.BOOL, W.DWORD]
        k.CloseHandle.argtypes = [W.HANDLE]
        k.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
        o = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + Path(exe).name, "/FO", "CSV", "/NH"], capture_output=True, timeout=15, creationflags=0x08000000).stdout
        chuan = lambda p: os.path.normcase(os.path.realpath(p))
        ra = set()
        for pid in re.findall(rb'^"[^"]*","(\d+)"', o, re.M):
            h = k.OpenProcess(0x1000, False, int(pid))
            if h:
                b, n = ctypes.create_unicode_buffer(1024), W.DWORD(1024)
                if k.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(n)) and chuan(b.value) == chuan(exe):
                    ra.add(int(pid))
                k.CloseHandle(h)
        return ra
    except Exception:
        return set()


# ---------------------------------------------------------------- Edusoft
def bo_nut(chu):
    """Bỏ tên nút / nút cửa sổ ở hai đầu chữ đọc từ hộp thoại: "OK Đăng nhập không thành công Close" → câu báo."""
    nut = r"(?:OK|Close|Đóng|Đồng ý|System|Minimize|Maximize|Restore)"
    return re.sub(r"^(?:%s\s+)+|(?:\s+%s)+$" % (nut, nut), "", chu) or chu


class SaiMatKhau(RuntimeError):
    """Edusoft báo không cho đăng nhập (câu báo giống nhau khi sai mật khẩu và khi máy chủ lỗi)."""


def go_duoc():
    """Có cửa sổ đen để người test gõ hay không."""
    return bool(sys.stdin and sys.stdin.isatty())


def hoi_mk_lai(account, ly_do):
    """Hỏi lại mật khẩu ở cửa sổ đen. Chạy ẩn thì tiến trình ngoài hỏi. Để trống = không đổi."""
    CAP.show("Đăng nhập", ly_do + " – nhập lại mật khẩu ở cửa sổ đen")
    if isinstance(CAP, CaptionXa):
        return CAP.goi("mk_lai", ly_do) or ""
    if not go_duoc():
        return ""
    print("   " + ly_do)
    print("   Nhập lại mật khẩu. Nếu chắc mật khẩu đúng thì để trống, nhấn Enter: khi đó là máy chủ Edusoft đang lỗi.")
    moi = ask_password("edusoft", account, reask=True)
    con_show(False)
    return moi


class Edusoft:
    def __init__(self):
        self.exe = CFG.get("exe", "")
        self.app = None
        self.main = None
        self.login = None
        self.version = ""
        self.cons_before = set()
        self.cua_nguoi = set()      # Edusoft người dùng đã mở sẵn từ cùng file exe – không bao giờ bám vào, không đóng
        self.say_cb = None          # Run gắn hàm ghi nhật ký của lượt chạy
        self.updated = ""           # bản Edusoft vừa tự cập nhật lên (nếu có)
        self.last_pick = ""         # cảnh báo của lần tìm gần nhất (nhiều chỗ ngang nhau / nút đang mờ)
        self.ui_map = {}            # bảng nhãn → AutomationId theo menu (console tra từ edusoft-catalog.json, gửi kèm kịch bản)
        self.map_notes = []         # nhãn đã đổi sang #Id theo bảng – Run ghi vào ghi chú bước
        self.last_menu = ""
        quet_nhanh()

    def _say(self, msg):
        try:
            (self.say_cb or (lambda m: print("  ", m)))(msg)
        except Exception:
            pass

    # --- tìm phần tử
    def pid(self):
        try:
            return self.app.process
        except Exception:
            return None

    def top_handles(self):
        """Mọi cửa sổ cấp cao nhất đang hiện của tiến trình Edusoft, kể cả hộp thoại thông báo
        (lấy qua Win32 – UI Automation hay xếp thông báo vào trong cửa sổ cha nên dễ bỏ sót)."""
        pid = self.pid()
        if not pid:
            return []
        try:
            return [h for h, rong, cao in cua_so_pid(pid) if rong >= 150 and cao >= 60]
        except Exception:
            pass
        out = []
        try:
            for w in Desktop(backend="win32").windows(process=pid, visible_only=True):
                try:
                    r = w.rectangle()
                    if r.width() >= 150 and r.height() >= 60:
                        out.append(w.handle)
                except Exception:
                    continue
        except Exception:
            pass
        return out

    def uia(self, handle):
        try:
            from pywinauto.controls.uiawrapper import UIAWrapper
            from pywinauto.uia_element_info import UIAElementInfo
        except ImportError:
            return Desktop(backend="uia").window(handle=handle).wrapper_object()
        return UIAWrapper(UIAElementInfo(int(handle)))

    # --- chờ: vừa xong là đi tiếp, không nghỉ cứng
    def lang(self, toi_da=1.0, it_nhat=0.1):
        """Chờ Edusoft làm xong việc vừa gửi: cửa sổ rảnh và danh sách cửa sổ không đổi qua ba lần xem liền nhau. Đang bận thì chờ tiếp (tối đa 30 giây)."""
        t0, cu, lap = time.time(), None, 0
        while True:
            xem_dung()
            try:
                hs = tuple(sorted(self.all_handles()))
                ranh = all(dap_ung(h) for h in hs)
            except Exception:
                hs, ranh = None, True
            t = time.time() - t0
            lap = lap + 1 if ranh and hs == cu else 0
            cu = hs
            if (lap >= 2 and t >= it_nhat) or t > 30 or (ranh and t >= toi_da):
                return
            time.sleep(0.04)

    def cho_toi(self, dk, toi_da, nhip=0.1):
        """Chờ tới khi `dk()` đúng (trả giá trị của nó) hoặc hết giờ (None)."""
        end = time.time() + toi_da
        while True:
            xem_dung()
            v = dk()
            if v:
                return v
            if time.time() > end:
                return None
            time.sleep(nhip)

    def all_handles(self):
        """Mọi cửa sổ cấp cao đang hiện của Edusoft, kể cả danh sách thả xuống nhỏ (không lọc kích thước)."""
        pid = self.pid()
        try:
            return {h for h, _, _ in cua_so_pid(pid)} if pid else set()
        except Exception:
            pass
        try:
            return {w.handle for w in Desktop(backend="win32").windows(process=pid, visible_only=True)} if pid else set()
        except Exception:
            return set()

    def new_popups(self, before):
        """Cửa sổ mới hiện ra so với `before` (all_handles), gồm cả danh sách thả xuống của ô tra cứu / ô lưới."""
        main_h = getattr(self.main, "handle", None)
        out = []
        for h in self.all_handles() - set(before or ()):
            if h == main_h:
                continue
            try:
                w = self.uia(h)
                r = w.rectangle()
                if r.width() >= 20 and r.height() >= 15:
                    out.append(w)
            except Exception:
                continue
        return out

    def windows(self):
        hs = self.top_handles()
        if hs:
            out = []
            for h in hs:
                try:
                    out.append(self.uia(h))
                except Exception:
                    pass
            return out
        try:
            return self.app.windows()
        except Exception:
            return []

    def find(self, text, root=None, types=None, timeout=8, exact=False):
        root = root or self.main
        want = norm(text)
        end = time.time() + timeout
        while True:
            best = None
            for el in root.descendants():                # một lần quét (quet_nhanh)
                try:
                    if types and el.element_info.control_type not in types:
                        continue
                    name = norm(el.window_text())
                    if not name:
                        continue
                    if name == want or (not exact and (name.startswith(want) or (want.startswith(name.rstrip(".…")) and len(name) > 8))):
                        if el.is_visible():
                            best = el
                            if name == want:
                                break
                except Exception:
                    continue
            if best is not None:
                return best
            if time.time() > end:
                raise LookupError("Không tìm thấy \"%s\" trên màn hình" % text)
            time.sleep(0.2)

    def field_near(self, label):
        """Ô nhập nằm bên phải (hoặc ngay dưới) nhãn có chữ `label`."""
        lab = self.find(label, types=("Text", "Group", "Pane", "Custom"))
        lr = lab.rectangle()
        cands = []
        for el in self.main.descendants(control_type="Edit"):
            try:
                if not el.is_visible():
                    continue
                r = el.rectangle()
                same_row = abs((r.top + r.bottom) / 2 - (lr.top + lr.bottom) / 2) < 14 and r.left >= lr.left
                below = 0 <= r.top - lr.bottom < 40 and abs(r.left - lr.left) < 60
                if same_row or below:
                    cands.append((abs(r.left - lr.right) + abs(r.top - lr.top), el))
            except Exception:
                continue
        if not cands:
            raise LookupError("Không thấy ô nhập cạnh nhãn \"%s\"" % label)
        return sorted(cands, key=lambda x: x[0])[0][1]

    # --- thao tác hiện rõ
    def mark(self, el):
        if VIDEO_ON:
            glide_to(el)
        try:
            el.draw_outline(colour="red", thickness=3)
        except Exception:
            pass
        time.sleep(ACTION_DELAY)

    @staticmethod
    def _win_at(x, y):
        """Cửa sổ cấp cao nằm TRÊN CÙNG tại điểm (x, y): (handle, pid, tiêu đề, trong suốt với chuột?). Lỗi → None."""
        try:
            import ctypes
            from ctypes import wintypes
            u = ctypes.windll.user32
            u.WindowFromPoint.restype = wintypes.HWND
            u.WindowFromPoint.argtypes = [wintypes.POINT]
            u.GetAncestor.restype = wintypes.HWND
            u.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
            h = u.WindowFromPoint(wintypes.POINT(int(x), int(y)))
            if not h:
                return None
            root = u.GetAncestor(h, 2) or h
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(wintypes.HWND(root), ctypes.byref(pid))
            buf = ctypes.create_unicode_buffer(200)
            u.GetWindowTextW(wintypes.HWND(root), buf, 200)
            u.GetWindowLongW.restype = ctypes.c_long
            exs = u.GetWindowLongW(wintypes.HWND(root), -20)          # GWL_EXSTYLE
            return int(root), pid.value, buf.value, bool(exs & 0x20)  # WS_EX_TRANSPARENT: chuột đi xuyên qua
        except Exception:
            return None

    def blocker(self, el):
        """Điểm bấm (tâm phần tử) có thuộc đúng cửa sổ chứa phần tử không. Đúng / không kiểm được → None;
        bị che → (handle, pid, tiêu đề) của cửa sổ đang nằm trên."""
        try:
            r = el.rectangle()
            x, y = (r.left + r.right) // 2, (r.top + r.bottom) // 2
        except Exception:
            return None
        own = self.root_handle(el)
        hit = self._win_at(x, y)
        if not own or hit is None:
            return None
        h, pid, title, transparent = hit
        if h == own or transparent:
            return None
        return h, pid, title

    def clear_point(self, el, wait=3.0):
        """Bảo đảm điểm bấm không bị che (popup tiến trình của bộ test ở góc phải dưới, cửa sổ app khác, hộp thoại Edusoft
        khác đang nằm trên). → True nếu đã ẩn popup của bộ test (gọi CAP.hidden(False) sau khi bấm). Vẫn bị che → LookupError
        (trước đây bấm luôn theo toạ độ nên trúng phần tử khác)."""
        hid = False
        if NEN:                                         # chạy ẩn: cú bấm gửi thẳng tới cửa sổ chứa phần tử, không có gì che
            return hid
        end = time.time() + wait
        while True:
            b = self.blocker(el)
            if b is None:
                return hid
            h, pid, title = b
            if pid == os.getpid() and not hid:          # popup tiến trình / cửa sổ xem của chính bộ test
                CAP.hidden(True)
                hid = True
                continue
            if pid != self.pid():                       # cửa sổ app khác (console, trình duyệt…) đè lên Edusoft
                try:
                    oh = self.root_handle(el)
                    if oh:
                        self.uia(oh).set_focus()
                        time.sleep(0.3)
                except Exception:
                    pass
            if time.time() > end:                       # hộp thoại / form Edusoft khác đang nằm trên (hoặc vẫn bị che)
                if hid:
                    CAP.hidden(False)
                try:
                    nm = el.window_text()
                except Exception:
                    nm = "?"
                raise LookupError("Không bấm được \"%s\": điểm bấm đang bị cửa sổ \"%s\" che%s" % (
                    nm, title or "(không tên)", "" if pid == self.pid() else " (không phải Edusoft)"))
            time.sleep(0.5)

    def click(self, el, double=False):
        self.mark(el)
        hid = self.clear_point(el)
        try:
            (el.double_click_input if double else el.click_input)()
        finally:
            if hid:
                CAP.hidden(False)
        time.sleep(ACTION_DELAY)

    def type_into(self, el, value):
        self.mark(el)
        el.click_input()
        pkb.send_keys("{END}" + "{BACKSPACE}" * 40, pause=0.005)
        pkb.send_keys(esc_keys(value), with_spaces=True, pause=TYPE_PAUSE)
        time.sleep(ACTION_DELAY)

    def field_value(self, el):
        for get in (lambda: el.get_value(), lambda: el.iface_value.CurrentValue, lambda: el.window_text()):
            try:
                v = get()
                if v is not None:
                    return nfc(v)
            except Exception:
                continue
        return None

    def root_handle(self, el):
        """Cửa sổ cấp cao THẬT chứa phần tử (Win32 GetAncestor GA_ROOT). Không dùng top_level_parent() của UIA:
        UIA xếp form con của Edusoft (vd "Chi tiết lý lịch sinh viên" khi bấm Thêm mới 1 SV, Danh sách lớp…) vào trong
        cửa sổ chính nên top_level_parent() trả về cửa sổ chính – lượt 03/11 01:05 vì thế đã tự đóng nhầm form."""
        e = el
        for _ in range(40):
            if e is None:
                return None
            try:
                h = e.element_info.handle
            except Exception:
                h = None
            if h:
                try:
                    import ctypes
                    return ctypes.windll.user32.GetAncestor(h, 2) or h
                except Exception:
                    return h
            try:
                e = e.parent()
            except Exception:
                return None
        return None

    def is_form(self, w):
        """Form nhập liệu / chọn (có khung nhập AQDetailRight, lưới, tab) – KHÁC hộp thông báo; kit không tự đóng form."""
        nodes = uia_scan(w)
        if nodes is not None:
            return any(nd.aid in ("AQDetailRight", "AQViewL", "viewDataCtrl") or nd.ct in ("Table", "DataGrid", "Tab") for nd in nodes)
        try:
            for el in w.descendants():
                ei = el.element_info
                if ei.automation_id in ("AQDetailRight", "AQViewL", "viewDataCtrl") or ei.control_type in ("Table", "DataGrid", "Tab"):
                    return True
        except Exception:
            pass
        return False

    def focus(self, el):
        """Đưa con trỏ bàn phím vào đúng phần tử qua UI Automation (không bấm theo toạ độ màn hình,
        vì toạ độ hay lệch khi máy có 2 màn hình / tỉ lệ hiển thị khác nhau)."""
        try:
            h = self.root_handle(el)
            (self.uia(h) if h else el.top_level_parent()).set_focus()
        except Exception:
            pass
        try:
            el.set_focus()
        except Exception:
            return False
        try:
            end = time.time() + 0.3
            while not el.has_keyboard_focus():
                if time.time() > end:
                    return False
                time.sleep(0.03)
            return True
        except Exception:
            # Không kiểm được con trỏ đang ở đâu → coi như CHƯA vào (press() sẽ bấm chuột). Trước đây coi là vào rồi
            # và gửi Space: ở hộp "Xác nhận xóa…?" con trỏ mặc định nằm ở Không → Space bấm nhầm Không (lượt 03/11).
            return False

    def set_field(self, el, value, secret=False):
        """Điền ô nhập bằng BÀN PHÍM THẬT (Edusoft/DevExpress chỉ ghi nhận giá trị khi được gõ):
        đưa con trỏ vào đúng ô qua UI Automation (không bấm theo toạ độ), xác nhận ô đang có con trỏ,
        xóa bằng End + Backspace rồi gõ. Ô thường được đọc lại để kiểm tra. Trả về True nếu đúng."""
        self.close_dialogs(3, keep=self.root_handle(el))   # chỉ đóng hộp thông báo, không đóng form chứa ô
        value = str(value)
        self.mark(el)
        for attempt in range(3):
            if not self.focus(el):
                if attempt < 2:
                    time.sleep(0.5)
                    continue
                try:
                    el.click_input()          # lần cuối: bấm thẳng vào ô
                    time.sleep(0.2)
                except Exception:
                    continue
            cu = None if secret or attempt else self.field_value(el)     # biết chữ đang có thì chỉ xóa đúng chừng đó
            pkb.send_keys("{END}" + "{BACKSPACE}" * (60 if cu is None else min(60, len(cu) + 3)), pause=0.003)
            if not self.focus(el):
                continue
            if value:
                pkb.send_keys(esc_keys(value), with_spaces=True, pause=TYPE_PAUSE)
            if secret:
                self.lang(0.3)
                return True

            def dung():
                got = self.field_value(el)
                return got is None or got.strip() == value
            if self.cho_toi(dung, 0.4, 0.05):
                return True
        return False

    def press(self, el):
        """Bấm nút: hiện khung đỏ, đưa con trỏ vào nút rồi nhấn phím Space (không bấm theo toạ độ;
        không dùng Invoke vì Invoke có thể treo khi nút mở hộp thoại)."""
        self.mark(el)
        if self.focus(el):
            pkb.send_keys("{SPACE}")
        else:
            el.click_input()
        time.sleep(ACTION_DELAY)

    def dialogs_other(self):
        skip = {getattr(self.login, "handle", None), getattr(self.main, "handle", None)}
        return [d for d in self.windows() if d.handle not in skip]

    def wait_dialog(self, timeout=8):
        end = time.time() + timeout
        while time.time() < end:
            ds = self.dialogs_other()
            if ds:
                self.lang(0.6, 0.2)                      # hộp vẽ xong rồi mới đọc
                return self.dialogs_other() or ds
            if self.find_main() is not None:
                return []
            time.sleep(0.15)
        return []

    def close_dialogs(self, timeout=8, keep=None, forms=False):
        """Đóng THÔNG BÁO: bấm nút Đóng/OK NẰM TRONG hộp thoại (không đụng nút Đóng của khung đăng nhập);
        không có nút thì Enter; vẫn còn thì gửi lệnh đóng cửa sổ. Chờ tới khi không còn hộp thoại.
        Form nhập liệu / chọn (is_form) KHÔNG bị đóng trừ khi forms=True – các menu Edusoft hay mở form con
        (Thêm mới 1 SV, Danh sách lớp, Import…) và bước tiếp theo cần form đó."""
        end = time.time() + timeout
        tries = 0
        formc = {}

        def targets():
            out = []
            for d in self.dialogs_other():
                if d.handle == keep:
                    continue
                if not forms:
                    if d.handle not in formc:
                        formc[d.handle] = self.is_form(d)
                    if formc[d.handle]:
                        continue
                out.append(d)
            return out

        while time.time() < end:
            ds = targets()
            if not ds:
                if tries:                                # vừa đóng hộp thoại: trả con trỏ về khung đăng nhập
                    if self.login is not None and self.main is None:
                        try:
                            self.login.set_focus()
                        except Exception:
                            pass
                    self.lang(0.4)
                return True
            tries += 1
            for d in ds:
                try:
                    d.set_focus()
                except Exception:
                    pass
                done = False
                if tries <= 2:
                    el = self.dialog_button(d, ("đóng", "ok", "close"), ("không", "no", "hủy", "cancel"), ("đồng ý",))
                    if el is not None:
                        self.press(el)
                        done = True
                if not done and tries <= 3:
                    pkb.send_keys("{ENTER}")
                elif not done:
                    try:
                        Desktop(backend="win32").window(handle=d.handle).wrapper_object().close()
                    except Exception:
                        pass
            self.cho_toi(lambda: not {d.handle for d in ds} & set(self.top_handles()), 0.8)
        return not targets()

    def kill(self):
        try:
            if self.app is not None:
                self.app.kill()
        except Exception:
            pass
        end = time.time() + 2
        while self.alive() and time.time() < end:          # không dùng cho_toi: người test đã bấm Dừng thì vẫn phải đóng cho xong
            time.sleep(0.1)
        self.app = self.main = self.login = None

    def dung_lai(self, san):
        """Bám vào Edusoft bộ test đã để mở sẵn từ lượt trước (đã đăng nhập). Có gì không ổn (mất phiên, treo, đang hiện hộp thoại…) thì
        đóng nó, trả False để mở mới – không bao giờ chạy tiếp trên một cửa sổ đang dở dang."""
        t0 = time.time()
        try:
            self.main = self.login = None
            self.cons_before = console_handles()
            self.cua_nguoi = cung_ban(self.exe) - {san["pid"]}
            self.app = Application(backend="uia").connect(process=san["pid"], timeout=5)
            w = self.main = self.find_main()
            if w is None:
                raise RuntimeError("không thấy màn hình chính")
            if not dap_ung(w.handle, 5000):
                raise RuntimeError("Edusoft không phản hồi")
            ds = self.dialogs()                          # mất phiên / máy chủ cập nhật: Edusoft tự hiện hộp báo
            if ds or not Nen.nap().IsWindowEnabled(w.handle):
                raise RuntimeError("đang hiện thông báo: " + " / ".join(" ".join((self.dialog_text(x) or "").split())[:120] for x in ds))
            if not self.wait_main(5):
                raise RuntimeError("màn hình chính chưa sẵn sàng")
            self._say("Dùng lại Edusoft đang mở sẵn, khỏi đăng nhập lại (%.1f giây)" % (time.time() - t0))
            return True
        except Exception as e:
            self._say("Không dùng lại được Edusoft đang mở sẵn (%s) – mở mới" % e)
            dong_pid(san)
            self.app = self.main = self.login = None
            return False

    def cac_tab(self):
        return [t for t in (nfc(x.window_text() or "") for x in self.main.descendants(control_type="TabItem")) if t]

    def don_sach(self, tab0):
        """Tắt mọi thứ kịch bản để lại, đưa Edusoft về như lúc vừa đăng nhập. → "" nếu sạch, không thì lý do."""
        if not self.alive() or self.find_main() is None:
            return "Edusoft đã đóng"
        k = KiemMenu(type("R", (), {"es": self}))
        k.don("", tab0, {self.main.handle})
        con = k.moi(tab0, self.cac_tab())
        if con:
            return "còn màn hình đang mở: " + ", ".join(con[:3])
        ds = self.dialogs()
        if ds:
            return "còn cửa sổ đang mở: " + " ".join((ds[0].window_text() or "").split())[:80]
        if not dap_ung(self.main.handle, 3000) or not Nen.nap().IsWindowEnabled(self.main.handle):
            return "Edusoft đang bận"
        return ""

    def restart_to_login(self):
        self.kill()
        self.launch()
        return self.wait_login(60)

    # --- khởi động & đăng nhập (CHUNG-001)
    def launch(self):
        CAP.show("Mở Edusoft", self.exe)
        self.main = self.login = None           # mở lại giữa chừng: bỏ cửa sổ của lần trước, không thì wait_login không nhận khung đăng nhập mới
        if not os.path.isfile(self.exe):
            raise FileNotFoundError("Không tìm thấy file: " + self.exe)
        self.cons_before = console_handles()     # cửa sổ dòng lệnh có sẵn (kể cả của bộ test) – không tính là trình cập nhật
        self.cua_nguoi = cung_ban(self.exe) - {self.pid()}
        self.app = Application(backend="uia").start('"%s"' % self.exe, work_dir=str(Path(self.exe).parent), timeout=90)

    # --- Edusoft tự cập nhật khi mở: hiện cửa sổ dòng lệnh "Starting client update… / Updating version 2026.11K.39…"
    def alive(self):
        try:
            return bool(self.app is not None and self.app.is_process_running())
        except Exception:
            return False

    def updater_windows(self):
        """Cửa sổ dòng lệnh MỚI hiện ra sau khi mở Edusoft = trình cập nhật client của Edusoft."""
        return sorted(console_handles() - self.cons_before)

    def console_text(self, h):
        """Đọc chữ trong cửa sổ dòng lệnh (UIA TextPattern của conhost) – chỉ để ghi nhật ký, đọc không được thì thôi."""
        parts = []
        try:
            w = self.uia(h)
            parts.append(w.window_text())
            for d in w.descendants()[:30]:
                try:
                    parts.append(d.window_text())
                    parts.append(d.iface_text.DocumentRange.GetText(-1))
                except Exception:
                    continue
        except Exception:
            pass
        return " ".join(p for p in parts if p)

    def wait_update(self, limit=900):
        """Có trình cập nhật của Edusoft đang chạy thì CHỜ nó xong (không gõ phím / bấm gì vào cửa sổ đó),
        rồi bám lại vào Edusoft mở lại sau cập nhật (tự mở nếu trình cập nhật không mở). Trả về True nếu đã chờ."""
        ups = self.updater_windows()
        if not ups:
            return False
        txt = " ".join(self.console_text(h) for h in ups)
        m = re.search(r"updating\s+version\s+([\w.]+?)\.*(?:\s|$)", txt, re.I)
        ver = m.group(1) if m else ""
        t0 = time.time()
        self._say("Edusoft đang tự cập nhật%s (cửa sổ dòng lệnh \"Starting client update\") – chờ cập nhật xong rồi mới đăng nhập"
                  % (" lên bản " + ver if ver else ""))
        while self.updater_windows():
            xem_dung()                              # thôi chờ, trình cập nhật vẫn chạy tiếp
            el = time.time() - t0
            CAP.show("Edusoft đang cập nhật%s" % (" " + ver if ver else ""),
                     "Chờ cập nhật xong (%d giây) – không tắt cửa sổ dòng lệnh" % el)
            if el > limit:
                raise RuntimeError("Edusoft tự cập nhật quá %d phút vẫn chưa xong – kiểm tra cửa sổ dòng lệnh \"Updating version\" "
                                   "(mạng / quyền ghi thư mục Edusoft) rồi chạy lại" % (limit // 60))
            if not ver:
                m = re.search(r"updating\s+version\s+([\w.]+?)\.*(?:\s|$)", " ".join(self.console_text(h) for h in self.updater_windows()), re.I)
                ver = m.group(1) if m else ""
            time.sleep(2)
        self.updated = ver or "bản mới"
        self._say("Edusoft cập nhật xong sau %d giây%s" % (time.time() - t0, (" – bản " + ver) if ver else ""))
        self.cons_before = console_handles()
        self.reattach()
        return True

    def reattach(self, wait=45):
        """Sau khi cập nhật, Edusoft thường được mở lại thành tiến trình mới: bám vào tiến trình đó; không thấy thì tự mở lại."""
        end = time.time() + wait
        while time.time() < end:
            if self.updater_windows():          # trình cập nhật chạy tiếp đợt nữa – wait_login sẽ chờ tiếp
                return
            try:
                moi = cung_ban(self.exe) - self.cua_nguoi
                if moi:
                    self.app = Application(backend="uia").connect(process=max(moi), timeout=1)
                    self._say("Đã bám vào Edusoft mở lại sau cập nhật")
                    return
            except Exception:
                pass
            if self.alive() and self.top_handles():
                return
            time.sleep(2)
        self._say("Sau cập nhật Edusoft không tự mở lại – bộ test mở lại Edusoft")
        self.launch()

    def wait_login(self, timeout=90):
        end = time.time() + timeout
        gone = None
        while time.time() < end:
            xem_dung()
            if self.wait_update():
                end = time.time() + timeout      # tính lại thời gian chờ khung đăng nhập sau khi cập nhật
                gone = None
                continue
            if not self.alive():
                # Edusoft tắt mà chưa thấy cửa sổ cập nhật: chờ chút (trình cập nhật có thể đang bật), rồi bám lại / mở lại
                gone = gone or time.time()
                if time.time() - gone > 10:
                    self.reattach(20)
                    gone = None
                time.sleep(1)
                continue
            gone = None
            for w in self.windows():
                self.hoi_dong(w)
                try:
                    if self.main is None and re.search(r"edusoft", w.window_text(), re.I) and w.descendants(control_type="Edit"):
                        self.lang(2, 0.5)                # khung vẽ xong, Edusoft rảnh
                        if not Nen.nap().IsWindowVisible(w.handle):
                            continue                     # chỉ là màn hình chờ, khung thật hiện sau
                        self.login = w
                        return w
                except DungTest:
                    raise
                except Exception:
                    pass
            time.sleep(0.25)
        raise RuntimeError("Không thấy khung đăng nhập sau %d giây (khung có thể hiện đen – thử chạy lại)" % timeout + self.dang_hien())

    def hoi_dong(self, w):
        """Bản test cần cập nhật mà người dùng đang mở cùng bản: Edusoft hỏi "EduSoft đang mở, đóng tự động?". Trả lời Có là đóng luôn cửa sổ
        người dùng đang làm việc, nên bộ test không trả lời: đóng bản của nó và báo người dùng."""
        try:
            if not self.cua_nguoi or "đang mở, đóng tự động" not in norm(self.dialog_text(w)):
                return
        except Exception:
            return
        self.kill()
        raise RuntimeError("Edusoft bản test có bản cập nhật, nhưng bạn đang mở đúng bản này (%s) nên chưa cập nhật được. Lưu việc đang làm, đóng cửa sổ đó rồi "
                           "bấm Chạy lại. Edusoft mở từ thư mục khác thì cứ để nguyên." % self.exe)

    def login_fields(self):
        """Tìm ĐÚNG ô Tên đăng nhập và ô Mật khẩu. Ô DevExpress thường lộ ra 2 phần tử Edit lồng nhau
        (khung ngoài + ô gõ bên trong) cùng một hàng, nên không thể lấy "2 ô đầu tiên":
        gom theo hàng, ô mật khẩu là ô có thuộc tính IsPassword (hoặc hàng thứ 2), ô tên đăng nhập
        là hàng ngay phía trên ô mật khẩu; trong mỗi hàng lấy phần tử trong cùng (nhỏ nhất)."""
        eds = []
        for e in self.login.descendants(control_type="Edit"):
            try:
                if e.is_visible():
                    r = e.rectangle()
                    if r.width() > 40 and r.height() > 8:
                        eds.append(e)
            except Exception:
                continue

        def is_pw(e):
            try:
                return bool(e.element_info.element.CurrentIsPassword)
            except Exception:
                return False

        def inner(group):
            return sorted(group, key=lambda e: e.rectangle().width() * e.rectangle().height())[0]

        rows = []
        for e in sorted(eds, key=lambda e: e.rectangle().top):
            t = (e.rectangle().top + e.rectangle().bottom) / 2
            for g in rows:
                if abs(g["mid"] - t) < 10:
                    g["els"].append(e)
                    break
            else:
                rows.append({"mid": t, "els": [e]})
        if len(rows) < 2:
            raise RuntimeError("Khung đăng nhập không có đủ ô Tên đăng nhập / Mật khẩu")
        pw_row = None
        for i, g in enumerate(rows):
            if any(is_pw(e) for e in g["els"]):
                pw_row = i
                break
        if pw_row is None or pw_row == 0:
            pw_row = 1
        u = inner(rows[pw_row - 1]["els"])
        p = inner([e for e in rows[pw_row]["els"] if is_pw(e)] or rows[pw_row]["els"])
        if u.rectangle().top >= p.rectangle().top:
            raise RuntimeError("Không phân biệt được ô Tên đăng nhập và ô Mật khẩu")
        self.pw_el = p
        return u, p

    def login_reacted(self, timeout=2, truoc=()):
        """Sau khi bấm Đăng nhập, Edusoft có phản hồi thật không: màn hình chính / cửa sổ mới hiện ra, khung đăng nhập đóng, bị khóa hoặc đang bận xử lý.
        Không thấy gì trong `timeout` giây → None. Chỉ tin điều Windows trả lời: trước 30/12 lỗi khi hỏi bị hiểu là "khung đã đóng",
        nên cú bấm hụt vẫn được coi là xong và bộ test ngồi chờ 90 giây."""
        end = time.time() + timeout
        while True:
            xem_dung()
            tt = self.khung_dn()
            if tt == "dong":
                return "khung đăng nhập đã đóng"
            if self.find_main() is not None:
                return "vào màn hình chính"
            if [d for d in self.dialogs_other() if d.handle not in truoc]:
                return "có thông báo"
            if tt == "ban":
                return "khung đăng nhập đang xử lý"
            if time.time() > end:
                return None
            time.sleep(0.08)

    def khung_dn(self):
        """Khung đăng nhập: "dong" (đã đóng / ẩn), "ban" (bị khóa hoặc đang xử lý), "ranh" (đang chờ người bấm)."""
        h = getattr(self.login, "handle", None)
        if not h:
            return "dong"
        u = Nen.nap()
        if not u.IsWindow(h) or not u.IsWindowVisible(h):
            return "dong"
        return "ranh" if u.IsWindowEnabled(h) and dap_ung(h) else "ban"

    def login_button(self):
        for el in self.login.descendants(control_type="Button"):
            try:
                if norm(el.window_text()).replace("&", "") == "đăng nhập" and el.is_visible():
                    return el
            except Exception:
                continue
        try:
            return self.find("Đăng nhập", root=self.login, timeout=5)
        except Exception:
            return None

    def click_login(self, tiep=False):
        """Bấm Đăng nhập và XÁC NHẬN Edusoft có phản hồi. Nút Đăng nhập là mục trên thanh nút vẽ (DevExpress), không phải cửa sổ riêng, nên thử lần lượt:
        Enter trong ô Mật khẩu (Edusoft gọi đúng hàm của nút) → lệnh Invoke → bấm chuột → Space trên nút. Mỗi cách chỉ dùng một lần;
        tiep=True: cách trước tưởng được mà Edusoft vẫn đứng yên → thử cách kế.
        Trả về chuỗi mô tả cách đã bấm; "khóa" nếu nút Đăng nhập đang bị vô hiệu hóa."""
        self.da_bam = list(self.da_bam) if tiep else []
        self.close_dialogs(3)
        btn = self.login_button()
        try:
            if btn is not None and not btn.is_enabled():
                self.mark(btn)
                return "khóa"
        except Exception:
            pass

        def enter():
            pw = getattr(self, "pw_el", None)
            if pw is None or not self.focus(pw):
                raise RuntimeError("không đưa được con trỏ vào ô Mật khẩu")
            if btn is not None:
                self.mark(btn)
            pkb.send_keys("{ENTER}")

        def invoke():
            loi = Nen.goi_lenh(btn, "Mac dinh", 2, lambda: self.khung_dn() != "ranh")[0]
            if loi:
                raise RuntimeError(loi)

        def mouse():
            self.mark(btn)
            btn.click_input()

        def space():
            self.mark(btn)
            if not self.focus(btn):
                raise RuntimeError("không đưa được con trỏ vào nút")
            pkb.send_keys("{SPACE}")

        for label, fn in (("Enter trong ô Mật khẩu", enter), ("lệnh Invoke", invoke), ("bấm chuột vào nút", mouse), ("Space trên nút", space)):
            if any(x.startswith(label) for x in self.da_bam) or btn is None and fn is not enter:
                continue
            truoc = {d.handle for d in self.dialogs_other()}
            loi = ""
            try:
                fn()
            except DungTest:
                raise
            except Exception as e:
                loi = " (%s)" % e
            res = self.login_reacted(1 if loi else 2, truoc)      # lỗi giữa chừng vẫn xem phản hồi: có khi cú bấm đã ăn, đừng đăng nhập lần hai
            self.da_bam.append(label + (" → " + res if res else loi or " (không phản hồi)"))
            if res:
                self.last_click = self.da_bam[-1]
                return self.last_click
        raise RuntimeError("Bấm Đăng nhập không có phản hồi – đã thử: " + "; ".join(self.da_bam))

    def find_main(self):
        try:
            hs = self.top_handles()
            h = next((h for h in hs if re.search(r"EduSoft\.NET\s*\[", chu_cua_so(h))), None)
            if hs:
                return self.uia(h) if h else None
        except Exception:
            pass
        for w in self.windows():
            try:
                t = w.window_text()
            except Exception:
                continue
            if re.search(r"EduSoft\.NET\s*\[", t):
                return w
        return None

    def wait_main(self, timeout=90):
        end = time.time() + timeout
        while time.time() < end:
            xem_dung()
            w = self.find_main()
            if w is not None:
                self.main = w
                m = re.search(r"\[(v[^\]]+)\]", w.window_text())
                self.version = m.group(1) if m else ""
                try:
                    w.set_focus()
                except Exception:
                    pass
                self.cho_toi(lambda: dap_ung(w.handle) and w.descendants(control_type="TabItem"), 15, 0.2)     # menu nạp xong mới có tab
                self.wait_idle(timeout=30, quiet=0.8)
                return True
            time.sleep(0.25)
        return False

    # Cửa sổ Edusoft có thể hiện giữa lúc bấm Đăng nhập và màn hình chính mà chỉ người dùng làm được (đọc từ màn đăng nhập của Edusoft)
    CAN_NGUOI = ((r"xác thực otp|mã 6 số", "Edusoft hỏi mã xác thực 2 lớp (OTP). Nhập mã 6 số của tài khoản test rồi bấm Xác nhận"),
                 (r"cập nhật email|email bảo mật", "Edusoft bắt khai báo email cho bảo mật 2 lớp. Nhập email của tài khoản test rồi bấm Xác nhận"),
                 (r"đổi mật khẩu|mật khẩu mới|nhập lại mật khẩu", "Edusoft bắt đổi mật khẩu của tài khoản test. Đổi xong nhớ chạy quen-mat-khau.bat để bộ test hỏi lại mật khẩu mới"))

    def login_open(self):
        """Khung đăng nhập còn hiện không (còn hiện mà có thông báo = Edusoft không cho vào)."""
        try:
            return self.login is not None and self.login.is_visible()
        except Exception:
            return False

    def vuong(self, d):
        """Cửa sổ `d` hiện sau khi bấm Đăng nhập: ("nguoi", việc) | ("bao", chữ) | ("cho", "") khung chờ, chưa rõ."""
        try:
            ten = nfc(d.window_text() or "")
        except Exception:
            ten = ""
        chu = " ".join((self.dialog_text(d) or "").split())
        for mau, viec in self.CAN_NGUOI:
            if re.search(mau, norm(ten + " " + chu)):
                return "nguoi", viec
        if self.dialog_button(d, ("có", "yes")) is not None:
            return "nguoi", "Edusoft hỏi: \"%s\". Bạn chọn câu trả lời" % chu[:200]
        if self.is_form(d):
            return "nguoi", "Edusoft hỏi chọn đơn vị / chương trình làm việc. Chọn một dòng rồi bấm Chọn"
        if chu and self.dialog_button(d, ("đóng", "ok", "close", "đồng ý")) is not None:
            return "bao", bo_nut(chu)
        return "cho", ""

    def wait_enter(self, timeout=90, tai=240):
        """Sau khi bấm Đăng nhập: chờ màn hình chính. Khung đăng nhập đã đóng (đang nạp menu) thì chờ tới `tai` giây.
        Edusoft báo không cho vào → SaiMatKhau kèm đúng câu báo; cần người (OTP, email, đổi mật khẩu, chọn đơn vị) → nhờ người test rồi chờ tiếp."""
        t0, nho, tat, yen = time.time(), 0, None, None
        self.t_nhan = t0
        while True:
            xem_dung()
            if self.find_main() is not None:
                self.t_vao = time.time()
                return self.wait_main(10)
            if not self.alive():
                tat = tat or time.time()
                if time.time() - tat > 8:
                    raise RuntimeError("Edusoft tự tắt sau khi bấm Đăng nhập – mở tay bản này xem có báo gì không")
                time.sleep(1)
                continue
            tat = None
            ds = self.dialogs_other()
            if ds or not self.login_open() or self.khung_dn() != "ranh":
                yen = None
            else:                                        # khung đăng nhập đứng yên, không bận, không có cửa sổ nào khác: cú bấm chưa ăn
                yen = yen or time.time()
                if time.time() - yen > 4:
                    try:
                        self._say("Edusoft chưa nhận cú bấm Đăng nhập, thử cách khác: " + self.click_login(tiep=True))
                    except RuntimeError as e:
                        raise RuntimeError(str(e) + self.dang_hien())
                    yen, t0 = None, time.time()
                    continue
            for d in ds:
                loai, chu = self.vuong(d)
                if loai == "cho":
                    continue
                if self.find_main() is not None:         # màn hình chính vừa hiện
                    break
                if loai == "nguoi":
                    nho += 1
                    if nho > 5 or CAP.ask("__step__", "Đăng nhập", chu + ". Làm xong thì bấm Đạt, máy chạy tiếp.") != "ok":
                        raise RuntimeError("Chưa đăng nhập được: " + chu)
                    t0 = time.time()
                    break
                if self.login_open():
                    raise SaiMatKhau("Edusoft không cho đăng nhập, báo: \"%s\"" % chu[:200])
                self._say("Edusoft báo khi vào màn hình chính: " + chu[:200])
                self.close_dialogs(5)
            gio, mo = time.time() - t0, self.login_open()
            if gio > (timeout if mo else tai):
                raise RuntimeError(("Bấm Đăng nhập đã %d giây mà Edusoft không vào, cũng không báo gì (máy chủ không trả lời)" if mo
                                    else "Đăng nhập được nhưng màn hình chính chưa hiện sau %d giây") % gio
                                   + (" – cách bấm: " + "; ".join(self.da_bam) if self.da_bam else "") + self.dang_hien())
            time.sleep(0.25)

    def dang_hien(self):
        """Chữ trên các cửa sổ Edusoft đang hiện, để ghi vào lý do dừng."""
        ds = []
        for w in self.windows()[:4]:
            try:
                chu = " ".join((w.window_text() + " " + self.dialog_text(w)).split())
                if chu:
                    ds.append(chu[:120])
            except Exception:
                continue
        return " – đang hiện: " + " / ".join(ds) if ds else ""

    mk = None                    # mật khẩu người test vừa nhập lại trong lượt này
    t_nhan = t_vao = 0           # lúc bấm Đăng nhập xong / lúc màn hình chính hiện – để ghi nhật ký chậm ở đâu
    da_bam = ()                  # các cách đã dùng để bấm Đăng nhập, kèm phản hồi

    def start_and_login(self, account, password):
        t0 = time.time()
        self.launch()
        self.wait_login()
        t1 = time.time()
        for lan in (1, 2):
            u, pw = self.login_fields()
            CAP.show("Đăng nhập", "Tài khoản " + account)
            if not self.set_field(u, account):
                raise RuntimeError("Không nhập được tên đăng nhập đúng")
            if not self.set_field(pw, self.mk or password, secret=True):
                raise RuntimeError("Không đưa được con trỏ vào ô Mật khẩu")
            self.click_login()
            try:
                self.wait_enter()
                t3 = time.time()
                self._say("Vào Edusoft sau %.1f giây: mở chương trình %.1f, nhập tài khoản %.1f, máy chủ cho vào %.1f, màn hình chính sẵn sàng %.1f – %s"
                          % (t3 - t0, t1 - t0, self.t_nhan - t1, self.t_vao - self.t_nhan, t3 - self.t_vao, "; ".join(self.da_bam)))
                return
            except SaiMatKhau as e:
                moi = hoi_mk_lai(account, str(e)) if lan == 1 else ""
                if not moi:
                    raise
                self.mk = moi
                self.close_dialogs(8)

    # --- menu
    def open_menu(self, path, settle=True):
        """Mở menu theo đường dẫn tài liệu "A/ B/ C": mỗi cấp tìm trên mọi cửa sổ của Edusoft
        (menu thả xuống là cửa sổ riêng), mục cuối là cây/danh sách thì bấm đúp. settle=False: không chờ thêm sau cú bấm cuối (đo thời gian)."""
        segs = menu_segs(path)
        if not segs:
            return
        self.last_menu = path
        the = None                                    # thẻ ribbon đang mở sẵn, vừa bỏ qua không chọn lại
        for i, s in enumerate(segs):
            last = i == len(segs) - 1
            t0 = time.time()
            try:
                el = self.find_any(s, roots=[self.main] if i == 0 else None, timeout=3 if the else 12, mdi_pref=-1,
                                   types=("TabItem", "MenuItem", "Button", "SplitButton", "TreeItem", "DataItem", "ListItem", "Hyperlink", "Text", "Custom") if i == 0 else None)
            except LookupError:
                if the is None:
                    raise
                the.select()                          # thẻ báo đang mở mà không thấy mục con: chọn lại thẻ rồi tìm đủ giờ
                el = self.find_any(s, timeout=12, mdi_pref=-1)
            the = None
            ct = el.element_info.control_type
            t1 = self.t_bam = time.time()         # lúc bấm mục cuối = lúc bắt đầu mở màn hình (không tính thời gian đi tìm menu)
            if ct == "TabItem":
                self.mark(el)
                try:                              # tab ribbon (Hệ thống, Sinh viên…)
                    if not last and el.iface_selection_item.CurrentIsSelected:
                        the = el
                    elif not (NEN and Nen.goi_nhanh(el, "SelectionItem")):
                        el.select()
                except Exception:
                    el.click_input()
            elif ct == "TreeItem" and not last:
                self.expand_node(el)              # nhóm trên cây chức năng: mở nhóm để thấy mục con
            else:
                self.click(el, double=(last and ct in ("TreeItem", "DataItem", "ListItem")))
            t2 = time.time()
            if not last:
                self.lang(0.8, 0.2)
            if NEN:
                print("      menu \"%s\" (%s): tìm %.1f, bấm %.1f, chờ %.1f giây" % (s, ct, t1 - t0, t2 - t1, time.time() - t2))
        if settle:
            self.wait_idle(timeout=60, quiet=0.7)  # chờ màn hình chức năng mở xong

    TIME_PAT = re.compile(r"\d+(?:[.,]\d+)?\s*(?:ms|mili|giây|giay|phút|s\b|sec)|thời gian|time", re.I)

    FORM_TIME = re.compile(r"thời\s*gian\s*mở\s*form\s*:?\s*[^\n·|]{0,24}", re.I)

    def form_time_label(self):
        """Chữ "Thời gian mở form: 1s" Edusoft hiện ở thanh dưới đáy cửa sổ chính (cạnh Năm học / Học kỳ) sau khi nhấn
        Ctrl+Shift+T – người dùng chỉ (ảnh 23/11, Nhật ký thu học phí của sinh viên). → chữ hoặc "".
        Nhãn là mục thanh DevExpress (không phải StatusBar/Text – lượt 15:07 23/11 đọc hụt) → quét cả cây một lần (uia_scan),
        xét tên + Value của mọi phần tử."""
        try:
            nodes = uia_scan(self.main)
            if nodes:
                for nd in sorted(nodes, key=lambda x: -x.rect[3]):          # ưu tiên phần tử ở dưới đáy
                    for t in (nd.name, nd.val):
                        m = self.FORM_TIME.search(t or "")
                        if m and re.search(r"\d", m.group(0)):
                            return m.group(0).strip()
        except Exception:
            pass
        try:
            mr = self.main.rectangle()
            els = list(self.main.descendants(control_type="StatusBar"))
            for sb in els[:]:
                try:
                    els += sb.descendants()
                except Exception:
                    pass
            try:
                els += [e for e in self.main.descendants(control_type="Text") if e.rectangle().top > mr.bottom - 90]
            except Exception:
                pass
            for el in els:
                m = self.FORM_TIME.search(nfc(el.window_text() or ""))
                if m and re.search(r"\d", m.group(0)):
                    return m.group(0).strip()
        except Exception:
            pass
        return ""

    def form_time_text(self, before=()):
        """Sau Ctrl+Shift+T + mở menu / bấm nút: tìm chữ thời gian mở form Edusoft hiện ra – trước hết nhãn "Thời gian mở form"
        ở thanh dưới đáy, rồi hộp thoại / cửa sổ mới, thanh trạng thái, tiêu đề. → (chữ, hộp thoại chứa nó | None)."""
        t = self.form_time_label()
        if t:
            return t, None
        try:
            for d in self.dialogs():
                t = self.dialog_text(d)
                if t and self.TIME_PAT.search(t) and not EX_PAT.search(t):
                    return re.sub(r"\s+", " ", t).strip()[:160], d
        except Exception:
            pass
        try:
            for w in self.windows():
                if w.handle in before:
                    continue
                t = w.window_text() or ""
                if self.TIME_PAT.search(t):
                    return t.strip()[:160], None
        except Exception:
            pass
        try:
            for el in self.main.descendants(control_type="StatusBar") + self.main.descendants(control_type="Text")[:400]:
                t = el.window_text() or ""
                if t and re.search(r"\d", t) and self.TIME_PAT.search(t):
                    return t.strip()[:160], None
            t = self.main.window_text() or ""
            if self.TIME_PAT.search(t) and re.search(r"\d", t):
                return t.strip()[:160], None
        except Exception:
            pass
        return "", None

    def close_info(self, d):
        """Đóng hộp thông báo thời gian (OK / Đóng) – không bao giờ bấm Có/Yes."""
        if d is None:
            return
        b = self.dialog_button(d, ("ok",), ("đóng", "close"), ("đồng ý",))
        if b is not None:
            try:
                self.press(b)
                time.sleep(0.6)
            except Exception:
                pass

    def wait_idle(self, timeout=600, quiet=2.0):
        """Chờ Edusoft xong việc: cửa sổ chính không treo (IsHungAppWindow) và danh sách cửa sổ / số phần tử của màn hình đang mở
        không đổi trong `quiet` giây. → thời điểm thay đổi cuối cùng (dùng để đo thời gian mở menu)."""
        end, last, since = time.time() + timeout, None, time.time()
        while time.time() < end:
            xem_dung()
            try:
                import ctypes
                hung = bool(ctypes.windll.user32.IsHungAppWindow(self.main.handle))
            except Exception:
                hung = False
            try:
                hung = hung or not dap_ung(self.main.handle)
                sig = (tuple(sorted(self.handles())), len(self.main.descendants(control_type="DataItem")) if not hung else -1)
            except Exception:
                sig = None
            now = time.time()
            if hung or sig != last:
                last, since = sig, now
            elif now - since >= quiet:
                return since
            time.sleep(0.12)
        return time.time()

    def expand_node(self, el):
        """Bấm chọn nhóm trên cây rồi mở nhóm (ExpandCollapse); không được thì bấm đúp – chỉ khi nhóm đang đóng,
        vì bấm đúp nhóm đang mở sẽ đóng nó lại."""
        self.click(el)
        try:
            st = el.iface_expand_collapse.CurrentExpandCollapseState     # 0 đóng · 1 mở · 2 mở một phần · 3 lá
        except Exception:
            st = None
        if st in (1, 2, 3):
            return
        try:
            if not (NEN and Nen.goi_nhanh(el, "ExpandCollapse")):
                el.iface_expand_collapse.Expand()
            return
        except Exception:
            pass
        if st == 0:
            self.click(el, double=True)
        else:
            pkb.send_keys("{RIGHT}")             # cây DevExpress: phím phải mở nhóm đang chọn

    # --- hộp thoại / lỗi
    def keep_open(self):
        """Có hộp "Thoát khỏi chương trình?" (do phím Esc ở cửa sổ chính) thì bấm Không – không để Edusoft bị đóng."""
        for d in self.dialogs():
            try:
                if "thoát khỏi chương trình" in self.dialog_text(d).lower():
                    no = self.dialog_button(d, ("không", "no"))
                    if no is not None:
                        self.press(no)
                        self.lang(0.8)
                        print("   Đã bấm Không ở hộp \"Thoát khỏi chương trình?\"")
            except Exception:
                continue

    def dialogs(self):
        main = getattr(self.main, "handle", None)
        return [w for w in self.windows() if w.handle != main]

    # Hộp thoại của khung AQ (AQControls.AQMessageBox): MsgBox – nội dung ở "lblMessage", nút btn1/btn2/btn3;
    # ErrorMsgBox – lỗi hệ thống ("Đã xảy ra lỗi khi xử lý nghiệp vụ… [Gửi mail về Support]"): lblThongBao, rtxt_Error.
    MSG_IDS = ("lblMessage",)
    ERR_IDS = ("rtxt_Error", "lblThongBao", "btnViewErrorHelp", "btnViewErrorHelpDetail", "btnViewErrorData")

    def dialog_info(self, w):
        """(loại, chữ): loại = "error" (ErrorMsgBox), "msg" (MsgBox) hoặc "" (cửa sổ khác); chữ đưa nội dung chính lên đầu."""
        kind, main, parts = "", [], []
        try:
            for el in w.descendants():
                try:
                    aid = el.element_info.automation_id or ""
                except Exception:
                    aid = ""
                try:
                    t = el.window_text()
                    if not t and aid == "rtxt_Error":
                        t = el.iface_value.CurrentValue
                except Exception:
                    t = ""
                if aid in self.ERR_IDS:
                    kind = "error"
                elif aid in self.MSG_IDS and kind != "error":
                    kind = "msg"
                if not t:
                    continue
                if aid in self.MSG_IDS or aid in ("lblThongBao", "rtxt_Error"):
                    main.append(t)
                elif t not in parts:
                    parts.append(t)
        except Exception:
            pass
        txt = nfc("\n".join(main + [p for p in parts if p not in main]))
        if kind == "error":
            txt = "[Lỗi hệ thống Edusoft] " + txt
        return kind, txt

    def dialog_text(self, w):
        return self.dialog_info(w)[1]

    def is_error_dialog(self, w, txt=None):
        """Hộp lỗi hệ thống: ErrorMsgBox của Edusoft hoặc chữ có dấu hiệu exception."""
        kind, t = self.dialog_info(w)
        return kind == "error" or bool(EX_PAT.search(txt if txt is not None else t))

    # --- tìm phần tử trên mọi cửa sổ của Edusoft (menu thả xuống, hộp thoại, form con…)
    def dialog_button(self, d, *groups):
        """Nút trong hộp thoại theo thứ tự ưu tiên của các nhóm tên; KHÔNG bao giờ tự bấm Có/Yes."""
        btns = []
        try:
            for el in d.descendants(control_type="Button"):
                try:
                    if el.is_visible():
                        btns.append((norm_label(el.window_text()), el))
                except Exception:
                    continue
        except Exception:
            return None
        names = {n for n, _ in btns}
        for g in groups:
            if g == ("đồng ý",) and names & {"không", "no"}:
                continue
            for n, el in btns:
                if n in g:
                    return el
        return None

    def handles(self):
        return set(self.top_handles())

    def new_windows(self, before):
        out = []
        for w in self.windows():
            try:
                if w.handle not in before and w.handle != getattr(self.main, "handle", None):
                    out.append(w)
            except Exception:
                continue
        return out

    def roots(self):
        """Cửa sổ để tìm phần tử: hộp thoại / form con đang mở trước, cửa sổ chính sau cùng."""
        main_h = getattr(self.main, "handle", None)
        ws = self.windows()
        others = [w for w in ws if w.handle != main_h]
        return others + ([self.main] if self.main is not None else [])

    MENU_TYPES = ("MenuItem", "TabItem", "Button", "SplitButton", "TreeItem", "ListItem", "Hyperlink", "Text", "Custom", "DataItem")

    @staticmethod
    def mdi_rect(nodes):
        """Vùng màn hình chức năng (Tab tabForm → Pane lớp MDICLIENT) của cửa sổ chính; không có → None."""
        for nd in nodes:
            if "MDICLIENT" in (nd.cls or "").upper() and nd.visible:
                return nd.rect
        return None

    def candidates(self, text, types=None, roots=None, exclude=None, mdi_pref=1, first_root=False):
        """MỌI phần tử khớp `text` (nhiều tên cách nhau |) trên các cửa sổ, xếp tốt nhất trước. Mỗi mục (khoá, Node, thứ tự cửa sổ).
        Khoá so theo thứ tự: cửa sổ (hộp thoại / form con trước cửa sổ chính) → mức khớp tên (đúng > bỏ dấu > đầu tên) → nút đang bật
        → loại phần tử theo `types` → vị trí so với màn hình chức năng đang mở → ít ký tự thừa.
        Khớp tên đứng TRƯỚC bật/mờ: "Xóa" đúng tên mà đang mờ (chưa chọn dòng) không được nhường cho "Xóa sinh viên" đang bật.
        mdi_pref: 1 = ưu tiên phần tử trong màn hình đang mở (thao tác trên form), -1 = ưu tiên ngoài (mở menu: ribbon / cây chức năng
        – màn hình đang mở có thể có tab / chữ trùng tên mục menu), 0 = không xét. first_root: dừng ở cửa sổ đầu tiên có ứng viên
        (cửa sổ đứng đầu khoá nên kết quả như nhau, đỡ quét cửa sổ chính có lưới lớn). Trả None nếu không quét nhanh được (dùng cách cũ)."""
        wants = [norm_label(x) for x in alts_of(text)]
        types = tuple(types or self.MENU_TYPES)
        rank = {t: i for i, t in enumerate(types)}
        ex = [getattr(x, "element_info", None) for x in (exclude or [])]
        main_h = getattr(self.main, "handle", None)
        out = []
        for ri, root in enumerate(roots or self.roots()):
            nodes = uia_scan(root)
            if nodes is None:
                return None
            mdi = self.mdi_rect(nodes) if getattr(root, "handle", None) == main_h else None
            for nd in nodes:
                if nd.ct not in rank or not nd.visible:
                    continue
                names = [norm_label(nd.name)]
                if nd.ct in ("TreeItem", "DataItem", "ListItem", "Custom", "Text") or not nd.name:
                    names.append(norm_label(nd.val))       # cây chức năng / ô lưới: chữ nằm ở Value
                names = [n for n in names if n]
                q, extra = match_q(names, wants)
                if not q:
                    continue
                if ex and nd.wrap().element_info in ex:
                    continue
                in_mdi = 1 if mdi is None or nd.inside(mdi) else 0
                pos = 0 if not mdi_pref or mdi is None else (1 - in_mdi if mdi_pref > 0 else in_mdi)
                out.append(((ri, -q, 0 if nd.en else 1, rank[nd.ct], pos, extra), nd, ri))
            if first_root and out:
                break
        out.sort(key=lambda x: x[0])
        return out

    def find_all(self, text, types=None, roots=None):
        """Mọi phần tử khớp (wrapper), tốt nhất trước – dùng để thử lần lượt (vd nhiều vùng cùng tên)."""
        cs = self.candidates(text, types, roots)
        if cs is None:
            try:
                return [self.find_any(text, types=types, timeout=0, roots=roots)]
            except LookupError:
                return []
        return [nd.wrap() for _, nd, _ in cs]

    def _pick(self, text, cs, loud=False):
        """Ứng viên tốt nhất; ghi cảnh báo khi ứng viên kế tiếp ngang điểm mà ở chỗ khác (dễ bấm nhầm)."""
        key, nd, _ = cs[0]
        self.last_pick = ""
        if len(cs) > 1 and cs[1][0][:5] == key[:5] and cs[1][1].rect != nd.rect:
            same = [c for c in cs if c[0][:5] == key[:5]]
            desc = "; ".join("%s \"%s\"%s @%s" % (c[1].ct, c[1].name or c[1].val, (" #" + c[1].aid) if c[1].aid else "",
                                                  "(%d,%d)" % c[1].rect[:2]) for c in same[:4])
            self.last_pick = "\"%s\" có %d chỗ ngang nhau (%s) – đã chọn chỗ đầu; ghi #AutomationId hoặc \"@ Vùng\" để chắc chắn" % (
                alts_of(text)[0] if alts_of(text) else text, len(same), desc)
            if loud:
                self._say("⚠ " + self.last_pick)
        return nd.wrap()

    def find_any(self, text, types=None, timeout=10, roots=None, exclude=None, need_enabled=False, mdi_pref=1):
        """Phần tử khớp `text` tốt nhất (xem `candidates`). need_enabled: nút đang mờ thì chờ (tối đa 5 giây) cho bật;
        vẫn mờ thì vẫn trả về và ghi cảnh báo."""
        wants = [norm_label(x) for x in alts_of(text)]
        types = types or self.MENU_TYPES
        self.last_pick = ""
        t0 = time.time()
        end = t0 + timeout
        while True:
            cs = self.candidates(text, types, roots, exclude, mdi_pref=mdi_pref, first_root=True)
            if cs:
                if need_enabled and not cs[0][1].en and time.time() < min(end, t0 + 5):
                    time.sleep(0.2)
                    continue
                el = self._pick(text, cs, loud=need_enabled)
                if need_enabled and not cs[0][1].en:
                    self.last_pick = ("\"%s\" đang mờ (không bật) – vẫn bấm thử. " % text) + self.last_pick
                    self._say("⚠ " + self.last_pick)
                return el
            if cs is not None:
                if time.time() > end:
                    raise LookupError("Không tìm thấy \"%s\" trên màn hình" % text)
                time.sleep(0.2)
                continue
            for root in (roots or self.roots()):     # cách cũ (không quét nhanh được)
                best = None
                for t in types:
                    try:
                        els = root.descendants(control_type=t)
                    except Exception:
                        continue
                    for el in els:
                        try:
                            names = [norm_label(el.window_text())]
                            if t in ("TreeItem", "DataItem", "ListItem", "Custom", "Text"):
                                try:
                                    names.append(norm_label(el.iface_value.CurrentValue))   # cây chức năng: tên nằm ở Value
                                except Exception:
                                    pass
                            names = [n for n in names if n]
                            if not names or (exclude and el in exclude):
                                continue
                            hit = any(n == w for n in names for w in wants)
                            near = any(n.startswith(w) and len(w) >= 3 for n in names for w in wants)
                            if (hit or near) and el.is_visible():
                                if hit:
                                    return el
                                best = best or el
                        except Exception:
                            continue
                if best is not None:
                    return best
            if time.time() > end:
                raise LookupError("Không tìm thấy \"%s\" trên màn hình" % text)
            time.sleep(0.2)

    def map_ids(self, label, kind="o"):
        """AutomationId cho nhãn `label` (nhiều tên cách nhau |, bỏ qua tên #…) theo bảng `ui_map` của kịch bản:
        {đường dẫn menu: [[nhãn, id, "o" (ô nhập) | "nut" (nút)], …]}. Menu vừa mở xét trước. Khớp đúng (sau khi viết đủ
        chữ viết tắt) / bỏ dấu → mọi id khớp (màn hình quyết định id nào đang hiện); chỉ khớp đầu nhãn → chỉ nhận khi ra đúng
        một id (tránh "Ngày" khớp cả Ngày lập / Ngày hiệu lực). Không có → []."""
        wants = [expand_abbr(x) for x in alts_of(label) if not x.strip().startswith("#")]
        wants = [w for w in wants if w]
        if not wants or not self.ui_map:
            return []
        def pick(rows_list):
            best, out = 0, []
            for rows in rows_list:
                for row in rows or []:
                    try:
                        lb, aid, k = row[0], row[1], (row[2] if len(row) > 2 else "o")
                    except Exception:
                        continue
                    if k != kind or not aid:
                        continue
                    q, _ = match_q([expand_abbr(lb)], wants)
                    if q > best:
                        best, out = q, []
                    if q and q == best and aid not in out:
                        out.append(aid)
            return [] if best == 1 and len(out) > 1 else out

        key = lambda m: re.sub(r"\s*/\s*", "/", norm(m))
        cur = [rows for m, rows in self.ui_map.items() if key(m) == key(self.last_menu)]
        return (pick(cur) if cur else []) or pick(self.ui_map.values())

    def field_for(self, label, timeout=8):
        """Ô nhập cho nhãn `label` (có thể nhiều tên cách nhau bằng |). Trả về (ô, nhãn); ô = None nếu
        giao diện là lưới dọc (ô chỉ hiện khi bấm vào dòng) – khi đó gõ theo vị trí bên phải nhãn.
        Nhãn có trong bảng nhãn → AutomationId của kịch bản (`ui_map`) thì tìm ô theo id trước (nhãn ô Edusoft thường
        không có trong cây UIA nên đoán theo vị trí hay trúng ô bên cạnh); không thấy id trên màn hình thì tìm theo nhãn như cũ."""
        ids = [x[1:].strip() for x in alts_of(label) if x.strip().startswith("#")]
        if ids:                                   # "#SoQDSV": tên control (automationId) – nhãn Edusoft không có trong UIA
            el = self.by_id(ids, timeout=timeout)
            return el, el
        mids = self.map_ids(label)
        if mids:
            try:
                el = self.by_id(mids, timeout=min(timeout, 5))
                got = getattr(self, "last_id", "") or mids[0]
                self.map_notes.append("%s → #%s (danh mục màn hình%s)" % (
                    alts_of(label)[0], got, "; cùng nhãn: " + ", ".join("#" + x for x in mids if x != got) if len(mids) > 1 else ""))
                return el, el
            except LookupError:
                self.map_notes.append("%s: danh mục ghi #%s nhưng màn hình không có – tìm theo nhãn" % (
                    alts_of(label)[0], "|#".join(mids)))
        lab = self.find_any(label, types=("Text", "Custom", "Pane", "Group", "TreeItem", "ListItem", "DataItem"), timeout=timeout)
        lr = lab.rectangle()
        lm = (lr.top + lr.bottom) / 2
        rh = self.root_handle(lab)
        root = self.uia(rh) if rh else lab.top_level_parent()
        cands = []
        for t in ("Edit", "ComboBox", "Spinner", "Document"):
            try:
                els = root.descendants(control_type=t)
            except Exception:
                continue
            for el in els:
                try:
                    if not el.is_visible():
                        continue
                    r = el.rectangle()
                    if r.width() < 15 or r.height() < 8:
                        continue
                    same_row = abs((r.top + r.bottom) / 2 - lm) < 14 and r.left >= lr.left + lr.width() * 0.5
                    below = 0 <= r.top - lr.bottom < 40 and abs(r.left - lr.left) < 60
                    if same_row or below:
                        cands.append((abs(r.left - lr.right) + abs(r.top - lr.top), r.width() * r.height(), el))
                except Exception:
                    continue
        if not cands:
            return None, lab
        cands.sort(key=lambda x: (round(x[0] / 25), x[1]))
        return cands[0][2], lab

    def by_id(self, ids, timeout=8):
        """Ô nhập theo tên control (automationId), vd SoQDSV, IDLDQDSV, NGAYHLQDSV: lấy ô soạn thảo thật bên trong
        (lớp WindowsForms10.EDIT) nếu có. Tìm hộp thoại / form con trước, cửa sổ chính sau."""
        end = time.time() + timeout
        while True:
            for root in self.roots():
                nodes = uia_scan(root)
                for i in ids:
                    if nodes is not None:
                        k = next((n for n, nd in enumerate(nodes) if nd.aid == i and nd.visible), None)
                        if k is None:
                            continue
                        self.last_id = i
                        self.last_outer = el = nodes[k].wrap()
                        ol, ot, or_, ob = nodes[k].rect
                        for nd in nodes[k + 1:k + 12]:      # ô soạn thảo thật nằm ngay sau trong cây, trong khung ô
                            if ".EDIT." in nd.cls and nd.visible and nd.inside((ol - 1, ot - 1, or_ + 1, ob + 1)):
                                return nd.wrap()
                        return el
                    try:
                        hits = [e for e in root.descendants() if e.element_info.automation_id == i and e.is_visible()]
                    except Exception:
                        continue
                    if not hits:
                        continue
                    el = hits[0]
                    self.last_id = i
                    self.last_outer = el                  # ô ngoài (có nút mở danh sách "Open" của ô tra cứu)
                    try:
                        inner = [e for e in el.descendants() if ".EDIT." in (e.element_info.class_name or "") and e.is_visible()]
                        if inner:
                            return inner[0]
                    except Exception:
                        pass
                    return el
            if time.time() > end:
                raise LookupError("Không tìm thấy ô #%s trên màn hình" % "|#".join(ids))
            time.sleep(0.2)

    # --- ô tra cứu (AQLockUpEdit / LookUpEdit), lưới nhập, nút theo vùng
    def popup_row(self, wins, value):
        """Dòng trong danh sách thả xuống có ô (tên hoặc giá trị) đúng bằng `value`; bỏ dòng lọc."""
        want = norm(value)
        best = None
        for w in wins:
            nodes = uia_scan(w)
            if nodes is not None:
                for nd in nodes:
                    if nd.ct in ("DataItem", "ListItem", "Custom", "Text", "TreeItem", "Edit") and nd.visible and "filter row" not in norm(nd.name) \
                            and want in (norm(nd.name), norm(nd.val)):
                        if nd.ct in ("DataItem", "ListItem"):
                            return nd.wrap()
                        best = best or nd.wrap()
                continue
            try:
                els = w.descendants()
            except Exception:
                continue
            for el in els:
                try:
                    if el.element_info.control_type not in ("DataItem", "ListItem", "Custom", "Text", "TreeItem", "Edit"):
                        continue
                    name = norm(el.window_text())
                    if "filter row" in name:
                        continue
                    vals = [name]
                    try:
                        vals.append(norm(el.iface_value.CurrentValue))
                    except Exception:
                        pass
                    if want in vals and el.is_visible():
                        if el.element_info.control_type in ("DataItem", "ListItem"):
                            return el
                        best = best or el
                except Exception:
                    continue
        return best

    def open_dropdown(self, outer, inner):
        """Mở danh sách của ô tra cứu: bấm nút "Open" của ô; không có thì Alt+↓ (không dùng Esc/F4)."""
        for base in [b for b in (outer, inner) if b is not None]:
            try:
                for b in base.descendants(control_type="Button"):
                    if norm(b.window_text()) in ("open", "mở", "") and b.is_visible():
                        self.mark(b)
                        b.click_input()
                        return True
            except Exception:
                continue
        if self.focus(inner):
            pkb.send_keys("%{DOWN}")
            return True
        return False

    def choose_lookup(self, outer, inner, value, typed=True, on_unknown=None):
        """CHỌN giá trị trong ô tra cứu (người dùng dạy: gõ xong phải chọn dòng đang có, không để danh sách mở):
        typed=True → gõ rồi chọn; typed=False → mở danh sách rồi chọn (không thấy dòng thì gõ để lọc rồi chọn).
        Chọn = bấm dòng khớp trong danh sách; danh sách không đọc được qua UIA → gọi on_unknown (ghi cây giao diện) rồi Enter.
        Trả về (giá trị ô sau khi chọn, cách chọn)."""
        before = self.all_handles()
        if typed:
            self.set_field(inner, value)
            self.cho_toi(lambda: self.new_popups(before), 1.0)
            self.lang(0.5)
        pops = self.new_popups(before)
        if not pops:
            self.open_dropdown(outer, inner)
            self.cho_toi(lambda: self.new_popups(before), 1.5)
            self.lang(0.5)
            pops = self.new_popups(before)
        row = self.popup_row(pops, value) if pops else None
        if row is None and pops and not typed:            # danh sách dài: gõ để lọc rồi tìm lại
            self.focus(inner)
            pkb.send_keys(esc_keys(value), with_spaces=True, pause=TYPE_PAUSE)

            def loc():
                nonlocal pops
                pops = self.new_popups(before) or pops
                return self.popup_row(pops, value)
            self.lang(0.5, 0.3)
            row = self.cho_toi(loc, 1.0)
        how = "bấm dòng %s" % value
        if row is not None:
            self.mark(row)
            row.click_input()
            dong = lambda: not self.new_popups(before)
            if not self.cho_toi(dong, 0.8):
                try:
                    row.click_input(double=True)
                except Exception:
                    pass
                self.cho_toi(dong, 0.8)
        else:
            if pops and on_unknown:
                on_unknown()
            how = "Enter (không đọc được danh sách)" if pops else "Enter (không thấy danh sách)"
            self.focus(inner)
            pkb.send_keys("{ENTER}")
            self.lang(0.8, 0.2)
        if self.new_popups(before):
            how += " · danh sách vẫn mở"
        return self.field_value(inner), how

    AREA_TYPES = ("Table", "Group", "Pane", "Custom", "Tree", "List", "Text")

    def area_el(self, area, timeout=6):
        return self.find_any(area, types=self.AREA_TYPES, timeout=timeout)

    def _button_up_from(self, base, wants):
        """Từ vùng `base` lên dần các khung cha tới cửa sổ chứa nó, tầng gần nhất có nút khớp thắng; cùng tầng thì
        nút đang bật + khớp đúng tên trước. Không có → None."""
        top = self.root_handle(base)
        for _ in range(30):
            try:
                hits = []
                for t in ("Button", "MenuItem", "SplitButton"):
                    for el in base.descendants(control_type=t):
                        try:
                            q, extra = match_q([norm_label(el.window_text())], wants)
                            if q >= 2 and el.is_visible():
                                hits.append(((0 if el.is_enabled() else 1, -q, extra), el))
                        except Exception:
                            continue
                if hits:
                    hits.sort(key=lambda x: x[0])
                    return hits[0][1]
                try:
                    if top and base.element_info.handle == top:
                        return None
                except Exception:
                    pass
                base = base.parent()
                if base is None:
                    return None
            except Exception:
                return None
        return None

    def find_in_area(self, text, area, timeout=10):
        """Nút `text` thuộc vùng `area` (tên lưới/khung, vd "Danh sách sinh viên"): tìm trong vùng rồi lên dần các
        khung cha (thanh nút nằm cạnh lưới) – phân biệt các nút trùng tên (Thêm của danh sách trái / của lưới con).
        Nhiều chỗ cùng tên vùng (vd mục cây menu "Danh sách lớp" và form popup "Danh sách lớp") → thử lần lượt, chỗ tốt nhất
        trước (hộp thoại / form con, khớp đúng tên, lưới / khung trước chữ) – trước đây chỉ lấy chỗ đầu tiên nên báo không thấy nút."""
        wants = [norm_label(x) for x in alts_of(text)]
        end = time.time() + timeout
        self.last_pick = ""
        while True:
            # Lên dần tới tận cửa sổ chứa vùng (form popup "Danh sách lớp": lưới nằm sâu 8 tầng, thanh nút Export/Chọn/Đóng
            # là con trực tiếp của cửa sổ – lượt 03/11 01:14 chỉ lên 4 tầng nên không thấy nút "Chọn"). Tầng gần nhất thắng.
            bases = self.find_all(area, types=self.AREA_TYPES)
            for base in bases[:6]:
                el = self._button_up_from(base, wants)
                if el is not None:
                    return el
            if time.time() > end:
                raise LookupError("Không thấy nút \"%s\" trong vùng \"%s\"%s" % (
                    text, area, "" if bases else " (không thấy vùng \"%s\")" % area))
            time.sleep(0.2)

    def grid_cell(self, col, area="", timeout=6):
        """Ô của lưới ở dòng dưới cùng (dòng vừa thêm) thuộc cột `col` (DataItem "<cột> row N"; bỏ dòng lọc)."""
        wants = [norm_label(x) for x in alts_of(col)]
        end = time.time() + timeout
        while True:
            roots = self.roots()
            if area:
                try:
                    roots = [self.area_el(area, timeout=2)]
                except LookupError:
                    pass
            for root in roots:
                cands = []
                try:
                    for el in root.descendants(control_type="DataItem"):
                        m = re.match(r"^(.*?) row (-?\d+)$", norm(el.window_text()))
                        if not m or "filter" in m.group(1) or norm_label(m.group(1)) not in wants:
                            continue
                        if el.is_visible():
                            cands.append((el.rectangle().top, el))
                except Exception:
                    continue
                if cands:
                    return max(cands, key=lambda x: x[0])[1]
            if time.time() > end:
                raise LookupError("Không thấy ô cột \"%s\" ở dòng đang nhập của lưới %s" % (col, area))
            time.sleep(0.2)

    STATUS_PAT = re.compile(r"thành công|thất bại|không thành|lỗi|không (được|thể)|đã (lưu|xóa|xoá|thêm|cập nhật)", re.I)

    def status_msg(self):
        """Thông báo trên THANH TRẠNG THÁI dưới đáy cửa sổ chính (StatusBar → Text, vd "Xóa dữ liệu thành công",
        "Cập nhật mẫu tin Chi tiết Danh sách quyết định thành công") – Edusoft báo kết quả Lưu/Xóa ở đây, không bật hộp thoại."""
        sb = getattr(self, "_sb", None)
        for attempt in range(2):
            if sb is None:
                try:
                    sb = next(iter(self.main.descendants(control_type="StatusBar")), None)
                except Exception:
                    sb = None
                self._sb = sb
            if sb is None:
                return ""
            try:
                out = [nfc(t.window_text()).strip() for t in sb.descendants(control_type="Text")]
                return " · ".join(t for t in out if t and self.STATUS_PAT.search(t))
            except Exception:
                sb = self._sb = None                      # thanh trạng thái cũ đã mất – tìm lại
        return ""

    def wait_status(self, before, timeout=8):
        """Chờ thanh trạng thái đổi khác `before` (thông báo mới sau Lưu/Xóa); trả chữ mới, hết giờ thì "" ."""
        end = time.time() + timeout
        while time.time() < end:
            m = self.status_msg()
            if m and m != before:
                return m
            time.sleep(0.15)
        return ""

    def close_screen(self, name, timeout=8):
        """Tắt màn hình chức năng bằng nút X trên tab MDI (TabItem tên màn hình → nút Close của tab)."""
        tab = self.find_any(name, types=("TabItem",), roots=[self.main], timeout=timeout)
        tr = tab.rectangle()
        btns = []
        try:
            btns = [b for b in tab.descendants(control_type="Button") if b.is_visible()]
        except Exception:
            pass
        if not btns:
            for b in self.main.descendants(control_type="Button"):
                try:
                    r = b.rectangle()
                    if norm(b.window_text()) in ("close", "đóng") and tr.left <= r.left and r.right <= tr.right + 2 \
                            and tr.top - 2 <= r.top and r.bottom <= tr.bottom + 2 and b.is_visible():
                        btns.append(b)
                except Exception:
                    continue
        if not btns:
            raise LookupError("Không thấy nút X của màn hình \"%s\"" % name)
        self.mark(btns[0])
        btns[0].click_input()
        return True

    def cell_button(self, cell, area=""):
        """Nút "…" của ô lưới (hiện khi ô đang soạn): bấm ô, tìm Button nằm trong ô; không có thì bấm mép phải ô."""
        cr = cell.rectangle()
        self.mark(cell)
        cell.click_input()
        self.lang(0.5, 0.15)
        cell.click_input()
        self.lang(0.6, 0.2)
        roots = [self.area_el(area, timeout=2)] if area else [self.main]
        for root in roots:
            try:
                for b in root.descendants(control_type="Button"):
                    r = b.rectangle()
                    if cr.left - 2 <= r.left and r.right <= cr.right + 24 and cr.top - 3 <= r.top and r.bottom <= cr.bottom + 3 \
                            and r.width() < 40 and b.is_visible():
                        self.mark(b)
                        b.click_input()
                        return "nút trong ô"
            except Exception:
                continue
        cell.click_input(coords=(max(cr.width() - 8, 1), cr.height() // 2))   # nút "…" vẽ ở mép phải ô
        return "mép phải ô"

    def field_button(self, label, area=""):
        """Nút "…" của ô nhập trên form (vd ô Mã SV ở khung Thông tin sinh viên của Nhật ký thu học phí): tìm ô theo nhãn / #tên,
        bấm Button nhỏ nằm sát bên phải ô; không thấy ô thì lấy Button nhỏ đầu tiên (tên "…" / trống) trong vùng `area`."""
        box = None
        try:
            self.last_outer = None
            inner, _ = self.field_for(label, timeout=4)
            box = getattr(self, "last_outer", None) or inner
        except Exception:
            box = None
        roots = [self.area_el(area, timeout=3)] if area else self.roots()
        if box is not None:
            br = box.rectangle()
            for root in roots:
                try:
                    for b in root.descendants(control_type="Button"):
                        r = b.rectangle()
                        if br.left <= r.left <= br.right + 30 and abs((r.top + r.bottom) / 2 - (br.top + br.bottom) / 2) < 10 \
                                and r.width() < 40 and b.is_visible():
                            self.mark(b)
                            b.click_input()
                            return "nút cạnh ô"
                except Exception:
                    continue
            self.mark(box)
            box.click_input(coords=(max(br.width() - 8, 1), br.height() // 2))
            return "mép phải ô"
        # nhãn Edusoft thường không có trong cây giao diện → lấy ô nhập trên cùng của màn hình đang mở (Mã SV nằm đầu form),
        # bấm nút nhỏ sát phải ô; nút "…" vẽ liền ô (ButtonEdit) thì bấm mép phải khung ngoài / ngay sau ô
        from pywinauto import mouse
        mr = self.main.rectangle()
        for root in roots:
            try:
                eds = [e for e in root.descendants(control_type="Edit") if e.is_visible()]
                eds = [e for e in eds if e.rectangle().top > mr.top + 140 and e.rectangle().bottom < mr.bottom - 60 and e.rectangle().width() > 30]
                if not eds:
                    continue
                eds.sort(key=lambda e: (e.rectangle().top, e.rectangle().left))
                e = eds[0]
                er = e.rectangle()
                for b in root.descendants(control_type="Button"):
                    r = b.rectangle()
                    if er.right - 4 <= r.left <= er.right + 30 and abs((r.top + r.bottom) / 2 - (er.top + er.bottom) / 2) < 10 and r.width() < 40 and b.is_visible():
                        self.mark(b)
                        b.click_input()
                        return "nút cạnh ô đầu form"
                self.mark(e)
                try:
                    pr = e.parent().rectangle()
                    if 6 <= pr.right - er.right <= 40 and abs(pr.top - er.top) < 8:
                        mouse.click(coords=(int(pr.right - 8), int((er.top + er.bottom) / 2)))
                        return "mép phải ô đầu form"
                except Exception:
                    pass
                mouse.click(coords=(int(er.right + 10), int((er.top + er.bottom) / 2)))
                return "ngay sau ô đầu form"
            except Exception:
                continue
        raise LookupError("Không thấy ô \"%s\" / nút … của ô" % label)

    def type_at_label(self, lab, value):
        """Lưới dọc DevExpress: bấm vào ô giá trị bên phải nhãn rồi gõ."""
        from pywinauto import mouse
        r = lab.rectangle()
        self.mark(lab)
        mouse.click(coords=(int(r.right + 60), int((r.top + r.bottom) / 2)))
        time.sleep(0.4)
        pkb.send_keys("{END}" + "{BACKSPACE}" * 60, pause=0.003)
        if value:
            pkb.send_keys(esc_keys(value), with_spaces=True, pause=TYPE_PAUSE)
        time.sleep(0.3)

    def element_with_text(self, value, roots=None, below=None):
        """Ô trong LƯỚI DỮ LIỆU có giá trị đúng bằng `value` (không lấy ô nhập liệu của form).
        `below`: chỉ lấy ô nằm dưới toạ độ y này (bỏ qua dòng lọc vừa gõ giá trị)."""
        want = norm(value)
        for root in (roots or self.roots()):
            nodes = uia_scan(root)
            if nodes is not None:
                grids = [nd.rect for nd in nodes if nd.ct in ("Table", "DataGrid") and nd.visible]
                for nd in nodes:
                    if not nd.visible or not (nd.ct in ("DataItem", "ListItem", "TreeItem") or any(nd.inside(g) for g in grids)):
                        continue
                    if want and (want == norm(nd.name) or want == norm(nd.val)):
                        if below is not None and nd.rect[1] <= below:
                            continue
                        return nd.wrap()
                continue
            pools = []
            for g in ("Table", "DataGrid"):
                try:
                    for grid in root.descendants(control_type=g):
                        pools.append(grid.descendants())
                except Exception:
                    continue
            for t in ("DataItem", "ListItem", "TreeItem"):
                try:
                    pools.append(root.descendants(control_type=t))
                except Exception:
                    continue
            for els in pools:
                for el in els:
                    try:
                        vals = [el.window_text()]
                        try:
                            vals.append(el.iface_value.CurrentValue)
                        except Exception:
                            pass
                        if any(want and want == norm(v) for v in vals if v) and el.is_visible():
                            if below is not None and el.rectangle().top <= below:
                                continue
                            return el
                    except Exception:
                        continue
        return None

    def dump_ui(self, path, limit=6000):
        """Ghi cây giao diện mọi cửa sổ Edusoft đang mở (loại | tên | automationId | lớp | toạ độ | giá trị)."""
        lines, n = [], 0
        for w in self.windows():
            try:
                lines.append("=== CỬA SỔ: %s [%s] %s" % (w.window_text(), w.element_info.class_name, w.rectangle()))
                for el in w.descendants():
                    n += 1
                    if n > limit:
                        lines.append("... (dừng ở %d phần tử)" % limit)
                        break
                    try:
                        ei = el.element_info
                        v = ""
                        try:
                            v = el.iface_value.CurrentValue or ""
                        except Exception:
                            pass
                        if ei.control_type == "Edit" and getattr(ei.element, "CurrentIsPassword", False):
                            v = "***"
                        lines.append("%s | %s | %s | %s | %s | %s" % (ei.control_type, el.window_text()[:80], ei.automation_id, ei.class_name, el.rectangle(), str(v)[:80]))
                    except Exception:
                        continue
            except Exception as e:
                lines.append("(lỗi đọc cửa sổ: %s)" % e)
        Path(path).write_text("\n".join(lines), "utf-8")
        return n


# không bắt chữ "System." trơn: ô ảnh của Edusoft tên "System.Drawing.Bitmap" (báo nhầm lỗi EX lượt 03/11 00:29)
EX_PAT = re.compile(r"exception|object reference|stack ?trace|lỗi hệ thống|unhandled|\bat system\.[a-z]", re.I)


# ---------------------------------------------------------------- lượt chạy
# ------------------------------------------------------------------ test web (Netweb, app web mới)
WEB_SCAN = r"""() => {
  const T=t=>String(t||'').replace(/\s+/g,' ').trim(), vis=e=>{const r=e.getBoundingClientRect(),c=getComputedStyle(e);return r.width>1&&r.height>1&&c.visibility!=='hidden'&&c.display!=='none'&&+c.opacity>0.05;};
  const S='button,a[href],a.btn,[role=button],input:not([type=hidden]),select,textarea,ng-select,mat-select,p-dropdown,[role=combobox],[role=tab],[role=menuitem],[role=option],.ng-option,[role=checkbox],[role=switch],th,[role=columnheader],[contenteditable=true]';
  document.querySelectorAll('[data-aqid]').forEach(e=>e.removeAttribute('data-aqid'));
  const own=e=>{const c=e.cloneNode(true);c.querySelectorAll('input,select,textarea,button,svg,i,[data-aqid]').forEach(x=>x.remove());return T(c.textContent);};
  const nhan=e=>{let a=T(e.getAttribute('aria-label'));if(a)return a;
    const by=e.getAttribute('aria-labelledby');if(by){a=T(by.split(/\s+/).map(i=>{const x=document.getElementById(i);return x?x.textContent:'';}).join(' '));if(a)return a;}
    if(e.id){const l=document.querySelector('label[for="'+CSS.escape(e.id)+'"]');if(l&&T(l.textContent))return T(l.textContent);}
    const l=e.closest('label');if(l&&own(l))return own(l);
    let p=e.parentElement;for(let i=0;i<4&&p;i++,p=p.parentElement){if(p.querySelectorAll('input:not([type=hidden]),select,textarea,ng-select,mat-select').length>(e.matches('ng-select,mat-select,[role=combobox]')?2:1))break;
      const q=p.querySelector('label,legend,[class*=label i]');if(q&&!q.contains(e)&&own(q))return own(q);}
    a=T(e.getAttribute('placeholder')||(e.querySelector&&(e.querySelector('[placeholder],.ng-placeholder')||{}).placeholder)||T((e.querySelector('.ng-placeholder')||{}).textContent)||e.getAttribute('title'));if(a)return a;
    const pr=e.previousElementSibling||(e.parentElement&&e.parentElement.previousElementSibling);const t=pr&&!pr.querySelector('input,select,button')?T(pr.textContent):'';return t.length<=60?t:'';};
  const out=[];let n=0;
  document.querySelectorAll(S).forEach(e=>{if(!vis(e))return;const tg=e.tagName.toLowerCase(),ro=e.getAttribute('role')||'',ty=(e.type||'').toLowerCase();
    if(e.parentElement&&e.parentElement.closest('ng-select,mat-select,p-dropdown'))return;
    let k='nut',t='';if(tg==='th'||ro==='columnheader')k='cot';else if(ro==='tab')k='tab';else if(ro==='option'||e.classList.contains('ng-option')||ro==='menuitem')k='muc';
    else if(ty==='checkbox'||ty==='radio'||ro==='checkbox'||ro==='switch')k='tick';else if(tg==='select'||tg==='ng-select'||tg==='mat-select'||tg==='p-dropdown'||ro==='combobox'||e.getAttribute('aria-haspopup')==='listbox')k='chon';
    else if((tg==='input'&&!/^(button|submit|reset|image)$/.test(ty))||tg==='textarea'||e.isContentEditable)k='o';else if(tg==='a')k='link';
    t=(k==='o'||k==='chon'||k==='tick')?nhan(e):T(e.innerText||e.value||e.getAttribute('aria-label')||e.getAttribute('title'));
    const id='a'+(++n);e.setAttribute('data-aqid',id);const b=e.getBoundingClientRect(),dl=e.closest('[role=dialog],.modal.show,.modal.in,mat-dialog-container,[aria-modal=true]');
    let vg='',q=e.parentElement;for(let i=0;i<9&&q&&!vg;i++,q=q.parentElement){const h=q.querySelector(':scope > .card-header,:scope > .modal-header,:scope > header h1,:scope > h1,:scope > h2,:scope > h3,:scope > h4,:scope > h5,:scope > legend');if(h&&!h.contains(e))vg=T(h.textContent).slice(0,90);}
    out.push({id,k,t:t.slice(0,140),khoa:e.getAttribute('formcontrolname')||e.name||e.id||'',mat:ty==='password',tat:!!(e.disabled||e.getAttribute('aria-disabled')==='true'),dl:!!dl,vg,x:Math.round(b.x),y:Math.round(b.y),gt:ty==='password'?'':(k==='o'?String(e.value||'').slice(0,80):k==='tick'?String(!!e.checked):'')});});
  return out;}"""
WEB_DOI = re.compile(r"^(lưu|ghi|cập nhật|xóa|xoá|gửi|nộp|đăng ký|hủy|huỷ|duyệt|xác nhận|thanh toán|đóng học phí|thu |khóa|khoá|mở khóa|gia hạn|từ chối|đồng ý|"
                     r"thêm|tạo|import|tải lên|save|delete|submit|confirm|pay|approve|register)", re.I)
WEB_CAM = re.compile(r"xóa|xoá|thanh toán|đóng học phí|delete|\bpay\b", re.I)


class Web:
    """Trình duyệt test web (Playwright + Edge / Chrome có sẵn trên máy). Hồ sơ trình duyệt riêng ở <bộ test>/web-ho-so.
    Đăng nhập: tài khoản test người dùng khai báo ở Máy chạy thử › Netweb → tự đăng nhập (mật khẩu nằm trong Windows Credential Manager, không ghi
    ra file / log, chỉ điền vào đúng máy chủ đã khai báo). Chưa có tài khoản, trang đòi captcha / SSO → người test tự đăng nhập.
    Chỉ mở địa chỉ cùng máy chủ với trang test của kịch bản (webUrl)."""

    def __init__(self, goc, rieng=False):
        self.rieng = self.sach = rieng           # True = phiên sạch (kiểm tra đăng nhập), không dùng hồ sơ web-ho-so
        self.goc = str(goc or "").strip()
        self.host = self.host_of(self.goc)
        self.pw = self.ctx = self.page = self.br = self.dc = None

    @staticmethod
    def host_of(u):
        m = re.match(r"^https?://([^/?#]+)", str(u or ""), re.I)
        return m.group(1).lower() if m else ""

    def start(self):
        if self.page:
            return
        if not self.host:
            raise RuntimeError("Kịch bản chưa có địa chỉ trang web test (webUrl)")
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            import subprocess
            CAP.show("Cài thư viện test web", "Lần đầu chạy web: đang cài Playwright (khoảng 1 phút)…")
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "playwright"], check=False, timeout=600)
            try:
                from playwright.sync_api import sync_playwright
            except ImportError:
                raise RuntimeError("Chưa cài được thư viện test web – mở cmd chạy: python -m pip install playwright")
        self.pw = sync_playwright().start()
        opt = dict(headless=bool(os.environ.get("AQ_WEB_AN")), viewport=None if not os.environ.get("AQ_WEB_AN") else {"width": 1366, "height": 850},
                   args=["--start-maximized"], locale="vi-VN")
        loi = []
        cach = [{"executable_path": os.environ["AQ_BROWSER"]}] if os.environ.get("AQ_BROWSER") else [{"channel": "msedge"}, {"channel": "chrome"}]
        for c in cach:
            try:
                if self.rieng:
                    self.br = self.pw.chromium.launch(headless=opt["headless"], args=opt["args"], **c)
                    self.ctx = self.br.new_context(viewport=opt["viewport"], locale="vi-VN")
                else:
                    self.ctx = self.pw.chromium.launch_persistent_context(str(BASE / "web-ho-so"), **opt, **c)
                self.kenh = {"msedge": "Edge", "chrome": "Chrome"}.get(c.get("channel"), "trình duyệt chỉ định")
                break
            except Exception as e:
                loi.append(str(e).splitlines()[0][:120])
        if not self.ctx:
            raise RuntimeError("Không mở được Edge / Chrome để test web: " + " · ".join(loi))
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        self.page.set_default_timeout(15000)
        if not self.rieng:
            self.dc = DoiChieu(self.goc)
            if self.dc.bat:
                self.ctx.on("request", self.dc.gui)
                self.ctx.on("response", self.dc.nhan)
                for e in ("requestfinished", "requestfailed"):
                    self.ctx.on(e, self.dc.xong)

    def cho_yen(self, giay=12):
        """Chờ trang tải xong: hết yêu cầu mạng (tối đa 5 giây), hết vòng xoay chờ."""
        try:
            self.page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        self._cho_quay(giay)
        if self.dc:
            self.dc.doc()

    def _cho_quay(self, giay):
        han = time.time() + giay
        while time.time() < han:
            try:
                if not self.page.evaluate("()=>[...document.querySelectorAll('ngx-spinner .ngx-spinner-overlay,.spinner-border,[class*=Loader-root],[class*=LoadingOverlay],[aria-busy=true]')].some(e=>{const r=e.getBoundingClientRect();return r.width>1&&r.height>1&&getComputedStyle(e).visibility!=='hidden';})"):
                    return
            except Exception:
                pass
            time.sleep(0.3)

    def mo(self, u):
        self.start()
        u = str(u or "").strip()
        if re.match(r"^https?://", u, re.I):
            if self.host_of(u) != self.host:
                raise RuntimeError("Không mở %s – chỉ test trên %s (địa chỉ trang test của plan)" % (self.host_of(u), self.host))
        elif u.startswith("#"):
            u = self.goc.split("#")[0].rstrip("/") + "/" + u
        elif u.startswith("/"):
            u = re.match(r"^https?://[^/?#]+", self.goc, re.I).group(0) + u
        else:
            u = self.goc
        self.page.goto(u, wait_until="domcontentloaded", timeout=60000)
        self.cho_yen()
        if self.host_of(self.page.url) != self.host and not self.can_dang_nhap():
            raise RuntimeError("Trang tự chuyển sang " + self.host_of(self.page.url) + " – không test tiếp")
        return u

    def can_dang_nhap(self):
        """Đang ở trang đăng nhập (có ô mật khẩu, hoặc đã sang máy chủ đăng nhập)."""
        try:
            return self.host_of(self.page.url) != self.host or self.page.locator("input[type=password]:visible").count() > 0
        except Exception:
            return False

    WEB_LOI = ".alert-danger,.invalid-feedback,.captcha-error,.toast-error,.swal2-html-container,[role=alert],[class*=Input-error],[class*=Notification-description]"

    def _co_captcha(self):
        return self.page.locator('[formcontrolname=internalCaptcha]:visible,.captcha-section:visible,iframe[src*="recaptcha/api2/anchor"]:visible,re-captcha:visible,iframe[src*="turnstile"]:visible').count() > 0

    def _nut_dn(self, trong=None):
        """Nút / liên kết "Đăng nhập" đang hiện (bỏ Đăng nhập bằng Google / Microsoft / SSO)."""
        for e in (trong or self.page).locator("button:visible,a:visible,input[type=submit]:visible").all():
            try:
                t = fold(e.inner_text() or e.get_attribute("value") or "")
            except Exception:
                continue
            if t in ("dang nhap", "login", "sign in", "log in", "dang nhap he thong"):
                return e
        return None

    def _tt_dn(self):
        """Trạng thái: "vao" (đã đăng nhập) | "o" (có ô nhập) | "nut" (mới có nút Đăng nhập) | "sso" (sang máy chủ khác) | "cho" (trang chưa tải xong)."""
        if self.host_of(self.page.url) != self.host:
            return "sso"
        if self.page.locator("input[type=password]:visible,input[name=password]:visible").count():
            return "o"
        if self._nut_dn():
            return "nut"
        return "vao" if self.page.locator("a:visible,button:visible,[routerlink]:visible").count() >= 3 else "cho"

    def _cho_tt(self, giay):
        han = time.time() + giay
        while True:
            try:
                t = self._tt_dn()
            except Exception:
                t = "cho"
            if t != "cho" or time.time() > han:
                return t
            time.sleep(0.4)

    def thoat(self):
        """Đổi tài khoản: xoá phiên của máy chủ đang test trong hồ sơ trình duyệt của bộ test."""
        self.start()
        try:
            if self.host_of(self.page.url) == self.host:
                self.page.evaluate("()=>{try{localStorage.clear();sessionStorage.clear();}catch(e){}}")
        except Exception:
            pass
        self.ctx.clear_cookies()
        self.page.goto("about:blank")
        self.sach = True

    def dang_nhap(self, ma, mk, vai=""):
        """Tự đăng nhập bằng tài khoản test. → {ok, loi, ly_do}: ly_do = captcha | sso | sai | khong-thay (cần người test xem)."""
        t = self._cho_tt(25)
        han = time.time() + 15
        while t in ("vao", "cho") and self.sach and time.time() < han:      # phiên sạch thì chưa thể đăng nhập sẵn: phần đăng nhập đang tải
            time.sleep(0.5)
            t = self._tt_dn()
        if t == "vao" and self.sach:
            return {"ok": False, "ly_do": "khong-thay", "loi": "Không thấy chỗ đăng nhập trên trang – kiểm lại đường dẫn"}
        if t == "vao":
            return {"ok": True, "loi": ""}
        if t == "nut":
            self._nut_dn().click()
            han = time.time() + 10
            while time.time() < han and self._tt_dn() not in ("o", "sso"):
                time.sleep(0.3)
            t = self._tt_dn()
        if t == "sso":
            return {"ok": False, "ly_do": "sso", "loi": "Trường này đăng nhập qua máy chủ khác (%s) – bạn tự đăng nhập ở cửa sổ trình duyệt" % self.host_of(self.page.url)}
        if t != "o":
            return {"ok": False, "ly_do": "khong-thay", "loi": "Không thấy ô đăng nhập trên trang – kiểm lại đường dẫn"}
        p = self.page.locator("input[type=password]:visible,input[name=password]:visible").first
        khung = p.locator("xpath=ancestor::*[.//input[not(@type='password') and not(@type='hidden') and not(@type='checkbox') and not(@type='radio')]][1]")
        u = self.page.locator("input[name=username]:visible,input[formcontrolname=username]:visible")
        u = u.first if u.count() else khung.locator("input:not([type=password]):not([type=hidden]):not([type=checkbox]):not([type=radio])").first
        u.fill(ma)
        if vai:                                       # HUTE: chọn vai trò trước khi đăng nhập
            rd = self.page.locator('input[type=radio][value="%s"]:visible' % {"sv": "SINHVIEN", "gv": "GIANGVIEN"}.get(vai, "-"))
            if rd.count():
                rd.first.check()
        if self._co_captcha():
            return {"ok": False, "ly_do": "captcha", "loi": "Trang đòi mã xác nhận (captcha) – bạn nhập mã rồi bấm Đăng nhập ở cửa sổ trình duyệt"}
        if self.host_of(self.page.url) != self.host:       # kiểm lần cuối: chỉ điền mật khẩu vào đúng máy chủ đã khai báo
            return {"ok": False, "ly_do": "sso", "loi": "Trang vừa chuyển sang máy chủ khác – không điền mật khẩu"}
        cu = set(self.page.locator(self.WEB_LOI).all_inner_texts())      # thông báo có sẵn trước khi bấm – không phải lỗi đăng nhập
        p.fill(mk)
        n = self._nut_dn(self.page.locator("form:visible,.modal-content:visible,.modal:visible,app-login:visible").filter(has=p).first) if self.page.locator("form:visible,.modal-content:visible,.modal:visible,app-login:visible").filter(has=p).count() else self._nut_dn()
        n.click() if n else p.press("Enter")
        han, yen = time.time() + 30, 0
        while time.time() < han:
            time.sleep(0.5)
            xem_dung()
            try:
                if self._co_captcha():
                    return {"ok": False, "ly_do": "captcha", "loi": "Trang đòi mã xác nhận (captcha) – bạn nhập mã rồi bấm Đăng nhập ở cửa sổ trình duyệt"}
                t = self._tt_dn()
                if t == "o":
                    yen = 0
                    ds = [re.sub(r"\s+", " ", x).strip() for x in self.page.locator(self.WEB_LOI).all_inner_texts() if x not in cu]
                    ds = [x for x in ds if x]
                    if ds:
                        return {"ok": False, "ly_do": "sai", "loi": ds[0].replace(mk, "***")[:200]}
                elif t == "vao":
                    yen += 1
                    if yen >= 3:                       # đứng yên 1,5 giây ở trang đã đăng nhập
                        self.cho_yen(6)
                        if self._tt_dn() == "vao":
                            self.sach = False
                            return {"ok": True, "loi": ""}
            except Exception:                          # trang đang chuyển
                yen = 0
        return {"ok": False, "ly_do": "khong-thay", "loi": "Bấm Đăng nhập nhưng 30 giây chưa vào được trang chính"}

    def ban(self):
        """Phiên bản web ghi ở chân trang (vd "DHNT-V 2026.12O.41") – để so với bản có bản sửa."""
        try:
            m = re.search(r"\b20\d\d\.\d\d[A-Z]\.\d\d\b", self.page.inner_text("body"))
            return m.group(0) if m else ""
        except Exception:
            return ""

    def cho_nguoi(self, giay=180):
        """Captcha / SSO: chờ người test tự đăng nhập xong ở cửa sổ trình duyệt."""
        han = time.time() + giay
        while time.time() < han:
            DUNG.wait(1)
            xem_dung()
            try:
                if self._tt_dn() == "vao":
                    self.cho_yen(6)
                    return True
            except Exception:
                pass
        return False

    def quet(self):
        """Component đang hiện trên trang: [{id, k: nut|link|o|chon|tick|tab|cot|muc, t: nhãn, khoa, vg: vùng, dl: trong hộp thoại, tat}]"""
        return self.page.evaluate(WEB_SCAN)

    def tim(self, ten, loai=None, vung="", timeout=12):
        """Tìm component theo nhãn: hộp thoại trước → khớp đúng > bỏ dấu > đầu tên > chứa → đang bật → vị trí."""
        han, vet = time.time() + timeout, []
        while True:
            ds = [c for c in self.quet() if not loai or c["k"] in loai]
            if any(c["dl"] for c in ds):
                trong = [c for c in ds if c["dl"]]
            else:
                trong = ds
            for nhom in ([trong, ds] if trong is not ds else [ds]):
                if vung:
                    nhom = [c for c in nhom if any(fold(v) in fold(c["vg"]) for v in alts_of(vung))]
                diem = []
                for c in nhom:
                    for i, n in enumerate(alts_of(ten)):
                        if n.startswith("#"):
                            d = 0 if c["khoa"] == n[1:] else None
                        else:
                            a, b = norm_label(c["t"]), norm_label(n)
                            fa, fb = fold(a), fold(b)
                            d = None if not a else 0 if a == b else 1 if fa == fb else 2 if fa.startswith(fb) else 3 if len(fb) >= 3 and fb in fa else None
                        if d is not None:
                            diem.append(((d, i, c["tat"], c["y"], c["x"]), c))
                if diem:
                    diem.sort(key=lambda x: x[0])
                    top = diem[0]
                    trung = [c for k, c in diem if k[:3] == top[0][:3] and c["id"] != top[1]["id"]]
                    c = dict(top[1])
                    c["ghi"] = "⚠ \"%s\" có %d chỗ ngang nhau – lấy chỗ đầu (vùng %s)" % (ten, len(trung) + 1, c["vg"] or "?") if trung else ""
                    return c
                vet = ds
            if time.time() > han:
                co = ", ".join(dict.fromkeys(c["t"][:40] for c in vet if c["t"]))[:400]
                raise LookupError("Không thấy \"%s\"%s trên trang. Đang có: %s" % (ten, " @ " + vung if vung else "", co or "(trống)"))
            time.sleep(0.4)

    def el(self, c):
        return self.page.locator('[data-aqid="%s"]' % c["id"]).first

    def bam(self, c):
        if c["tat"]:
            raise RuntimeError("Nút \"%s\" đang mờ, không bấm được" % c["t"])
        self.el(c).scroll_into_view_if_needed()
        self.el(c).click()
        self.cho_yen()

    def go(self, c, v):
        if c["mat"]:
            raise RuntimeError("Kịch bản không được gõ mật khẩu – khai báo tài khoản test ở Máy chạy thử › Netweb")
        e = self.el(c)
        e.scroll_into_view_if_needed()
        e.fill(v)
        e.press("Tab")
        self.cho_yen(3)

    def chon(self, c, v):
        e = self.el(c)
        e.scroll_into_view_if_needed()
        if e.evaluate("e=>e.tagName") == "SELECT":
            ds = e.evaluate("e=>[...e.options].map(o=>o.text.trim())")
            k = [x for x in ds if norm(x) == norm(v)] or [x for x in ds if fold(v) in fold(x)]
            if not k:
                raise LookupError("Danh sách \"%s\" không có \"%s\". Có: %s" % (c["t"], v, ", ".join(ds)[:200]))
            e.select_option(label=k[0])
        else:
            e.click()
            time.sleep(0.4)
            try:
                m = self.tim(v, ("muc",), timeout=2.5)
            except LookupError:                        # danh sách dài / nạp dần: gõ để lọc
                self.page.keyboard.type(v, delay=30)
                m = self.tim(v, ("muc",), timeout=6)
            self.el(m).click()
        self.cho_yen(5)

    def chu(self):
        return self.page.evaluate("()=>document.body.innerText+'\\n'+[...document.querySelectorAll('input,textarea')].filter(e=>e.type!=='password').map(e=>(e.value||'')+' '+(e.placeholder||'')).join('\\n')")

    def co_chu(self, t, timeout=10):
        han = time.time() + timeout
        while True:
            b = norm(self.chu())
            if any(norm(x) in b for x in alts_of(t)):
                return True
            if time.time() > han:
                return False
            time.sleep(0.4)

    def dong_bang(self, ma):
        """Dòng của bảng có ô bằng / chứa mã → {cột: giá trị}."""
        return self.page.evaluate(r"""(ma)=>{const T=e=>e.innerText.replace(/\s+/g,' ').trim();for(const tb of document.querySelectorAll('table')){
          const rs=[...tb.querySelectorAll('tbody tr')];for(const r of rs){const o=[...r.children].map(T);if(!o.some(x=>x===ma)&&!o.some(x=>x.includes(ma)))continue;
            const g=[];[...tb.querySelectorAll('thead tr')].forEach((h,i)=>{let c=0;g[i]=g[i]||[];[...h.children].forEach(x=>{while(g[i][c])c++;const w=x.colSpan||1,k=x.rowSpan||1;for(let a=0;a<k;a++){g[i+a]=g[i+a]||[];for(let b=0;b<w;b++)g[i+a][c+b]=T(x);}c+=w;});});
            const hd=g.length?g[g.length-1]:[];const out={};let c=0;[...r.children].forEach(x=>{out[hd[c]||('Cột '+(c+1))]=T(x);c+=x.colSpan||1;});return out;}}return null;}""", ma)

    def dong(self):
        for f in (lambda: self.ctx.close(), lambda: self.br.close(), lambda: self.pw.stop()):
            try:
                f()
            except Exception:
                pass
        self.pw = self.ctx = self.page = None


# ---------------------------------------------------------------- đối chiếu web với CSDL test
CSDL_PS = r"""$ErrorActionPreference='Stop'
[Console]::OutputEncoding=New-Object Text.UTF8Encoding $false
$j=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd().Trim()))|ConvertFrom-Json
$b=New-Object Data.SqlClient.SqlConnectionStringBuilder
$b['Data Source']=$j.server;$b['Initial Catalog']=$j.db;$b['Connect Timeout']=$j.cho;$b['ApplicationIntent']='ReadOnly';$b['Application Name']='AQ Autotest'
if($j.win){$b['Integrated Security']=$true}
$c=New-Object Data.SqlClient.SqlConnection $b.ConnectionString
if(-not $j.win){$k=New-Object Security.SecureString;foreach($x in $j.mk.ToCharArray()){$k.AppendChar($x)};$k.MakeReadOnly();$c.Credential=New-Object Data.SqlClient.SqlCredential($j.user,$k)}
$o=New-Object Text.StringBuilder;$inv=[Globalization.CultureInfo]::InvariantCulture
function Ghi($t){[Console]::Out.Write([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($t)))}
try{$c.Open()}catch{$e=$_.Exception;$n='';while($true){if($e -is [Data.SqlClient.SqlException]){$n=[string]$e.Number;break};if(-not $e.InnerException){break};$e=$e.InnerException};Ghi([string][char]3+$n+' '+$e.Message);exit}
$t=$c.BeginTransaction([Data.IsolationLevel]::ReadUncommitted)
foreach($q in $j.cau){
 [void]$o.Append([char]29)
 try{
  $m=$c.CreateCommand();$m.Transaction=$t;$m.CommandText=$q.sql;$m.CommandTimeout=20
  foreach($p in $q.ts){[void]$m.Parameters.AddWithValue('@'+$p[0],[string]$p[1])}
  $r=$m.ExecuteReader()
  try{
   $n=$r.FieldCount;$h=@();for($i=0;$i -lt $n;$i++){$h+=$r.GetName($i)};[void]$o.Append($h -join [string][char]31)
   $a=New-Object object[] $n
   while($r.Read()){[void]$r.GetValues($a);[void]$o.Append([char]30)
    for($i=0;$i -lt $n;$i++){if($i){[void]$o.Append([char]31)};$v=$a[$i]
     if($v -is [DBNull]){[void]$o.Append([char]1)}elseif($v -is [DateTime]){[void]$o.Append($v.ToString('s'))}elseif($v -is [byte[]]){[void]$o.Append([char]1)}else{[void]$o.Append([Convert]::ToString($v,$inv))}}}
  }finally{$r.Close()}
 }catch{$e=$_.Exception;while($e.InnerException){$e=$e.InnerException};[void]$o.Append([char]2+$e.Message)}
}
$t.Rollback();$c.Close();Ghi($o.ToString())
"""
CSDL_CAM = re.compile(r"\b(into|exec|execute|insert|update|delete|merge|drop|alter|create|truncate|grant|revoke|deny|declare|set|openrowset|openquery|opendatasource|waitfor|backup|restore|shutdown|dbcc|use|xp_\w*|sp_\w*)\b|;|--", re.I)
CSDL_TOP = 3000


def csdl_ok(sql):
    """Chỉ một câu SELECT, không có lệnh nào ghi / chạy thủ tục (chuỗi, tên trong [] và chú thích /* */ được bỏ ra trước khi soát)."""
    t = re.sub(r"N?'(?:''|[^'])*'|\[[^\]]*\]|/\*.*?\*/", " x ", str(sql or ""), flags=re.S)
    return bool(re.match(r"\s*select\b", t, re.I)) and not CSDL_CAM.search(t)


def csdl_mk(cf, mk=None):
    """Mật khẩu tài khoản SQL trong Windows Credential Manager; mk != None → lưu."""
    if not keyring:
        return None
    k = "AQ-Autotest:csdl:%s/%s" % (cf.get("server", ""), cf.get("db", ""))
    try:
        if mk is None:
            return keyring.get_password(k, cf.get("user") or "")
        keyring.set_password(k, cf.get("user") or "", mk)
    except Exception as e:
        print("(Không dùng được Windows Credential Manager: %s)" % type(e).__name__)
    return mk


def csdl_chay(cf, mk, cau, cho=10):
    """Chạy các câu SELECT qua PowerShell + SqlClient có sẵn của Windows (không cài thêm gì). cau = [(sql, [(tên, giá trị)])]
    → [{cot, dong, loi}]. Mật khẩu đi qua stdin, không nằm trên dòng lệnh; giao dịch luôn ROLLBACK."""
    import subprocess
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    vao = base64.b64encode(json.dumps({"server": cf["server"], "db": cf["db"], "user": cf.get("user") or "", "win": bool(cf.get("win")), "mk": mk or "", "cho": cho,
                                       "cau": [{"sql": q, "ts": [[a, str(b)] for a, b in t]} for q, t in cau]}, ensure_ascii=False).encode("utf-8"))
    p = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", CSDL_PS], input=vao, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=20 + cho + 20 * len(cau), creationflags=0x08000000 if os.name == "nt" else 0)
    try:
        t = base64.b64decode(p.stdout.strip(), validate=True).decode("utf-8")
    except ValueError:
        t = ""
    if not t:
        raise RuntimeError("Không chạy được trình đọc CSDL (PowerShell): " + (p.stderr.decode("utf-8", "replace").strip().splitlines() or ["không rõ lý do"])[0][:200])
    if t[0] == "\x03":
        so, _, chu = t[1:].partition(" ")
        if so == "18456":
            raise RuntimeError("Sai tài khoản hoặc mật khẩu SQL")
        if so in ("4060", "916"):
            raise RuntimeError("Tài khoản này không vào được CSDL %s (sai tên hoặc chưa được cấp quyền)" % cf["db"])
        if so == "-2" and cho < 30:                      # hết giờ chờ: máy chủ có thể chỉ đang chậm (vừa bật, vừa nối VPN) – chờ lâu hơn một lần
            return csdl_chay(cf, mk, cau, 30)
        if so == "-2":
            raise RuntimeError("Máy chủ SQL %s không trả lời kịp (đang chậm, chưa mở cổng, hoặc cần VPN) – mã -2" % cf["server"])
        if so in ("-1", "2", "26", "53", "121", "258", "1225", "10060", "10061", "11001"):
            raise RuntimeError("Không tới được máy chủ SQL %s (sai tên, chưa mở cổng, hoặc cần VPN) – mã %s" % (cf["server"], so))
        raise RuntimeError(chu.strip()[:240])
    out = []
    for x in t.split("\x1d")[1:]:
        if x.startswith("\x02"):
            out.append({"cot": [], "dong": [], "loi": x[1:].strip()[:240]})
            continue
        d = [[None if v == "\x01" else v for v in y.split("\x1f")] for y in x.split("\x1e")]
        out.append({"cot": d[0], "dong": d[1:], "loi": ""})
    return out


def csdl_thu():
    """aqrun.py --csdl-thu: thử nối CSDL test. Nhận JSON qua stdin {server, db, user, win, mk}; in "KQ <json>". Nối được thì nhớ mật khẩu (Credential Manager)."""
    a = json.loads(sys.stdin.readline() or "{}")
    mk = a.pop("mk", "") or ("" if a.get("win") else csdl_mk(a) or "")
    try:
        if not a.get("win") and not mk:
            raise RuntimeError("Nhập mật khẩu của tài khoản SQL")
        d = csdl_chay(a, mk, [("SELECT HAS_PERMS_BY_NAME(DB_NAME(),'DATABASE','UPDATE') AS u, HAS_PERMS_BY_NAME(DB_NAME(),'DATABASE','INSERT') AS i, HAS_PERMS_BY_NAME(DB_NAME(),'DATABASE','DELETE') AS d", []),
                              ("SELECT COUNT(*) AS n FROM sys.tables WHERE name IN ('SDMSV','KToHoc','MKQDK','KDMMH','NDMNV')", []), ("SELECT TOP 1 IDSV FROM SDMSV", [])])
        if d[1]["loi"] or int(d[1]["dong"][0][0]) < 5:
            raise RuntimeError("Nối được, nhưng %s không có đủ bảng của Edusoft – kiểm lại tên CSDL và quyền đọc" % a.get("db"))
        if d[2]["loi"]:
            raise RuntimeError("Nối được, nhưng tài khoản chưa có quyền đọc bảng: " + d[2]["loi"])
        kq = {"ok": True, "loi": "", "ghi": "1" in (d[0]["dong"] or [[]])[0]}
        if not a.get("win"):
            csdl_mk(a, mk)
    except Exception as e:
        kq = {"ok": False, "loi": (str(e).splitlines() or [type(e).__name__])[0].replace(mk or "\0", "***")[:260]}
    print("KQ " + json.dumps(kq, ensure_ascii=False), flush=True)


def dc_gt(v):
    """Đưa giá trị web / CSDL về cùng dạng để so: số 7.50 = 7.5, ngày 01/12/2026 = 2026-12-01T00:00:00, trống = null."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "1" if v else "0"
    t = re.sub(r"\s+", " ", str(v)).strip()
    if t.lower() in ("true", "false"):
        return "1" if t.lower() == "true" else "0"
    if re.fullmatch(r"[+-]?\d{1,15}(?:[.]\d+)?", t) and not re.match(r"[+-]?0\d", t):
        x = t.lstrip("+")
        return (x.rstrip("0").rstrip(".") if "." in x else x) or "0"
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)(?:[T ](\d\d):(\d\d)\S*)?", t)
    if m:
        return "%s-%s-%s" % m.group(1, 2, 3) + ("" if m.group(4) in (None, "00") and m.group(5) in (None, "00") else " %s:%s" % m.group(4, 5))
    m = re.fullmatch(r"(\d\d?)/(\d\d?)/(\d{4})(?: (\d\d?):(\d\d)\S*)?", t)
    if m:
        return "%s-%02d-%02d" % (m.group(3), int(m.group(2)), int(m.group(1))) + ("" if not m.group(4) or int(m.group(4)) + int(m.group(5)) == 0 else " %02d:%s" % (int(m.group(4)), m.group(5)))
    return t


def dc_bang_nhau(a, b):
    if a == b:
        return True
    return bool(re.match(r"\d{4}-\d\d-\d\d", a) and re.match(r"\d{4}-\d\d-\d\d", b) and a[:10] == b[:10] and (len(a) == 10 or len(b) == 10))      # một bên chỉ có ngày


def dc_dong(j):
    """JSON trang nhận → {đường dẫn danh sách: [dòng phẳng]}; dòng con mang theo ô của dòng cha (vd học kỳ của từng môn)."""
    out = {}

    def di(x, cha, d, sau):
        if sau > 7 or not isinstance(x, dict):
            return
        o = {**cha, **{k: v for k, v in x.items() if not isinstance(v, (dict, list))}}
        for k, v in x.items():
            if isinstance(v, dict):
                di(v, o, d + "." + k, sau + 1)
            elif isinstance(v, list) and v and isinstance(v[0], dict):
                for y in v[:CSDL_TOP]:
                    if isinstance(y, dict):
                        out.setdefault(d + "." + k, []).append({**o, **{a: b for a, b in y.items() if not isinstance(b, (dict, list))}})
                        di(y, o, d + "." + k, sau + 1)
    di(j if isinstance(j, dict) else {"data": j}, {}, "", 0)
    return out


DC_KHOA = re.compile(r"^(id|ma)(?=[_A-Z])|^(id|ma)[a-z]{2,8}$|nhhk|hoc_ky|nam_hoc|so_bao_danh", re.I)


def dc_so(web, kq, doi):
    """So dòng web (JSON) với kết quả SELECT. → {n, khop, lech:[…], thieu:[khoá], cot, an} hoặc None khi không đủ cột chung.
    Web được phép ÍT dòng hơn CSDL (web lọc thêm theo chỉnh định); điều không được phép là web hiện giá trị khác CSDL."""
    co = {}
    for y in web[:50]:
        for k in y:
            co.setdefault(k.lower(), k)
    cap = []                                                   # (vị trí cột SQL, ô JSON)
    for i, c in enumerate(kq["cot"]):
        for t in [c] + list(doi.get(c.lower(), [])):
            k = co.get(t.lower())
            if k and k not in [b for _, b in cap] and any(y.get(k) not in (None, "") for y in web):
                cap.append((i, k))
                break
    khoa = [x for x in cap if DC_KHOA.search(x[1])]
    if len(cap) < 2 or not khoa or len(cap) == len(khoa) and len(cap) < 3:
        return None
    theo = {}
    for d in kq["dong"]:
        theo.setdefault(tuple(dc_gt(d[i]) for i, _ in khoa), []).append(d)
    out = {"n": len(web), "khop": 0, "lech": [], "thieu": [], "an": 0, "cot": [k for _, k in cap], "csdl": len(kq["dong"])}
    for y in web:
        kh = tuple(dc_gt(y.get(k)) for _, k in khoa)
        ten = ", ".join("%s=%s" % (k, v) for (_, k), v in zip(khoa, kh) if not k.lower().startswith("id")) or ", ".join("%s=%s" % (k, v) for (_, k), v in zip(khoa, kh))
        tot = None
        for d in theo.get(kh, []):
            sai, an = [], 0
            for i, k in cap:
                a, b = dc_gt(y.get(k)), dc_gt(d[i])
                if dc_bang_nhau(a, b) or (b == "" and a in ("0", "-")):
                    continue
                if a == "":                                    # web để trống (chưa công bố / không cho xem) – không tính là sai
                    an += 1
                else:
                    sai.append((k, a, b))
            if tot is None or len(sai) < len(tot[0]):
                tot = (sai, an)
            if not sai:
                break
        if tot is None:
            out["thieu"].append(ten)
        elif tot[0]:
            out["lech"] += [{"dong": ten, "cot": k, "web": a, "csdl": b} for k, a, b in tot[0]]
        else:
            out["khop"] += 1
            out["an"] += bool(tot[1])
    return out


class DoiChieu:
    """So số liệu trang web test nhận được (JSON của API) với câu SELECT tương ứng trên CSDL test. Bản đồ API → SELECT (netweb-api.json) và cấu hình
    CSDL (csdl.json, không có mật khẩu) do người dùng khai báo ở Máy chạy thử › Netweb. Chỉ SELECT, chỉ khi trang test đúng là trang đã khai báo cùng CSDL."""

    def __init__(self, goc):
        self.cf, self.bd, self.bat, self.vi_sao = {}, {}, False, ""
        self.q, self.moi, self.id, self.loi, self.dang = [], {}, {}, "", {}
        try:
            self.cf = json.loads((BASE / "csdl.json").read_text("utf-8"))
            if self.cf.get("bat") is False or not (self.cf.get("thu") or {}).get("ok"):
                return
            if not self.cung_trang(goc, self.cf.get("web")):
                self.vi_sao = "CSDL đang khai báo cho %s, không phải trang đang test" % self.cf.get("web")
                return
            self.bd = json.loads((BASE / "netweb-api.json").read_text("utf-8"))["api"]
            self.bat = True
        except (OSError, ValueError, KeyError):
            pass

    @staticmethod
    def goc_web(u):
        return re.sub(r"/+$", "", re.split(r"[#?]", str(u or "").strip().lower())[0])

    @classmethod
    def cung_trang(cls, a, b):
        a, b = cls.goc_web(a), cls.goc_web(b)
        return bool(a and b) and (a == b or a.startswith(b + "/"))

    def _api(self, url):
        """Đường dẫn API có câu SELECT trong bản đồ; "" = không phải."""
        m = re.match(re.escape(self.goc_web(self.cf["web"])) + r"/(api/[^?#]+)", url, re.I)
        u = m.group(1).lower().rstrip("/") if m else ""
        return u if (self.bd.get(u) or {}).get("cau") else ""

    def gui(self, rq):
        if self._api(rq.url):
            self.dang[rq] = time.time()

    def xong(self, rq):
        self.dang.pop(rq, None)

    def nhan(self, r):
        """Sự kiện "có trả lời" của trình duyệt: chỉ nhớ lời gọi API có trong bản đồ (nội dung đọc sau, ở doc())."""
        try:
            u = self._api(r.url)
            if u and r.status == 200:
                self.q = self.q[-60:] + [(u, r)]
        except Exception:
            pass

    def cho(self, page, giay=10):
        """Chờ các lời gọi API đang chạy trả lời xong (bấm nút xong trang mới gọi API, trễ một nhịp)."""
        han = time.time() + giay
        page.wait_for_timeout(300)
        while self.dang and time.time() < han:
            xem_dung()
            page.wait_for_timeout(200)
        self.dang.clear()

    def doc(self):
        ds, self.q = self.q, []
        for u, r in ds:
            try:
                j = r.json()
                try:
                    gui = json.loads(r.request.post_data or "{}")
                except ValueError:
                    gui = {}
                url = {k.lower(): v for k, v in re.findall(r"[?&]([^=&]+)=([^&#]*)", r.url)}
                self.moi.pop(u, None)
                self.moi[u] = {"j": j, "gui": gui if isinstance(gui, dict) else {}, "url": url}
            except Exception:
                pass

    def _ts(self, ng, x):
        """Giá trị tham số; None = chưa biết."""
        if ng in ("sv", "nv", "user"):
            return self.id.get("sv" if ng == "sv" else "nv" if ng == "nv" else self.id.get("vai"))
        if ng.startswith("url:"):
            v = x["url"].get(ng[4:].lower())
        else:
            v = x["gui"]
            for k in ng.split(":", 1)[1].split("."):
                v = next((b for a, b in v.items() if a.lower() == k.lower()), None) if isinstance(v, dict) else None
        return None if v is None or isinstance(v, (dict, list)) or str(v).strip() in ("", "0") else v

    def cau(self, u, x):
        """Các câu SELECT chạy được cho lời gọi x: bỏ điều kiện chưa biết giá trị (kết quả chỉ nhiều dòng hơn, vẫn so được)."""
        a, out = self.bd[u], []
        for q in a["cau"]:
            dau, _, dk = q["sql"].partition("\nWHERE ")
            biet = {}
            for t in set(re.findall(r"@(\w+)", q["sql"])):
                v = self._ts(a.get("ng", {}).get(t) or ("sv" if t.lower() == "idsv" else "url:" + t), x)
                if v is not None:
                    biet[t] = v
            if set(re.findall(r"@(\w+)", dau)) - set(biet):
                continue
            ds = [y for y in dk.split("\n  AND ") if y and not set(re.findall(r"@(\w+)", y)) - set(biet)]
            loc = any("@" in y for y in ds) or "@" in dau
            if not loc and len(q.get("bang") or []) > 2:       # không còn điều kiện nào: chỉ đọc danh mục nhỏ, không quét cả CSDL
                continue
            sql = re.sub(r"^SELECT TOP \d+ ", "SELECT TOP %d " % CSDL_TOP, dau) + ("\nWHERE " + "\n  AND ".join(ds) if ds else "")
            if csdl_ok(sql):
                out.append((sql, [(t, v) for t, v in biet.items() if re.search(r"@%s\b" % t, sql)]))
        return out

    def chay(self, tk, chi=""):
        """tk = (mã, mật khẩu, vai) đang đăng nhập web. chi = chỉ API có chữ này. → [{api, tt, …dc_so}] ; self.loi = lý do không so được."""
        self.doc()
        ds, self.loi = {u: x for u, x in self.moi.items() if not chi or chi.lower() in u}, ""
        for u in ds:
            self.moi.pop(u, None)
        ds = {u: (x, dc_dong(x["j"])) for u, x in ds.items()}
        ds = {u: v for u, v in ds.items() if v[1]}
        if not ds:
            return []
        mk = "" if self.cf.get("win") else csdl_mk(self.cf)
        if mk is None:
            self.loi = "chưa có mật khẩu CSDL trên máy này"
            return []
        try:
            if tk and self.id.get("ma") != tk[0]:
                gv = tk[2] == "gv"
                d = csdl_chay(self.cf, mk, [("SELECT TOP 2 %s FROM %s WHERE %s = @ma" % (("IDNV", "NDMNV", "MaNV") if gv else ("IDSV", "SDMSV", "MaSV")), [("ma", tk[0])])])[0]
                if len(d["dong"]) != 1:
                    self.loi = "tài khoản %s không có trong CSDL %s – có thể nối nhầm CSDL" % (tk[0], self.cf["db"])
                    return []
                vai = "nv" if gv else "sv"
                self.id = {"ma": tk[0], "vai": vai, vai: d["dong"][0][0]}
            viec = [(u, q) for u, (x, _) in ds.items() for q in self.cau(u, x)][:24]
            kq = csdl_chay(self.cf, mk, [q for _, q in viec]) if viec else []
        except Exception as e:
            self.loi = str(e).splitlines()[0][:200] if str(e) else type(e).__name__
            return []
        out = []
        for u, (x, bang) in ds.items():
            for ten, dong in bang.items():
                tot = None
                for (v, q), k in zip(viec, kq):
                    s = dc_so(dong, k, self.bd[u].get("doi", {})) if v == u and not k["loi"] and k["dong"] else None
                    if s:
                        day = len(k["dong"]) >= CSDL_TOP
                        diem = (len(s["thieu"]) * 2 <= s["n"], len(s["cot"]), s["khop"])
                        if tot is None or diem > tot[0]:
                            tot = (diem, dict(s, api=u, bang=ten.strip("."), sql=q[0], day=day))
                if tot:
                    s = tot[1]
                    # quá nửa số dòng không thấy trong CSDL → câu SELECT không đúng ngữ cảnh, không kết luận
                    s["tt"] = "lech" if s["lech"] and tot[0][0] else "chua" if not tot[0][0] or s["day"] and s["thieu"] else "lech" if s["thieu"] else "khop"
                    out.append(s)
        return out


class Run:
    def __init__(self, sc, es):
        self.sc = sc
        self.es = es
        es.say_cb = self.say
        es.ui_map = sc.get("uiMap") if isinstance(sc.get("uiMap"), dict) else {}
        es.map_notes = []
        ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.id = "sc-%s-%s" % (sc["code"].lower(), ts)
        self.dir = BASE / "results" / self.id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.steps = [dict(res=None, shots=[], at=None, note="") for _ in sc.get("steps", [])]
        self.alts = [dict(res=None, shots=[], at=None, note="") for _ in sc.get("altFlows", [])]
        self._filter = None                             # ô tìm kiếm của lưới đang gõ (để xoá sau)
        self.bugs = []
        self.log = []
        self.ctrl_t = False        # đã nhấn Ctrl+Shift+T (bật hiện "Thời gian mở form") trong lượt này
        self.halt = False          # người test đã xử lý bước lỗi → dừng luồng đang chạy, test tiếp luồng khác
        self.abort = False         # người test bấm "Dừng test"
        self.vi_sao = "Người test đã dừng test"     # ghi vào các bước không chạy khi abort
        self.started = now_iso()
        self.video = None
        self.video_file = None     # video hướng dẫn (ffmpeg) – đường dẫn trên máy chạy test
        self.dumps = []
        self.notes = []
        t = datetime.datetime.now()
        base = {"ddHHMM": t.strftime("%d%H%M"), "yymmdd": t.strftime("%y%m%d"), "HHMMSS": t.strftime("%H%M%S"), "ddmmyyyy": t.strftime("%d/%m/%Y")}
        self.vars = dict(base)
        for k, v in (sc.get("vars") or {}).items():
            self.vars[k] = self.expand(str(v))

    def expand(self, text):
        return re.sub(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", lambda m: str(self.vars.get(m.group(1), m.group(0))), str(text or ""))

    def dump(self, name):
        import unicodedata
        slug = unicodedata.normalize("NFD", name.lower().replace("đ", "d"))
        slug = "".join(c for c in slug if unicodedata.category(c) != "Mn")
        fn = "ui-%s.txt" % re.sub(r"[^a-z0-9-]+", "-", slug).strip("-")
        try:
            n = self.es.dump_ui(self.dir / fn)
            if fn not in self.dumps:
                self.dumps.append(fn)
            self.say("Đã ghi cây giao diện (%d phần tử) vào %s" % (n, fn))
        except Exception as e:
            self.say("Không ghi được cây giao diện: %s" % e)

    def say(self, line):
        self.log.append(stamp() + "  " + line)
        print("  ", line)

    # ---------- lệnh web_… (test Netweb / app web, xem class Web) ----------
    def web_tk(self):
        """Tài khoản test web của lượt này: (mã, mật khẩu, vai) hoặc None. Mã lấy từ kịch bản / Máy chạy thử, mật khẩu từ Credential Manager."""
        tk = self.sc.get("webTk") or CFG.get("webTk") or {}
        v = getattr(self, "web_vai", "") or tk.get("dung") or "sv"
        ma = tk.get(v) if v in ("sv", "gv") else v
        host = Web.host_of(self.sc.get("webUrl") or CFG.get("webUrl"))
        mk = web_mk(host, ma) if ma else None
        return (ma, mk, v if v in ("sv", "gv") else "") if mk else None

    def web_vao(self, w):
        """Tự đăng nhập một lần. → ghi chú, hoặc "" khi phải nhờ người test (lý do ở w.ly_do)."""
        tk, w.ly_do = self.web_tk(), ""
        if not tk:
            return ""
        CAP.show("%s · Đăng nhập web" % self.sc.get("code", ""), "Tài khoản test %s" % tk[0])
        d = w.dang_nhap(*tk)
        w.da_vao = tk[0]
        if d["ok"]:
            return "Đăng nhập web bằng %s" % tk[0]
        w.ly_do = d["loi"]
        return ""

    def dc_buoc(self, rec, label, chi="", kiem=False):
        """Đối chiếu số liệu trang web vừa nhận với CSDL test → chữ ghi vào bước ("" = không có gì để so). Lệch được ghi ⚠ để người test xem, không tự đánh Lỗi
        (web có thể đổi số liệu theo chỉnh định của trường); lệnh web_db: thì lệch = bước Lỗi."""
        w = getattr(self, "web", None)
        dc = getattr(w, "dc", None)
        if not (w and w.page and dc and dc.bat):
            if kiem and dc and dc.vi_sao:
                return "", dc.vi_sao
            return "", "chưa nối CSDL test (Máy chạy thử › Netweb)" if kiem else ""
        try:
            dc.cho(w.page)
            kq = dc.chay(self.web_tk(), chi)
        except Exception as e:
            kq, dc.loi = [], str(e)[:160]
        if dc.loi:
            return "", dc.loi
        lech = [x for x in kq if x["tt"] == "lech"]
        khop = [x for x in kq if x["tt"] == "khop"]
        if lech or khop:
            self._dc_file(label, kq)
        if lech:
            vd = [("%s · %s: web \"%s\", CSDL \"%s\"" % (y["dong"], y["cot"], y["web"][:40], y["csdl"][:40])) for x in lech for y in x["lech"][:2]] + \
                 ["%s có trên web, không thấy trong CSDL" % y for x in lech for y in x["thieu"][:1]]
            return "⚠ Đối chiếu CSDL: lệch %d chỗ – %s (xem doi-chieu-csdl.csv)" % (sum(len(x["lech"]) + len(x["thieu"]) for x in lech), "; ".join(vd[:2])), ""
        if khop:
            an = sum(x["an"] for x in khop)
            return "Đối chiếu CSDL: %d/%d dòng khớp%s" % (sum(x["khop"] for x in khop), sum(x["n"] for x in khop), " (web để trống ô ở %d dòng)" % an if an else ""), ""
        return "", "không có số liệu nào của trang so được với CSDL" if kiem else ""

    def _dc_file(self, label, kq):
        import csv
        f = self.dir / "doi-chieu-csdl.csv"
        moi = not f.exists()
        with open(f, "a", encoding="utf-8-sig" if moi else "utf-8", newline="") as o:
            w = csv.writer(o)
            if moi:
                w.writerow(["Bước", "API", "Bảng trên web", "Kết quả", "Dòng", "Cột", "Web", "CSDL"])
            for x in kq:
                dau = [label, "/" + x["api"], x["bang"]]
                w.writerow(dau + [{"khop": "Khớp", "lech": "LỆCH", "chua": "Không kết luận được"}[x["tt"]], "%d/%d dòng khớp" % (x["khop"], x["n"]), "so: " + ", ".join(x["cot"]), "", "%d dòng" % x["csdl"]])
                if x["tt"] == "lech":
                    for y in x["lech"][:300]:
                        w.writerow(dau + ["LỆCH", y["dong"], y["cot"], y["web"], y["csdl"]])
                    for y in x["thieu"][:300]:
                        w.writerow(dau + ["LỆCH", y, "(cả dòng)", "có", "không có"])

    def web_verb(self, verb, arg):
        w = getattr(self, "web", None)
        if not w:
            w = self.web = Web(self.sc.get("webUrl") or CFG.get("webUrl"))
        notes = []
        if verb == "web":
            moi = not getattr(w, "da_vao", "") and self.web_tk()
            if moi:                                                  # lượt chạy bắt đầu bằng đúng tài khoản test, không dùng lại phiên cũ
                w.thoat()
            u = w.mo(arg)
            self.web_ban = getattr(self, "web_ban", "") or w.ban()
            if moi or w.can_dang_nhap():
                ghi = self.web_vao(w)
                if ghi:
                    notes.append(ghi)
                    u = w.mo(arg)
            self.web_ban = self.web_ban or w.ban()
            if w.can_dang_nhap():
                if self.ask_manual("%s · đăng nhập web" % self.sc.get("code", ""), "Đăng nhập trang web test trên cửa sổ trình duyệt vừa mở%s, " % (" (%s)" % w.ly_do if getattr(w, "ly_do", "") else "") +
                                   "vào được trang chính rồi bấm Đạt.") != "ok":
                    raise RuntimeError("Chưa đăng nhập được trang web test")
                w.page = [p for p in w.ctx.pages if w.host_of(p.url) == w.host][-1:] and [p for p in w.ctx.pages if w.host_of(p.url) == w.host][-1] or w.page
                u = w.mo(arg)
                if w.can_dang_nhap():
                    raise RuntimeError("Mở lại trang vẫn đòi đăng nhập – tài khoản không có quyền trang này hoặc phiên chưa lưu")
            return notes + ["Mở trang " + u]
        if verb == "web_login":                                    # web_login: sv | gv | <mã tài khoản> – đổi tài khoản test
            self.web_vai = arg.strip()
            if not self.web_tk():
                raise RuntimeError("Chưa có tài khoản test \"%s\" – khai báo ở Máy chạy thử › Netweb rồi bấm Kiểm tra đăng nhập" % arg.strip())
            w.thoat()
            w.mo("")
            ghi = self.web_vao(w)
            if not ghi:
                if self.ask_manual("%s · đăng nhập web" % self.sc.get("code", ""), "%s. Vào được trang chính thì bấm Đạt." % (w.ly_do or "Tự đăng nhập trên trình duyệt")) != "ok":
                    raise RuntimeError("Không đăng nhập được tài khoản " + arg.strip())
                ghi = "Người test đã đăng nhập"
            return [ghi]
        if not w.page:
            raise RuntimeError("Chưa mở trang web nào – thêm lệnh web: <đường dẫn> trước")
        if verb in ("web_click", "web_save"):
            ten, vung = split_col(arg)
            c = w.tim(ten, ("nut", "link", "tab", "muc"), vung)
            if WEB_CAM.search(c["t"]) or (verb == "web_click" and WEB_DOI.search(c["t"]) and c["k"] == "nut"):
                res = self.ask_manual("%s · nút đổi dữ liệu" % self.sc.get("code", ""), "Nút \"%s\" có thể đổi dữ liệu. Kiểm lại đúng dữ liệu test rồi TỰ BẤM nút này, xong chọn Đạt." % c["t"])
                if res == "bad":
                    raise RuntimeError("Người test báo lỗi khi bấm " + c["t"])
                w.cho_yen()
                return [("Bỏ qua nút " if res == "skip" else "Người test đã bấm ") + c["t"]]
            w.bam(c)
            notes.append("Bấm " + c["t"])
        elif verb in ("web_type", "web_choose"):
            ten, _, v = arg.partition("=")
            ten, vung = split_col(ten.strip())
            c = w.tim(ten, ("o", "chon") if verb == "web_type" else ("chon", "o"), vung)
            (w.go if verb == "web_type" else w.chon)(c, v.strip())
            notes.append("%s = %s" % (c["t"] or ten, v.strip()))
        elif verb == "web_tick":
            ten, vung = split_col(arg)
            c = w.tim(ten, ("tick",), vung)
            w.el(c).check(force=True)
            notes.append("Tick " + c["t"])
        elif verb == "web_expect":
            if not w.co_chu(arg):
                raise RuntimeError("Trang không có chữ \"%s\"" % arg)
            notes.append("Thấy \"%s\"" % alts_of(arg)[0])
        elif verb == "web_db":                                     # so số liệu trang vừa nhận với CSDL test; lệch = bước Lỗi
            ghi, ly = self.dc_buoc(None, "Lệnh web_db", arg.strip(), True)
            if ghi.startswith("⚠"):
                raise RuntimeError(ghi[2:])
            if ly:
                raise RuntimeError("Không đối chiếu được với CSDL: " + ly)
            notes.append(ghi)
        elif verb == "web_absent":
            time.sleep(1)
            if w.co_chu(arg, 0):
                raise RuntimeError("Trang vẫn còn chữ \"%s\"" % arg)
            notes.append("Không còn \"%s\"" % arg)
        elif verb == "web_has":                                    # component phải có: nút / ô / cột (cách nhau ;)
            for x in [y.strip() for y in arg.split(";") if y.strip()]:
                ten, vung = split_col(x)
                c = w.tim(ten, None, vung)
                notes.append("Có %s \"%s\"%s" % ({"nut": "nút", "link": "liên kết", "o": "ô", "chon": "ô chọn", "tick": "ô tick", "tab": "tab", "cot": "cột", "muc": "mục"}[c["k"]], c["t"], " (đang mờ)" if c["tat"] else ""))
        elif verb == "web_row":                                    # mã => Cột = giá trị; Cột != trống
            ma, _, dk = arg.partition("=>")
            d = w.dong_bang(ma.strip())
            if d is None:
                raise RuntimeError("Bảng không có dòng \"%s\"" % ma.strip())
            cot = {fold(k): (k, v) for k, v in d.items()}
            sai = []
            for x in [y.strip() for y in dk.split(";") if y.strip()]:
                m = re.match(r"^(.+?)\s*(!=|=)\s*(.*)$", x)
                ten, ss, mong = (m.group(1), m.group(2), m.group(3).strip()) if m else (x, "", "")
                k = cot.get(fold(ten)) or next((v for q, v in cot.items() if fold(ten) in q), None)
                if not k:
                    sai.append("không có cột " + ten)
                    continue
                gt = "" if fold(mong) == "trong" else mong
                if ss and ((norm(k[1]) == norm(gt)) != (ss == "=")):
                    sai.append("%s = \"%s\", cần %s \"%s\"" % (k[0], k[1], ss, mong))
                notes.append("%s: %s" % k)
            if sai:
                raise RuntimeError("Dòng %s sai: %s" % (ma.strip(), "; ".join(sai)))
        elif verb == "web_scan":                                   # đọc component của trang → web-<tên>.json (để viết kịch bản / cập nhật danh mục)
            ds = w.quet()
            slug = re.sub(r"[^a-z0-9]+", "-", fold(arg or "trang")).strip("-") or "trang"
            (self.dir / ("web-%s.json" % slug)).write_text(json.dumps({"url": w.page.url.split("?")[0], "tieu_de": w.page.title(),
                                                                       "component": [{k: v for k, v in c.items() if k not in ("id", "gt", "mat")} for c in ds]}, ensure_ascii=False, indent=1), "utf-8")
            dem = {}
            for c in ds:
                dem[c["k"]] = dem.get(c["k"], 0) + 1
            notes.append("Đọc %d component: %s → web-%s.json" % (len(ds), ", ".join("%d %s" % (v, k) for k, v in dem.items()), slug))
        elif verb == "web_shot":
            self.shot_into(notes, arg or "web")
        else:
            raise RuntimeError("Không hiểu lệnh " + verb)
        return notes + ([c["ghi"]] if verb in ("web_click", "web_save", "web_type", "web_choose", "web_tick") and c.get("ghi") else [])

    def shot(self, name):
        try:
            box = None
            w = getattr(self, "web", None)
            if w and w.page:                                       # đang test web: chụp đúng trang, không chụp cả màn hình
                slug = re.sub(r"[^a-z0-9-]+", "-", fold(name)).strip("-") or "anh"
                w.page.screenshot(path=str(self.dir / (slug + ".png")))
                return slug + ".png"
            target = self.es.main if self.es.main is not None else self.es.login if self.es.login_open() else next(iter(self.es.windows()), None)
            if target is not None:
                r = target.rectangle()
                pad = 0 if target is self.es.main else 220   # khung đăng nhập: chụp rộng ra để thấy cả thông báo
                box = (r.left - pad, r.top - pad // 2, r.right + pad, r.bottom + pad)
            CAP.hidden(True)
            try:
                img = ImageGrab.grab(bbox=box, all_screens=True)
            finally:
                CAP.hidden(False)
            import unicodedata
            slug = unicodedata.normalize("NFD", str(name).lower().replace("đ", "d"))
            slug = re.sub(r"[^a-z0-9-]+", "-", "".join(c for c in slug if unicodedata.category(c) != "Mn")).strip("-") or "anh"
            fn = slug + ".png"
            img.save(self.dir / fn)
            return fn
        except Exception as e:
            self.say("Không chụp được ảnh: %s" % e)
            return None

    def check_ex(self, rec, label, kind, idx, text):
        """Phát hiện hộp thoại lỗi EX sau thao tác; nếu có thì lấy chi tiết + menu code."""
        for d in self.es.dialogs():
            body = self.es.dialog_text(d)
            if not self.es.is_error_dialog(d, body):
                continue
            CAP.show("Phát hiện lỗi EX", label + " · lấy chi tiết (Ctrl+Shift+E) và menu code (Ctrl+Shift+F)")
            shots = []
            pkb.send_keys("^+e")
            time.sleep(2)
            detail = "\n".join(self.es.dialog_text(x) for x in self.es.dialogs()) or body
            s = self.shot("%s-ex" % label.lower())
            if s:
                shots.append(s)
            pkb.send_keys("{ESC}")
            time.sleep(1)
            pkb.send_keys("^+f")
            time.sleep(2)
            code_txt = "\n".join(self.es.dialog_text(x) for x in self.es.dialogs())
            m = re.search(r"([A-Za-z]{2,}[A-Za-z0-9_\.]*\d+[A-Za-z0-9_]*)", code_txt or "")
            s2 = self.shot("%s-menucode" % label.lower())
            if s2:
                shots.append(s2)
            pkb.send_keys("{ESC}")
            rec["res"] = "bad"
            rec["note"] = "Lỗi EX" + (" · menu code " + m.group(1) if m else "")
            rec["shots"] += shots
            self.bugs.append(dict(kind=kind, stepIndex=idx, stepText=text, type="ex", exDetail=detail[:4000], menuCode=m.group(1) if m else "", shots=shots))
            self.say("%s: LỖI EX%s" % (label, " (menu code %s)" % m.group(1) if m else ""))
            return True
        return False

    # --- thực hiện một bước
    def do_actions(self, actions, label=""):
        """Ngôn ngữ thao tác (mỗi dòng một lệnh, giá trị có thể dùng biến {TEN_BIEN} của kịch bản):
          menu: A/ B/ C                 mở menu
          menu_time: A/ B/ C            nhấn Ctrl+Shift+T (Edusoft hiện thời gian mở form) rồi mở menu; ghi thời gian Edusoft báo + thời gian bộ test đo
          fieldbtn: Mã SV|#MaSV @ Vùng   bấm nút "…" của ô nhập trên form → mở danh sách chọn (vd Danh sách sinh viên → find_row → time_click: Chọn)
          time_check: 10                 đầu ra case chậm: lần đo gần nhất (Edusoft báo "Thời gian mở form", không có thì số giây bộ test đo) ≤ 10 giây → Đạt
          time_click: Chọn               bấm nút rồi chờ dữ liệu hiện xong; đọc "Thời gian mở form: Ns" ở thanh dưới đáy (Ctrl+Shift+T), chụp ảnh
          click: Thêm|Thêm mới          bấm nút / mục (nhiều tên cách nhau |)
          type: Nhãn|Nhãn khác = giá trị   gõ vào ô cạnh nhãn (ô trống: "= ")
          type: #TenControl = giá trị     gõ vào ô theo tên control (automationId trong ui-*.txt, vd #SoQDSV) –
                                         dùng cho màn hình Edusoft vì nhãn ô không có trong cây giao diện
          select: Nhãn|#Ten = giá trị     ô tra cứu/danh sách: gõ giá trị rồi CHỌN dòng khớp trong danh sách thả xuống
                                         (ô theo #Ten, hoặc nhãn có trong bảng nhãn → id; còn lại gõ rồi Enter như cũ)
          · Nhãn ô / nút ghi bằng chữ: console gửi kèm kịch bản bảng `uiMap` (nhãn → AutomationId, tra edusoft-catalog.json theo
            các menu kịch bản mở) – bộ test tìm ô / nút theo id trước ("Lý do quyết định" → #IDLDQDSV, viết tắt QĐ/SV… được hiểu),
            ghi "Ô … → #Id" vào ghi chú bước; không có id trên màn hình thì tìm theo nhãn như cũ
          choose: #Ten = giá trị         mở danh sách của ô (nút ▾) rồi bấm chọn dòng khớp, không gõ trước
          cell: Cột = giá trị @ Lưới     gõ vào ô của cột ở dòng đang nhập (dòng dưới cùng) của lưới "Lưới"
          cellbtn: Cột @ Lưới            bấm nút "…" của ô (dòng dưới cùng) – mở cửa sổ chọn (vd Danh sách lớp → find_row → Chọn)
          close: Tên màn hình            tắt màn hình chức năng bằng nút X trên tab (test xong chức năng nào tắt chức năng đó)
          click: Nút @ Vùng              bấm nút thuộc vùng (vd "Thêm @ Danh sách sinh viên" ≠ Thêm của danh sách trái)
          save: Lưu                      bấm Lưu và kiểm tra thông báo (lỗi → bước Lỗi)
                                         + đọc THANH TRẠNG THÁI dưới đáy ("… thành công") – Edusoft báo kết quả ở đó
          expect: chữ                    chờ chữ xuất hiện trên màn hình
          expect_dialog: mẫu|mẫu         phải có thông báo khớp mẫu; ghi lại nội dung rồi đóng
          find_row: giá trị @ Cột|Cột    tìm dòng: gõ giá trị vào Ô TÌM KIẾM của cột (dòng lọc có icon phễu ngay dưới
                                         tiêu đề cột) rồi chọn dòng khớp; không ghi cột thì chỉ xem các dòng đang hiện
          delete_row: giá trị @ Cột      xóa dòng (lưới có cột ô chọn: tick ô của dòng trước khi bấm Xóa); form "Danh sách đang chọn để xóa" chỉ được có dòng mang giá trị → tick → Thực hiện;
                                         hộp "Xác nhận xóa…?" chỉ bấm Có khi nêu đúng giá trị hoặc đã kiểm form
          delete_row: giá trị @ Cột => Nút @ Vùng   gỡ dòng khỏi LƯỚI CON bằng nút riêng (vd "{MSSV} @ Mã SV => Xóa sinh viên
                                         @ Danh sách sinh viên" trong QĐ đang Sửa): cùng các bước xác nhận an toàn nhưng không đòi
                                         thanh trạng thái báo xóa thành công – sau đó phải "save: Lưu"
          cancel                         hủy thao tác đang nhập (không lưu)
          dump: tên                      ghi cây giao diện ra file ui-tên.txt
          unique: BIẾN @ Cột             giá trị {BIẾN} không được có sẵn trong lưới đang mở – có thì tự đổi
                                         giá trị test khác (mã: đổi số cuối · tên: lấy tên test khác) rồi tìm lại
          pick: BIẾN = lọc|lọc @ cột     đọc các dòng của lưới đang mở, giữ dòng có chữ "lọc", chọn NGẪU NHIÊN
                                         một dòng: {BIẾN} = ô của cột (không ghi cột = ô đầu), {BIẾN_DONG} = cả dòng
          absent: giá trị @ Cột          giá trị KHÔNG còn trong lưới (kiểm tra sau khi xóa)
                                         vẫn thấy → tắt màn hình (X), mở lại menu, kiểm tra lần nữa
          shot: tên                      chụp ảnh màn hình vào bước
          row: mã @ Cột khoá => Cột A|tên khác; Cột B
                                         tìm hồ sơ theo mã (ô tìm kiếm của cột khoá), ĐỌC giá trị các cột của dòng đó, ghi vào bước;
                                         lần đọc đầu tiên của mã = DỮ LIỆU ĐẦU VÀO (để so ở row_check). Không có hồ sơ / cột → bước Lỗi
          row_check: mã @ Cột khoá => Cột A = giữ nguyên; Cột B = 0105; Cột C = trống; Cột D != trống
                                         đọc lại dòng và SO: giữ nguyên = bằng giá trị đầu vào; sai → tắt, mở lại màn hình đọc lần nữa;
                                         vẫn sai → bước Lỗi kèm giá trị trước / sau
          row_base: mã @ Cột khoá => Cột A; …   như row: nhưng GHI ĐÈ giá trị đầu vào (đọc lại ngay trước thao tác sắp kiểm)
          tay: lời nhắc                  giữa bước: chờ người test tự thao tác trên Edusoft (Lưu, Đồng bộ, Cập nhật theo file…) rồi bấm
                                         Đạt / Lỗi trên popup – Lỗi thì dừng bước; các lệnh sau (row_check…) tự kiểm dữ liệu
          slide: Tiêu đề | nội dung      (video hướng dẫn) cảnh tĩnh phủ màn hình đang quay, giữ tới bước sau
          point: Tên|Tên khác, Tên 2     (video hướng dẫn) đưa chuột tới phần tử + viền đỏ, không bấm; không thấy thì bỏ qua
          rec_pause / rec_resume         (video hướng dẫn) tạm dừng / quay tiếp – vd lúc người test gõ mật khẩu web
          web: #/home/hocphi             (test web) mở trang của trang web test (webUrl của kịch bản); đòi đăng nhập thì người test tự đăng nhập
          web_click: Nút @ Vùng          bấm nút / link / tab theo nhãn; nút đổi dữ liệu (Lưu, Đăng ký…) → nhắc người test tự bấm
          web_save: Lưu                  bấm nút Lưu của DỮ LIỆU TEST (Xóa / Thanh toán vẫn do người test bấm)
          web_type: Nhãn = giá trị       · web_choose: Nhãn = mục · web_tick: Nhãn
          web_has: Cột A; Nút B @ Vùng   trang phải có các component này · web_expect: chữ · web_absent: chữ
          web_row: mã => Cột = giá trị   đọc dòng của bảng có mã rồi so
          web_login: sv | gv | mã        đổi sang tài khoản test khác (khai báo ở Máy chạy thử › Netweb), tự đăng nhập
          web_db: [tên API]              so số liệu trang vừa tải với CSDL test (đã khai báo ở Máy chạy thử › Netweb); lệch → bước Lỗi.
                                         Không ghi lệnh này thì cuối mỗi bước web bộ test vẫn tự so và chỉ ghi chú ⚠ khi lệch
          web_scan: tên                  đọc mọi component của trang (ô, nút, cột, tab) → web-tên.json · web_shot: tên
          key / wait / ok / note         như cũ"""
        es = self.es
        notes = []
        n = 0
        es.map_notes = []                               # ghi chú nhãn → #Id còn sót từ bước lỗi trước không sang bước này
        for a in actions:
            if es.map_notes:                            # nhãn → #Id của lệnh trước (ghi để người viết kịch bản biết id thật)
                notes += ["Ô " + x for x in es.map_notes]
                es.map_notes = []
            a = self.expand(a).strip()
            if not a:
                continue
            xem_dung()
            if n:
                time.sleep(ACTION_DELAY)
            n += 1
            verb, _, arg = a.partition(":")
            verb, arg = verb.strip().lower(), arg.strip()
            if verb.endswith("?"):                      # lệnh tuỳ chọn: không thấy thì bỏ qua
                try:
                    notes += self.do_actions([verb[:-1] + ": " + arg], label)
                except LookupError as e:
                    notes.append("(bỏ qua: %s)" % e)
                continue
            if verb == "web" or verb.startswith("web_"):  # test web: Netweb / app web
                notes += self.web_verb(verb, arg)
            elif verb == "menu":
                es.open_menu(arg)
            elif verb == "menu_time":                   # mở menu + đo thời gian tới khi màn hình hiện xong (case "mở menu lâu")
                name = (menu_segs(arg) or [arg])[-1]
                if not self.ctrl_t:
                    self.press_ctrl_t()                 # người dùng dạy: Ctrl+Shift+T trước khi mở menu → Edusoft hiện thời gian mở form
                before = es.handles()
                t0 = time.time()
                es.open_menu(arg, settle=False)
                secs = es.wait_idle() - t0
                shown, dlg = es.form_time_text(before)
                self.last_time = (self.secs_of(shown), secs)
                if shown:
                    self.shot_into(notes, "thoi-gian-mo-form")
                    es.close_info(dlg)
                else:
                    self.dump_once("thoi-gian-mo-form")
                notes.append("Mở menu %s – Edusoft báo: %s · bộ test đo: %.1f giây" % (name, shown, secs) if shown else
                             "Mở menu %s: %.1f giây (bộ test đo; Edusoft chưa hiện thời gian sau Ctrl+Shift+T)" % (name, secs))
            elif verb == "time_click":                  # bấm nút rồi đo tới khi dữ liệu hiện xong (vd Chọn ở Danh sách sinh viên)
                arg2, area = split_col(arg)
                el = es.find_in_area(arg2, area, timeout=15) if area else es.find_any(arg2, timeout=15, need_enabled=True)
                if es.last_pick:
                    notes.append("⚠ " + es.last_pick)
                if not self.ctrl_t:                     # Ctrl+Shift+T bật hiện thời gian – chỉ nhấn một lần mỗi lượt
                    self.press_ctrl_t()
                before = es.handles()
                t0 = time.time()
                es.click(el)
                secs = es.wait_idle() - t0
                shown, dlg = es.form_time_text(before)
                self.last_time = (self.secs_of(shown), secs)
                self.shot_into(notes, "thoi-gian-mo-form")
                if not shown:
                    self.dump_once("thoi-gian-mo-form")
                if dlg is not None:
                    es.close_info(dlg)
                nm = alts_of(arg2)[0]
                notes.append("Bấm %s – Edusoft báo: %s · bộ test đo: %.1f giây" % (nm, shown, secs) if shown else
                             "Bấm %s: %.1f giây (bộ test đo; chưa đọc được \"Thời gian mở form\" ở thanh dưới đáy)" % (nm, secs))
            elif verb == "time_check":                  # đầu ra case chậm: thời gian (Edusoft báo, không có thì bộ test đo) ≤ N giây
                lim = float((re.findall(r"\d+(?:[.,]\d+)?", arg) or ["10"])[0].replace(",", "."))
                lt = getattr(self, "last_time", None)
                if not lt:
                    raise RuntimeError("Chưa có lần đo thời gian nào trước bước này (menu_time / time_click)")
                shown_s, test_s = lt
                v, src = (shown_s, "Edusoft báo") if shown_s is not None else (test_s, "bộ test đo")
                self.shot_into(notes, "dau-ra-thoi-gian")
                if v > lim:
                    raise RuntimeError("Thời gian %.1f giây (%s) > %g giây – vẫn chậm" % (v, src, lim))
                notes.append("Thời gian %.1f giây (%s) ≤ %g giây – đạt" % (v, src, lim))
            elif verb == "fieldbtn":                    # nút "…" của ô nhập (Mã SV…) → mở danh sách chọn
                lab, area = split_col(arg)
                es.snap = es.handles()
                how = es.field_button(lab, area)
                es.cho_toi(lambda: es.new_windows(es.snap), 3)
                es.lang(1, 0.2)
                if not es.new_windows(es.snap):
                    raise RuntimeError("Bấm nút … của ô \"%s\" (%s) nhưng không mở danh sách chọn" % (lab, how))
                notes.append("Mở danh sách chọn của " + alts_of(lab)[0].lstrip("#"))
            elif verb in ("click", "dclick"):
                es.snap = es.handles()
                arg, area = split_col(arg)
                bids = [] if area else es.map_ids(arg, kind="nut")
                el = None
                es.last_pick = ""
                if bids:                                # nút có tên control trong danh mục form → theo id trước (chữ trên nút có thể khác)
                    try:
                        el = es.by_id(bids, timeout=0)
                        notes.append("Nút %s → #%s (danh mục màn hình)" % (alts_of(arg)[0], getattr(es, "last_id", bids[0])))
                    except LookupError:
                        el = None
                if el is None:
                    el = es.find_in_area(arg, area, timeout=15) if area else es.find_any(arg, timeout=15, need_enabled=True)
                warn = es.last_pick
                es.click(el, double=(verb == "dclick"))
                if warn:
                    notes.append("⚠ " + warn)
                es.lang(1, 0.3)
            elif verb == "choose" or verb == "select" and (arg.lstrip().startswith("#") or es.map_ids(arg.partition("=")[0])):
                # ô tra cứu theo #Tên, hoặc theo nhãn mà bảng nhãn → AutomationId có id: mở/gõ rồi CHỌN dòng khớp
                lab, _, val = arg.partition("=")
                lab, val = lab.strip(), val.strip()
                es.last_outer = None
                inner, _ = es.field_for(lab)
                if inner is None:
                    raise LookupError("Ô \"%s\" không chọn được (không có ô nhập)" % lab)
                outer = getattr(es, "last_outer", None)
                if outer is None:
                    try:
                        outer = inner.parent()
                    except Exception:
                        outer = None
                slug = re.sub(r"[^A-Za-z0-9]+", "-", lab.split("|")[0]).strip("-").lower() or "o"
                got, how = es.choose_lookup(outer, inner, val, typed=(verb == "select"),
                                            on_unknown=lambda: self.dump("danh-sach-" + slug))
                if not (got or "").strip() or "vẫn mở" in how:
                    self.shot_into(notes, "chon-" + slug)
                    raise RuntimeError("Ô \"%s\" chưa chọn được \"%s\" (%s; ô đang là \"%s\")" % (lab, val, how, got or ""))
                notes.append("%s = %s (%s)" % (lab.split("|")[0], got.strip()[:40], how))
            elif verb == "close":
                self.close_screen(arg)
                notes.append("Đã tắt " + arg)
            elif verb == "cellbtn":
                col, area = split_col(arg)
                el = es.grid_cell(col, area)
                es.snap = es.handles()
                how = es.cell_button(el, area)
                es.cho_toi(lambda: es.new_windows(es.snap), 3)
                es.lang(1, 0.2)
                if not es.new_windows(es.snap):
                    raise RuntimeError("Bấm nút … của ô \"%s\" (%s) nhưng không mở cửa sổ chọn" % (col, how))
                notes.append("Mở danh sách chọn của " + col.split("|")[0])
            elif verb == "cell":
                spec, area = split_col(arg)
                col, _, val = spec.partition("=")
                col, val = col.strip(), val.strip()
                el = es.grid_cell(col, area)
                before = es.all_handles()
                es.mark(el)
                el.click_input()
                es.lang(0.4, 0.15)
                el.click_input()                        # lần 2: mở trình soạn của ô (DevExpress)
                es.lang(0.4, 0.15)
                pkb.send_keys("{END}" + "{BACKSPACE}" * 40, pause=0.003)
                if val:
                    pkb.send_keys(esc_keys(val), with_spaces=True, pause=TYPE_PAUSE)
                es.lang(0.8, 0.4)
                pops = es.new_popups(before)
                if pops:                                # ô có danh sách (Phái, Mã lớp…): chọn dòng khớp
                    row = es.popup_row(pops, val)
                    if row is not None:
                        row.click_input()
                    else:
                        self.dump("danh-sach-o-" + re.sub(r"[^a-z0-9]+", "-", norm(col)).strip("-"))
                        pkb.send_keys("{ENTER}")
                    es.lang(0.8, 0.2)
                notes.append("%s = %s" % (col.split("|")[0], val))
            elif verb in ("type", "select", "date"):
                lab, _, val = arg.partition("=")
                val = val.strip()
                el, lb = es.field_for(lab.strip())
                if el is not None:
                    ok = es.set_field(el, val)
                    if verb == "select":
                        pkb.send_keys("{ENTER}")
                        time.sleep(0.4)
                    elif not ok:
                        raise RuntimeError("Ô \"%s\" không nhận giá trị \"%s\" (đang là \"%s\")" % (lab.strip(), val, es.field_value(el)))
                else:
                    es.type_at_label(lb, val)
                    if verb == "select":
                        pkb.send_keys("{ENTER}")
                    notes.append("%s: gõ theo vị trí" % lab.strip().split("|")[0])
            elif verb == "save":
                es.snap = es.handles()
                st0 = es.status_msg()
                es.click(es.find_any(arg or "Lưu", types=("Button", "MenuItem", "SplitButton", "Custom", "Text", "ListItem"), timeout=10,
                                     need_enabled=True))
                if es.last_pick:
                    notes.append("⚠ " + es.last_pick)
                es.cho_toi(lambda: es.new_windows(es.snap) or es.status_msg() not in ("", st0), 2.5)     # có hộp thoại / thanh trạng thái báo là đi tiếp
                es.lang(1, 0.3)
                ds = es.new_windows(es.snap)
                for d in ds:
                    txt = es.dialog_text(d).replace("\n", " ")
                    if es.is_error_dialog(d, txt):
                        raise RuntimeError("Lỗi hệ thống khi lưu: " + txt[:200])
                    yes = es.dialog_button(d, ("có", "yes"))
                    if yes is not None and re.search(r"lưu|cập nhật", txt, re.I) and not ERR_PAT.search(txt):
                        if not self.press_yes(d, yes, lambda m: None, notes, shot=None):   # "Bạn có muốn lưu…?"
                            raise RuntimeError("Không bấm được Có của hộp \"%s\"" % txt[:120])
                        time.sleep(2)
                        continue
                    if ERR_PAT.search(txt) and not OK_PAT.search(txt):
                        f = self.shot("%s-thong-bao" % (label or "luu").lower().replace(" ", "-"))
                        raise RuntimeError("Lưu không thành công: " + txt[:250])
                    notes.append("Thông báo: " + txt[:150])
                es.close_dialogs(5)
                st = es.wait_status(st0, 5)
                if st:
                    if ERR_PAT.search(st) and not OK_PAT.search(st):
                        self.shot_into(notes, "%s-trang-thai" % (label or "luu").lower().replace(" ", "-"))
                        raise RuntimeError("Lưu không thành công (thanh trạng thái): " + st[:200])
                    notes.append("Thanh trạng thái: " + st[:150])
            elif verb == "expect":
                es.find_any(arg, types=("Text", "Custom", "DataItem", "Edit", "TitleBar", "Window", "Pane", "Button"), timeout=12)
            elif verb == "expect_dialog":
                pat = re.compile("|".join(re.escape(x) for x in alts_of(arg)) or ".", re.I)
                before = getattr(es, "snap", set())
                end, txt, ds = time.time() + 10, "", []
                while time.time() < end:
                    ds = es.new_windows(before)
                    if ds:
                        es.lang(0.6, 0.2)
                        ds = es.new_windows(before) or ds
                        txt = " / ".join(es.dialog_text(d).replace("\n", " ") for d in ds)
                        break
                    time.sleep(0.15)
                if not ds:
                    raise RuntimeError("Không có thông báo nào (mong đợi: %s)" % arg)
                if EX_PAT.search(txt) or any(es.is_error_dialog(d, "") for d in ds):
                    raise RuntimeError("Lỗi hệ thống: " + txt[:200])
                if not pat.search(txt):
                    raise RuntimeError("Thông báo không như mong đợi (%s): %s" % (arg, txt[:250]))
                notes.append("Thông báo: " + txt[:200])
                self.shot_into(notes, "%s-thong-bao" % (label or "buoc").lower().replace(" ", "-"))
                es.close_dialogs(6)
            elif verb == "find_row":
                arg, col = split_col(arg)
                el = self.locate_row(arg, col)
                es.click(el)
                notes.append("Thấy dòng " + arg)
            elif verb == "delete_row":
                arg, _, btn = arg.partition("=>")
                arg, col = split_col(arg.strip())
                el = self.locate_row(arg, col)
                es.click(el)
                if not btn.strip():
                    # màn hình có cột ô chọn (vd Quyết định vào mới): Edusoft chỉ xóa dòng ĐÃ TICK – chọn dòng thôi chưa đủ
                    box = self.row_checkbox(el)
                    if box is not None:
                        v = self.tick_box(box, el)
                        if v == "Unchecked":
                            raise RuntimeError("Không tick được ô chọn của dòng %s trên lưới (ô vẫn Unchecked) – chưa bấm Xóa" % arg)
                        notes.append("Tick ô chọn dòng %s: %s" % (arg, v or "không đọc được"))
                notes += self.delete_flow(arg, btn.strip())
                self.clear_filter()
            elif verb == "cancel":
                es.snap = es.handles()
                try:
                    es.click(es.find_any(arg or "Hủy|Huỷ|Không lưu|Bỏ qua", types=("Button", "MenuItem", "SplitButton"), timeout=2))
                except Exception:
                    if es.dialogs():                    # Esc chỉ khi đang có cửa sổ con; ở cửa sổ chính Esc đóng màn hình
                        pkb.send_keys("{ESC}")
                time.sleep(1.2)
                for d in es.new_windows(es.snap):
                    no = es.dialog_button(d, ("không", "no", "hủy", "cancel", "đóng"))
                    if no is not None:
                        es.press(no)
                time.sleep(0.8)
            elif verb == "dump":
                self.dump(arg or label or "man-hinh")
            elif verb == "key":
                pkb.send_keys(arg)
                time.sleep(ACTION_DELAY)
            elif verb == "wait":
                DUNG.wait(float(arg or 1))
                xem_dung()                              # chờ chưa đủ thì bước này không được tính là Đạt
            elif verb == "ok":
                for d in es.dialogs():
                    el = es.dialog_button(d, ("ok", "đóng", "close", "đồng ý"))
                    if el is not None:
                        es.press(el)
            elif verb == "unique":
                arg, col = split_col(arg)
                notes.append(self.make_unique(arg.strip().strip("{}"), col))
            elif verb == "pick":
                notes.append(self.pick_row(arg))
            elif verb == "absent":
                arg, col = split_col(arg)
                if self.row_exists(arg, col):
                    # Lưới chưa nạp lại sau Xóa (thanh trạng thái đã báo thành công mà dòng vẫn hiện) → tắt màn hình,
                    # mở lại menu rồi kiểm tra lần nữa (người dùng dạy 03/11).
                    path = getattr(es, "last_menu", "") or self.sc.get("menu") or ""
                    segs = menu_segs(path)
                    if not segs:
                        raise RuntimeError("Vẫn còn \"%s\" trong danh sách" % arg)
                    self.close_screen(segs[-1])
                    es.open_menu(path)
                    notes.append("Tắt và mở lại " + segs[-1])
                    if self.row_exists(arg, col):
                        raise RuntimeError("Vẫn còn \"%s\" trong danh sách (đã tắt, mở lại màn hình)" % arg)
                notes.append("Không còn " + arg)
            elif verb in ("row", "row_check", "row_base"):
                notes += self.row_verb(verb, arg)
            elif verb == "tay":
                res = self.ask_manual("%s · %s" % (self.sc.get("code", ""), label or "bước"), self.expand(arg))
                if res == "bad":
                    raise RuntimeError("Người test báo lỗi khi làm tay: " + arg[:160])
                notes.append(("Bỏ qua thao tác tay: " if res == "skip" else "Người test đã làm: ") + arg[:120])
                if res == "skip":
                    break
            elif verb == "slide":                       # video hướng dẫn: cảnh tĩnh "Tiêu đề | nội dung" (giữ tới bước sau)
                t, _, b = arg.partition("|")
                if CAP.slide(t.strip(), b.strip(), VID.area if VID and VID.area else monitor_of(None)):
                    notes.append("Slide: " + t.strip())
            elif verb == "point":                       # video hướng dẫn: chỉ vào phần tử (đưa chuột + viền đỏ), không thao tác
                for nm in [x.strip() for x in re.split(r"[,;]", arg) if x.strip()][:4]:
                    try:
                        es.mark(es.find_any(nm, timeout=4))
                        time.sleep(0.8)
                    except Exception:
                        notes.append("(không thấy \"%s\" để chỉ vào)" % nm[:60])
            elif verb in ("rec_pause", "rec_resume"):   # tạm dừng / quay tiếp video (vd lúc gõ mật khẩu đăng nhập web)
                if VID:
                    (VID.pause if verb == "rec_pause" else VID.resume)()
                    notes.append("Tạm dừng quay" if verb == "rec_pause" else "Quay tiếp")
            elif verb == "shot":
                self.shot_into(notes, arg or (label or "anh").lower().replace(" ", "-"))
            elif verb == "note":
                notes.append(arg)
            else:
                raise ValueError("Lệnh không hiểu: " + a)
        if es.map_notes:
            notes += ["Ô " + x for x in es.map_notes]
            es.map_notes = []
        return notes

    SAFE_NAMES = ["Mot", "Hai", "Ba", "Bon", "Nam", "Sau", "Bay", "Tam", "Chin", "Muoi"]   # không dính tổ hợp Telex

    def row_exists(self, value, col=""):
        """Có dòng mang giá trị này trong lưới đang mở không – gõ vào ô tìm kiếm của cột rồi xoá ô tìm cho lưới hiện
        lại đủ dòng. Bắt buộc ghi cột: chỉ nhìn các dòng đang hiện thì không kết luận được là "chưa có".
        KHÔNG dùng phím Esc – Esc đóng màn hình chức năng, ở cửa sổ chính thì hỏi "Thoát khỏi chương trình?"."""
        if not col:
            raise RuntimeError("Lệnh kiểm tra \"%s\" thiếu cột – ghi thêm \"@ Tên cột\" để tìm bằng ô tìm kiếm của cột" % value)
        try:
            self.locate_row(value, col)
            found = True
        except LookupError:                             # không thấy CỘT thì là RuntimeError – không kết luận được
            found = False
        self.clear_filter()
        return found

    def make_unique(self, var, col=""):
        """Giá trị test {var} chưa có trong lưới đang mở; có rồi thì tự chọn giá trị khác (tối đa 8 lần)."""
        import random
        if var not in self.vars:
            raise RuntimeError("Kịch bản chưa khai báo biến %s" % var)
        first = cur = str(self.vars[var])
        tried = [cur]
        for _ in range(8):
            if not self.row_exists(cur, col):
                if cur != first:
                    self.say("%s = %s đã có sẵn → dùng %s" % (var, first, cur))
                    return "%s đã có, đổi thành %s" % (first, cur)
                return "%s = %s chưa có" % (var, cur)
            m = re.match(r"^(.*?)(\d+)$", cur)
            if m:                                   # mã: đổi các số cuối, giữ độ dài
                n = len(m.group(2))
                cur = m.group(1) + str(random.randint(10 ** (n - 1) if n > 1 else 0, 10 ** n - 1))
            else:                                   # tên: lấy tên test khác chưa thử
                left = [x for x in self.SAFE_NAMES if x not in tried]
                cur = random.choice(left) if left else first + random.choice("BCDGHK")
            tried.append(cur)
            self.vars[var] = cur
        raise RuntimeError("Không tìm được giá trị %s chưa có sẵn (đã thử %s)" % (var, ", ".join(tried)))

    def close_screen(self, name):
        """Tắt màn hình bằng nút X trên tab; hỏi lưu thay đổi → Không (bước đã lưu/không cần lưu)."""
        es = self.es
        es.snap = es.handles()
        es.close_screen(name)
        es.lang(1.2, 0.4)
        for d in es.new_windows(es.snap):
            no = es.dialog_button(d, ("không", "no"))
            if no is not None:
                es.press(no)
                es.lang(0.8)

    def win_rows(self, root):
        """Các dòng dữ liệu của lưới trong một cửa sổ: {số dòng: [(tên cột, giá trị, phần tử)]} – lấy cả ô check
        ("#" = Checked/Unchecked); bỏ dòng lọc và dòng nhóm (số âm)."""
        rows = {}
        nodes = uia_scan(root)
        if nodes is not None:
            for nd in nodes:
                m = re.match(r"^(.*?)\s+row\s*(-?\d+)$", norm(nd.name)) if nd.ct == "DataItem" else None
                if m and int(m.group(2)) >= 0 and not re.search(r"filter|lọc", m.group(1), re.I):
                    rows.setdefault(int(m.group(2)), []).append((m.group(1).strip(), nd.val.strip(), nd.wrap()))
            return rows
        try:
            cells = root.descendants(control_type="DataItem")
        except Exception:
            cells = []
        for c in cells:
            try:
                m = re.match(r"^(.*?)\s+row\s*(-?\d+)$", norm(c.element_info.name or c.window_text() or ""))
                if not m or int(m.group(2)) < 0 or re.search(r"filter|lọc", m.group(1), re.I):
                    continue
                v = ""
                try:
                    v = c.iface_value.CurrentValue or ""
                except Exception:
                    pass
                rows.setdefault(int(m.group(2)), []).append((m.group(1).strip(), nfc(str(v or "")).strip(), c))
            except Exception:
                continue
        return rows

    def delete_flow(self, code, btn=""):
        """Bấm Xóa rồi đi hết các bước xác nhận của Edusoft (lượt QLSV-001 03/11 01:22):
          1. form "Danh sách đang chọn để xóa, vui lòng kiểm tra và chọn xác thực lại" (lưới có ô check, nút Thực hiện):
             MỌI dòng trong lưới phải mang mã `code` (không thì Đóng, không xóa) → tick ô check các dòng đó → Thực hiện;
          2. hộp "Xác nhận xóa dữ liệu đang chọn?" Có/Không → Có khi hộp nêu đúng mã HOẶC đã kiểm ở bước 1;
          3. CHỜ Edusoft xử lý như người test: không bấm Đóng form khi đang xóa; xong khi thanh trạng thái báo
             "Xóa … thành công" (tối đa 40 giây). Thông báo kết quả → OK.
        Mọi việc ghi vào nhật ký có mốc thời gian (`trace`) – báo lỗi kèm nhật ký để biết Edusoft dừng ở đâu.
        `btn` = "Nút @ Vùng" (vd "Xóa sinh viên @ Danh sách sinh viên"): gỡ dòng khỏi lưới con của bản ghi đang sửa – vẫn chỉ
        bấm Có khi hộp/forms nêu đúng mã, nhưng không chờ thanh trạng thái (dữ liệu ghi khi bấm Lưu sau đó)."""
        es = self.es
        es.snap = es.handles()
        st0 = es.status_msg()
        t0 = time.time()
        trace = []

        def log(msg):
            trace.append("+%.1fs %s" % (time.time() - t0, msg))

        soft = bool(btn)
        if soft:
            name, area = split_col(btn)
            es.click(es.find_in_area(name, area, timeout=10) if area else es.find_any(name, timeout=10))
        else:
            es.click(es.find_any("Xóa|Xoá", types=("Button", "MenuItem", "SplitButton", "Custom", "Text", "ListItem"), timeout=10))
        log("bấm " + (btn or "Xóa") + " (thanh trạng thái trước: %s)" % (st0 or "trống"))
        time.sleep(1.5)
        notes, seen, forms = [], set(), []
        verified = confirmed = False
        t_conf = None
        key = norm(code)

        def alive(w):
            try:
                return bool(w.is_visible())
            except Exception:
                return False

        def close_forms():
            for f in forms:
                if not alive(f):
                    continue
                try:
                    b = es.dialog_button(f, ("đóng", "close", "hủy", "huỷ", "cancel"))
                    if b is not None:
                        log("bấm Đóng form xác nhận")
                        es.press(b)
                except Exception:
                    pass

        def refuse(msg):
            close_forms()
            raise RuntimeError(msg + "\nNhật ký xóa: " + " | ".join(trace))

        idle, st = 0, ""
        end = time.time() + 70
        while time.time() < end:
            ds = [d for d in es.new_windows(es.snap) if d.handle not in seen]
            if not ds:
                idle += 1
                if confirmed and not soft:
                    st = es.status_msg()
                    if st and st != st0:
                        log("thanh trạng thái: " + st)
                        break
                    if time.time() - t_conf > 40:
                        log("hết 40 giây chờ, thanh trạng thái vẫn: %s; form còn mở: %s" % (st or "trống", any(alive(f) for f in forms)))
                        break
                    if forms and not any(alive(f) for f in forms) and not getattr(self, "_form_gone", False):
                        self._form_gone = True
                        log("form xác nhận tự đóng")
                elif idle >= 8:
                    break
                time.sleep(0.5)
                continue
            idle = 0
            d = ds[-1]
            seen.add(d.handle)
            try:
                has_btn = any(b.is_visible() for b in d.descendants(control_type="Button"))
            except Exception:
                has_btn = False
            if not has_btn:                               # progressPanel "đang xử lý" – chờ nó tự tắt, không bấm gì
                log("cửa sổ đang xử lý (không có nút): " + (es.dialog_text(d).split("\n")[0][:60] or "?"))
                time.sleep(0.5)
                continue
            if es.is_form(d):
                forms.append(d)
                rows = self.win_rows(d)
                data = {k: r for k, r in rows.items() if any(v and n != "#" and v not in ("Checked", "Unchecked") for n, v, _ in r)}
                hit = {k: r for k, r in data.items() if any(key and key in norm(v) for _, v, _ in r)}
                log("form xác nhận: %d dòng, %d dòng mang mã" % (len(data), len(hit)))
                if not hit or len(hit) != len(data):
                    others = [" · ".join(v for _, v, _ in r if v and v not in ("Checked", "Unchecked")) for k, r in data.items() if k not in hit]
                    refuse("Danh sách xác nhận xóa không chỉ có %s (%s) nên KHÔNG xóa – hãy xóa tay" % (code, "; ".join(others)[:200] or "không đọc được dòng"))
                ticks = []
                for k, r in hit.items():
                    box = next((c for n, v, c in r if v in ("Unchecked", "Checked") or n == "#"), None)
                    if box is None:
                        continue
                    other = next((c for n, v, c in r if c is not box), None)
                    ticks.append(self.tick_box(box, other))
                log("tick ô chọn: " + (", ".join(t or "không đọc được" for t in ticks) or "không thấy ô chọn"))
                if any(t == "Unchecked" for t in ticks):
                    self.shot_into(notes, "xoa-chua-tick")
                    refuse("Không tick được ô chọn của dòng %s trong danh sách xác nhận xóa (ô vẫn Unchecked) – chưa xóa" % code)
                self.shot_into(notes, "xoa-da-tick")
                btn = es.dialog_button(d, ("thực hiện", "xóa", "xoá", "đồng ý", "ok", "chọn"))
                if btn is None:
                    refuse("Form xác nhận xóa không có nút Thực hiện")
                verified = True
                es.click(btn)                             # bấm chuột như người test (nút thanh công cụ DevExpress)
                log("bấm " + (btn.window_text() or "Thực hiện"))
                time.sleep(1.5)
                continue
            txt = es.dialog_text(d)
            head = (txt.split("\n") or [""])[0]
            if es.is_error_dialog(d, txt):
                log("LỖI: " + head[:120])
                self.shot_into(notes, "xoa-loi")
                ok = es.dialog_button(d, ("đóng", "ok", "close"))
                if ok is not None:
                    es.press(ok)
                refuse("Xóa bị lỗi: " + txt[:300])
            no = es.dialog_button(d, ("không", "no", "hủy", "huỷ", "cancel"))
            yes = es.dialog_button(d, ("có", "yes", "đồng ý", "ok", "xóa", "xoá"))
            if no is not None:                            # câu hỏi xác nhận
                if yes is not None and (key in norm(txt) or (verified and re.search(r"xóa|xoá|delete", norm(txt), re.I))):
                    log("hỏi \"%s\"" % head[:80])
                    if not self.press_yes(d, yes, log, notes):
                        refuse("Không bấm được nút Có của hộp \"%s\" (hộp vẫn mở) – chưa xóa" % head[:80])
                    if not confirmed:
                        confirmed, t_conf = True, time.time()
                    continue
                log("hỏi lạ \"%s\" → Không" % head[:80])
                es.press(no)
                refuse("Hộp thoại xác nhận xóa không nêu mã %s nên KHÔNG xóa – hãy xóa tay. Nội dung: %s" % (code, head[:200]))
            log("thông báo: " + (head[:120] or "?"))
            if txt:
                notes.append(head[:120])
            if OK_PAT.search(txt) and re.search(r"xóa|xoá", txt, re.I):
                st = st or head
            ok = es.dialog_button(d, ("ok", "đóng", "close", "đồng ý")) or yes
            if ok is not None:
                es.press(ok)
            else:
                pkb.send_keys("{ENTER}")
            time.sleep(0.8)
        self._form_gone = False
        if soft:                                          # gỡ khỏi lưới con: có hỏi thì đã kiểm mã ở trên; ghi khi Lưu
            close_forms()
            es.close_dialogs(6)
            st = es.status_msg()
            if st and st != st0:
                notes.append("Thanh trạng thái: " + st[:150])
            notes.append("Đã gỡ %s bằng %s (%s)" % (code, btn, "; ".join(trace[-3:])))
            return notes
        if not confirmed:
            refuse("Bấm Xóa nhưng không thấy hộp thoại xác nhận xóa %s" % code)
        if st and ERR_PAT.search(st) and not OK_PAT.search(st):
            refuse("Xóa không thành công (thanh trạng thái): " + st[:200])
        if not (st and re.search(r"xóa|xoá", st, re.I) and OK_PAT.search(st)):
            # Lượt 01:35 / 01:50 / 02:09: Edusoft không xóa (thanh trạng thái không đổi, dòng còn) – có ảnh + nhật ký để xác định
            self.shot_into(notes, "xoa-khong-bao")
            refuse("Đã bấm Xóa → Thực hiện → Có nhưng Edusoft KHÔNG báo \"Xóa dữ liệu thành công\" (thanh trạng thái: %s) – "
                   "dữ liệu %s có thể chưa bị xóa" % (st or es.status_msg() or "không đổi", code))
        close_forms()                                     # đã xóa xong mà form còn mở → đóng
        es.close_dialogs(6)
        notes.append("Thanh trạng thái: " + st[:150])
        notes.append("Đã xóa " + code + " (" + "; ".join(trace[-3:]) + ")")
        return notes

    def press_yes(self, d, yes, log, notes, shot="xoa-hoi-xac-nhan"):
        """Bấm CHẮC CHẮN nút Có của hộp hỏi Có/Không. Hộp "Xác nhận xóa dữ liệu đang chọn?" để con trỏ sẵn ở **Không**:
        nếu chỉ gửi phím Space/Enter mà con trỏ chưa sang Có thì bấm nhầm Không (lượt 03/11: ảnh thấy Có sáng do chuột,
        Không có viền con trỏ – Edusoft không xóa). Cách làm: đưa hộp lên trước → bấm CHUỘT vào Có → chờ hộp đóng;
        chưa đóng thì chỉ gửi Space khi ĐÃ KIỂM con trỏ nằm ở Có, không kiểm được thì Invoke nút Có. Ghi nhật ký."""
        es = self.es

        def alive():
            try:
                return bool(d.is_visible())
            except Exception:
                return False

        def focused():
            try:
                for b in d.descendants(control_type="Button"):
                    try:
                        if b.has_keyboard_focus():
                            return b.window_text() or "?"
                    except Exception:
                        continue
            except Exception:
                pass
            return "không rõ"

        def gone(sec):
            for _ in range(int(sec / 0.3)):
                time.sleep(0.3)
                if not alive():
                    return True
            return False

        try:
            d.set_focus()                                 # hộp hỏi lên trước, nhận chuột/phím
        except Exception:
            pass
        log("nút đang chọn sẵn: " + focused())
        if shot:
            self.shot_into(notes, shot)
        es.mark(yes)
        yes.click_input()
        if gone(3):
            log("bấm chuột vào Có → hộp hỏi đóng")
            return True
        log("bấm chuột vào Có nhưng hộp hỏi chưa đóng (nút đang chọn: %s)" % focused())
        try:
            yes.set_focus()
        except Exception:
            pass
        time.sleep(0.2)
        try:
            on_yes = bool(yes.has_keyboard_focus())
        except Exception:
            on_yes = False
        if on_yes:
            pkb.send_keys("{SPACE}")
            log("con trỏ đã ở Có → Space")
        else:
            try:
                yes.iface_invoke.Invoke()
                log("con trỏ không ở Có → Invoke nút Có")
            except Exception as e:
                log("Invoke nút Có lỗi: %s" % e)
        if gone(4):
            log("hộp hỏi đóng")
            return True
        return False

    def row_checkbox(self, el):
        """Ô chọn (cột check đầu dòng, giá trị Checked/Unchecked) cùng dòng với ô `el` trên lưới đang mở; không có → None."""
        try:
            r0 = el.rectangle()
            cy, left = (r0.top + r0.bottom) // 2, r0.left
            m = re.search(r"\brow\s*(-?\d+)$", norm(el.element_info.name or ""))
        except Exception:
            return None
        best = None
        for root in self.es.roots():
            nodes = uia_scan(root)
            if not nodes:
                continue
            for nd in nodes:
                if not nd.visible or nd.ct not in ("DataItem", "CheckBox"):
                    continue
                l, t, r, b = nd.rect
                if not (t <= cy <= b) or l >= left:
                    continue                              # phải cùng hàng và nằm bên trái ô vừa tìm
                nm = norm(nd.name or "")
                if re.search(r"filter|lọc", nm, re.I) or (m and nd.ct == "DataItem" and not re.search(r"\brow\s*%s$" % m.group(1), nm)):
                    continue
                if (nd.val or "") in ("Checked", "Unchecked") or nd.ct == "CheckBox" or re.match(r"^(#|chọn|check)", nm, re.I):
                    if best is None or l < best.rect[0]:
                        best = nd
            if best is not None:
                break
        try:
            return best.wrap() if best is not None else None
        except Exception:
            return None

    def tick_box(self, box, other=None):
        """Tick ô chọn (cột "#") của một dòng lưới DevExpress, CHẮC CHẮN ô thành Checked:
        bấm 1 lần → bấm sang ô khác cùng dòng (đẩy giá trị từ ô đang sửa vào lưới) → đọc lại; còn Unchecked thì bấm lần 2.
        Không bấm 2 lần liền nhau (lượt 01:35/01:50 bấm 2 lần → tick rồi bỏ tick, Thực hiện xóa không được dòng nào).
        Trả giá trị cuối ("Checked"/"Unchecked"/"" nếu không đọc được)."""
        es = self.es

        def read():
            v = es.field_value(box) or ""
            return v if v in ("Checked", "Unchecked") else ""

        if read() == "Checked":
            return "Checked"
        v = ""
        for _ in range(2):
            es.click(box)
            for _ in range(4):
                time.sleep(0.4)
                v = read()
                if v == "Checked":
                    return v
            if other is not None:
                try:
                    es.click(other)                       # rời ô check → giá trị được ghi vào lưới
                except Exception:
                    pass
                time.sleep(0.6)
                v = read()
                if v == "Checked":
                    return v
            if v != "Unchecked":
                return v                                  # không đọc được giá trị – không bấm thêm (tránh bỏ tick)
        return v

    def grid_rows(self):
        """Các dòng đang hiện trong lưới của màn hình: mỗi dòng là danh sách (tên cột, giá trị). Ô lưới DevExpress là
        DataItem tên "<cột> row N", giá trị ở Value; gom các ô cùng hàng theo toạ độ."""
        out = []
        for root in self.es.roots():
            nodes = uia_scan(root)
            if nodes is not None:
                grids = [nd.rect for nd in nodes if nd.ct in ("Table", "DataGrid") and nd.visible]
                byrow = {}
                for nd in nodes:
                    if nd.ct != "DataItem" or not nd.visible or not any(nd.inside(g) for g in grids):
                        continue
                    v = (nd.val or "").strip()
                    name = re.sub(r"\s+row\s*\d+$", "", nd.name, flags=re.I).strip()
                    if not v or re.search(r"filter|lọc", name, re.I):
                        continue
                    byrow.setdefault(nd.rect[1] // 6, []).append((nd.rect[0], name, v))
                for k in sorted(byrow):
                    out.append([(n, v) for _, n, v in sorted(byrow[k])])
                if out:
                    return out
                continue
            cells = []
            for g in ("Table", "DataGrid"):
                try:
                    for grid in root.descendants(control_type=g):
                        cells += grid.descendants(control_type="DataItem")
                except Exception:
                    continue
            byrow = {}
            for c in cells:
                try:
                    if not c.is_visible():
                        continue
                    v = ""
                    try:
                        v = c.iface_value.CurrentValue or ""
                    except Exception:
                        pass
                    v = str(v or c.window_text() or "").strip()
                    name = re.sub(r"\s+row\s*\d+$", "", str(c.element_info.name or ""), flags=re.I).strip()
                    if not v or re.search(r"filter|lọc", name, re.I):
                        continue
                    r = c.rectangle()
                    byrow.setdefault((r.top // 6), []).append((r.left, name, v))
                except Exception:
                    continue
            for k in sorted(byrow):
                out.append([(n, v) for _, n, v in sorted(byrow[k])])
            if out:
                return out                              # hộp thoại/form con có lưới thì lấy lưới đó trước
        return out

    def pick_row(self, arg):
        """pick: BIẾN = lọc|lọc @ cột – chọn ngẫu nhiên một dòng phù hợp trong lưới đang mở và ghi nhớ."""
        import random
        import unicodedata

        def fold(x):
            x = unicodedata.normalize("NFD", str(x or "").lower().replace("đ", "d"))
            return re.sub(r"\s+", " ", "".join(c for c in x if unicodedata.category(c) != "Mn")).strip()

        var, _, rest = arg.partition("=")
        var = var.strip().strip("{}")
        flt, _, col = rest.partition("@")
        alts = [fold(x) for x in flt.split("|") if x.strip()]
        rows = self.es.cho_toi(self.grid_rows, 5, 0.3) or []       # lưới có thể còn đang nạp
        hits = [r for r in rows if not alts or any(a in fold(" ".join(v for _, v in r)) for a in alts)]
        if not hits:
            raise RuntimeError("Không có dòng nào khớp \"%s\" trong danh sách (%d dòng đang hiện)" % (flt.strip(), len(rows)))
        row = random.choice(hits)
        val = row[0][1]
        if col.strip():
            cols = [fold(x) for x in col.split("|") if x.strip()]
            found = [v for c in cols for name, v in row if fold(name) == c]
            found += [v for c in cols for name, v in row if c in fold(name)]
            if found:
                val = found[0]
        self.vars[var] = val
        self.vars[var + "_DONG"] = " · ".join(v for _, v in row)
        self.say("Chọn ngẫu nhiên %s = %s (trong %d dòng phù hợp)" % (var, val, len(hits)))
        return "%s = %s (%s)" % (var, val, self.vars[var + "_DONG"][:120])

    def column_header(self, col, reveal=True):
        """Tiêu đề cột `col` (nhiều tên cách nhau |) của lưới trên màn hình đang mở; nhiều lưới thì lấy lưới trên cùng.
        Cột đang khuất (lưới nhiều cột, vd "Mã SV" nằm cuối bên phải) → tự cuộn ngang lưới tới khi thấy tiêu đề."""
        hdr = self._column_header_now(col)
        if hdr is None and reveal:
            hdr = self.reveal_column(col)
        return hdr

    def _grid_hscroll(self):
        """(khung lưới có tiêu đề cột, Node lưới, Node thanh cuộn ngang, các nút cuộn của thanh) – lưới trên cùng đang hiện."""
        for root in self.es.roots():
            nodes = uia_scan(root)
            if not nodes:
                continue
            trees = [nd.rect for nd in nodes if nd.ct == "Tree" and nd.aid.lower().startswith("treechucnang")]
            grids = [nd for nd in nodes if nd.ct in ("Table", "DataGrid") and nd.visible and not any(nd.inside(t) for t in trees)]
            heads = [nd for nd in nodes if nd.ct in ("HeaderItem", "Header") and nd.visible]
            grids = [g for g in grids if any(h.inside(g.rect) for h in heads)] or grids
            if not grids:
                continue
            g = min(grids, key=lambda n: n.rect[1])
            gl, gt, gr, gb = g.rect
            box = (gl - 4, gt, gr + 4, gb + 40)            # thanh cuộn ngang nằm sát đáy lưới (có khi ngay dưới khung)
            bars = [nd for nd in nodes if nd.ct == "ScrollBar" and nd.visible and (nd.rect[2] - nd.rect[0]) > 3 * (nd.rect[3] - nd.rect[1])
                    and nd.inside(box)]
            sb = max(bars, key=lambda n: n.rect[2] - n.rect[0]) if bars else None
            btn = {}
            if sb is not None:
                for nd in nodes:
                    if nd.ct == "Button" and nd.inside(sb.rect):
                        k = self._fold(nd.name)
                        if "page right" in k or "trang phai" in k:
                            btn["pr"] = nd
                        elif "page left" in k or "trang trai" in k:
                            btn["pl"] = nd
                        elif "line right" in k or "column right" in k or "sang phai" in k:
                            btn["lr"] = nd
                        elif "line left" in k or "column left" in k or "sang trai" in k:
                            btn["ll"] = nd
            return g.rect, g, sb, btn
        return None

    def _head_sig(self, grect):
        out = []
        for root in self.es.roots():
            for nd in uia_scan(root) or []:
                if nd.ct in ("HeaderItem", "Header") and nd.visible and nd.inside(grect):
                    out.append((nd.name, nd.rect[0]))
        return tuple(out)

    def reveal_column(self, col):
        """Cuộn ngang lưới tìm cột khuất: (1) ScrollPattern của lưới, (2) nút / rãnh của thanh cuộn ngang – sang phải từng
        trang tới cuối rồi sang trái, (3) lăn chuột trên thanh cuộn ngang. Không gõ phím vào lưới (tránh sửa dữ liệu)."""
        from pywinauto import mouse
        info = self._grid_hscroll()
        if not info:
            return None
        grect, gn, sb, btn = info
        print("   (cột \"%s\" đang khuất – cuộn ngang lưới để tìm)" % col)
        found = lambda: self._column_header_now(col)
        try:                                             # 1) UIA ScrollPattern
            sp = gn.wrap().iface_scroll
            if sp.CurrentHorizontallyScrollable:
                for pct in [0.0] + [float(x) for x in range(10, 101, 10)]:
                    sp.SetScrollPercent(pct, -1.0)        # -1 = UIA_ScrollPatternNoScroll (giữ dọc)
                    time.sleep(0.35)
                    h = found()
                    if h is not None:
                        return h
        except Exception:
            pass
        if sb is not None:                               # 2) thanh cuộn ngang
            l, t, r, b = sb.rect
            y, hh = (t + b) // 2, max(8, b - t)
            for side in ("r", "l"):
                last = None
                for _ in range(40):
                    bn = btn.get("p" + side) or btn.get("l" + side)
                    try:
                        if bn is not None:
                            bn.wrap().invoke()
                        else:
                            mouse.click(coords=((r - hh - 4) if side == "r" else (l + hh + 4), y))   # rãnh cạnh nút mũi tên
                    except Exception:
                        try:
                            mouse.click(coords=((r - hh - 4) if side == "r" else (l + hh + 4), y))
                        except Exception:
                            break
                    time.sleep(0.3)
                    h = found()
                    if h is not None:
                        return h
                    sig = self._head_sig(grect)
                    if sig == last:
                        break                            # hết đường cuộn về phía này
                    last = sig
            cx = (l + r) // 2                            # 3) lăn chuột trên thanh cuộn ngang
            for d in (-3, 3):
                last = None
                for _ in range(40):
                    try:
                        mouse.scroll(coords=(cx, y), wheel_dist=d)
                    except Exception:
                        break
                    time.sleep(0.3)
                    h = found()
                    if h is not None:
                        return h
                    sig = self._head_sig(grect)
                    if sig == last:
                        break
                    last = sig
        return None

    def _column_header_now(self, col):
        wants = [norm_label(x) for x in alts_of(col)]
        for root in self.es.roots():
            nodes = uia_scan(root)
            if nodes is not None:
                grids = [nd.rect for nd in nodes if nd.ct in ("Table", "DataGrid") and nd.visible]
                trees = [nd.rect for nd in nodes if nd.ct == "Tree" and nd.aid.lower().startswith("treechucnang")]
                best = None
                for t in ("HeaderItem", "Header", "Custom", "Text"):
                    for nd in nodes:
                        if nd.ct != t or not nd.visible or norm_label(nd.name) not in wants:
                            continue
                        if any(nd.inside(g) for g in trees):
                            continue                    # cây "Danh mục chức năng" bên trái
                        if t not in ("HeaderItem", "Header") and not any(nd.inside(g) for g in grids):
                            continue
                        if best is None or nd.rect[1] < best.rect[1]:
                            best = nd
                    if best is not None:
                        self._hdr_grid = next((g for g in grids if best.inside(g)), None)
                        return best.wrap()
                continue
            grids, trees = [], []
            for g in ("Table", "DataGrid"):
                try:
                    grids += [x.rectangle() for x in root.descendants(control_type=g) if x.is_visible()]
                except Exception:
                    continue
            try:
                trees = [x.rectangle() for x in root.descendants(control_type="Tree")
                         if str(x.element_info.automation_id or "").lower().startswith("treechucnang")]
            except Exception:
                pass
            best = None
            for t in ("HeaderItem", "Header", "Custom", "Text"):
                try:
                    els = root.descendants(control_type=t)
                except Exception:
                    continue
                for el in els:
                    try:
                        if norm_label(el.window_text()) not in wants or not el.is_visible():
                            continue
                        r = el.rectangle()
                        cx, cy = (r.left + r.right) / 2, (r.top + r.bottom) / 2
                        inside = lambda rs: any(g.left <= cx <= g.right and g.top <= cy <= g.bottom for g in rs)
                        if inside(trees):
                            continue                    # cây "Danh mục chức năng" bên trái
                        if t not in ("HeaderItem", "Header") and not inside(grids):
                            continue                    # chữ trùng tên cột nhưng không nằm trong lưới
                        if best is None or r.top < best.rectangle().top:
                            best = el
                    except Exception:
                        continue
                if best is not None:
                    return best
        return None

    def filter_grid(self, hdr, value):
        """Ô tìm kiếm của lưới Edusoft = dòng lọc (icon phễu) ngay dưới tiêu đề cột: bấm vào ô của cột, gõ giá trị, Enter."""
        from pywinauto import mouse
        if self._filter is not None:
            try:
                same = self._filter[0] == hdr
            except Exception:
                same = False
            if not same:
                self.clear_filter()                     # bỏ lọc cột khác trước, tránh lọc chồng
        r = hdr.rectangle()
        x = int((r.left + r.right) / 2)
        y = int(r.bottom + max(9, r.height() / 2))
        self.es.mark(hdr)
        mouse.click(coords=(x, y))                      # bấm dưới tiêu đề – không bấm vào tiêu đề (sẽ sắp xếp cột)
        self.es.lang(0.5, 0.15)
        pkb.send_keys("{END}" + "{BACKSPACE}" * 40, pause=0.003)
        if value:
            pkb.send_keys(esc_keys(value), with_spaces=True, pause=TYPE_PAUSE)
        self.es.lang(0.4)
        pkb.send_keys("{ENTER}")
        self.es.lang(0.9, 0.3)                          # locate_row tự chờ tiếp tới khi lưới lọc xong
        self._filter = (hdr, x, y, r.top)
        return y

    def clear_filter(self):
        """Xoá chữ trong ô tìm kiếm đã gõ (chỉ khi cột đó vẫn đang hiện đúng chỗ cũ)."""
        f, self._filter = self._filter, None
        if f is None:
            return
        hdr, x, y, top = f
        try:
            if not hdr.is_visible() or hdr.rectangle().top != top:
                return
            from pywinauto import mouse
            mouse.click(coords=(x, y))
            self.es.lang(0.4, 0.15)
            pkb.send_keys("{END}" + "{BACKSPACE}" * 40 + "{ENTER}", pause=0.003)
            self.es.lang(0.7, 0.3)
        except Exception:
            pass

    def grid_empty(self, y):
        """Lưới vừa lọc (dòng lọc ở toạ độ y) không còn dòng dữ liệu nào (DataItem "<cột> row N" dưới dòng lọc)."""
        g = getattr(self, "_hdr_grid", None)
        for root in self.es.roots():
            nodes = uia_scan(root)
            if nodes is None:
                return False
            for nd in nodes:
                if nd.ct == "DataItem" and nd.visible and nd.rect[1] > y + 3 and re.search(r"\srow\s*\d+$", nd.name, re.I) \
                        and (g is None or nd.inside(g)):
                    return False
        return True

    def locate_row(self, value, col=""):
        """Dòng trong lưới có ô đúng bằng `value`. Có cột: gõ giá trị vào ô tìm kiếm (dòng lọc) của cột rồi tìm
        trong các dòng còn lại. Không ghi cột: chỉ tìm trong các dòng đang hiện."""
        es = self.es
        if col:
            hdr = self.column_header(col)
            if hdr is None:
                raise RuntimeError("Không thấy cột \"%s\" (ô tìm kiếm) trong danh sách đang mở – đã cuộn ngang cả lưới" % col)
            y = self.filter_grid(hdr, value)
            t0 = time.time()
            end = t0 + 6
            while True:
                el = es.element_with_text(value, below=y + 3)
                if el is not None:
                    return el
                if time.time() - t0 > 1.2 and self.grid_empty(y):
                    # lưới đã lọc xong mà không còn dòng nào → chắc chắn "chưa có", khỏi chờ đủ 6 giây
                    raise LookupError("Không thấy dòng \"%s\" (cột %s) trong danh sách" % (value, col))
                if time.time() > end:
                    if self.sc.get("code") == "KIEM-AN" and not self.grid_empty(y):      # bài kiểm tra chạy ẩn: gõ mã không có mà lưới vẫn đủ dòng = chữ chưa vào ô lọc
                        raise RuntimeError("Gõ vào ô lọc cột %s không có tác dụng khi chạy ẩn" % col)
                    raise LookupError("Không thấy dòng \"%s\" (cột %s) trong danh sách" % (value, col))
                time.sleep(0.15)
        el = es.element_with_text(value)              # không ghi cột: chỉ tìm trong các dòng đang hiện
        if el is None:
            raise LookupError("Không thấy dòng \"%s\" trong các dòng đang hiện (ghi \"@ Tên cột\" để tìm bằng ô tìm kiếm)" % value)
        return el

    @staticmethod
    def _fold(x):
        import unicodedata
        x = unicodedata.normalize("NFD", str(x or "").lower().replace("đ", "d"))
        return re.sub(r"\s+", " ", "".join(c for c in x if unicodedata.category(c) != "Mn")).strip()

    def row_cells(self, value, col, wants=None):
        """Tìm dòng có mã `value` (ô tìm kiếm của cột `col`) → {tên cột: giá trị} các ô cùng dòng, cùng tên mọi cột lưới có.
        DevExpress chỉ đưa ra UIA ô của cột ĐANG HIỆN (cột khuất trái / phải có tiêu đề nhưng không có ô) → cột cần đọc
        (`wants`) chưa có thì cuộn ngang tới cột đó rồi đọc lại đúng dòng (số dòng N không đổi khi cuộn ngang).
        Bấm chọn dòng để khung chi tiết bên phải (AQDetailRight) hiện đúng hồ sơ; ô của khung đọc thêm thành "#<AutomationId>"
        (vd #IDNCVB = Nơi cấp VB, #IDNCVBTSN = Nơi cấp VB trước SN)."""
        el = self.locate_row(value, col)
        nm = str(el.element_info.name or "")
        m = re.search(r"\s+row\s*(\d+)$", nm, re.I)
        try:
            r = el.rectangle()
            y = (r.top + r.bottom) // 2
        except Exception:
            y = None
        try:
            el.click_input()                            # chọn dòng → khung chi tiết bên phải nạp hồ sơ này
            self.es.lang(0.6, 0.3)
        except Exception:
            pass
        cells, names = self._row_read(m, y)
        F = self._fold
        for c in (wants or []):
            alts = [a.strip() for a in c.split("|") if a.strip() and not a.strip().startswith("#")]
            if not alts or any(F(k) == F(a) for k in cells for a in alts):
                continue
            if not any(F(k) == F(a) for k in names for a in alts):
                continue                                # lưới không có cột này
            if self.reveal_column("|".join(alts)) is not None:
                c2, n2 = self._row_read(m, None)
                for k, v in c2.items():
                    cells.setdefault(k, v)
                names |= n2
        return cells, names

    def _row_read(self, m, y):
        cells, names = {}, set()
        for root in self.es.roots():
            nodes = uia_scan(root) or []
            for nd in nodes:
                if nd.ct != "DataItem":
                    continue
                mm = re.match(r"^(.*?)\s+row\s*(\d+)$", nd.name or "", re.I)
                if not mm or re.search(r"filter|lọc", mm.group(1), re.I):
                    continue
                names.add(mm.group(1).strip())
                same = (m and mm.group(2) == m.group(1)) or (not m and y is not None and nd.rect[1] <= y <= nd.rect[3])
                if same:
                    cells.setdefault(mm.group(1).strip(), (nd.val or "").strip())
            names |= {nd.name.strip() for nd in nodes if nd.ct in ("HeaderItem", "Header") and nd.name}   # cả cột đang khuất
            det = [nd for nd in nodes if nd.ct == "Pane" and nd.aid.lower().startswith("aqdetail")]
            for nd in nodes:                            # khung chi tiết bên phải: ô nhập theo AutomationId (= tên trường)
                if nd.ct == "Edit" and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", nd.aid or "") and any(nd.inside(d.rect) for d in det):
                    cells.setdefault("#" + nd.aid, (nd.val or nd.name or "").strip())
            if cells:
                break
        return cells, names

    def row_verb(self, verb, arg):
        """row: / row_check: – xem docstring do_actions."""
        left, _, spec = arg.partition("=>")
        value, col = split_col(left.strip())
        if not value:
            raise ValueError("row: thiếu mã hồ sơ")
        want = []
        for part in [x.strip() for x in spec.split(";") if x.strip()]:
            mm = re.match(r"^(.*?)\s*(!=|=)\s*(.*)$", part) if verb == "row_check" else None
            want.append((mm.group(1).strip(), mm.group(2), mm.group(3).strip()) if mm else (part, "", ""))
        mem = self.__dict__.setdefault("rowmem", {})
        F = self._fold

        def pick(cells, names, c):
            alts = [a.strip() for a in c.split("|") if a.strip()]
            for a in alts:
                for k in cells:
                    if F(k) == F(a) or (a.startswith("#") and k.lower() == a.lower()):
                        return k, cells[k]
            for a in alts:
                for k in names:
                    if F(k) == F(a):
                        return k, ""                    # cột có nhưng ô trống
            return None, None

        def read():
            try:
                return self.row_cells(value, col, [c for c, _, _ in want])
            except LookupError:
                raise RuntimeError("Không thấy hồ sơ %s trong danh sách (tìm ở cột %s)" % (value, col or "đang hiện"))

        def judge(cells, names):
            out, bad = [], []
            m0 = mem.setdefault(value, {})
            for c, op, exp in want:
                k, v = pick(cells, names, c)
                if k is None:
                    bad.append("không thấy cột \"%s\" trên lưới (đã cuộn ngang; cột ẩn thì chuột phải tiêu đề → Column Chooser)" % c.split("|")[0])
                    continue
                shown = v or "(trống)"
                if verb == "row":
                    m0.setdefault(k, v)
                elif verb == "row_base":
                    m0[k] = v
                if not op:
                    out.append("%s = %s" % (k, shown))
                    continue
                if F(exp) in ("giu nguyen", "nhu cu", "khong doi"):
                    ref = m0.get(k)
                    if ref is None:
                        out.append("%s = %s (chưa có giá trị đầu vào để so)" % (k, shown))
                        continue
                    ok = v == ref
                    txt = "%s = %s (đầu vào %s)" % (k, shown, ref or "(trống)")
                elif F(exp) in ("trong", "rong", ""):
                    ok, txt = (not v), "%s = %s (phải trống)" % (k, shown)
                else:
                    ok, txt = F(v) == F(exp) or F(v).startswith(F(exp) + " "), "%s = %s (phải %s)" % (k, shown, exp)
                if op == "!=":
                    ok, txt = not ok, txt.replace("(phải ", "(phải khác ")
                (out if ok else bad).append(("✓ " if ok else "✗ ") + txt)
            return out, bad

        cells, names = read()
        out, bad = judge(cells, names)
        if bad and verb == "row_check":
            path = getattr(self.es, "last_menu", "") or self.sc.get("menu") or ""
            segs = menu_segs(path)
            if segs:                                    # lưới có thể chưa nạp lại sau Lưu / cập nhật theo file → mở lại đọc lần nữa
                try:
                    self.close_screen(segs[-1])
                    self.es.open_menu(path)
                    cells, names = read()
                    out, bad = judge(cells, names)
                    out.insert(0, "(đã tắt, mở lại %s)" % segs[-1])
                except RuntimeError:
                    raise
                except Exception:
                    pass
        self.clear_filter()
        line = "Hồ sơ %s: %s" % (value, " · ".join(out + bad) if (out or bad) else "thấy dòng")
        if bad:
            raise RuntimeError(line)
        return [("Dữ liệu đầu vào – " if verb in ("row", "row_base") else "") + line]

    def summary(self):
        keys = [k for k in (self.sc.get("vars") or {})]
        return ("Dữ liệu test: " + ", ".join("%s = %s" % (k, self.vars[k]) for k in keys) + ".") if keys else ""

    @staticmethod
    def secs_of(text):
        """"Thời gian mở form: 2s" / "1,5 giây" / "850 ms" / "1 phút 3s" → số giây (None nếu không đọc được)."""
        t = (text or "").lower()
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(ms|mili)", t)
        if m:
            return float(m.group(1).replace(",", ".")) / 1000
        v, hit = 0.0, False
        for n, u in re.findall(r"(\d+(?:[.,]\d+)?)\s*(phút|p\b|m\b|giây|giay|s\b|sec)", t):
            v += float(n.replace(",", ".")) * (60 if u in ("phút", "p", "m") else 1)
            hit = True
        return v if hit else None

    def dump_once(self, name):
        if name in getattr(self, "_dumped", set()):
            return
        self._dumped = getattr(self, "_dumped", set()) | {name}
        try:
            self.dump(name)
        except Exception:
            pass

    def press_ctrl_t(self):
        """Ctrl+Shift+T trên cửa sổ chính Edusoft – Edusoft hiện "Thời gian mở form: Ns" ở thanh dưới đáy. Nhấn một lần mỗi lượt
        (nhấn lại có thể tắt)."""
        try:
            self.es.main.set_focus()
        except Exception:
            pass
        pkb.send_keys("^+t")
        time.sleep(0.8)
        self.ctrl_t = True

    def shot_into(self, notes, name):
        f = self.shot(name)
        if f:
            self._pending_shots.append(f)

    def ask_manual(self, label, text):
        print("» %s (thao tác tay) — F8 = Đạt · F9 = Lỗi · F10 = Bỏ qua" % label)
        res = CAP.ask("__step__", label, text)
        if res:
            time.sleep(ACTION_DELAY)
            return res
        if hotkeys is None:
            con_show(True)
            k = input("   %s – nhập 8 (Đạt) / 9 (Lỗi) / 0 (Bỏ qua): " % label).strip()
            return {"8": "ok", "9": "bad"}.get(k, "skip")
        while True:
            ev = hotkeys.read_event(suppress=False)
            if ev.event_type != "down":
                continue
            if ev.name == "f8":
                return "ok"
            if ev.name == "f9":
                return "bad"
            if ev.name == "f10":
                return "skip"

    def ask_error(self, rec, label, kind, idx, text):
        if CAP.root is not None:                     # form trên popup, tự đưa con trỏ vào – không gõ nhầm sang Edusoft
            self.add_bug(rec, kind, idx, text, CAP.ask("__bug__", label, self.expand(text)) or {})
            time.sleep(ACTION_DELAY)
            return
        con_show(True)                                # không có tkinter: hỏi trong cửa sổ đen – đưa nó lên trước
        print("\n   %s bị lỗi – nhập thông tin cho support:" % label)
        t = input("   Loại lỗi [1] chức năng/dữ liệu, [2] EX hệ thống: ").strip()
        if t == "2":
            detail = input("   Chi tiết lỗi (Ctrl+Shift+E, dán một dòng): ").strip()
            code = input("   Menu code (Ctrl+Shift+F): ").strip()
            self.bugs.append(dict(kind=kind, stepIndex=idx, stepText=text, type="ex", exDetail=detail, menuCode=code, shots=list(rec["shots"])))
            rec["note"] = "Lỗi EX" + (" · menu code " + code if code else "")
        else:
            action = input("   Thao tác (Lưu/Thêm/Sửa/Xóa/Import/…): ").strip() or "Khác"
            exp = input("   Dữ liệu mong đợi: ").strip()
            act = input("   Dữ liệu thực tế sau thao tác: ").strip()
            self.bugs.append(dict(kind=kind, stepIndex=idx, stepText=text, type="func", action=action, expectedData=exp, actualData=act, shots=list(rec["shots"])))
            rec["note"] = "Lỗi chức năng · " + action

    def add_bug(self, rec, kind, idx, text, f):
        """Ghi lỗi người test nhập trên popup (f trống = chưa ghi chi tiết) – về console thành lỗi trong menu Lỗi."""
        if f.get("type") == "ex":
            self.bugs.append(dict(kind=kind, stepIndex=idx, stepText=text, type="ex", exDetail=f.get("detail", ""), menuCode=f.get("code", ""), shots=list(rec["shots"])))
            rec["note"] = "Lỗi EX" + (" · menu code " + f["code"] if f.get("code") else "")
        else:
            action = f.get("action") or "Khác"
            self.bugs.append(dict(kind=kind, stepIndex=idx, stepText=text, type="func", action=action, expectedData=f.get("exp") or text,
                                  actualData=f.get("act") or "(người test chưa ghi chi tiết)", shots=list(rec["shots"])))
            rec["note"] = "Lỗi chức năng · " + action

    def run_block(self, kind, idx, label, text, actions, rec):
        t_start = time.time()
        CAP.at(kind, idx, self.expand(text))      # popup đổi "Thao tác" khi bước trước đã xong
        sub = re.sub(r"\s*\(luồng con, rẽ từ bước \d+\)\s*$", "", self.expand(text))
        vs = self.sc.get("kind") == "video" and kind == "step"
        need = 0.0                                # kịch bản video: bước giữ ít nhất "giây" của kịch bản / hết lời đọc
        if vs:
            caps, secs = self.sc.get("caps") or [], self.sc.get("secs") or []
            sub = self.expand(caps[idx]) if idx < len(caps) and caps[idx] is not None else sub
            aud = VOICES[idx] if idx < len(VOICES) else None
            need = max(float(secs[idx] or 0) if idx < len(secs) else 0.0, (aud[1] + 0.6) if aud else 0.0)
            if not any(str(a).strip().lower().startswith("slide") for a in actions):
                CAP.unslide()
            vid_mark(sub, aud[0] if aud else None)
        else:
            vid_mark(sub)                         # phụ đề video hướng dẫn: mô tả bước
        time.sleep(STEP_DELAY if not vs else 0.6)
        if not self.sc.get("noEdusoft"):
            self.es.keep_open()
        try:
            if text.lower().startswith("điều kiện đầu vào") and not actions:
                rec["res"] = "ok"
                rec["note"] = "Đã đăng nhập theo CHUNG-001"
            elif actions:
                self._pending_shots = []
                notes = self.do_actions(actions, label)
                rec["shots"] += self._pending_shots
                if not self.check_ex(rec, label, kind, idx, text):
                    rec["res"] = "ok"
                    rec["note"] = " · ".join(notes)[:300]
            else:
                res = self.ask_manual("%s · %s" % (self.sc["code"], label), self.expand(text))   # hiện giá trị thật thay cho {MSSV}…
                rec["res"] = res
                s = self.shot("%s" % label.lower())
                if s:
                    rec["shots"].append(s)
                if res == "bad":
                    self.ask_error(rec, label, kind, idx, text)
        except DungTest:
            rec["shots"] += getattr(self, "_pending_shots", [])
            s = self.shot("%s-dung" % label.lower().replace(" ", "-"))
            if s:
                rec["shots"].append(s)
            rec["res"], rec["note"] = "skip", "Người test dừng test tại đây"
            self.abort = True
        except Exception as e:
            rec["shots"] += getattr(self, "_pending_shots", [])
            self.es.keep_open()
            s = self.shot("%s-loi" % label.lower().replace(" ", "-"))
            if s:
                rec["shots"].append(s)
            self.dump("%s-loi" % label)
            if not self.check_ex(rec, label, kind, idx, text):
                err = "Script không thực hiện được: %s" % e
                rec["res"] = "bad"
                rec["note"] = "Script dừng: %s" % e
                ans = CAP.ask("__err__", label, (self.expand(text), err))     # tạm dừng, hỏi người test
                if ans is None:                                                # không có popup: ghi lỗi như cũ
                    self.bugs.append(dict(kind=kind, stepIndex=idx, stepText=text, type="func", action="Khác",
                                          expectedData=text, actualData=err, shots=list(rec["shots"])))
                elif ans.get("stop"):
                    rec["res"], rec["note"] = "skip", "Người test dừng test tại đây (%s)" % str(e)[:150]
                    self.abort = True
                elif ans.get("type"):
                    self.add_bug(rec, kind, idx, text, ans)
                    self.halt = True
                else:
                    rec["res"], rec["note"] = "skip", "Script không làm được (%s) – người test xác nhận không phải lỗi" % str(e)[:150]
                    self.halt = True
        if rec["res"] in ("ok", "bad") and actions and getattr(self, "web", None):
            ghi, ly = self.dc_buoc(rec, label)
            if ghi or ly:
                rec["note"] = ((rec["note"] + " · ") if rec["note"] else "") + (ghi or "Chưa đối chiếu được CSDL: " + ly)
        if rec["res"] == "ok" and not rec["shots"]:
            s = self.shot(label.lower().replace(" ", "-"))
            if s:
                rec["shots"].append(s)
        if vs and VID:
            time.sleep(max(0.0, need - (time.time() - t_start)))
        elif VID and VCFG.get("voice"):          # có giọng đọc: giữ bước đủ lâu để đọc hết phụ đề
            time.sleep(max(0.0, len(sub) / 13.0 + 0.8 - (time.time() - t_start)))
        rec["at"] = now_iso()
        rec["sec"] = round(time.time() - t_start, 1)      # thời gian thực hiện bước (giây)
        self.say("%s: %s%s — %s" % (label, {"ok": "ĐẠT", "bad": "LỖI", "skip": "BỎ QUA"}.get(rec["res"], "?"), (" · " + rec["note"]) if rec["note"] else "", text[:120]))
        return rec["res"]

    def record_main(self, main_ok):
        """Ghi nhận kết quả luồng chính (file + ảnh màn hình) trước khi test luồng con trên cùng phiên Edusoft."""
        res = [x["res"] for x in self.steps]
        st = "Đạt" if main_ok else ("Lỗi" if "bad" in res else "Chưa xong")
        try:
            (self.dir / "ket-qua-luong-chinh.json").write_text(json.dumps(dict(
                scenarioCode=self.sc["code"], status=st, at=now_iso(), steps=self.steps), ensure_ascii=False, indent=1), "utf-8")
        except Exception as e:
            self.say("(Không ghi được kết quả luồng chính: %s)" % e)
        n_alt = len(self.sc.get("altFlows") or [])
        self.say("Đã ghi nhận luồng chính: %s%s" % (st, (" – tiếp theo %d luồng con, không mở lại Edusoft" % n_alt) if n_alt else ""))
        if n_alt:
            CAP.show("%s · Đã ghi nhận luồng chính: %s" % (self.sc["code"], st), "Tiếp theo: %d luồng con trên cùng phiên Edusoft" % n_alt)
            time.sleep(STEP_DELAY)

    def execute(self):
        sc = self.sc
        self.say("Bắt đầu %s – %s (script, chế độ trình diễn)" % (sc["code"], sc.get("title", "")))
        CAP.begin(sc, self.steps, self.alts, [self.expand(t) for t in sc.get("steps", [])])
        obs_start(self)
        vid_start(self)
        self.abort = self.abort or DUNG.is_set()
        try:
            # kịch bản tự mở menu ở từng bước thì KHÔNG mở menu chính trước bước 1 (để chạy đúng thứ tự bước)
            has_menu = any("menu:" in (";".join(x) if isinstance(x, list) else str(x or "")).lower() for x in (sc.get("auto") or []))
            if sc.get("menu") and not has_menu and not self.abort:
                try:
                    CAP.show("%s · Mở menu" % sc["code"], sc["menu"])
                    self.es.open_menu(sc["menu"])
                except Exception as e:
                    self.say("Không tự mở được menu \"%s\": %s" % (sc["menu"], e))
                    self.dump("menu-loi")         # ghi cây giao diện để sửa tên menu
            autos = sc.get("auto") or []
            stop, loi_cum, cum = False, {}, Cum(sc)      # kịch bản có "cum": lỗi chỉ dừng các bước cùng cụm
            if sc.get("tuLai") and self.abort:           # chưa chạy được: báo app để nó thôi chờ
                (BASE / "lai.json").write_text(json.dumps({"ma": sc["code"], "lan": sc["tuLai"], "loi": self.vi_sao}), "utf-8")
            if sc.get("tuLai") and not self.abort:       # Antigravity xem màn hình và tự làm từng mục; nó dừng giữa chừng thì làm tiếp như thường
                xong = Lai(self).chay()
                for st in self.steps:
                    st.pop("_t", None)
                    if xong and not st["res"] and not self.abort:
                        st.update(res="skip", note="Antigravity chưa kết luận mục này", at=now_iso())
            for i, text in enumerate(sc.get("steps", [])):
                acts = autos[i] if i < len(autos) and autos[i] else []
                if isinstance(acts, str):
                    acts = [x for x in acts.split(";")]
                if self.steps[i]["res"]:                 # Antigravity đã kết luận mục này
                    continue
                self.abort = self.abort or DUNG.is_set()
                if stop or self.abort:
                    self.steps[i].update(res="skip", note=self.steps[i]["note"] or (self.vi_sao if self.abort else "Bỏ qua – bước trước lỗi"))
                    continue
                truoc = cum.bi_chan(i, loi_cum)
                if truoc is not None:
                    self.steps[i].update(res="skip", note="Chưa test – bước %d cùng cụm bị lỗi" % (truoc + 1))
                    continue
                if sc.get("kind") == "release":              # máy kiểm tra menu release: menu nào ra menu đó, không dừng hỏi
                    km = getattr(self, "km", None) or KiemMenu(self)
                    self.km = km
                    km.chay(i, text, acts, self.steps[i])
                    continue
                r = self.run_block("step", i, "Bước %d" % (i + 1), text, acts, self.steps[i])
                if cum.co:
                    if r == "bad" and CFG.get("stopOnError", True) or self.halt:
                        self.halt = False
                        cum.loi(i, loi_cum)
                elif (r == "bad" and CFG.get("stopOnError", True)) or self.halt:
                    stop, self.halt = True, False
            main_ok = all(x["res"] == "ok" for x in self.steps)
            self.record_main(main_ok)              # ghi nhận luồng chính xong rồi mới test luồng con
            alt_defs = sc.get("altFlows", []) or []
            n_steps = len(sc.get("steps", []))
            for j in sorted(range(len(alt_defs)), key=lambda k: (alt_at(alt_defs[k], n_steps), k)):
                alt = alt_defs[j]
                acts = alt.get("auto") or []
                if isinstance(acts, str):
                    acts = acts.split(";")
                text = "%s — %s (luồng con, rẽ từ bước %d)" % (alt.get("name", ""), alt.get("condition", ""), alt_at(alt, n_steps) + 1)
                self.abort = self.abort or DUNG.is_set()
                if self.abort:
                    self.alts[j].update(res="skip", note=self.vi_sao, at=now_iso())
                    continue
                if alt.get("needs") == "main" and not main_ok:
                    self.alts[j].update(res="skip", note="Bỏ qua – luồng chính chưa đạt", at=now_iso())
                    self.say("Luồng A%d: BỎ QUA — luồng chính chưa đạt" % (j + 1))
                    continue
                if alt.get("always") or acts or CFG.get("manualAlts"):
                    self.run_block("alt", j, "Luồng A%d" % (j + 1), text, acts, self.alts[j])
                    self.halt = False
                    if alt.get("after"):
                        try:
                            self.do_actions(alt["after"], "Luồng A%d" % (j + 1))
                        except (Exception, DungTest) as e:
                            self.say("Luồng A%d: dọn sau luồng chưa xong (%s)" % (j + 1, e))
                else:
                    self.alts[j].update(res="skip", note="Chưa tự động – kiểm tra tay khi cần", at=now_iso())
        finally:
            CAP.unslide()
            vid_stop(self)
            obs_stop(self)
            if getattr(self, "web", None):
                self.web.dong()
                self.web = None
        res = [s["res"] for s in self.steps + self.alts]
        main_res = [s["res"] for s in self.steps]
        status = "fail" if "bad" in res else ("pass" if main_res and all(x == "ok" for x in main_res) else "blocked")
        lines = []
        if status == "blocked":                        # dừng giữa chừng / bỏ qua bước: nêu bước đầu tiên chưa đạt
            for i, st in enumerate([] if sc.get("kind") == "release" else self.steps):
                if st["res"] != "ok":
                    lines.append("Dừng ở bước %d: %s" % (i + 1, st.get("note") or "chưa chạy"))
                    break
        if sc.get("kind") == "release":
            lines.append("Máy kiểm tra %d menu: %d không lỗi, %d có lỗi, %d cần xem lại" % (len(self.steps), res.count("ok"), res.count("bad"), sum(1 for x in self.steps if x.get("xem"))))
        for b in self.bugs:
            lab = ("Bước %d" if b["kind"] == "step" else "Luồng A%d") % (b["stepIndex"] + 1)
            lines.append(lab + " — " + ("Lỗi EX" + (" (menu code %s)" % b.get("menuCode") if b.get("menuCode") else "") + ": " + (b.get("exDetail", "").split("\n")[0][:160]) if b["type"] == "ex" else "Lỗi chức năng: " + b.get("actualData", "")[:160]))
        CAP.finish()
        self.say("Kết thúc: %s" % {"pass": "Đạt", "fail": "Không đạt", "blocked": "Bị chặn"}[status])
        out = dict(format="aq-autotest-run/1", runId=self.id, scenarioId=sc["id"], scenarioCode=sc["code"], scenarioTitle=sc.get("title", ""),
                   product=sc.get("product", "edusoft"), module=sc.get("module", ""), runnerId=CFG.get("runnerId"), machine=CFG.get("machine", ""),
                   path=self.es.exe, version=getattr(self, "web_ban", "") or self.es.version or CFG.get("version", ""), status=status, startedAt=self.started, finishedAt=now_iso(),
                   steps=self.steps, alts=self.alts, process="\n".join(self.log), actual="\n".join(lines + ([self.summary()] if self.summary() else [])) if lines else (("Tất cả bước đạt. " if status == "pass" else "") + self.summary()),
                   video=self.video, videoFile=self.video_file, bugs=self.bugs, release=sc.get("release") or CFG.get("release"), dumps=self.dumps, vars=self.vars, kitVersion=KIT_VERSION)
        if sc.get("kind") == "release":
            out["stepTexts"] = sc.get("steps")
        (self.dir / "result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
        try:
            write_excel(out, self.dir, sc)
        except Exception as e:
            print("   (Không xuất được Excel: %s)" % e)
        return status


# ---------------------------------------------------------------- Antigravity lái bộ test (kịch bản có "tuLai")
LAI_XEM = re.compile(r"^(lọc|tìm|tìm kiếm|tra cứu|xem|xem trước|hiển thị|thống kê|in|xuất|xuất excel|xuất file|chi tiết|đóng|làm mới|tải lại|nạp lại|chọn|bỏ chọn|"
                     r"chọn tất cả|không|hủy|huỷ|hủy bỏ|bỏ qua|quay lại|trở về|ok|refresh|search|find|preview|print|export|close|cancel|no|open|browse|…|\.\.\.)"
                     r"(\s+(thông tin|thông báo|lịch sử|dữ liệu|danh sách|báo biểu|báo cáo|kết quả|mẫu in|excel|file|ra excel|ra file|cấu trúc|cấu trúc mẫu in))*$", re.I)
LAI_XOA = re.compile(r"xóa|xoá|delete|remove|thanh toán|khóa sổ|khoá sổ|hủy (đăng ký|kết quả|phiếu)|huỷ (đăng ký|kết quả|phiếu)", re.I)
LAI_CAM = re.compile(r"^(đăng xuất|thoát|thoát khỏi chương trình|exit|log ?out|đổi mật khẩu|gửi mail.*)$", re.I)
LAI_KHUNG = re.compile(r"^(close|đóng|minimize|maximize|restore|system|thu nhỏ|phóng to|x)$", re.I)      # nút trên thanh tiêu đề
LAI_MK = re.compile(r"mật\s*khẩu|password|passwd|matkhau|\bpwd\b", re.I)
LAI_PHIM = {"ENTER", "TAB", "F5", "UP", "DOWN", "PGUP", "PGDN", "HOME", "END"}
LAI_LENH = {"menu", "menu_time", "close", "find_row", "click", "dclick", "type", "select", "choose", "date", "cell", "cellbtn", "fieldbtn", "save", "expect",
            "expect_dialog", "absent", "row", "row_base", "row_check", "delete_row", "unique", "pick", "time_click", "time_check", "key", "wait", "ok", "shot", "bam", "bam2", "nhap", "tep",
            "web", "web_login", "web_click", "web_save", "web_type", "web_choose", "web_tick", "web_has", "web_expect", "web_absent", "web_row", "web_shot"}
LAI_KIEM = {"expect", "expect_dialog", "absent", "row_check", "time_check", "web_has", "web_expect", "web_absent", "web_row"}      # chạy không lỗi = máy đã so được


class LoiLai(Exception):
    """Lời đáp cho Antigravity: lệnh không được phép / chưa đủ căn cứ (không phải lỗi phần mềm đang test)."""


class Lai:
    """Antigravity xem màn hình → chọn thao tác → bộ test làm → xem lại, tới khi mọi mục của bảng kiểm tra có kết luận.
    App gọi qua cổng 127.0.0.1 có khoá ngẫu nhiên (lai.json, xoá khi xong). Bộ test giữ quyền quyết định: chỉ cửa sổ của Edusoft bản test đang mở,
    chỉ lệnh trong LAI_LENH, nút có thể đổi dữ liệu phải được người test cho phép trên popup, kết luận Đạt phải kèm chữ đang thật sự hiện trên màn hình."""
    CHO_TRA = 100                  # giây: một lời gọi công cụ trả lời trong khoảng này, chưa xong thì báo "đang làm" để gọi `cho`
    CHO_GOI = 900                  # giây không có lời gọi nào → coi như Antigravity đã dừng

    def __init__(self, run):
        self.run, self.es, self.sc = run, run.es, run.sc
        self.steps, self.text = run.steps, [run.expand(t) for t in run.sc.get("steps", [])]
        self.nhom = run.sc.get("nhom") or []
        self.q, self.lk = queue.Queue(), threading.Lock()
        self.job, self.het, self.loi = None, None, ""
        self.ref, self.n_ref = {}, 0
        self.cho_het = False       # người test đã cho phép bấm nút ghi suốt lượt này
        self.da_lam, self.da_so = {}, {}
        self.cur, self.luc = None, time.time()

    # ---------- cổng nhận lệnh
    def chay(self):
        """→ True khi Antigravity làm xong lượt; False khi nó dừng giữa chừng (bộ test làm tiếp theo cách thường)."""
        from multiprocessing.connection import Listener
        import secrets
        khoa = secrets.token_bytes(24)
        sv = Listener(("127.0.0.1", 0), authkey=khoa)
        f = BASE / "lai.json"
        tmp = BASE / "lai.json.tmp"
        tmp.write_text(json.dumps({"ma": self.sc["code"], "cong": sv.address[1], "khoa": khoa.hex(), "luc": time.time(), "kit": KIT_VERSION, "lan": self.sc.get("tuLai")}), "utf-8")
        os.replace(tmp, f)
        dung = threading.Event()

        def nhan():
            while not dung.is_set():
                try:
                    c = sv.accept()
                except Exception:
                    if dung.is_set():
                        return
                    time.sleep(0.2)                            # sai khoá / nối hỏng: bỏ lượt nối đó
                    continue
                threading.Thread(target=self._phuc_vu, args=(c,), daemon=True).start()
        threading.Thread(target=nhan, daemon=True).start()
        self.run.say("Chờ Antigravity điều khiển (đọc màn hình → làm từng mục)")
        CAP.show("%s · Antigravity đang nhận bảng kiểm tra" % self.sc["code"], "Bạn cứ dùng máy, cần bạn thì popup sẽ hỏi")
        try:
            while self.het is None:
                if DUNG.is_set():
                    self.run.abort, self.het = True, True
                    self.run.say("Người test dừng test")
                    break
                try:
                    j = self.q.get(timeout=1)
                except queue.Empty:
                    if time.time() - self.luc > self.CHO_GOI:
                        self.het, self.loi = False, "không có lệnh nào trong %d phút" % (self.CHO_GOI // 60)
                    continue
                try:
                    j["kq"] = dict(getattr(self, "f_" + j["f"])(j["a"]) or {}, ok=True)
                except DungTest:
                    j["kq"] = {"ok": False, "loi": "Người test đã dừng test.", "dung": True}
                except LoiLai as e:
                    j["kq"] = {"ok": False, "loi": str(e)}
                except Exception as e:                         # lỗi khi thao tác: báo cho Antigravity để nó xem lại màn hình
                    j["kq"] = {"ok": False, "loi": "%s: %s" % (type(e).__name__, str(e)[:400]) if not isinstance(e, (LookupError, RuntimeError, ValueError)) else str(e)[:600]}
                if DUNG.is_set():
                    j["kq"] = dict(j["kq"], ok=False, loi="Người test đã dừng test.", dung=True)
                self.luc = time.time()
                j["xong"].set()
        finally:
            dung.set()
            try:
                f.unlink()
            except OSError:
                pass
            sv.close()
        if not self.het:
            self.run.say("Antigravity dừng: %s – bộ test làm tiếp các mục còn lại" % (self.loi or "không rõ lý do"))
        return bool(self.het)

    def _phuc_vu(self, c):
        try:
            m = json.loads(c.recv_bytes(400000).decode("utf-8"))
            c.send_bytes(json.dumps(self.nhan_goi(str(m.get("f") or ""), m.get("a") or {}), ensure_ascii=False, default=str).encode("utf-8"))
        except Exception as e:
            print("(cổng lái: %s)" % e)
        finally:
            c.close()

    def nhan_goi(self, f, a):
        """Chạy ở luồng mạng: đưa việc sang luồng test rồi chờ. Việc lâu / đang chờ người test → {"dang": True}, gọi `cho` để chờ tiếp."""
        self.luc = time.time()
        if f == "het":                                         # app báo agy đã kết thúc
            if self.het is None:
                self.loi, self.het = str(a.get("loi") or ""), not a.get("loi")
            return {"ok": True}
        if f == "tinh_trang":
            return {"ok": True, "muc": self.cur, "ket_qua": [s["res"] for s in self.steps], "dang": bool(self.job and not self.job["xong"].is_set())}
        if f != "cho" and not hasattr(self, "f_" + f):
            return {"ok": False, "loi": "không có công cụ " + f}
        if self.het is not None or DUNG.is_set():
            return {"ok": False, "loi": "Người test đã dừng test." if DUNG.is_set() else "Lượt test đã kết thúc.", "dung": DUNG.is_set()}
        with self.lk:
            j, moi = self.job, False
            if f != "cho" and not j:
                j = self.job = {"f": f, "a": a, "xong": threading.Event(), "kq": None}
                moi = True
                self.q.put(j)
        if not j:
            return {"ok": True, "ghi_chu": "Không có việc nào đang chờ."}
        if not j["xong"].wait(self.CHO_TRA):
            self.luc = time.time()
            return {"ok": True, "dang": True, "ghi_chu": "Việc trước còn đang làm hoặc đang chờ người test trả lời trên popup. Gọi công cụ cho để chờ tiếp."}
        with self.lk:
            if self.job is j:
                self.job = None
        self.luc = time.time()
        r = dict(j["kq"])
        if not moi and f != "cho":
            r["ghi_chu"] = "Đây là kết quả của việc trước (%s). Việc vừa gọi chưa làm, gọi lại nếu còn cần." % j["f"]
        return r

    # ---------- mục đang làm
    def muc(self, a):
        try:
            i = int(a.get("muc")) - 1
        except (TypeError, ValueError):
            raise LoiLai("Thiếu muc: số thứ tự mục đang làm (1 đến %d)." % len(self.steps))
        if not 0 <= i < len(self.steps):
            raise LoiLai("Không có mục %s, chỉ có 1 đến %d." % (a.get("muc"), len(self.steps)))
        if i != self.cur:
            self.cur = i
            self.steps[i].setdefault("_t", time.time())
            CAP.at("step", i, self.text[i])
        return i

    def nhan(self, i):
        return "Bước %d" % (i + 1)

    def hoi(self, i, viec, cau):
        """Hỏi quyền trên popup. → "ok" | "all" | "no" (không có popup = không cho)."""
        r = CAP.ask("__quyen__", "%s · %s" % (self.sc["code"], self.nhan(i)), (cau, viec == "ghi"))
        self.run.say("%s: %s → %s" % (self.nhan(i), cau, {"ok": "người test cho phép", "all": "người test cho phép suốt lượt"}.get(r, "người test không cho")))
        return r or "no"

    # ---------- xem màn hình
    @staticmethod
    def _mat(nd):
        """Ô mật khẩu: không bao giờ trả giá trị."""
        if LAI_MK.search("%s %s" % (nd.aid, nd.name)):
            return True
        try:
            return bool(nd._e.CurrentIsPassword)
        except Exception:
            return False

    def _tieu_de(self, nd):
        """Nút X / thu nhỏ trên thanh tiêu đề cửa sổ chính: bấm vào là tắt cả Edusoft."""
        if not LAI_KHUNG.match((nd.name or "").strip()) or self.es.main is None:
            return False
        try:
            return nd.rect[1] < self.es.main.rectangle().top + 36
        except Exception:
            return True                                       # không đo được thì coi như nút tắt chương trình

    def _nhan_o(self):
        """AutomationId → nhãn (từ bảng nhãn của kịch bản; menu đang mở trước)."""
        out = {}
        for m, rows in sorted(self.es.ui_map.items(), key=lambda kv: norm(kv[0]) != norm(getattr(self.es, "last_menu", "") or "")):
            for r in rows or []:
                try:
                    out.setdefault(r[1], r[0])
                except Exception:
                    continue
        return out

    def _ma(self, nd):
        self.n_ref += 1
        self.ref["e%d" % self.n_ref] = nd
        return "e%d" % self.n_ref

    def f_xem(self, a):
        """a: {vung: "" | "menu" | "chinh", tim: chữ lọc, tu_dong: số dòng lưới bắt đầu, noi: "web"} → cấu trúc màn hình (app che dữ liệu cá nhân rồi mới gửi đi)."""
        w = getattr(self.run, "web", None)
        if (a.get("noi") == "web" or self.sc.get("noEdusoft")) and not (w and w.page):
            raise LoiLai("Chưa mở trang web nào. Dùng lam với lệnh \"web: <đường dẫn>\" trước.")
        self.ref = {}
        tim, vung = fold(a.get("tim") or ""), str(a.get("vung") or "")
        if w and w.page and a.get("noi") != "edusoft" and (a.get("noi") == "web" or self.sc.get("noEdusoft")):
            pt = [dict(l=c["k"], t=c["t"], v="", mo=c["tat"], vung=c.get("vg") or "") for c in w.quet() if not tim or tim in fold(c["t"] + " " + (c.get("vg") or ""))]
            return {"cua_so": [{"ten": w.page.url.split("#")[-1][:120], "loai": "web", "pt": pt[:300], "cat": max(0, len(pt) - 300), "cot": [], "dong": []}], "chu": w.chu()[:6000], "trang_thai": ""}
        main_h, roots = getattr(self.es.main, "handle", None), self.es.roots()
        phu = [r for r in roots if r.handle != main_h]
        ds, nhan = [], self._nhan_o()
        for root in (phu if phu and vung not in ("menu", "chinh") else [r for r in roots if r.handle == main_h]):
            nodes = [n for n in uia_scan(root) or [] if n.visible]
            chinh, mdi, tab = root.handle == main_h, None, []
            if chinh:
                mdi = self.es.mdi_rect(nodes)
                if mdi:
                    tab = [n.name for n in nodes if n.ct == "TabItem" and n.name and n.rect[1] >= mdi[1] - 60 and n.rect[3] <= mdi[1] + 40 and n.rect[0] >= mdi[0] - 5]
                    nodes = [n for n in nodes if n.inside(mdi) != (vung == "menu")]
                nodes = [n for n in nodes if not self._tieu_de(n)]
            ds.append(dict(self._cua_so(nodes, tim, nhan, int(a.get("tu_dong") or 0)), ten=root.window_text(), loai="chinh" if chinh else "phu", tab=tab[:20]))
        r = {"cua_so": ds, "trang_thai": self.es.status_msg(), "menu": getattr(self.es, "last_menu", "") or ""}
        if phu and vung in ("menu", "chinh"):
            r["ghi_chu"] = "Đang có cửa sổ con mở phía trên: " + "; ".join(x.window_text() or "(không tên)" for x in phu)
        return r

    LOAI = {"Button": "nut", "SplitButton": "nut", "MenuItem": "nut", "Hyperlink": "nut", "CheckBox": "tick", "RadioButton": "tick", "Edit": "o", "ComboBox": "o", "Document": "o", "Spinner": "o",
            "TabItem": "tab", "TreeItem": "muc", "ListItem": "muc", "Text": "chu"}

    def _cua_so(self, nodes, tim, nhan, tu):
        pt, cot, dong, co = [], [], {}, set()
        for n in nodes:
            m = re.match(r"^(.*?)\s+row\s*(\d+)$", n.name or "", re.I)
            if n.ct == "DataItem" and m:
                if not re.search(r"filter|lọc", m.group(1), re.I):
                    dong.setdefault(int(m.group(2)), []).append((n.rect[0], m.group(1).strip(), "***" if self._mat(n) else n.val.strip(), n))
                continue
            if n.ct in ("HeaderItem", "Header") and n.name:
                if n.name not in cot:
                    cot.append(n.name)
                continue
            l = self.LOAI.get(n.ct)
            if not l:
                continue
            t = (n.name or "").strip()
            v = "" if l not in ("o", "muc", "tick") else "***" if self._mat(n) else (n.val or "").strip()
            if l == "muc" and re.match(r"^Node\d*$", t):       # cây chức năng: chữ nằm ở Value
                t, v = v, ""
            lb = nhan.get(n.aid, "") if n.aid else ""
            if l == "chu" and (not t or t in co):
                continue
            if not (t or v or lb or n.aid) or tim and tim not in fold(" ".join((t, v, lb, n.aid))):
                continue
            co.add(t)
            x = dict(l=l, t=t[:200], v=v[:300], id=n.aid if re.match(r"^[A-Za-z_]\w*$", n.aid or "") else "", nhan=lb, mo=not n.en)
            if l != "chu":
                x["r"] = self._ma(n)
            pt.append(x)
        so = sorted(k for k in dong if k >= tu)
        rows = []
        for k in so:
            o = sorted(dong[k], key=lambda c: c[0])
            if tim and pt == [] and not any(tim in fold(c[2]) for c in o):
                continue
            rows.append({"so": k, "r": self._ma(o[0][3]), "o": [[c[1], c[2][:200]] for c in o]})
            if len(rows) >= 40:
                break
        return {"pt": pt[:260], "cat": max(0, len(pt) - 260), "cot": cot[:80], "dong": rows, "con": max(0, len(so) - len(rows))}

    # ---------- làm lệnh
    def _phan_tu(self, k):
        nd = self.ref.get(k.strip().lstrip("@"))
        if nd is None:
            raise LoiLai("Mã %s không còn (mã đổi sau mỗi lần xem). Gọi xem rồi dùng mã mới." % k.strip()[:12])
        return nd

    def _doan_nut(self, ten, nd=None):
        """Nút này thuộc loại nào: "" (chỉ xem / điều hướng) · "ghi" · "xoa"."""
        t = re.sub(r"\s*\(.*?\)$", "", norm_label(ten))
        if LAI_CAM.search(t):
            raise LoiLai("Nút \"%s\" không dùng khi test." % ten)
        if LAI_KHUNG.match(t) and not self.es.dialogs() and (nd is None or self._tieu_de(nd)):
            raise LoiLai("Tắt màn hình chức năng bằng lệnh \"close: Tên màn hình\", không bấm nút X.")
        if LAI_XOA.search(t):
            return "xoa"
        if t in ("có", "yes", "đồng ý", "tiếp tục", "ok"):     # trả lời hộp hỏi: xem hộp hỏi việc gì
            hoi = " ".join(self.es.dialog_text(d) for d in self.es.dialogs()).replace("\n", " ")
            if LAI_XOA.search(hoi) and t != "ok":
                return "xoa"
            return "" if t == "ok" and not re.search(r"\?|có muốn|chắc chắn", hoi) else "ghi"
        if nd is not None and nd.ct in ("TabItem", "TreeItem", "ListItem", "DataItem", "Edit", "ComboBox", "CheckBox", "RadioButton", "HeaderItem"):
            return ""
        if nd is not None and nd.ct in ("MenuItem", "Button", "SplitButton") and self.es.main is not None:   # ribbon: ngoài vùng màn hình = mở menu
            mdi = self._mdi()
            if mdi and not nd.inside(mdi) and not self.es.dialogs():
                return ""
        return "" if LAI_XEM.match(t) else "ghi"

    def _mdi(self):
        try:
            return self.es.mdi_rect(uia_scan(self.es.main) or [])
        except Exception:
            return None

    def _quyen(self, verb, arg):
        """Trước khi làm một lệnh: chặn lệnh ngoài danh sách, xếp loại lệnh đổi dữ liệu. → (loại, câu hỏi người test)."""
        man = (menu_segs(getattr(self.es, "last_menu", "") or "") or ["màn hình đang mở"])[-1]
        if verb not in LAI_LENH:
            raise LoiLai("Không có lệnh \"%s\"." % verb)
        if re.search(r"\[(?:MK|LINK)\d+\]", arg):
            raise LoiLai("Không nhập mật khẩu / đường dẫn đã che.")
        if verb == "key":
            ks = re.findall(r"\{(\w+)(?:\s+\d{1,2})?\}", arg)
            if re.sub(r"\{\w+(?:\s+\d{1,2})?\}", "", arg).strip() or not ks or any(k.upper() not in LAI_PHIM for k in ks):
                raise LoiLai("Chỉ dùng phím: %s (không có Esc vì Esc đóng màn hình)." % ", ".join("{%s}" % k for k in sorted(LAI_PHIM)))
            if "ENTER" in [k.upper() for k in ks] and self.es.dialogs():
                raise LoiLai("Đang có hộp thoại: bấm đúng nút bằng lệnh bam / click, không dùng Enter.")
            return "", ""
        if verb == "wait" and not re.match(r"^\d{1,2}(\.\d)?$", arg):
            raise LoiLai("wait: số giây, tối đa 99.")
        if verb == "menu" and LAI_CAM.search(norm_label((menu_segs(arg) or [arg])[-1])):
            raise LoiLai("Không mở menu này khi test.")
        if verb in ("type", "select", "choose", "date", "cell", "web_type") and LAI_MK.search(arg.partition("=")[0]):
            raise LoiLai("Không nhập ô mật khẩu.")
        if verb == "nhap" and self._mat(self._phan_tu(arg.partition("=")[0])):
            raise LoiLai("Không nhập ô mật khẩu.")
        if verb in ("save", "web_save"):
            return "ghi", "Bấm %s ở %s" % (arg or "Lưu", man)
        if verb == "delete_row":
            return "xoa", "Xóa dòng %s ở %s" % (arg, man)
        if verb == "web_click":                                # trang web: nút đổi dữ liệu do người test tự bấm (web_verb hỏi)
            if LAI_CAM.search(norm_label(split_col(arg)[0])):
                raise LoiLai("Nút này không dùng khi test.")
            return "", ""
        if verb in ("click", "dclick", "time_click"):
            ten = split_col(arg)[0]
            l = [self._doan_nut(x) for x in alts_of(ten)] or [""]
            return ("xoa" if "xoa" in l else "ghi" if "ghi" in l else ""), "Bấm nút \"%s\" ở %s" % (ten, man)
        if verb in ("bam", "bam2"):
            nd = self._phan_tu(arg)
            ten = nd.name or nd.val or self._nhan_o().get(nd.aid, "") or nd.aid
            return self._doan_nut(ten or "không tên", nd), "Bấm nút \"%s\" ở %s" % (ten or "không tên", man)
        return "", ""

    def f_lam(self, a):
        """a: {muc, lenh: [lệnh…]} – làm lần lượt, dừng ở lệnh đầu tiên không được."""
        i = self.muc(a)
        ds = a.get("lenh") or []
        ds = [ds] if isinstance(ds, str) else [str(x) for x in ds]
        if not ds or len(ds) > 8:
            raise LoiLai("lenh: danh sách 1 đến 8 lệnh.")
        rec, ra, t0 = self.steps[i], [], time.time()
        for k, l in enumerate(ds):
            xem_dung()
            verb, _, arg = l.strip().partition(":")
            verb, arg = verb.strip().lower(), arg.strip()
            try:
                loai, cau = self._quyen(verb, arg)
                if loai and not (loai == "ghi" and self.cho_het):
                    r = self.hoi(i, loai, cau)
                    if r == "no":
                        raise LoiLai("Người test không cho làm: %s. Đừng thử lại bằng cách khác; ghi chua_kiem nếu mục này cần thao tác đó." % cau)
                    self.cho_het = self.cho_het or r == "all"
                CAP.show("%s · Antigravity" % self.nhan(i), l[:110])
                self.run._pending_shots = []
                try:
                    note = self._mot_lenh(verb, arg)
                finally:
                    rec["shots"] += self.run._pending_shots
                if self.run.check_ex(rec, self.nhan(i), "step", i, self.text[i]):
                    rec["at"] = now_iso()
                    raise RuntimeError("Edusoft hiện lỗi hệ thống. Bộ test đã ghi lỗi và chụp ảnh cho mục %d." % (i + 1))
                self.da_lam.setdefault(i, []).append(l)
                if verb in LAI_KIEM:
                    self.da_so.setdefault(i, []).append(l)
                self.run.say("%s · làm: %s%s" % (self.nhan(i), l[:160], (" → " + " · ".join(note)[:200]) if note else ""))
                ra.append({"lenh": l, "ok": True, "thay": " · ".join(note)[:500]})
            except Exception as e:
                self.run.say("%s · không làm được: %s (%s)" % (self.nhan(i), l[:160], str(e)[:200]))
                ra.append({"lenh": l, "ok": False, "loi": str(e)[:600] or type(e).__name__})
                break
            if time.time() - t0 > 90 and k + 1 < len(ds):
                break
        r = {"da_lam": ra, "chua_lam": ds[len(ra):]}
        if not self.sc.get("noEdusoft"):
            r["hop_thoai"] = [self.es.dialog_text(d).replace("\n", " ")[:500] for d in self.es.dialogs()]
            r["trang_thai"] = self.es.status_msg()
        return r

    def _mot_lenh(self, verb, arg):
        if verb in ("bam", "bam2"):
            nd = self._phan_tu(arg)
            try:
                self.es.click(nd.wrap(), double=verb == "bam2")
            except Exception as e:
                raise RuntimeError("Không bấm được %s (%s) – màn hình có thể đã đổi, gọi xem lại." % (arg, str(e)[:120]))
            time.sleep(0.8)
            return ["Bấm " + (nd.name or nd.val or nd.aid or arg)]
        if verb == "nhap":
            k, _, v = arg.partition("=")
            nd, v = self._phan_tu(k), self.run.expand(v.strip())
            if not self.es.set_field(nd.wrap(), v):
                raise RuntimeError("Ô %s không nhận giá trị \"%s\" (đang là \"%s\")" % (nd.aid or k.strip(), v, self.es.field_value(nd.wrap())))
            return ["%s = %s" % (nd.aid or nd.name or k.strip(), v)]
        if verb == "tep":
            return self._tep(arg)
        return self.run.do_actions(["%s: %s" % (verb, arg)], self.nhan(self.cur))

    def _tep(self, ten):
        """Hộp thoại Lưu / Mở file của Windows: chỉ dùng file trong thư mục của lượt chạy này (vd xuất cấu trúc ở bản này rồi import ở màn hình khác)."""
        if not re.match(r"^[\w][\w .\-]{0,80}\.(xlsx|xls|csv|xml|repx|pdf|docx|doc|txt|zip|json)$", ten):
            raise LoiLai("tep: tên file đơn giản kèm đuôi (xlsx, xml, repx, pdf…), không có đường dẫn.")
        o = None
        for d in self.es.dialogs():
            for n in uia_scan(d) or []:
                if n.ct == "Edit" and n.visible and n.aid in ("1001", "1148"):      # ô "File name" của hộp Lưu / Mở chuẩn Windows
                    o = (d, n)
        if not o:
            raise LoiLai("Chưa thấy hộp thoại chọn file của Windows. Bấm nút Xuất / Import / … trước.")
        p = self.run.dir / "tep" / ten
        p.parent.mkdir(exist_ok=True)
        luu = o[1].aid == "1001"
        if not luu and not p.exists():
            raise LoiLai("Không có file %s trong lượt chạy này. Đang có: %s." % (ten, ", ".join(sorted(x.name for x in p.parent.iterdir())) or "chưa có file nào"))
        if luu and p.exists():
            raise LoiLai("Đã có file %s, đặt tên khác." % ten)
        if not self.es.set_field(o[1].wrap(), str(p)):
            raise RuntimeError("Không điền được tên file vào hộp thoại")
        b = self.es.dialog_button(o[0], ("save", "lưu", "open", "mở"))
        if b is None:
            raise RuntimeError("Không thấy nút Save / Open của hộp thoại")
        self.es.click(b)
        for _ in range(20):
            if not luu or p.exists():
                break
            time.sleep(0.5)
        return [("Lưu file " if luu else "Mở file ") + ten + ("" if not luu or p.exists() else " (chưa thấy file trên đĩa)")]

    # ---------- kết luận
    def _dang_hien(self):
        """Mọi chữ đang hiện trên màn hình (để kiểm chứng căn cứ Antigravity nêu)."""
        out, w = [], getattr(self.run, "web", None)
        if w and w.page:
            out.append(w.chu())
        if self.es.main is not None:
            for root in self.es.roots():
                out.append(root.window_text())
                for n in uia_scan(root) or []:
                    if n.visible and not self._mat(n):
                        out += [n.name, n.val]
            out.append(self.es.status_msg())
        return "\n" + "\n".join(norm_label(x) for x in out if x) + "\n"

    def f_ket_qua(self, a):
        """a: {muc, ket_luan: dat | loi | chua_kiem, thay, bang_chung: [chữ đang hiện], mong_doi}."""
        i = self.muc(a)
        kl, thay, bc = a.get("ket_luan"), str(a.get("thay") or "").strip(), [str(x).strip() for x in a.get("bang_chung") or [] if str(x).strip()]
        g = self.nhom[i] if i < len(self.nhom) else "check"
        rec = self.steps[i]
        if kl not in ("dat", "loi", "chua_kiem"):
            raise LoiLai("ket_luan: dat | loi | chua_kiem.")
        if len(thay) < 8:
            raise LoiLai("thay: viết một câu nói rõ đã thấy gì trên màn hình (hoặc vì sao chưa kiểm được).")
        if kl == "dat" and rec["res"] == "bad" and any(b["kind"] == "step" and b["stepIndex"] == i and b["type"] == "ex" for b in self.run.bugs):
            raise LoiLai("Mục này đã có lỗi hệ thống Edusoft, không đổi thành đạt.")
        thieu = []
        if bc:
            man = self._dang_hien()
            thieu = [x for x in bc if norm_label(x) not in man]
        if thieu:
            raise LoiLai("Không thấy trên màn hình lúc này: %s. Gọi xem, đưa màn hình về đúng chỗ rồi chép nguyên văn chữ đang hiện." % "; ".join('"%s"' % x[:80] for x in thieu[:4]))
        if kl == "dat" and g in ("check", "reg") and not bc and not self.da_so.get(i):
            raise LoiLai("Mục này là kết quả cần đạt: cần bang_chung (chữ / số đang hiện) hoặc một lệnh so đã chạy được cho mục này (row_check, expect, absent, time_check, web_row…).")
        if kl == "dat" and g not in ("check", "reg") and not bc and not self.da_lam.get(i):
            raise LoiLai("Chưa làm lệnh nào cho mục này.")
        if kl == "loi" and not bc and not self.da_lam.get(i):
            raise LoiLai("Báo lỗi cần bang_chung hoặc đã làm thao tác của mục này.")
        if kl != "chua_kiem":
            s = self.run.shot("%s-ket-qua" % self.nhan(i).lower())
            if s and s not in rec["shots"]:
                rec["shots"].append(s)
        dc = self.run.dc_buoc(rec, self.nhan(i))[0] if getattr(self.run, "web", None) and kl != "chua_kiem" else ""      # chỉ ghi vào kết quả, không gửi Antigravity
        self._ghi(i, {"dat": "ok", "loi": "bad", "chua_kiem": "skip"}[kl], thay + (" · " + dc if dc else "") + ((" · Thấy: " + "; ".join(bc)) if bc else "") + ((" · Máy đã so: " + "; ".join(self.da_so[i])) if self.da_so.get(i) and kl == "dat" else ""), "Antigravity")
        self.run.bugs = [b for b in self.run.bugs if not (b["kind"] == "step" and b["stepIndex"] == i and b["type"] == "func")]      # kết luận lại: bỏ lỗi ghi ở lần trước
        if kl == "loi":
            self.run.bugs.append(dict(kind="step", stepIndex=i, stepText=self.text[i], type="func", action="Kiểm tra", expectedData=str(a.get("mong_doi") or self.text[i])[:600], actualData=thay[:600], shots=list(rec["shots"])))
        return {"con_lai": [k + 1 for k, s in enumerate(self.steps) if not s["res"]]}

    def _ghi(self, i, res, note, ai):
        rec = self.steps[i]
        rec.update(res=res, note=("%s: %s" % (ai, note))[:700], at=now_iso(), sec=round(time.time() - rec.get("_t", time.time()), 1), by=ai)
        self.run.say("%s: %s — %s" % (self.nhan(i), {"ok": "ĐẠT", "bad": "LỖI", "skip": "CHƯA KIỂM"}[res], rec["note"][:200]))
        CAP.at("step", i, self.text[i])

    def f_nho_nguoi(self, a):
        """a: {muc, viec} – việc phải do người test làm / nhìn (mẫu in, hình ảnh, thao tác không được phép)."""
        i = self.muc(a)
        viec = str(a.get("viec") or "").strip()
        if len(viec) < 8:
            raise LoiLai("viec: viết rõ người test cần làm gì hoặc nhìn gì.")
        r = self.run.ask_manual("%s · %s" % (self.sc["code"], self.nhan(i)), viec[:600])
        g = self.nhom[i] if i < len(self.nhom) else "check"
        if g in ("check", "reg"):
            s = self.run.shot("%s-nguoi-test" % self.nhan(i).lower())
            if s:
                self.steps[i]["shots"].append(s)
            self._ghi(i, {"ok": "ok", "bad": "bad"}.get(r, "skip"), viec, "Người test xem và chọn")
            if r == "bad":
                self.run.ask_error(self.steps[i], self.nhan(i), "step", i, self.text[i])
            return {"nguoi_test": {"ok": "đạt", "bad": "lỗi"}.get(r, "bỏ qua"), "ghi_chu": "Đã ghi kết quả mục %d theo người test." % (i + 1)}
        self.da_lam.setdefault(i, []).append("tay: " + viec)
        return {"nguoi_test": {"ok": "đã làm xong", "bad": "báo lỗi", "skip": "không làm"}.get(r, "không làm")}

    def f_xong(self, a):
        con = [k + 1 for k, s in enumerate(self.steps) if not s["res"]]
        if con and not a.get("van_dung"):
            raise LoiLai("Còn mục chưa kết luận: %s. Kiểm tiếp, hoặc ghi chua_kiem kèm lý do cho từng mục." % ", ".join(map(str, con)))
        if a.get("tom_tat"):
            self.run.notes.append(str(a["tom_tat"])[:1000])
            self.run.say("Antigravity tóm tắt: " + str(a["tom_tat"])[:600])
        self.het = True
        return {}


class Cum:
    """Cụm bước (chuẩn bị → thao tác → kiểm). sc["cum"][i] = số cụm (0 = chuẩn bị chung), sc["nhom"][i] = prep | repro | check | reg.
    Bước thao tác lỗi → bỏ các bước SAU cùng cụm; mục kiểm sai không dừng gì; chuẩn bị chung (cụm 0) lỗi → dừng hết."""

    def __init__(self, sc):
        self.cum, self.nhom = sc.get("cum") or [], sc.get("nhom") or []
        self.co = bool(self.cum)

    def so(self, i):
        return self.cum[i] if i < len(self.cum) else 0

    def loi(self, i, ds):
        if (self.nhom[i] if i < len(self.nhom) else "") not in ("check", "reg"):
            ds.setdefault(self.so(i), i)

    def bi_chan(self, i, ds):
        return ds.get(self.so(i), ds.get(0)) if self.co else None


# ---------------------------------------------------------------- máy kiểm tra menu release (kịch bản kind = "release")
# Mỗi bước = một menu của bảng phân công: mở màn hình, chờ xong, xem có lỗi EX / thông báo không, chụp ảnh, tắt màn hình.
# Chỉ mở và xem, không thêm / sửa / xóa. Kết quả: ok = mở được, không lỗi · bad = có lỗi · skip + xem = người test cần xem lại.
MENU_LOI = re.compile(r"object reference not set|unhandled exception|\bat system\.[a-z]|stack ?trace|ora-\d{5}|invalid (column|object) name", re.I)
MENU_CHO = re.compile(r"^.{0,40}(đang (tải|xử lý|nạp|lấy|mở)|vui lòng (chờ|đợi)|please wait|loading)", re.I | re.S)
MENU_KHONG_MO = re.compile(r"^(đăng xuất|thoát|thoát khỏi chương trình|exit|log ?out|đổi mật khẩu)$", re.I)
WEB_LOI_TRANG = re.compile(r"đã xảy ra lỗi|có lỗi xảy ra|lỗi hệ thống|internal server error|service unavailable|bad gateway|không tìm thấy trang|page not found", re.I)


class XemLai(Exception):
    """Máy không kết luận được menu này – để người test xem."""


class LoiMenu(Exception):
    """Phần mềm báo lỗi khi mở menu (khác với trục trặc của bộ test)."""


def ten_gan(a, b):
    """Tên màn hình mở ra có phải tên menu không: trùng, chứa nhau, hoặc chung ít nhất 60% số từ của tên ngắn hơn."""
    a, b = fold(a), fold(b)
    x, y = set(re.findall(r"\w+", a)), set(re.findall(r"\w+", b))
    if not x or not y:
        return False
    return a in b or b in a or len(x & y) >= 0.6 * min(len(x), len(y))


class KiemMenu:
    def __init__(self, run):
        self.r, self.es = run, run.es
        self.loi_js, self.loi_api = [], []
        self.web_hong = self.ed_hong = ""
        self.vai_hong = {}

    # --- Edusoft
    def the(self):
        """Tab đang mở + phần tử của cửa sổ chính (một lần quét)."""
        main = self.es.main
        nodes = uia_scan(main)
        if nodes is None:
            nodes = []
            for e in main.descendants():
                try:
                    i = e.element_info
                    nodes.append(Node(None, i.control_type, nfc(e.window_text() or ""), i.automation_id or "", "", (0, 0, 0, 0), False, "", True))
                except Exception:
                    continue
        return [n.name for n in nodes if n.ct == "TabItem" and n.name], nodes

    def don(self, ten, truoc_tab, truoc_cs):
        """Tắt những gì menu vừa mở: hộp thông báo, form con (lệnh đóng cửa sổ, hỏi lưu → Không), tab màn hình (nút X)."""
        es = self.es
        es.keep_open()
        es.close_dialogs(5)
        for d in es.new_windows(truoc_cs):
            try:
                Desktop(backend="win32").window(handle=d.handle).wrapper_object().close()
                es.lang(0.8, 0.2)
            except Exception:
                pass
        for d in es.new_windows(truoc_cs):
            no = es.dialog_button(d, ("không", "no"))
            if no is not None:
                es.press(no)
        thu = set()
        for _ in range(4):                                  # tab của màn hình có nút X; tab con bên trong màn hình thì không
            moi = [t for t in self.moi(truoc_tab, es.cac_tab()) if t not in thu]
            if not moi:
                return
            t = next((x for x in moi if ten_gan(ten, x)), moi[0])
            thu.add(t)
            try:
                es.snap = es.handles()
                es.close_screen(t, timeout=2)
                es.lang(1, 0.3)
                for d in es.new_windows(es.snap):           # "Dữ liệu đã thay đổi, lưu không?" → Không
                    no = es.dialog_button(d, ("không", "no"))
                    if no is not None:
                        es.press(no)
            except DungTest:
                raise
            except Exception:
                continue

    @staticmethod
    def moi(truoc, sau):
        ra = list(sau)
        for t in truoc:
            if t in ra:
                ra.remove(t)
        return ra

    def cho(self, cs0, t0):
        """Chờ màn hình mở xong (tối đa 90 giây), kể cả khi Edusoft đang hiện khung "Đang tải / Vui lòng chờ". → số giây"""
        while True:
            t = self.es.wait_idle(timeout=90, quiet=1.0)
            if time.time() - t0 > 90 or not self.es.alive() or not any(MENU_CHO.search(self.es.dialog_text(d)) for d in self.es.new_windows(cs0)):
                return t - t0
            xem_dung()
            time.sleep(1)

    def edusoft(self, i, path, rec):
        es, r = self.es, self.r
        ten = (menu_segs(path) or [path])[-1]
        if MENU_KHONG_MO.search(ten):
            raise XemLai("Máy không tự mở menu này")
        if not es.alive():
            if self.ed_hong or not getattr(r, "dang_nhap_lai", None):
                raise XemLai(self.ed_hong or "Edusoft đã tắt")
            r.say("Edusoft đã tắt – mở lại và đăng nhập")
            try:
                r.dang_nhap_lai()
            except DungTest:
                raise
            except Exception as e:
                self.ed_hong = "Edusoft đã tắt, mở lại không được: " + str(e)[:200]
                raise XemLai(self.ed_hong)
        tab0 = es.cac_tab()
        cs0 = es.handles()
        t0 = t_mo = t_xem = time.time()
        try:
            try:
                es.open_menu(path, settle=False)
            except LookupError as e:
                raise XemLai("Không thấy menu này trên bản đang test (menu bị ẩn, đổi tên hoặc tài khoản test không có quyền). " + str(e)[:160])
            t_mo = max(t0, getattr(es, "t_bam", t0))
            giay = max(0.0, self.cho(cs0, t_mo))
            t_xem = time.time()
            if not es.alive():
                raise LoiMenu("Edusoft tự tắt khi mở menu này")
            for d in es.new_windows(cs0):
                loai, chu = es.dialog_info(d)
                if loai == "error" or EX_PAT.search(chu):
                    r.shot_into([], "menu-%d-loi" % (i + 1))
                    if r.check_ex(rec, "Menu %d" % (i + 1), "step", i, path):
                        rec["note"] += ": " + re.sub(r"\s+", " ", chu)[:260]
                        return
            quet = {}

            def hien():
                quet["x"] = self.the()
                return es.new_windows(cs0) or self.moi(tab0, quet["x"][0])
            es.cho_toi(hien, 4, 0.3)                        # màn hình hiện chậm: chờ thêm rồi mới kết luận
            tab1, nodes = quet.get("x") or self.the()
            cs = es.new_windows(cs0)
            r.shot_into([], "menu-%d" % (i + 1))
            for n in nodes:
                if MENU_LOI.search(n.name) or MENU_LOI.search(n.val or ""):
                    raise LoiMenu("Màn hình hiện chữ lỗi: " + re.sub(r"\s+", " ", (n.name if MENU_LOI.search(n.name) else n.val))[:260])
            for d in cs:
                loai, chu = es.dialog_info(d)
                if loai == "msg" or not es.is_form(d):
                    raise XemLai("Mở menu thì hiện thông báo: " + re.sub(r"\s+", " ", chu)[:260])
            ten_mo = self.moi(tab0, tab1) + [nfc(d.window_text() or "") for d in cs]
            if not ten_mo:
                raise XemLai("Bấm menu xong không thấy màn hình nào mở ra")
            if not any(ten_gan(ten, t) for t in ten_mo):
                raise XemLai("Màn hình mở ra tên \"%s\", khác tên menu" % ten_mo[0][:80])
            dem = lambda *c: sum(1 for n in nodes if n.ct in c and not n.off)
            rec["res"] = "ok"
            rec["note"] = "Mở được sau %.1f giây, không báo lỗi%s" % (giay, " · mở lâu, nên xem lại tốc độ" if giay > 10 else "")
            r.say("   %d ô nhập, %d nút, %d ô lưới" % (dem("Edit", "ComboBox"), dem("Button"), dem("DataItem")))
        finally:
            t_don = time.time()
            if es.alive():
                self.don(ten, tab0, cs0)
            print("   (tìm menu %.1f giây, mở %.1f, xem và chụp %.1f, tắt màn hình %.1f)" % (t_mo - t0, max(0, t_xem - t_mo), max(0, t_don - max(t_xem, t_mo)), time.time() - t_don))

    # --- Netweb
    def nghe(self, w):
        if getattr(w, "_nghe", False):
            return
        w._nghe = True
        w.ctx.on("response", lambda p: p.status >= 500 and w.host_of(p.url) == w.host and self.loi_api.append("%d %s" % (p.status, p.url.split("?")[0].split("/api/")[-1][-80:])))
        w.page.on("pageerror", lambda e: self.loi_js.append(str(e).splitlines()[0][:200]))

    def web(self, i, acts, rec):
        r = self.r
        if self.web_hong:
            raise XemLai(self.web_hong)
        ghi = []
        for a in acts:
            verb, _, arg = r.expand(a).strip().partition(":")
            verb, arg = verb.strip().lower(), arg.strip()
            if verb == "web_login":
                if arg in self.vai_hong:
                    raise XemLai(self.vai_hong[arg])
                if getattr(r, "web_vai", "") != arg:
                    try:
                        r.web_verb(verb, arg)
                    except DungTest:
                        raise
                    except Exception as e:
                        r.web_vai = ""
                        self.vai_hong[arg] = "Chưa đăng nhập được web: " + str(e)[:200]
                        raise XemLai(self.vai_hong[arg])
                continue
            if getattr(r, "web", None) and r.web.page:
                self.nghe(r.web)
            del self.loi_js[:], self.loi_api[:]
            t0 = time.time()
            try:
                r.web_verb("web", arg)
            except DungTest:
                raise
            except Exception as e:
                if "đăng nhập" in str(e).lower():
                    self.web_hong = "Chưa đăng nhập được trang web test: " + str(e)[:200]
                    raise XemLai(self.web_hong)
                raise LoiMenu("Không mở được trang: " + str(e).splitlines()[0][:220])
            w = r.web
            if not getattr(w, "_nghe", False):              # trang đầu tiên: bắt đầu nghe rồi tải lại để không sót lỗi lúc tải
                self.nghe(w)
                w.page.reload(wait_until="domcontentloaded")
                w.cho_yen()
            giay = time.time() - t0
            r.shot_into([], "web-%d" % (i + 1))
            chu = re.sub(r"\s+", " ", w.page.evaluate("()=>document.body?document.body.innerText:''") or "")
            m = WEB_LOI_TRANG.search(chu)
            vai = {"sv": " (sinh viên)", "gv": " (giảng viên)"}.get(getattr(r, "web_vai", ""), "")
            if self.loi_api or m:
                raise LoiMenu("Trang %s%s báo lỗi: %s" % (arg, vai, " · ".join(self.loi_api[:3]) or chu[max(0, m.start() - 40):m.end() + 120]))
            bam = lambda u: (u.split("#", 1) + [""])[1].split("?")[0].strip("/").lower()
            if arg.startswith("#") and not bam(w.page.url).startswith(bam(arg)):
                raise XemLai("Mở %s%s thì trang tự chuyển về %s – chức năng đang tắt hoặc tài khoản test không có quyền" % (arg, vai, "#/" + bam(w.page.url)))
            if len(chu) < 40:
                raise XemLai("Trang %s%s mở ra trống" % (arg, vai))
            if self.loi_js:
                raise XemLai("Trang %s%s mở được nhưng trình duyệt báo lỗi mã: %s" % (arg, vai, self.loi_js[0]))
            ghi.append("Mở được %s%s sau %.1f giây" % (arg, vai, giay))
        rec["res"], rec["note"] = "ok", " · ".join(ghi) + ", không báo lỗi"

    def chay(self, i, text, acts, rec):
        """Một menu. Không bao giờ dừng lại hỏi người test; lỗi ở menu này không ảnh hưởng menu sau."""
        r = self.r
        t0 = time.time()
        CAP.at("step", i, text)
        r._pending_shots = []
        try:
            if not acts:
                raise XemLai(((r.sc.get("lyDo") or []) + [""] * (i + 1))[i] or "Chưa biết đường dẫn menu này trong danh mục")
            if str(acts[0]).strip().lower().startswith("menu"):
                self.edusoft(i, str(acts[0]).partition(":")[2].strip(), rec)
            else:
                self.web(i, acts, rec)
        except DungTest:
            rec["res"], rec["note"] = "skip", "Người test dừng test tại đây"
            r.abort = True
        except XemLai as e:
            rec.update(res="skip", xem=True, note="Cần xem lại · " + str(e))
        except Exception as e:
            if isinstance(e, LoiMenu):
                rec["res"], rec["note"] = "bad", str(e)
                r.bugs.append(dict(kind="step", stepIndex=i, stepText=text, type="func", action="Mở menu", expectedData="Màn hình mở được, không báo lỗi",
                                   actualData=str(e), shots=[]))
            else:                                               # trục trặc của chính bộ test: không đổ lỗi cho phần mềm
                rec.update(res="skip", xem=True, note="Cần xem lại · Máy kiểm tra chưa xong: %s" % str(e)[:250])
        rec["shots"] = (rec["shots"] + r._pending_shots)[:4]
        if not rec["shots"] and not DUNG.is_set() and acts:
            s = r.shot("menu-%d" % (i + 1))
            if s:
                rec["shots"].append(s)
        for b in r.bugs:
            if b["stepIndex"] == i:
                b["shots"] = list(rec["shots"])
        rec["at"], rec["sec"] = now_iso(), round(time.time() - t0, 1)
        r.say("%d. %s: %s — %s" % (i + 1, text, "CẦN XEM LẠI" if rec.get("xem") else {"ok": "KHÔNG LỖI", "bad": "CÓ LỖI"}.get(rec["res"], "BỎ QUA"), rec["note"]))
        return rec["res"]


# ---------------------------------------------------------------- test đăng nhập (CHUNG-001)
def run_login_test(sc, es, account, password):
    """Kịch bản CHUNG-001, mở Edusoft MỘT lần: Bước 1 → 3 (tới khung đăng nhập) → các luồng con ở khung đăng nhập
    (sai mật khẩu, bỏ trống tên, sai tên – đóng thông báo, vẫn ở khung đăng nhập) → Bước 4 → 6 (đăng nhập đúng)
    → luồng con còn lại (đường dẫn sai, khung đen). Chỉ mở lại Edusoft khi luồng con lỡ đăng nhập được.
    Dải chú thích hiển thị nguyên văn bước / luồng của kịch bản để support đối chiếu."""
    r = Run(sc, es)
    r.say("Bắt đầu %s – %s (script %s, chế độ trình diễn)" % (sc["code"], sc.get("title", ""), KIT_VERSION))
    obs_start(r)
    steps, alts = r.steps, r.alts
    st_text = sc.get("steps") or []
    alt_def = sc.get("altFlows") or []
    n = len(steps)
    black = {"seen": False}

    CAP.begin(sc, steps, alts)

    def cap(i, extra=""):
        xem_dung()
        CAP.at("step", i, st_text[i] if i < len(st_text) else "")
        if extra:
            CAP.show("Bước %d" % (i + 1), extra)
        time.sleep(STEP_DELAY)

    def ok(rec, note="", shot=None):
        rec["res"], rec["note"], rec["at"] = "ok", note, now_iso()
        if shot:
            f = r.shot(shot)
            if f:
                rec["shots"].append(f)

    def bad(rec, kind, idx, text, msg, shot=None, expected=""):
        rec["res"], rec["note"], rec["at"] = "bad", msg[:200], now_iso()
        if shot:
            f = r.shot(shot)
            if f:
                rec["shots"].append(f)
        r.bugs.append(dict(kind=kind, stepIndex=idx, stepText=text, type="func", action="Đăng nhập",
                           expectedData=expected or text, actualData=msg, shots=list(rec["shots"])))

    def open_login():
        """Mở Edusoft tới khung đăng nhập; lần mở đầu khung đen / không hiện thì đóng và mở lại."""
        es.launch()
        try:
            return es.wait_login(60)
        except Exception:
            black["seen"] = True
            r.say("Khung đăng nhập chưa hiện sau 60 giây (khung đen) – đóng và chạy lại Edusoft")
            return es.restart_to_login()

    # ================= LUỒNG THAY THẾ: A1, A2, … =================
    def alt_cap(j, text):
        xem_dung()
        CAP.at("alt", j, "%s — %s" % (alt_def[j].get("name", ""), text))
        time.sleep(STEP_DELAY)

    def do_alt(j, early=False):
        """early=True: đang ở khung đăng nhập của luồng chính – thử luồng con ngay đó, không mở lại Edusoft."""
        a = alt_def[j]
        name = norm(a.get("name", ""))
        rec = alts[j]
        a_steps = a.get("steps") or []
        try:
            if not CFG.get("loginNegatives", True):
                raise LookupError("tắt")
            if "đường dẫn" in name:
                bad_path = str(Path(es.exe).with_name("KhongTonTai_Edusoft.NET.exe"))
                alt_cap(j, (a_steps[0] if a_steps else "") + "   ▸ thử chạy " + bad_path)
                started = False
                try:
                    if os.path.isfile(bad_path):
                        started = True
                    else:
                        Application(backend="uia").start('"%s"' % bad_path, timeout=10)
                        started = True
                except Exception:
                    started = False
                if started:
                    rec["res"], rec["note"] = "bad", "Vẫn chạy được với đường dẫn sai"
                else:
                    ok(rec, "Không mở được Edusoft – không tìm thấy file (đúng như mong đợi)")
                    r.say("Luồng A%d: ĐẠT — đường dẫn sai thì không mở được Edusoft" % (j + 1))
                return
            wrong_user = "sai tên" in name or "sai tài khoản" in name
            if "trống" in name or "sai mật khẩu" in name or wrong_user:
                empty = "trống" in name
                u = p = None
                if early:
                    try:
                        es.close_dialogs(3)
                        u, p = es.login_fields()
                    except Exception:
                        u = p = None
                if u is None:                       # không còn ở khung đăng nhập: mới phải mở lại Edusoft
                    alt_cap(j, "Mở lại Edusoft tới khung đăng nhập")
                    es.kill()
                    open_login()
                    u, p = es.login_fields()
                if empty:
                    want_u = ""
                    alt_cap(j, a_steps[0] if a_steps else "Xóa sạch ô Tên đăng nhập")
                    es.set_field(u, "")
                    es.set_field(p, password, secret=True)
                elif wrong_user:
                    want_u = account + "_khongtontai"
                    alt_cap(j, (a_steps[0] if a_steps else "Nhập tên đăng nhập không tồn tại, mật khẩu đúng") + "   ▸ " + want_u + " / mật khẩu đúng")
                    es.set_field(u, want_u)
                    es.set_field(p, password, secret=True)
                else:
                    want_u = account
                    alt_cap(j, (a_steps[0] if a_steps else "Nhập tài khoản và mật khẩu sai") + "   ▸ " + account + " / mật khẩu sai")
                    es.set_field(u, account)
                    es.set_field(p, password + "_sai", secret=True)
                got_u = (es.field_value(u) or "").strip()
                if got_u != want_u:
                    raise RuntimeError("Ô Tên đăng nhập đang là \"%s\", không phải \"%s\" như luồng yêu cầu" % (got_u, want_u))
                alt_cap(j, a_steps[1] if len(a_steps) > 1 else "Bấm Đăng nhập")
                try:
                    how = es.click_login()
                except RuntimeError as e:
                    if not empty or es.find_main() is not None:
                        raise
                    how = "không thấy phản hồi"          # bỏ trống tên: Edusoft có thể chỉ báo ngay trên khung, không mở hộp thoại
                    r.say("Luồng A%d – %s" % (j + 1, e))
                r.say("Luồng A%d – bấm Đăng nhập: %s" % (j + 1, how))
                if how == "khóa":
                    f = r.shot("luong-a%d" % (j + 1))
                    if f:
                        rec["shots"].append(f)
                    rec["res"], rec["at"] = "ok", now_iso()
                    rec["note"] = "Bị chặn – nút Đăng nhập bị khóa, vẫn ở khung đăng nhập"
                    r.say("Luồng A%d: ĐẠT — nút Đăng nhập bị khóa" % (j + 1))
                    return
                ds = es.wait_dialog(10)
                if not ds and es.wait_main(30):      # không có thông báo: chờ thêm để chắc chắn không lọt vào màn hình chính
                    ds = []
                f = r.shot("luong-a%d" % (j + 1))
                if f:
                    rec["shots"].append(f)
                msg = " / ".join(es.dialog_text(d).replace("\n", " ")[:200] for d in ds)
                if es.find_main() is not None:
                    rec["res"], rec["note"], rec["at"] = "bad", "Vẫn vào được màn hình chính", now_iso()
                    r.bugs.append(dict(kind="alt", stepIndex=j, stepText=a.get("name", ""), type="func", action="Đăng nhập",
                                       expectedData=a.get("expected", "Bị chặn"), actualData="Đăng nhập được dù " + a.get("name", "").lower(), shots=list(rec["shots"])))
                    r.say("Luồng A%d: LỖI — vẫn đăng nhập được" % (j + 1))
                    if early:                       # đã lọt vào màn hình chính: buộc mở lại để chạy tiếp luồng chính
                        es.kill()
                        open_login()
                        rec["note"] += " · đã mở lại Edusoft để chạy tiếp luồng chính"
                    return
                alt_cap(j, "Thông báo: " + (msg or "(không có thông báo)") + "   ▸ đóng thông báo")
                closed = es.close_dialogs(10)
                f2 = r.shot("luong-a%d-sau" % (j + 1))
                if f2:
                    rec["shots"].append(f2)
                rec["res"], rec["at"] = "ok", now_iso()
                rec["note"] = ("Bị chặn – " + msg if msg else "Bị chặn, vẫn ở khung đăng nhập") + ("" if closed else " · KHÔNG đóng được thông báo")
                r.say("Luồng A%d: ĐẠT — bị chặn%s%s" % (j + 1, (" (" + msg[:120] + ")") if msg else "", "" if closed else " · không đóng được thông báo"))
                return
            if "đen" in name:
                if black["seen"]:
                    ok(rec, "Lần mở đầu khung đen / không hiện; chạy lại thì hiện bình thường")
                else:
                    rec["res"], rec["note"] = "skip", "Không xảy ra trong lần chạy này"
                return
            rec["res"], rec["note"] = "skip", "Chưa tự động – kiểm tra tay khi cần"
        except LookupError:
            rec["res"], rec["note"] = "skip", "Đã tắt kiểm tra luồng thay thế (config.json)"
        except Exception as e:
            f = r.shot("luong-a%d-loi" % (j + 1))
            if f:
                rec["shots"].append(f)
            rec["res"], rec["note"], rec["at"] = "bad", "Script dừng: %s" % e, now_iso()
            r.bugs.append(dict(kind="alt", stepIndex=j, stepText=a.get("name", ""), type="func", action="Đăng nhập",
                               expectedData=a.get("expected", ""), actualData="Script không thực hiện được: %s" % e, shots=list(rec["shots"])))
            r.say("Luồng A%d: LỖI — %s" % (j + 1, e))
        except DungTest:
            rec["res"], rec["note"] = "skip", "Người test đã dừng test"
        finally:
            if rec["res"] and not rec.get("at"):
                rec["at"] = now_iso()

    NEG = ("trống", "sai mật khẩu", "sai tên", "sai tài khoản")
    done = set()

    # ================= LUỒNG CHÍNH: Bước 1 → 6 =================
    cur = 0
    try:
        cap(0, es.exe)
        if not os.path.isfile(es.exe):
            raise FileNotFoundError("Không tìm thấy file " + es.exe)
        ok(steps[0], es.exe)
        r.say("Bước 1: ĐẠT — " + es.exe)

        cur = 1
        cap(1)
        es.launch()
        time.sleep(3)
        ok(steps[1], "Đã chạy Edusoft.NET.exe", "buoc-2")
        r.say("Bước 2: ĐẠT — đã chạy Edusoft.NET.exe")

        cur = 2
        cap(2)
        try:
            es.wait_login(60)
        except Exception:
            black["seen"] = True
            r.say("Khung đăng nhập chưa hiện sau 60 giây (khung đen) – đóng và chạy lại Edusoft")
            es.restart_to_login()
        ok(steps[2], "Khung đăng nhập hiển thị" + (" (sau khi chạy lại do khung đen)" if black["seen"] else ""), "buoc-3")
        r.say("Bước 3: ĐẠT — khung đăng nhập hiển thị")

        # luồng con ở khung đăng nhập (sai mật khẩu, bỏ trống tên…): thử ngay tại đây rồi mới đăng nhập đúng – không mở lại Edusoft
        early = [j for j, a in enumerate(alt_def) if any(k in norm(a.get("name", "")) for k in NEG)]
        if early and CFG.get("loginNegatives", True):
            r.say("Luồng con tại khung đăng nhập (trước khi đăng nhập đúng, cùng phiên Edusoft): " + ", ".join("A%d" % (j + 1) for j in early))
            for j in early:
                do_alt(j, early=True)
                done.add(j)
            es.close_dialogs(3)
            CAP.show("%s · Tiếp luồng chính" % sc["code"], "Xong luồng con ở khung đăng nhập – đăng nhập đúng (bước 4 → 6)")

        u, p = es.login_fields()
        ru, rp = u.rectangle(), p.rectangle()
        r.say("Ô Tên đăng nhập: (%d,%d)-(%d,%d) · ô Mật khẩu: (%d,%d)-(%d,%d)" % (ru.left, ru.top, ru.right, ru.bottom, rp.left, rp.top, rp.right, rp.bottom))
        cur = 3
        cap(3, account)
        if not es.set_field(u, account):
            raise RuntimeError("Ô Tên đăng nhập không nhận đúng \"%s\" (đang là \"%s\")" % (account, es.field_value(u)))
        ok(steps[3], account, "buoc-4")
        r.say("Bước 4: ĐẠT — nhập " + account)

        cur = 4
        cap(4, "•" * len(password))
        if not es.set_field(p, password, secret=True):
            raise RuntimeError("Không đưa được con trỏ vào ô Mật khẩu")
        if (es.field_value(u) or account).strip() != account:
            raise RuntimeError("Mật khẩu bị gõ vào ô Tên đăng nhập (ô này đang là \"%s\")" % es.field_value(u))
        ok(steps[4], "Đã nhập mật khẩu (%d ký tự) vào ô Mật khẩu" % len(password), "buoc-5")
        r.say("Bước 5: ĐẠT — nhập mật khẩu (%d ký tự)" % len(password))

        cur = 5
        cap(5)
        es.close_dialogs(5)
        if (es.field_value(u) or "").strip() != account:
            if not es.set_field(u, account):
                raise RuntimeError("Tên đăng nhập bị thay đổi trước khi bấm Đăng nhập (đang là \"%s\")" % es.field_value(u))
        how = es.click_login()
        r.say("Bấm Đăng nhập: " + how)
        entered, ly_do = False, ""
        try:
            entered = es.wait_enter()
        except SaiMatKhau as e:
            ly_do = str(e)
            f0 = r.shot("buoc-6-sai-mat-khau")
            if f0:
                steps[5]["shots"].append(f0)
            r.say(ly_do)
            new_pw = hoi_mk_lai(account, ly_do)
            if new_pw:
                es.close_dialogs(8)
                password = es.mk = new_pw
                u, p = es.login_fields()
                es.set_field(u, account)
                es.set_field(p, password, secret=True)
                es.click_login()
                try:
                    entered = es.wait_enter()
                except RuntimeError as e2:
                    ly_do = str(e2)
        except RuntimeError as e:
            ly_do = str(e)
        if entered:
            if not r.check_ex(steps[5], "Bước 6", "step", 5, st_text[5] if len(st_text) > 5 else ""):
                ok(steps[5], "Vào màn hình chính " + (es.version or ""), "buoc-6")
                r.say("Bước 6: ĐẠT — vào màn hình chính %s" % es.version)
        else:
            ds = es.dialogs_other()
            msg = " / ".join(es.dialog_text(d).replace("\n", " ")[:200] for d in ds)
            if not r.check_ex(steps[5], "Bước 6", "step", 5, st_text[5] if len(st_text) > 5 else ""):
                bad(steps[5], "step", 5, st_text[5] if len(st_text) > 5 else "", ly_do or "Không vào được màn hình chính" + (": " + msg if msg else ""), "buoc-6-loi",
                    expected=sc.get("expected", ""))
                r.say("Bước 6: LỖI — " + (ly_do or "không vào được màn hình chính" + (" (" + msg[:120] + ")" if msg else "")))
            es.close_dialogs(6)
    except DungTest:
        r.say("Người test dừng test ở bước %d" % (cur + 1))
        for k in range(cur, n):
            if steps[k]["res"] is None:
                steps[k]["res"], steps[k]["note"] = "skip", "Người test đã dừng test"
    except Exception as e:
        if cur < n and steps[cur]["res"] is None:
            bad(steps[cur], "step", cur, st_text[cur] if cur < len(st_text) else "", str(e), "buoc-%d-loi" % (cur + 1))
        r.say("Dừng ở bước %d: %s" % (cur + 1, e))
        for k in range(cur + 1, n):
            if steps[k]["res"] is None:
                steps[k]["res"], steps[k]["note"] = "skip", "Không chạy do bước %d lỗi" % (cur + 1)

    # luồng con còn lại (đường dẫn sai, khung đen…) – sau khi luồng chính đã ghi nhận
    for j in sorted(range(len(alt_def)), key=lambda k: (alt_at(alt_def[k], n), k)):
        if j not in done:
            do_alt(j)
            done.add(j)

    obs_stop(r)
    if CFG.get("closeAfter", True):
        CAP.show("%s · Kết thúc" % sc["code"], "Đóng Edusoft đã mở cho lần test")
        es.kill()
    main_res = [x["res"] for x in steps]
    status = "fail" if "bad" in main_res + [a["res"] for a in alts] else ("pass" if all(x == "ok" for x in main_res) else "blocked")
    CAP.finish()
    r.say("Kết thúc: %s" % {"pass": "Đạt", "fail": "Không đạt", "blocked": "Bị chặn"}[status])
    lines = [("Bước %d" if b["kind"] == "step" else "Luồng A%d") % (b["stepIndex"] + 1) + " — " + b.get("actualData", "") for b in r.bugs]
    out = dict(format="aq-autotest-run/1", kitVersion=KIT_VERSION, runId=r.id, scenarioId=sc["id"], scenarioCode=sc["code"], scenarioTitle=sc.get("title", ""),
               product="edusoft", module=sc.get("module", "CHUNG"), runnerId=CFG.get("runnerId"), machine=CFG.get("machine", ""), path=es.exe,
               version=es.version or CFG.get("version", ""), status=status, startedAt=r.started, finishedAt=now_iso(), steps=steps, alts=alts,
               process="\n".join(r.log), actual=("Đăng nhập thành công, vào màn hình chính %s." % es.version if status == "pass" else "\n".join(lines)),
               video=r.video, bugs=r.bugs, release=sc.get("release"), account=account, kind="login")
    (r.dir / "result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    try:
        write_excel(out, r.dir, sc)
    except Exception as e:
        print("   (Không xuất được Excel: %s)" % e)
    return status, False


# ---------------------------------------------------------------- xuất Excel
RES_VN = {"ok": "Đạt", "bad": "Lỗi", "skip": "Bỏ qua", None: "Chưa chạy"}
ST_VN = {"pass": "Đạt", "fail": "Không đạt", "blocked": "Bị chặn"}


def _openpyxl():
    try:
        import openpyxl
        return openpyxl
    except Exception:
        try:
            import subprocess
            print("   (Cài thư viện openpyxl để xuất Excel…)")
            subprocess.call([sys.executable, "-m", "pip", "install", "-q", "openpyxl"])
            import openpyxl
            return openpyxl
        except Exception:
            return None


def write_excel(out, run_dir, sc):
    """Ghi ket-qua.xlsx trong thư mục lượt chạy (có ảnh từng bước) và thêm dòng vào results/tong-hop.xlsx."""
    xl = _openpyxl()
    if xl is None:
        print("   (Không xuất được Excel – thiếu openpyxl)")
        return
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.drawing.image import Image as XImg
    head = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="4F46E5")
    col = {"Đạt": "DCFCE7", "Lỗi": "FEE2E2", "Bỏ qua": "F1F5F9", "Chưa chạy": "F1F5F9"}
    wb = xl.Workbook()
    ws = wb.active
    ws.title = "Tổng quan"
    info = [("Mã kịch bản", out["scenarioCode"]), ("Tên kịch bản", out["scenarioTitle"]), ("Kết quả", ST_VN.get(out["status"], out["status"])),
            ("Mã lượt chạy", out["runId"]), ("Bắt đầu", out["startedAt"]), ("Kết thúc", out["finishedAt"]), ("Máy", out.get("machine", "")),
            ("Đường dẫn Edusoft", out.get("path", "")), ("Phiên bản Edusoft", out.get("version", "")), ("Tài khoản", out.get("account", "")),
            ("Bộ test", out.get("kitVersion", "")), ("Kết quả thực tế", out.get("actual", ""))]
    for i, (k, v) in enumerate(info, 1):
        ws.cell(i, 1, k).font = Font(bold=True)
        ws.cell(i, 2, v).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 90
    d = wb.create_sheet("Chi tiết")
    cols = ["Loại", "STT", "Nội dung bước / luồng", "Kết quả mong muốn", "Kết quả", "Ghi chú", "Thời điểm", "Ảnh"]
    for j, c in enumerate(cols, 1):
        cell = d.cell(1, j, c)
        cell.font, cell.fill = head, fill
    widths = [10, 6, 60, 40, 10, 50, 22, 48]
    for j, w in enumerate(widths, 1):
        d.column_dimensions[chr(64 + j)].width = w
    rows = []
    for i, st in enumerate(out["steps"]):
        rows.append(("Bước", i + 1, (sc.get("steps") or [""] * 99)[i] if i < len(sc.get("steps") or []) else "", sc.get("expected", "") if i == len(out["steps"]) - 1 else "", st))
    for i, st in enumerate(out["alts"]):
        a = (sc.get("altFlows") or [{}] * 99)[i] if i < len(sc.get("altFlows") or []) else {}
        rows.append(("Luồng", "A%d" % (i + 1), "%s — %s" % (a.get("name", ""), a.get("condition", "")), a.get("expected", ""), st))
    r = 2
    for kind, no, text, exp, st in rows:
        res = RES_VN.get(st.get("res"), st.get("res") or "")
        vals = [kind, no, text, exp, res, st.get("note", ""), st.get("at") or ""]
        for j, v in enumerate(vals, 1):
            c = d.cell(r, j, v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
        d.cell(r, 5).fill = PatternFill("solid", fgColor=col.get(res, "FFFFFF"))
        shots = [x for x in (st.get("shots") or []) if (run_dir / x).exists()]
        if shots:
            try:
                img = XImg(str(run_dir / shots[0]))
                ratio = 330.0 / max(1, img.width)
                img.width, img.height = int(img.width * ratio), int(img.height * ratio)
                d.add_image(img, "H%d" % r)
                d.row_dimensions[r].height = img.height * 0.75 + 6
                if len(shots) > 1:
                    d.cell(r, 6).value = (st.get("note", "") + "  (thêm ảnh: " + ", ".join(shots[1:]) + ")").strip()
            except Exception:
                d.cell(r, 8, ", ".join(shots))
        else:
            d.row_dimensions[r].height = 32
        r += 1
    d.freeze_panes = "A2"
    wb.save(run_dir / "ket-qua.xlsx")
    # tổng hợp
    tf = BASE / "results" / "tong-hop.xlsx"
    try:
        tw = xl.load_workbook(tf) if tf.exists() else None
    except Exception:
        tw = None
    if tw is None:
        tw = xl.Workbook()
        t = tw.active
        t.title = "Tổng hợp"
        for j, c in enumerate(["Thời điểm", "Mã KB", "Tên kịch bản", "Kết quả", "Bước đạt", "Bước lỗi", "Luồng đạt", "Luồng lỗi", "Phiên bản Edusoft", "Máy", "Kết quả thực tế", "Mã lượt chạy"], 1):
            cell = t.cell(1, j, c)
            cell.font, cell.fill = head, fill
        for j, w in enumerate([20, 12, 40, 12, 10, 10, 10, 10, 20, 14, 60, 34], 1):
            t.column_dimensions[chr(64 + j)].width = w
    t = tw["Tổng hợp"] if "Tổng hợp" in tw.sheetnames else tw.active
    cnt = lambda lst, k: sum(1 for x in lst if x.get("res") == k)
    t.append([out["finishedAt"], out["scenarioCode"], out["scenarioTitle"], ST_VN.get(out["status"], out["status"]), cnt(out["steps"], "ok"), cnt(out["steps"], "bad"),
              cnt(out["alts"], "ok"), cnt(out["alts"], "bad"), out.get("version", ""), out.get("machine", ""), out.get("actual", ""), out["runId"]])
    try:
        tw.save(tf)
    except Exception as e:
        print("   (Không ghi được tong-hop.xlsx – có thể file đang mở trong Excel: %s)" % e)


# ---------------------------------------------------------------- OBS (tùy chọn)
def obs_client():
    o = CFG.get("obs") or {}
    if not o.get("enabled"):
        return None
    try:
        import obsws_python as obs
        pw = get_secret("obs", o.get("host", "localhost"), ask="Mật khẩu OBS WebSocket (Tools → WebSocket Server Settings, bỏ trống nếu không đặt): ")
        return obs.ReqClient(host=o.get("host", "localhost"), port=int(o.get("port", 4455)), password=pw or "", timeout=5)
    except Exception as e:
        print("   (Không kết nối được OBS – bỏ qua quay video: %s)" % e)
        o["enabled"] = False
        return None


OBS = None


def obs_start(run):
    global OBS
    if OBS is None:
        OBS = obs_client()
    if OBS:
        try:
            OBS.start_record()
            time.sleep(1)
        except Exception as e:
            run.say("Không bật được quay video OBS: %s" % e)


def obs_stop(run):
    if not OBS:
        return
    try:
        time.sleep(1)
        r = OBS.stop_record()
        src = getattr(r, "output_path", None)
        time.sleep(2)
        if src and os.path.exists(src):
            dst = run.dir / ("video" + Path(src).suffix)
            shutil.copy2(src, dst)
            run.video = dst.name
    except Exception as e:
        run.say("Không lưu được video OBS: %s" % e)


# ---------------------------------------------------------------- quay video hướng dẫn (ffmpeg, tùy chọn)
VCFG = CFG.get("video") or {}
VIDEO_ON = bool(VCFG.get("enabled"))
VID = None          # Recorder của kịch bản đang quay
_FFMPEG = {}


def ffmpeg_exe(install=False):
    """Tìm ffmpeg.exe: thư mục bộ test, PATH, chỗ winget đặt. install=True: chưa có thì cài bằng winget (một lần)."""
    if "p" in _FFMPEG and (_FFMPEG["p"] or not install or _FFMPEG.get("tried")):
        return _FFMPEG["p"]
    cands = [BASE / "ffmpeg" / "bin" / "ffmpeg.exe", BASE / "ffmpeg" / "ffmpeg.exe", BASE / "ffmpeg.exe"]
    w = shutil.which("ffmpeg")
    if w:
        cands.append(Path(w))
    la = user_env("LOCALAPPDATA")
    if la:
        cands.append(Path(la) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe")
        cands += sorted((Path(la) / "Microsoft" / "WinGet" / "Packages").glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe"))
    p = next((str(c) for c in cands if c.is_file()), None)
    if not p and install and not _FFMPEG.get("tried"):
        _FFMPEG["tried"] = True
        print("   Chưa có ffmpeg – đang cài bằng winget (Gyan.FFmpeg, ~1–2 phút)…")
        try:
            import subprocess
            subprocess.call(["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--silent", "--accept-package-agreements",
                             "--accept-source-agreements"], timeout=600)
        except Exception as e:
            print("   (Không cài được ffmpeg bằng winget: %s)" % e)
        _FFMPEG.pop("p", None)
        return ffmpeg_exe(install=False)
    _FFMPEG["p"] = p
    return p


def monitor_of(hwnd=None):
    """(left, top, width, height) – màn hình chứa cửa sổ hwnd (không có thì màn hình chính), toạ độ pixel thật."""
    import ctypes
    from ctypes import wintypes

    class MI(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
    u = ctypes.windll.user32
    if hwnd:
        hm = u.MonitorFromWindow(wintypes.HWND(hwnd), 2)
    else:
        hm = u.MonitorFromPoint(wintypes.POINT(0, 0), 1)
    mi = MI()
    mi.cbSize = ctypes.sizeof(MI)
    if not hm or not u.GetMonitorInfoW(hm, ctypes.byref(mi)):
        return None
    r = mi.rcMonitor
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def exclude_from_capture(tk_root):
    """Popup của bộ test vẫn hiện cho người test nhưng KHÔNG lọt vào video (WDA_EXCLUDEFROMCAPTURE, Windows 10 2004+)."""
    try:
        import ctypes
        u = ctypes.windll.user32
        h = int(tk_root.winfo_id())
        for x in (u.GetParent(h), h):
            if x:
                u.SetWindowDisplayAffinity(x, 0x11)
    except Exception:
        pass


def glide_to(el):
    """Chế độ quay video: đưa con trỏ chuột từ từ tới giữa phần tử sắp thao tác (người xem thấy chỗ bấm / gõ)."""
    try:
        import ctypes
        from ctypes import wintypes
        r = el.rectangle()
        tx, ty = (r.left + r.right) // 2, (r.top + r.bottom) // 2
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        n = 14
        for i in range(1, n + 1):
            k = i / n
            k = k * k * (3 - 2 * k)
            ctypes.windll.user32.SetCursorPos(int(pt.x + (tx - pt.x) * k), int(pt.y + (ty - pt.y) * k))
            time.sleep(0.025)
    except Exception:
        pass


def safe_name(s, n=80):
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", str(s or "")).strip(" .")
    return re.sub(r"\s+", " ", s)[:n].strip(" .") or "video"


def srt_time(t):
    t = max(0.0, t)
    ms = int(round(t * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


class Recorder:
    """Quay màn hình bằng ffmpeg (gdigrab) trong lúc chạy kịch bản: bật lúc bắt đầu, gửi "q" để dừng. Mỗi bước ghi
    giờ bắt đầu + mô tả → phụ đề .srt; dừng xong ghép phụ đề (và giọng đọc tiếng Việt nếu bật) → <MODULE>_<STT>_<tên>.mp4.
    pause()/resume(): tạm dừng (vd lúc gõ mật khẩu web) – mỗi lần quay tiếp là một đoạn, cuối cùng nối lại."""

    def __init__(self, work, out):
        self.work, self.out = Path(work), Path(out)
        self.raw = self.work / "quay-tho.mkv"
        self.p = None
        self.t0 = None
        self.base = 0.0         # số giây đã quay ở các đoạn trước
        self.parts = []
        self.area = None
        self.on = False
        self.segs = []          # [bắt đầu, kết thúc, chữ, file giọng đọc]
        self.err = ""

    def start(self, hwnd=None):
        ff = ffmpeg_exe(install=VCFG.get("autoInstall", True))
        if not ff:
            self.err = "chưa có ffmpeg (cài: winget install Gyan.FFmpeg, hoặc chép ffmpeg.exe vào thư mục bộ test)"
            return False
        area = None if VCFG.get("fullDesktop") else monitor_of(hwnd)
        for reg in ([area, None] if area else [None]):
            if self._spawn(reg):
                self.area, self.on = reg, True
                return True
        return False

    def _spawn(self, reg):
        import subprocess
        ff = ffmpeg_exe()
        out = self.work / ("quay-tho-%d.mkv" % (len(self.parts) + 1))
        cmd = [ff, "-hide_banner", "-y", "-f", "gdigrab", "-framerate", str(int(VCFG.get("fps", 15))), "-draw_mouse", "1"]
        if reg:
            l, t, w, h = reg
            cmd += ["-offset_x", str(l), "-offset_y", str(t), "-video_size", "%dx%d" % (w - w % 2, h - h % 2)]
        cmd += ["-i", "desktop", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p", str(out)]
        try:
            self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            self.err = "không chạy được ffmpeg: %s" % e
            self.p = None
            return False
        got, tail = threading.Event(), []

        def rd(p=self.p):
            buf = b""
            while True:
                c = p.stderr.read(256)
                if not c:
                    break
                buf = (buf + c)[-4000:]
                if not got.is_set() and b"frame=" in buf:
                    self.t0 = time.time()
                    got.set()
            tail.append(buf.decode("utf-8", "replace"))
        threading.Thread(target=rd, daemon=True).start()
        if got.wait(8):
            self.parts.append(out)
            return True
        try:
            self.p.kill()
        except Exception:
            pass
        time.sleep(0.5)
        self.p = None
        self.err = "ffmpeg không quay được%s: %s" % (" vùng màn hình %s" % (reg,) if reg else "", (tail[-1] if tail else "")[-300:])
        return False

    def _end_part(self):
        if not self.p:
            return
        self.base += time.time() - (self.t0 or time.time())
        try:
            self.p.stdin.write(b"q")
            self.p.stdin.flush()
            self.p.wait(30)
        except Exception:
            try:
                self.p.kill()
            except Exception:
                pass
        self.p = None

    def pause(self):
        self._end_part()

    def resume(self):
        if self.on and not self.p:
            self._spawn(self.area)

    def now(self):
        return self.base + ((time.time() - (self.t0 or time.time())) if self.p else 0.0)

    def mark(self, text, audio=None):
        """Bắt đầu đoạn phụ đề mới (đoạn trước kết thúc tại đây). audio = file giọng đọc của đoạn (đã tạo sẵn)."""
        if not self.on:
            return
        t = self.now()
        if self.segs and self.segs[-1][1] is None:
            self.segs[-1][1] = t
        text = re.sub(r"\s+", " ", str(text or "")).strip()
        if text or audio:
            self.segs.append([t, None, text, audio])

    def _join(self):
        """Nối các đoạn quay (tạm dừng / quay tiếp) thành quay-tho.mkv."""
        parts = [x for x in self.parts if x.is_file() and x.stat().st_size > 1000]
        if not parts:
            return False
        if len(parts) == 1:
            shutil.move(str(parts[0]), str(self.raw))
            return True
        import subprocess
        (self.work / "doan.txt").write_text("".join("file '%s'\n" % x.name for x in parts), "utf-8")
        r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", "doan.txt", "-c", "copy",
                            self.raw.name], cwd=str(self.work), capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0 and self.raw.is_file():
            for x in parts:
                try:
                    x.unlink()
                except Exception:
                    pass
            return True
        shutil.move(str(parts[0]), str(self.raw))
        return True

    def stop(self, name):
        if not self.on:
            return None
        end = self.now()
        if self.segs and self.segs[-1][1] is None:
            self.segs[-1][1] = end
        self._end_part()
        self.on = False
        if not self._join() or self.raw.stat().st_size < 1000:
            self.err = "ffmpeg không ghi được video"
            return None
        segs = [s for s in self.segs if s[1] - s[0] >= 0.3]
        srt = self.work / "phu-de.srt"
        txt = [s for s in segs if s[2]]
        srt.write_text("".join("%d\n%s --> %s\n%s\n\n" % (i + 1, srt_time(s[0]), srt_time(s[1]), s[2]) for i, s in enumerate(txt)), "utf-8")
        (self.work / "video.json").write_text(json.dumps(dict(segments=[dict(start=round(s[0], 2), end=round(s[1], 2), text=s[2]) for s in segs]),
                                                         ensure_ascii=False, indent=1), "utf-8")
        self.out.mkdir(parents=True, exist_ok=True)
        dst = self.out / (safe_name(name) + ".mp4")
        k = 2
        while dst.exists():
            dst = self.out / ("%s (%d).mp4" % (safe_name(name), k))
            k += 1
        if any(s[3] for s in segs):
            voice = [(s[0], Path(s[3])) for s in segs if s[3]]
        else:
            voice = self.voice([s for s in txt]) if VCFG.get("voice") else []
        if self.finish(txt, voice, dst):
            try:
                if txt:
                    shutil.copy2(srt, dst.with_suffix(".srt"))
                self.raw.unlink()
            except Exception:
                pass
            return dst
        alt = dst.with_suffix(".mkv")
        shutil.copy2(self.raw, alt)
        return alt

    def voice(self, segs):
        """Đọc phụ đề bằng giọng tiếng Việt (edge-tts, cần mạng). Lỗi / thiếu thư viện → bỏ qua giọng đọc."""
        try:
            import asyncio
            import edge_tts
        except Exception:
            print("   (Chưa có thư viện edge-tts – bỏ qua giọng đọc. Cài: pip install edge-tts)")
            return []
        out = []
        for i, sg in enumerate(segs):
            a, x = sg[0], sg[2]
            f = self.work / ("doc-%02d.mp3" % (i + 1))
            try:
                asyncio.run(edge_tts.Communicate(x, VCFG.get("voiceName") or "vi-VN-HoaiMyNeural").save(str(f)))
                out.append((a, f))
            except Exception as e:
                print("   (Không tạo được giọng đọc: %s)" % e)
                return []
        return out

    def finish(self, segs, voice, dst):
        """Ghép phụ đề cứng (+ giọng đọc) vào video. Không được thì phụ đề mềm, cuối cùng là video thô."""
        import subprocess
        ff = ffmpeg_exe()
        style = "FontName=Arial,FontSize=%d,PrimaryColour=&H00FFFFFF,BackColour=&H50000000,BorderStyle=4,Outline=0,Shadow=0,MarginV=24" % int(VCFG.get("fontSize", 20))
        enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        tries = []
        if segs:
            vf = "subtitles=phu-de.srt:charenc=UTF-8:force_style='%s'" % style
            if voice:
                ins, fc = [], ["[0:v]%s[v]" % vf]
                for i, (a, f) in enumerate(voice):
                    ins += ["-i", str(f)]
                    ms = int(a * 1000)
                    fc.append("[%d:a]adelay=%d|%d[a%d]" % (i + 1, ms, ms, i))
                fc.append("%samix=inputs=%d:normalize=0[a]" % ("".join("[a%d]" % i for i in range(len(voice))), len(voice)))
                tries.append(["-i", self.raw.name] + ins + ["-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]"] + enc + ["-c:a", "aac", "-b:a", "128k"])
            tries.append(["-i", self.raw.name, "-vf", vf] + enc)
            tries.append(["-i", self.raw.name, "-i", "phu-de.srt", "-map", "0:v", "-map", "1", "-c:v", "copy", "-c:s", "mov_text", "-movflags", "+faststart"])
        tries.append(["-i", self.raw.name, "-c:v", "copy", "-movflags", "+faststart"])
        for a in tries:
            try:
                r = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y"] + a + [str(dst)], cwd=str(self.work), capture_output=True,
                                   timeout=1800, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if r.returncode == 0 and dst.is_file() and dst.stat().st_size > 1000:
                    return True
                self.err = (r.stderr or b"").decode("utf-8", "replace")[-300:]
            except Exception as e:
                self.err = str(e)
        return False


def video_dir(module):
    d = VCFG.get("dir")
    base = Path(os.path.expandvars(d)) if d else ([x for x in update_dirs() if x != BASE] or [BASE])[-1] / "AQ-Video-HDSD"
    return base / safe_name(module or "KHAC", 40)


def video_name(sc):
    v = sc.get("video") or {}
    if v.get("name"):                                  # kịch bản video (trang Video HDSD): thư mục + tên file có sẵn
        return v.get("module") or sc.get("module") or "KHAC", v["name"]
    mod = VCFG.get("module") or sc.get("module") or "KHAC"
    m = re.search(r"(\d+)\s*$", sc.get("code", ""))
    leaf = (menu_segs(sc.get("menu", "")) or [""])[-1] or sc.get("title", "") or sc.get("code", "")
    return mod, "%s_%s_%s" % (mod, m.group(1) if m else sc.get("code", ""), leaf)


def speak_all(texts, work):
    """Kịch bản video: tạo trước giọng đọc từng bước (edge-tts) + đo độ dài – bước giữ đủ lâu, không chồng tiếng."""
    out = [None] * len(texts)
    if not any(str(t or "").strip() for t in texts):
        return out
    try:
        import asyncio
        import edge_tts
    except Exception:
        print("   (Chưa có thư viện edge-tts – video không có giọng đọc. Cài: pip install edge-tts)")
        return out
    import subprocess
    ff = ffmpeg_exe()
    for i, t in enumerate(texts):
        t = re.sub(r"\s+", " ", str(t or "")).strip()
        if not t:
            continue
        f = Path(work) / ("loi-%02d.mp3" % (i + 1))
        CAP.show("Đang tạo giọng đọc %d/%d…" % (i + 1, len(texts)), t[:80])
        try:
            asyncio.run(edge_tts.Communicate(t, VCFG.get("voiceName") or "vi-VN-HoaiMyNeural", rate=VCFG.get("voiceRate") or "+0%").save(str(f)))
        except Exception as e:
            print("   (Không tạo được giọng đọc: %s)" % e)
            return [None] * len(texts)
        dur = len(t) / 14.0
        try:
            r = subprocess.run([ff, "-hide_banner", "-i", str(f)], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            m = re.search(rb"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr or b"")
            if m:
                dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        except Exception:
            pass
        out[i] = (str(f), dur)
    return out


VOICES = []         # giọng đọc tạo sẵn cho từng bước của kịch bản video đang quay: (file, giây) | None


def cursor_window():
    """Cửa sổ dưới con trỏ chuột – kịch bản video không dùng Edusoft (web) quay màn hình người test đang để chuột."""
    try:
        import ctypes
        from ctypes import wintypes
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return ctypes.windll.user32.WindowFromPoint(pt)
    except Exception:
        return None


def vid_start(run):
    global VID, VOICES
    VID = None
    VOICES = []
    if not VIDEO_ON:
        return
    mod, _ = video_name(run.sc)
    rec = Recorder(run.dir, video_dir(mod))
    h = None
    try:
        h = (run.es.main or run.es.login).handle
    except Exception:
        pass
    if run.sc.get("kind") == "video":
        if not h:
            h = cursor_window()
        if VCFG.get("voice"):
            VOICES = speak_all(run.sc.get("voice") or [], run.dir)
    CAP.show("Đang bật quay video hướng dẫn…", "ffmpeg")
    if rec.start(h):
        VID = rec
        rec.mark((run.sc.get("video") or {}).get("intro") or run.sc.get("title") or run.sc.get("code"))
        run.say("Bắt đầu quay video hướng dẫn")
        time.sleep(float(VCFG.get("intro", 2.5)))           # giữ tiêu đề vài giây đầu video
    else:
        run.say("Không quay được video: %s" % rec.err)


def vid_mark(text, audio=None):
    if VID:
        VID.mark(text, audio)


def vid_stop(run):
    global VID
    rec, VID = VID, None
    if not rec:
        return
    time.sleep(1.5)
    CAP.show("Đang ghép phụ đề vào video…", "có thể mất vài phút")
    _, name = video_name(run.sc)
    try:
        p = rec.stop(name)
    except Exception as e:
        p, rec.err = None, str(e)
    if p:
        run.video_file = str(p)
        VIDEOS.append(p)
        run.say("Video hướng dẫn: %s%s" % (p, "" if p.suffix == ".mp4" else " (chưa ghép được phụ đề: %s)" % rec.err))
    else:
        run.say("Không lưu được video: %s" % rec.err)


VIDEOS = []


def record_only():
    """chay-test.bat --chi-quay: chỉ quay màn hình (không chạy kịch bản) – dùng cho phần web (Netweb) người dùng tự thao tác.
    Cửa sổ nhỏ "Đang quay" (không lọt vào video) có nút Dừng; video lưu vào AQ-Video-HDSD/<MODULE>/."""
    mod = VCFG.get("module") or "KHAC"
    work = BASE / "results" / ("quay-%s" % time.strftime("%Y%m%d-%H%M%S"))
    work.mkdir(parents=True, exist_ok=True)
    rec = Recorder(work, video_dir(mod))
    import tkinter as tk
    r = tk.Tk()
    r.title("AQ – quay màn hình")
    r.attributes("-topmost", True)
    r.geometry("+20+20")
    lab = tk.Label(r, text="Đang bật quay…", font=("Segoe UI", 11), padx=14, pady=8)
    lab.pack()
    ent = tk.Entry(r, width=36)
    ent.insert(0, "%s_%s" % (mod, time.strftime("%d%m-%H%M")))
    ent.pack(padx=14)
    st = {"t": None}

    def tick():
        if st["t"]:
            s = int(time.time() - st["t"])
            lab.config(text="● Đang quay %02d:%02d – thao tác trên màn hình, xong bấm Dừng" % (s // 60, s % 60))
        r.after(500, tick)

    def stop():
        b.config(state="disabled")
        lab.config(text="Đang lưu video…")
        r.update()
        p = rec.stop(ent.get())
        r.destroy()
        print("Video:", p or ("không lưu được – %s" % rec.err))
        if p:
            try:
                import subprocess
                subprocess.Popen(["explorer", "/select,", str(p)])
            except Exception:
                pass
    b = tk.Button(r, text="■ Dừng quay", command=stop, padx=12)
    b.pack(pady=8)
    r.update()
    exclude_from_capture(r)
    if not rec.start(None):
        con_show(True)
        print("Không quay được:", rec.err)
        r.destroy()
        input("Nhấn Enter để đóng…")
        return
    st["t"] = time.time()
    tick()
    r.protocol("WM_DELETE_WINDOW", stop)
    r.mainloop()


# ---------------------------------------------------------------- bí mật
def get_secret(kind, user, ask):
    key = "AQ-Autotest:" + kind
    if keyring:
        try:
            v = keyring.get_password(key, user)
            if v is not None:
                return v
        except Exception:
            pass
    con_show(True)
    v = getpass.getpass("   " + ask)
    if keyring and v:
        try:
            keyring.set_password(key, user, v)
            print("   (Đã lưu vào Windows Credential Manager – lần sau không hỏi lại. Xóa: chay-test.bat --quen-mat-khau)")
        except Exception:
            pass
    return v


def web_mk(host, ma, mk=None):
    """Mật khẩu tài khoản test web trong Windows Credential Manager; mk != None → lưu (và ghi tên máy chủ + mã vào web-tk.json để xoá được)."""
    if not (keyring and host and ma):
        return None
    try:
        if mk is None:
            return keyring.get_password("AQ-Autotest:web:" + host, ma)
        keyring.set_password("AQ-Autotest:web:" + host, ma, mk)
        f = BASE / "web-tk.json"
        ds = json.loads(f.read_text("utf-8")) if f.exists() else []
        if [host, ma] not in ds:
            f.write_text(json.dumps(ds + [[host, ma]], ensure_ascii=False), "utf-8")
    except Exception as e:
        print("(Không dùng được Windows Credential Manager: %s)" % type(e).__name__)
    return mk


WEB_THU = """<!doctype html><meta charset=utf-8><label for=m>Mã sinh viên</label><input id=m><button onclick="kq.textContent='Đã tìm '+m.value">Tìm</button><p id=kq></p>"""


def web_kiem():
    """Kiểm tra phần test web đã cài đủ: mở Edge / Chrome ẩn, gõ – bấm – đọc trên một trang giả nằm sẵn trong bộ test (không vào mạng). → (được không, chi tiết)"""
    w, cu = Web("http://127.0.0.1/", rieng=True), os.environ.get("AQ_WEB_AN")
    os.environ["AQ_WEB_AN"] = "1"
    try:
        w.start()
        w.page.set_content(WEB_THU)
        w.page.get_by_label("Mã sinh viên").fill("TEST_01")
        w.page.get_by_role("button", name="Tìm").click()
        kq = w.page.inner_text("#kq")
        if kq != "Đã tìm TEST_01":
            return False, "mở được trình duyệt nhưng thao tác thử sai: " + kq[:60]
        return True, "%s %s – gõ, bấm, đọc trang thử được" % (w.kenh, w.br.version)
    except Exception as e:
        return False, (str(e).splitlines() or [type(e).__name__])[0][:200]
    finally:
        os.environ.pop("AQ_WEB_AN")
        if cu is not None:
            os.environ["AQ_WEB_AN"] = cu
        try:
            w.dong()
        except Exception:
            pass


def web_dang_nhap():
    """aqrun.py --web-dang-nhap: kiểm tra đăng nhập Netweb. Nhận JSON qua stdin {url, tk:[{vai, ma, mk}]} (mật khẩu không nằm trên dòng lệnh),
    in tiến độ "TD <chữ>" và một dòng "KQ <json>" {vai: {ok, loi, ly_do, trang, anh}}. Đăng nhập được thì nhớ mật khẩu để test web tự dùng."""
    import base64
    a = json.loads(sys.stdin.readline() or "{}")
    kq = {}

    def td(t):
        print("TD " + t, flush=True)
    for tk in a.get("tk") or []:
        vai, ma, mk = tk.get("vai") or "sv", str(tk.get("ma") or "").strip(), str(tk.get("mk") or "")
        ten = "sinh viên" if vai == "sv" else "giảng viên"
        w, d = Web(a.get("url"), rieng=True), {}
        try:
            import importlib.util
            td("Mở trình duyệt – tài khoản %s" % ten if importlib.util.find_spec("playwright") else "Lần đầu dùng: đang cài thư viện test web (khoảng 1 phút)")
            w.start()
            w.mo("")
            td("Đang đăng nhập %s %s" % (ten, ma))
            d = w.dang_nhap(ma, mk, vai)
            if not d["ok"] and d.get("ly_do") in ("captcha", "sso") and not os.environ.get("AQ_WEB_AN"):
                td(d["loi"])
                if w.cho_nguoi():
                    d = {"ok": True, "loi": "", "tay": True}
            d["trang"], d["ban"] = w.page.title(), w.ban()
            anh = w.page.screenshot(type="jpeg", quality=60, mask=[w.page.locator("input[type=password],input[name=password]")])
            d["anh"] = "data:image/jpeg;base64," + base64.b64encode(anh).decode()
            if d["ok"] and not d.get("tay"):
                web_mk(w.host, ma, mk)
        except Exception as e:
            d = {"ok": False, "ly_do": "loi", "loi": (str(e).splitlines() or [type(e).__name__])[0].replace(mk or "\0", "***")[:240]}
        finally:
            w.dong()
        kq[vai] = d
    print("KQ " + json.dumps(kq, ensure_ascii=False), flush=True)


def ask_password(kind, user, reask=False):
    """Mật khẩu Edusoft: lấy từ Windows Credential Manager; chưa có (hoặc reask) thì hỏi 2 lần cho khớp."""
    key = "AQ-Autotest:" + kind
    if keyring and not reask:
        try:
            v = keyring.get_password(key, user)
            if v:
                print("   Dùng mật khẩu đã lưu cho %s (%d ký tự). Sai thì chạy quen-mat-khau.bat." % (user, len(v)))
                return v
        except Exception:
            pass
    con_show(True)
    for _ in range(3):
        a = getpass.getpass("   Mật khẩu Edusoft của tài khoản %s (môi trường test, gõ không hiện chữ): " % user)
        b = getpass.getpass("   Nhập lại mật khẩu để xác nhận: ")
        if a and a == b:
            print("   Mật khẩu có %d ký tự." % len(a))
            if keyring:
                try:
                    keyring.set_password(key, user, a)
                    print("   (Đã lưu vào Windows Credential Manager – lần sau không hỏi lại.)")
                except Exception:
                    pass
            return a
        print("   Hai lần nhập không khớp hoặc để trống – nhập lại.")
    return ""


def forget():
    if keyring:
        for kind, user in (("edusoft", CFG.get("account", "")), ("obs", (CFG.get("obs") or {}).get("host", "localhost"))):
            try:
                keyring.delete_password("AQ-Autotest:" + kind, user)
            except Exception:
                pass
        try:
            f = BASE / "web-tk.json"
            for host, ma in json.loads(f.read_text("utf-8")) if f.exists() else []:
                try:
                    keyring.delete_password("AQ-Autotest:web:" + host, ma)
                except Exception:
                    pass
            f.unlink(missing_ok=True)
        except Exception:
            pass
        try:
            cf = json.loads((BASE / "csdl.json").read_text("utf-8"))
            keyring.delete_password("AQ-Autotest:csdl:%s/%s" % (cf.get("server", ""), cf.get("db", "")), cf.get("user") or "")
        except Exception:
            pass
    print("Đã xóa mật khẩu đã lưu.")


# ---------------------------------------------------------------- kiểm tra cài đặt
def user_env(name):
    """Biến môi trường của người đang dùng máy. cai-dat.bat xin quyền admin nên truyền APPDATA /
    LOCALAPPDATA / USERPROFILE gốc qua AQ_USER_* (tài khoản admin khác có hồ sơ khác)."""
    return os.environ.get("AQ_USER_" + name) or os.environ.get(name) or ""


def claude_cfg_dirs():
    """Thư mục cấu hình Claude app (bản cài thường và bản Microsoft Store) của người dùng."""
    dirs = []
    ad, la = user_env("APPDATA"), user_env("LOCALAPPDATA")
    if ad and (Path(ad) / "Claude").is_dir():
        dirs.append(Path(ad) / "Claude")
    if la:
        dirs += [d for d in (Path(la) / "Packages").glob("Claude*/LocalCache/Roaming/Claude") if d.is_dir()]
        # bản Claude mới (12/2026) chuyển cấu hình ra %LOCALAPPDATA%\Claude-Data\<gói>, không đọc hai chỗ trên nữa
        dirs += [d for d in (Path(la) / "Claude-Data").glob("*claude_*") if d.is_dir()]
    return dirs


def ps(cmd, timeout=20):
    import subprocess
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "").strip()
    except Exception:
        return ""


def agent_running():
    try:
        import ctypes
        h = ctypes.windll.kernel32.OpenMutexW(0x00100000, False, "AQAutotestAgentMutex")
        if h:
            ctypes.windll.kernel32.CloseHandle(h)
            return True
    except Exception:
        pass
    return False


def diagnose():
    """In bảng kiểm tra cài đặt (cai-dat.bat gọi ở cuối; chạy tay: chay-test.bat --chan-doan) và lưu chan-doan.txt."""
    import importlib.util
    rows = []

    def add(st, name, detail=""):
        rows.append("%s %s%s" % ({"ok": "[ OK ]", "warn": "[ !! ]", "fail": "[LỖI]"}[st], name, (" – " + detail) if detail else ""))
        print(rows[-1])

    print()
    print("=== Kiểm tra cài đặt AQ Autotest – bộ test %s – %s ===" % (KIT_VERSION, datetime.datetime.now().strftime("%d/%m/%Y %H:%M")))
    base, tmp = str(BASE), (user_env("TEMP") or os.environ.get("TEMP") or "").lower()
    if (tmp and base.lower().startswith(tmp)) or ".zip" in base.lower():
        add("fail", "Thư mục bộ test", base + " là thư mục tạm / nằm trong file .zip – giải nén rồi chạy cai-dat.bat để cài vào thư mục cố định")
    else:
        add("ok", "Thư mục bộ test", base)
    add("ok", "Python", sys.executable)
    miss = [m for m in ("pywinauto", "PIL", "keyboard", "keyring", "openpyxl") if importlib.util.find_spec(m) is None]
    add("fail" if miss else "ok", "Thư viện", ("thiếu " + ", ".join(miss) + " – chạy lại cai-dat.bat, kiểm tra mạng") if miss else "đủ")
    exe = CFG.get("exe") or ""
    add("ok" if exe and Path(exe).exists() else "fail", "Edusoft.NET.exe",
        exe if exe and Path(exe).exists() else (exe or "chưa khai báo") + " – không thấy file; sửa đường dẫn ở bước 1 trên console rồi bấm Lưu")
    web_ok, web_ct = web_kiem()
    add("ok" if web_ok else "warn", "Test web (Playwright + Edge / Chrome)", web_ct)
    ff = ffmpeg_exe()
    add("ok" if ff else "warn", "ffmpeg (quay video hướng dẫn)", ff or "chưa có – chỉ cần khi quay video; bộ test tự cài bằng winget lần đầu quay")
    add("ok" if agent_running() else "warn", "AQ Autotest Agent",
        "đang chạy" if agent_running() else "chưa chạy – chạy lại cai-dat.bat (chọn Yes khi hỏi quyền admin)")
    try:
        bridge_diag(add)
    except Exception as e:
        add("warn", "Cầu nối Claude app", "không kiểm tra được: %s" % e)
    try:
        (BASE / "chan-doan.txt").write_text("\n".join(rows) + "\n", "utf-8")
    except Exception:
        pass
    return rows


# ---------------------------------------------------------------- dò giao diện
def dump():
    from pywinauto import Desktop
    wins = [w for w in Desktop(backend="uia").windows() if re.search(r"EduSoft", w.window_text(), re.I)]
    ds = cung_ban(CFG.get("exe") or "Edusoft.NET.exe")       # đang mở nhiều Edusoft: chỉ dò bản test đã khai báo
    wins = [w for w in wins if w.element_info.process_id in ds] or wins
    if not wins:
        print("Không thấy cửa sổ Edusoft nào đang mở. Hãy mở Edusoft (đúng bản cần test), vào màn hình cần dò rồi chạy lại.")
        return
    fn = BASE / ("dump-%s.txt" % datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    with open(fn, "w", encoding="utf-8") as f:
        for w in wins:
            f.write("=== %s ===\n" % w.window_text())
            for el in w.descendants():
                try:
                    if not el.is_visible():
                        continue
                    r = el.rectangle()
                    f.write("%-12s | %-40s | id=%s | %d,%d,%d,%d\n" % (el.element_info.control_type, el.window_text()[:80], el.element_info.automation_id, r.left, r.top, r.right, r.bottom))
                except Exception:
                    continue
    print("Đã ghi", fn, "— gửi file này cho Claude để viết lệnh tự động cho từng bước.")


# ---------------------------------------------------------------- tự cập nhật bộ test
def update_dirs():
    ds = [BASE, Path(os.path.expanduser("~")) / "Downloads"]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            v = winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]
            ds.append(Path(os.path.expandvars(v)))
    except Exception:
        pass
    out = []
    for d in ds:
        if d not in out and d.is_dir():
            out.append(d)
    return out


def pack_results(since):
    """Gói các lượt vừa chạy thành một file .zip trong thư mục Tải về – dùng khi console không nối thẳng
    máy chạy test: trên console bấm Nhập kết quả… và chọn file này."""
    import zipfile
    runs = [d for d in (BASE / "results").glob("*") if (d / "result.json").is_file() and (d / "result.json").stat().st_mtime >= since - 1]
    if not runs:
        return None
    ds = [d for d in update_dirs() if d != BASE]
    out = (ds[-1] if ds else BASE / "results") / ("AQ-ket-qua-%s.zip" % time.strftime("%y%m%d-%H%M%S"))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for d in runs:
            for f in d.rglob("*"):
                if f.is_file() and not (f.suffix.lower() in (".mp4", ".mkv") and f.stat().st_size > 20 * 1024 * 1024):
                    z.write(f, d.name + "/" + f.relative_to(d).as_posix())
        log = BASE / "nen-log.txt"                 # nhật ký chạy ẩn: có chỗ nào không bấm được thì xem được ngay (không có mật khẩu)
        if log.is_file() and log.stat().st_mtime >= since - 1:
            z.write(log, "nhat-ky-chay-an.txt")
    return out


def archive_cmd(f, tag):
    """Chuyển file lệnh đã dùng vào lenh-da-xu-ly/ với tên kèm thời gian (không bao giờ trùng tên)."""
    import shutil
    d = BASE / "lenh-da-xu-ly"
    d.mkdir(exist_ok=True)
    shutil.move(str(f), str(d / ("%s-%s-%s" % (datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f"), tag, f.name))))


def apply_update(path=None):
    """Áp dụng file aq-autotest-update*.json: `path` do Agent đưa (đã nhận sẵn), hoặc tìm bản mới nhất chưa áp dụng
    trong thư mục bộ test / Tải về (khi chạy chay-test.bat). Trả về True nếu đã cập nhật."""
    cands = []
    if path:
        cands = [Path(path)]
    else:
        for d in update_dirs():
            try:
                cands += [p for p in d.glob("aq-autotest-update*.json") if ".da-" not in p.name]
            except Exception:
                pass
    cands.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    stamp_f = BASE / ".update-stamp"
    last = stamp_f.read_text("utf-8").strip() if stamp_f.exists() else ""
    for f in cands:
        try:
            data = json.loads(f.read_text("utf-8"))
        except Exception:
            continue
        if data.get("format") != "aq-autotest-update/1":
            continue
        gen = str(data.get("generatedAt", ""))
        if gen and last and gen <= last:
            if not path:
                try:
                    archive_cmd(f, "da-ap-dung")
                except Exception:
                    pass
            continue
        files = data.get("files") or {}
        for name, content in files.items():
            name = name.replace("\\", "/")
            if ".." in name or name.startswith("/") or ":" in name:
                continue
            dest = BASE / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if name.lower().endswith(".bat"):
                dest.write_bytes(content.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
            elif name.lower().endswith(".txt"):
                dest.write_text("\ufeff" + content.lstrip("\ufeff"), "utf-8")
            else:
                dest.write_text(content, "utf-8")
        if data.get("replaceScenarios"):
            keep = {n.split("/")[-1] for n in files if n.startswith("scenarios/")}
            for old in (BASE / "scenarios").glob("*.json"):
                if old.name not in keep:
                    old.unlink()
        cfg = data.get("config") or {}
        if cfg:
            cur = load_cfg()
            cur.update(cfg)
            (BASE / "config.json").write_text(json.dumps(cur, ensure_ascii=False, indent=2), "utf-8")
        stamp_f.write_text(gen or now_iso(), "utf-8")
        # chạy tay (chay-test.bat) thì lệnh chạy đi kèm coi như đã dùng – Agent không chạy thêm lần nữa
        if not path:
            try:
                archive_cmd(f, "chay-tay" if data.get("run") else "da-ap-dung")
            except Exception:
                pass
        print("Đã cập nhật bộ test lên phiên bản %s (%d file) từ %s" % (data.get("kitVersion", "?"), len(files), f))
        return True
    return False


def unregister_claude_bridge():
    """Gỡ cầu nối "aq-autotest" đã đăng ký vào Claude app ở bản 2026.10.29-10 (nay console chạy trên
    localhost, server.py làm việc này trực tiếp). Chỉ xoá đúng mục của mình, giữ nguyên cấu hình khác."""
    if os.name != "nt":
        return []
    dirs = claude_cfg_dirs()
    done = []
    for d in dirs:
        f = d / "claude_desktop_config.json"
        try:
            if not f.exists():
                continue
            cur = json.loads(f.read_text("utf-8") or "{}")
            if "aq-autotest" not in (cur.get("mcpServers") or {}):
                continue
            del cur["mcpServers"]["aq-autotest"]
            f.write_text(json.dumps(cur, ensure_ascii=False, indent=2), "utf-8")
            done.append(str(f))
        except Exception:
            continue
    return done


def bridge_diag(add):
    add("ok", "Cầu nối Claude app", "không cần – console chạy trên localhost (server.py nối thẳng thư mục bộ test)")


# ---------------------------------------------------------------- chạy ẩn: không chiếm chuột, bàn phím của người dùng
# Edusoft và bộ test chạy trên một desktop riêng (CreateDesktop) – màn hình, chuột, phím của người dùng không bị đụng tới.
# Trên desktop đó phím / chuột thật không tới được, nên mọi thao tác gửi thẳng vào cửa sổ (PostMessage), giống cách AutoHotkey ControlSend.
#   Tiến trình ngoài (nen_ngoai): popup tiến trình + khung xem trực tiếp trên màn hình người dùng.
#   Tiến trình trong (nen_trong): chạy kịch bản; các hàm gõ / bấm / chụp của pywinauto được thay bằng lớp Nen nên mã kịch bản giữ nguyên.
# Hai bên nói chuyện qua cổng 127.0.0.1 có khoá ngẫu nhiên. Bước cần người làm: người test bấm / gõ ngay trong khung xem.
_W32 = None


def _w32():
    global _W32
    if _W32:
        return _W32
    import ctypes
    from ctypes import wintypes as W
    u32, k32, g32 = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.gdi32
    P = ctypes.c_void_p
    u32.CreateDesktopW.restype = P
    u32.CreateDesktopW.argtypes = [W.LPCWSTR, W.LPCWSTR, P, W.DWORD, W.DWORD, P]
    u32.CloseDesktop.argtypes = [P]
    u32.GetThreadDesktop.restype = P
    u32.GetThreadDesktop.argtypes = [W.DWORD]
    u32.OpenInputDesktop.restype = P
    u32.OpenInputDesktop.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    u32.GetUserObjectInformationW.argtypes = [P, ctypes.c_int, P, W.DWORD, ctypes.POINTER(W.DWORD)]
    u32.SendMessageTimeoutW.restype = P
    u32.SendMessageTimeoutW.argtypes = [W.HWND, W.UINT, P, P, W.UINT, W.UINT, ctypes.POINTER(P)]
    u32.PostMessageW.argtypes = [W.HWND, W.UINT, P, P]
    u32.GetDC.restype = P
    u32.GetDC.argtypes = [W.HWND]
    u32.ReleaseDC.argtypes = [W.HWND, P]
    u32.PrintWindow.argtypes = [W.HWND, P, W.UINT]
    u32.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
    u32.GetClientRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
    u32.VkKeyScanW.restype = ctypes.c_short
    u32.VkKeyScanW.argtypes = [ctypes.c_wchar]
    u32.MapVirtualKeyW.argtypes = [W.UINT, W.UINT]
    g32.CreateCompatibleDC.restype = P
    g32.CreateCompatibleDC.argtypes = [P]
    g32.CreateCompatibleBitmap.restype = P
    g32.CreateCompatibleBitmap.argtypes = [P, ctypes.c_int, ctypes.c_int]
    g32.SelectObject.restype = P
    g32.SelectObject.argtypes = [P, P]
    g32.DeleteObject.argtypes = [P]
    g32.DeleteDC.argtypes = [P]
    g32.GetDIBits.argtypes = [P, P, W.UINT, W.UINT, P, P, W.UINT]
    k32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
    k32.CloseHandle.argtypes = [W.HANDLE]
    k32.TerminateProcess.argtypes = [W.HANDLE, W.UINT]
    u32.IsWindowVisible.argtypes = [W.HWND]
    u32.IsIconic.argtypes = [W.HWND]
    _W32 = (ctypes, W, u32, k32, g32)
    return _W32


def pw_image(hwnd):
    """Ảnh một cửa sổ chụp bằng PrintWindow (chạy được cả khi cửa sổ nằm trên desktop không hiển thị).
    Trả về (ảnh PIL hoặc None, PrintWindow báo thành công, toạ độ cửa sổ)."""
    ctypes, W, u32, k32, g32 = _w32()
    from PIL import Image
    r = W.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0 or w > 8000 or h > 8000:
        return None, False, (r.left, r.top)
    sdc = u32.GetDC(None)
    mdc = g32.CreateCompatibleDC(sdc)
    bmp = g32.CreateCompatibleBitmap(sdc, w, h)
    old = g32.SelectObject(mdc, bmp)
    try:
        ok = bool(u32.PrintWindow(hwnd, mdc, 2))        # PW_RENDERFULLCONTENT
        bi = (ctypes.c_uint32 * 10)(40, w, (-h) & 0xFFFFFFFF, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)  # BITMAPINFOHEADER
        buf = ctypes.create_string_buffer(w * h * 4)
        g32.GetDIBits(mdc, bmp, 0, h, buf, bi, 0)
    finally:
        g32.SelectObject(mdc, old)
        g32.DeleteObject(bmp)
        g32.DeleteDC(mdc)
        u32.ReleaseDC(None, sdc)
    return Image.frombuffer("RGB", (w, h), buf.raw, "raw", "BGRX", 0, 1), ok, (r.left, r.top)


def viewer_place():
    """Chỗ đặt cửa sổ xem: màn hình phụ (nếu có, phóng to hết màn hình đó) – không thì góc phải dưới màn hình chính.
    Trả về (x, y, rộng, cao, có màn hình phụ)."""
    ctypes, W, u32, k32, g32 = _w32()

    class MI(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD)]

    PROC = ctypes.WINFUNCTYPE(W.BOOL, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(W.RECT), W.LPARAM)
    u32.EnumDisplayMonitors.argtypes = [ctypes.c_void_p, ctypes.c_void_p, PROC, W.LPARAM]
    u32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MI)]
    mons = []

    def cb(hm, hdc, rc, lp):
        mi = MI()
        mi.cbSize = ctypes.sizeof(mi)
        if u32.GetMonitorInfoW(hm, ctypes.byref(mi)):
            w = mi.rcWork
            mons.append((bool(mi.dwFlags & 1), w.left, w.top, w.right - w.left, w.bottom - w.top))
        return True

    u32.EnumDisplayMonitors(None, None, PROC(cb), 0)
    side = [m for m in mons if not m[0]]
    if side:
        _, x, y, w, h = max(side, key=lambda m: m[3] * m[4])
        return x, y, w, h, True
    _, x, y, w, h = (mons[0] if mons else (True, 0, 0, 1280, 800))
    vw, vh = min(1100, w * 6 // 10), min(660, h * 6 // 10)
    return x + w - vw - 16, y + h - vh - 48, vw, vh, False


def vung_lam_viec(x, y):
    """Vùng làm việc (trừ thanh taskbar) của màn hình chứa điểm (x, y) → (trái, trên, phải, dưới) | None nếu điểm nằm ngoài mọi màn hình."""
    try:
        ctypes, W, u32, k32, g32 = _w32()

        class MI(ctypes.Structure):
            _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD)]
        u32.MonitorFromPoint.argtypes, u32.MonitorFromPoint.restype = [W.POINT, W.DWORD], ctypes.c_void_p
        u32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        mi = MI()
        mi.cbSize = ctypes.sizeof(mi)
        h = u32.MonitorFromPoint(W.POINT(int(x), int(y)), 0)
        if h and u32.GetMonitorInfoW(h, ctypes.byref(mi)):
            r = mi.rcWork
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    return None


def dang_giu_chuot():
    try:
        u32 = _w32()[2]
        return bool((u32.GetAsyncKeyState(1) | u32.GetAsyncKeyState(2)) & 0x8000)
    except Exception:
        return False


def co_khung(rong, cao, tl_anh, truoc, dau, vung):
    """Cỡ khung xem sau khi người dùng kéo: giữ đúng tỉ lệ hình Edusoft để không thừa khoảng đen.
    rong, cao: vùng hình đang có; truoc: vùng hình trước khi kéo; dau: chiều cao dải trên; vung: (rộng, cao) lớn nhất được phép. → (rộng, cao) của vùng hình."""
    dw, dh = abs(rong - truoc[0]), abs(cao - truoc[1])
    if dw < 4 <= dh:                                           # chỉ kéo cạnh trên / dưới: chiều rộng theo chiều cao
        rong = cao * tl_anh
    elif dw >= 4 and dh >= 4:                                  # kéo góc: lấy cỡ lớn hơn trong hai chiều
        rong = max(rong, cao * tl_anh)
    rong = max(480, min(rong, vung[0], (vung[1] - dau) * tl_anh))
    return int(round(rong)), int(round(rong / tl_anh))


NEN = False                      # True trong tiến trình chạy trên desktop ẩn
VK = {"BACKSPACE": 8, "BS": 8, "TAB": 9, "ENTER": 13, "ESC": 27, "SPACE": 32, "PGUP": 33, "PGDN": 34, "END": 35, "HOME": 36, "LEFT": 37, "UP": 38,
      "RIGHT": 39, "DOWN": 40, "INS": 45, "INSERT": 45, "DELETE": 46, "DEL": 46}
VK.update({"F%d" % i: 111 + i for i in range(1, 13)})


def tach_phim(s, with_spaces=False):
    """"^+e", "%{DOWN}", "{END}{BACKSPACE 3}abc" → [(ký tự | None, mã phím | None, {ctrl, shift, alt})] – cú pháp send_keys của pywinauto."""
    out, mod, i = [], set(), 0
    while i < len(s):
        c = s[i]
        i += 1
        if c in "^+%":
            mod.add({"^": "ctrl", "+": "shift", "%": "alt"}[c])
            continue
        n, ch, vk = 1, None, None
        if c == "{":
            j = s.index("}", i + 1)
            ten = s[i:j]
            i = j + 1
            if " " in ten.strip() and ten.strip():
                ten, n = ten.rsplit(None, 1)
                n = int(n)
            if ten.upper() in VK:
                vk = VK[ten.upper()]
            else:
                ch = ten
        elif c == "~" or c == "\n":
            vk = 13
        elif c == " " and not with_spaces:
            continue
        else:
            ch = c
        out += [(ch, vk, frozenset(mod))] * n
        mod = set()
    return out


class Nen:
    """Gõ / bấm / chụp bằng thông điệp cửa sổ. Không dùng SendInput, SetCursorPos, SetForegroundWindow."""
    PHU = re.compile(r"^(button|menuitem|tabitem|treeitem|hyperlink|checkbox|splitbutton|radiobutton)$", re.I)      # loại được thử lại bằng UI Automation
    GHI = re.compile(r"lưu|xóa|xoá|cập nhật|thực hiện|đồng bộ|thêm|import|chuyển|duyệt|khóa|khoá", re.I)            # nút đổi dữ liệu: chỉ bấm một lần
    u = None
    khung = None                 # khung đỏ quanh phần tử vừa thao tác, chỉ vẽ trên khung xem
    ghi = []                     # cách thao tác khác thường, đưa vào báo cáo kiểm tra

    @classmethod
    def nap(cls):
        if cls.u:
            return cls.u
        import ctypes
        from ctypes import wintypes as W
        u = ctypes.WinDLL("user32", use_last_error=True)      # bản riêng: khai báo kiểu ở đây không đụng ctypes.windll dùng chung

        class GUI(ctypes.Structure):
            _fields_ = [("cbSize", W.DWORD), ("flags", W.DWORD), ("hwndActive", W.HWND), ("hwndFocus", W.HWND), ("hwndCapture", W.HWND),
                        ("hwndMenuOwner", W.HWND), ("hwndMoveSize", W.HWND), ("hwndCaret", W.HWND), ("rcCaret", W.RECT)]
        P, U = ctypes.c_ssize_t, ctypes.c_size_t
        for ten, kq, ts in (("PostMessageW", W.BOOL, [W.HWND, W.UINT, U, P]), ("SendMessageTimeoutW", P, [W.HWND, W.UINT, U, P, W.UINT, W.UINT, ctypes.c_void_p]),
                            ("GetAncestor", W.HWND, [W.HWND, W.UINT]), ("ChildWindowFromPointEx", W.HWND, [W.HWND, W.POINT, W.UINT]),
                            ("ScreenToClient", W.BOOL, [W.HWND, ctypes.POINTER(W.POINT)]), ("GetWindowRect", W.BOOL, [W.HWND, ctypes.POINTER(W.RECT)]),
                            ("IsWindowVisible", W.BOOL, [W.HWND]), ("IsWindowEnabled", W.BOOL, [W.HWND]), ("IsWindow", W.BOOL, [W.HWND]), ("IsIconic", W.BOOL, [W.HWND]),
                            ("IsChild", W.BOOL, [W.HWND, W.HWND]), ("SetFocus", W.HWND, [W.HWND]), ("GetWindowTextW", ctypes.c_int, [W.HWND, W.LPWSTR, ctypes.c_int]),
                            ("GetGUIThreadInfo", W.BOOL, [W.DWORD, ctypes.POINTER(GUI)]), ("GetWindowThreadProcessId", W.DWORD, [W.HWND, ctypes.POINTER(W.DWORD)]),
                            ("AttachThreadInput", W.BOOL, [W.DWORD, W.DWORD, W.BOOL]), ("GetKeyboardState", W.BOOL, [ctypes.c_void_p]),
                            ("SetKeyboardState", W.BOOL, [ctypes.c_void_p]), ("MapVirtualKeyW", W.UINT, [W.UINT, W.UINT]), ("VkKeyScanW", ctypes.c_short, [ctypes.c_wchar])):
            f = getattr(u, ten)
            f.restype, f.argtypes = kq, ts
        cls.ct, cls.W, cls.GUI, cls.u = ctypes, W, GUI, u
        cls.tid = ctypes.WinDLL("kernel32").GetCurrentThreadId
        return u

    # --- cửa sổ
    @classmethod
    def cua_so(cls):
        """[(handle, pid, luồng, (trái, trên, phải, dưới))] cửa sổ đang hiện trên desktop này, từ trên xuống; bỏ cửa sổ của chính bộ test."""
        u, W, ct, out = cls.nap(), cls.W, cls.ct, []

        def cb(h, _):
            if u.IsWindowVisible(h) and not u.IsIconic(h):
                pid, r = W.DWORD(), W.RECT()
                t = u.GetWindowThreadProcessId(h, ct.byref(pid))
                u.GetWindowRect(h, ct.byref(r))
                if pid.value != os.getpid() and r.right > r.left and r.bottom > r.top:
                    out.append((h, pid.value, t, (r.left, r.top, r.right, r.bottom)))
            return True
        u.EnumWindows(ct.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)(cb), 0)
        return out

    @classmethod
    def con_tro(cls, h=None):
        """Cửa sổ con đang giữ con trỏ bàn phím (của luồng chứa h, hoặc của cửa sổ trên cùng)."""
        u, ct = cls.nap(), cls.ct
        ts = [u.GetWindowThreadProcessId(h, None)] if h else []
        ts += [t for _, _, t, _ in cls.cua_so() if t not in ts]
        for t in ts:
            g = cls.GUI()
            g.cbSize = ct.sizeof(g)
            if u.GetGUIThreadInfo(t, ct.byref(g)) and (g.hwndFocus or g.hwndActive):
                return g.hwndFocus or g.hwndActive
        return None

    @classmethod
    def cho(cls, h, ms=3000):
        """Chờ cửa sổ xử lý xong việc vừa gửi. WM_NULL được trả lời giữa hai thông điệp trong hàng đợi, nên hỏi vài vòng. False = đang bận / treo."""
        u, ok = cls.nap(), True
        for _ in range(3):
            ok = bool(u.SendMessageTimeoutW(h, 0, 0, 0, 2, ms, None))
            if not ok:
                break
            time.sleep(0.01)
        return ok

    @classmethod
    def tai_diem(cls, x, y, goc=None):
        """Cửa sổ con trong cùng tại điểm màn hình (x, y), tính từ `goc` (mặc định: cửa sổ trên cùng chứa điểm đó)."""
        u, W, ct = cls.nap(), cls.W, cls.ct
        h = goc or next((h for h, _, _, r in cls.cua_so() if r[0] <= x < r[2] and r[1] <= y < r[3]), None)
        while h:
            p = W.POINT(int(x), int(y))
            u.ScreenToClient(h, ct.byref(p))
            c = u.ChildWindowFromPointEx(h, p, 1 | 4)          # bỏ cửa sổ ẩn, trong suốt
            if not c or c == h:
                break
            h = c
        return h

    # --- chuột
    @classmethod
    def bam(cls, x, y, double=False, right=False, goc=None):
        u, W, ct = cls.nap(), cls.W, cls.ct
        h = cls.tai_diem(x, y, goc)
        if not h:
            raise LookupError("Không có cửa sổ nào tại điểm bấm (%d, %d)" % (x, y))
        tren = u.GetAncestor(h, 2) or h
        if not u.IsWindowEnabled(tren):                        # người dùng thật cũng không bấm được: đang có hộp thoại chặn
            raise LookupError("Cửa sổ đang bị một hộp thoại chặn – không bấm được")
        p = W.POINT(int(x), int(y))
        u.ScreenToClient(h, ct.byref(p))
        lp = ((p.y & 0xFFFF) << 16) | (p.x & 0xFFFF)
        dn, up, db, mk = (0x204, 0x205, 0x206, 2) if right else (0x201, 0x202, 0x203, 1)
        # gửi liền một mạch: con trỏ thật không nằm ở đây nên Windows báo "chuột rời cửa sổ" ngay sau WM_MOUSEMOVE; nghỉ giữa chừng thì
        # thông báo đó chen vào giữa nhấn và nhả, thanh nút DevExpress coi là đã bỏ nút ra
        for m, w in [(0x200, 0), (dn, mk), (up, 0)] + ([(db, mk), (up, 0)] if double else []):
            u.PostMessageW(h, m, w, lp)
        return h

    @classmethod
    def lan(cls, x, y, nac):
        h = cls.tai_diem(x, y)
        if h:
            cls.u.PostMessageW(h, 0x20A, ((int(nac) * 120) & 0xFFFF) << 16, ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF))

    # --- phím
    @classmethod
    def phim(cls, keys, pause=0.0, with_spaces=False, h=None, **_):
        u, ct = cls.nap(), cls.ct
        for ch, vk, mod in tach_phim(str(keys), with_spaces):
            t = cls.con_tro(h)                                 # đọc lại từng phím: phím trước có thể đã chuyển ô / mở trình soạn của lưới
            if not t:
                raise LookupError("Không có ô nào đang nhận phím")
            if ch is not None and not mod:
                b = ch.encode("utf-16-le")
                for k in range(0, len(b), 2):                  # WM_CHAR: không qua bộ gõ Unikey; gửi đồng bộ để đúng thứ tự
                    u.SendMessageTimeoutW(t, 0x102, int.from_bytes(b[k:k + 2], "little"), 1, 2, 5000, None)
                continue                                       # đã gửi đồng bộ: không cần nghỉ giữa hai chữ
            if vk is None:
                s = u.VkKeyScanW(ch)
                vk = s & 0xFF
                if s & 0x100:
                    mod = mod | {"shift"}
            ma = u.MapVirtualKeyW(vk, 0) & 0xFF
            lp = 1 | (ma << 16) | ((1 << 24) if vk in range(33, 47) else 0)
            if vk in (8, 35, 36, 46) and not mod:              # xoá / đầu / cuối ô: đồng bộ. Post thì ký tự do Windows sinh ra xếp SAU chữ gõ tiếp → xoá mất chữ
                u.SendMessageTimeoutW(t, 0x100, vk, lp, 2, 5000, None)
                if vk == 8:
                    u.SendMessageTimeoutW(t, 0x102, 8, lp, 2, 5000, None)
                u.SendMessageTimeoutW(t, 0x101, vk, lp | (3 << 30), 2, 5000, None)
                continue
            alt = "alt" in mod and "ctrl" not in mod
            if alt:
                lp |= 1 << 29
            luong, goc = u.GetWindowThreadProcessId(t, None), None
            if mod:                                            # Ctrl / Shift / Alt: đặt trạng thái phím của đúng luồng Edusoft, không phải của máy
                u.AttachThreadInput(cls.tid(), luong, True)
                goc = ct.create_string_buffer(256)
                u.GetKeyboardState(goc)
                moi = ct.create_string_buffer(goc.raw, 256)
                for m, k in (("ctrl", (17, 162)), ("shift", (16, 160)), ("alt", (18, 164))):
                    if m in mod:
                        for x in k:
                            moi[x] = b"\x80"
                u.SetKeyboardState(moi)
            try:
                u.PostMessageW(t, 0x104 if alt else 0x100, vk, lp)
                u.PostMessageW(t, 0x105 if alt else 0x101, vk, lp | (3 << 30))
                cls.cho(t)
                if mod:
                    time.sleep(0.08)
            finally:
                if mod:
                    u.SetKeyboardState(goc)
                    u.AttachThreadInput(cls.tid(), luong, False)
            time.sleep(pause)
        t = cls.con_tro(h)
        if t:
            cls.cho(t)

    # --- con trỏ
    @classmethod
    def dat_con_tro(cls, h):
        u = cls.nap()
        t = u.GetWindowThreadProcessId(h, None)
        u.AttachThreadInput(cls.tid(), t, True)
        try:
            u.SetFocus(h)
        finally:
            u.AttachThreadInput(cls.tid(), t, False)
        cls.cho(h)

    @staticmethod
    def hwnd(el):
        """Cửa sổ Win32 của CHÍNH phần tử (None: phần tử vẽ trong cửa sổ cha, vd ô lưới, nút ribbon)."""
        try:
            return el.element_info.handle or None
        except Exception:
            return None

    @classmethod
    def goc(cls, el):
        e = el
        for _ in range(40):
            h = cls.hwnd(e) if e is not None else None
            if h:
                return h
            try:
                e = e.parent()
            except Exception:
                return None
        return None

    # --- thay hàm của pywinauto
    @classmethod
    def _dau(cls, goc):
        """Dấu vết giao diện để biết cú bấm có tác dụng: danh sách cửa sổ, ô giữ con trỏ, hình cửa sổ gốc."""
        import zlib
        cs, ct = [(h, r) for h, _, _, r in cls.cua_so()], cls.con_tro(goc)
        try:
            im = pw_image(goc)[0]
            hinh = zlib.crc32(im.tobytes()) if im is not None else 0
        except Exception:
            hinh = 0
        return cs, ct, hinh

    @classmethod
    def bam_el(cls, el, coords=(None, None), double=False, button="left", absolute=False, **_):
        u, r = cls.nap(), el.rectangle()
        cls.khung = ((r.left, r.top, r.right, r.bottom), time.time())
        x, y = coords if coords and coords[0] is not None else ((r.right - r.left) // 2, (r.bottom - r.top) // 2)
        if not absolute:
            x, y = r.left + x, r.top + y
        g = cls.goc(el)
        tren = (u.GetAncestor(g, 2) or g) if g else None
        try:
            loai, ten = el.element_info.control_type or "", nfc(el.window_text())
        except Exception:
            loai, ten = "", ""
        ghi = bool(cls.GHI.search(ten))
        thu = bool(cls.PHU.match(loai)) and button == "left"
        truoc = cls._dau(tren) if thu and tren else None

        def doi(cho=0.7, con_tro=True):
            """Giao diện đổi ra sao = cú bấm đã ăn (chuỗi rỗng: không đổi gì). con_tro=False: con trỏ nhảy chỗ khác chưa tính –
            gọi lệnh qua UI Automation tự chuyển con trỏ kể cả khi nút không làm gì."""
            end = time.time() + cho
            while True:
                if not u.IsWindow(tren):
                    return "cửa sổ đã đóng"
                if not dap_ung(tren, 600):
                    return "đang xử lý"
                nay = cls._dau(tren)
                if nay[0] != truoc[0]:
                    return "cửa sổ đổi"
                if con_tro and nay[1] != truoc[1]:
                    return "con trỏ đổi"
                if nay[2] != truoc[2]:
                    return "hình đổi"
                if time.time() > end:
                    return ""
                time.sleep(0.06)
        # nút vẽ trên thanh nút / ribbon DevExpress (không phải cửa sổ riêng): gọi thẳng lệnh của nút, không phụ thuộc chuột nằm đâu
        if truoc and not double and coords[0] is None and cls.NUT_VE.match(loai) and not cls.hwnd(el):
            t0, thay = time.time(), ""

            def an():                                          # màn hình đổi là biết ngay, khỏi đợi lệnh trả về
                nonlocal thay
                thay = doi(0, False)
                return thay
            loi, xong = cls.goi_lenh(el, "Mac dinh", 6 if ghi else 2, an)
            lau = time.time() - t0
            # gọi lệnh báo lỗi mà nút đổi dữ liệu: màn hình đã đổi nghĩa là lệnh vẫn chạy, bấm nữa là lưu / xóa hai lần
            thay = thay or ("" if loi and not ghi else doi(con_tro=False))
            if not thay and ghi and not xong:                  # lệnh đổi dữ liệu còn đang chạy: không bấm thêm
                thay = "lệnh chưa trả về"
            print("   (nút vẽ \"%s\": gọi lệnh %.2f giây, %s)" % (ten[:40], lau, loi or thay or "không thấy tác dụng → bấm chuột"))
            if thay:
                return
            truoc = cls._dau(tren)
        h = cls.bam(x, y, double=double, right=button == "right", goc=cls.hwnd(el) or tren)
        nhanh = cls.cho(tren or h)
        if not truoc or ghi or not nhanh or doi():             # nút đổi dữ liệu: không bấm thêm lần nào nữa
            return
        for pat in ("SelectionItem", "Invoke", "ExpandCollapse", "Toggle"):
            if double and pat == "SelectionItem":
                continue
            if not cls.goi_lenh(el, pat)[0]:
                cls.ghi.append("%s \"%s\": cửa sổ không nhận cú bấm, dùng UI Automation %s" % (loai, ten[:40], pat))
                return

    es = None                    # Edusoft bộ test đang giữ (tiến trình ẩn): mất liên lạc với bên ngoài thì phải đóng
    NUT_VE = re.compile(r"^(button|menuitem|splitbutton)$", re.I)

    @classmethod
    def goi_lenh(cls, el, pat="Invoke", cho=1.5, an=None):
        """Gọi lệnh UI Automation của phần tử ở luồng riêng (lệnh mở hộp thoại chỉ trả về khi hộp đóng) → (lý do lỗi hoặc "", lệnh đã trả về chưa).
        pat="Mac dinh": hành động mặc định của nút (thanh nút DevExpress), không có thì Invoke. `an()` đúng = thấy tác dụng rồi, khỏi chờ lệnh trả về."""
        loi, xong = [], []

        def chay():
            try:
                import comtypes
                comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
            except Exception:
                pass
            try:
                if pat == "Mac dinh":
                    try:
                        m = cls.mau_msaa(el)
                    except Exception:
                        m = None
                    m.DoDefaultAction() if m else el.iface_invoke.Invoke()      # gọi đúng một lệnh: lỗi khi đang chạy thì không gọi lệnh kia
                else:
                    {"Invoke": lambda: el.iface_invoke.Invoke(), "SelectionItem": lambda: el.iface_selection_item.Select(),
                     "ExpandCollapse": lambda: el.iface_expand_collapse.Expand(), "Toggle": lambda: el.iface_toggle.Toggle()}[pat]()
            except Exception as e:
                loi.append(str(e)[:120] or type(e).__name__)
            xong.append(1)
        t = threading.Thread(target=chay, daemon=True)
        t.start()
        end = time.time() + cho
        while t.is_alive() and time.time() < end:
            t.join(0.08)
            if an and an():
                break
        return (loi[0] if loi else ""), bool(xong)

    @classmethod
    def goi_nhanh(cls, el, pat):
        """Chọn thẻ / mở nhóm: thấy cửa sổ đổi là đi tiếp – trên desktop ẩn các lệnh này có tác dụng ngay nhưng 2–4 giây sau mới trả về.
        False = lệnh báo lỗi (để người gọi làm theo cách thường)."""
        g = cls.goc(el)
        tren = (cls.nap().GetAncestor(g, 2) or g) if g else None
        if not tren:
            return False
        cu = cls._dau(tren)

        def an():
            if not dap_ung(tren, 600):
                return False
            nay = cls._dau(tren)
            return nay[0] != cu[0] or nay[2] != cu[2]
        return not cls.goi_lenh(el, pat, 6, an)[0]

    @staticmethod
    def mau_msaa(el):
        """Hành động mặc định của nút (LegacyIAccessible) – đi thẳng vào nút vẽ trên thanh nút."""
        from pywinauto.uia_defines import IUIA
        m = IUIA().UIA_dll
        return el.element_info.element.GetCurrentPattern(10018).QueryInterface(m.IUIAutomationLegacyIAccessiblePattern)

    @classmethod
    def focus_el(cls, el):
        h = cls.hwnd(el)
        u = cls.nap()
        if h and u.GetAncestor(h, 2) == h:                     # cửa sổ cấp cao: trên desktop riêng không cần đưa lên trước
            return el
        if h:
            cls.dat_con_tro(h)
            if cls.co_con_tro(el):
                return el
        try:
            el.element_info.element.SetFocus()
        except Exception:
            pass
        if not cls.co_con_tro(el):
            r = el.rectangle()
            cls.bam((r.left + r.right) // 2, (r.top + r.bottom) // 2, goc=h or cls.goc(el))
            cls.cho(h or cls.goc(el))
        return el

    @classmethod
    def co_con_tro(cls, el):
        h = cls.hwnd(el)
        if h:
            f = cls.con_tro(h)
            return bool(f) and (f == h or bool(cls.u.IsChild(h, f)))
        try:
            return bool(el.element_info.element.CurrentHasKeyboardFocus)
        except Exception:
            return False

    @classmethod
    def chup(cls, bbox=None, *_, **__):
        """Thay ImageGrab.grab: ghép ảnh các cửa sổ trên desktop ẩn."""
        im, (x0, y0) = nen_hinh()
        if im is None:
            raise RuntimeError("không có cửa sổ nào để chụp")
        return im.crop((bbox[0] - x0, bbox[1] - y0, bbox[2] - x0, bbox[3] - y0)) if bbox else im

    @classmethod
    def gan(cls):
        """Thay các hàm nhập liệu của pywinauto trong tiến trình này."""
        global NEN, ImageGrab, ACTION_DELAY, TYPE_PAUSE, STEP_DELAY
        ACTION_DELAY, TYPE_PAUSE, STEP_DELAY = min(ACTION_DELAY, 0.05), 0, min(STEP_DELAY, 0.2)      # chạy ẩn: không cần chậm lại cho người xem
        cls.nap()
        try:
            cls.ct.WinDLL("winmm").timeBeginPeriod(1)          # mặc định mỗi lần nghỉ ngắn bị Windows làm tròn lên 15 ms
        except Exception:
            pass
        from pywinauto import mouse
        from pywinauto.base_wrapper import BaseWrapper
        from pywinauto.controls.uiawrapper import UIAWrapper
        pkb.send_keys = lambda keys, pause=0.02, with_spaces=False, **k: cls.phim(keys, pause, with_spaces)
        mouse.click = lambda button="left", coords=(0, 0): cls.bam(coords[0], coords[1], right=button == "right")
        mouse.double_click = lambda button="left", coords=(0, 0): cls.bam(coords[0], coords[1], double=True)
        mouse.move = lambda coords=(0, 0), **k: None
        mouse.scroll = lambda coords=(0, 0), wheel_dist=1: cls.lan(coords[0], coords[1], wheel_dist)
        for lop in (BaseWrapper, UIAWrapper):
            lop.click_input = lambda s, button="left", coords=(None, None), double=False, absolute=False, **k: cls.bam_el(s, coords, double, button, absolute)
            lop.double_click_input = lambda s, button="left", coords=(None, None): cls.bam_el(s, coords, True, button)
            lop.right_click_input = lambda s, coords=(None, None): cls.bam_el(s, coords, False, "right")
            lop.draw_outline = lambda s, *a, **k: cls.ve_khung(s)
        UIAWrapper.set_focus = lambda s: cls.focus_el(s)
        UIAWrapper.has_keyboard_focus = lambda s: cls.co_con_tro(s)

        class Chup:
            grab = staticmethod(cls.chup)
        ImageGrab = Chup
        NEN = True

    @classmethod
    def ve_khung(cls, el):
        r = el.rectangle()
        cls.khung = ((r.left, r.top, r.right, r.bottom), time.time())


def nen_hinh():
    """Ghép ảnh mọi cửa sổ đang hiện trên desktop ẩn, đúng chỗ và đúng thứ tự chồng → (ảnh PIL | None, (x0, y0))."""
    from PIL import Image
    shots = []
    for h, _, _, r in reversed(Nen.cua_so()):
        if r[2] - r[0] < 20 or r[3] - r[1] < 15:
            continue
        try:
            im = pw_image(h)[0]
        except Exception:
            im = None
        if im is not None:
            shots.append((im, r))
    if not shots:
        return None, (0, 0)
    x0, y0 = min(r[0] for _, r in shots), min(r[1] for _, r in shots)
    x1, y1 = max(r[2] for _, r in shots), max(r[3] for _, r in shots)
    can = Image.new("RGB", (min(x1 - x0, 6000), min(y1 - y0, 4000)), (40, 44, 52))
    for im, r in shots:
        can.paste(im, (r[0] - x0, r[1] - y0))
    return can, (x0, y0)


class CaptionXa:
    """CAP trong tiến trình chạy ẩn: mọi lời gọi chuyển sang popup thật trên màn hình người dùng."""
    root = True                   # có popup để hỏi (ở tiến trình ngoài)

    def __init__(self, conn):
        self.c, self.lk, self.st = conn, threading.Lock(), {}

    def goi(self, ten, *a):
        with self.lk:
            self.c.send_bytes(json.dumps({"f": ten, "a": a, "st": self._st()}, ensure_ascii=False, default=str).encode("utf-8"))
            return json.loads(self.c.recv_bytes().decode("utf-8")).get("kq")

    def _st(self):
        return {k: self.st[k] for k in ("srec", "arec") if k in self.st}

    def start(self, worker):
        worker()

    def show(self, title, sub=""):
        print("»", title, ("— " + sub) if sub else "")
        self.goi("show", title, sub)

    def begin(self, sc, srec, arec, texts=None):
        self.st.update(srec=srec, arec=arec)
        self.goi("begin", {k: sc.get(k) for k in ("code", "title", "menu", "steps", "altFlows")}, texts)

    def finish(self):
        self.goi("finish")

    def at(self, kind, idx, text):
        self.goi("at", kind, idx, text)

    def ask(self, kind, label, payload):
        return self.goi("ask", kind, label, payload)

    def hidden(self, on):
        pass                      # popup nằm ở desktop khác, không bao giờ che Edusoft

    def slide(self, *a, **k):
        return False

    def unslide(self):
        pass


# ---------------------------------------------------------------- giữ Edusoft mở sẵn giữa các lượt chạy ẩn
# Mở và đăng nhập Edusoft thật mất hơn một phút. Chạy ẩn xong, Edusoft của bộ test được dọn sạch màn hình và để mở (trên desktop ẩn của nó);
# lượt sau bám lại. edusoft-san.json: ai đổi được tên file thì người đó giữ quyền (lượt mới dùng lại, hoặc tiến trình canh đóng khi hết giờ).
SAN, SAN_DONG, SAN_TOI_DA = "edusoft-san.json", "dong-edusoft.txt", 3 * 3600


def giu_phut():
    """Để mở bao nhiêu phút sau lượt chạy (0 = đóng ngay như trước)."""
    if CFG.get("giuEdusoft") is False:
        return 0
    try:
        return max(0.0, min(120.0, float(CFG.get("giuPhut") or 30)))
    except (TypeError, ValueError):
        return 30


def tien_trinh(pid, dong=False):
    """(đường dẫn exe, lúc tạo) của tiến trình đang chạy, không còn chạy → None. Lúc tạo để không nhầm khi Windows cấp lại số pid."""
    import ctypes
    from ctypes import wintypes as W
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype, k.OpenProcess.argtypes = W.HANDLE, [W.DWORD, W.BOOL, W.DWORD]
    k.CloseHandle.argtypes, k.TerminateProcess.argtypes = [W.HANDLE], [W.HANDLE, W.UINT]
    k.GetExitCodeProcess.argtypes = [W.HANDLE, ctypes.POINTER(W.DWORD)]
    k.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
    k.GetProcessTimes.argtypes = [W.HANDLE] + [ctypes.POINTER(W.FILETIME)] * 4
    h = k.OpenProcess(0x1001 if dong else 0x1000, False, int(pid))
    if not h:
        return None
    try:
        ma, b, n, t = W.DWORD(), ctypes.create_unicode_buffer(1024), W.DWORD(1024), [W.FILETIME() for _ in range(4)]
        if not k.GetExitCodeProcess(h, ctypes.byref(ma)) or ma.value != 259 or not k.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(n)) \
                or not k.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
            return None
        if dong:
            k.TerminateProcess(h, 1)
        return b.value, (t[0].dwHighDateTime << 32) + t[0].dwLowDateTime
    finally:
        k.CloseHandle(h)


def cung_file(a, b):
    chuan = lambda p: os.path.normcase(os.path.realpath(str(p)))
    return chuan(a) == chuan(b)


def ban_exe(exe):
    st = os.stat(exe)
    return "%d-%d" % (st.st_mtime_ns, st.st_size)


def con_san(d):
    """Tiến trình ghi trong `d` còn sống và đúng là Edusoft bộ test đã mở."""
    try:
        t = tien_trinh(d["pid"])
        return bool(t and t[1] == d["tao"] and cung_file(t[0], d["exe"]))
    except Exception:
        return False


def dong_pid(d):
    if con_san(d):
        try:
            tien_trinh(d["pid"], dong=True)
            end = time.time() + 3
            while con_san(d) and time.time() < end:
                time.sleep(0.1)
        except Exception:
            pass


def nhan_san():
    """Giành Edusoft đang mở sẵn: đổi tên file là việc chỉ một bên làm được. → nội dung | None."""
    r = BASE / ("edusoft-san-%d.tmp" % os.getpid())
    try:
        os.replace(BASE / SAN, r)
        d = json.loads(r.read_text("utf-8"))
    except Exception:
        d = None
    try:
        r.unlink()
    except OSError:
        pass
    return d if isinstance(d, dict) and d.get("pid") else None


def dong_san():
    d = nhan_san()
    if d:
        dong_pid(d)


def lay_san(codes):
    """Edusoft mở sẵn dùng được cho lượt này → thông tin của nó; không hợp thì đóng luôn, trả None."""
    d = nhan_san()
    if not d:
        return None
    try:
        nay = time.time()
        ly = ("đã tắt chế độ giữ mở sẵn" if not giu_phut() else "lượt này kiểm tra chính việc đăng nhập" if {"CHUNG-001", "KIEM-AN"} & {str(c).upper() for c in codes}
              else "Edusoft đó đã đóng" if not con_san(d) else "đổi đường dẫn Edusoft" if not cung_file(d["exe"], CFG["exe"]) else "đổi tài khoản test" if d["tk"] != CFG["account"]
              else "file Edusoft đã cập nhật" if d["ban"] != ban_exe(CFG["exe"]) else "hết giờ giữ" if nay > d["den"] else "mở đã quá lâu" if nay - d["mo"] > SAN_TOI_DA else "")
    except Exception as e:
        ly = str(e)
    if not ly:
        return d
    print("Edusoft đang mở sẵn: không dùng lại (%s)" % ly)
    dong_pid(d)
    return None


def giu_san(es, mo):
    """Lượt chạy ẩn vừa xong, Edusoft đã sạch: ghi thông tin để lượt sau dùng lại. → số phút giữ."""
    import secrets
    t, ph = tien_trinh(es.pid()), giu_phut()
    if not t:
        raise RuntimeError("Edusoft đã đóng")
    tam = BASE / (SAN + ".tmp")
    tam.write_text(json.dumps({"ma": secrets.token_hex(8), "pid": es.pid(), "tao": t[1], "exe": CFG["exe"], "tk": CFG["account"], "ban": ban_exe(CFG["exe"]),
                               "ds": os.environ.get("AQ_NEN_DS", ""), "mo": mo, "den": time.time() + ph * 60, "phienBan": es.version}), "utf-8")
    os.replace(tam, BASE / SAN)
    return ph


def canh_san():
    """aqrun.py --canh-san: ngồi canh Edusoft đang để mở; hết giờ, người dùng bấm Đóng ngay hoặc tắt chế độ này thì đóng. Lượt mới nhận rồi thì thôi."""
    def doc():
        return json.loads((BASE / SAN).read_text("utf-8"))
    try:
        d = doc()
    except Exception:
        return
    while True:
        time.sleep(2)
        try:
            if doc()["ma"] != d["ma"]:
                return
        except FileNotFoundError:
            return
        except Exception:
            continue
        try:
            cf = json.loads((BASE / "config.json").read_text("utf-8-sig"))
        except Exception:
            cf = {}
        if time.time() < d["den"] and con_san(d) and not (BASE / SAN_DONG).exists() and cf.get("giuEdusoft") is not False and cf.get("chayNen") is not False:
            continue
        x = nhan_san()
        if x:
            dong_pid(x)
        try:
            (BASE / SAN_DONG).unlink()
        except OSError:
            pass
        return


class GhiGio:
    """Nhật ký chạy ẩn: đầu mỗi dòng là số giây kể từ lúc bắt đầu, để thấy chậm ở đâu."""
    def __init__(self, f):
        self.f, self.t0, self.dau, self.thut = f, time.time(), True, ""

    def write(self, x):
        for d in x.splitlines(True):
            if self.dau and not d.strip():                     # phần thụt đầu dòng: để sau số giây
                self.thut = "" if d.endswith("\n") else self.thut + d
                continue
            if self.dau:
                self.f.write("%6.1f  %s" % (time.time() - self.t0, self.thut))
            self.f.write(d)
            self.dau, self.thut = d.endswith("\n"), ""
        return len(x)

    def __getattr__(self, ten):
        return getattr(self.f, ten)


def nen_trong():
    """Phần đầu tiến trình chạy trên desktop ẩn: nối về tiến trình ngoài, thay hàm nhập liệu, gửi hình cho khung xem.
    → (hàm lấy mật khẩu, hàm báo kết quả). Mật khẩu đi qua kết nối nội bộ có khoá, không lên dòng lệnh / file."""
    global CAP
    from multiprocessing.connection import Client
    sys.stdout = sys.stderr = GhiGio(open(BASE / "nen-log.txt", "w", encoding="utf-8", buffering=1))
    dc, khoa = ("127.0.0.1", int(os.environ["AQ_NEN_CONG"])), bytes.fromhex(os.environ.pop("AQ_NEN_KHOA"))
    goi, hinh = Client(dc, authkey=khoa), Client(dc, authkey=khoa)
    Nen.gan()
    CAP = CaptionXa(goi)

    def gui():
        import io, zlib
        from PIL import ImageDraw
        cu = None
        while True:
            t = time.time()
            try:
                im, xy = nen_hinh()
                if im is not None:
                    k = Nen.khung
                    if k and t - k[1] < 1.5:
                        ImageDraw.Draw(im).rectangle([k[0][0] - xy[0], k[0][1] - xy[1], k[0][2] - xy[0], k[0][3] - xy[1]], outline=(214, 40, 40), width=3)
                    dau = zlib.crc32(im.tobytes())
                    if dau != cu:                              # hình không đổi thì khỏi nén, khỏi gửi
                        cu, b = dau, io.BytesIO()
                        im.save(b, "JPEG", quality=78)
                        hinh.send_bytes(json.dumps(xy).encode() + b"\n" + b.getvalue())
            except (OSError, EOFError):
                return
            except Exception:
                pass
            time.sleep(max(0.2, 4 * (time.time() - t)))          # Edusoft phải tự vẽ từng hình: không lấy quá 1/5 thời gian của nó

    def nhan():
        while True:
            try:
                m = json.loads(hinh.recv_bytes().decode("utf-8"))
            except (OSError, EOFError):                        # tiến trình ngoài đã đóng → dừng luôn, không để Edusoft chạy ngầm mà không ai canh
                if Nen.es is not None:
                    threading.Timer(5, os._exit, [3]).start()      # đóng không được cũng phải thoát
                    Nen.es.kill()
                os._exit(3)
            try:
                if m["k"] == "dung":
                    DUNG.set()
                elif m["k"] == "chuot":
                    Nen.bam(m["x"], m["y"], double=m.get("d"), right=m.get("r"))
                elif m["k"] == "lan":
                    Nen.lan(m["x"], m["y"], m["n"])
                else:
                    Nen.phim(m["p"], with_spaces=True)
            except Exception as e:
                print("(khung xem: %s)" % e)
    for f in (gui, nhan):
        threading.Thread(target=f, daemon=True).start()
    return lambda: CAP.goi("mk"), lambda kq: CAP.goi("xong", kq, Nen.ghi)


class KhungXem:
    """Khung xem trực tiếp Edusoft đang chạy ẩn. Lúc máy tự chạy: chỉ xem. Lúc cần người làm: bấm, gõ ngay trong khung."""
    def __init__(self, tk, root, gui):
        self.tk, self.gui, self.anh, self.xy, self.tl, self.tay = tk, gui, None, (0, 0), 1.0, False
        self.truoc = cua_so_truoc()
        w = self.w = tk.Toplevel(root)
        w.withdraw()
        w.title("AQ Autotest – Edusoft đang chạy ẩn")
        w.configure(bg="#14161c")
        self.im, self.le, self.hen, self.hen_ve, self.tl_anh = None, (0, 0), None, None, 0
        x, y, rong, cao, phu = viewer_place()
        y = y if phu else 40
        nho = self.nho = self.doc_cho()                        # cỡ và chỗ người dùng đã kéo lần trước
        if nho:
            x, y, rong, cao = nho["x"], nho["y"], nho["w"], nho["h"]
        self.vua_san = phu and not nho                         # đang phủ kín màn hình phụ: không cần ôm theo hình
        w.geometry("%dx%d+%d+%d" % (rong, cao, x, y))
        w.minsize(480, 280)
        dau = self.dau = tk.Frame(w)
        dau.pack(fill="x")
        self.b_dung = CAP.nut_dung(dau, "#3a2028", "#ff9a9a")
        self.b_dung.pack(side="right", fill="y")
        self.l = tk.Label(dau, anchor="w", font=("Segoe UI", 10), padx=10, pady=5)
        self.l.pack(side="left", fill="x", expand=True)
        self.p = tk.Label(w, bg="#14161c", fg="#8a93a6", text="Đang mở Edusoft…", font=("Segoe UI", 11), anchor="center", bd=0, padx=0, pady=0)
        self.p.pack(fill="both", expand=True)
        w.protocol("WM_DELETE_WINDOW", w.iconify)              # đóng = thu nhỏ, lượt test vẫn chạy
        self.p.bind("<Button-1>", lambda e: self.chuot(e))
        self.p.bind("<Double-Button-1>", lambda e: self.chuot(e, d=True))
        self.p.bind("<Button-3>", lambda e: self.chuot(e, r=True))
        self.p.bind("<MouseWheel>", lambda e: self.chuot(e, n=1 if e.delta > 0 else -1))
        w.bind("<Key>", self.go)
        self.che_do(False)
        w.update_idletasks()
        w.deiconify()
        if nho and nho.get("phong"):
            try:
                w.state("zoomed")
            except Exception:
                pass
        w.update_idletasks()
        self.dat, self.cu = w.geometry(), (self.p.winfo_width(), self.p.winfo_height())
        self.p.bind("<Configure>", lambda e: self.ve_sau())
        w.bind("<Configure>", lambda e: self.keo_sau() if e.widget is w else None)
        tra_cua_so(self.truoc)

    # ---------- cỡ khung: hình luôn đầy khung người dùng kéo, nhớ cho lần chạy sau
    FILE_CHO, RONG_CHINH = "khung-xem.json", 900

    def doc_cho(self):
        try:
            d = json.loads((BASE / self.FILE_CHO).read_text("utf-8"))
            x, y, w, h = (int(d[k]) for k in "xywh")
            if w < 480 or h < 280 or not vung_lam_viec(x + w // 2, y + 10):      # màn hình đó không còn cắm nữa
                return None
            return dict(x=x, y=y, w=w, h=h, phong=bool(d.get("phong")))
        except Exception:
            return None

    def ghi_cho(self):
        try:
            st = self.w.state()
            if st not in ("normal", "zoomed"):
                return
            if st == "normal":
                w, h, x, y = (int(v) for v in re.match(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$", self.w.geometry()).groups())
                self.nho = dict(x=x, y=y, w=w, h=h, phong=False)
            elif self.nho:
                self.nho["phong"] = True
            else:
                return
            (BASE / self.FILE_CHO).write_text(json.dumps(self.nho), "utf-8")
        except Exception:
            pass

    def ve_sau(self):
        if self.hen_ve is None:
            self.hen_ve = self.w.after(30, self.ve)

    def keo_sau(self):
        if self.hen is not None:
            self.w.after_cancel(self.hen)
        self.hen = self.w.after(250, self.keo_xong)

    def keo_xong(self):
        """Người dùng vừa kéo / dời / phóng to khung (đợi thả chuột rồi mới chỉnh)."""
        self.hen = None
        if dang_giu_chuot():
            return self.keo_sau()
        if self.w.geometry() == self.dat:
            return
        if self.w.state() == "normal" and (self.p.winfo_width(), self.p.winfo_height()) != self.cu:
            self.vua_san = False
            self.om_hinh()
        self.dat = self.w.geometry()
        self.ghi_cho()

    def om_hinh(self):
        """Chỉnh chiều còn lại của khung cho vừa khít hình Edusoft, không tràn khỏi màn hình đang đứng."""
        if not self.tl_anh or self.w.state() != "normal":
            return
        pw, ph = self.p.winfo_width(), self.p.winfo_height()
        dau, x, y = self.w.winfo_height() - ph, self.w.winfo_x(), self.w.winfo_y()
        tieu_de = max(0, self.w.winfo_rooty() - y)             # thanh tiêu đề của Windows
        v = vung_lam_viec(x + pw // 2, y + 10) or (0, 0, self.w.winfo_screenwidth(), self.w.winfo_screenheight())
        r, c = co_khung(pw, ph, self.tl_anh, self.cu, dau + tieu_de + 8, (v[2] - v[0], v[3] - v[1]))
        x, y = max(v[0], min(x, v[2] - r)), max(v[1], min(y, v[3] - c - dau - tieu_de - 8))
        self.w.geometry("%dx%d+%d+%d" % (r, c + dau, x, y))
        self.w.update_idletasks()
        self.cu, self.dat = (r, c), "%dx%d+%d+%d" % (r, c + dau, x, y)

    def che_do(self, tay):
        self.tay = tay
        self.l.config(text="Đến lượt bạn: bấm và gõ ngay trong khung này, xong chọn kết quả ở popup" if tay else "Máy đang tự chạy – chuột và bàn phím của bạn vẫn dùng bình thường",
                      bg="#8a5a00" if tay else "#1f2230", fg="#ffffff")
        if tay:
            self.truoc = cua_so_truoc()
            self.w.deiconify()
            self.w.lift()
        else:
            tra_cua_so(self.truoc)

    def hinh(self, xy, jpg):
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(jpg))
        im.load()
        self.im, self.xy = im, xy
        if im.width >= self.RONG_CHINH:                                    # cửa sổ chính (hộp đăng nhập nhỏ thì không chỉnh khung theo)
            tl = im.width / im.height
            if abs(tl - (self.tl_anh or 9)) > 0.03 * tl:
                self.tl_anh = tl
                if not self.vua_san and not self.tay and self.hen is None and not dang_giu_chuot():
                    self.cu = (self.p.winfo_width() + 9, self.p.winfo_height())       # giữ chiều rộng, chỉnh chiều cao
                    self.om_hinh()
        self.ve()

    def ve(self):
        """Vẽ hình mới nhất đầy khung (giữ tỉ lệ, đặt giữa). Gọi cả khi người dùng đang kéo, không đợi hình mới."""
        from PIL import Image, ImageTk
        if self.hen_ve is not None:
            self.w.after_cancel(self.hen_ve)
            self.hen_ve = None
        im = self.im
        if im is None:
            return
        pw, ph = max(self.p.winfo_width(), 60), max(self.p.winfo_height(), 60)
        self.tl = min(pw / im.width, ph / im.height, 1.5)      # hộp nhỏ không phóng quá 1,5 lần cho khỏi nhoè
        r, c = max(1, int(im.width * self.tl)), max(1, int(im.height * self.tl))
        self.le = ((pw - r) // 2, (ph - c) // 2)
        if (r, c) != im.size:
            im = im.resize((r, c), Image.LANCZOS)
        self.anh = ImageTk.PhotoImage(im)
        self.p.config(image=self.anh, text="")

    def chuot(self, e, d=False, r=False, n=0):
        self.w.focus_set()
        if not self.tay or self.im is None:
            return
        x, y = int((e.x - self.le[0]) / self.tl), int((e.y - self.le[1]) / self.tl)
        if not (0 <= x < self.im.width and 0 <= y < self.im.height):          # bấm ra ngoài hình
            return
        x, y = x + self.xy[0], y + self.xy[1]
        self.gui({"k": "lan", "x": x, "y": y, "n": n} if n else {"k": "chuot", "x": x, "y": y, "d": d, "r": r})

    def go(self, e):
        if not self.tay:
            return
        ten = {"BackSpace": "{BACKSPACE}", "Return": "{ENTER}", "Tab": "{TAB}", "Delete": "{DELETE}", "Left": "{LEFT}", "Right": "{RIGHT}", "Up": "{UP}",
               "Down": "{DOWN}", "Home": "{HOME}", "End": "{END}", "Prior": "{PGUP}", "Next": "{PGDN}"}.get(e.keysym)
        if not ten and re.match(r"^F\d{1,2}$", e.keysym):
            ten = "{%s}" % e.keysym if e.keysym not in ("F8", "F9", "F10") else None      # F8–F10 là Đạt / Lỗi / Bỏ qua của popup
        if not ten and e.state & 4 and len(e.keysym) == 1:
            ten = "^" + e.keysym.lower()
        if not ten and e.char and e.char.isprintable():
            ten = esc_keys(e.char)
        if ten:
            self.gui({"k": "phim", "p": ten})


def nen_mo(ds, args, env):
    """CreateProcess trên desktop `ds`. → handle tiến trình."""
    import subprocess
    ctypes, W, u32, k32, g32 = _w32()

    class SI(ctypes.Structure):
        _fields_ = [("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR), ("lpTitle", W.LPWSTR),
                    ("dwX", W.DWORD), ("dwY", W.DWORD), ("dwXSize", W.DWORD), ("dwYSize", W.DWORD),
                    ("dwXCountChars", W.DWORD), ("dwYCountChars", W.DWORD), ("dwFillAttribute", W.DWORD),
                    ("dwFlags", W.DWORD), ("wShowWindow", W.WORD), ("cbReserved2", W.WORD),
                    ("lpReserved2", ctypes.c_void_p), ("hStdInput", W.HANDLE), ("hStdOutput", W.HANDLE), ("hStdError", W.HANDLE)]

    class PI(ctypes.Structure):
        _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE), ("dwProcessId", W.DWORD), ("dwThreadId", W.DWORD)]
    si, pi = SI(), PI()
    si.cb, si.lpDesktop = ctypes.sizeof(si), "WinSta0\\" + ds
    khoi = ctypes.create_unicode_buffer("".join("%s=%s\0" % kv for kv in sorted(env.items(), key=lambda x: x[0].upper())) + "\0")
    k32.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, W.BOOL, W.DWORD, ctypes.c_void_p, W.LPCWSTR,
                                   ctypes.POINTER(SI), ctypes.POINTER(PI)]
    if not k32.CreateProcessW(None, ctypes.create_unicode_buffer(subprocess.list2cmdline(args)), None, None, False, 0x08000400,     # không cửa sổ, khối biến môi trường Unicode
                              khoi, str(BASE), ctypes.byref(si), ctypes.byref(pi)):
        raise OSError("mã lỗi Windows %d" % k32.GetLastError())
    k32.CloseHandle(pi.hThread)
    return pi.hProcess


def nen_ngoai(codes, pw):
    """Tạo desktop ẩn, chạy bộ test trên đó, hiện popup + khung xem trên màn hình người dùng. → [(mã, kết quả)]."""
    from multiprocessing.connection import Listener
    import secrets
    ctypes, W, u32, k32, g32 = _w32()
    san, khoa = lay_san(codes), secrets.token_bytes(24)
    ten = san["ds"] if san and san.get("ds") else "AQTest%d-%d" % (os.getpid(), time.time())
    hd = u32.CreateDesktopW(ten, None, None, 0, 0x10000000, None)       # đã có desktop tên này (Edusoft đang mở sẵn trên đó) thì mở lại nó
    if not hd and san:
        dong_pid(san)
        san, ten = None, "AQTest%d-%d" % (os.getpid(), time.time())
        hd = u32.CreateDesktopW(ten, None, None, 0, 0x10000000, None)
    if not hd:
        raise OSError("Không tạo được desktop ẩn (mã lỗi Windows %d)" % k32.GetLastError())
    kq, sv = [], Listener(("127.0.0.1", 0), authkey=khoa)

    def lam():
        if CAP.root is None:                                   # không có popup thì không hỏi được người test
            kq.append(("CHẠY ẨN", "error: máy thiếu tkinter – chưa chạy ẩn được"))
            return
        khung = []
        env = dict(os.environ, AQ_UPDATED="1", AQ_NEN_CONG=str(sv.address[1]), AQ_NEN_KHOA=khoa.hex(), PYTHONIOENCODING="utf-8", AQ_NEN_DS=ten, AQ_NEN_SAN=json.dumps(san) if san else "")
        p = nen_mo(ten, [sys.executable, str(Path(__file__).resolve()), "--nen-trong"] + codes, env)
        chet = threading.Event()

        def canh():                                            # tiến trình trong chết trước khi nối: đóng cổng để accept() thoát
            k32.WaitForSingleObject(p, 0xFFFFFFFF)
            chet.set()
            sv.close()
        threading.Thread(target=canh, daemon=True).start()
        try:
            goi, hinh = sv.accept(), sv.accept()
        except Exception:
            raise RuntimeError("Bộ test chạy ẩn không khởi động được – xem nen-log.txt")
        lk = threading.Lock()

        def gui(m):
            with lk:
                try:
                    hinh.send_bytes(json.dumps(m, ensure_ascii=False).encode("utf-8"))
                except OSError:
                    pass
        if CAP.root is not None:
            CAP.bao_dung = lambda: gui({"k": "dung"})
            if DUNG.is_set():                                  # bấm Dừng khi bộ test ẩn còn đang khởi động
                CAP.bao_dung()
            CAP.q.put(("__call__", lambda: khung.append(KhungXem(CAP.tk, CAP.root, gui))))

        def nhan_hinh():
            while True:
                try:
                    dau, jpg = hinh.recv_bytes().split(b"\n", 1)
                except (OSError, EOFError):
                    return
                if khung:
                    CAP.q.put(("__call__", lambda d=json.loads(dau), j=jpg: khung[0].hinh(d, j)))
        threading.Thread(target=nhan_hinh, daemon=True).start()

        def tay(on):
            if khung:
                CAP.q.put(("__call__", lambda: khung[0].che_do(on)))
        try:
            while True:
                m = json.loads(goi.recv_bytes().decode("utf-8"))
                f, a, tl = m["f"], m["a"], None
                for k, v in (m.get("st") or {}).items():
                    CAP.st[k] = v
                if f == "mk":
                    tl = pw
                elif f == "mk_lai":
                    tl = hoi_mk_lai(CFG["account"], a[0])
                elif f == "xong":
                    kq.extend((x[0], x[1]) for x in a[0])
                    for g in a[1]:
                        print("  ·", g)
                elif f == "begin":
                    CAP.begin(a[0], CAP.st.get("srec") or [], CAP.st.get("arec") or [], a[1])
                elif f == "ask":
                    tay(True)
                    try:
                        tl = CAP.ask(*a)
                    finally:
                        tay(False)
                elif f in ("show", "finish", "at"):
                    getattr(CAP, f)(*a)
                goi.send_bytes(json.dumps({"kq": tl}, ensure_ascii=False).encode("utf-8"))
                if f == "xong":
                    break
        except (EOFError, OSError):
            pass
        if not kq:
            kq.append(("CHẠY ẨN", "error: bộ test dừng giữa chừng – xem nen-log.txt"))
        if k32.WaitForSingleObject(p, 15000):
            k32.TerminateProcess(p, 1)
        k32.CloseHandle(p)
        time.sleep(2)
    CAP.nhe = True
    try:
        CAP.start(lam)
    finally:
        CAP.nhe, CAP.bao_dung = False, None
        sv.close()
        try:                                                   # Edusoft được để mở cho lượt sau: phải có người canh, không thì đóng
            if json.loads((BASE / SAN).read_text("utf-8")).get("ds") == ten:
                k32.CloseHandle(nen_mo(ten, [sys.executable, str(Path(__file__).resolve()), "--canh-san"], dict(os.environ, AQ_UPDATED="1")))
        except FileNotFoundError:
            pass
        except Exception as e:
            print("(không canh được Edusoft đang mở sẵn: %s – đóng)" % e)
            dong_san()
        u32.CloseDesktop(hd)
        try:
            log = (BASE / "nen-log.txt").read_text("utf-8", errors="replace")
            print(log[-6000:])
        except Exception:
            pass
    return kq or [("CHẠY ẨN", "error: không khởi động được – xem nen-log.txt")]


KIEM_AN = {"id": "kiem-an", "code": "KIEM-AN", "title": "Kiểm tra chạy ẩn", "menu": "Sinh viên/ Sinh viên học kỳ/ Danh mục lớp", "scriptReady": True, "altFlows": [],
           "steps": ["Mở màn hình, chỉ xem", "Gõ vào ô lọc của lưới (không đổi dữ liệu)", "Tắt màn hình"]}


def chay_an(scs):
    """Lượt này có chạy ẩn không: console bật / tắt rõ ràng thì theo console, chưa chọn thì bật khi máy này đã kiểm tra đạt.
    Quay video, test web thì chạy như thường (video cần màn hình thật; trình duyệt test không dùng chuột thật)."""
    if os.name != "nt" or VIDEO_ON or any(
            s.get("noEdusoft") or s.get("kind") == "video" or any(str(c).startswith("web") for b in s.get("auto") or [] for c in (b if isinstance(b, list) else [b])) for s in scs):
        return False
    v = CFG.get("chayNen")
    if v is None:
        try:
            v = json.loads((BASE / "kiem-an.json").read_text("utf-8")).get("ok")
        except Exception:
            v = False
    return bool(v)


def kiem_an(menu):
    """chay-test.bat --thu-desktop-an: chạy ẩn thử trên Edusoft thật – đăng nhập, mở một màn hình, gõ ô lọc, tắt. Không thêm / sửa / xóa.
    Đạt thì ghi kiem-an.json để các lượt sau tự chạy ẩn."""
    sc = dict(KIEM_AN, menu=menu or KIEM_AN["menu"])
    ten = menu_segs(sc["menu"])[-1]
    sc["auto"] = [["menu: " + sc["menu"], "shot: buoc-1"], ["absent: ZZ99 @ Mã lớp|Mã SV", "shot: buoc-2"], ["close: " + ten]]
    (BASE / "scenarios").mkdir(exist_ok=True)
    f = BASE / "scenarios" / "KIEM-AN.json"
    f.write_text(json.dumps(sc, ensure_ascii=False, indent=1), "utf-8")
    t0 = time.time()
    try:
        kq = nen_ngoai(["KIEM-AN"], ask_password("edusoft", CFG["account"]))
    finally:
        f.unlink()
    ok = any(c == "KIEM-AN" and s == "pass" for c, s in kq)
    (BASE / "kiem-an.json").write_text(json.dumps({"ok": ok, "luc": now_iso(), "kit": KIT_VERSION, "ketQua": kq}, ensure_ascii=False, indent=1), "utf-8")
    print("Kiểm tra chạy ẩn:", "ĐẠT – từ giờ bộ test chạy ẩn, không chiếm chuột" if ok else "CHƯA ĐẠT – bộ test vẫn chạy trên màn hình như trước")
    finish_main(kq, t0)


_RUN_MUTEX = []


def run_mutex(hold):
    """Giữ mutex AQAutotestRunMutex trong lúc chạy test để Agent xếp hàng lệnh mới; nhả ra trước khi chờ "Nhấn Enter để đóng…"
    – cửa sổ test cũ còn mở không chặn lần bấm Chạy tiếp theo."""
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        if hold and not _RUN_MUTEX:
            k32.CreateMutexW.restype = ctypes.c_void_p
            h = k32.CreateMutexW(None, False, "AQAutotestRunMutex")
            if h:
                _RUN_MUTEX.append(h)
        elif not hold:
            while _RUN_MUTEX:
                k32.CloseHandle(ctypes.c_void_p(_RUN_MUTEX.pop()))
    except Exception:
        pass


def stop_run(msg):
    """Dừng lượt chạy vì thiếu cấu hình: in lý do, ghi loi-chay.txt (Agent đưa vào agent.log → console), chờ Enter."""
    print("\n" + msg)
    try:
        (BASE / "loi-chay.txt").write_text(stamp() + " · bộ test " + KIT_VERSION + "\n" + msg + "\n", "utf-8")
    except Exception:
        pass
    run_mutex(False)
    con_show(True)
    try:
        input("Nhấn Enter để đóng…")
    except Exception:
        pass
    sys.exit(2)


def main():
    args = [a for a in sys.argv[1:]]
    if "--canh-san" in args:                     # nen_ngoai mở: canh Edusoft đang để mở cho lượt sau
        canh_san()
        return
    if "--csdl-thu" in args:                     # app gọi: thử nối CSDL test để đối chiếu số liệu web
        csdl_thu()
        return
    if "--web-dang-nhap" in args:                # app gọi: kiểm tra đăng nhập Netweb (không cần quyền admin, không mở Edusoft)
        web_dang_nhap()
        return
    upd_file = None
    if "--file" in args:                       # Agent đưa đúng file lệnh vừa nhận
        k = args.index("--file")
        upd_file = args[k + 1] if k + 1 < len(args) else None
        del args[k:k + 2]
    if os.environ.get("AQ_UPDATED") != "1":
        try:
            if apply_update(upd_file):
                import subprocess
                env = dict(os.environ, AQ_UPDATED="1")
                sys.exit(subprocess.call([sys.executable, str(Path(__file__).resolve())] + args, env=env))
        except SystemExit:
            raise
        except Exception as e:
            print("(Không áp dụng được bản cập nhật: %s)" % e)
    print("AQ Autotest – bộ test phiên bản", KIT_VERSION)
    if "--dump" in args:
        dump()
        return
    if "--quen-mat-khau" in args:
        forget()
        ask_password("edusoft", CFG["account"], reask=True)
        input("Nhấn Enter để đóng…")
        return
    if "--chan-doan" in args:
        diagnose()
        return
    if any(a.lower() == "--chi-quay" for a in args):            # chỉ quay màn hình (phần web người dùng tự thao tác)
        record_only()
        return
    trong = "--nen-trong" in args                # tiến trình con chạy trên desktop ẩn (nen_ngoai mở)
    if trong:
        args.remove("--nen-trong")
        lay_mk, bao = nen_trong()
    if any(a.lower() == "--thu-desktop-an" for a in args):     # Agent bản cũ viết HOA mọi mã gửi kèm
        if not CFG.get("exe") or not CFG.get("account"):
            stop_run("Chưa có cấu hình Edusoft – khai báo ở Máy chạy thử → bước 1, bấm Lưu rồi thử lại.")
        run_mutex(True)
        kiem_an(CFG.get("menuKiemAn"))
        return
    try:
        unregister_claude_bridge()
    except Exception:
        pass
    if "--cap-nhat" in args:
        return
    if not trong:
        run_mutex(True)                             # báo cho Agent: đang có lượt test chạy (lệnh mới sẽ xếp hàng)
    want = set()
    for a in args:
        if a.lower().startswith("aqautotest:"):          # chạy từ nút trên AQ Autotest Console
            rest = re.sub(r"^aqautotest:/*", "", a, flags=re.I).strip("/")
            parts = [x for x in rest.split("/") if x]
            want |= {x.upper() for x in parts[1:]} if parts and parts[0].lower() == "run" else set()
        elif not a.startswith("-"):
            want.add(a.upper())
    files = sorted((BASE / "scenarios").glob("*.json"))
    scs = [json.loads(p.read_text("utf-8")) for p in files]
    scs = [s for s in scs if not want or s["code"].upper() in want]
    if not scs:
        stop_run("Không có kịch bản nào để chạy (thư mục scenarios trống) – bấm Chạy trên console để gửi kịch bản.")
    if all(s.get("noEdusoft") for s in scs):     # kịch bản video chỉ trên web / slide: không mở Edusoft
        con_show(False)
        summary = []
        t0 = time.time()

        def web_worker():
            es = Edusoft()
            for sc in scs:
                if DUNG.is_set() and summary:
                    summary.append((sc["code"], "chưa chạy – người test đã dừng"))
                    continue
                try:
                    summary.append((sc["code"], Run(sc, es).execute()))
                except Exception as e:
                    traceback.print_exc()
                    summary.append((sc["code"], "error: %s" % e))
            CAP.show("Xong %d kịch bản" % len(summary), " · ".join("%s %s" % x for x in summary)[:180])
            time.sleep(3)
        CAP.start(web_worker)
        return finish_main(summary, t0)
    if not CFG.get("exe") or not CFG.get("account"):
        stop_run("Chưa có cấu hình Edusoft (đường dẫn Edusoft.NET.exe, tài khoản test) – khai báo ở Máy chạy thử → bước 1,"
                 " bấm Lưu rồi Chạy lại.")
    if not Path(CFG["exe"]).is_file():
        stop_run("Không thấy file Edusoft: %s – sửa đường dẫn ở Máy chạy thử → bước 1 rồi Chạy lại." % CFG["exe"])
    print("AQ Autotest – %d kịch bản · %s" % (len(scs), CFG["exe"]))
    pw = lay_mk() if trong else ask_password("edusoft", CFG["account"])
    if not trong and chay_an(scs):
        con_show(False)
        t0 = time.time()
        return finish_main(nen_ngoai([s["code"] for s in scs], pw), t0)
    if not trong and os.name == "nt":
        dong_san()                          # chạy trên màn hình thường: không dùng lại Edusoft ở desktop ẩn, đóng nó để khỏi vướng cập nhật
    con_show(False)                         # ẩn cửa sổ đen: popup tiến trình đã hiện đủ; lỗi script thì hiện lại
    summary = []
    t0 = time.time()

    def worker():
        es = Edusoft()
        login_sc = [s for s in scs if s["code"].upper() == "CHUNG-001"]
        others = [s for s in scs if s["code"].upper() != "CHUNG-001"]
        logged, hong, tab0 = False, "", None
        mo = time.time()
        if trong:
            Nen.es = es
        san = json.loads(os.environ.pop("AQ_NEN_SAN", "") or "null") if trong else None
        try:
            if login_sc:
                st, logged = run_login_test(login_sc[0], es, CFG["account"], pw)
                summary.append(("CHUNG-001", st))
            elif others:
                if san and es.dung_lai(san):
                    mo = san["mo"]
                else:
                    mo = time.time()
                    es.start_and_login(CFG["account"], pw)
                logged = True
            if trong and logged and es.main is not None:
                tab0 = es.cac_tab()
        except DungTest:                    # dừng khi còn đang mở Edusoft: kịch bản vẫn ghi kết quả "đã dừng" (Run tự bỏ qua mọi bước)
            print("Người test dừng test khi đang mở Edusoft")
        except Exception as e:
            traceback.print_exc()
            hong = str(e)
            summary.append(("CHUNG-001", "error: %s" % e))
        for sc in others:
            if DUNG.is_set() and summary:
                summary.append((sc["code"], "chưa chạy – người test đã dừng"))
                continue
            try:
                r = Run(sc, es)
                r.dang_nhap_lai = lambda: es.start_and_login(CFG["account"], pw)
                if not logged and not sc.get("noEdusoft") and not DUNG.is_set():      # vẫn ghi kết quả để console hiện lý do
                    r.abort, r.vi_sao = True, "Chưa chạy: " + (hong or "chưa đăng nhập được Edusoft")
                    f = r.shot("khong-dang-nhap-duoc")
                    if f and r.steps:
                        r.steps[0]["shots"].append(f)
                summary.append((sc["code"], r.execute()))
            except (Exception, DungTest) as e:
                traceback.print_exc()
                summary.append((sc["code"], "error: %s" % e))
        giu = 0
        if tab0 is not None and giu_phut() and not DUNG.is_set() and not any(str(k).startswith("error") for _, k in summary) and "KIEM-AN" not in {s["code"].upper() for s in scs}:
            try:
                ly = es.don_sach(tab0)
                if not ly:
                    giu = giu_san(es, mo)
                    Nen.es = None
                    print("Để Edusoft mở sẵn %d phút cho lượt sau" % giu)
            except (Exception, DungTest) as e:
                ly = str(e) or "người test dừng"
            if not giu:
                print("Không để Edusoft mở sẵn: " + ly)
        if not giu and (NEN or (others and (logged or DUNG.is_set()) and CFG.get("closeAfter", True))):
            es.kill()                       # chạy ẩn: không đóng thì Edusoft còn chạy ngầm, người dùng không thấy để tắt
        CAP.show("Xong %d kịch bản" % len(summary), (" · ".join("%s %s" % x for x in summary))[:180] + (" · Edusoft để mở sẵn %d phút" % giu if giu else ""))
        time.sleep(1.5 if NEN else 4)

    CAP.start(worker)
    if trong:
        bao(summary)                        # tiến trình ngoài gói kết quả, mở thư mục
        return
    finish_main(summary, t0)


def finish_main(summary, t0):
    print("\nKẾT QUẢ:")
    for c, s in summary:
        print("  %-10s %s" % (c, s))
    print("\nThư mục kết quả:", BASE / "results")
    zp = None
    try:
        zp = pack_results(t0)
    except Exception as e:
        print("(Không gói được file kết quả: %s)" % e)
    if zp:
        print("File kết quả:", zp)
        print("Console chưa nối thẳng máy này? Vào AQ Autotest Console → Máy chạy thử → \"Nhập kết quả…\" và chọn file trên.")
    else:
        print("Vào AQ Autotest Console → Máy chạy thử → \"Nhập kết quả…\" và chọn thư mục results.")
    for v in VIDEOS:
        print("Video hướng dẫn:", v)
    if CFG.get("openResults", True):
        try:
            if VIDEOS:
                import subprocess
                subprocess.Popen(["explorer", "/select,", str(VIDEOS[-1])])
            elif zp:
                import subprocess
                subprocess.Popen(["explorer", "/select,", str(zp)])
            else:
                os.startfile(str(BASE / "results"))
        except Exception:
            pass
    run_mutex(False)
    crashed = [c for c, st in summary if str(st).startswith("error")]
    if crashed:                             # lỗi script (không phải kịch bản không đạt): hiện cửa sổ để đọc / chụp gửi Claude
        con_show(True)
        print("\nLỗi script ở: %s – đọc chi tiết phía trên (chụp màn hình gửi Claude nếu cần)." % ", ".join(crashed))
        try:
            input("Nhấn Enter để đóng…")
        except Exception:
            pass
    else:                                   # chạy xong: tự đóng (kết quả đã ở popup, file .zip và console)
        print("\nXong – cửa sổ tự đóng.")
        time.sleep(2)


if __name__ == "__main__":
    try:
        main()
    except (SystemExit, KeyboardInterrupt):
        raise
    except BaseException:                      # lỗi bất ngờ: không để cửa sổ test tắt liền – in lỗi, ghi loi-chay.txt cho Agent/console
        tb = traceback.format_exc()
        print(tb)
        try:
            (BASE / "loi-chay.txt").write_text(stamp() + " · bộ test " + KIT_VERSION + "\n" + tb, "utf-8")
        except Exception:
            pass
        try:
            run_mutex(False)
        except Exception:
            pass
        if not any(a in sys.argv for a in ("--cap-nhat", "--chan-doan", "--nen-trong")):
            con_show(True)
            try:
                input("Có lỗi – chụp màn hình gửi Claude. Nhấn Enter để đóng…")
            except Exception:
                pass
        sys.exit(1)
