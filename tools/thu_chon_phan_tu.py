# -*- coding: utf-8 -*-
"""Thử bộ chọn phần tử của kit/aqrun.py trên cây giao diện GIẢ (không cần Edusoft, pywinauto):
khớp tên, nút đang mờ, màn hình đang mở vs ribbon / mở menu, hộp thoại trước cửa sổ chính, nhiều vùng cùng tên, điểm bấm bị che.
    python tools/thu_chon_phan_tu.py        (tools/kiem_tra.py chạy kèm)"""
import os, sys, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
for m in ("pywinauto", "pywinauto.timings", "PIL"):          # thư viện chỉ có trên máy chạy test – thay bằng module rỗng
    sys.modules.setdefault(m, types.ModuleType(m))
sys.modules["pywinauto"].Application = sys.modules["pywinauto"].Desktop = object
sys.modules["pywinauto"].keyboard = types.SimpleNamespace(send_keys=lambda *a, **k: None)
sys.modules["pywinauto.timings"].TimeoutError = TimeoutError
sys.modules["PIL"].ImageGrab = None
sys.path.insert(0, str(ROOT / "kit"))
import aqrun  # noqa: E402

aqrun.ACTION_DELAY = 0
CLOCK = [1000.0]                                          # đồng hồ giả: sleep() chỉ cộng giờ, không chờ thật
aqrun.time = types.SimpleNamespace(time=lambda: CLOCK[0], sleep=lambda s: CLOCK.__setitem__(0, CLOCK[0] + (s or 0.01)))
loi = []


def kiem(dk, ten):
    if not dk:
        loi.append(ten)


class W:
    """Wrapper giả (thay UIAWrapper): tên, loại, khung, bật/tắt, cha/con, handle cửa sổ."""
    def __init__(self, name, ct="Button", rect=(0, 0, 10, 10), en=True, kids=(), handle=None, aid="", cls=""):
        self.name, self.ct, self.rect, self.en, self.kids, self.aid, self.cls = name, ct, rect, en, list(kids), aid, cls
        self.par = None
        for k in self.kids:
            k.par = self
        self.element_info = types.SimpleNamespace(handle=handle, automation_id=aid, class_name=cls)
        self.clicked = 0

    def window_text(self):
        return self.name

    def is_visible(self):
        return True

    def is_enabled(self):
        return self.en

    def parent(self):
        return self.par

    def descendants(self, control_type=None):
        out = []
        for k in self.kids:
            if control_type is None or k.ct == control_type:
                out.append(k)
            out += k.descendants(control_type)
        return out

    def rectangle(self):
        l, t, r, b = self.rect
        return types.SimpleNamespace(left=l, top=t, right=r, bottom=b, width=lambda: r - l, height=lambda: b - t)

    def click_input(self):
        self.clicked += 1

    double_click_input = click_input

    def draw_outline(self, **k):
        pass


def node(w):
    nd = aqrun.Node(None, w.ct, aqrun.nfc(w.name), w.aid, w.cls, w.rect, False, "", w.en)
    nd._w = w
    return nd


def window(handle, kids):
    return W("", "Window", (0, 0, 2000, 1200), kids=kids, handle=handle)


aqrun.uia_scan = lambda root: [node(w) for w in root.descendants()]


def es_with(roots, main=None):
    es = aqrun.Edusoft.__new__(aqrun.Edusoft)
    es.main, es.say_cb, es.last_pick, es.app = main, (lambda m: None), "", None
    es.roots = lambda: roots
    es.root_handle = root_of
    return es


def root_of(el):
    """Handle cửa sổ chứa phần tử (đi lên tới phần tử có handle)."""
    while el is not None:
        if el.element_info.handle:
            return el.element_info.handle
        el = el.par
    return None


# 1. Nút trùng tên ở ribbon và trong màn hình chức năng đang mở (MDICLIENT) → nút của màn hình
rib = W("Thêm", rect=(10, 10, 60, 40))
scr = W("Thêm", rect=(300, 400, 360, 430))
mdi = W("", "Pane", (200, 300, 1900, 1100), kids=[scr], cls="MDICLIENT")
main = window(1, [rib, mdi])
es = es_with([main], main)
kiem(es.find_any("Thêm") is scr, "1 ưu tiên nút trong màn hình đang mở hơn nút ribbon")
kiem(es.last_pick == "", "1 không báo nhập nhằng khi đã phân biệt được")

# 2. Nút khớp đúng tên nhưng đang mờ vs nút khác đang bật → nút bật
dis = W("Lưu", rect=(300, 450, 340, 470), en=False)
on = W("Lưu", rect=(400, 450, 440, 470))
main = window(1, [W("", "Pane", (200, 300, 1900, 1100), kids=[dis, on], cls="MDICLIENT")])
es = es_with([main], main)
kiem(es.find_any("Lưu", need_enabled=True) is on, "2 bỏ qua nút đang mờ")

# 3. Đúng tên thắng tên bắt đầu bằng chữ cần tìm, dù tên dài đứng trước
long_ = W("Thêm mới 1 SV", rect=(300, 400, 400, 430))
exact = W("Thêm", rect=(500, 400, 540, 430))
main = window(1, [long_, exact])
es = es_with([main], main)
kiem(es.find_any("Thêm") is exact, "3 khớp đúng tên trước khớp đầu tên")
kiem(es.find_any("Thêm mới 1 SV") is long_, "3b tìm đúng nút tên dài")

# 4. Không dấu vẫn tìm được ("Xoa" → "Xóa"), nhưng có tên đúng dấu thì lấy tên đúng
x1 = W("Xóa", rect=(300, 400, 340, 430))
main = window(1, [x1])
es = es_with([main], main)
kiem(es.find_any("Xoa") is x1, "4 khớp khi bỏ dấu")

# 5. Hộp thoại / form con đang mở thắng cửa sổ chính
in_dlg = W("Chọn", rect=(800, 800, 850, 830))
dlg = window(2, [in_dlg])
main = window(1, [W("Chọn", rect=(10, 10, 50, 40))])
es = es_with([dlg, main], main)
kiem(es.find_any("Chọn") is in_dlg, "5 hộp thoại trước cửa sổ chính")

# 6. Hai nút giống hệt ở hai chỗ → vẫn chọn nhưng có cảnh báo để người viết kịch bản ghi rõ #Id / @ Vùng
a, b = W("Sửa", rect=(300, 400, 340, 430)), W("Sửa", rect=(300, 700, 340, 730))
main = window(1, [a, b])
es = es_with([main], main)
kiem(es.find_any("Sửa") is a and "2 chỗ ngang nhau" in es.last_pick, "6 cảnh báo khi nhập nhằng")

# 7. "Chọn @ Danh sách lớp": mục cây menu "Danh sách lớp" (cửa sổ chính, không có nút Chọn quanh nó) và form popup
#    "Danh sách lớp" (nút Chọn ở thanh dưới của form) → phải ra nút Chọn của form (lỗi thật lượt 03/11)
grid = W("Danh sách lớp", "Table", (700, 300, 1500, 900))
chon = W("Chọn", rect=(1300, 950, 1360, 980))
popup = window(2, [W("", "Pane", (700, 300, 1500, 1000), kids=[W("", "Pane", (700, 300, 1500, 900), kids=[grid])]),
                   W("", "Pane", (700, 940, 1500, 990), kids=[chon])])
tree_item = W("Danh sách lớp", "Text", (10, 300, 150, 320))
main = window(1, [W("", "Tree", (0, 200, 190, 1100), kids=[tree_item]), W("Chọn lọc", rect=(10, 10, 60, 40))])
es = es_with([main, popup], main)                   # cố ý để cửa sổ chính đứng trước
kiem(es.find_in_area("Chọn", "Danh sách lớp") is chon, "7 thử lần lượt các vùng cùng tên")

# 8. Điểm bấm bị popup của bộ test che → ẩn popup, bấm, hiện lại
hid = []
aqrun.CAP.hidden = lambda on: hid.append(on)
btn = W("Lưu", rect=(1700, 1000, 1760, 1030), handle=None)
main = window(1, [btn])
es = es_with([main], main)
es.pid = lambda: 999
state = {"n": 0}


def win_at_cap(x, y):
    state["n"] += 1
    return (77, os.getpid(), "AQ Autotest", False) if not hid else (1, 999, "Edusoft", False)


es._win_at = win_at_cap
es.click(btn)
kiem(btn.clicked == 1 and hid == [True, False], "8 ẩn popup bộ test khi nó che điểm bấm")

# 9. Bị hộp thoại Edusoft khác che → không bấm bừa, báo rõ
btn2 = W("Lưu", rect=(500, 500, 540, 530))
main = window(1, [btn2])
es = es_with([main], main)
es.pid = lambda: 999
es._win_at = lambda x, y: (5, 999, "Thông báo", False)
try:
    es.click(btn2)
    kiem(False, "9 phải báo lỗi khi bị che")
except LookupError as e:
    kiem(btn2.clicked == 0 and "Thông báo" in str(e), "9 không bấm khi bị hộp thoại khác che")

# 10. Lớp phủ trong suốt với chuột (WS_EX_TRANSPARENT) không tính là che
btn3 = W("Lưu", rect=(500, 500, 540, 530))
main = window(1, [btn3])
es = es_with([main], main)
es.pid = lambda: 999
es._win_at = lambda x, y: (6, 999, "", True)
es.click(btn3)
kiem(btn3.clicked == 1, "10 bỏ qua lớp phủ trong suốt")

# 11. "Xóa" đúng tên đang mờ (chưa chọn dòng) vs "Xóa sinh viên" đang bật → vẫn là "Xóa" (khớp tên trước bật/mờ)
x_dis = W("Xóa", rect=(300, 400, 340, 430), en=False)
x_long = W("Xóa sinh viên", rect=(500, 400, 600, 430))
main = window(1, [x_long, x_dis])
es = es_with([main], main)
kiem(es.find_any("Xóa") is x_dis, "11 khớp đúng tên trước nút bật khớp đầu tên")

# 12. Mở menu: tab ribbon "Sinh viên" vs tab "Sinh viên" bên trong màn hình đang mở → tab ribbon; thao tác form vẫn ưu tiên màn hình
t_rib = W("Sinh viên", "TabItem", (10, 10, 90, 40))
t_scr = W("Sinh viên", "TabItem", (300, 350, 380, 380))
main = window(1, [t_rib, W("", "Pane", (200, 300, 1900, 1100), kids=[t_scr], cls="MDICLIENT")])
es = es_with([main], main)
kiem(es.find_any("Sinh viên", types=("TabItem",), mdi_pref=-1) is t_rib, "12 mở menu ưu tiên ngoài màn hình đang mở")
kiem(es.find_any("Sinh viên", types=("TabItem",)) is t_scr, "12b thao tác form ưu tiên trong màn hình đang mở")

# 13. Hộp thoại có nút cần tìm → không quét cửa sổ chính (lưới lớn, chậm)
quet = []
_scan = aqrun.uia_scan
aqrun.uia_scan = lambda root: quet.append(root) or _scan(root)
ok_ = W("Đồng ý", rect=(800, 800, 850, 830))
dlg = window(2, [ok_])
main = window(1, [W("Đồng ý", rect=(10, 10, 50, 40))])
es = es_with([dlg, main], main)
kiem(es.find_any("Đồng ý") is ok_ and quet == [dlg], "13 dừng ở cửa sổ đầu tiên có ứng viên")
aqrun.uia_scan = _scan

# ---- bảng nhãn → AutomationId (uiMap, console tra từ edusoft-catalog.json)
QD = "Sinh viên/ Sinh viên học kỳ/ QĐ vào/ra sinh viên/ Quyết định vào mới"
UMAP = {QD: [["Lý do QĐ", "IDLDQDSV", "o"], ["Ngày lập QĐ", "NgayLapQDSV", "o"], ["Ngày hiệu lực", "NGAYHLQDSV", "o"],
             ["Ghi chú", "GcQDSV", "o"], ["Ghi chú", "GhiChu", "o"], ["Thêm mới 1 SV", "btnThemSV", "nut"]],
        "Sinh viên/ Sinh viên học kỳ/ Danh mục sinh viên": [["Mã SV", "MaSV", "o"], ["Lý do", "MaLDQDSV", "o"]]}
es = es_with([], None)
es.ui_map, es.last_menu, es.map_notes = UMAP, "Sinh viên /Sinh viên học kỳ/QĐ vào/ra sinh viên /Quyết định vào mới", []

# 14. viết tắt: "Lý do quyết định" khớp nhãn danh mục "Lý do QĐ"; menu đang mở xét trước (DMSV cũng có nhãn "Lý do")
kiem(es.map_ids("Lý do quyết định|Lý do") == ["IDLDQDSV"], "14 nhãn viết tắt QĐ + ưu tiên menu đang mở")
# 15. chỉ khớp đầu nhãn mà ra nhiều id ("Ngày" → Ngày lập / Ngày hiệu lực) → không đoán
kiem(es.map_ids("Ngày") == [], "15 không đoán khi khớp đầu nhãn ra nhiều ô")
# 16. cùng nhãn hai ô → trả cả hai (màn hình quyết định ô nào đang hiện); nút tách riêng khỏi ô
kiem(es.map_ids("Ghi chú") == ["GcQDSV", "GhiChu"], "16 cùng nhãn nhiều ô")
kiem(es.map_ids("Thêm mới 1 SV", kind="nut") == ["btnThemSV"] and es.map_ids("Thêm mới 1 SV") == [], "16b nút tách khỏi ô nhập")
# 17. menu đang mở không có nhãn → tìm ở menu khác của kịch bản
kiem(es.map_ids("Mã SV") == ["MaSV"], "17 nhãn không có ở menu đang mở thì tìm menu khác")

# 18. type theo nhãn: ô có id trong bảng → lấy ô soạn thảo thật bên trong ô #IDLDQDSV, không lấy ô nằm cạnh chữ "Lý do"
inner = W("", "Edit", (210, 200, 380, 220), cls="WindowsForms10.EDIT.app.0")
box = W("", "Pane", (200, 195, 400, 225), aid="IDLDQDSV", kids=[inner])
lab_txt = W("Lý do quyết định", "Text", (100, 100, 190, 120))
wrong = W("", "Edit", (200, 100, 400, 120))
main = window(1, [lab_txt, wrong, box])
es = es_with([main], main)
es.ui_map, es.last_menu, es.map_notes = UMAP, QD, []
el, _ = es.field_for("Lý do quyết định")
kiem(el is inner and any("#IDLDQDSV" in x for x in es.map_notes), "18 nhãn → #Id theo danh mục")

# 19. id trong danh mục không có trên màn hình → tìm theo nhãn như cũ và ghi lại để sửa danh mục / kịch bản
main = window(1, [lab_txt, wrong])
es = es_with([main], main)
es.ui_map, es.last_menu, es.map_notes = UMAP, QD, []
es.uia = lambda h: main
el, _ = es.field_for("Lý do quyết định")
kiem(el is wrong and any("không có" in x for x in es.map_notes), "19 không thấy id thì tìm theo nhãn")

# 20. sau khi bấm Đăng nhập: nhận ra đang vướng gì (Edusoft báo lỗi / OTP / chọn đơn vị / nạp lâu / không trả lời)
def dang_nhap(ds, chinh_sau=None, khung=True, tra="ok"):
    """ds = [(tiêu đề, chữ, nút, là form)] cửa sổ hiện sau khi bấm; chinh_sau = giây màn hình chính hiện ra."""
    e, hoi, t0 = object.__new__(aqrun.Edusoft), [], CLOCK[0]
    ws = [types.SimpleNamespace(window_text=lambda x=x: x[0], handle=i, x=x) for i, x in enumerate(ds)]
    e.login, e.main, e.version = types.SimpleNamespace(is_visible=lambda: khung), None, ""
    e.alive, e.dialogs_other, e.windows = lambda: True, lambda: list(ws), lambda: list(ws)
    e.dialog_text, e.is_form = lambda d: d.x[1], lambda d: d.x[3]
    e.dialog_button = lambda d, *g: next((n for x in g for n in x if n in d.x[2]), None)
    e.close_dialogs = lambda *a, **k: ws.clear()
    e.find_main = lambda: "chính" if chinh_sau is not None and CLOCK[0] - t0 >= chinh_sau else None
    e.wait_main, e._say = lambda n: True, lambda *a: None

    def ask(kind, label, viec):
        hoi.append(viec)
        ws.clear()
        return tra
    aqrun.CAP, cu = types.SimpleNamespace(ask=ask, show=lambda *a: None), aqrun.CAP
    try:
        return e.wait_enter(), hoi, CLOCK[0] - t0
    except Exception as x:
        return x, hoi, CLOCK[0] - t0
    finally:
        aqrun.CAP = cu


r = dang_nhap([("EduSoft.NET", "Đăng nhập không thành công", ("đóng",), False)])
kiem(isinstance(r[0], aqrun.SaiMatKhau) and "Đăng nhập không thành công" in str(r[0]) and r[2] < 5, "20 Edusoft báo không cho vào: %s" % (r,))
r = dang_nhap([("Xác thực OTP", "Vui lòng nhập mã 6 số từ ứng dụng", (), False)], chinh_sau=30)
kiem(r[0] is True and len(r[1]) == 1 and "OTP" in r[1][0], "20b OTP nhờ người test rồi chờ tiếp: %s" % (r,))
r = dang_nhap([("Xác thực OTP", "Vui lòng nhập mã 6 số", (), False)], tra="skip")
kiem("OTP" in str(r[0]), "20c người test bỏ qua OTP: %s" % (r,))
r = dang_nhap([("Cập nhật email bảo mật 2 lớp", "Email", ("xác nhận",), False)], chinh_sau=3)
kiem(r[0] is True and "email" in r[1][0], "20d khai báo email: %s" % (r,))
r = dang_nhap([("", "Đang kết nối máy chủ", (), False)], chinh_sau=150, khung=False)
kiem(r[0] is True and not r[1], "20e nạp menu lâu vẫn chờ: %s" % (r,))
r = dang_nhap([("", "Đang kết nối máy chủ", (), False)])
kiem("không báo gì" in str(r[0]) and "Đang kết nối máy chủ" in str(r[0]) and not isinstance(r[0], aqrun.SaiMatKhau), "20f máy chủ không trả lời: %s" % (r,))
r = dang_nhap([("EduSoft.NET", "Sắp hết hạn bảo trì 01/01/2027", ("đóng",), False)], chinh_sau=10, khung=False)
kiem(r[0] is True and not r[1], "20g thông báo sau khi đã đăng nhập thì đóng rồi vào tiếp: %s" % (r,))
r = dang_nhap([("Chọn đơn vị", "", ("chọn",), True)], chinh_sau=5)
kiem(r[0] is True and "đơn vị" in r[1][0], "20h chọn đơn vị: %s" % (r,))


# 21. bấm Đăng nhập: khung đứng yên = cú bấm chưa ăn → thử cách kế; không được coi là "khung đã đóng" (lỗi tới bản 30/12)
def bam_dn(an):
    """an = cách bấm có tác dụng. Trả về (kết quả | lỗi, các cách đã dùng)."""
    e, da, tt = object.__new__(aqrun.Edusoft), [], {"k": "ranh"}
    nut, mk = W("Đăng nhập"), W("", "Edit")
    e.login, e.main, e.pw_el = types.SimpleNamespace(handle=5), None, mk

    def lam(cach):
        da.append(cach)
        if cach in an:
            tt["k"] = "dong"
    e.login_button, e.dialogs_other, e.find_main, e.close_dialogs = lambda: nut, lambda: [], lambda: None, lambda *a: True
    e.focus, e.mark = lambda el: el is mk, lambda el: None
    nut.click_input = lambda: lam("chuot")
    cu = aqrun.Nen.goi_lenh, aqrun.pkb.send_keys, aqrun.dap_ung, aqrun.Nen.nap
    aqrun.Nen.goi_lenh = lambda el, *a: (lam("invoke") or "", True)
    aqrun.pkb.send_keys = lambda k, **x: lam("enter")
    aqrun.dap_ung = lambda h, ms=0: True
    aqrun.Nen.nap = classmethod(lambda c: types.SimpleNamespace(IsWindow=lambda h: tt["k"] != "dong", IsWindowVisible=lambda h: True, IsWindowEnabled=lambda h: True))
    try:
        return e.click_login(), da
    except RuntimeError as x:
        return x, da
    finally:
        aqrun.Nen.goi_lenh, aqrun.pkb.send_keys, aqrun.dap_ung, aqrun.Nen.nap = cu


kiem(bam_dn(["enter"])[1] == ["enter"], "21 Enter ăn thì không bấm thêm")
kiem(bam_dn(["invoke"])[1] == ["enter", "invoke"], "21b Enter không ăn thì gọi lệnh của nút")
kiem(bam_dn(["chuot"])[1] == ["enter", "invoke", "chuot"], "21c rồi tới chuột: %s" % (bam_dn(["chuot"]),))
r = bam_dn([])
kiem(isinstance(r[0], RuntimeError) and "không có phản hồi" in str(r[0]) and "Enter" in str(r[0]), "21d không cách nào ăn thì báo rõ: %s" % (r,))

print("\n".join("Bộ chọn phần tử SAI: " + x for x in loi) or "Bộ chọn phần tử: OK (21 tình huống)")
sys.exit(1 if loi else 0)
