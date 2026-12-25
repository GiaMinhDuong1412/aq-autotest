# -*- coding: utf-8 -*-
"""Quy tắc phân tích case ACS và kiểm bảng kiểm tra (cổng G0–G8).

NGUYÊN TẮC: kết quả cần đạt lấy từ NỘI DUNG CASE, mỗi mục kèm câu trích (nguon = {phan, trich}); code trên TFS chỉ để tham khảo.
Python thuần, không gọi mạng. Đầu vào: nội dung case dạng chữ, mỗi phần bắt đầu bằng [Tên phần] như công cụ doc_case trả về.

  phan_tich(text, danh_muc)  → menu + vai trò, nơi test + câu bằng chứng, bản sửa, chưa test được vì sao,
                               dau_ra (mục kiểm), thao_tac, du_lieu, bo_qua (ý làm ở case khác / ngoài phạm vi), cau_hoi (câu hỏi mở), y_kh
  kiem_plan(plan, text, ban_test, danh_muc) → [{cong, muc: nang|nhac, so, loi}]

Trang web (web/index.html, khối PR) chạy cùng quy tắc bằng JavaScript; các biểu thức ở MAU được nhúng nguyên vào trang
(python plan_rules.py nhung web/index.html) nên chỉ sửa ở đây. tools/thu_plan_rules.py so hai bản phải ra cùng kết quả.
Biểu thức trong MAU phải dùng được cho cả Python và JavaScript (cờ u): không nhóm có tên, không thoát ký tự thừa.
"""
import json
import re
import sys
import unicodedata

NOI = ("edusoft", "web", "mau-in", "app", "api")
KIEU = ("dung-yeu-cau", "doi-chung", "bien", "chan", "khong-doi")
TEN_CONG = {
    "G0": "Case đã có bản sửa, không đang chờ khách", "G1": "Mỗi mục có câu trích trong case",
    "G2": "Mọi nơi test có bằng chứng đều có mục", "G3": "Menu thao tác lấy từ case, không phải menu tham chiếu",
    "G4": "Mỗi ý của khách có mục kiểm hoặc lý do bỏ", "G5": "Mục kiểm là một kết quả nhìn thấy được",
    "G6": "Không có chữ lạ trong ngoặc kép", "G7": "Có mục đối chứng / không đổi", "G8": "Bản test không cũ hơn bản sửa"}

NHOM_PHAN = {
    "Hướng dẫn sử dụng": "GIAI_PHAP", "Trả lời khách": "GIAI_PHAP", "Giải pháp AQ": "GIAI_PHAP", "Các bước xử lý": "GIAI_PHAP",
    "Chi tiết xử lý": "DEV", "Ghi chú dev": "DEV", "Tóm tắt yêu cầu": "BA", "Yêu cầu từ khách hàng": "KH"}
THU_TU = ["GIAI_PHAP", "DEV", "BA", "KH"]
TEN_NHOM = {"GIAI_PHAP": "hướng dẫn / trả lời khách", "DEV": "ghi chú dev", "BA": "BA", "KH": "khách hàng"}
TAB = ["Hệ thống", "Nhân sự", "Kế hoạch", "Tuyển sinh", "Sinh viên", "Ký túc xá", "Đăng ký MH", "Tổ chức thi", "Chính sách HP",
       "Thu/chi HP", "Quản lý điểm", "Quản lý nhập điểm", "Tốt nghiệp", "Khảo sát đánh giá", "Khối lượng"]
_NG = r"\s*(?:/|>|→)\s+"            # bắt buộc có khoảng trắng sau: "Xem/sửa", "Thu/chi" không phải dấu ngăn
_KD = r"giữ nguyên|(?:không|chưa) (?:bị )?(?:thay đổi|ảnh hưởng)|không đổi|như cũ|như trước"

MAU = {                                # tên: (biểu thức, cờ) – dùng chung Python / JavaScript
    # câu mẫu có trong hầu hết case → không phải bằng chứng, không phải mục kiểm
    "cau_mau": (r"[^.\n]*liên hệ admin trường nâng cấp[^\n]*?(?:kiểm tra lại chức năng\.?|$)", "gim"),
    "bo_cau": (r"chúng tôi (?:đã )?(?:thực hiện xong|đã nhận|kiểm tra\b)|vui lòng (?:cung cấp|gửi|cho biết|báo|liên hệ|bổ sung)|(?:nhờ|đề nghị) (?:anh|chị|em|quý|phân hiệu|nhà trường|trường|phòng|support|admin|dev)|"
               r"báo lại|theo hướng dẫn sau|bộ phận hỗ trợ sẽ|thực hiện tương tự|nếu (?:còn|vẫn|cần|nhà trường|trường|phân hiệu|anh|chị)\b|kính (?:gửi|nhờ|chào)|trân trọng|c[áả]m ơn|https?:|^\s*(?:pr|merge|build|commit|test)\b[^.]{0,12}:|codex|chưa chạy thử|"
               r"chúng tôi có thể|đang (?:tính|đề xuất)|để (?:làm|chúng tôi)|đề xuất nhé|^\s*(?:step|instruction|image_refs)\b", "i"),
    # câu tả tình trạng cũ, nguyên nhân, số liệu tra cứu: không phải kết quả cần đạt
    "mo_ta": (r"^(?:vì vậy|do đó|số liệu|nhật ký|hiện trạng|nguyên nhân|trước đây)\b|\bkhi đó\b|\btrước đây (?:chỉ|chưa|không|lấy|vẫn|đang|là)\b|^một số chức năng [^.]* khác với|được chép từ|={3,}", "i"),
    "muc_mo_ta": (r"^(?:nguyên nhân|hiện trạng)\b[^.]{0,30}$", "i"),
    "muc_giai_phap": (r"^(?:giải pháp|hướng dẫn|cách xử lý|kết quả|ghi chú|lưu ý)\b[^.]{0,30}$", "i"),
    "tieu_de": (r"^(?:nguyên nhân|giải pháp|hướng dẫn(?: sử dụng)?|lưu ý|ví dụ|hiện trạng|yêu cầu|phạm vi|đường dẫn|ghi chú|kết quả)\b[^.]{0,60}:?\s*$", "i"),
    "dau_dong": (r"^\s*(?:step:\s*\d+\s*·\s*(?:image_refs:\s*\[[^\]]*\]\s*·\s*)?instruction:\s*|bước\s*\d+\s*[:.–-]\s*|ý\s*\d+\s*[:.–-]\s*|\(?\d{1,2}(?:\.\d{1,2})*\s*[./)]\s+|[-–•+*]\s+|=>\s*|(?:giải pháp|lưu ý|ví dụ|kết quả|nội dung|gợi ý test|hình ảnh kiểm tra(?: \([^)]*\))?)\s*:\s*)", "i"),
    "ngan": (_NG, "g"),
    "duong_dan": (r"(?:^|[^\w/])((?:" + "|".join(TAB) + r")(?:" + _NG + r"(?:[^/>→\n;:()\[\]\"“”.]|/(?=\S))+){1,7})", "g"),
    "het_menu": (r",\s*(?=(?:chọn|check|bấm|cột|tick|nhập|lọc|mở|xem|sau|để|form)\b)|\s+[–-]\s+|\s·\s|\s+để\s+", "i"),
    "tham_chieu": (r"(?:giống|tương tự|như (?:chức năng|menu|màn hình)|lấy lên [^.\n]*ở menu)[^.\n]{0,60}$", "i"),
    "chuan_bi": (r"danh mục|định nghĩa|khai báo|chỉnh định|công thức|thời gian đánh giá|danh sách (?:nhóm )?câu hỏi", "i"),
    "khong_doi": (_KD + r"|không ảnh hưởng|không làm vỡ", "i"),
    "khong_tinh": (_KD + r"|ngoài phạm vi|không làm trong case|phiên bản|không (?:cần|phải) test|import|\?\s*$", "i"),
    "ngoai": (r"ngoài phạm vi|không làm trong case|(?:xử lý|theo dõi|làm)\s+(?:tại|ở)\s+(?:case\s*)?#\d{4,6}|theo dõi ở case|không (?:cần )?test", "i"),
    "dau_web": (r"NetWEB|#/\w+|(?:trên|của) web\b|trang (?:đăng ký|web)[^.\n]{0,40}sinh viên|tài khoản (?:sinh viên|giảng viên|SV|GV|khoa)\b", "i"),
    "dau_in": (r"xuất (?:ra |dữ liệu ra )?(?:file )?excel|mẫu in|phiếu in|file excel|excel có|xuất dữ liệu|\bin (?:và|trực tiếp|thống kê|ra)\b|file xuất|bấm in\b", "i"),
    "dau_edu": (r"\bEdusoft(?:\.NET)?\b(?!\.\w)|FORMXULY", "i"),
    "dau_sv": (r"^(?:khi )?(?:sinh viên|giảng viên|CVHT|tài khoản|menu tài khoản)\b", "i"),
    "phien_ban": (r"\b(20\d\d)\.(\d\d)([A-Z])\.(\d\d)\b", "g"),
    "phien_ban_khac": (r"\b(?:[A-Z]{2,8} )?v\d+\.\d+(?:\.\d+)?\b", "g"),
    "cho_khach": (r"vui lòng (?:cung cấp|gửi|bổ sung|xác nhận)[^.]*để chúng tôi", "i"),
    # một câu là KẾT QUẢ (nhìn thấy / đo được) hay THAO TÁC
    "quan_sat": (r"\bhiện\b(?! nay| tại| có)|hiển thị|không còn|không có|không cho|không bị|không lưu|không tích|không chép|giữ nguyên|không (?:thay )?đổi|không tự|không trả lời|\bbằng\b|=|≤|≥|báo lỗi|báo mã|\bkhóa\b|\bẩn\b|khớp|\btrùng\b|\bvẫn\b|"
                 r"thay (?:cho|bằng)|có (?:thêm )?(?:cột|ô|nút|dòng)|thêm (?:cột|ô|nút|dòng)|đủ|mở (?:được|nhanh)|xuất ra|để trống|có dạng|\bđược\b|thành công|bị chặn|chặn\b|có tên|gom theo|nằm chung|cộng chung|như bình thường$|\bgiữ\b|bỏ qua được|bắt buộc chọn|đổi theo|\btheo đúng\b|chuyển ngữ|tự (?:động|gom)|được (?:chép|thay|đưa|bỏ|hiển thị)|"
                 r"cho kết quả|cập nhật cả|vẫn sửa được|sẽ (?:hiển thị|không|thấy|được|tự)|không thống kê|chép kèm|như cũ|dùng chung", "i"),
    "thao_tac": (r"^(?:để [^,]{3,60},\s*)?(?:[^:.]{3,60}:\s*(?=(?:vào|đặt|bấm|tick|tích)\b))?(?:(?:anh|chị|thầy|cô|em|trường|sinh viên|giảng viên|khoa|người dùng|nhà trường|tài khoản [^,.]{2,20}?)\s+)?(?:vào|mở|chọn|bấm|nhấn|nhập|tích|tick|check|gán|đăng nhập|kiểm tra|chuyển sang|xuất|thêm trường|tải lại|test bằng|đặt|thực hiện|quay lại|truy cập|dùng user|in lại|khai báo|phân quyền cho|thu hồi quyền)\b", "i"),
    "ket_qua_dai": (r"\b(?:sẽ|không còn|trùng với|hiện|hiển thị|vẫn|lưu lại được|không cho)\b", "i"),
    "mong_muon": (r"^(?:đã khắc phục|đã xử lý|trường (?:cần|muốn)|kh (?:cần|muốn)|khách (?:cần|muốn)|nhờ|đề nghị|kính)", "i"),
    "chu_code": (r"^(?:màn hình|trang|form) có\s*[“\"]", "i"),
    "mo_ho": (r"đúng (?:yêu cầu|như mong|theo yêu cầu)|hoạt động (?:bình thường|tốt)|như KH (?:mong muốn|yêu cầu)|^không (?:còn )?lỗi\.?$|theo file đính kèm", "i"),
    # loại mục
    "k_chan": (r"không lưu|không cho|báo lỗi|liệt kê các dòng lỗi|\bkhóa\b|không tích được|không được (?:phép|bỏ)|nhỏ hơn hoặc bằng|(?:≤|<=)\s*0", "i"),
    "k_khong_doi": (_KD + r"|tiếng việt:? vẫn|không bị (?:chép|ghi) đè|vẫn (?:giữ|hiển thị tiếng|\"?semester|đủ)|không điều chỉnh lại", "i"),
    "k_doi_chung": (r"chưa (?:check|tích|tick|nhập|có)[^.]*(?:vẫn|thì|hiển thị|giữ)|trường khác|form mặc định|không tích ô|loại nào chưa|không thuộc", "i"),
    "k_bien": (r"để trống|trống|trước khi cập nhật|đã nhập trước|đã khai báo trước|nếu [^.]*chưa|không có điểm|lẻ|=\s*[\d.,]+\s*giờ", "i"),
    # hỏi lại
    "muc_hoi": (r"^(?:\d+[.)]\s*)?(?:cần (?:trường )?xác nhận|cần xác nhận với|lưu ý, nhờ|nội dung nhờ)[^\n]*$", "i"),
    "da_co": (r"\bhiện đã\b", "i"),
    "can_ho_so": (r"sinh viên|giảng viên|\\b(?:SV|GV|lớp|tổ thi|hồ sơ|đơn|phiếu|điểm)\\b", "i"),
    "nhan": (r"^\s*(?:ý|bước|lần)\s*\d+", "i"),
    "so_y": (r"^\s*(?:ý\s*)?(\d{1,2})\s*(?:[./)–-]|:)\s*(?=\S)", "i"),
    "du_lieu": (r"(?:dữ liệu test[^:\n]*:\s*[^\n]+|\b(?:SV|MSSV|MSV|mã SV)\b:?\s+[0-9A-Z]{0,4}\d{6}[0-9A-Z.]*[0-9A-Z](?:\s+và\s+\d{6,}[0-9A-Z]*)?)", "i"),
    "hieu_chinh": (r"^(?:giải pháp\s*:\s*)?(?:chương trình (?:cũng )?(?:đã )?được sửa\s*:\s*|chúng tôi (?:cũng )?đã (?:hiệu chỉnh|điều chỉnh|sửa|bổ sung)(?: (chức năng [^,.]{2,40}?))? (?:để|sao cho)(?: từ nay)?\s*|đã (?:điều chỉnh|hiệu chỉnh|sửa) [^,.]{2,30} để\s+)", "i"),
    "da_xoa": (r"^(?:chúng tôi )?(?:đã )(?:xóa|xoá|bỏ|tắt|gỡ)\s+", "i"),
    "loi_goi": (r"^(?:sau khi nâng cấp,\s*)?(?:(?:anh|chị|thầy|cô)(?:/(?:anh|chị|thầy|cô))*\s+)?(?:vui lòng\s+)?(?=\S)", "i"),
    "bo_sung": (r"^(?:chúng tôi (?:đã )?)?(?:bổ sung|thêm)(?: thêm)?\s+(?=\S)", "i"),
    "tu": (r"[a-zà-ỹđ0-9]+", "g"),
}
DUNG = set("các của cho với khi thì này đó được không trong theo vào bấm một những hoặc đúng lại rồi test chọn trên từ như đã còn hiển thị anh chị "
           "trường chúng tôi menu màn hình chức năng sau trước cần phải thêm nhập".split())


def _f(co):
    return (re.I if "i" in co else 0) | (re.M if "m" in co else 0)


R = {k: re.compile(p, _f(c)) for k, (p, c) in MAU.items()}


def chuan(s):
    s = unicodedata.normalize("NFC", s or "").lower()
    s = re.sub(r"[“”\"'‘’`*]", "", s)
    s = re.sub(r"[–—]", "-", s)
    return re.sub(r"\s+", " ", s).strip()


def tach_phan(text):
    """Nội dung case → {tên phần: chữ}. [FORMXULY], [ REPORT ]… nằm trong chữ, không phải tên phần."""
    ra, ten = {}, "Đầu case"
    for dong in unicodedata.normalize("NFC", text or "").replace("\r", "").split("\n"):
        m = re.fullmatch(r"\[([^\]:]+)\]", dong.strip())
        if m and m.group(1)[0] != " " and not re.match(r"[A-Z]{3}", m.group(1)):
            ten = m.group(1).strip()
            ra.setdefault(ten, [])
        else:
            ra.setdefault(ten, []).append(dong)
    return {k: re.sub(r"\[IMAGE:[^\]]*\]", "", "\n".join(v)).strip() for k, v in ra.items()}


def theo_nhom(phan):
    ra = {n: "" for n in THU_TU}
    for ten, nd in phan.items():
        n = NHOM_PHAN.get(ten)
        if n:
            ra[n] += "\n" + R["cau_mau"].sub("", nd)
    return ra


# ---------- menu ----------
def _kd(p):
    """Đường dẫn → khoá so sánh: bỏ khoảng trắng quanh dấu ngăn, dấu chấm / hai chấm cuối đoạn."""
    p = re.sub(r"\s*(?:/|>|→)\s*", "/", chuan(p))
    return re.sub(r"\s*[.:]\s*(?=/|$)", "", p)


_NHO = {}


def _khoa_dm(danh_muc):
    k = id(danh_muc)
    if k not in _NHO or _NHO[k][0] != len(danh_muc):
        ds = [(x.get("path") or x.get("duong_dan")) if isinstance(x, dict) else x for x in danh_muc]
        nhom = {}
        for d in ds:
            q = _kd(d)
            nhom.setdefault(q.split("/")[0], []).append((q, re.sub(r"\s*/\s*", " / ", d).strip()))
        for v in nhom.values():
            v.sort(key=lambda t: -len(t[0]))
        _NHO.clear()
        _NHO[k] = (len(danh_muc), nhom)
    return _NHO[k][1]


def cat_theo_danh_muc(menu_tho, danh_muc):
    """Case hay viết dính chữ sau tên menu: lấy đường dẫn DÀI NHẤT của danh mục khớp phần đầu. Không khớp → None (giữ chữ gốc)."""
    q = _kd(menu_tho)
    for d, goc in _khoa_dm(danh_muc).get(q.split("/")[0], ()):
        if q.startswith(d) and d.count("/") and not re.match(r"[\w/]", q[len(d):len(d) + 1]):
            return goc
    return None


def tim_menu(nhom, danh_muc=()):
    """[{menu, vai_tro: thao-tac | chuan-bi | tham-chieu, nguon, trong_danh_muc, web}]"""
    ra, co = [], set()
    for n in THU_TU:
        for m in R["duong_dan"].finditer(nhom[n]):
            tho, dau = m.group(1), m.start(1)
            dm = cat_theo_danh_muc(tho, danh_muc) if danh_muc else None
            s = dm or R["het_menu"].split(tho)[0].strip(" ,")
            cap = [c.strip() for c in R["ngan"].split(s) if c.strip()]
            if len(cap) < 2 or _kd("/".join(cap)) in co:
                continue
            co.add(_kd("/".join(cap)))
            truoc = nhom[n][max(0, dau - 80):dau]
            doan = nhom[n][max(0, dau - 400):dau]
            web = not dm and doan.lower().rfind("netweb") > doan.lower().rfind("edusoft")
            vai = "tham-chieu" if R["tham_chieu"].search(truoc) else "chuan-bi" if R["chuan_bi"].search(cap[-1]) else "thao-tac"
            ra.append({"menu": " / ".join(cap), "vai_tro": vai, "nguon": n, "trong_danh_muc": bool(dm), "web": web})
    return ra


# ---------- nơi test ----------
def noi_test(nhom, menu, ban_khac=""):
    """Lấy ở nhóm tin cậy nhất có bằng chứng; mã phân hệ và câu mẫu nâng cấp KHÔNG tính. Cho phép nhiều nơi."""
    ra = {}
    for ten, dau in (("edusoft", "dau_edu"), ("web", "dau_web"), ("mau-in", "dau_in")):
        for n in THU_TU[:3]:
            cau = [c.strip() for c in _tach(nhom[n]) if R[dau].search(c) and not R["khong_tinh"].search(c)]
            if ten != "mau-in":
                cau = [x["menu"] for x in menu if x["nguon"] == n and x["vai_tro"] != "tham-chieu" and x["web"] == (ten == "web")] + cau
            if cau:                                   # chỉ BA nhắc tới → hỏi lại, chưa bắt buộc có mục test
                ra[ten] = {"nguon": n, "bang_chung": cau[0][:160], "chac": n != "BA" or bool(ten == "edusoft" and any(x["nguon"] == n and x["trong_danh_muc"] for x in menu))}
                break
    if not ra.get("web") and ban_khac:                # phiên bản kiểu "RRS v1.10.0" = ứng dụng web riêng
        ra["web"] = {"nguon": "DEV", "bang_chung": ban_khac, "chac": True}
    if ra.get("web", {}).get("chac") and ra.get("edusoft", {}).get("nguon") == "BA":
        ra["edusoft"]["chac"] = False                 # đã làm trên web, chỉ BA còn nhắc Edusoft → hỏi lại
    return ra


# ---------- phiên bản ----------
def phien_ban(phan):
    """Bản sửa = phiên bản CUỐI trong 'Chi tiết xử lý' (case sửa nhiều lần thì lần sau nằm dưới)."""
    ds = R["phien_ban"].findall(phan.get("Chi tiết xử lý", ""))
    if not ds:
        ds = R["phien_ban"].findall(phan.get("Trả lời khách", "") + "\n" + phan.get("Đầu case", ""))[:1]
    if ds:
        return "%s.%s%s.%s" % tuple(ds[-1])
    m = R["phien_ban_khac"].findall(phan.get("Chi tiết xử lý", ""))      # app web riêng: "RRS v1.10.0"
    return m[-1] if m else None


def san_sang_test(phan):
    if R["cho_khach"].search(phan.get("Trả lời khách", "")):
        return "đang chờ khách bổ sung thông tin"
    if not phien_ban(phan):
        return "chưa ghi phiên bản có bản sửa"
    return None


def ban_test_du(ban_test, ban_sua):
    a, b = R["phien_ban"].search(ban_test or ""), R["phien_ban"].search(ban_sua or "")
    return None if not (a and b) else a.groups() >= b.groups()


# ---------- câu → mục ----------
def _tach(doan):
    """Tách câu: xuống dòng; dấu . ; trước chữ hoa / chữ thường, không tách trong ngoặc và trong số."""
    ra = []
    for dong in (doan or "").split("\n"):
        ngoac, dau, i = 0, 0, 0
        while i < len(dong):
            c = dong[i]
            if c in "([{":
                ngoac += 1
            elif c in ")]}":
                ngoac = max(0, ngoac - 1)
            elif not ngoac and (c == ";" or (c == "." and re.match(r"\.\s+[A-ZÀ-ỸĐ\"“\d]", dong[i:]) and not re.search(r"^\s*\(?\d{1,2}$|\b(?:vd|tr)$", dong[dau:i]))):
                ra.append(dong[dau:i + 1])
                dau = i + 1
            i += 1
        ra.append(dong[dau:])
    return [x.strip() for x in ra if x.strip()]


def _tu(s):
    return {w for w in R["tu"].findall(chuan(s)) if (len(w) >= 2 or w.isdigit()) and w not in DUNG}


def _hoa(s):
    return s[:1].upper() + s[1:]


def _gon(cau):
    """Câu trong case → chữ của mục kiểm (câu trích vẫn giữ nguyên ở nguon.trich)."""
    m = R["hieu_chinh"].match(cau)
    s = (m.group(1) + ": " if m and m.group(1) else "") + cau[m.end():] if m else cau
    s = R["loi_goi"].sub("", R["da_xoa"].sub("Không còn ", s), count=1)
    m = R["bo_sung"].match(s)
    if m:
        s = "Có " + s[m.end():]
    return _hoa(s.strip(" .;,:–-"))


def _bo_dau_dong(s):
    for _ in range(3):
        t = R["dau_dong"].sub("", s, count=1)
        if t == s:
            break
        s = t
    return s.strip()


def _che(s):
    return re.sub(r"[“\"][^”\"]*[”\"]|\([^)]*\)", lambda m: "_" * len(m.group(0)), s)


def _kieu(s):
    for k, ten in (("k_doi_chung", "doi-chung"), ("k_khong_doi", "khong-doi"), ("k_chan", "chan"), ("k_bien", "bien")):
        if R[k].search(s):
            return ten
    return "dung-yeu-cau"


def _noi_cua(s, menu, co, truoc):
    """Nơi test của một câu: dấu hiệu trong câu → nơi của câu trước → nơi đầu tiên của case."""
    web, edu = R["dau_web"].search(s) or R["dau_sv"].search(s), R["dau_edu"].search(s)
    inn = R["dau_in"].search(s)
    if inn and "mau-in" in co and not R["khong_tinh"].search(s):
        return "mau-in"
    if web and "web" in co:
        return "web"
    if (edu or any(chuan(x["menu"].split(" / ")[-1]) in chuan(s) and not x["web"] for x in menu)) and "edusoft" in co:
        return "edusoft"
    return truoc if truoc in co else (co[0] if co else "edusoft")


def rut_muc(phan, menu, noi):
    """→ (dau_ra, thao_tac, bo_qua). Đọc hướng dẫn / trả lời khách trước, rồi ghi chú dev; BA chỉ dùng khi hai nguồn kia không có mục."""
    co = [k for k in ("edusoft", "web", "mau-in") if k in noi and noi[k]["chac"]] or [k for k in ("edusoft", "web", "mau-in") if k in noi]
    dau_ra, thao, bo, thay = [], [], [], []

    def trung(s):
        t = _tu(s)
        so = {w for w in t if re.search(r"\d{3}", w)}
        return any(t and so == {w for w in u if re.search(r"\d{3}", w)} and len(t & u) >= 0.8 * min(len(t), len(u)) and abs(len(t) - len(u)) <= 0.6 * max(len(t), len(u)) for u in thay)

    def doc(ten, chi_ket_qua=False):
        cum, ten_cum, truoc_noi, hoi, cha, mo_ta = 0, "", co[0] if co else "", False, "", False
        for dong in R["cau_mau"].sub("", phan.get(ten, "")).split("\n"):
            d = dong.strip()
            if not d:
                continue
            if R["muc_hoi"].search(d):                 # phần hỏi lại trường: không phải kết quả
                hoi = True
                continue
            if R["muc_mo_ta"].search(d) or R["muc_giai_phap"].search(d):
                mo_ta = bool(R["muc_mo_ta"].search(d))
                continue
            if mo_ta:
                continue
            if R["nhan"].search(d) or re.match(r"^\d{1,2}[./)]\s", d):
                cum += 1
                ten_cum = _bo_dau_dong(d)[:80]
                if not re.match(r"^\s*\d", d):
                    hoi = False
            if hoi and not R["k_chan"].search(d) and not R["da_co"].search(d):      # chỉ giữ câu nói phần mềm chặn / đã làm gì
                continue
            if re.match(r"^\d{1,2}[./)]\s", d) and len(d) < 90 and d[-1] not in ".;:" and not R["quan_sat"].search(_che(d)) and not R["bo_sung"].match(ten_cum):
                continue                               # dòng tên ý ("1/ Chọn năm học khi đăng ký")
            noi_dong = ""
            for cau in _tach(d):
                s = _bo_dau_dong(cau)
                if len(s) < 12 or R["tieu_de"].search(s) or s.endswith("?") or R["mo_ta"].search(s):
                    continue
                if R["ngoai"].search(s) and not R["khong_doi"].search(s):
                    bo.append({"phan": ten, "trich": s})
                    continue
                if R["bo_cau"].search(s):
                    continue
                if re.match(r"^\W*gợi ý test", cau, re.I) and "→" in s:    # "Gợi ý test: khai báo … → in … → các lớp nằm chung nhóm D"
                    ds = [x.strip(" .;") for x in s.split("→")]
                    n = _noi_cua(s, menu, co, truoc_noi)
                    thao.extend([{"noi": n, "cum": cum, "noi_dung": _hoa(x), "nguon": {"phan": ten, "trich": x}} for x in ds[:-1]])
                    dau_ra.append({"nhom": "check", "noi": n, "kieu": _kieu(ds[-1]), "cum": cum, "ten_cum": ten_cum, "noi_dung": _gon(ds[-1]), "nguon": {"phan": ten, "trich": ds[-1]}})
                    continue
                n = _noi_cua(s, menu, co, noi_dong or truoc_noi)
                noi_dong = n
                if n != "mau-in":
                    truoc_noi = n
                m = _che(s)                            # chữ trong ngoặc kép / ngoặc đơn là tên ô, ví dụ – không xét
                tt, qs = R["thao_tac"].search(m), R["quan_sat"].search(m)
                sau = tt and qs and R["ket_qua_dai"].search(m, tt.end())      # "vào …, chọn … sẽ thấy tên tiếng Anh": vừa bước vừa kết quả
                if tt and s.endswith(":"):             # "Nhập tên tiếng Anh ở các chức năng:" → các gạch đầu dòng bên dưới là bước con
                    cha = _hoa(s.strip(" .;,:"))
                    continue
                if cha and not qs and re.match(r"^[-–•+]", d) and not chi_ket_qua:
                    if not trung(s):
                        thay.append(_tu(s))
                        thao.append({"noi": n, "cum": cum, "noi_dung": cha + ": " + s.strip(" .;,"), "nguon": {"phan": ten, "trich": s}})
                    continue
                if not re.match(r"^[-–•+]", d):
                    cha = ""
                if s.endswith(":"):
                    continue
                if tt and not sau:
                    if not chi_ket_qua and not trung(s):
                        thay.append(_tu(s))
                        thao.append({"noi": n, "cum": cum, "noi_dung": _hoa(R["loi_goi"].sub("", s, count=1).strip(" .;,")), "nguon": {"phan": ten, "trich": s}})
                    continue
                if not (qs or R["bo_sung"].match(s) or R["hieu_chinh"].match(s) or sau) or R["duong_dan"].fullmatch(s):
                    continue
                if trung(s) or len(s) > 420:
                    continue
                thay.append(_tu(s))
                dau_ra.append({"nhom": "check", "noi": n, "kieu": _kieu(s), "cum": cum, "ten_cum": ten_cum, "noi_dung": _gon(s),
                               "nguon": {"phan": ten, "trich": s}})

    for ten in ("Hướng dẫn sử dụng", "Các bước xử lý", "Trả lời khách", "Giải pháp AQ"):
        doc(ten)
    doc("Chi tiết xử lý")
    if len(dau_ra) < 2:
        doc("Ghi chú dev", True)
    ba = tach_ba(phan.get("Tóm tắt yêu cầu", ""))
    bo += [{"phan": "Tóm tắt yêu cầu", "trich": x} for x in ba["bo"]]
    if not dau_ra:                                     # chưa có hướng dẫn: BA là căn cứ, người test xem lại
        phan = dict(phan, **{"Tóm tắt yêu cầu": ba["yeu_cau"]})
        doc("Tóm tắt yêu cầu", True)
    if "mau-in" in co and not any(x["noi"] == "mau-in" for x in dau_ra):      # có bước xuất file mà câu kết quả ngay sau không nhắc chữ "file": kết quả đó nằm trong file
        for b in [x for x in thao if x["noi"] == "mau-in"]:
            t = phan.get(b["nguon"]["phan"], "")
            for x in dau_ra:
                if x["nguon"]["phan"] == b["nguon"]["phan"] and x["noi"] == "edusoft" and t.find(x["nguon"]["trich"]) > t.find(b["nguon"]["trich"]) >= 0:
                    x["noi"] = "mau-in"
        if "edusoft" in noi and any(x["noi"] == "mau-in" for x in dau_ra) and not any(x["noi"] == "edusoft" for x in dau_ra):
            noi["edusoft"]["qua_file"] = True             # Edusoft chỉ là nơi bấm xuất, kết quả xem trong file
    return dau_ra, thao, bo


def tach_ba(t):
    """Phần BA: yeu_cau (sau mục 'Yêu cầu' / 'Đề xuất', bỏ hiện trạng – lưu ý – hướng xử lý) + các câu nói làm ở case khác."""
    ra, giu, bo = [], True, []
    for d in (t or "").split("\n"):
        k = chuan(_bo_dau_dong(d))
        if len(k) < 60 and re.match(r"(?:hiện trạng|nguyên nhân|hướng xử lý|đề nghị kỹ thuật|cần (?:trường )?xác nhận|đường dẫn|ước lượng|ghi nhận|đã kiểm tra|trường phản ánh|các case liên quan)", k):
            giu = False
        elif len(k) < 60 and re.match(r"(?:yêu cầu|đề xuất|phạm vi|lưu ý|hiển thị trên|công thức)", k):
            giu = True
        for c in _tach(d):
            if R["ngoai"].search(c) and not re.search(r"ảnh hưởng", c):
                bo.append(_bo_dau_dong(c))
        if giu:
            ra.append(d)
    return {"yeu_cau": "\n".join(ra), "bo": bo}


def y_khach(phan):
    """Từng ý khách nêu (đánh số thì theo số; không thì cả đoạn là một ý). Bỏ lời chào, câu hỏi thăm."""
    ds, cur = [], None
    for d in R["cau_mau"].sub("", phan.get("Yêu cầu từ khách hàng", "")).split("\n"):
        d = d.strip()
        if not d:
            continue
        m = R["so_y"].match(d)
        if m:
            cur = {"so": m.group(1), "chu": d[m.end():].strip()}
            ds.append(cur)
        elif cur:
            cur["chu"] += "\n" + d
        else:
            if ds and ds[-1]["so"] == "":
                ds[-1]["chu"] += "\n" + d
            else:
                ds.append({"so": "", "chu": d})
    co_so = [x for x in ds if x["so"]]
    return co_so or [x for x in ds if len(x["chu"]) > 25]


def phu_y(y, dau_ra, bo, nhom):
    """Một ý của khách đã có mục kiểm (đủ), có lý do bỏ (bo), hay chưa thấy (thieu)."""
    if y["so"]:
        rx = re.compile(r"\bý\s*%s\b" % y["so"], re.I)
        for b in bo:
            if rx.search(b["trich"]):
                return "bo", b["trich"]
        if any(rx.search(x.get("ten_cum") or "") or rx.search(x["nguon"]["trich"]) for x in dau_ra) or rx.search(nhom["GIAI_PHAP"]):
            return "du", ""
    t = _tu(y["chu"])
    hit = max([len(t & (_tu(x["noi_dung"]) | _tu(x["nguon"]["trich"]))) for x in dau_ra] or [0])
    return ("du", "") if hit >= min(3, max(1, len(t) // 4)) else ("thieu", "")


def cau_hoi_mo(phan, nhom, noi, dau_ra, bo, y, menu):
    """Câu hỏi mở: hỏi ai, câu hỏi, các câu trích. Chỉ nêu khi có căn cứ trong case."""
    ra = []

    def them(ai, hoi, *trich):
        t = _tu(hoi)
        if any(x["hoi_ai"] == ai and len(t & _tu(x["cau_hoi"])) >= 0.6 * min(len(t), len(_tu(x["cau_hoi"]))) for x in ra if ai == "Trường"):
            return
        ra.append({"hoi_ai": ai, "cau_hoi": hoi, "trich": [t[:220] for t in trich if t]})
    ngoai = [b["trich"] for b in bo if b["phan"] == "Tóm tắt yêu cầu" and not re.search(r"#\d{4,6}", b["trich"])]
    lam = [(k, c) for k in ("GIAI_PHAP", "DEV") for c in _tach(nhom[k]) if len(c) > 20 and not R["bo_cau"].search(c)]
    for b in ngoai:                                    # BA nói không làm, Dev / hướng dẫn lại có
        tb, ung = _tu(re.sub(R["ngoai"], "", b)), None
        for k, c in lam:
            g = len(tb & _tu(c))
            if g >= 4 and (not ung or g / len(_tu(c)) ** .5 > ung[0]):
                g = g / len(_tu(c)) ** .5
                ung = (g, k, c)
        if ung:
            them("BA + Dev", "BA ghi phần này không làm trong case, nhưng %s lại nhắc tới. Có test trong case này không?" % TEN_NHOM[ung[1]], b, ung[2])
    if not noi and dau_ra:
        them("BA", "Case không nói rõ phải test ở đâu (Edusoft, web hay mẫu in).")
    for k, v in noi.items():
        if not v["chac"]:
            them("BA", "Chỉ BA nhắc tới %s. Có cần test ở đó không?" % {"web": "web", "edusoft": "Edusoft", "mau-in": "mẫu in / file xuất"}.get(k, k), v["bang_chung"])
    for x in y:
        if x["kq"] == "thieu":
            them("BA / Dev", "Chưa thấy cách xử lý cho ý này của khách%s." % ((" (ý %s)" % x["so"]) if x["so"] else ""), x["chu"].split("\n")[0])
    for ten in ("Tóm tắt yêu cầu", "Trả lời khách", "Hướng dẫn sử dụng"):   # phần "Cần trường xác nhận" chưa có trả lời ("->")
        trong, n = False, 0
        for d in phan.get(ten, "").split("\n"):
            s = d.strip()
            if not s:
                continue
            if R["muc_hoi"].search(s):
                trong = True
            elif trong and (re.match(r"^\d+[.)]\s", s) or re.match(r"^-\s", s)) and n < 4:
                if not re.search(r"->|→|=>", s):
                    them("Trường", _bo_dau_dong(s)[:220], s)
                    n += 1
            elif trong and len(s) < 60 and not re.match(r"^[-\d]", s):
                trong = False
    if not R["du_lieu"].search("\n".join(nhom[k] for k in ("DEV", "BA", "KH", "GIAI_PHAP"))) and any(R["can_ho_so"].search(x["noi_dung"]) for x in dau_ra):
        them("Dev", "Case chưa ghi hồ sơ / kỳ dữ liệu nào để test. Dev đã thử với dữ liệu nào?")
    return ra


def phan_tich(text, danh_muc=()):
    phan = tach_phan(text)
    nhom = theo_nhom(phan)
    menu = tim_menu(nhom, danh_muc)
    ban = phien_ban(phan)
    noi = noi_test(nhom, menu, ban if ban and re.search(r"v\d+\.", ban) else "")
    ra, thao, bo = rut_muc(phan, menu, noi)
    cho = san_sang_test(phan)
    if cho and "chờ khách" in cho:                     # chưa có gì để test: không lập bảng
        ra, thao = [], []
    y = []
    for x in y_khach(phan):
        kq, vi = phu_y(x, ra, bo, nhom)
        y.append(dict(x, kq=kq, vi=vi))
    dl = [m.group(0).strip() for m in R["du_lieu"].finditer("\n".join(nhom[k] for k in ("DEV", "BA", "GIAI_PHAP")))]
    return {"menu": menu, "noi_test": noi, "ban_sua": ban, "chua_test_duoc": cho, "dau_ra": ra, "thao_tac": thao, "bo_qua": bo,
            "y_kh": y, "du_lieu": list(dict.fromkeys(dl))[:4],
            "cau_hoi": [] if cho and "chờ khách" in cho else cau_hoi_mo(phan, nhom, noi, ra, bo, y, menu)}


# ---------- cổng kiểm ----------
def kiem_muc(muc, tc, tc_kd=None):
    """muc: {nhom, noi_dung, nguon: {phan, trich}} ; tc = chuan(nội dung case). → [(cổng, lỗi)]"""
    loi, nd = [], str(muc.get("noi_dung") or "").strip()
    ng = muc.get("nguon")
    trich = (ng or {}).get("trich", "") if isinstance(ng, dict) else ""
    if isinstance(ng, dict) and ng.get("tu") in ("kb", "nguoi-test"):   # cách test người dùng đã dạy trong KB / dòng người test tự thêm
        return loi
    if not trich:
        loi.append(("G1", "không có câu trích trong case"))
    elif chuan(trich) not in tc:
        loi.append(("G1", "câu trích không có trong case"))
    if muc.get("nhom") == "check":
        if R["mong_muon"].search(nd):
            loi.append(("G5", "chép yêu cầu, chưa phải kết quả nhìn thấy được"))
        elif R["mo_ho"].search(nd):
            loi.append(("G5", "quá chung, không biết phải thấy gì"))
        elif not R["quan_sat"].search(nd) and not re.match(r"^Có\s", nd):
            loi.append(("G5", "không nói rõ phải thấy gì"))
        if re.sub(r"\([^)]*\)", "", nd).count(";") >= 1:
            loi.append(("G5", "gộp nhiều kết quả, tách mỗi mục một kết quả"))
    la = [c for c in re.findall(r"[“\"]([^”\"]{3,})[”\"]", nd) if chuan(c).strip(" :.") not in tc]
    if la:
        loi.append(("G6", "chữ không có trong case: " + "; ".join(la)))
    elif R["chu_code"].search(nd):
        loi.append(("G6", "chỉ kiểm chữ có trên màn hình"))
    return loi


def kiem_plan(plan, text_case, ban_test=None, danh_muc=(), pt=None):
    """→ [{cong, muc, so, loi}] – so = số thứ tự mục (1…) hoặc 0 khi lỗi của cả bảng."""
    pt, ra = pt or phan_tich(text_case, danh_muc), []
    muc = plan.get("cac_muc") or []
    kiem = [m for m in muc if m.get("nhom") in ("check", "reg")]

    def loi(cong, s, so=0, muc_do="nang"):
        ra.append({"cong": cong, "muc": muc_do, "so": so, "loi": s})
    if pt["chua_test_duoc"]:
        loi("G0", pt["chua_test_duoc"])
    tc = chuan(re.sub(r"\[IMAGE:[^\]]*\]", "", text_case))
    for i, m in enumerate(muc, 1):
        if m.get("nhom") in ("check", "reg"):
            for c, s in kiem_muc(m, tc):
                loi(c, s, i)
        mm = re.match(r"^(?:mở|vào) menu\s+(.+?)\.?$", str(m.get("noi_dung") or ""), re.I)
        if mm and not (isinstance(m.get("nguon"), dict) and m["nguon"].get("tu")):
            k = _kd(mm.group(1))
            tc_ref = [x for x in pt["menu"] if x["vai_tro"] == "tham-chieu" and k.startswith(_kd(x["menu"]))]
            if tc_ref:
                loi("G3", "menu này case chỉ nhắc để so sánh", i)
            elif pt["menu"] and "/" in k and not any(k.startswith(_kd(x["menu"])) or _kd(x["menu"]).startswith(k) for x in pt["menu"]):
                loi("G3", "menu không có trong case", i)
    if not kiem:
        loi("G2", "chưa có mục kiểm nào")
    else:
        thieu = [k for k, v in pt["noi_test"].items() if v["chac"] and not v.get("qua_file") and k not in {m.get("noi") for m in kiem}]
        if thieu:
            loi("G2", "case có bằng chứng ở %s nhưng bảng không có mục nào" % ", ".join(sorted(thieu)))
    for y in pt["y_kh"]:
        if y["kq"] == "bo":
            continue
        kq = phu_y(y, [{"noi_dung": m.get("noi_dung") or "", "ten_cum": m.get("ten_cum") or "", "nguon": m.get("nguon") if isinstance(m.get("nguon"), dict) and m["nguon"].get("trich") else {"trich": ""}} for m in kiem], pt["bo_qua"], {"GIAI_PHAP": ""})[0] if y["so"] else y["kq"]
        if kq == "thieu":
            loi("G4", "ý %scủa khách chưa có mục kiểm: %s" % ((y["so"] + " ") if y["so"] else "", y["chu"].split("\n")[0][:120]), 0, "nang" if y["so"] else "nhac")
    if kiem and not any(m.get("nhom") == "reg" or m.get("kieu") in ("doi-chung", "khong-doi") for m in kiem):
        loi("G7", "chưa có mục đối chứng / không đổi", 0, "nhac")
    if ban_test_du(ban_test, pt["ban_sua"]) is False:
        loi("G8", "bản test %s cũ hơn bản sửa %s" % (ban_test, pt["ban_sua"]))
    return ra


def doc_danh_muc(duong_file):
    """edusoft-catalog.json (menus) hoặc danh sách menu {duong_dan}."""
    with open(duong_file, encoding="utf-8") as f:
        d = json.load(f)
    return d["menus"] if isinstance(d, dict) else d


def nhung(html):
    """Đưa MAU, DUNG… vào trang (khối #plan-rules) để bản JavaScript dùng đúng các biểu thức này."""
    o = {"MAU": {k: list(v) for k, v in MAU.items()}, "DUNG": sorted(DUNG), "NHOM": NHOM_PHAN, "THU_TU": THU_TU, "TEN_NHOM": TEN_NHOM, "CONG": TEN_CONG}
    s = json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return re.sub(r'(<script type="application/json" id="plan-rules">).*?(</script>)', lambda m: m.group(1) + s + m.group(2), html, count=1, flags=re.S)


def main():
    import os
    a = sys.argv[1:]
    cat = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "edusoft-catalog.json")
    doc = lambda p: open(p, encoding="utf-8").read()
    if len(a) >= 2 and a[0] == "nhung":
        h = doc(a[1])
        open(a[1], "w", encoding="utf-8", newline="\n").write(nhung(h))
        return
    dm = doc_danh_muc(cat) if os.path.exists(cat) else ()
    if len(a) >= 2 and a[0] == "doc":
        print(json.dumps(phan_tich(doc(a[1]), dm), ensure_ascii=False, indent=1))
    elif len(a) >= 3 and a[0] == "kiem":
        l = kiem_plan(json.loads(doc(a[1])), doc(a[2]), (a[3:] or [None])[0], dm)
        print("\n".join("%s %s%s: %s" % (x["cong"], x["muc"], " mục %d" % x["so"] if x["so"] else "", x["loi"]) for x in l) or "Không có lỗi")
    else:
        raise SystemExit("Dùng: plan_rules.py doc <case.txt> | kiem <plan.json> <case.txt> [bản đang cài] | nhung web/index.html")


if __name__ == "__main__":
    main()
