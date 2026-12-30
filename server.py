# -*- coding: utf-8 -*-
"""
AQ Autotest Console – bản chạy trên máy (localhost).

    python server.py            # mở http://localhost:8787
    python server.py --port 9000 --no-browser
    python server.py --public --host 0.0.0.0 --data D:\\du-lieu --local D:\\rieng   # chạy trên server có domain

Chế độ --public (server công ty, thường do aq-console-server.py khởi động): bắt đăng nhập (tài khoản ở
<local>/auth.json, lần đầu tạo admin và ghi mật khẩu vào <local>/mat-khau-admin-lan-dau.txt), nhận mọi tên miền,
tắt các công cụ /api/kit (server không phải máy chạy test – nút Chạy sẽ tải file lệnh về máy người bấm).

Chỉ dùng thư viện chuẩn của Python 3.8+. Server:
  * phục vụ giao diện console (web/index.html) – các file bộ test trong kit/ được nhúng
    vào trang lúc phục vụ, sửa kit/*.py là trang thấy ngay;
  * thay "window.claude" của claude.ai bằng web/claude-shim.js: dữ liệu lưu ở data/
    (mỗi bản ghi một file JSON – đồng bộ giữa các máy bằng git), ảnh ở data/assets/;
  * làm luôn "cầu nối" tới thư mục bộ test trên máy này: nút Chạy ghi lệnh thẳng vào
    thư mục bộ test (AQ Autotest Agent nhận và chạy), kết quả đọc thẳng từ results\\.
Dữ liệu riêng của máy (cấu hình, mật khẩu Netweb nếu có) nằm ở local/ – KHÔNG đưa lên git.
"""
import json, os, re, sys, time, datetime, subprocess, uuid, base64, mimetypes, threading, webbrowser, argparse, shutil, hmac, hashlib, secrets, ssl
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from http.cookies import SimpleCookie

ROOT = Path(__file__).resolve().parent
WEB, KIT, DATA, LOCAL = ROOT / "web", ROOT / "kit", ROOT / "data", ROOT / "local"
ASSETS = DATA / "assets"
CFG_FILE = LOCAL / "config.json"
APP = None                                      # app AQ Auto Test (desktop/, Electron, đặt AQ_APP_HOME): bắt đăng nhập, báo phiên bản
if os.environ.get("AQ_APP_HOME"):
    sys.path.insert(0, str(ROOT))               # Python nhúng không tự thêm thư mục script vào sys.path
    import app_update as APP
try:
    import kb_graph, mcp_server                 # bản đồ nghiệp vụ từ ghi chú kb/ + MCP cho Claude Desktop (aq_mcp.py)
except ImportError:                             # bản server cũ chưa có 2 file này
    kb_graph = mcp_server = None
MCP = {"token": None, "uid": None}             # uid: người đăng nhập gần nhất trên app – Claude Desktop làm việc thay người này
DEFAULT_USER = "u_L8VJITzyuU54eIqCAl0PKQ"     # người dùng trên console claude.ai (giữ nguyên để dữ liệu cũ khớp)
SEG = re.compile(r"^[A-Za-z0-9_\-.~:@+]{1,200}$")
RUN_ID = re.compile(r"^sc-[a-z0-9][a-z0-9-]{3,80}$")
FILE_NAME = re.compile(r"^[^\\/:*?\"<>|]{1,120}$")
KIT_BLOCKS = {"kit-aqrun": "aqrun.py", "kit-agent": "aq-agent.py", "kit-caidat": "cai-dat.bat", "kit-chaytest": "chay-test.bat",
              "kit-quenmk": "quen-mat-khau.bat", "kit-huongdan": "HUONG-DAN.txt"}
LOCK = threading.Lock()
REV = {"n": 0}
MODE = {"public": False, "auth": False, "https": False, "base": ""}  # auth: bắt đăng nhập (--public hoặc app AQ Auto Test)     # base: đường dẫn con khi chạy dưới IIS, vd /aqautotest
CUR = threading.local()                         # người dùng của yêu cầu đang xử lý (chế độ --public)
# biểu tượng cửa sổ app (Edge/Chrome chế độ --app lấy favicon làm icon cửa sổ)
APP_ICON = ('<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' viewBox=\'0 0 64 64\'%3E'
            '%3Crect width=\'64\' height=\'64\' rx=\'14\' fill=\'%236d28d9\'/%3E%3Ctext x=\'32\' y=\'43\' font-family=\'Arial\' '
            'font-weight=\'bold\' font-size=\'28\' fill=\'white\' text-anchor=\'middle\'%3EAQ%3C/text%3E%3C/svg%3E">')


# ------------------------------------------------------------------ cấu hình máy
def load_cfg():
    cfg = {"port": 8787, "kitDir": "", "userId": DEFAULT_USER, "userName": os.environ.get("USERNAME", "") or "Tôi"}
    try:
        cfg.update(json.loads(CFG_FILE.read_text("utf-8")))
    except Exception:
        pass
    return cfg


def save_cfg(cfg):
    LOCAL.mkdir(parents=True, exist_ok=True)
    CFG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")


CFG = load_cfg()


# ------------------------------------------------------------------ kho dữ liệu JSON
def col_dir(path):
    segs = [s for s in str(path or "").split("/") if s]
    if not segs or len(segs) % 2 == 0 or not all(SEG.match(s) and s not in (".", "..") for s in segs):
        raise ValueError("Đường dẫn collection không hợp lệ: %s" % path)
    if segs[0] == "data" and len(segs) >= 3 and segs[1] == "users":
        me = getattr(CUR, "uid", None) or CFG["userId"]
        if segs[2] == "me":
            segs[2] = me
        elif MODE["auth"] and segs[2] != me:
            raise ValueError("Không được đọc dữ liệu riêng của người khác")
        return LOCAL.joinpath(*segs)           # dữ liệu riêng từng người: chỉ ở máy này
    return DATA.joinpath(*segs)


def doc_file(path, doc_id):
    if not SEG.match(str(doc_id or "")) or doc_id in (".", ".."):
        raise ValueError("Mã bản ghi không hợp lệ")
    return col_dir(path) / (fname(doc_id) + ".json")


def fname(doc_id):          # Windows không cho ":" trong tên file
    return doc_id.replace("%", "%25").replace(":", "%3A")


def unfname(stem):
    return stem.replace("%3A", ":").replace("%25", "%")


def read_doc(f):
    try:
        return json.loads(f.read_text("utf-8"))
    except Exception:
        return None


def write_doc(f, data):
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", "utf-8")
    os.replace(tmp, f)
    REV["n"] += 1


def list_docs(path):
    d = col_dir(path)
    out = []
    if d.is_dir():
        for f in sorted(d.glob("*.json")):
            v = read_doc(f)
            if isinstance(v, dict):
                out.append({"id": unfname(f.stem), "data": v})
    return out


# ------------------------------------------------------------------ dữ liệu theo từng người dùng
# Bản ghi của các collection dưới đây thuộc một người (trường "owner" – server tự ghi, trang không đổi được). Người thường chỉ
# đọc / sửa bản ghi của mình (hoặc được giao); quản trị thấy hết. Collection khác (danh mục, máy, release, video…) dùng chung.
OWN_COLS = {"scenarios": (), "runs": ("runnerId",), "bugs": ("assigneeId",), "testPlans": (), "retests": ("assignedBy", "runnerId"),
            "retestDrafts": (), "caseAnalyses": ()}
OWN_FROM = ("owner", "createdBy", "assignedBy", "runnerId", "updatedBy")   # bản ghi cũ chưa có owner: suy ra từ người tạo


class Denied(Exception):
    pass


def cur_uid():
    return getattr(CUR, "uid", None) or CFG["userId"]


def is_admin():
    if not MODE["auth"]:                           # localhost một người dùng, không đăng nhập
        return True
    u = users().get(getattr(CUR, "uid", None) or "")
    return bool(u and u.get("admin"))


def own_col(path):
    c = str(path or "").strip("/").split("/")[0]
    return c if c in OWN_COLS else None


def owner_of(d):
    for k in OWN_FROM:
        if isinstance(d.get(k), str) and d[k]:
            return d[k]
    return None


def can_see(col, d):
    if not col or is_admin():
        return True
    me = cur_uid()
    return owner_of(d) == me or any(d.get(k) == me for k in OWN_COLS[col])


def my_docs(path):
    col = own_col(path)
    return [x for x in list_docs(path) if can_see(col, x["data"])]


def my_doc(path, doc_id):
    f = doc_file(path, doc_id)
    v = read_doc(f) if f.exists() else None
    return v if v is not None and can_see(own_col(path), v) else None


def my_case_doc(col, cid):
    """Bản ghi về case <cid> (caseAnalyses, retestDrafts) của người đang dùng; chưa có thì None."""
    me = cur_uid()
    for x in list_docs(col):
        if str(x["data"].get("caseId")) == str(cid) and owner_of(x["data"]) in (me, None):
            return x["data"]
    return None


def my_case_id(col, cid):
    """Hai người cùng làm một case thì mỗi người một bản ghi: c<case>, người sau là c<case>-<mã ngắn>."""
    me, base = cur_uid(), "c" + str(cid)
    f = doc_file(col, base)
    if not f.exists() or owner_of(read_doc(f) or {}) in (me, None):
        return base
    return base + "-" + hashlib.sha256(me.encode()).hexdigest()[:6]


def deny(cur):
    who = users().get(owner_of(cur) or "", {}) if MODE["auth"] else {}
    raise Denied("Dữ liệu này của %s – chỉ người đó hoặc quản trị sửa được." % (who.get("name") or who.get("login") or "người khác"))


def save_my(path, doc_id, data):
    """Ghi cả bản ghi, giữ đúng chủ. Gọi khi đang giữ LOCK."""
    col, f = own_col(path), doc_file(path, doc_id)
    if col and isinstance(data, dict):
        cur = read_doc(f) if f.exists() else None
        if cur is not None and not can_see(col, cur):
            deny(cur)
        want = data.get("owner") if is_admin() and data.get("owner") in ((users() if MODE["auth"] else {}) or {}) else None
        data = dict(data, owner=(owner_of(cur) if cur else None) or want or cur_uid())
    write_doc(f, data)


def user_stats():
    """Số bản ghi theo người – cho trang Người dùng (chỉ quản trị)."""
    out = {}
    for col in OWN_COLS:
        for x in list_docs(col):
            o = out.setdefault(owner_of(x["data"]) or "", {"last": ""})
            o[col] = o.get(col, 0) + 1
            o["last"] = max(o["last"], doc_time(x["data"]))
    return out


def clear_test_data():
    """Quản trị dọn dữ liệu test cũ: sao lưu .zip vào <local>/sao-luu rồi xoá kịch bản, lượt chạy, lỗi, kế hoạch, release, phiếu ACS.
    Giữ: ảnh, video HDSD, danh mục user, máy chạy thử, thiết lập."""
    b, _ = export_zip()
    d = LOCAL / "sao-luu"
    d.mkdir(parents=True, exist_ok=True)
    f = d / ("AQ-du-lieu-truoc-khi-don-%s.zip" % time.strftime("%Y%m%d-%H%M%S"))
    f.write_bytes(b)
    n = {}
    with LOCK:
        for col in CLEAR_COLS:
            for x in sorted((DATA / col).glob("*.json")) if (DATA / col).is_dir() else []:
                x.unlink()
                n[col] = n.get(col, 0) + 1
        REV["n"] += 1
    return {"ok": True, "deleted": n, "total": sum(n.values()), "backup": str(f)}


def data_signature():
    n, newest = 0, 0.0
    for base in (DATA, LOCAL):
        if base.is_dir():
            for dp, dn, fn in os.walk(base):
                if "assets" in Path(dp).parts:
                    continue
                for x in fn:
                    if x.endswith(".json"):
                        n += 1
                        try:
                            newest = max(newest, os.path.getmtime(os.path.join(dp, x)))
                        except OSError:
                            pass
    return "%d-%d-%.3f" % (REV["n"], n, newest)


# ------------------------------------------------------------------ ảnh / file đính kèm
def asset_path(aid):
    if not re.match(r"^[0-9a-f]{32}$", aid or ""):
        return None
    for p in ASSETS.glob(aid + "*"):
        if p.is_file() and not p.name.endswith(".tmp"):
            return p
    return None


def save_asset(body, ctype):
    ASSETS.mkdir(parents=True, exist_ok=True)
    aid = uuid.uuid4().hex
    ext = mimetypes.guess_extension((ctype or "").split(";")[0].strip()) or ".bin"
    if ext == ".jpe":
        ext = ".jpg"
    (ASSETS / (aid + ext)).write_bytes(body)
    return {"id": aid, "url": "_blob/" + aid, "sizeBytes": len(body), "contentType": ctype or "application/octet-stream"}



# ------------------------------------------------------------------ nhập / xuất toàn bộ dữ liệu (.zip)
# Dùng để chuyển dữ liệu giữa console claude.ai, app AQ Auto Test và các máy: <collection>/<id>.json + assets/<id>.<đuôi>.
DATA_COLS = ("scenarios", "runs", "bugs", "runners", "releases", "releaseItems", "testPlans", "settings", "members", "videoScripts",
             "retests", "retestDrafts", "caseAnalyses")
CLEAR_COLS = ("scenarios", "runs", "bugs", "releases", "releaseItems", "testPlans", "retests", "retestDrafts", "caseAnalyses")


def doc_time(d):
    if not isinstance(d, dict):
        return ""
    return str(d.get("updatedAt") or d.get("finishedAt") or d.get("startedAt") or d.get("createdAt") or "")


def export_zip():
    import io, zipfile
    buf = io.BytesIO()
    n = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("AQ-AUTO-TEST-DU-LIEU.txt", "Dữ liệu AQ Auto Test – xuất lúc %s. Nhập lại bằng menu tài khoản → Nhập dữ liệu (.zip).\r\n"
                   % time.strftime("%Y-%m-%d %H:%M:%S"))
        for col in DATA_COLS:
            d = DATA / col
            if d.is_dir():
                for f in sorted(d.glob("*.json")):
                    z.write(f, col + "/" + f.name)
                    n += 1
        if ASSETS.is_dir():
            for f in sorted(ASSETS.iterdir()):
                if f.is_file() and re.match(r"^[0-9a-f]{32}(\.[A-Za-z0-9]{1,8})?$", f.name):
                    z.write(f, "assets/" + f.name, zipfile.ZIP_STORED)
    return buf.getvalue(), n


def import_zip(body):
    """Gộp file .zip vào kho: bản ghi chưa có thì thêm, đã có thì giữ bản mới hơn (updatedAt); ảnh chưa có thì thêm."""
    import io, zipfile
    try:
        z = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile:
        raise ValueError("File không phải .zip dữ liệu AQ Auto Test")
    st = {"added": 0, "updated": 0, "kept": 0, "assets": 0, "skipped": 0}
    with z, LOCK:
        for info in z.infolist():
            if info.is_dir():
                continue
            parts = [x for x in info.filename.replace("\\", "/").split("/") if x]
            if parts and parts[0] == "data":
                parts = parts[1:]
            if len(parts) != 2:
                continue
            col, name = parts
            if col == "assets":
                if not re.match(r"^[0-9a-f]{32}(\.[A-Za-z0-9]{1,8})?$", name) or info.file_size > 200 * 1024 * 1024:
                    st["skipped"] += 1
                    continue
                if asset_path(name.split(".")[0]):
                    continue
                ASSETS.mkdir(parents=True, exist_ok=True)
                tmp = ASSETS / (name + ".tmp")
                tmp.write_bytes(z.read(info))
                os.replace(tmp, ASSETS / name)
                st["assets"] += 1
                continue
            if col not in DATA_COLS or not name.endswith(".json"):
                st["skipped"] += 1
                continue
            doc_id = unfname(name[:-5])
            try:
                new = json.loads(z.read(info).decode("utf-8"))
                f = doc_file(col, doc_id)
            except (ValueError, UnicodeDecodeError):
                st["skipped"] += 1
                continue
            if not isinstance(new, dict):
                st["skipped"] += 1
                continue
            cur = read_doc(f) if f.exists() else None
            if cur is None:
                write_doc(f, new)
                st["added"] += 1
            elif doc_time(new) > doc_time(cur):
                write_doc(f, new)
                st["updated"] += 1
            else:
                st["kept"] += 1
    return st

# ------------------------------------------------------------------ bộ test trên máy (thay cầu nối)
def kit_dir():
    d = (CFG.get("kitDir") or "").strip()
    if not d:
        raise RuntimeError("Chưa khai báo thư mục bộ test trên máy này – nhập đường dẫn (vd D:\\AQ-Autotest) rồi bấm Lưu thư mục.")
    p = Path(d)
    if not p.is_dir():
        raise RuntimeError("Không thấy thư mục bộ test: %s" % d)
    return p


def kit_version(base):
    try:
        m = re.search(r'KIT_VERSION = "([^"]+)"', (base / "aqrun.py").read_text("utf-8"))
        return m.group(1) if m else ""
    except Exception:
        return ""


AGENT_TASK = "AQ Autotest Agent"


def agent_heartbeat():
    """agent-song.json do Agent (bộ test ≥ 2026.11.23) ghi ~10 giây/lần trong thư mục bộ test của nó → (còn sống?, dữ liệu)."""
    try:
        f = kit_dir() / "agent-song.json"
        if f.exists():
            return time.time() - f.stat().st_mtime < 45, json.loads(f.read_text("utf-8") or "{}")
    except Exception:
        pass
    return False, {}


def agent_running():
    """Agent chạy quyền admin (Task Scheduler, mức highest) – app chạy quyền thường mở mutex của nó thường bị TỪ CHỐI (lỗi 5):
    từ chối = mutex có = Agent đang chạy. Thêm nhịp tim agent-song.json cho chắc."""
    if os.name != "nt":
        return None
    if agent_heartbeat()[0]:
        return True
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        h = k32.OpenMutexW(0x00100000, False, "AQAutotestAgentMutex")
        if h:
            k32.CloseHandle(h)
            return True
        return True if ctypes.get_last_error() == 5 else False
    except Exception:
        return None


def start_agent(wait=8):
    """Bật lại Agent bằng tác vụ Task Scheduler do cai-dat.bat tạo (người dùng chạy được tác vụ của chính mình, không hỏi UAC)."""
    if os.name != "nt":
        return False, "chỉ có trên Windows"
    try:
        r = subprocess.run(["schtasks", "/run", "/tn", AGENT_TASK], capture_output=True, text=True, timeout=15, creationflags=0x08000000)
    except Exception as e:
        return False, "không gọi được schtasks: %s" % e
    if r.returncode != 0:
        msg = (r.stderr or r.stdout or "").strip().splitlines()
        return False, ("chưa cài tác vụ Agent – bấm Cài tự động ở Máy chạy thử" if "cannot find" in " ".join(msg).lower() or "không tìm" in " ".join(msg).lower()
                       else "schtasks báo: %s" % (msg[-1] if msg else r.returncode))
    t = time.time()
    while time.time() - t < wait:
        if agent_running():
            return True, "đã bật lại Agent"
        time.sleep(0.5)
    return False, "đã gọi tác vụ Agent nhưng chưa thấy Agent chạy"


def k_agent_start(a):
    ok, why = start_agent()
    return {"ok": ok, "running": bool(agent_running()), "msg": why}


def k_run_direct(a):
    """Agent không chạy: chạy thẳng chay-test.bat <mã> (tự xin quyền admin – Windows hỏi Yes); aqrun tự áp file lệnh mới nhất rồi chạy mã đó."""
    if os.name != "nt":
        raise RuntimeError("Chỉ chạy được trên Windows.")
    codes = [str(c).upper() for c in (a.get("codes") or []) if re.match(r"^[A-Za-z0-9-]{2,40}$", str(c))]
    if not codes:
        raise ValueError("Thiếu mã kịch bản")
    bat = kit_dir() / "chay-test.bat"
    if not bat.exists():
        raise RuntimeError("Không thấy chay-test.bat trong thư mục bộ test – bấm Cài tự động ở Máy chạy thử.")
    os.startfile(str(bat), "open", " ".join(codes), str(bat.parent))       # noqa – Python ≥ 3.10
    return {"ok": True, "codes": codes}


# ---------- kiểm tra đăng nhập Netweb: app tự mở trình duyệt, tự đăng nhập tài khoản test người dùng đã khai báo ----------
WEB_DN = {"p": None, "td": "", "kq": None, "loi": "", "luc": 0}


def kit_python(base):
    """Python của bộ test (cai-dat.bat / chay-test.bat ghi python-path.txt); máy phát triển thì dùng Python đang chạy server."""
    try:
        p = (base / "python-path.txt").read_text("utf-8", errors="replace").strip().strip('"') if base else ""
        if p and Path(p).is_file():
            return p
    except OSError:
        pass
    if os.name == "nt":
        for g in (os.environ.get("LOCALAPPDATA", "") + r"\Programs\Python", os.environ.get("ProgramFiles", "")):
            for v in ("313", "312", "311", "310"):
                p = Path(g) / ("Python" + v) / "python.exe"
                if p.is_file():
                    return str(p)
        if (ROOT / ".git").exists():                 # chạy từ repo bằng Python đã cài thư viện
            return sys.executable
        raise RuntimeError("Máy chưa có Python của bộ test – bấm Cài tự động ở Máy chạy thử rồi kiểm tra lại.")
    return sys.executable


def k_web_login(a):
    """Bắt đầu kiểm tra: {url, tk:[{vai, ma, mk}]}. Mật khẩu đưa cho bộ test qua stdin – không lên dòng lệnh, không ghi file, không ghi log."""
    url = str(a.get("url") or "").strip()
    tk = [{"vai": x.get("vai"), "ma": str(x.get("ma") or "").strip(), "mk": str(x.get("mk") or "")} for x in a.get("tk") or [] if isinstance(x, dict) and x.get("vai") in ("sv", "gv") and x.get("ma") and x.get("mk")]
    if not re.match(r"^https?://[^\s/]+", url, re.I):
        raise ValueError("Đường dẫn Netweb cần bắt đầu bằng http:// hoặc https://")
    if not tk:
        raise ValueError("Nhập mã và mật khẩu của ít nhất một tài khoản test")
    if WEB_DN["p"] and WEB_DN["p"].poll() is None:
        raise RuntimeError("Đang kiểm tra đăng nhập – chờ xong rồi bấm lại.")
    try:
        base = kit_dir()
    except RuntimeError:
        base = None
    env = dict(os.environ, AQ_UPDATED="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    noi = base or LOCAL
    env["AQ_BASE"] = str(noi)
    p = subprocess.Popen([kit_python(base), str(ROOT / "kit" / "aqrun.py"), "--web-dang-nhap"], cwd=str(noi), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=0x08000000 if os.name == "nt" else 0)
    WEB_DN.update(p=p, td="Đang mở trình duyệt…", kq=None, loi="", luc=time.time())

    def doc():
        cuoi = ""
        for d in p.stdout:
            d = d.rstrip()
            if d.startswith("TD "):
                WEB_DN["td"] = d[3:]
            elif d.startswith("KQ "):
                try:
                    WEB_DN["kq"] = json.loads(d[3:])
                except ValueError:
                    pass
            elif d:
                cuoi = d
        p.wait()
        if WEB_DN["kq"] is None:
            for x in tk:
                cuoi = cuoi.replace(x["mk"], "***")
            WEB_DN["loi"] = "Trình kiểm tra dừng giữa chừng: " + (cuoi[:240] or "không rõ lý do")
    p.stdin.write(json.dumps({"url": url, "tk": tk}, ensure_ascii=False) + "\n")
    p.stdin.close()
    threading.Thread(target=doc, daemon=True).start()
    return {"ok": True}


def k_web_login_state(a):
    chay = WEB_DN["kq"] is None and not WEB_DN["loi"] and WEB_DN["p"] is not None
    return {"dang_chay": chay, "td": WEB_DN["td"], "kq": WEB_DN["kq"], "loi": WEB_DN["loi"]}


def k_csdl(a):
    """Đối chiếu số liệu web với CSDL test. act: xem | ban_do {json} | thu {server, db, user, win, mk, web, laTest} | bat {bat} | xoa.
    csdl.json / netweb-api.json nằm trong thư mục bộ test; mật khẩu chỉ đi qua stdin tới bộ test rồi vào Windows Credential Manager."""
    base, act = kit_dir(), a.get("act") or "xem"
    f, bd = base / "csdl.json", base / "netweb-api.json"

    def doc(p):
        try:
            return json.loads(p.read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def ghi(p, o):
        t = p.with_name(p.name + ".tmp")
        t.write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")), "utf-8")
        os.replace(t, p)
    if act == "ban_do":
        o = a.get("json")
        if not isinstance(o, dict) or o.get("loai") != "netweb-api" or not isinstance(o.get("api"), dict):
            raise ValueError("Không phải file bản đồ API Netweb (netweb-api.json)")
        gon = {u: {k: x.get(k) or {} for k in ("ng", "doi")} | {"cau": [{"sql": str(q.get("sql") or ""), "bang": q.get("bang") or []} for q in x["cau"]]}
               for u, x in o["api"].items() if isinstance(x, dict) and x.get("cau")}
        if not gon:
            raise ValueError("File bản đồ không có câu SELECT nào")
        ghi(bd, {"loai": "netweb-api", "luc": time.time(), "api": gon})
    elif act == "thu":
        cf = {k: str(a.get(k) or "").strip() for k in ("server", "db", "user", "web")}
        cf["win"] = bool(a.get("win"))
        if not cf["server"] or not cf["db"]:
            raise ValueError("Nhập máy chủ SQL và tên CSDL")
        if not cf["win"] and not cf["user"]:
            raise ValueError("Nhập tài khoản SQL")
        if not re.match(r"^https?://[^\s/]+", cf["web"], re.I):
            raise ValueError("Nhập và lưu đường dẫn Netweb trước – CSDL chỉ dùng cho đúng trang đó")
        if not a.get("laTest"):
            raise ValueError("Tick xác nhận đây là CSDL test / demo")
        env = dict(os.environ, AQ_UPDATED="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", AQ_BASE=str(base))
        try:
            p = subprocess.run([kit_python(base), str(ROOT / "kit" / "aqrun.py"), "--csdl-thu"], cwd=str(base), env=env, input=json.dumps(dict(cf, mk=str(a.get("mk") or "")), ensure_ascii=False) + "\n",
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=120, creationflags=0x08000000 if os.name == "nt" else 0)
            kq = next((json.loads(d[3:]) for d in p.stdout.splitlines() if d.startswith("KQ ")), None)
        except subprocess.TimeoutExpired:
            kq = {"ok": False, "loi": "Chờ quá 2 phút – máy chủ SQL không trả lời"}
        if kq is None:
            raise RuntimeError("Không chạy được phần thử nối CSDL của bộ test – bấm Cài tự động để cập nhật bộ test rồi thử lại")
        ghi(f, dict(cf, bat=True, laTest=True, thu=dict(kq, luc=time.time())))
    elif act == "bat":
        ghi(f, dict(doc(f), bat=bool(a.get("bat"))))
    elif act == "xoa":
        f.unlink(missing_ok=True)
    elif act != "xem":
        raise ValueError("Không hiểu lệnh")
    b = doc(bd)
    return {"ok": True, "cf": doc(f) or None, "banDo": {"so": len(b["api"]), "luc": b.get("luc")} if b.get("api") else None}


SETUP_STEPS = {"uac": 0, "chep": 1, "python": 2, "thu-vien": 3, "agent": 4, "kiem-tra": 5, "xong": 9}


def setup_state(base):
    """Tiến độ cài tự động (cai-dat.bat --tu-dong ghi cai-dat-trang-thai.txt: mỗi dòng "<bước>|<mã>", lỗi = "loi|<mã>")."""
    f = base / "cai-dat-trang-thai.txt"
    if not f.exists():
        return None
    try:
        lines = [x.strip() for x in f.read_text("utf-8", errors="replace").splitlines() if "|" in x]
    except Exception:
        return None
    if not lines:
        return None
    k, code = lines[-1].split("|", 1)
    st = {"code": code.strip(), "step": SETUP_STEPS.get(code.strip(), 0), "done": k == "9", "error": code.strip() if k == "loi" else "",
          "at": datetime.datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="seconds")}
    if st["done"] or st["error"]:
        try:
            d = (base / "chan-doan.txt").read_text("utf-8", errors="replace").splitlines()
            st["diag"] = [x for x in d if x.startswith(("[ OK ]", "[ !! ]", "[LỖI]"))][:30]
            exe = ""                            # đường dẫn Edusoft sửa/lưu sau lần kiểm tra → cập nhật dòng đó theo config.json hiện tại
            try:
                exe = str(json.loads((base / "config.json").read_text("utf-8-sig")).get("exe") or "")
            except Exception:
                pass
            ok = bool(exe) and (os.name != "nt" or Path(exe).is_file())
            st["diag"] = [("[ OK ] Edusoft.NET.exe – " + exe if ok else "[LỖI] Edusoft.NET.exe – " + (exe or "chưa khai báo") +
                           " – không thấy file; sửa đường dẫn ở bước 1 rồi bấm Lưu") if " Edusoft.NET.exe" in x[:24] else x
                          for x in st["diag"]]
        except Exception:
            pass
        if st["error"] == "thu-vien":
            try:
                st["log"] = (base / "cai-dat.log").read_text("utf-8", errors="replace").splitlines()[-8:]
            except Exception:
                pass
    return st


def k_auto_setup(a):
    """Nút "Cài tự động" (app trên Windows): chép bộ test vào thư mục cài rồi chạy cai-dat.bat --tu-dong – tự xin quyền admin
    (người dùng chỉ bấm Yes), tự cài Python + thư viện + Agent, ghi tiến độ vào cai-dat-trang-thai.txt (xem k_status → setup)."""
    if os.name != "nt":
        raise RuntimeError("Cài tự động chỉ chạy trên Windows.")
    d = str(a.get("dir") or CFG.get("kitDir") or "").strip().strip('"') or str(Path.home() / "AQ-Autotest")
    r = k_install({"dir": d})
    base = Path(r["kitDir"])
    write_kit_config(base, a.get("config"))       # đường dẫn Edusoft đã khai báo ở bước 1 → bước "Kiểm tra cài đặt" thấy ngay
    (base / "thu-muc-cai.txt").write_text(str(base) + "\r\n", "utf-8")
    for n in ("cai-dat-trang-thai.txt", "cai-dat.log"):
        try:
            (base / n).unlink()
        except FileNotFoundError:
            pass
    subprocess.Popen(["cmd", "/c", str(base / "cai-dat.bat"), "--tu-dong"], cwd=str(base), creationflags=0x08000000)
    return {"ok": True, "kitDir": str(base)}


CFG_KEYS = ("exe", "account", "runnerId", "machine", "env", "version", "stopOnError", "demo", "loginNegatives", "closeAfter",
            "openResults", "obs", "console", "chayNen", "giuEdusoft")


def write_kit_config(base, cfg):
    """Ghi cấu hình máy chạy test (đường dẫn Edusoft.NET.exe của từng người, tài khoản…) vào <bộ test>/config.json – gộp với bản cũ."""
    if not isinstance(cfg, dict) or not cfg.get("exe"):
        return False
    f = Path(base) / "config.json"
    try:
        cur = json.loads(f.read_text("utf-8-sig"))
    except Exception:
        cur = {}
    cur.update({k: cfg[k] for k in CFG_KEYS if k in cfg})
    f.write_text(json.dumps(cur, ensure_ascii=False, indent=2), "utf-8")
    return True


def k_save_config(a):
    """Nút Lưu ở bước 1 (Máy chạy thử): ghi ngay đường dẫn Edusoft + tài khoản xuống bộ test trên máy này."""
    base = kit_dir()
    if not base.is_dir():
        return {"ok": False, "reason": "Chưa cài bộ test"}
    write_kit_config(base, a.get("config"))
    exe = str((a.get("config") or {}).get("exe") or "")
    return {"ok": True, "kitDir": str(base), "exeFound": os.name != "nt" or Path(exe).is_file()}


def k_find_edusoft(a):
    """Chỉ là GỢI Ý khi bước 1 còn trống: bản EDUSOFT - HVNG - Copy ở máy gốc nếu có. Mỗi người tự khai báo đường dẫn của mình."""
    p = Path(r"E:\AQ - Works\EDUSOFT_ALL_ENV\EDUSOFT - HVNG - Copy\Edusoft.NET.exe")
    q = str(a.get("path") or "").strip().strip('"')
    return {"default": str(p) if os.name == "nt" and p.is_file() else "", "exists": bool(q) and Path(q).is_file()}


def k_status(a):
    base = kit_dir()
    log = []
    try:
        log = (base / "agent.log").read_text("utf-8", errors="replace").splitlines()[-6:]
    except Exception:
        pass
    cfg = {}
    try:
        c = json.loads((base / "config.json").read_text("utf-8"))
        cfg = {k: c.get(k) for k in ("exe", "account", "machine", "env", "kitVersion")}
    except Exception:
        pass
    try:
        an = json.loads((base / "kiem-an.json").read_text("utf-8"))
    except Exception:
        an = None
    try:
        san = json.loads((base / "edusoft-san.json").read_text("utf-8"))
        san = {"den": san["den"] * 1000} if san["den"] > time.time() else None
    except Exception:
        san = None
    return {"kitDir": str(base), "kitVersion": kit_version(base), "config": cfg, "kiemAn": an, "san": san, "agent": {"running": agent_running(), "log": log},
            "computer": os.environ.get("COMPUTERNAME", ""), "local": True, "setup": setup_state(base),
            "scenarios": sorted(p.stem for p in (base / "scenarios").glob("*.json")) if (base / "scenarios").is_dir() else []}


def k_dong_san(a):
    """Nút "Đóng ngay": báo tiến trình canh (quyền admin) đóng Edusoft bộ test đang để mở sẵn."""
    base = kit_dir()
    if (base / "edusoft-san.json").exists():
        (base / "dong-edusoft.txt").write_text("dong", "utf-8")
    return {"ok": True}


def k_send(a):
    base = kit_dir()
    payload = a.get("payload")
    if not isinstance(payload, dict) or payload.get("format") not in ("aq-autotest-update/1", "aq-autotest-run-request/1"):
        raise ValueError("Lệnh không đúng định dạng")
    stamp = time.strftime("%Y%m%d-%H%M%S") + "-%03d" % (int(time.time() * 1000) % 1000)   # mỗi lần bấm Chạy một file riêng
    name = ("aq-autotest-update-run-%s.json" if payload["format"] == "aq-autotest-update/1" else "aq-autotest-run-%s.json") % stamp
    hb_ok, hb = agent_heartbeat()
    try:
        ab = Path(hb.get("base") or "")
        if hb_ok and ab.is_dir() and ab.resolve() != base.resolve():
            base = ab                                    # Agent theo dõi thư mục bộ test khác → ghi vào đúng chỗ nó đọc
    except Exception:
        pass
    tmp = base / (name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), "utf-8")
    os.replace(tmp, base / name)
    run, started, why = agent_running(), False, ""
    if run is False:
        started, why = start_agent()
        run = started
    return {"ok": True, "file": str(base / name), "agent": run is not False, "started": started, "why": why}


def k_list(a):
    base = kit_dir() / "results"
    runs = []
    if base.is_dir():
        dirs = sorted([d for d in base.iterdir() if d.is_dir() and RUN_ID.match(d.name)], key=lambda d: d.stat().st_mtime, reverse=True)
        for d in dirs[: int(a.get("limit") or 30)]:
            it = {"runId": d.name, "complete": (d / "result.json").exists(), "files": sorted(p.name for p in d.iterdir() if p.is_file())}
            if it["complete"]:
                r = read_doc(d / "result.json") or {}
                it.update(scenarioCode=r.get("scenarioCode"), status=r.get("status"), finishedAt=r.get("finishedAt"))
            runs.append(it)
    return {"kitDir": str(kit_dir()), "runs": runs}


def run_dir(a):
    rid = str(a.get("runId") or "")
    if not RUN_ID.match(rid):
        raise ValueError("runId không hợp lệ")
    d = kit_dir() / "results" / rid
    if not d.is_dir():
        raise ValueError("Không có lượt chạy " + rid)
    return d


def k_read_result(a):
    return json.loads((run_dir(a) / "result.json").read_text("utf-8"))


def k_read_file(a):
    name = str(a.get("name") or "")
    if not FILE_NAME.match(name) or name.startswith("."):
        raise ValueError("Tên file không hợp lệ")
    p = run_dir(a) / name
    if not p.is_file():
        raise ValueError("Không có file " + name)
    if p.stat().st_size > 20 * 1024 * 1024:
        return {"name": name, "size": p.stat().st_size, "tooLarge": True}
    return {"name": name, "size": p.stat().st_size, "mimeType": mimetypes.guess_type(name)[0] or "application/octet-stream",
            "base64": base64.b64encode(p.read_bytes()).decode("ascii")}


def k_set_kit_dir(a):
    d = str(a.get("dir") or "").strip().strip('"')
    if d and not Path(d).is_dir():
        raise ValueError("Không thấy thư mục: " + d)
    CFG["kitDir"] = d
    save_cfg(CFG)
    return {"ok": True, "kitDir": d}


def k_install(a):
    """Chép mã bộ test (kit/) vào thư mục bộ test – dùng khi cài trên máy mới."""
    d = str(a.get("dir") or CFG.get("kitDir") or "").strip().strip('"')
    if not d:
        raise ValueError("Chưa có thư mục bộ test")
    base = Path(d)
    base.mkdir(parents=True, exist_ok=True)
    for f in KIT.iterdir():
        if f.is_file() and f.suffix in (".py", ".bat", ".txt"):
            dest = base / f.name
            if f.suffix == ".bat":
                dest.write_bytes(f.read_text("utf-8").replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
            else:
                shutil.copyfile(f, dest)
    (base / "results").mkdir(exist_ok=True)
    (base / "scenarios").mkdir(exist_ok=True)
    CFG["kitDir"] = str(base)
    save_cfg(CFG)
    return {"ok": True, "kitDir": str(base)}


def claude_cfg_dirs():
    """Thư mục cấu hình Claude Desktop (bản cài thường và bản Microsoft Store)."""
    dirs = []
    ad, la = os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")
    if ad and (Path(ad) / "Claude").is_dir():
        dirs.append(Path(ad) / "Claude")
    if la:
        dirs += [d for d in (Path(la) / "Packages").glob("Claude*/LocalCache/Roaming/Claude") if d.is_dir()]
        # bản Claude mới (12/2026) chuyển cấu hình ra %LOCALAPPDATA%\Claude-Data\<gói>, không đọc hai chỗ trên nữa
        dirs += [d for d in (Path(la) / "Claude-Data").glob("*claude_*") if d.is_dir()]
    return dirs


def mcp_entry():
    py = Path(sys.executable)
    if py.name.lower() == "pythonw.exe" and py.with_name("python.exe").exists():
        py = py.with_name("python.exe")          # Claude nói chuyện qua stdin/stdout – cần python.exe
    return {"command": str(py), "args": [str(ROOT / "aq_mcp.py"), "--cau-hinh", str(LOCAL / "mcp.json")]}


def k_mcp_status(a):
    kb, writable = mcp_server.kb_dir(sys.modules[__name__]) if mcp_server else (ROOT / "kb", False)
    reg = []
    for d in claude_cfg_dirs():
        try:
            cur = json.loads((d / "claude_desktop_config.json").read_text("utf-8-sig") or "{}")
            e = (cur.get("mcpServers") or {}).get("aq-auto-test")
            reg.append({"file": str(d / "claude_desktop_config.json"), "ok": e == mcp_entry(), "co": bool(e)})
        except Exception:
            reg.append({"file": str(d / "claude_desktop_config.json"), "ok": False, "co": False})
    reg = [x for x in reg if "Claude-Data" in x["file"]] or reg      # có Claude-Data thì Claude chỉ đọc ở đó, chỗ cũ không tính
    return {"windows": os.name == "nt", "claude": bool(claude_cfg_dirs()), "registered": reg, "kbDir": str(kb), "kbWritable": writable,
            "kbChosen": bool(CFG.get("kbDir")), "kbApp": bool(KB_APP) and not CFG.get("kbDir"), "acs": bool(os.environ.get("AQ_ACS_RELAY")), "ready": bool(MCP["token"])}


def k_mcp_register(a):
    """Ghi mục "aq-auto-test" vào claude_desktop_config.json (giữ nguyên mục khác, sao lưu file cũ) – người dùng bấm nút trên trang."""
    if os.name != "nt":
        raise RuntimeError("Kết nối Claude Desktop chỉ làm trên Windows.")
    if not mcp_server:
        raise RuntimeError("Bản app này chưa có MCP.")
    dirs = claude_cfg_dirs()
    if not dirs:
        raise RuntimeError("Chưa thấy Claude Desktop trên máy (thư mục %APPDATA%\\Claude). Cài Claude Desktop, mở một lần rồi thử lại.")
    done = []
    for d in dirs:
        f = d / "claude_desktop_config.json"
        cur = {}
        if f.exists():
            raw = f.read_text("utf-8-sig")
            try:
                cur = json.loads(raw or "{}")
            except ValueError:
                raise RuntimeError("File %s đang lỗi cú pháp JSON – sửa tay trước rồi bấm lại." % f)
            bak = f.with_name("claude_desktop_config.json.bak-aq")
            if not bak.exists():
                bak.write_text(raw, "utf-8")
        cur.setdefault("mcpServers", {})["aq-auto-test"] = mcp_entry()
        f.write_text(json.dumps(cur, ensure_ascii=False, indent=2), "utf-8")
        done.append(str(f))
    return {"ok": True, "files": done}


def k_set_kb_dir(a):
    d = str(a.get("dir") or "").strip()
    if not d:
        CFG["kbDir"] = ""
        save_cfg(CFG)
        return {"ok": True, "kbDir": ""}
    p = Path(d)
    if p.is_dir() and (p / "kb").is_dir() and not (p / "Du-lieu").is_dir():
        p = p / "kb"                              # chọn nhầm thư mục repo → lấy kb/ bên trong
    if not p.is_dir() or not ((p / "Du-lieu").is_dir() or (p / "Phan-he").is_dir()):
        raise ValueError("Thư mục này không phải vault KB (cần có Du-lieu/ và Phan-he/) – chọn thư mục kb trong repo aq-autotest.")
    CFG["kbDir"] = str(p.resolve())
    save_cfg(CFG)
    return {"ok": True, "kbDir": CFG["kbDir"]}


KB_APP = None                                      # KB ghi được của app (khi không phải repo và chưa chọn vault) – xem app_kb()


def app_kb():
    """App / bản không có git, chưa chọn vault: dùng KB ghi được ở <thư mục dữ liệu>/../kb (vd %APPDATA%\\AQ Auto Test\\kb), chép từ KB đi kèm.
    Mỗi lần mở: file đi kèm mới / đổi mà người dùng chưa sửa → cập nhật; file người dùng (hoặc Claude, Học case) đã sửa → giữ nguyên.
    Mở thư mục này bằng Obsidian (Open folder as vault) để xem; muốn chia sẻ qua git thì chọn vault là thư mục kb của repo."""
    src = ROOT / "kb"
    if (ROOT / ".git").exists() or MODE["public"] or not src.is_dir():
        return None
    dst = DATA.parent / "kb"
    man_f = dst / ".aq-goc.json"
    try:
        man = json.loads(man_f.read_text("utf-8")) if man_f.exists() else {}
    except ValueError:
        man = {}
    new = {}
    for f in sorted(src.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(src).as_posix()
        if rel.startswith(".obsidian/") and rel not in (".obsidian/app.json", ".obsidian/templates.json"):
            continue
        b = f.read_bytes()
        h = hashlib.sha1(b).hexdigest()
        new[rel] = h
        t = dst / rel
        if t.exists():
            cur = hashlib.sha1(t.read_bytes()).hexdigest()
            if cur == h or (rel in man and cur != man[rel]):       # đã giống, hoặc người dùng đã sửa → giữ
                if cur != h and rel in man:
                    new[rel] = man[rel]                              # vẫn nhớ bản gốc cũ để lần sau còn nhận ra "đã sửa"
                continue
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_bytes(b)
    dst.mkdir(parents=True, exist_ok=True)
    man_f.write_text(json.dumps(new, ensure_ascii=False, indent=0), "utf-8")
    return dst


def k_open_kb(a):
    kb = mcp_server.kb_dir(sys.modules[__name__])[0] if mcp_server else ROOT / "kb"
    if os.name != "nt":
        raise RuntimeError("Chỉ mở thư mục được trên Windows – thư mục: %s" % kb)
    os.startfile(str(kb))                                            # noqa – mở Explorer ở thư mục KB
    return {"ok": True, "kbDir": str(kb)}


def k_kb_hoc_case(a):
    """Trang Test case ACS (app) đã đọc case trên ACS bằng phiên người dùng → ghi mô hình trường vào kb/Case-truong/ (chỉ ghi KB, không ghi ACS)."""
    if not mcp_server:
        raise RuntimeError("Bản app này chưa có MCP / KB.")
    rows = a.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Chưa có case nào để học.")
    if len(rows) > 5000:
        raise ValueError("Quá nhiều case một lần (tối đa 5000).")
    try:
        res = mcp_server.learn_cases(sys.modules[__name__], rows, (str(a.get("only") or "").upper() or None))
    except mcp_server.ToolError as e:
        raise RuntimeError(str(e))
    return {"ok": True, "truong": res}



def k_case_code(a):
    """Code đã sửa của case (nhánh / PR trên TFS – chỉ đọc) cho bước 1 trang Test case ACS. Không trả diff, chỉ file / màn hình / gợi ý kiểm."""
    import code_case
    links = [str(x)[:400] for x in (a.get("links") or [])][:8]
    c = mcp_server.catalog_all(sys.modules[__name__])
    try:
        return code_case.doc_case(str(a.get("caseId") or ""), links, c.get("menus") or [], diff=False, khung=c.get("khung"), web=mcp_server.web_all(sys.modules[__name__]),
                                  ph=str(a.get("ph") or "")[:40], cua_case=[str(x)[:300] for x in (a.get("menu") or [])][:20], ban_sua=str(a.get("ban") or "")[:30])
    except code_case.LoiTfs as e:
        return {"loi_doc": str(e)}


# ---- đọc ngược bản Edusoft đang cài (doc_nguoc.py): chạy nền, kết quả ở <local>/doc-nguoc.json
DN = {"busy": False, "i": 0, "n": 0, "ten": "", "loi": "", "kq": None}


def dn_doc():
    if DN["kq"] is None:
        DN["kq"] = read_doc(LOCAL / "doc-nguoc.json") or {}
    return DN["kq"]


def k_doc_nguoc(a):
    """act: start {path} | status | search {q} | form {lop}. Chỉ mở .exe / .dll cạnh Edusoft.NET.exe để đọc, không chạy, không ghi vào đó."""
    import doc_nguoc
    act = a.get("act") or "status"
    if act == "start":
        exe = str(a.get("path") or "").strip().strip('"')
        doc_nguoc.ds_file(exe)
        with LOCK:
            if DN["busy"]:
                return {"busy": True}
            DN.update(busy=True, i=0, n=0, ten="", loi="")

        def chay():
            try:
                cu = dn_doc()
                kq = doc_nguoc.doc_thu_muc(exe, cu if cu.get("exe") == exe else None, lambda i, n, t: DN.update(i=i, n=n, ten=t))
                LOCAL.mkdir(parents=True, exist_ok=True)
                (LOCAL / "doc-nguoc.json").write_text(json.dumps(kq, ensure_ascii=False), "utf-8")
                DN["kq"] = kq
            except Exception as e:                  # luồng nền: báo ra trang
                DN["loi"] = "%s: %s" % (type(e).__name__, e)
            DN["busy"] = False
        threading.Thread(target=chay, daemon=True).start()
        return {"busy": True}
    kq = dn_doc()
    out = {"busy": DN["busy"], "i": DN["i"], "n": DN["n"], "ten": DN["ten"], "loi": DN["loi"]}
    if not kq.get("forms"):
        return dict(out, co=bool(kq), files=kq.get("files") or [], exe=kq.get("exe"), luc=kq.get("luc"))
    if act == "form":
        return {"lop": a.get("lop"), "form": kq["forms"].get(str(a.get("lop") or ""))}
    if act == "ids":                                # nhãn → AutomationId của bản đang cài, cho lớp form của menu sắp chạy
        return {"forms": {k: {"o": f["o"], "nut": f["nut"]} for k in (a.get("lop") or [])[:60] for f in [kq["forms"].get(k)] if f}}
    if act == "search":
        q = [w for w in str(a.get("q") or "").lower().split() if w]
        res = []
        for k, f in kq["forms"].items():
            low = (k + " " + json.dumps(f, ensure_ascii=False)).lower()
            if all(w in low for w in q):
                res.append([k, f.get("td", ""), f["f"], len(f["o"]), len(f["nut"]), len(f["cot"]), len(f["tb"])])
        res.sort(key=lambda x: (not all(w in (x[0] + " " + x[1]).lower() for w in q), x[0]))
        return {"tong": len(res), "ds": res[:200]}
    if act == "compare":
        return doc_nguoc.so_sanh(kq, mcp_server.catalog_all(sys.modules[__name__]) if mcp_server else {})
    fs = kq["forms"].values()
    return dict(out, co=True, exe=kq["exe"], luc=kq["luc"], ban=kq["ban"], files=[{k: v for k, v in x.items() if k != "key"} for x in kq["files"]], doc_loi=kq.get("loi"),
                dem={"form": len(kq["forms"]), "o": sum(len(f["o"]) for f in fs), "nut": sum(len(f["nut"]) for f in fs),
                     "cot": sum(len(f["cot"]) for f in fs), "tb": sum(len(f["tb"]) for f in fs)})


IL = {"busy": False, "b": 0, "n": 0, "loi": ""}


def k_ilspy(a):
    """act: status | tai | tim {q} | dich {lop, file} | co_sua {lop[], chu[]}. Dịch lớp trong bản Edusoft đã khai báo ở Đọc ngược; mã chỉ trả về trang, không ghi file."""
    import ilspy
    act = a.get("act") or "status"
    if act == "tai":
        with LOCK:
            if IL["busy"]:
                return dict(IL)
            IL.update(busy=True, b=0, n=0, loi="")

        def chay():
            try:
                ilspy.tai(LOCAL, lambda b, n: IL.update(b=b, n=n))
            except Exception as e:                  # luồng nền: báo ra trang
                IL["loi"] = str(e)
            IL["busy"] = False
        threading.Thread(target=chay, daemon=True).start()
        return dict(IL, busy=True)
    if act == "status":
        return dict(IL, co=ilspy.file_chay(LOCAL).is_file(), ban=ilspy.BAN)
    exe = str(dn_doc().get("exe") or "")
    if not exe:
        raise RuntimeError("Chưa khai báo Edusoft bản test – bấm Đọc ngược ở trang Bản đang cài trước.")
    try:
        if act == "tim":
            return ilspy.tim(exe, a.get("q"))
        if act == "co_sua":
            return ilspy.co_sua(LOCAL, exe, [str(x)[:200] for x in a.get("lop") or []], [str(x)[:200] for x in a.get("chu") or []])
        return ilspy.dich(LOCAL, exe, a.get("lop"), str(a.get("file") or ""))
    except ilspy.LoiIlspy as e:
        raise RuntimeError(str(e))


AGY = {"id": "", "ai": "", "chay": False, "luc": 0, "kq": None, "loi": "", "p": {}, "huy": False}


LAI = {"luot": None}              # lượt Antigravity tự test đang chạy / vừa xong (agy_lai.LuotLai)
MO = {"cong": 0}


def _lai_dang():
    return bool(LAI["luot"] and LAI["luot"].buoc in ("cho", "lai"))


def _lai_file():
    """lai.json do bộ test ghi khi sẵn sàng: thư mục đã khai báo, hoặc thư mục Agent đang đọc."""
    ds = [kit_dir() / "lai.json"]
    b = (agent_heartbeat()[1] or {}).get("base")
    return ds + ([Path(b) / "lai.json"] if b else [])


def k_lai(a, act):
    """act: lai {id, ma, lan, muc: [{g, t, noi}], text, menu: [tên]} | lai_theo_doi {id} | lai_huy | lai_mo – Antigravity xem màn hình và tự làm bảng kiểm tra (agy_lai.py)."""
    import agy
    import agy_lai
    l = LAI["luot"]
    if act == "lai_huy":
        if l:
            l.huy()
        return {"ok": True}
    if act == "lai_mo":                                    # mở Antigravity ngay ở thư mục làm việc để người dùng tự chọn tin cậy thư mục
        f, d = agy.tim_agy(), LOCAL / "agy" / "lai" / "lam"
        if not f or not d.is_dir():
            raise RuntimeError("Chưa có lượt nào để mở.")
        subprocess.Popen([f], cwd=str(d), creationflags=0x10 if os.name == "nt" else 0)
        return {"ok": True}
    cid = str(a.get("id") or "").strip()
    if not re.match(r"^\d{1,10}$", cid):
        raise ValueError("Mã case phải là số")
    if act == "lai_theo_doi":
        if not l or (l.cid, l.uid) != (cid, cur_uid()):
            return {"buoc": ""}
        return l.trang_thai()
    muc = [{"g": str(x.get("g") or "check"), "t": str(x.get("t") or "")[:1200], "noi": str(x.get("noi") or "")} for x in a.get("muc") or [] if isinstance(x, dict)][:80]
    ma, lan = str(a.get("ma") or ""), str(a.get("lan") or "")
    if not muc or not re.match(r"^[A-Za-z0-9-]{3,40}$", ma) or not re.match(r"^\w{8,40}$", lan):
        raise ValueError("Thiếu bảng kiểm tra")
    st = agy.trang_thai()
    if not st["co"] or not st["dang_nhap"]:
        raise RuntimeError("Antigravity chưa cài hoặc chưa đăng nhập.")
    mh = []
    for m in [x for x in a.get("menu") or [] if isinstance(x, dict) and x.get("ten")][:6]:
        mh += _man_hinh_cua(str(m["ten"]).split("/")[-1].strip(), "web" if m.get("web") else "edusoft")[:1]
    e = mcp_entry()
    with LOCK:
        if AGY["chay"] or _lai_dang():
            raise RuntimeError("Antigravity đang làm case #%s – mỗi lúc một case." % (AGY["id"] if AGY["chay"] else l.cid))
        l = LAI["luot"] = agy_lai.LuotLai(cid, cur_uid(), ma, lan, muc, str(a.get("text") or "")[:60000], mh, LOCAL / "agy" / "lai", _lai_file,
                                          (e["command"], e["args"][0]), "http://127.0.0.1:%d/api/mcp-lai" % MO["cong"])
    threading.Thread(target=l.chay, daemon=True).start()
    return l.trang_thai()


def _man_hinh_cua(ten, noi):
    try:
        return mcp_server.t_man_hinh(sys.modules[__name__], {"tim": ten, "noi": noi})["ket_qua"] if mcp_server else []
    except Exception:
        return []


def k_agy(a):
    """Antigravity phân tích case (agy.py). act: status | dang_nhap | xem {text} | chay {id, text} | theo_doi {id} | huy.
    Kết quả lưu thành plan nháp của người đang dùng (retestDrafts) – cùng chỗ với plan Claude Desktop soạn."""
    import agy
    act = a.get("act") or "status"
    if act.startswith("lai"):
        return k_lai(a, act)
    if act == "status":
        return dict(agy.trang_thai(), chay=AGY["id"] if AGY["chay"] else "", lai=LAI["luot"].cid if _lai_dang() and LAI["luot"].uid == cur_uid() else "")
    if act == "huy":
        p = AGY["p"].get("p")
        if AGY["chay"] and p and p.poll() is None:      # chỉ dừng đúng tiến trình agy do app mở
            AGY["huy"] = True
            p.kill()
        return {"ok": True}
    dm = mcp_server.catalog_all(sys.modules[__name__])["menus"] if mcp_server else []
    text = str(a.get("text") or "")[:60000]
    try:
        if act == "dang_nhap":
            agy.dang_nhap()
            return {"ok": True}
        if act == "xem":
            return agy.phan_tich(text, dm, _man_hinh_cua, LOCAL / "agy", chi_xem=True)
    except agy.LoiAgy as e:
        raise RuntimeError(str(e))
    cid = str(a.get("id") or "").strip()
    if not re.match(r"^\d{1,10}$", cid):
        raise ValueError("Mã case phải là số")
    if act == "theo_doi":
        if (AGY["id"], AGY["ai"]) != (cid, cur_uid()):
            return {"chay": False, "loi": "Lượt phân tích này không còn – bấm Phân tích lại."}
        if AGY["chay"]:
            return {"chay": True, "giay": int(time.time() - AGY["luc"])}
        if AGY["loi"]:
            return {"chay": False, "loi": AGY["loi"]}
        k, now = AGY["kq"], datetime.datetime.now(datetime.timezone.utc).isoformat()
        n = {i["noi"] for i in k["items"]}
        doc = {"caseId": cid, "platform": "edusoft" if n & {"edusoft", "mau-in"} else next(iter(n & {"web", "app", "api"}), "edusoft"), "kind": "", "env": "", "items": k["items"],
               "why": k["why"], "by": "antigravity", "at": now, "updatedAt": now, "inputs": k["inputs"], "hoi": k["hoi"], "bo": k["bo"], "bu": k["bu"], "giay": k["giay"]}
        with LOCK:
            save_my("retestDrafts", my_case_id("retestDrafts", cid), doc)
        return {"chay": False, "doc": doc}
    if act != "chay" or len(text) < 80:
        raise ValueError("Chưa đọc được nội dung case – mở case trên ACS rồi thử lại.")
    with LOCK:
        if AGY["chay"] or _lai_dang():
            raise RuntimeError("Antigravity đang làm case #%s – mỗi lúc một case." % (AGY["id"] if AGY["chay"] else LAI["luot"].cid))
        AGY.update(id=cid, ai=cur_uid(), chay=True, luc=time.time(), kq=None, loi="", p={}, huy=False)

    def chay():
        try:
            AGY["kq"] = agy.phan_tich(text, dm, _man_hinh_cua, LOCAL / "agy", giu=AGY["p"])
        except Exception as e:                          # luồng nền: báo ra trang
            AGY["loi"] = "Đã dừng." if AGY["huy"] else str(e)[:600] or type(e).__name__
        AGY["chay"] = False
    threading.Thread(target=chay, daemon=True).start()
    return {"chay": True, "giay": 0}


def k_tfs_moi(a):
    """Code vừa đẩy lên TFS: đọc thẳng TFS lúc gọi (GET), không qua bản lưu."""
    import code_case
    try:
        return code_case.moi_nhat(int(a.get("n") or 30))
    except code_case.LoiTfs as e:
        return {"loi_doc": str(e)}


def k_bao_cao(a):
    """Báo cáo Word của một lượt test (bao_cao.lap). Ảnh lấy theo mã trong kho ảnh của app."""
    import bao_cao

    def anh(i):
        f = next(iter(ASSETS.glob(i + ".*")), None) if re.match(r"^[0-9a-f]{32}$", str(i)) else None
        return f.read_bytes() if f else None
    b = bao_cao.lap(a.get("doc") or {}, anh)
    return {"ok": True, "ket_luan": bao_cao.ket_luan((a.get("doc") or {}).get("muc") or [])[0], "data": base64.b64encode(b).decode("ascii")}


KIT_TOOLS = {"bao_cao": k_bao_cao, "agy": k_agy, "doc_nguoc": k_doc_nguoc, "ilspy": k_ilspy, "tfs_moi": k_tfs_moi, "case_code": k_case_code, "status": k_status, "send": k_send, "dong_san": k_dong_san, "list_results": k_list, "read_result": k_read_result, "read_file": k_read_file,
             "set_kit_dir": k_set_kit_dir, "install": k_install, "auto_setup": k_auto_setup, "find_edusoft": k_find_edusoft,
             "save_config": k_save_config, "mcp_status": k_mcp_status, "mcp_register": k_mcp_register, "set_kb_dir": k_set_kb_dir,
             "kb_hoc_case": k_kb_hoc_case, "open_kb": k_open_kb,
             "agent_start": k_agent_start, "run_direct": k_run_direct,
             "csdl": k_csdl, "web_login": k_web_login, "web_login_state": k_web_login_state}


# ------------------------------------------------------------------ tài khoản (chế độ --public)
AUTH = {"data": None}
FAILS = {}                                      # tên đăng nhập -> [số lần sai, khoá đến]
COOKIE = "aq_s"
LOGIN_RE = re.compile(r"^[a-z0-9._-]{2,40}$")


def auth_file():
    return LOCAL / "auth.json"


def pw_hash(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    return "pbkdf2$200000$%s$%s" % (salt, hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt.encode(), 200000).hex())


def pw_ok(pw, h):
    try:
        _, n, salt, dig = h.split("$")
        got = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt.encode(), int(n)).hex()
        return hmac.compare_digest(got, dig)
    except Exception:
        return False


def save_auth():
    LOCAL.mkdir(parents=True, exist_ok=True)
    tmp = auth_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(AUTH["data"], ensure_ascii=False, indent=1), "utf-8")
    os.replace(tmp, auth_file())


def load_auth():
    try:
        AUTH["data"] = json.loads(auth_file().read_text("utf-8"))
        return
    except FileNotFoundError:
        pass
    if not MODE["public"]:                         # app AQ Auto Test trên máy cá nhân: tài khoản mặc định admin / 1234
        AUTH["data"] = {"secret": secrets.token_hex(32), "users": {CFG.get("userId") or DEFAULT_USER: {
            "login": "admin", "name": CFG.get("userName") or "Quản trị", "admin": True, "pw": pw_hash("1234"), "ver": 1}}}
        save_auth()
        return
    pw = secrets.token_urlsafe(9)
    # admin đầu tiên giữ mã người dùng cũ để dữ liệu đã có (người tạo kịch bản, máy chạy test…) vẫn khớp
    AUTH["data"] = {"secret": secrets.token_hex(32), "users": {DEFAULT_USER: {
        "login": "admin", "name": CFG.get("userName") or "Quản trị", "admin": True, "pw": pw_hash(pw), "ver": 1}}}
    save_auth()
    (LOCAL / "mat-khau-admin-lan-dau.txt").write_text(
        "Tài khoản quản trị AQ Autotest Console\r\nTên đăng nhập: admin\r\nMật khẩu: %s\r\n"
        "Đăng nhập xong vào trang Tài khoản (/quan-tri) để đổi mật khẩu, thêm người dùng – rồi xoá file này.\r\n" % pw, "utf-8")
    print("Đã tạo tài khoản admin – mật khẩu ghi trong", LOCAL / "mat-khau-admin-lan-dau.txt")


def users():
    return AUTH["data"]["users"]


def find_login(login):
    for uid, u in users().items():
        if u.get("login") == login:
            return uid, u
    return None, None


def make_token(uid, u, days=30):
    body = "%s|%d|%d" % (uid, int(time.time()) + days * 86400, u.get("ver", 1))
    sig = hmac.new(AUTH["data"]["secret"].encode(), body.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(body.encode()).decode().rstrip("=") + "." + sig


def check_token(tok):
    try:
        b64, sig = tok.split(".")
        body = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode()
        if not hmac.compare_digest(hmac.new(AUTH["data"]["secret"].encode(), body.encode(), hashlib.sha256).hexdigest(), sig):
            return None
        uid, exp, ver = body.split("|")
        u = users().get(uid)
        if not u or int(exp) < time.time() or int(ver) != u.get("ver", 1):
            return None
        return uid
    except Exception:
        return None


def user_public(uid, u):
    return {"id": uid, "login": u.get("login"), "name": u.get("name") or u.get("login"), "admin": bool(u.get("admin"))}


def a_login(h, a):
    login = str(a.get("login") or "").strip().lower()
    pw = str(a.get("password") or "")
    f = FAILS.get(login)
    if f and f[1] > time.time():
        return h.send(429, {"error": "Sai quá nhiều lần – thử lại sau %d phút." % (int(f[1] - time.time()) // 60 + 1)})
    uid, u = find_login(login)
    if not u or not pw_ok(pw, u.get("pw", "")):
        f = FAILS.setdefault(login, [0, 0])
        f[0] += 1
        if f[0] >= 8:
            FAILS[login] = [0, time.time() + 600]
        time.sleep(0.6)
        return h.send(401, {"error": "Sai tên đăng nhập hoặc mật khẩu"})
    FAILS.pop(login, None)
    return h.send(200, {"ok": True}, extra={"Set-Cookie": h.cookie(make_token(uid, u), 30 * 86400)})


def a_account(h, a):
    """Đổi mật khẩu của mình; admin thêm / đặt lại mật khẩu / xoá người dùng."""
    me = users()[CUR.uid]
    act = a.get("action")
    with LOCK:
        if act == "password":
            if not pw_ok(str(a.get("old") or ""), me["pw"]):
                return h.send(400, {"error": "Mật khẩu hiện tại không đúng"})
            new = str(a.get("new") or "")
            if len(new) < (8 if MODE["public"] else 4):
                return h.send(400, {"error": "Mật khẩu mới phải từ %d ký tự" % (8 if MODE["public"] else 4)})
            me["pw"], me["ver"] = pw_hash(new), me.get("ver", 1) + 1
            save_auth()
            return h.send(200, {"ok": True}, extra={"Set-Cookie": h.cookie(make_token(CUR.uid, me), 30 * 86400)})
        if act == "name":
            me["name"] = str(a.get("name") or "").strip()[:60] or me["login"]
            save_auth()
            return h.send(200, {"ok": True})
        if not me.get("admin"):
            return h.send(403, {"error": "Chỉ quản trị mới làm được việc này"})
        if act == "add":
            login = str(a.get("login") or "").strip().lower()
            if not LOGIN_RE.match(login):
                return h.send(400, {"error": "Tên đăng nhập 2–40 ký tự: chữ thường không dấu, số, . _ -"})
            if find_login(login)[1]:
                return h.send(400, {"error": "Đã có tên đăng nhập " + login})
            pw = secrets.token_urlsafe(9)
            uid = "u_" + secrets.token_urlsafe(16).replace("-", "x").replace("_", "y")
            users()[uid] = {"login": login, "name": str(a.get("name") or "").strip()[:60] or login, "admin": bool(a.get("admin")),
                            "pw": pw_hash(pw), "ver": 1}
            save_auth()
            return h.send(200, {"ok": True, "password": pw})
        uid = str(a.get("id") or "")
        u = users().get(uid)
        if not u:
            return h.send(404, {"error": "Không có người dùng"})
        if act == "reset":
            pw = secrets.token_urlsafe(9)
            u["pw"], u["ver"] = pw_hash(pw), u.get("ver", 1) + 1
            save_auth()
            return h.send(200, {"ok": True, "password": pw})
        if act in ("delete", "admin"):
            if uid == CUR.uid:
                return h.send(400, {"error": "Không tự xoá / bỏ quyền quản trị của chính mình"})
            if act == "delete":
                users().pop(uid)
            else:
                u["admin"] = bool(a.get("admin"))
            save_auth()
            return h.send(200, {"ok": True})
    return h.send(400, {"error": "Thao tác không hợp lệ"})


LOGIN_HTML = """<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Đăng nhập – AQ Auto Test</title>
<script>(function(){try{var t=localStorage.getItem('aq-theme');if(t)document.documentElement.setAttribute('data-theme',t);}catch(e){}})();</script>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700&family=JetBrains+Mono:wght@500&display=swap"><style>
:root{--bg:#f4f4f2;--card:#fff;--in:#f8f8f6;--fg:#17181c;--dim:#3d4048;--mute:#646872;--line:#e3e3de;--line2:#cbcbc4;--acc:#2b5898;--acc2:#1f4a8a;--err:#c22f1d;--ok:#10764f;color-scheme:light}
:root[data-theme=dark]{--bg:#121316;--card:#1a1b1f;--in:#202126;--fg:#f0f0f1;--dim:#cbccd1;--mute:#9a9ca5;--line:#2c2d33;--line2:#42444c;--acc:#4f82c9;--acc2:#94b9ee;--err:#f0796a;--ok:#45bf8c;color-scheme:dark}
*{box-sizing:border-box}
body{position:relative;margin:0;min-height:100vh;display:grid;place-items:center;overflow-x:hidden;background:var(--bg);color:var(--fg);font:15px/1.5 "Be Vietnam Pro","Segoe UI",system-ui,sans-serif;padding:32px 16px}
h1,h2{font-family:"Be Vietnam Pro","Segoe UI",sans-serif;letter-spacing:-.01em;margin:0}
a{color:var(--acc2)}
.card{display:grid;grid-template-columns:1fr 1fr;width:100%;max-width:{W};border:1px solid var(--line);border-radius:16px;background:var(--card);overflow:hidden}
.side{display:flex;flex-direction:column;gap:18px;padding:40px;color:#fff;background:#2b5898}
.side svg{width:72px;height:72px;margin-left:-6px}.side path{fill:none;stroke:#fff;stroke-width:44;stroke-linecap:round;stroke-linejoin:round}
.side h1{font-size:1.7rem;line-height:1.2}.side p{margin:0;font-size:.95rem;max-width:34ch;color:#dfe8f5}
.panel{display:flex;flex-direction:column;justify-content:center;padding:44px 48px}
.panel h2{font-size:1.5rem}.panel>p,.sub{margin:8px 0 20px;color:var(--mute);font-size:.9rem}
label{display:block;margin:14px 0 7px;font-size:.8rem;font-weight:600;color:var(--dim)}
input{width:100%;height:46px;padding:0 13px;border:1px solid var(--line2);border-radius:11px;background:var(--in);color:var(--fg);font:inherit;font-size:.92rem;outline:none}
input:focus{border-color:var(--acc);box-shadow:0 0 0 3px color-mix(in srgb,var(--acc) 18%,transparent)}
button{height:46px;margin-top:22px;padding:0 16px;border:0;border-radius:11px;background:var(--acc);color:#fff;font:inherit;font-weight:600;cursor:pointer}
form button{width:100%}
button.ghost{height:auto;margin-top:0;padding:7px 11px;background:transparent;color:var(--acc2);border:1px solid var(--line2);font-size:.82rem;font-weight:500}
.err{color:var(--err);min-height:1.5em;margin-top:12px;font-size:.86rem}
.theme{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:22px;padding-top:16px;border-top:1px solid var(--line);color:var(--mute);font-size:.76rem}
.dots{display:flex;gap:6px}.dots button{height:32px;margin:0;padding:0 12px;background:none;color:var(--mute);border:1px solid var(--line2);border-radius:8px;font-size:.84rem}.dots button.on{color:var(--fg);border-color:var(--fg)}
.box{width:100%;max-width:{W};padding:32px;border:1px solid var(--line);border-radius:18px;background:var(--card);position:relative}
.box h1{font-size:1.5rem}.box>p{margin:6px 0 10px;color:var(--mute)}
h2.s{font-size:1rem;margin:26px 0 6px}
table{width:100%;border-collapse:collapse;margin-top:8px}td,th{text-align:left;padding:9px 8px;border-top:1px solid var(--line);font-size:.86rem}th{color:var(--mute);font-weight:600;font-size:.76rem}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:end}.row>div{flex:1;min-width:150px}.row label{margin-top:0}
@media(max-width:760px){.card{grid-template-columns:1fr;min-height:0;max-width:440px}.side{gap:12px;padding:24px}.side h1{font-size:1.3rem}.side p{display:none}.panel{padding:28px 24px}}
</style></head><body>{BODY}<script>
(function(){var d=document.getElementById('dots'),R=document.documentElement;if(R.getAttribute('data-theme')!=='dark')R.removeAttribute('data-theme');if(!d)return;
function draw(){var k=R.getAttribute('data-theme')==='dark';d.innerHTML='<button type="button" data-t="" class="'+(k?'':'on')+'">Sáng</button><button type="button" data-t="dark" class="'+(k?'on':'')+'">Tối</button>';}
d.onclick=function(e){var b=e.target.closest('button');if(!b)return;var t=b.dataset.t;try{localStorage.setItem('aq-ui','ban-test');if(t)localStorage.setItem('aq-theme',t);else localStorage.removeItem('aq-theme');}catch(x){}if(t)R.setAttribute('data-theme',t);else R.removeAttribute('data-theme');draw();};draw();})();
</script></body></html>"""

LOGIN_BODY = """<div class="card"><div class="side"><svg viewBox="250 115 520 540" aria-hidden="true"><path d="M665.7 409.4A200.5 200.5 0 1 0 615.2 484.1L748 636"/><path d="M522 373L412 482L541 234L748 636"/></svg>
<h1>AQ Auto Test</h1><p>Case của bạn trên ACS, plan test, chạy tự động trên Edusoft / Netweb và kết luận ở một chỗ.</p></div>
<div class="panel"><form id="f"><h2>Đăng nhập</h2><p class="sub">Dùng tài khoản được quản trị cấp để vào console.</p>
<label for="l">Tên đăng nhập</label><input id="l" autocomplete="username" autofocus required>
<label for="p">Mật khẩu</label><input id="p" type="password" autocomplete="current-password" required>
<button>Đăng nhập</button><div class="err" id="e"></div></form>
<div class="theme"><span>Giao diện</span><div class="dots" id="dots"></div></div></div></div><script>
document.getElementById('f').onsubmit=async function(ev){ev.preventDefault();var e=document.getElementById('e');e.textContent='';
var r=await fetch('login',{method:'POST',headers:{'Content-Type':'application/json','X-AQ':'1'},body:JSON.stringify({login:l.value,password:p.value})});
if(r.ok){location.href='./';return;}try{e.textContent=(await r.json()).error;}catch(x){e.textContent='Lỗi '+r.status;}};</script>"""

ACCOUNT_BODY = """<div class="box"><h1>Tài khoản</h1><p><a href="./">← Về console</a> · <a href="#" id="out">Đăng xuất</a></p>
<h2 class="s">Tên hiển thị</h2><div class="row"><div><input id="nm"></div><button class="ghost" id="nmb">Lưu</button></div>
<h2 class="s">Đổi mật khẩu</h2><div class="row"><div><label for="o">Mật khẩu hiện tại</label><input id="o" type="password" autocomplete="current-password"></div>
<div><label for="n">Mật khẩu mới (từ 8 ký tự)</label><input id="n" type="password" autocomplete="new-password"></div><button class="ghost" id="pwb">Đổi</button></div>
<div id="adm" hidden><h2 class="s">Người dùng</h2><table id="t"></table><h2 class="s">Thêm người dùng</h2>
<div class="row"><div><label for="al">Tên đăng nhập</label><input id="al" placeholder="vd: thuy.nt"></div><div><label for="an">Tên hiển thị</label><input id="an"></div>
<button class="ghost" id="ab">Thêm</button></div></div><div class="err" id="e"></div></div><script>
var E=document.getElementById('e'),ME=null;function say(t){E.textContent=t||'';}
async function call(a){var r=await fetch('api/account',{method:'POST',headers:{'Content-Type':'application/json','X-AQ':'1'},body:JSON.stringify(a)});
var j={};try{j=await r.json();}catch(x){}if(!r.ok)throw new Error(j.error||('Lỗi '+r.status));return j;}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
async function load(){ME=await (await fetch('api/me')).json();nm.value=ME.name||'';if(!ME.admin)return;adm.hidden=false;
var us=(await (await fetch('api/users')).json()).users;t.innerHTML='<tr><th>Đăng nhập</th><th>Tên</th><th>Quyền</th><th></th></tr>'+us.map(function(u){
return '<tr><td>'+esc(u.login)+'</td><td>'+esc(u.name)+'</td><td>'+(u.admin?'Quản trị':'Thành viên')+'</td><td>'+(u.id===ME.id?'(bạn)':
'<button class="ghost" data-a="reset" data-id="'+u.id+'">Đặt lại mật khẩu</button> <button class="ghost" data-a="admin" data-v="'+(u.admin?'':'1')+'" data-id="'+u.id+'">'+(u.admin?'Bỏ quản trị':'Cho quản trị')+'</button> <button class="ghost" data-a="delete" data-id="'+u.id+'">Xoá</button>')+'</td></tr>';}).join('');}
function newPw(who,pw){say('');alert('Mật khẩu của '+who+': '+pw+'\\n\\nGửi riêng cho người đó; họ đổi lại ở trang Tài khoản sau khi đăng nhập.');}
t.onclick=async function(ev){var b=ev.target.closest('button');if(!b)return;var a=b.dataset.a,id=b.dataset.id;
if(a==='delete'&&!confirm('Xoá người dùng này?'))return;try{var j=await call({action:a,id:id,admin:!!b.dataset.v});if(j.password)newPw('người dùng',j.password);load();}catch(x){say(x.message);}};
ab.onclick=async function(){try{var j=await call({action:'add',login:al.value,name:an.value});newPw(al.value,j.password);al.value=an.value='';load();}catch(x){say(x.message);}};
nmb.onclick=async function(){try{await call({action:'name',name:nm.value});say('Đã lưu tên.');}catch(x){say(x.message);}};
pwb.onclick=async function(){try{await call({action:'password',old:o.value,new:n.value});o.value=n.value='';say('Đã đổi mật khẩu.');}catch(x){say(x.message);}};
out.onclick=async function(ev){ev.preventDefault();await fetch('logout',{method:'POST',headers:{'X-AQ':'1'}});location.href='login';};
load().catch(function(x){say(x.message);});</script>"""


# ------------------------------------------------------------------ trang
def page_html():
    html = (WEB / "index.html").read_text("utf-8")
    for bid, fn in KIT_BLOCKS.items():
        f = KIT / fn
        if not f.exists():
            continue
        body = f.read_text("utf-8").replace("\r\n", "\n")
        tag = '<script type="text/plain" id="%s">\n' % bid
        i = html.find(tag)
        if i < 0:
            continue
        j = html.find("</script>", i)
        html = html[: i + len(tag)] + body + html[j:]
    ver = kit_version(KIT)
    if ver:
        html = re.sub(r"var KITVER='[^']*';", "var KITVER='%s';" % ver, html, count=1)
    js = lambda v: json.dumps(v).replace("<", "\\u003c")
    if MODE["public"]:
        u = users()[CUR.uid]
        boot = "window.AQ_SERVER={userId:%s,userName:%s,login:%s,admin:%s};" % (
            js(CUR.uid), js(u.get("name") or u.get("login")), js(u.get("login")), "true" if u.get("admin") else "false")
    elif MODE["auth"]:                               # app: đăng nhập thật nhưng vẫn là máy chạy test (có /api/kit)
        u = users()[CUR.uid]
        boot = "window.AQ_LOCAL={userId:%s,userName:%s};window.AQ_AUTH={login:%s,admin:%s};" % (
            js(CUR.uid), js(u.get("name") or u.get("login")), js(u.get("login")), "true" if u.get("admin") else "false")
        if APP:
            boot += ("window.AQ_APP={version:%s};document.addEventListener('DOMContentLoaded',function(){document.title='AQ Auto Test';});"
                     % js(APP.VERSION))
    else:
        boot = "window.AQ_LOCAL={userId:%s,userName:%s};" % (js(CFG["userId"]), js(CFG.get("userName") or ""))
        if APP:
            boot += ("window.AQ_APP={version:%s};document.addEventListener('DOMContentLoaded',function(){document.title='AQ Auto Test';});"
                     % js(APP.VERSION))
    head = ('<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '%s<script>%s</script><script src="claude-shim.js"></script></head><body>' % (APP_ICON if APP and not MODE["public"] else "", boot))
    return head + html + "</body></html>"


class H(BaseHTTPRequestHandler):
    server_version = "AQAutotest/1"

    def log_message(self, fmt, *args):
        if os.environ.get("AQ_DEBUG"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if MODE["public"]:
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            self.send_header("Referrer-Policy", "same-origin")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def jbody(self):
        b = self.body()
        return json.loads(b.decode("utf-8")) if b else {}

    def cookie(self, value, max_age):
        https = MODE["https"] or (self.headers.get("X-Forwarded-Proto") or "").lower() == "https"
        return "%s=%s; Path=%s/; Max-Age=%d; HttpOnly; SameSite=Lax%s" % (COOKIE, value, MODE["base"], max_age, "; Secure" if https else "")

    def guard(self):
        """Localhost: chỉ nhận yêu cầu từ chính trang localhost. --public: bắt đăng nhập.
        Lệnh ghi phải có header X-AQ (trang web lạ không gửi được header này qua trình duyệt)."""
        CUR.uid = None
        base = MODE["base"]
        if base:                                       # dưới IIS: bỏ đường dẫn con, trang dùng URL tương đối
            raw = urlparse(self.path).path
            if raw == base:
                self.send(301, "", "text/plain; charset=utf-8", {"Location": base + "/"})
                return False
            if raw.startswith(base + "/"):
                self.path = self.path[len(base):]
        if self.command != "GET" and self.headers.get("X-AQ") != "1":
            self.send(403, {"error": "forbidden"})
            return False
        if not MODE["public"]:
            host = (self.headers.get("Host") or "").split(":")[0]
            if host not in ("localhost", "127.0.0.1"):
                self.send(403, {"error": "forbidden"})
                return False
            if not MODE["auth"] and urlparse(self.path).path not in ("/api/mcp", "/api/mcp-lai"):
                return True
        path = urlparse(self.path).path
        if path == "/api/mcp" and not MODE["public"]:      # aq_mcp.py (Claude Desktop): token trong <local>/mcp.json thay cho đăng nhập
            tok = (self.headers.get("Authorization") or "")[7:]
            if MCP["token"] and hmac.compare_digest(tok.encode(), MCP["token"].encode()):
                CUR.uid = MCP["uid"] or CFG.get("lastUser") or CFG["userId"]
                return True
            self.send(401, {"error": "token MCP không đúng"})
            return False
        if path == "/api/mcp-lai" and not MODE["public"]:      # Antigravity đang tự test: token riêng của lượt, hết lượt là hết hiệu lực
            tok, l = (self.headers.get("Authorization") or "")[7:], LAI["luot"]
            if l and l.token and hmac.compare_digest(tok.encode(), l.token.encode()):
                CUR.uid = l.uid
                return True
            self.send(401, {"error": "token không đúng"})
            return False
        try:
            c = SimpleCookie(self.headers.get("Cookie") or "")
            CUR.uid = check_token(c[COOKIE].value) if COOKIE in c else None
        except Exception:
            CUR.uid = None
        if CUR.uid and MCP["uid"] != CUR.uid:
            MCP["uid"] = CUR.uid
            if not MODE["public"] and CFG.get("lastUser") != CUR.uid:
                CFG["lastUser"] = CUR.uid
                save_cfg(CFG)
        if CUR.uid or path in ("/login", "/logout", "/favicon.ico"):
            return True
        if path == "/api/acs-mcp/callback" and self.command == "GET":   # trình duyệt ngoài quay về sau khi đăng nhập ACS: state dùng một lần thay cho cookie
            return True
        if self.command == "GET" and not path.startswith(("/api/", "/_blob/")):
            self.send(302, "", "text/plain; charset=utf-8", {"Location": MODE["base"] + "/login"})
        else:
            self.send(401, {"error": "Cần đăng nhập lại", "code": "login"})
        return False

    def acs_mcp(self, act, a):
        """Kết nối ACS bằng MCP (acs_mcp.py) – mỗi người một phiên, chỉ đọc."""
        import acs_mcp as M
        S, uid = sys.modules[__name__], cur_uid()
        host = self.headers.get("Host") or "127.0.0.1"
        if not MODE["public"]:
            host = "127.0.0.1:%d" % self.server.server_address[1]
        https = MODE["https"] or (self.headers.get("X-Forwarded-Proto") or "").lower() == "https"
        rd = "%s://%s%s/api/acs-mcp/callback" % ("https" if https else "http", host, MODE["base"])
        try:
            if act == "status":
                return self.send(200, dict(M.trang_thai(S, uid, rd), admin=is_admin()))
            if act == "config":
                if not is_admin():
                    return self.send(403, {"error": "Chỉ quản trị đổi được cấu hình kết nối"})
                M.cau_hinh(S, a)
                return self.send(200, M.trang_thai(S, uid, rd))
            if act == "login":
                return self.send(200, M.bat_dau(S, uid, rd))
            if act == "logout":
                M.dang_xuat(S, uid)
                return self.send(200, {"ok": True})
            if act == "tools":
                return self.send(200, {"tools": M.cong_cu(S, uid)})
            if act == "call":
                return self.send(200, M.goi(S, uid, a.get("tool"), a.get("args")))
        except M.LoiAcs as e:
            return self.send(422, {"error": str(e), "code": e.code})
        return self.send(404, {"error": "not found"})

    def do_GET(self):
        if not self.guard():
            return
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self.send(200, page_html(), "text/html; charset=utf-8")
            if MODE["auth"] and u.path == "/login":
                if CUR.uid:
                    return self.send(302, "", "text/plain; charset=utf-8", {"Location": MODE["base"] + "/"})
                body = LOGIN_BODY if MODE["public"] else LOGIN_BODY.replace("AUTOTEST CONSOLE", "AQ AUTO TEST")
                return self.send(200, LOGIN_HTML.replace("{W}", "880px").replace("{BODY}", body), "text/html; charset=utf-8")
            if MODE["auth"] and u.path == "/quan-tri":
                body = ACCOUNT_BODY if MODE["public"] else ACCOUNT_BODY.replace("từ 8 ký tự", "từ 4 ký tự")
                return self.send(200, LOGIN_HTML.replace("{W}", "760px").replace("{BODY}", body), "text/html; charset=utf-8")
            if u.path == "/api/users":
                if not MODE["auth"]:
                    return self.send(200, {"users": [{"id": CFG["userId"], "name": CFG.get("userName") or ""}]})
                return self.send(200, {"users": [user_public(k, v) for k, v in users().items()]})
            if u.path in ("/edusoft-catalog.json", "/web-catalog.json"):   # danh mục màn hình Edusoft (tools/lap_danh_muc.py) · trang web (tools/danh_muc_web.py)
                f = WEB / u.path[1:]
                if not f.exists():
                    return self.send(404, {"error": "Chưa có danh mục màn hình"})
                b = f.read_bytes()
                if "gzip" in (self.headers.get("Accept-Encoding") or ""):
                    import gzip
                    return self.send(200, gzip.compress(b, 6), "application/json; charset=utf-8", {"Content-Encoding": "gzip"})
                return self.send(200, b, "application/json; charset=utf-8")
            if u.path == "/thay-doi.json":                 # nhật ký thay đổi (tools/dong_goi_app.py tạo lúc build app)
                f = WEB / "thay-doi.json"
                return self.send(200, f.read_bytes() if f.exists() else b'{"items":[]}', "application/json; charset=utf-8")
            if u.path == "/claude-shim.js":
                return self.send(200, (WEB / "claude-shim.js").read_bytes(), "text/javascript; charset=utf-8")
            if u.path.startswith("/_blob/"):
                p = asset_path(unquote(u.path[7:]))
                if not p:
                    return self.send(404, {"error": "not found"})
                ct = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
                extra = {"Cache-Control": "private, max-age=31536000, immutable", "Content-Security-Policy": "sandbox"}
                if not (ct.startswith(("image/", "video/", "audio/")) and ct != "image/svg+xml" or ct == "application/pdf"):
                    ct = "application/octet-stream"            # file đính kèm lạ (html, svg…): tải về, không mở trong trang
                    extra["Content-Disposition"] = 'attachment; filename="%s"' % p.name
                return self.send(200, p.read_bytes(), ct, extra)
            if APP and u.path == "/api/app/info":
                return self.send(200, APP.info())
            if u.path == "/api/data/export":
                if MODE["auth"] and not users()[CUR.uid].get("admin"):
                    return self.send(403, {"error": "Chỉ tài khoản quản trị được xuất dữ liệu"})
                b, n = export_zip()
                fn = "AQ-du-lieu-%s.zip" % time.strftime("%Y%m%d-%H%M")
                return self.send(200, b, "application/zip", {"Content-Disposition": 'attachment; filename="%s"' % fn})
            if u.path == "/api/acs-mcp/callback":
                import acs_mcp
                try:
                    acs_mcp.ket_thuc(sys.modules[__name__], q)
                    t = "Đã đăng nhập ACS. Đóng thẻ này và quay lại AQ Auto Test."
                except acs_mcp.LoiAcs as e:
                    t = str(e)
                t = t.replace("&", "&amp;").replace("<", "&lt;")
                return self.send(200, LOGIN_HTML.replace("{W}", "560px").replace("{BODY}", '<div class="box"><h1>Kết nối ACS</h1><p>%s</p></div>' % t),
                                 "text/html; charset=utf-8", {"Referrer-Policy": "no-referrer"})
            if u.path == "/api/kb/graph":                  # bản đồ nghiệp vụ dựng từ ghi chú kb/ (vault đã chọn) – trang Test sau sửa lỗi
                if not kb_graph:
                    return self.send(404, {"error": "not found"})
                kb = mcp_server.kb_dir(sys.modules[__name__])[0] if mcp_server else ROOT / "kb"
                g = kb_graph.build(kb)
                return self.send(200, g if g["data"] else {"error": "Không có ghi chú Du-lieu/ trong " + kb.name})
            if u.path == "/api/rev":
                return self.send(200, {"rev": data_signature()})
            if u.path == "/api/db":
                return self.send(200, {"docs": my_docs(q.get("path"))})
            if u.path == "/api/doc":
                v = my_doc(q.get("path"), q.get("id"))
                return self.send(200, {"exists": v is not None, "data": v})
            if u.path == "/api/users/stats":
                if not is_admin():
                    return self.send(403, {"error": "Chỉ quản trị xem được"})
                us = [user_public(k, v) for k, v in users().items()] if MODE["auth"] else [
                    {"id": CFG["userId"], "name": CFG.get("userName") or "", "login": "", "admin": True}]
                return self.send(200, {"users": us, "stats": user_stats(), "auth": MODE["auth"]})
            if u.path == "/api/me":
                if MODE["auth"]:
                    return self.send(200, user_public(CUR.uid, users()[CUR.uid]))
                return self.send(200, {"id": CFG["userId"], "name": CFG.get("userName") or ""})
            return self.send(404, {"error": "not found"})
        except Denied as e:
            return self.send(403, {"error": str(e), "code": "denied"})
        except ValueError as e:
            return self.send(400, {"error": str(e)})

    def do_POST(self):
        if not self.guard():
            return
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if MODE["auth"] and u.path == "/login":
                return a_login(self, self.jbody())
            if MODE["auth"] and u.path == "/logout":
                return self.send(200, {"ok": True}, extra={"Set-Cookie": self.cookie("", 0)})
            if MODE["auth"] and u.path == "/api/account":
                return a_account(self, self.jbody())
            if u.path == "/api/mcp":                      # Claude Desktop qua aq_mcp.py (đã kiểm token ở guard)
                if not mcp_server or MODE["public"]:
                    return self.send(404, {"error": "not found"})
                try:
                    msg = self.jbody()
                except ValueError:
                    return self.send(200, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
                res = mcp_server.handle(sys.modules[__name__], msg, os.environ.get("AQ_APP_VERSION", ""))
                return self.send(202, b"", "text/plain") if res is None else self.send(200, res)
            if u.path == "/api/mcp-lai" and not MODE["public"]:      # Antigravity tự test (đã kiểm token ở guard)
                res = LAI["luot"].mcp(self.jbody())
                return self.send(202, b"", "text/plain") if res is None else self.send(200, res)
            if u.path == "/api/db":                       # add
                doc_id = uuid.uuid4().hex[:20]
                with LOCK:
                    save_my(q.get("path"), doc_id, self.jbody())
                return self.send(200, {"id": doc_id})
            if u.path.startswith("/api/acs-mcp/"):
                return self.acs_mcp(u.path[13:], self.jbody())
            if u.path == "/api/data/clear":
                if not is_admin():
                    return self.send(403, {"error": "Chỉ tài khoản quản trị được dọn dữ liệu"})
                if self.jbody().get("confirm") != "XOA":
                    return self.send(400, {"error": "Chưa xác nhận xoá"})
                return self.send(200, clear_test_data())
            if u.path == "/api/assets":
                return self.send(200, save_asset(self.body(), self.headers.get("Content-Type")))
            if u.path == "/api/data/import":
                if MODE["auth"] and not users()[CUR.uid].get("admin"):
                    return self.send(403, {"error": "Chỉ tài khoản quản trị được nhập dữ liệu"})
                return self.send(200, import_zip(self.body()))
            if APP and u.path.startswith("/api/app/") and not MODE["public"]:
                if u.path == "/api/app/quit":
                    return self.send(200, APP.quit_app())
                return self.send(404, {"error": "not found"})
            if u.path.startswith("/api/kit/"):
                tool = u.path[9:]
                if tool not in KIT_TOOLS:
                    return self.send(404, {"error": "Không có công cụ " + tool})
                if MODE["public"]:                         # server không phải máy chạy test
                    return self.send(422, {"error": "Bản console trên server không điều khiển trực tiếp máy chạy test."})
                try:
                    return self.send(200, KIT_TOOLS[tool](self.jbody()))
                except (RuntimeError, ValueError, OSError) as e:
                    return self.send(422, {"error": str(e)})
            return self.send(404, {"error": "not found"})
        except Denied as e:
            return self.send(403, {"error": str(e), "code": "denied"})
        except ValueError as e:
            return self.send(400, {"error": str(e)})

    def do_PUT(self):                                    # set
        if not self.guard():
            return
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            data = self.jbody()
            with LOCK:
                save_my(q.get("path"), q.get("id"), data)
            return self.send(200, {"ok": True})
        except Denied as e:
            return self.send(403, {"error": str(e), "code": "denied"})
        except ValueError as e:
            return self.send(400, {"error": str(e)})

    def do_PATCH(self):                                  # update (gộp trường cấp 1)
        if not self.guard():
            return
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            patch = self.jbody()
            with LOCK:
                f = doc_file(q.get("path"), q.get("id"))
                cur = read_doc(f) if f.exists() else None
                if cur is None:
                    return self.send(404, {"error": "Không có bản ghi", "code": "not_found"})
                if not can_see(own_col(q.get("path")), cur):
                    deny(cur)
                if own_col(q.get("path")):
                    patch.pop("owner", None)
                    cur.setdefault("owner", owner_of(cur) or cur_uid())
                for k, v in patch.items():
                    if isinstance(v, dict) and v.get("__delete__") is True:
                        cur.pop(k, None)
                    else:
                        cur[k] = v
                write_doc(f, cur)
            return self.send(200, {"ok": True})
        except Denied as e:
            return self.send(403, {"error": str(e), "code": "denied"})
        except ValueError as e:
            return self.send(400, {"error": str(e)})

    def do_DELETE(self):
        if not self.guard():
            return
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            with LOCK:
                f = doc_file(q.get("path"), q.get("id"))
                if f.exists():
                    cur = read_doc(f) or {}
                    if not can_see(own_col(q.get("path")), cur):
                        deny(cur)
                    f.unlink()
                    REV["n"] += 1
            return self.send(200, {"ok": True})
        except Denied as e:
            return self.send(403, {"error": str(e), "code": "denied"})
        except ValueError as e:
            return self.send(400, {"error": str(e)})


def main():
    global DATA, LOCAL, ASSETS, CFG_FILE, CFG, KB_APP
    ap = argparse.ArgumentParser(description="AQ Autotest Console")
    ap.add_argument("--port", type=int, default=int(CFG.get("port") or 8787))
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--public", action="store_true", help="chạy trên server có domain: bắt đăng nhập, nhận mọi tên miền")
    ap.add_argument("--host", default=None, help="địa chỉ nghe (mặc định 127.0.0.1; --public mặc định 0.0.0.0)")
    ap.add_argument("--data", help="thư mục dữ liệu (mặc định data/ cạnh server.py)")
    ap.add_argument("--local", help="thư mục riêng của máy (mặc định local/)")
    ap.add_argument("--cert", help="file chứng chỉ HTTPS (.pem) – chạy https trực tiếp")
    ap.add_argument("--key", help="file khoá riêng của chứng chỉ (.pem)")
    ap.add_argument("--base", default="", help="đường dẫn con khi chạy sau IIS, vd /aqautotest")
    a = ap.parse_args()
    if a.data:
        DATA = Path(a.data).resolve()
        ASSETS = DATA / "assets"
    if a.local:
        LOCAL = Path(a.local).resolve()
        CFG_FILE = LOCAL / "config.json"
        CFG = load_cfg()
    MODE["public"] = a.public
    MODE["auth"] = a.public or (APP is not None and not os.environ.get("AQ_APP_NO_LOGIN"))
    MODE["base"] = "/" + a.base.strip("/") if a.base.strip("/") else ""
    if not CFG_FILE.exists():
        save_cfg(CFG)
    if MODE["auth"]:
        load_auth()
    try:
        KB_APP = app_kb()
    except OSError as e:
        print("Không chuẩn bị được KB của app:", e)
    host = a.host or ("0.0.0.0" if a.public else "127.0.0.1")
    srv = ThreadingHTTPServer((host, a.port), H)
    MO["cong"] = srv.server_address[1]
    if mcp_server and not a.public:
        try:
            MCP["token"] = mcp_server.write_conn_file(sys.modules[__name__], a.port)
        except OSError as e:
            print("Không ghi được mcp.json:", e)
    if a.cert:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(a.cert, a.key or None)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
        MODE["https"] = True
    url = "%s://%s:%d/" % ("https" if a.cert else "http", "localhost" if host in ("127.0.0.1", "0.0.0.0") else host, a.port)
    print("AQ Autotest Console%s: %s   (Ctrl+C để dừng)" % (" (server, cần đăng nhập)" if a.public else "", url))
    print("Dữ liệu: %s   ·   Thư mục bộ test: %s" % (DATA, CFG.get("kitDir") or "(chưa khai báo)"))
    if not a.no_browser and not a.public:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
