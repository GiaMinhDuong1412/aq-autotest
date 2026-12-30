"""Thử chuẩn kịch bản: web/kich-ban.js (K1–K10, thống kê, ghép bản soạn lại) và trang Phân công (bộ đếm, gắn menu, ghi lỗi, đính ảnh,
chặn thao tác dùng chung, nhập từng phân hệ + hoàn tác) trên server thật với dữ liệu giả.   python tools/thu_kich_ban.py [ảnh.png]"""
import json, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
loi = []


def can(dk, ten):
    if not dk:
        loi.append(ten)


NODE = r"""
const K=require(process.argv[1]),ra=[];const can=(d,t)=>{if(!d)ra.push(t);};
const ok={product:'edusoft',module:'QLHT',code:'QLHT-001',title:'Khai báo học kỳ',menu:'Hệ thống / Thông tin học kỳ / Danh mục',precondition:'Đã mở Edusoft và đăng nhập theo CHUNG-001; đang chọn HK test.',
 steps:['Mở màn hình → lưới có cột NHHK','Bấm "OK" → dòng mới hiện trong lưới'],expected:'Có dòng mới (Theo TaiLieu, mục III.1)',dataFlow:{in:'Không',out:'Dòng HK',next:[]},cleanup:'Xóa dòng',risk:'ghi-du-lieu',needConfirm:[]};
const nc=K.nguCanh([ok],K.tapMenu(['HỆ THỐNG/ Thông  tin học kỳ/Danh mục.']));
const ma=(d,n)=>K.kiemKichBan(Object.assign({},ok,d),n||nc).map(x=>x.ma).join();
can(ma({})==='','kịch bản đúng chuẩn bị báo '+ma({}));
const T={K1:{code:'KS-QLHT-001'},K2:{menu:'Hệ thống / Khác'},K3:{precondition:'Đã đăng nhập'},K4:{steps:['Mở màn hình → có lưới','Bấm Lưu']},K5:{steps:['Mở → hiển thị đúng','Lưu → có dòng']},K6:{expected:'Có dòng mới'},
 K7:{dataFlow:{in:'a',out:'b',next:['QLHT-099']}},K8:{risk:'dung-chung',cleanup:''},K9:{cleanup:'Mật khẩu: abc123'}};
Object.keys(T).forEach(k=>can(ma(T[k])===k,k+' ra "'+ma(T[k])+'"'));
can(ma({module:'SV'})==='K1','phân hệ không thuộc Edusoft');can(ma({menu:''})==='K2','menu trống');can(ma({expected:'x',needConfirm:['Hỏi gì?']})==='','K6 có câu cần xác nhận thì thôi');
can(ma({steps:['Mở → có lưới']})==='K4','một bước');can(ma({cleanup:'Nhập Password và Nhập lại mật khẩu giống nhau'})==='','nhắc mật khẩu không kèm giá trị');can(ma({cleanup:'C:\\AQ\\Edusoft.exe'})==='K9','đường dẫn exe');
can(ma({},K.nguCanh([ok,Object.assign({},ok,{code:'QLHT-002'})]))==='K10','trùng menu + tên');can(K.kiemKichBan({product:'edusoft',module:'CHUNG',code:'CHUNG-001',title:'x',steps:['a → b','c → d'],expected:'(Theo A)',dataFlow:{in:'a',out:'b'}},nc).length===0,'CHUNG-001 miễn K2, K3');
can(K.khoa('(Hệ thống / Đăng ký MH)')===K.khoa('hệ thống/ ĐĂNG KÝ  mh'),'chuẩn hóa menu');can(K.khoa('A / Bảng điểm (HK)')!==K.khoa('A / Bảng điểm (CC)'),'giữ chữ trong ngoặc');
// ghép: giữ mã cũ, đổi mã nhắc trong nội dung một lượt, giữ kết quả chạy, giữ bước có lệnh tự động
const cu=[{id:'a',product:'edusoft',module:'QLSV',code:'QLSV-011',title:'Cũ A',menu:'SV/ A',status:'pass',lastRun:{runId:'r1'},process:'p',actual:'q',steps:['x']},{id:'b',product:'edusoft',module:'QLSV',code:'QLSV-012',title:'Cũ B',menu:'SV/ B',steps:['x'],auto:[['menu: B']]},{id:'c',product:'netweb',module:'SV',code:'QLSV-010',menu:'SV/ A',steps:['w']}];
const moi=[{code:'QLSV-010',module:'QLSV',product:'edusoft',title:'Mới A',menu:'SV / A',steps:['m'],dataFlow:{next:['QLSV-011','QLSV-012']}},{code:'QLSV-011',module:'QLSV',product:'edusoft',title:'Mới B',menu:'SV / B',steps:['n'],precondition:'sau QLSV-010'},{code:'QLSV-012',module:'QLSV',product:'edusoft',title:'Mới C',menu:'SV / C',steps:['k']}];
const g=K.ghep(moi,cu);can(g[0].ma==='QLSV-011'&&g[0].kq.id==='a'&&g[0].kq.status==='pass'&&g[0].kq.lastRun.runId==='r1'&&g[0].kq.process==='p'&&g[0].kq.steps[0]==='m','ghép giữ mã + kết quả: '+JSON.stringify(g[0].kq));
can(g[0].kq.dataFlow.next.join()==='QLSV-012,'+g[2].ma,'đổi mã nhắc: '+g[0].kq.dataFlow.next);can(g[1].giuBuoc&&g[1].kq.steps[0]==='x'&&g[1].kq.precondition==='sau QLSV-011','bước có lệnh tự động phải giữ');
can(!g[2].cu&&g[2].ma==='QLSV-013'&&g[2].kq.status==='notrun','kịch bản mới lấy mã kế tiếp: '+g[2].ma);can(cu[0].title==='Cũ A'&&cu[0].steps[0]==='x','ghép không được sửa bản cũ');
const t=K.thongKe([ok],null,[{product:'edusoft',module:'QLHT',menu:'(Hệ thống/Thông tin học kỳ/Danh mục)'},{product:'edusoft',module:'QLHT',menu:'Hệ thống / B'}]).ds[0];can(t.so===1&&t.sach===1&&t.menuTrong.length===1&&!t.chuaGan.length,'thống kê: '+JSON.stringify(t));
console.log(JSON.stringify(ra));
"""
_n = subprocess.run(["node", "-e", NODE, str(ROOT / "web" / "kich-ban.js")], capture_output=True, encoding="utf-8")
if _n.returncode:
    loi.append("kich-ban.js: " + _n.stderr[:800])
else:
    loi += json.loads(_n.stdout)

DK = "Đã mở Edusoft và đăng nhập theo CHUNG-001; đang chọn HK test."


def sc(ma, menu, **k):
    return dict({"product": "edusoft", "module": ma.split("-")[0], "code": ma, "title": "Kịch bản " + ma, "menu": menu, "steps": ["Mở màn hình", "Bấm Lưu"], "expected": "Có dòng", "status": "notrun",
                 "altFlows": [], "dataFlow": {}, "createdAt": "2026-12-01T00:00:00Z"}, **k)


def moi(ma, menu, **k):
    return dict(sc(ma, menu), precondition=DK, steps=["Mở màn hình → có lưới", "Bấm Lưu → có dòng mới"], expected="Có dòng (Theo A, mục 1)", dataFlow={"in": "a", "out": "b", "next": []},
                cleanup="Xóa dòng", risk="ghi-du-lieu", needConfirm=[], docRef="A, mục 1", menuCode="H1", title="Mới " + ma, **k)


def trang(anh=None):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Không có Playwright – bỏ qua phần trang.")
        return
    tmp = Path(tempfile.mkdtemp(prefix="aq-thu-kb-"))
    d, rid = tmp / "data", "rel-1"
    ghi = lambda c, i, o: ((d / c).mkdir(parents=True, exist_ok=True), (d / c / (i + ".json")).write_text(json.dumps(o, ensure_ascii=False), "utf-8"))
    doc = lambda c, i: json.loads((d / c / (i + ".json")).read_text("utf-8"))
    ghi("runners", "u1", {"alias": "Test 1", "path": "E:\\AQ\\Edusoft.NET.exe", "env": "", "check": {"status": "ok"}})
    ghi("releases", rid, {"version": "2026.12K.40", "status": "testing", "rounds": 1, "currentRound": 1, "testers": ["Test 1"], "createdAt": "2026-12-29T00:00:00Z"})
    for i, (mn, r) in enumerate([("Hệ thống / HK / Khởi tạo", {}), ("Hệ thống / Quản trị / Chỉnh định", {}), ("Hệ thống / Quản trị / Khóa sổ", {}), ("Hệ thống / Mới / Chưa có", {"res": "k"})], 2):
        ghi("releaseItems", "%s--%03d" % (rid, i), {"releaseId": rid, "idx": i, "stt": i, "group": "QLHT", "module": "QLHT", "product": "edusoft", "menu": mn, "menuRaw": mn, "scenarioIds": [], "r1": r})
    ghi("scenarios", "s1", sc("QLHT-001", "Hệ thống/ HK/ Danh mục học kỳ"))
    ghi("scenarios", "s2", sc("QLHT-002", "HỆ THỐNG/HK/ Khởi tạo", risk="dung-chung", cleanup="Chỉ trên bản copy", status="pass", lastRun={"runId": "r9", "at": "2026-12-20T00:00:00Z"}))
    ghi("scenarios", "s3", sc("QLHT-003", "Hệ thống/ Quản trị/ Chỉnh định"))
    ghi("scenarios", "s4", sc("QLHT-004", "Hệ thống/ Quản trị/ Khóa sổ"))
    (tmp / "local").mkdir()
    (tmp / "local" / "config.json").write_text(json.dumps({"userId": "u1", "userName": "Test 1"}), "utf-8")
    ban = tmp / "ban-moi.json"
    ban.write_text(json.dumps({"scenarios": [moi("QLHT-001", "Hệ thống / HK / Danh mục học kỳ"), moi("QLHT-007", "Hệ thống / HK / Khởi tạo"), moi("QLHT-009", "Hệ thống / Mới / Chưa có"), moi("KHGD-001", "Kế hoạch / A / B")]}, ensure_ascii=False), "utf-8")
    png = tmp / "a.png"
    png.write_bytes(bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000" + "1f15c4890000000d49444154789c6360000002000001" + "e221bc330000000049454e44ae426082"))
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    cong = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([sys.executable, str(ROOT / "server.py"), "--no-browser", "--port", str(cong), "--data", str(d), "--local", str(tmp / "local")], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    goc = "http://127.0.0.1:%d/" % cong
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(goc, timeout=2).read(1)
                break
            except Exception:
                time.sleep(.3)
        with sync_playwright() as pw:
            exe = Path("/opt/pw-browsers/chromium")
            b = pw.chromium.launch(**({"executable_path": str(exe)} if exe.exists() else {}))
            pg = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2 if anh else 1)
            js, hoi = [], []
            pg.on("pageerror", lambda e: js.append(str(e)))
            pg.on("dialog", lambda x: (hoi.append(x.message), x.accept()))
            pg.add_init_script("addEventListener('DOMContentLoaded',function(){var s=document.createElement('style');s.textContent='#tourModal{display:none!important}';document.head.appendChild(s);})")
            pg.goto(goc)
            pg.wait_for_selector("#nv-scenarios-edusoft", state="attached")
            pg.wait_for_function("document.querySelector('#rlNavMeta-edusoft')&&/%/.test(document.querySelector('#rlNavMeta-edusoft').textContent)", timeout=15000)
            bam = lambda q: (pg.evaluate("q=>document.querySelector(q).click()", q), pg.wait_for_timeout(500))
            chu = lambda q: pg.evaluate("q=>{var e=document.querySelector(q);return e?e.textContent:''}", q)
            bam("#nv-scenarios-edusoft")
            pg.evaluate("document.querySelector('details.mgroup').open=true")
            pg.wait_for_timeout(400)
            can("4 menu · không lỗi 0 · có lỗi 0 · chưa 4 (xem lại 1) · 4 kịch bản · 1 chưa gắn menu" in chu(".mgroup .gsub"), "bộ đếm khi chưa phân công: " + chu(".mgroup .gsub"))
            can(pg.evaluate("[...document.querySelectorAll('.rl-stt')].map(x=>x.textContent).join()") == "1,2,3,4", "số thứ tự hiển thị")
            can(pg.evaluate("[...document.querySelectorAll('.gscen .fchip')].map(x=>x.textContent).join()") == "QLHT-001", "dòng cuối chỉ có kịch bản chưa gắn")
            can("Chưa PC" in chu(".rl-who select option") and pg.evaluate("document.querySelectorAll('.rl-row')[3].querySelector('[data-rlnew]').textContent") == "Dựng kịch bản", "Chưa PC / Dựng kịch bản")
            # có lỗi: mã case HOẶC mô tả, kèm ảnh đã đính
            i3 = rid + "--003"
            pg.set_input_files('[data-rlanh="%s"]' % i3, str(png))
            pg.wait_for_selector(".rl-anh img", state="attached", timeout=8000)
            bam('[data-rlres="%s:o"]' % i3)
            bam("[data-rlact=saveo]")
            can("mã case" in chu(".rl-form .save-err"), "phải đòi mã case hoặc mô tả")
            pg.fill("#rlCase", "65403")
            pg.check("#rlEx")
            bam("[data-rlact=saveo]")
            pg.wait_for_timeout(500)
            r = doc("releaseItems", i3)["r1"]
            can(r["res"] == "o" and r["ex"] and r["caseNo"] == "65403" and len(r["shots"]) == 1, "ghi có lỗi: %s" % r)
            bug = [json.loads(f.read_text("utf-8")) for f in (d / "bugs").glob("*.json")]
            can(len(bug) == 1 and bug[0]["kind"] == "release" and bug[0]["shots"] == r["shots"] and bug[0]["releaseItemId"] == i3, "ghi vào trang Lỗi: %s" % bug)
            i4 = rid + "--004"
            bam('[data-rlres="%s:x"]' % i4)
            can("không lỗi 1 · có lỗi 1 · chưa 2 (xem lại 1)" in chu(".mgroup .gsub") and chu(".mgroup .gpct") == "50%" and chu("#rlNavMeta-edusoft") == "50%", "đếm sau khi tick: " + chu(".mgroup .gsub") + chu("#rlNavMeta-edusoft"))
            bam('[data-rlres="%s:x"]' % i4)
            can(not doc("releaseItems", i4)["r1"].get("res") and doc("releaseItems", i4)["r1"].get("assignee") == "Test 1", "bấm lần nữa bỏ chọn, không mất phân công")
            # xem kịch bản; dùng chung bị chặn khi máy chưa khai báo môi trường test
            bam('[data-drawer="s3:kb"]')
            can("KẾT QUẢ CẦN ĐẠT" in chu("#drawer") and "Bấm Lưu" in chu("#drawer"), "khung xem kịch bản")
            bam("#drawer [data-drclose]")
            nut = '[data-kitrun="QLHT-002"][data-kitrel="%s--002"]' % rid
            can(pg.locator(nut).count() == 1, "nút chạy phải kèm dòng menu")
            hoi.clear()
            bam(nut)
            can("copy / test" in chu("#aqToast") and not hoi, "phải chặn dùng chung khi chưa rõ môi trường: " + chu("#aqToast"))
            if anh:
                pg.evaluate("document.querySelector('.mgroup').scrollIntoView();scrollBy(0,-70)")
                pg.screenshot(path=anh)
            # nhập bản soạn lại: xem trước → nhập một phân hệ → hoàn tác
            pg.evaluate("document.querySelector('#aqToast').className='aq-toast hidden'")
            pg.evaluate("document.querySelector('#nv-scenarios-edusoft').click()")
            pg.wait_for_timeout(300)
            bam("[data-rlact=kbi]")
            truoc = {f.stem: f.read_text("utf-8") for f in (d / "scenarios").glob("*.json")}
            pg.set_input_files("#kbiFile", str(ban))
            pg.wait_for_timeout(700)
            can("4 kịch bản, 2 khớp menu với kịch bản đang có, 2 mới" in chu("#kbiCard"), "xem trước: " + chu("#kbiCard")[:400])
            can(truoc == {f.stem: f.read_text("utf-8") for f in (d / "scenarios").glob("*.json")}, "xem trước không được ghi dữ liệu")
            bam('[data-kbn="edusoft:QLHT"]')
            pg.wait_for_timeout(1200)
            s2, ds = doc("scenarios", "s2"), [json.loads(f.read_text("utf-8")) for f in (d / "scenarios").glob("*.json")]
            can(s2["code"] == "QLHT-002" and s2["title"] == "Mới QLHT-002" and s2["status"] == "pass" and s2["lastRun"]["runId"] == "r9" and s2["precondition"] == DK, "nhập giữ mã + kết quả: %s" % s2)
            can(sorted(x["code"] for x in ds) == ["QLHT-001", "QLHT-002", "QLHT-003", "QLHT-004", "QLHT-009"], "chỉ nhập phân hệ đã bấm: %s" % [x["code"] for x in ds])
            can(pg.evaluate("document.querySelectorAll('.rl-row')[3].querySelector('.fchip').textContent") == "QLHT-009", "kịch bản mới tự gắn vào menu trùng tên")
            bam("[data-kbht]")
            pg.wait_for_timeout(1000)
            s2 = doc("scenarios", "s2")
            can(s2["title"] == "Kịch bản QLHT-002" and s2["steps"] == ["Mở màn hình", "Bấm Lưu"] and s2["status"] == "pass" and len(list((d / "scenarios").glob("*.json"))) == 4, "hoàn tác: %s" % s2)
            can(not js, "lỗi JavaScript: %s" % js[:3])
            b.close()
    finally:
        p.kill()
        p.wait()
        shutil.rmtree(tmp, ignore_errors=True)


trang(sys.argv[1] if len(sys.argv) > 1 else None)
if loi:
    print("CHƯA ĐẠT:\n- " + "\n- ".join(loi))
    sys.exit(1)
print("Chuẩn kịch bản + trang Phân công: đạt.")
