# -*- coding: utf-8 -*-
"""Thử server.py ở chế độ có đăng nhập, trên thư mục tạm: dữ liệu theo từng người, quyền quản trị, dọn dữ liệu test, và kết nối ACS bằng MCP
(máy chủ MCP + OAuth giả chạy trong tiến trình này). Không đụng data/ local/ thật, không ra mạng.   python tools/thu_server.py"""
import base64, hashlib, io, json, os, re, socket, sys, tempfile, threading, urllib.error, urllib.parse, urllib.request, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.update(NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
for k in ("AQ_APP_HOME", "AQ_ACS_RELAY"):
    os.environ.pop(k, None)
import server as S, acs_mcp  # noqa: E402

LOI, N = [], [0]


def dung(ten, ok, them=""):
    N[0] += 1
    if not ok:
        LOI.append("%s %s" % (ten, them))


class May(BaseHTTPRequestHandler):
    """ACS giả: OAuth (PKCE, client secret, refresh) + MCP trả SSE."""
    tok, ref, code, goi = {"A1"}, {}, {}, []

    def log_message(self, *a):
        pass

    def tra(self, c, d, ct="application/json", h=None):
        b = d if isinstance(d, bytes) else json.dumps(d).encode()
        self.send_response(c)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(b)))
        for k, v in (h or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        g = "http://127.0.0.1:%d" % self.server.server_address[1]
        if self.path == "/.well-known/oauth-protected-resource/mcp":
            return self.tra(200, {"resource": g + "/mcp", "authorization_servers": [g]})
        if self.path == "/.well-known/oauth-authorization-server":
            return self.tra(200, {"authorization_endpoint": g + "/authorize", "token_endpoint": g + "/token"})
        self.tra(404, {})

    def do_POST(self):
        b = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path == "/token":
            q = {k: v[0] for k, v in urllib.parse.parse_qs(b.decode()).items()}
            if q.get("client_id") != "cid" or q.get("client_secret") != "bi-mat":
                return self.tra(401, {"error": "invalid_client"})
            if q["grant_type"] == "authorization_code":
                ch = base64.urlsafe_b64encode(hashlib.sha256(q["code_verifier"].encode()).digest()).decode().rstrip("=")
                if May.code.pop(q["code"], None) != ch:
                    return self.tra(400, {"error": "invalid_grant"})
            elif q.get("refresh_token") != "R1":
                return self.tra(400, {"error": "invalid_grant"})
            t = "T%d" % (len(May.tok) + 1)
            May.tok.add(t)
            return self.tra(200, {"access_token": t, "refresh_token": "R1", "expires_in": 3600})
        if (self.headers.get("Authorization") or "")[7:] not in May.tok:
            return self.tra(401, {"error": "invalid_token"})
        m = json.loads(b)
        May.goi.append((m["method"], self.headers.get("Mcp-Session-Id")))
        if "id" not in m:
            return self.tra(202, b"")
        if m["method"] != "initialize" and self.headers.get("Mcp-Session-Id") != "S1":
            return self.tra(404, {})
        r = {"initialize": {"protocolVersion": "2025-06-18"},
             "tools/list": {"tools": [{"name": "doc_case", "inputSchema": {"properties": {"case_id": {"type": "integer"}}}}, {"name": "case_sua"}]},
             "tools/call": {"content": [{"type": "text", "text": json.dumps({"case_id": 65649, "title": "Thử"})}]}}[m["method"]]
        msg = "event: message\ndata: %s\n\n" % json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r})
        self.tra(200, msg.encode(), "text/event-stream", {"Mcp-Session-Id": "S1"})


def chay():
    tmp = Path(tempfile.mkdtemp())
    S.DATA, S.LOCAL = tmp / "data", tmp / "local"
    S.ASSETS, S.CFG_FILE, S.MODE["auth"] = S.DATA / "assets", S.LOCAL / "config.json", True
    S.CFG = S.load_cfg()
    S.load_auth()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), S.H)
    acs = ThreadingHTTPServer(("127.0.0.1", 0), May)
    for x in (srv, acs):
        threading.Thread(target=x.serve_forever, daemon=True).start()
    goc = "http://127.0.0.1:%d/" % srv.server_address[1]

    def goi(ai, m, p, d=None, tho=False):
        h = {"X-AQ": "1", "Content-Type": "application/json"}
        if ai:
            h["Cookie"] = ai
        req = urllib.request.Request(goc + p, method=m, headers=h, data=None if d is None else json.dumps(d).encode())
        try:
            r = urllib.request.urlopen(req, timeout=20)
        except urllib.error.HTTPError as e:
            r = e
        b = r.read()
        return r.status if hasattr(r, "status") else r.code, (b if tho else json.loads(b or b"{}")), r.headers

    def vao(login, pw):
        return goi(None, "POST", "login", {"login": login, "password": pw})[2]["Set-Cookie"].split(";")[0]
    ad = vao("admin", "1234")
    pw = {x: goi(ad, "POST", "api/account", {"action": "add", "login": x, "name": x.title()})[1]["password"] for x in ("lan", "huy")}
    lan, huy = vao("lan", pw["lan"]), vao("huy", pw["huy"])
    idl = goi(lan, "GET", "api/me")[1]["id"]

    # --- mỗi người chỉ thấy của mình, quản trị thấy hết
    ds = lambda ai, c: {x["id"] for x in goi(ai, "GET", "api/db?path=" + c)[1]["docs"]}        # noqa: E731
    dung("Lan lưu kịch bản", goi(lan, "PUT", "api/doc?path=scenarios&id=kb1", {"title": "A", "owner": "gia-mao"})[0] == 200)
    dung("Huy lưu kịch bản", goi(huy, "PUT", "api/doc?path=scenarios&id=kb2", {"title": "B"})[0] == 200)
    dung("server tự ghi chủ", goi(lan, "GET", "api/doc?path=scenarios&id=kb1")[1]["data"]["owner"] == idl)
    dung("Lan chỉ thấy của mình", ds(lan, "scenarios") == {"kb1"}, ds(lan, "scenarios"))
    dung("Huy chỉ thấy của mình", ds(huy, "scenarios") == {"kb2"})
    dung("quản trị thấy hết", ds(ad, "scenarios") == {"kb1", "kb2"})
    dung("Huy không đọc thẳng được", goi(huy, "GET", "api/doc?path=scenarios&id=kb1")[1]["exists"] is False)
    for m in ("PUT", "PATCH", "DELETE"):
        c, j, _ = goi(huy, m, "api/doc?path=scenarios&id=kb1", {"title": "X"})
        dung("Huy không %s được" % m, c == 403 and j.get("code") == "denied" and "Lan" in j["error"], (c, j))
    goi(lan, "PATCH", "api/doc?path=scenarios&id=kb1", {"owner": "u_khac", "title": "A2"})
    v = goi(ad, "GET", "api/doc?path=scenarios&id=kb1")[1]["data"]
    dung("không tự đổi chủ", v["owner"] == idl and v["title"] == "A2", v)
    goi(ad, "PUT", "api/doc?path=scenarios&id=kb1", {"title": "A3"})
    dung("quản trị sửa vẫn giữ chủ", ds(lan, "scenarios") == {"kb1"})
    goi(ad, "PUT", "api/doc?path=retests&id=c1-1", {"caseId": "1", "runnerId": idl})
    dung("phiếu giao cho Lan thì Lan thấy", ds(lan, "retests") == {"c1-1"} and ds(huy, "retests") == set())
    goi(lan, "PUT", "api/doc?path=members&id=m1", {"name": "Lan"})
    dung("danh mục dùng chung", ds(huy, "members") == {"m1"})
    S.CUR.uid = idl
    S.save_my("caseAnalyses", S.my_case_id("caseAnalyses", "9"), {"caseId": "9"})
    S.CUR.uid = goi(huy, "GET", "api/me")[1]["id"]
    dung("hai người cùng case: khác bản ghi", S.my_case_id("caseAnalyses", "9") != "c9" and S.my_case_doc("caseAnalyses", "9") is None)
    S.CUR.uid = None

    # --- danh sách user + dọn dữ liệu
    dung("thống kê chỉ quản trị", goi(lan, "GET", "api/users/stats")[0] == 403)
    st = goi(ad, "GET", "api/users/stats")[1]
    dung("thống kê theo người", len(st["users"]) == 3 and st["stats"][idl]["scenarios"] == 1, st)
    dung("dọn chỉ quản trị", goi(lan, "POST", "api/data/clear", {"confirm": "XOA"})[0] == 403)
    dung("dọn phải xác nhận", goi(ad, "POST", "api/data/clear", {})[0] == 400 and len(ds(ad, "scenarios")) == 2)
    j = goi(ad, "POST", "api/data/clear", {"confirm": "XOA"})[1]
    dung("dọn sạch, giữ danh mục", ds(ad, "scenarios") == set() and ds(ad, "members") == {"m1"}, j)
    b = Path(j["backup"]).read_bytes()
    dung("có bản sao lưu", {"scenarios/kb1.json", "retests/c1-1.json"} <= set(zipfile.ZipFile(io.BytesIO(b)).namelist()))
    dung("khôi phục được", S.import_zip(b)["added"] == 4 and ds(lan, "scenarios") == {"kb1"})

    # --- ACS qua MCP
    M = lambda ai, act, d=None: goi(ai, "POST", "api/acs-mcp/" + act, d or {})[:2]             # noqa: E731
    dung("cấu hình chỉ quản trị", M(lan, "config", {"client_id": "x"})[0] == 403)
    M(ad, "config", {"url": "http://127.0.0.1:%d/mcp" % acs.server_address[1]})
    dung("chưa có client thì báo rõ", M(lan, "login")[1].get("code") == "need_client", M(lan, "login"))
    c, j = M(ad, "config", {"client_id": "cid", "client_secret": "bi-mat"})
    dung("không trả secret ra trang", "bi-mat" not in json.dumps(j) and j["co_client"])
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(M(lan, "login")[1]["url"]).query).items()}
    dung("có PKCE", q["code_challenge_method"] == "S256" and q["redirect_uri"].endswith("/api/acs-mcp/callback"))
    May.code["C1"] = q["code_challenge"]
    cb = lambda st: goi(None, "GET", "api/acs-mcp/callback?" + urllib.parse.urlencode({"code": "C1", "state": st}), tho=True)[1].decode()   # noqa: E731
    dung("state lạ bị từ chối", "hết hạn" in cb("bay"))
    dung("đăng nhập xong", "Đã đăng nhập" in cb(q["state"]))
    dung("state dùng một lần", "hết hạn" in cb(q["state"]))
    dung("phiên riêng từng người", M(lan, "status")[1]["dang_nhap"] and not M(huy, "status")[1]["dang_nhap"])
    dung("chỉ lộ công cụ đọc", [t["name"] for t in M(lan, "tools")[1]["tools"]] == ["doc_case"], M(lan, "tools"))
    dung("đọc case", M(lan, "call", {"tool": "doc_case", "args": {"case_id": 65649}})[1]["payload"]["case_id"] == 65649)
    tot = ["SELECT case_id FROM kb.cases WHERE title = 'a; drop table x -- from y' LIMIT 5",
           "SELECT q.id FROM cs.queries q LEFT JOIN cs.query_folders f ON f.id = q.folder_id WHERE q.owner = 'it''s'",
           "SELECT (SELECT jsonb_object_agg(e.key, e.value) FROM jsonb_each(h.changes) e) FROM cs.case_history h"]
    xau = ["DELETE FROM kb.cases", "SELECT 1; DELETE FROM kb.cases", "SELECT * FROM secure.users", "SELECT * FROM kb.cases, cs.contacts", "SELECT * INTO x FROM kb.cases",
           "WITH a AS (DELETE FROM kb.cases RETURNING *) SELECT * FROM a", "SELECT 1", ""]
    dung("chỉ SELECT bảng case", all(acs_mcp.sql_ok(x) for x in tot) and not any(acs_mcp.sql_ok(x) for x in xau), [x for x in tot if not acs_mcp.sql_ok(x)] + [x for x in xau if acs_mcp.sql_ok(x)])
    dung("run_sql sai bị chặn trước khi gửi", M(lan, "call", {"tool": "run_sql", "args": {"sql": xau[1]}})[0] == 422)
    dung("không gọi được công cụ ghi", M(lan, "call", {"tool": "case_sua", "args": {}})[0] == 422)
    May.tok.clear()
    May.tok.update({"x%d" % i for i in range(5)})
    dung("phiên hết hạn tự gia hạn", M(lan, "call", {"tool": "doc_case", "args": {}})[0] == 200)
    dung("chưa đăng nhập thì báo login", M(huy, "call", {"tool": "doc_case", "args": {}})[1].get("code") == "login")
    srv.shutdown(), acs.shutdown()


chay()
print("Thử server: %d mục%s" % (N[0], " – OK" if not LOI else ", lỗi %d:\n  - " % len(LOI) + "\n  - ".join(LOI)))
sys.exit(1 if LOI else 0)
