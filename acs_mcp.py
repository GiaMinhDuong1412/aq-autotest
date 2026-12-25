"""Kết nối ACS bằng MCP (cùng máy chủ với connector "Aqtech MCP" trên claude.ai) – đọc case theo thời gian thực.

Mỗi người dùng đăng nhập ACS bằng tài khoản của mình (OAuth 2.1 + PKCE); app chỉ thấy đúng case tài khoản đó được xem.
CHỈ ĐỌC: chỉ gọi các công cụ trong DOC; ghi kết quả vào case vẫn theo luồng cũ, người test tự bấm.
Cấu hình và phiên nằm ở <local>/acs-mcp.json trên máy này (không vào git, không gửi ra trang). Chỉ thư viện chuẩn.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

URL = os.environ.get("AQ_ACS_MCP") or "https://acs.aqtech.io.vn/mcp"
DOC = ("chay_query", "doc_case", "doc_muc", "tim_case_tuong_tu", "tim_trong_tai_lieu", "xem_anh_case", "case_danh_muc", "run_sql")
BANG = {"kb.cases", "cs.queries", "cs.query_folders", "cs.case_comments", "cs.case_history"}   # bảng trang cần đọc
KHOA = threading.RLock()
CHO = {}                                        # state -> đăng nhập đang chờ
PHIEN = {}                                      # uid -> Mcp-Session-Id
CC = {}                                         # uid -> (lúc, danh sách công cụ)


class LoiAcs(Exception):
    def __init__(self, msg, code="tool_error"):
        super().__init__(msg)
        self.code = code


def _tep(S):
    return S.LOCAL / "acs-mcp.json"


def doc_ch(S):
    try:
        d = json.loads(_tep(S).read_text("utf-8"))
    except Exception:
        d = {}
    d.setdefault("url", URL)
    d.setdefault("tokens", {})
    return d


def ghi_ch(S, d):
    S.LOCAL.mkdir(parents=True, exist_ok=True)
    t = _tep(S).with_suffix(".tmp")
    t.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
    try:
        os.chmod(t, 0o600)
    except OSError:
        pass
    os.replace(t, _tep(S))


def _url_ok(u):
    p = urllib.parse.urlparse(str(u or ""))
    if p.scheme == "https" and p.hostname or p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost"):
        return u
    raise LoiAcs("Địa chỉ MCP phải là https://…")


class _KhongChuyen(urllib.request.HTTPRedirectHandler):   # không mang token sang máy chủ khác khi bị chuyển hướng
    def redirect_request(self, *a, **k):
        return None


MO = urllib.request.build_opener(_KhongChuyen)


def _goi(url, body=None, headers=None, timeout=40):
    """→ (mã, header, bytes). Không ném lỗi HTTP."""
    req = urllib.request.Request(_url_ok(url), data=body, headers=dict({"User-Agent": "aq-auto-test"}, **(headers or {})))
    try:
        with MO.open(req, timeout=timeout) as r:
            return r.status, r.headers, r.read(30 * 1024 * 1024)
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read(200000)
    except OSError as e:
        raise LoiAcs("Không nối được ACS (%s) – kiểm tra mạng / VPN." % type(e).__name__, "offline")


def _json(b):
    try:
        return json.loads(b)
    except ValueError:
        return None


def _meta(url):
    """Máy chủ cấp quyền của địa chỉ MCP (RFC 9728 → RFC 8414)."""
    p = urllib.parse.urlparse(url)
    goc = "%s://%s" % (p.scheme, p.netloc)
    rs = None
    for u in (goc + "/.well-known/oauth-protected-resource" + p.path.rstrip("/"), goc + "/.well-known/oauth-protected-resource"):
        c, _, b = _goi(u)
        rs = _json(b) if c == 200 else None
        if rs:
            break
    asv = ((rs or {}).get("authorization_servers") or [goc])[0].rstrip("/")
    q = urllib.parse.urlparse(asv)
    for u in ("%s://%s/.well-known/oauth-authorization-server%s" % (q.scheme, q.netloc, q.path), asv + "/.well-known/oauth-authorization-server"):
        c, _, b = _goi(u)
        m = _json(b) if c == 200 else None
        if m and m.get("authorization_endpoint") and m.get("token_endpoint"):
            return m, (rs or {}).get("resource") or url, (rs or {}).get("scopes_supported") or []
    raise LoiAcs("ACS không trả thông tin đăng nhập MCP.")


def trang_thai(S, uid, redirect):
    d = doc_ch(S)
    t = d["tokens"].get(uid) or {}
    return {"url": d["url"], "co_client": bool(d.get("client_id")), "client_id": d.get("client_id") or "", "dang_nhap": bool(t.get("access")),
            "luc": t.get("luc"), "redirect": d.get("redirect") or redirect, "cong_cu": list(DOC)}


def cau_hinh(S, a):
    """Quản trị nhập địa chỉ, client id / secret (do người quản lý ACS cấp). Đổi client thì mọi phiên cũ phải đăng nhập lại."""
    with KHOA:
        d = doc_ch(S)
        cu = (d["url"], d.get("client_id"))
        if a.get("url"):
            d["url"] = _url_ok(str(a["url"]).strip())
        if "client_id" in a:
            d["client_id"] = str(a["client_id"] or "").strip()[:200]
        if a.get("client_secret"):                  # để trống = giữ secret đang có
            d["client_secret"] = str(a["client_secret"]).strip()[:400]
        if "redirect" in a:
            d["redirect"] = str(a["redirect"] or "").strip()[:300]
        if (d["url"], d.get("client_id")) != cu:
            d["tokens"] = {}
            PHIEN.clear()
        ghi_ch(S, d)


def bat_dau(S, uid, redirect):
    """→ địa chỉ trang đăng nhập ACS."""
    d = doc_ch(S)
    m, res, sc = _meta(d["url"])
    redirect = d.get("redirect") or redirect
    if not d.get("client_id"):
        if not m.get("registration_endpoint"):
            raise LoiAcs("ACS chưa cho app tự đăng ký kết nối. Nhờ người quản lý ACS cấp Client ID / Secret cho app với địa chỉ quay về %s, "
                         "rồi nhập ở Thiết lập ACS." % redirect, "need_client")
        c, _, b = _goi(m["registration_endpoint"], json.dumps({
            "client_name": "AQ Auto Test", "redirect_uris": [redirect], "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"], "token_endpoint_auth_method": "client_secret_post"}).encode(), {"Content-Type": "application/json"})
        r = _json(b) or {}
        if c not in (200, 201) or not r.get("client_id"):
            raise LoiAcs("ACS từ chối đăng ký kết nối (mã %d)." % c)
        with KHOA:
            d = doc_ch(S)
            d["client_id"], d["client_secret"] = r["client_id"], r.get("client_secret") or ""
            ghi_ch(S, d)
    ver, state = secrets.token_urlsafe(48), secrets.token_urlsafe(24)
    now = time.time()
    for k in [k for k, v in CHO.items() if v["het"] < now]:
        CHO.pop(k, None)
    CHO[state] = {"uid": uid, "ver": ver, "redirect": redirect, "tok": m["token_endpoint"], "res": res, "het": now + 900}
    q = {"response_type": "code", "client_id": d["client_id"], "redirect_uri": redirect, "state": state, "resource": res,
         "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).decode().rstrip("="), "code_challenge_method": "S256"}
    if sc:
        q["scope"] = " ".join(sc)
    a = _url_ok(m["authorization_endpoint"])
    return {"url": a + ("&" if "?" in a else "?") + urllib.parse.urlencode(q)}


def _xin_token(S, d, tok_url, uid, form):
    form = dict(form, client_id=d.get("client_id") or "")
    if d.get("client_secret"):
        form["client_secret"] = d["client_secret"]
    c, _, b = _goi(tok_url, urllib.parse.urlencode(form).encode(), {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    r = _json(b) or {}
    if c != 200 or not r.get("access_token"):
        raise LoiAcs("ACS không cấp phiên (%s)." % str(r.get("error") or "mã %d" % c)[:80], "login")
    with KHOA:
        d = doc_ch(S)
        cu = d["tokens"].get(uid) or {}
        d["tokens"][uid] = {"access": r["access_token"], "refresh": r.get("refresh_token") or cu.get("refresh") or "", "tok": tok_url,
                            "het": time.time() + int(r.get("expires_in") or 3600), "luc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        ghi_ch(S, d)
        PHIEN.pop(uid, None)
        return d["tokens"][uid]


def ket_thuc(S, q):
    """ACS chuyển về kèm code + state → đổi lấy phiên."""
    w = CHO.pop(str(q.get("state") or ""), None)
    if not w or w["het"] < time.time():
        raise LoiAcs("Lượt đăng nhập đã hết hạn – bấm Đăng nhập ACS lại.")
    if q.get("error") or not q.get("code"):
        raise LoiAcs("ACS báo: %s" % str(q.get("error_description") or q.get("error") or "không có mã")[:160])
    _xin_token(S, doc_ch(S), w["tok"], w["uid"], {"grant_type": "authorization_code", "code": q["code"], "redirect_uri": w["redirect"],
                                                   "code_verifier": w["ver"], "resource": w["res"]})


def dang_xuat(S, uid):
    with KHOA:
        d = doc_ch(S)
        d["tokens"].pop(uid, None)
        ghi_ch(S, d)
        PHIEN.pop(uid, None)


def _token(S, uid, moi=False):
    with KHOA:
        d = doc_ch(S)
        t = d["tokens"].get(uid)
        if not t:
            raise LoiAcs("Chưa đăng nhập ACS (MCP).", "login")
        if moi or t["het"] - 60 < time.time():
            if not t.get("refresh"):
                raise LoiAcs("Phiên ACS đã hết – đăng nhập lại.", "login")
            t = _xin_token(S, d, t["tok"], uid, {"grant_type": "refresh_token", "refresh_token": t["refresh"]})
        return d["url"], t["access"]


def _tin(b, ctype, mid):
    """Trả lời JSON hoặc SSE → bản tin JSON-RPC có id khớp."""
    if "event-stream" in (ctype or ""):
        for ev in re.split(r"\r?\n\r?\n", b.decode("utf-8", "replace")):
            m = _json("\n".join(x[5:].lstrip() for x in ev.splitlines() if x.startswith("data:")) or "null")
            for x in m if isinstance(m, list) else [m]:
                if isinstance(x, dict) and x.get("id") == mid:
                    return x
        return None
    m = _json(b)
    return next((x for x in m if x.get("id") == mid), None) if isinstance(m, list) else m


def _rpc(S, uid, method, params=None, lan=0):
    url, acc = _token(S, uid)
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "Authorization": "Bearer " + acc}
    if method != "initialize":
        if uid not in PHIEN:
            r = _rpc(S, uid, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "aq-auto-test", "version": "1"}}, lan)
            PHIEN[uid] = dict(PHIEN.get(uid) or {}, ver=r.get("protocolVersion") or "2025-06-18")
            _goi(url, json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode(), dict(h, **_hp(uid)))
        h.update(_hp(uid))
    mid = secrets.randbelow(1 << 30)
    c, hd, b = _goi(url, json.dumps({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}).encode(), h, 90)
    if c == 401 and lan == 0:
        _token(S, uid, True)
        PHIEN.pop(uid, None)
        return _rpc(S, uid, method, params, 1)
    if c == 404 and method != "initialize" and lan == 0:        # phiên MCP hết: mở lại
        PHIEN.pop(uid, None)
        return _rpc(S, uid, method, params, 1)
    if c == 401:
        raise LoiAcs("Phiên ACS đã hết – đăng nhập lại.", "login")
    m = _tin(b, hd.get("Content-Type"), mid) if c == 200 else None
    if not m:
        raise LoiAcs("MCP của ACS trả lỗi %d." % c)
    if m.get("error"):
        raise LoiAcs("ACS: %s" % str(m["error"].get("message") or m["error"])[:300])
    if method == "initialize":
        PHIEN[uid] = {"sid": hd.get("Mcp-Session-Id")}
    return m.get("result") or {}


def _hp(uid):
    p = PHIEN.get(uid) or {}
    o = {"MCP-Protocol-Version": p.get("ver") or "2025-06-18"}
    if p.get("sid"):
        o["Mcp-Session-Id"] = p["sid"]
    return o


def cong_cu(S, uid):
    """Công cụ ĐỌC mà ACS đang có, kèm mô tả tham số (nhớ 10 phút)."""
    c = CC.get(uid)
    if c and time.time() - c[0] < 600:
        return c[1]
    ds, cur = [], None
    for _ in range(10):
        r = _rpc(S, uid, "tools/list", {"cursor": cur} if cur else {})
        ds += r.get("tools") or []
        cur = r.get("nextCursor")
        if not cur:
            break
    ds = [{"name": t["name"], "description": str(t.get("description") or "")[:1500], "inputSchema": t.get("inputSchema") or {}} for t in ds if t.get("name") in DOC]
    CC[uid] = (time.time(), ds)
    return ds


def sql_ok(q):
    """Chỉ một câu SELECT trên các bảng trong BANG (ACS cũng tự chặn mọi lệnh ghi)."""
    t = re.sub(r"'(?:[^']|'')*'", "''", str(q or ""))
    if len(str(q)) > 20000 or not re.match(r"\s*select\b", t, re.I) or re.search(r";|--|/\*|\"|\$", t):
        return False
    if re.search(r"\b(insert|update|delete|merge|drop|alter|create|grant|truncate|copy|call|do|into|set|execute)\b", t, re.I):
        return False
    ten = re.findall(r"\b(?:from|join)\s+([a-z_][\w.]*)", t, re.I)
    return bool(ten) and all(x.lower() in BANG or x.lower() in ("jsonb_each", "unnest") for x in ten) and set(re.findall(r"\b(?:kb|cs|cst|sandbox)\.\w+", t.lower())) <= BANG


def goi(S, uid, tool, args):
    if tool not in DOC:
        raise LoiAcs("App chỉ đọc ACS qua MCP – không gọi công cụ " + str(tool)[:60])
    if tool == "run_sql" and not sql_ok((args or {}).get("sql") if isinstance(args, dict) else ""):
        raise LoiAcs("App chỉ chạy câu SELECT trên bảng case của ACS.")
    r = _rpc(S, uid, "tools/call", {"name": tool, "arguments": args if isinstance(args, dict) else {}})
    txt = "\n".join(x.get("text") or "" for x in r.get("content") or [] if x.get("type") == "text")
    if r.get("isError"):
        raise LoiAcs("ACS: " + txt[:400])
    pl = r.get("structuredContent")
    if pl is None:
        pl = _json(txt) if txt.strip()[:1] in "{[" else None
    return {"content": r.get("content") or [], "structuredContent": r.get("structuredContent"), "payload": txt if pl is None else pl}
