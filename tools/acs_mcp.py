#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MCP đọc ACS (AQ Support Hub) cho Antigravity (và mọi MCP client chạy stdio) – CHỈ ĐỌC, TỰ ĐĂNG NHẬP.

ACS đăng nhập bằng Microsoft (SSO). Công cụ này giữ một hồ sơ trình duyệt RIÊNG (Edge / Chrome có sẵn trên máy) ở
~/.aq-acs/trinh-duyet:
  • Lần đầu: `python tools/acs_mcp.py dang-nhap` mở cửa sổ trình duyệt → đăng nhập Microsoft một lần, chọn
    "Duy trì đăng nhập / Stay signed in" = Có. Phiên Microsoft (~90 ngày, tự gia hạn khi dùng) nằm trong hồ sơ này.
  • Sau đó: khi phiên ACS (`kb_token`, ~5 giờ) hết hạn, MCP tự mở trình duyệt ẨN (headless) bằng hồ sơ đó, vào
    /auth/microsoft/login – Microsoft nhận ra phiên cũ và cho qua không hỏi gì – rồi chép cookie ACS về
    ~/.aq-acs/cookies.txt và gọi lại. Người dùng không phải thao tác.
  • Chỉ khi Microsoft bắt nhập lại (đổi mật khẩu, hết 90 ngày, MFA định kỳ…) mới hiện cửa sổ đăng nhập (tối đa 3 phút).
Không lưu mật khẩu. Không có lệnh ghi lên ACS (GET /auth/me, /cs/…, POST /cs/query = chạy truy vấn đọc).

    python tools/acs_mcp.py                 # chạy MCP (stdio) – Antigravity gọi lệnh này
    python tools/acs_mcp.py dang-nhap       # đăng nhập lần đầu (mở cửa sổ)
    python tools/acs_mcp.py kiem-tra        # thử đăng nhập im lặng + in tài khoản
    python tools/acs_mcp.py dang-ky         # ghi mục "aq-acs" vào ~/.gemini/antigravity/mcp_config.json (sao lưu .bak-aq)

Biến môi trường: AQ_ACS_BROWSER (đường dẫn msedge.exe / chrome.exe), AQ_ACS_DIR (thư mục phiên, mặc định ~/.aq-acs),
AQ_ACS_HIEN=0 (không bao giờ hiện cửa sổ – đăng nhập im lặng không được thì báo lỗi).
Chỉ thư viện chuẩn. Không ghi gì ra stdout ngoài JSON-RPC; không in cookie / mã.
"""
import base64
import contextlib
import http.cookiejar
import io
import json
import os
import platform
import shutil
import socket
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acs_cloud as A  # noqa: E402

BASE = A.BASE
HOST = urllib.parse.urlparse(BASE).hostname
PROFILE = A.DIR / 'trinh-duyet'
LOGIN_URL = BASE + '/auth/microsoft/login'
VERSION = '2026.12.09'
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # 127.0.0.1: không qua proxy hệ thống


class AcsError(Exception):
    pass


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ------------------------------------------------------------------ trình duyệt
def find_browser():
    env = os.environ.get('AQ_ACS_BROWSER')
    if env:
        return env
    sysname = platform.system()
    cands = []
    if sysname == 'Windows':
        for base in (os.environ.get('PROGRAMFILES(X86)'), os.environ.get('PROGRAMFILES'), os.environ.get('LOCALAPPDATA')):
            if base:
                cands += [Path(base) / 'Microsoft/Edge/Application/msedge.exe', Path(base) / 'Google/Chrome/Application/chrome.exe']
    elif sysname == 'Darwin':
        cands += [Path('/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'),
                  Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')]
    for c in cands:
        if c.exists():
            return str(c)
    for n in ('microsoft-edge', 'microsoft-edge-stable', 'google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser'):
        w = shutil.which(n)
        if w:
            return w
    raise AcsError('Không thấy Microsoft Edge / Google Chrome – đặt biến AQ_ACS_BROWSER = đường dẫn msedge.exe hoặc chrome.exe.')


def http_json(port, path, method='GET'):
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path), method=method)
    with LOCAL.open(req, timeout=5) as r:
        return json.loads(r.read().decode('utf-8'))


def live_port():
    """trình duyệt của hồ sơ này còn mở (lần trước chưa tắt) → cổng DevTools, không thì None"""
    f = PROFILE / 'DevToolsActivePort'
    try:
        port = int(f.read_text().split()[0])
        http_json(port, '/json/version')
        return port
    except Exception:
        return None


class WS:
    """websocket tối thiểu (RFC 6455, chỉ khung text) để nói chuyện với DevTools"""

    def __init__(self, url):
        u = urllib.parse.urlparse(url)
        self.s = socket.create_connection((u.hostname, u.port), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(('GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                        'Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n' % (u.path, u.hostname, u.port, key)).encode())
        head = b''
        while b'\r\n\r\n' not in head:
            ch = self.s.recv(1024)
            if not ch:
                raise AcsError('DevTools đóng kết nối')
            head += ch
        if b' 101 ' not in head.split(b'\r\n', 1)[0]:
            raise AcsError('DevTools từ chối websocket: %s' % head.split(b'\r\n', 1)[0].decode('latin-1'))
        self.buf = head.split(b'\r\n\r\n', 1)[1]
        self.n = 0

    def _read(self, n):
        while len(self.buf) < n:
            ch = self.s.recv(65536)
            if not ch:
                raise AcsError('DevTools đóng kết nối')
            self.buf += ch
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, obj):
        data = json.dumps(obj).encode('utf-8')
        mask = os.urandom(4)
        n = len(data)
        hdr = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack('>H', n) if n < 65536
                               else bytes([0x80 | 127]) + struct.pack('>Q', n))
        self.s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        msg = b''
        while True:
            b0, b1 = self._read(2)
            n = b1 & 0x7f
            if n == 126:
                n = struct.unpack('>H', self._read(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', self._read(8))[0]
            mask = self._read(4) if b1 & 0x80 else None
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            op = b0 & 0x0f
            if op == 8:
                raise AcsError('DevTools đóng kết nối')
            if op in (9, 10):          # ping / pong – bỏ qua
                continue
            msg += data
            if b0 & 0x80:
                return json.loads(msg.decode('utf-8'))

    def call(self, method, params=None, timeout=30):
        self.n += 1
        mid = self.n
        self.send({'id': mid, 'method': method, 'params': params or {}})
        end = time.time() + timeout
        self.s.settimeout(timeout)
        while time.time() < end:
            m = self.recv()
            if m.get('id') == mid:
                if 'error' in m:
                    raise AcsError('DevTools %s: %s' % (method, m['error'].get('message')))
                return m.get('result') or {}
        raise AcsError('DevTools %s: quá thời gian' % method)

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


def launch(show):
    """mở trình duyệt với hồ sơ riêng (hoặc dùng lại cái đang mở) → (port, proc|None)"""
    port = live_port()
    if port:
        return port, None
    PROFILE.mkdir(parents=True, exist_ok=True)
    (PROFILE / 'DevToolsActivePort').unlink(missing_ok=True)
    args = [find_browser(), '--user-data-dir=' + str(PROFILE), '--remote-debugging-port=0', '--no-first-run',
            '--no-default-browser-check', '--disable-sync', '--disable-features=msEdgeSidebarV2,msHubApps', 'about:blank']
    if not show:
        args[1:1] = ['--headless=new', '--disable-gpu', '--window-size=1200,900']
    kw = {'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
    if os.name == 'nt':
        kw['creationflags'] = 0x08000000 if not show else 0     # CREATE_NO_WINDOW
    proc = subprocess.Popen(args, **kw)
    end = time.time() + 30
    while time.time() < end:
        port = live_port()
        if port:
            return port, proc
        if proc.poll() is not None and not (PROFILE / 'DevToolsActivePort').exists():
            raise AcsError('Trình duyệt thoát ngay khi mở (mã %s) – thử đóng các cửa sổ cũ của hồ sơ ACS.' % proc.returncode)
        time.sleep(0.3)
    proc.kill()
    raise AcsError('Trình duyệt không mở cổng DevTools sau 30 giây')


def page_ws(port):
    pages = [t for t in http_json(port, '/json/list') if t.get('type') == 'page' and t.get('webSocketDebuggerUrl')]
    if not pages:
        t = http_json(port, '/json/new?about:blank', method='PUT')
        pages = [t]
    return WS(pages[0]['webSocketDebuggerUrl'])


def copy_cookies(ws):
    """cookie của ACS trong trình duyệt → cookies.txt mà acs_cloud dùng"""
    cs = ws.call('Network.getCookies', {'urls': [BASE + '/']}).get('cookies') or []
    if not any(c.get('name') == 'kb_token' for c in cs):
        return False
    _, jar = A.opener()
    for c in list(jar):
        if HOST in c.domain:
            jar.clear(c.domain, c.path, c.name)
    for c in cs:
        dom = c.get('domain') or HOST
        exp = c.get('expires')
        sess = not exp or exp < 0 or c.get('session')
        jar.set_cookie(http.cookiejar.Cookie(
            0, c['name'], c['value'], None, False, dom, dom.startswith('.'), dom.startswith('.'), c.get('path') or '/', True,
            bool(c.get('secure')), None if sess else int(exp), bool(sess), None, None, {'HttpOnly': None} if c.get('httpOnly') else {}))
    A.save(jar)
    return True


def me_ok():
    op, _ = A.opener()
    try:
        with op.open(BASE + '/auth/me', timeout=30) as r:
            return json.loads(r.read().decode('utf-8'))
    except (urllib.error.URLError, ValueError, OSError):
        return None


def browser_login(show, wait):
    """vào trang đăng nhập ACS bằng hồ sơ riêng, chờ ACS cấp kb_token → chép về → True"""
    port, proc = launch(show)
    ws = None
    try:
        ws = page_ws(port)
        if not show:       # Microsoft đôi khi chặn UA "HeadlessChrome"
            ua = http_json(port, '/json/version').get('User-Agent', '').replace('HeadlessChrome', 'Chrome')
            if ua:
                ws.call('Network.setUserAgentOverride', {'userAgent': ua})
        else:
            ws.call('Page.bringToFront')
        ws.call('Page.navigate', {'url': LOGIN_URL})
        end = time.time() + wait
        on_ms = None
        retried = False
        while time.time() < end:
            time.sleep(1)
            try:
                h = ws.call('Page.getNavigationHistory', timeout=10)
                url = h['entries'][h['currentIndex']]['url']
            except (AcsError, KeyError, IndexError, OSError):
                continue
            host = urllib.parse.urlparse(url).hostname or ''
            if host == HOST and 'loi_dang_nhap' in url:
                if retried:
                    raise AcsError('ACS báo lỗi đăng nhập (%s)' % url.split('loi_dang_nhap=')[-1][:40])
                retried = True
                ws.call('Page.navigate', {'url': LOGIN_URL})
                continue
            if host == HOST and '/auth/microsoft/' not in url:
                if copy_cookies(ws) and me_ok():
                    return True
            if host != HOST:
                on_ms = on_ms or time.time()
                if not show and time.time() - on_ms > 20:     # Microsoft đang chờ người nhập → im lặng không được
                    return False
        return False
    finally:
        if ws:
            ws.close()
        if proc:             # chỉ tắt trình duyệt do mình mở
            try:
                w2 = WS(http_json(port, '/json/version')['webSocketDebuggerUrl'])
                w2.call('Browser.close', timeout=5)
                w2.close()
            except Exception:
                pass
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()


def ensure_login(allow_show=None):
    """phiên ACS dùng được: thử im lặng trước, không được thì (nếu cho phép) hiện cửa sổ chờ người dùng"""
    if allow_show is None:
        allow_show = os.environ.get('AQ_ACS_HIEN', '1') != '0'
    if browser_login(False, 60):
        return 'im-lang'
    if not allow_show:
        raise AcsError('Phiên Microsoft trong hồ sơ ACS đã hết – chạy `python tools/acs_mcp.py dang-nhap` (một lần) rồi thử lại.')
    log('ACS: cần đăng nhập Microsoft – đang mở cửa sổ trình duyệt (chọn "Duy trì đăng nhập" = Có).')
    if browser_login(True, 180):
        return 'cua-so'
    raise AcsError('Chưa đăng nhập được ACS trong 3 phút. Chạy `python tools/acs_mcp.py dang-nhap`, đăng nhập Microsoft, '
                   'chọn "Duy trì đăng nhập" = Có, rồi thử lại.')


A.RENEW = ensure_login


def has_token():
    _, jar = A.opener()
    return any(c.name == 'kb_token' and HOST in c.domain for c in jar)


# ------------------------------------------------------------------ gọi ACS (chỉ đọc)
def run(fn, *args):
    """gọi hàm in-ra-màn-hình của acs_cloud, gom chữ lại; SystemExit → lỗi công cụ"""
    if not has_token():
        ensure_login()
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            r = fn(*args)
    except SystemExit as e:
        raise AcsError(str(e.code) if e.code not in (None, 0) else 'ACS lỗi')
    return r, out.getvalue().strip()


def query(body):
    if not has_token():
        ensure_login()
    data = json.dumps(body).encode('utf-8')
    for lan in (0, 1):
        op, jar = A.opener()
        req = urllib.request.Request(BASE + '/cs/query', data=data, method='POST', headers={'Content-Type': 'application/json'})
        try:
            with op.open(req, timeout=60) as r:
                res = json.loads(r.read().decode('utf-8'))
            A.save(jar)
            return res
        except urllib.error.HTTPError as e:
            if e.code == 401 and lan == 0:
                ensure_login()
                continue
            raise AcsError('ACS %s /cs/query: %s' % (e.code, e.read()[:300].decode('utf-8', 'replace')))
        except urllib.error.URLError as e:
            raise AcsError('Không kết nối được %s (mạng / VPN?): %s' % (HOST, e.reason))


COLS = ['case_id', 'title', 'school_code', 'module', 'case_type', 'priority', 'status', 'assignee_raw', 'analyst_raw', 'req_state',
        'tester_raw', 'test_state', 'received_at', 'due_date', 'resolved_at', 'changed']


def t_dang_nhap(a):
    if has_token() and me_ok():
        return t_toi({}) + '\n(phiên ACS vẫn còn hạn)'
    how = ensure_login(allow_show=bool(a.get('hien_cua_so', True)))
    return t_toi({}) + ('\n(đăng nhập im lặng bằng phiên Microsoft đã lưu)' if how == 'im-lang' else '')


def t_toi(a):
    d, _ = run(A.fetch, '/auth/me')
    return 'Đang đăng nhập ACS: %s (%s, vai trò %s)' % (d.get('display_name'), d.get('username'), d.get('role'))


def t_tim_case(a):
    cl = []
    for c in a.get('dieu_kien') or []:
        f, op = str(c.get('truong') or ''), str(c.get('phep') or 'eq')
        if f not in COLS or op not in ('eq', 'neq', 'in'):
            raise AcsError('Điều kiện không hợp lệ: %s (trường thuộc %s; phép eq / neq / in)' % (c, ', '.join(COLS)))
        cl.append({'op': op, 'conj': 'AND', 'field': f, 'value': c.get('gia_tri')})
    if not cl:
        cl = [{'op': 'eq', 'conj': 'AND', 'field': 'status', 'value': 'Đã xử lý'},
              {'op': 'neq', 'conj': 'AND', 'field': 'test_state', 'value': 'Đúng'}]
    lim = max(1, min(200, int(a.get('gioi_han') or 50)))
    d = query({'clauses': cl, 'columns': COLS, 'sort': 'case_id', 'desc': True, 'offset': 0, 'limit': lim})
    rows = d.get('rows') if isinstance(d, dict) else d
    if not isinstance(rows, list):
        raise AcsError('ACS trả về không đúng dạng: %s' % json.dumps(d, ensure_ascii=False)[:300])
    keep = ('case_id', 'title', 'school_code', 'module', 'status', 'test_state', 'assignee_raw', 'tester_raw', 'resolved_at', 'due_date', 'priority')
    tk = str(a.get('tu_khoa') or '').lower().strip()
    if tk:
        rows = [x for x in rows if tk in json.dumps(x, ensure_ascii=False).lower()]
    return json.dumps({'tong': d.get('total', len(rows)) if isinstance(d, dict) else len(rows),
                       'case': [{k: x.get(k) for k in keep if x.get(k) not in (None, '')} for x in rows]}, ensure_ascii=False, indent=1)


def t_case(a):
    return run(A.case, int(a['ma_case']))[1]


def t_get(a):
    p = str(a.get('duong_dan') or '')
    if not A.PATH_OK.match(p) or '..' in p:
        raise AcsError('Chỉ đọc /auth/me, /cs/…, /sup/cases/<id>/agent, /dev/cases/<id>/similar, /chat/sessions…: %s' % p)
    d, _ = run(A.fetch, p)
    s = json.dumps(d, ensure_ascii=False, indent=1)
    return s if len(s) < 200000 else s[:200000] + '\n… (cắt bớt)'


def t_agent(a):
    return run(A.agent, int(a['ma_case']))[1]


def t_tuong_tu(a):
    return run(A.similar, int(a['ma_case']))[1]


def t_anh(a):
    (data, ct), _ = run(A.fetch, '/cs/att/%d' % int(a['ma_anh']), True)
    mime = ct.split(';')[0].strip()
    if not mime.startswith('image/'):
        out = A.DIR / 'tep' / ('%s.bin' % int(a['ma_anh']))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        return 'Tệp đính kèm không phải ảnh (%s, %d byte) – đã lưu %s' % (mime, len(data), out)
    if len(data) > 5 * 1024 * 1024:
        raise AcsError('Ảnh quá 5 MB (%d byte)' % len(data))
    return {'type': 'image', 'data': base64.b64encode(data).decode(), 'mimeType': mime}


def _p(desc, typ='string'):
    return {'type': typ, 'description': desc}


TOOLS = [
    ('acs_dang_nhap', t_dang_nhap, 'Đăng nhập ACS (AQ Support Hub). Thường KHÔNG cần gọi: các công cụ khác tự đăng nhập lại im lặng khi phiên hết hạn. '
     'Gọi khi công cụ khác báo chưa đăng nhập – mở cửa sổ trình duyệt nếu Microsoft cần người dùng nhập.',
     {'hien_cua_so': _p('cho phép mở cửa sổ đăng nhập khi đăng nhập im lặng không được (mặc định true)', 'boolean')}, []),
    ('acs_toi', t_toi, 'Tài khoản ACS đang đăng nhập – kiểm tra kết nối.', {}, []),
    ('acs_tim_case', t_tim_case, 'Tìm case trên ACS (chỉ đọc, POST /cs/query). Không có dieu_kien = case "Đã xử lý" chưa test đạt. '
     'Trường: ' + ', '.join(COLS) + '.',
     {'dieu_kien': {'type': 'array', 'description': 'các điều kiện AND',
                    'items': {'type': 'object', 'properties': {'truong': _p('tên cột, vd status, school_code, module, tester_raw'),
                                                               'phep': _p('eq | neq | in'), 'gia_tri': _p('giá trị so sánh')},
                              'required': ['truong', 'gia_tri']}},
      'tu_khoa': _p('lọc thêm theo chữ có trong dòng kết quả (không phân biệt hoa thường)'),
      'gioi_han': _p('số case tối đa (1–200, mặc định 50)', 'integer')}, []),
    ('acs_case', t_case, 'Đọc đầy đủ một case ACS (chỉ đọc): thông tin, khách hàng yêu cầu, BA / hiện tượng, Dev xử lý, trả lời KH, '
     'trao đổi kênh test, phân tích EduSupport AI (nếu có), lịch sử. Ảnh hiện dạng [ẢNH /cs/att/<mã>] – xem bằng acs_anh.',
     {'ma_case': _p('mã case', 'integer')}, ['ma_case']),
    ('acs_anh', t_anh, 'Xem ảnh / tệp đính kèm của case ACS: [ẢNH /cs/att/<mã>] trong acs_case → ma_anh = <mã>.',
     {'ma_anh': _p('mã ảnh (số sau /cs/att/)', 'integer')}, ['ma_anh']),
    ('acs_phan_tich_agent', t_agent, 'Phân tích case đã lưu của agent EduSupport AI trên ACS (chỉ đọc).', {'ma_case': _p('mã case', 'integer')}, ['ma_case']),
    ('acs_case_tuong_tu', t_tuong_tu, 'Các case tương tự đã lưu của một case ACS (chỉ đọc).', {'ma_case': _p('mã case', 'integer')}, ['ma_case']),
    ('acs_get', t_get, 'Gọi GET một API ACS bất kỳ trong phạm vi chỉ đọc (/auth/me, /cs/…, /sup/cases/<id>/agent, /dev/cases/<id>/similar, '
     '/chat/sessions…) → JSON thô. Vd /cs/cases/12345/history, /cs/lookups.', {'duong_dan': _p('đường dẫn bắt đầu bằng /')}, ['duong_dan']),
]
HANDLERS = {n: f for n, f, *_ in TOOLS}
INSTRUCTIONS = ('Đọc ACS (AQ Support Hub – hệ thống case hỗ trợ Edusoft của AQTech), CHỈ ĐỌC, phiên đăng nhập tự gia hạn. '
                'Đọc case: acs_case → xem ảnh bằng acs_anh → acs_phan_tich_agent / acs_case_tuong_tu khi cần. Tìm case: acs_tim_case. '
                'Không có công cụ ghi lên ACS. Không in dữ liệu cá nhân của khách hàng ra ngoài khi không cần.')


def tool_list():
    return [{'name': n, 'description': d, 'inputSchema': {'type': 'object', 'properties': props, 'required': req}}
            for n, _, d, props, req in TOOLS]


def handle(msg):
    mid, method, p = msg.get('id'), msg.get('method'), msg.get('params') or {}
    if mid is None:
        return None          # thông báo (notifications/initialized…)
    if method == 'initialize':
        return {'jsonrpc': '2.0', 'id': mid, 'result': {
            'protocolVersion': p.get('protocolVersion') or '2025-06-18', 'capabilities': {'tools': {'listChanged': False}},
            'serverInfo': {'name': 'aq-acs', 'title': 'ACS (AQ Support Hub)', 'version': VERSION}, 'instructions': INSTRUCTIONS}}
    if method == 'ping':
        return {'jsonrpc': '2.0', 'id': mid, 'result': {}}
    if method == 'tools/list':
        return {'jsonrpc': '2.0', 'id': mid, 'result': {'tools': tool_list()}}
    if method == 'tools/call':
        fn = HANDLERS.get(p.get('name'))
        if not fn:
            return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32602, 'message': 'Không có công cụ %s' % p.get('name')}}
        try:
            r = fn(p.get('arguments') or {})
            content = [r] if isinstance(r, dict) else [{'type': 'text', 'text': r or '(trống)'}]
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'content': content}}
        except (AcsError, KeyError, ValueError, TypeError) as e:
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'Lỗi: %s' % e}], 'isError': True}}
        except Exception as e:  # noqa: BLE001 – không để MCP chết
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'Lỗi %s: %s' % (type(e).__name__, e)}], 'isError': True}}
    return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': 'Không hỗ trợ %s' % method}}


def serve():
    out = sys.stdout.buffer
    sys.stdout = sys.stderr          # mọi print lạc → stderr, stdout chỉ còn JSON-RPC
    for line in sys.stdin.buffer:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line.decode('utf-8'))
        except ValueError:
            res = {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'Parse error'}}
        else:
            res = [r for r in map(handle, msg) if r] or None if isinstance(msg, list) else handle(msg)
        if res is not None:
            out.write(json.dumps(res, ensure_ascii=False).encode('utf-8') + b'\n')
            out.flush()


# ------------------------------------------------------------------ đăng ký vào Antigravity
def register():
    f = Path.home() / '.gemini' / 'antigravity' / 'mcp_config.json'
    cur = {}
    if f.exists():
        try:
            cur = json.loads(f.read_text('utf-8-sig') or '{}')
        except ValueError:
            sys.exit('%s không phải JSON hợp lệ – sửa tay rồi chạy lại.' % f)
        shutil.copy2(f, f.with_name(f.name + '.bak-aq'))
    cur.setdefault('mcpServers', {})['aq-acs'] = {'command': sys.executable, 'args': [str(Path(__file__).resolve())]}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(cur, ensure_ascii=False, indent=2), 'utf-8')
    print('Đã ghi mục "aq-acs" vào %s\nTrong Antigravity: Agent › … › MCP Servers › Manage MCP Servers › Refresh.' % f)


def main():
    a = sys.argv[1:]
    try:
        if not a:
            serve()
        elif a[0] == 'dang-nhap':
            print(t_dang_nhap({'hien_cua_so': True}))
        elif a[0] == 'kiem-tra':
            print('Đăng nhập im lặng: %s' % ('được' if browser_login(False, 60) else 'KHÔNG được – chạy `dang-nhap`'))
            if has_token():
                print(t_toi({}))
        elif a[0] == 'dang-ky':
            register()
        else:
            sys.exit(__doc__)
    except AcsError as e:
        sys.exit('Lỗi: %s' % e)


if __name__ == '__main__':
    main()
