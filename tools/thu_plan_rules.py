# -*- coding: utf-8 -*-
"""Thử quy tắc phân tích case (plan_rules.py + web/plan-rules.js phải cho cùng kết quả), lọc commit của PR, cụm bước của kit, che mật khẩu của ILSpy.
Case trong file này là case GIẢ, không lấy từ khách hàng.   python tools/thu_plan_rules.py"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "kit")]
import code_case  # noqa: E402
import ilspy  # noqa: E402
import plan_rules as P  # noqa: E402

DM = ["Sinh viên/ Hồ sơ/ Danh sách sinh viên học kỳ", "Khảo sát đánh giá/ Khai thác báo biểu/ In kết quả/ Xuất danh sách đáp viên và đáp án", "Lịch thi/ Xếp lịch/ Hiệu chỉnh lịch thi"]
A = """Case #90001: Xuất kết quả khảo sát ra mã số

[Yêu cầu từ khách hàng]
Khi xuất dữ liệu kết quả, các câu dùng thang đo chỉ ra mã số.
Trường cần xuất ra trực tiếp nội dung đáp án.

[Chi tiết xử lý]
Bản 2026.10C.02 sửa lần đầu.
Đã sửa ở phiên bản 2026.12B.07.

[Hướng dẫn sử dụng]
Bước 1: Vào menu Khảo sát đánh giá / Khai thác báo biểu / In kết quả / Xuất danh sách đáp viên và đáp án, chọn kỳ đánh giá rồi xuất Excel.
Kết quả:
- Các câu dùng thang đo đã check sẽ hiển thị nội dung đáp án thay cho mã số.
- Thang đo chưa check vẫn xuất ra mã số.
"""
B = """Case #90002: Tiêu đề trên NetWEB

[Yêu cầu từ khách hàng]
Đề nghị tiêu đề màn hình trên NetWEB hiển thị theo tên menu.

[Giải pháp AQ]
Đã điều chỉnh NetWEB để tiêu đề của màn hình hiển thị theo đúng tên menu bên trái, bản 2026.12B.07.

[Hướng dẫn sử dụng]
- Menu chưa có tên tiếng Anh thì màn hình giữ tiêu đề tiếng Anh mặc định.
- Tiêu đề của tab con không thay đổi.
"""
C = """Case #90003: Bổ sung mẫu in

[Yêu cầu từ khách hàng]
Nhờ bổ sung mẫu in KS.

[Trả lời khách]
Nhà trường vui lòng gửi thêm file mẫu để chúng tôi thực hiện. Đang chờ khách bổ sung thông tin.
"""
loi = []


def la(ten, co):
    if not co:
        loi.append(ten)


def bang(p):
    return {"cac_muc": [dict(x, nhom="repro") for x in p["thao_tac"]] + p["dau_ra"]}


a, b, c = (P.phan_tich(t, DM) for t in (A, B, C))
la("nơi test A = Edusoft + mẫu in", set(a["noi_test"]) == {"edusoft", "mau-in"})
la("bản sửa lấy bản cuối", a["ban_sua"] == "2026.12B.07")
la("có mục đối chứng (thang đo chưa check)", any(x["kieu"] == "doi-chung" and "chưa check" in x["noi_dung"] for x in a["dau_ra"]))
la("mục nào cũng có câu trích trong case", all(P.chuan(x["nguon"]["trich"]) in P.chuan(A) for x in a["dau_ra"]))
la("menu khớp danh mục", any(m["trong_danh_muc"] and m["menu"].endswith("đáp án") for m in a["menu"]))
la("B chỉ test trên web", set(b["noi_test"]) == {"web"} and all(x["noi"] == "web" for x in b["dau_ra"]))
la("B có mục không đổi", any(x["kieu"] == "khong-doi" for x in b["dau_ra"]))
kc = {x["cong"] for x in P.kiem_plan({"cac_muc": []}, C, None, DM)}
la("C chưa test được thì không lập bảng", not c["dau_ra"] and (not c["chua_test_duoc"] or "G0" in kc))
nang = lambda plan, t, ban=None: {x["cong"] for x in P.kiem_plan(plan, t, ban, DM) if x["muc"] == "nang"}   # noqa: E731
la("bảng tự soạn A không có lỗi nặng", not nang(bang(a), A, "2026.12B.09"))
la("G8 bản test cũ", "G8" in nang(bang(a), A, "2026.11B.09"))
muc = lambda t, **k: dict({"nhom": "check", "noi": "edusoft", "noi_dung": t, "nguon": {"phan": "x", "trich": "Thang đo chưa check vẫn xuất ra mã số"}}, **k)   # noqa: E731
la("G1 không có trích", "G1" in nang({"cac_muc": [muc("Thang đo chưa check vẫn xuất ra mã số", nguon=None)]}, A))
la("G1 trích bịa", "G1" in nang({"cac_muc": [muc("Thang đo hiện mã số", nguon={"phan": "x", "trich": "câu không có trong case"})]}, A))
la("G2 thiếu nơi test", "G2" in nang({"cac_muc": [muc("Thang đo chưa check vẫn xuất ra mã số")]}, A))
la("G3 menu lạ", "G3" in nang({"cac_muc": [{"nhom": "repro", "noi_dung": "Mở menu Lịch thi / Xếp lịch / Hiệu chỉnh lịch thi."}] + a["dau_ra"]}, A))
la("G5 chép yêu cầu", "G5" in nang({"cac_muc": [muc("Kiểm tra lại đúng yêu cầu của khách hàng")]}, A))
la("G6 chữ lạ", "G6" in nang({"cac_muc": [muc('Màn hình có nút "Đồng bộ nhanh"')]}, A))

if shutil.which("node"):                                                # bản JavaScript của trang phải trùng từng chữ
    K = json.loads(P.nhung('<script type="application/json" id="plan-rules"></script>').split(">", 1)[1].rsplit("<", 1)[0].replace("<\\/", "</"))
    ma = "const P=require(%s),i=JSON.parse(require('fs').readFileSync(0));P.nap(i.K);console.log(JSON.stringify(i.T.map(t=>{const p=P.phanTich(t,i.d);return {p:p,k:P.kiemPlan({cac_muc:p.thao_tac.map(x=>Object.assign({},x,{nhom:'repro'})).concat(p.dau_ra)},t,'2026.11B.01',i.d,p)};})))" % json.dumps(str(ROOT / "web" / "plan-rules.js"))
    r = subprocess.run(["node", "-e", ma], input=json.dumps({"K": K, "T": [A, B, C], "d": DM}).encode(), capture_output=True)
    if r.returncode:
        loi.append("plan-rules.js: " + r.stderr.decode("utf-8", "replace")[:600])
    else:
        for t, p, j in zip((A, B, C), (a, b, c), json.loads(r.stdout.decode("utf-8"))):
            la("Python và JavaScript khác nhau ở " + t[:12], json.loads(json.dumps({"p": p, "k": P.kiem_plan(bang(p), t, "2026.11B.01", DM, p)})) == j)

# chi tiết case: ACS qua MCP để chữ ở tầng ngoài, phiên ACS trong app để trong mục con "values" – hai dạng phải ra cùng một nội dung, trang và MCP cũng vậy
import mcp_server  # noqa: E402
O = {"title": "Thử", "module": "DGRL", "customer_html": "<p>Khách cần xem điểm</p>", "symptom_html": "<p>Có cột <b>Mã form</b></p><p>Lọc được</p>", "chi_tiet_xl_html": "<p>Đã thêm cột</p>", "customer": "DHXX"}
D = [O, {"values": O, "rev": 3, "transitions": {"Đóng": ["x"]}}, {"case_id": 1, "title": "Thử", "values": dict(O, title="Thử")}]
C1 = [mcp_server.case_text(x) for x in D]
la("chữ của case đọc được ở mục con values", "[Tóm tắt yêu cầu]" in C1[1] and "Khách cần xem điểm" in C1[1] and C1[0] == C1[1] == C1[2])
la("case mới có lời khách thì chưa đủ để phân tích", mcp_server.case_text({"values": {"title": "a", "customer_html": "<p>x</p>"}}) == "")
if shutil.which("node"):
    tr = (ROOT / "web" / "index.html").read_text("utf-8")
    lay = lambda dau, cuoi: tr[tr.index(dau): tr.index(cuoi, tr.index(dau))]   # noqa: E731
    ma = "var RT={det:{}};" + lay("  function rtHtmlText(", "  function rtFields(") + lay("  var RT_SECN=", "  var PA={};") + \
        "console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map((r,i)=>{RT.det[i]={raw:r,fields:{}};return rtCaseText(i);})))"
    r = subprocess.run(["node", "-e", ma], input=json.dumps(D).encode(), capture_output=True)
    j = json.loads(r.stdout.decode("utf-8")) if not r.returncode else [r.stderr.decode("utf-8", "replace")[:300]]
    gon = lambda t: [x.strip() for x in t.split("\n")[1:] if x.strip()]        # noqa: E731
    la("trang và MCP đọc cùng nội dung case %s" % j[:1], [gon(x) for x in j] == [gon(x) for x in C1])

cm = lambda i, s, n=1, tg="an": {"commitId": i, "comment": s, "parents": ["p"] * n, "tac_gia": tg}   # noqa: E731
giu, bo = code_case.loc_commit([cm("1", "#90001 sửa xuất Excel"), cm("2", "#90777 lịch thi"), cm("3", "Merge", 2), cm("4", "dọn"), cm("5", "90001 lần 2")], "90001")
la("lọc commit của case khác", [x["commitId"] for x in giu] == ["1", "5"] and len(bo) == 3)
giu, _ = code_case.loc_commit([cm("1", "#90001 sửa"), cm("2", "quên file"), cm("3", "khác", 1, "binh")], "90001")
la("commit không ghi mã, cùng tác giả thì giữ", [x["commitId"] for x in giu] == ["1", "2"])

ma, n = ilspy.che('var x = 1;\nstring cs = "Data Source=may;Password=matkhau9";\nvar b = "abc";')
la("ILSpy che chuỗi kết nối", n == 1 and "matkhau9" not in ma and 'var b = "abc";' in ma)

nguon = (ROOT / "kit" / "aqrun.py").read_text("utf-8")                  # lớp Cum không phụ thuộc Windows: nạp riêng
i = nguon.index("class Cum:")
g = {}
exec(nguon[i: nguon.index("\n\n\n", i)], g)                             # noqa: S102 – mã của chính repo
k, ds = g["Cum"]({"cum": [0, 1, 1, 2, 2], "nhom": ["prep", "repro", "check", "repro", "check"]}), {}
k.loi(1, ds)
la("bước lỗi chỉ chặn cụm của nó", k.bi_chan(2, ds) is not None and k.bi_chan(3, ds) is None)
ds = {}
k.loi(2, ds)
la("mục kiểm sai không chặn gì", not ds)
k.loi(0, ds)
la("chuẩn bị chung lỗi chặn hết", k.bi_chan(4, ds) is not None)

print("Thử quy tắc phân tích: " + ("OK" if not loi else "LỖI\n- " + "\n- ".join(loi)))
sys.exit(1 if loi else 0)
