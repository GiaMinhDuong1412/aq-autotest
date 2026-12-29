'use strict';
/* Thử cửa sổ ACS (src/acs.js) bằng Electron thật + ACS giả:  npx electron thu-acs.js   (Linux: xvfb-run -a npx electron --no-sandbox thu-acs.js)
 * Điều phải giữ: cửa sổ NGƯỜI DÙNG THẤY không bao giờ là trang kỹ thuật /auth/providers, dù app gọi ACS ngầm lúc nào. */
const http = require('http');
const path = require('path');
const { app, BrowserWindow, session } = require('electron');

const cho = (ms) => new Promise((r) => setTimeout(r, ms));
const loi = [];
const dung = (ten, ok, them) => { console.log((ok ? '  đạt  ' : '  SAI  ') + ten + (ok ? '' : ' → ' + JSON.stringify(them))); if (!ok) loi.push(ten); };
let vao = false;
let cham = 500;
const sv = http.createServer((q, r) => {
  const u = q.url.split('?')[0];
  const ra = (ma, kieu, b, tre) => setTimeout(() => { r.writeHead(ma, { 'Content-Type': kieu + '; charset=utf-8' }); r.end(b); }, tre || 0);
  if (u === '/auth/providers') return ra(200, 'application/json', '{"microsoft":true,"cst":false}', 60);
  if (u === '/auth/me') return vao ? ra(200, 'application/json', '{"display_name":"Người test","username":"test","id":7}') : ra(401, 'application/json', '{"code":"AUTH_REVOKED"}');
  if (u.startsWith('/cs/')) return ra(vao ? 200 : 401, 'application/json', '{"ok":1}');
  return ra(200, 'text/html', '<!doctype html><title>AQ Support Hub</title><h1>Đăng nhập Microsoft</h1>', cham);
});

app.on('window-all-closed', () => {});
app.whenReady().then(async () => {
  await new Promise((r) => sv.listen(0, '127.0.0.1', r));
  const goc = 'http://127.0.0.1:' + sv.address().port;
  const chinh = new BrowserWindow({ show: false });
  const h = {};
  const acs = require(path.resolve(process.env.AQ_ACS_JS || path.join(__dirname, 'src', 'acs.js')))({
    BrowserWindow, session, ICON: undefined, getWin: () => chinh, log: console.log, RIENG: app.getPath('temp'), base: goc,
    ipcMain: { handle: (k, f) => { h[k] = (a) => f({ sender: chinh.webContents }, a); } },
  });
  const hien = () => BrowserWindow.getAllWindows().filter((w) => w !== chinh && w.isVisible());
  const xau = [];
  let moc = 'đầu';
  setInterval(() => hien().forEach((w) => { if (/auth\/providers/.test(w.webContents.getURL())) xau.push(moc); }), 40);
  const ok = (ten) => dung(ten, !xau.length && hien().length === 1 && hien()[0].webContents.getURL().startsWith(goc), { xau: [...new Set(xau)], url: hien().map((w) => w.webContents.getURL()) });
  const lam = async (ten, f) => { moc = ten; xau.length = 0; await f(); };

  await lam('mở case', async () => {
    h['acs-open']({ caseId: '64781' }); await cho(80);
    const r = await h['acs-call']({ method: 'GET', path: '/cs/lookups' }); await cho(900);
    ok('mở case trong lúc app gọi ACS ngầm: vẫn là trang case'); dung('cuộc gọi ngầm vẫn có trả lời', r.status === 401, r);
  });
  hien().forEach((w) => w.close()); await cho(300);
  await lam('đăng nhập', async () => {
    const goi = h['acs-status'](); const p = h['acs-login']();
    for (let i = 0; i < 6; i++) { h['acs-call']({ method: 'GET', path: '/auth/me' }); await cho(150); }
    await goi; await cho(900); ok('bấm Đăng nhập trong lúc app đang hỏi trạng thái: thấy trang đăng nhập');
    hien().forEach((w) => w.close()); const s = await p; dung('đóng cửa sổ khi chưa đăng nhập → báo cần đăng nhập', s && s.needLogin, s); await cho(400);
  });
  await lam('đăng nhập lại', async () => {
    cham = 1500; const p = h['acs-login'](); await cho(700); ok('bấm Đăng nhập lần nữa, mạng chậm: không lộ trang kỹ thuật'); cham = 100; await cho(1200);
    hien().forEach((w) => w.minimize()); const p2 = h['acs-login'](); await cho(300);
    dung('bấm lần nữa khi đang chờ: cửa sổ hiện lên lại', hien().some((w) => !w.isMinimized()));
    vao = true; const [s] = await Promise.all([p, p2]); await cho(200);
    dung('đăng nhập xong: nhận đúng người, cửa sổ tự ẩn', s && s.ok && s.me.id === '7' && !hien().length, { s, n: hien().length });
    const r = await h['acs-call']({ method: 'GET', path: '/cs/lookups' }); dung('gọi ACS bằng phiên vừa đăng nhập', r.status === 200, r);
  });
  await lam('đăng xuất', async () => { vao = false; const s = await h['acs-logout'](); dung('đăng xuất', s.needLogin, s); });
  await lam('mất mạng', async () => {
    sv.closeAllConnections(); await new Promise((r) => sv.close(r));
    h['acs-login'](); await cho(1500);
    const t = hien()[0] ? await hien()[0].webContents.executeJavaScript('document.body.innerText').catch(() => '') : '';
    dung('không tới được ACS: cửa sổ nói rõ', /Không mở được ACS/.test(t), t.slice(0, 200));
  });
  acs.shutdown();
  console.log('Cửa sổ ACS: ' + (loi.length ? 'SAI ' + loi.length + ' mục' : 'OK'));
  app.exit(loi.length ? 1 : 0);
}).catch((e) => { console.log('HỎNG', e); app.exit(1); });
setTimeout(() => { console.log('QUÁ GIỜ'); app.exit(1); }, 50000);
