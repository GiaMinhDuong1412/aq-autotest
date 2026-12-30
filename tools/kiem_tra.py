# -*- coding: utf-8 -*-
"""Kiểm tra nhanh trước khi phát hành (GitHub Actions chạy; chạy tay được): cú pháp Python, JS trang console (node --check nếu có),
web/index.html đã nhúng đúng kit/ (tools/embed_kit.py). Lỗi thì thoát mã 1.
    python tools/kiem_tra.py"""
import py_compile, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
loi = []
for f in ["server.py", "app_update.py", "aq-console-server.py", "kit/aqrun.py", "kit/aq-agent.py", "kb_graph.py", "mcp_server.py", "aq_mcp.py", "code_case.py", "plan_rules.py", "ilspy.py", "agy.py", "agy_lai.py", "bao_cao.py", "acs_mcp.py", "doc_nguoc.py"] + \
        [p.relative_to(ROOT).as_posix() for p in (ROOT / "tools").glob("*.py")]:
    try:
        py_compile.compile(str(ROOT / f), doraise=True)
    except py_compile.PyCompileError as e:
        loi.append("Cú pháp %s: %s" % (f, e.msg))
html = (ROOT / "web" / "index.html").read_text("utf-8")
from server import KIT_BLOCKS, KIT  # noqa: E402
for bid, fn in KIT_BLOCKS.items():
    tag = '<script type="text/plain" id="%s">\n' % bid
    i = html.find(tag)
    if i < 0 or html[i + len(tag): html.index("</script>", i)] != (KIT / fn).read_text("utf-8").replace("\r\n", "\n"):
        loi.append("web/index.html chưa nhúng bản mới của kit/%s – chạy python tools/embed_kit.py" % fn)
if shutil.which("node"):
    js = html[html.rindex("<script>") + 8: html.rindex("</script>")]
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as t:
        t.write(js)
    r = subprocess.run(["node", "--check", t.name], capture_output=True, text=True)
    if r.returncode:
        loi.append("JS trang console: " + (r.stderr or r.stdout)[:800])
    for f in sorted((ROOT / "desktop" / "src").glob("*.js")):     # app Electron
        r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
        if r.returncode:
            loi.append("JS %s: %s" % (f.relative_to(ROOT).as_posix(), (r.stderr or r.stdout)[:800]))
import json  # noqa: E402
try:
    json.loads((ROOT / "desktop" / "package.json").read_text("utf-8"))
except Exception as e:  # noqa: BLE001
    loi.append("desktop/package.json lỗi: %s" % e)
_h = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
_m = __import__("re").search(r'<script type="application/json" id="kb-graph">(.*?)</script>', _h, __import__("re").S)
try:
    assert _m and __import__("json").loads(_m.group(1))["data"]
except Exception:
    loi.append("Thiếu / hỏng bản đồ nghiệp vụ kb-graph trong web/index.html (python tools/kb_lien_ket.py kb)")
try:                                                    # MCP: trả lời initialize / tools/list, công cụ có schema
    sys.path.insert(0, str(ROOT))
    import kb_graph, mcp_server
    _r = mcp_server.handle(None, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert len(_r["result"]["tools"]) == len(mcp_server.HANDLERS)
    assert mcp_server.handle(None, {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {}})["result"]["serverInfo"]["name"] == "aq-auto-test"
    if kb_graph.embedded(ROOT / "web" / "index.html") != kb_graph.build(ROOT / "kb"):
        print("Lưu ý: bản đồ nhúng trong web/index.html khác ghi chú kb/ (bản app tự nhúng lại khi build) – chạy python kb_graph.py kb --nhung web/index.html")
except Exception as e:
    loi.append("MCP / bản đồ KB lỗi: %r" % e)
try:                                                    # liên kết KB: trang Netweb (Web/) và các trang 00 không trỏ tới ghi chú không có
    import subprocess
    _k = subprocess.run([sys.executable, str(ROOT / "tools" / "kb_kiem_lien_ket.py"), str(ROOT / "kb"), "--strict"], capture_output=True, text=True, encoding="utf-8")
    if _k.returncode:
        loi.append("Liên kết KB lỗi (python tools/kb_kiem_lien_ket.py kb):\n" + _k.stdout[-1500:])
except Exception as e:
    loi.append("Không chạy được kiểm tra liên kết KB: %r" % e)
THU = (("thu_chon_phan_tu.py", "Bộ chọn phần tử"),       # của kit, trên cây giao diện giả
       ("thu_web.py", "Test web"), ("thu_release.py", "Máy kiểm tra menu release"),                      # lệnh web_… trên trang giả; máy không có Playwright thì tự bỏ qua
       ("thu_server.py", "Dữ liệu theo user / ACS MCP"), ("thu_doc_nguoc.py", "Đọc ngược DLL"),
       ("thu_kich_ban.py", "Chuẩn kịch bản + trang Phân công"),
       ("thu_csdl.py", "Đối chiếu web với CSDL (SQLite giả)"), ("thu_plan_rules.py", "Quy tắc phân tích case"), ("thu_agy.py", "Antigravity (agy giả)"), ("thu_agy_lai.py", "Antigravity tự test (agy giả + Edusoft giả)"))
_p = [(t, n, subprocess.Popen([sys.executable, str(ROOT / "tools" / t)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)) for t, n in THU]   # chạy cùng lúc
for _t, _n, _c in _p:
    _o = _c.communicate()[0].decode("utf-8", "replace")
    if _c.returncode:
        loi.append("%s (python tools/%s):\n%s" % (_n, _t, _o[-1500:]))
if re.search(r"^(<{7}|>{7}) ", (ROOT / "web" / "console-claudeai.html").read_text("utf-8"), re.M):
    loi.append("web/console-claudeai.html còn dấu xung đột khi gộp")
import plan_rules  # noqa: E402  – trang phải nhúng đúng plan_rules.py + web/plan-rules.js
_pj = (ROOT / "web" / "plan-rules.js").read_text("utf-8")
if '<script id="kb-js">\n' + (ROOT / "web" / "kich-ban.js").read_text("utf-8") + "</script>" not in _h:
    loi.append("web/index.html chưa nhúng bản mới của web/kich-ban.js – chạy python tools/embed_kit.py")
if plan_rules.nhung(_h) != _h or '<script id="plan-js">\n' + _pj + "</script>" not in _h:
    loi.append("web/index.html chưa nhúng bản mới của plan_rules – chạy python tools/embed_kit.py")
if not (ROOT / "web" / "web-catalog.json").exists():
    loi.append("Thiếu web/web-catalog.json (tools/danh_muc_web.py)")
if not (ROOT / "web" / "edusoft-catalog.json").exists():
    loi.append("Thiếu web/edusoft-catalog.json (tools/lap_danh_muc.py --json)")
print("\n".join(loi) or "Kiểm tra: OK")
sys.exit(1 if loi else 0)
