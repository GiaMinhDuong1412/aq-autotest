#!/usr/bin/env python3
"""ĐỌC NGƯỢC bản Edusoft đang cài: mở Edusoft.NET.exe và các .dll cạnh nó (chỉ đọc), lấy ra tên màn hình, ô nhập, nút, cột, nhãn,
câu thông báo – đúng của bản đang test, không phụ thuộc source trên TFS.

  python doc_nguoc.py "<đường dẫn>\\Edusoft.NET.exe" [--tim "sinh viên"] [--json ra.json]

Cách đọc: file .NET có sẵn bảng mô tả (metadata) và mã trung gian (IL). Hàm InitializeComponent của mỗi form gán tên / nhãn cho từng
điều khiển, nên chỉ cần đi theo các lệnh gán đó. KHÔNG chạy file, không dựng lại source, không ghi gì vào thư mục Edusoft; chỉ mở .exe / .dll
(không đọc *.config), bỏ chuỗi giống mật khẩu / chuỗi kết nối / câu SQL. Chỉ thư viện chuẩn.
"""
import argparse
import datetime
import json
import re
import struct
import sys
import time
from pathlib import Path

BAN_DOC = "2"                                                         # đổi cách đọc thì tăng: kết quả đã lưu bằng cách cũ phải đọc lại
BO_FILE = re.compile(r"^(DevExpress|System|Microsoft|Telerik|Infragistics|EntityFramework|Newtonsoft|log4net|NLog|EPPlus|itextsharp|Interop\.|Ionic|"
                     r"mscorlib|netstandard|RabbitMQ|Google\.|Oracle|MySql|SQLite|DocumentFormat|ClosedXML|NPOI|Aspose|Spire|BouncyCastle|QRCoder|zxing|"
                     r"AjaxControlToolkit|Unity|stdole|office|ExcelLibrary|OpenPop|StackExchange|Azure|AutoMapper|SharpZipLib|ICSharpCode)", re.I)
BO_CHU = re.compile(r"password|passwd|pwd\s*=|data source\s*=|initial catalog|user id\s*=|connection ?string|api_?key|secret|bearer |-----BEGIN|"
                    r"^\s*(select|insert|update|delete|exec|declare|create|alter|with|from|where)\b", re.I)
VN = re.compile(r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]", re.I)


class KhongPhaiNet(Exception):
    pass


# ------------------------------------------------------------------ bảng metadata (ECMA-335 II.22)
# mỗi cột: 2 / 4 = số byte cố định · 's' #Strings · 'g' #GUID · 'b' #Blob · ('t', bảng) chỉ số bảng · ('c', bits, bảng…) chỉ số mã hoá
TDR = ("c", 2, 2, 1, 27)
HASCA = ("c", 5, 6, 4, 1, 2, 8, 9, 10, 0, 14, 23, 20, 17, 26, 27, 32, 35, 38, 39, 40, 42, 44, 43)
RESSC = ("c", 2, 0, 26, 35, 1)
BANG = {
    0: (2, "s", "g", "g", "g"), 1: (RESSC, "s", "s"), 2: (4, "s", "s", TDR, ("t", 4), ("t", 6)), 3: (("t", 4),), 4: (2, "s", "b"), 5: (("t", 6),),
    6: (4, 2, 2, "s", "b", ("t", 8)), 7: (("t", 8),), 8: (2, 2, "s"), 9: (("t", 2), TDR), 10: (("c", 3, 2, 1, 26, 6, 27), "s", "b"),
    11: (2, ("c", 2, 4, 8, 23), "b"), 12: (HASCA, ("c", 3, 0, 0, 6, 10, 0), "b"), 13: (("c", 1, 4, 8), "b"), 14: (2, ("c", 2, 2, 6, 32), "b"),
    15: (2, 4, ("t", 2)), 16: (4, ("t", 4)), 17: ("b",), 18: (("t", 2), ("t", 20)), 19: (("t", 20),), 20: (2, "s", TDR), 21: (("t", 2), ("t", 23)),
    22: (("t", 23),), 23: (2, "s", "b"), 24: (2, ("t", 6), ("c", 1, 20, 23)), 25: (("t", 2), ("c", 1, 6, 10), ("c", 1, 6, 10)), 26: ("s",), 27: ("b",),
    28: (2, ("c", 1, 4, 6), "s", ("t", 26)), 29: (4, ("t", 4)), 30: (4, 4), 31: (4,), 32: (4, 2, 2, 2, 2, 4, "b", "s", "s"), 33: (4,), 34: (4, 4, 4),
    35: (2, 2, 2, 2, 4, "b", "s", "s", "b"), 36: (4, ("t", 35)), 37: (4, 4, 4, ("t", 35)), 38: (4, "s", "b"), 39: (4, 4, "s", "s", ("c", 2, 38, 35, 39)),
    40: (4, 4, "s", ("c", 2, 38, 35, 39)), 41: (("t", 2), ("t", 2)), 42: (2, 2, ("c", 1, 2, 6), "s"), 43: (("c", 1, 6, 10), "b"), 44: (("t", 42), TDR)}


class Net:
    """Một file .NET: đọc phần mô tả lớp / hàm / trường và mã IL."""

    def __init__(self, b):
        self.b = b
        if b[:2] != b"MZ":
            raise KhongPhaiNet("không phải file .exe / .dll")
        try:
            self._mo()
        except (struct.error, IndexError, KeyError):
            raise KhongPhaiNet("file .NET hỏng hoặc bị làm rối")

    def u2(self, o):
        return struct.unpack_from("<H", self.b, o)[0]

    def u4(self, o):
        return struct.unpack_from("<I", self.b, o)[0]

    def off(self, rva):
        for va, sz, raw in self.sec:
            if va <= rva < va + sz:
                return rva - va + raw
        raise KhongPhaiNet("địa chỉ ngoài file")

    def _mo(self):
        pe = self.u4(0x3C)
        if self.b[pe:pe + 4] != b"PE\0\0":
            raise KhongPhaiNet("không phải PE")
        self.moc = self.u4(pe + 8)
        nsec, optsz, opt = self.u2(pe + 6), self.u2(pe + 20), pe + 24
        dd = opt + (112 if self.u2(opt) == 0x20B else 96)
        self.sec = []
        for i in range(nsec):
            o = opt + optsz + 40 * i
            vs, va, rs, raw = struct.unpack_from("<IIII", self.b, o + 8)
            self.sec.append((va, max(vs, rs), raw))
        rva = self.u4(dd + 8 * 14)
        if not rva:
            raise KhongPhaiNet("không phải .NET")
        md = self.off(self.u4(self.off(rva) + 8))
        if self.u4(md) != 0x424A5342:
            raise KhongPhaiNet("không có metadata")
        o = md + 16 + self.u4(md + 12)
        n, o, st = self.u2(o + 2), o + 4, {}
        for _ in range(n):
            a, sz = self.u4(o), self.u4(o + 4)
            e = self.b.index(b"\0", o + 8)
            st[self.b[o + 8:e].decode("ascii", "replace")] = (md + a, sz)
            o = o + 8 + ((e - o - 8) // 4 + 1) * 4
        self.str0, self.us0, self.blob0 = st["#Strings"][0], st.get("#US", (0, 0)), st["#Blob"][0]
        self._bang((st.get("#~") or st["#-"])[0])

    def _bang(self, t):
        hs, valid = self.b[t + 6], struct.unpack_from("<Q", self.b, t + 8)[0]
        o, rows = t + 24, {}
        for i in range(64):
            if valid >> i & 1:
                rows[i] = self.u4(o)
                o += 4
        self.rows, self.tab = rows, {}

        def rong(c):
            if c in (2, 4):
                return c
            if c in ("s", "g", "b"):
                return 4 if hs & {"s": 1, "g": 2, "b": 4}[c] else 2
            if c[0] == "t":
                return 4 if rows.get(c[1], 0) >= 0x10000 else 2
            return 4 if max(rows.get(x, 0) for x in c[2:]) >= 1 << (16 - c[1]) else 2
        for i in sorted(rows):
            w = [rong(c) for c in BANG[i]]
            self.tab[i] = (o, sum(w), "<" + "".join("H" if x == 2 else "I" for x in w))
            o += sum(w) * rows[i]

    def dong(self, bang, i):
        o, w, f = self.tab[bang]
        if not 1 <= i <= self.rows[bang]:
            raise IndexError(i)
        return struct.unpack_from(f, self.b, o + w * (i - 1))

    def s(self, i):
        e = self.b.index(b"\0", self.str0 + i)
        return self.b[self.str0 + i:e].decode("utf-8", "replace")

    @staticmethod
    def _nen(b, o):
        x = b[o]
        if x < 0x80:
            return x, o + 1
        if x < 0xC0:
            return (x & 0x3F) << 8 | b[o + 1], o + 2
        return (x & 0x1F) << 24 | b[o + 1] << 16 | b[o + 2] << 8 | b[o + 3], o + 4

    def blob(self, i):
        n, o = self._nen(self.b, self.blob0 + i)
        return self.b[o:o + n]

    def chu(self, tok):
        n, o = self._nen(self.b, self.us0[0] + (tok & 0xFFFFFF))
        return self.b[o:o + (n & ~1)].decode("utf-16-le", "replace")

    # ---- tên lớp, kiểu
    def ten_lop(self, bang, i):
        if bang == 2:
            r = self.dong(2, i)
            return (self.s(r[2]) + "." if r[2] else "") + self.s(r[1])
        if bang == 1:
            r = self.dong(1, i)
            return (self.s(r[2]) + "." if r[2] else "") + self.s(r[1])
        if bang == 27:
            return self.kieu(self.blob(self.dong(27, i)[0]), 0)
        return ""

    def tdr(self, v):
        return self.ten_lop((2, 1, 27, 0)[v & 3], v >> 2) if v >> 2 else ""

    def kieu(self, sg, o):
        """Tên kiểu từ chữ ký (đủ cho trường: lớp, mảng, generic → tên lớp gốc)."""
        while o < len(sg):
            t = sg[o]
            if t in (0x11, 0x12):
                return self.tdr(self._nen(sg, o + 1)[0])
            if t in (0x15, 0x1D, 0x0F, 0x10, 0x45):
                o += 1
                continue
            if t in (0x1F, 0x20):
                o = self._nen(sg, o + 1)[1]
                continue
            return {0x0E: "String", 0x02: "Boolean", 0x08: "Int32", 0x1C: "Object"}.get(t, "")
        return ""

    # ---- hàm được gọi: (tên, lớp, số tham số, có this, có trả về)
    def goi(self, tok):
        c = self._goi.get(tok)
        if c is None:
            b, i = tok >> 24, tok & 0xFFFFFF
            if b == 43:
                v = self.dong(43, i)[0]
                b, i = (6, 10)[v & 1], v >> 1
            if b == 6:
                r = self.dong(6, i)
                n, lop, sg = self.s(r[3]), "", self.blob(r[4])
            else:
                r = self.dong(10, i)
                v = r[0]
                lop = self.ten_lop((2, 1, 26, 6, 27)[v & 7], v >> 3) if v & 7 in (0, 1, 4) else ""
                n, sg = self.s(r[1]), self.blob(r[2])
            o = 1
            if sg[0] & 0x10:
                o = self._nen(sg, o)[1]
            k, o = self._nen(sg, o)
            c = self._goi[tok] = (n, lop, k, bool(sg[0] & 0x20), sg[o] != 0x01)
        return c

    def truong(self, tok):
        c = self._truong.get(tok)
        if c is None:
            b, i = tok >> 24, tok & 0xFFFFFF
            if b == 4:
                r = self.dong(4, i)
                c = (self.s(r[1]), self.kieu(self.blob(r[2]), 1))
            else:
                r = self.dong(10, i)
                c = (self.s(r[1]), self.kieu(self.blob(r[2]), 1))
            self._truong[tok] = c
        return c

    _goi = _truong = None

    def lop(self):
        """[(tên đầy đủ, lớp cha, [(tên hàm, rva)…])]"""
        self._goi, self._truong = {}, {}
        n, nm = self.rows.get(2, 0), self.rows.get(6, 0)
        ds = [self.dong(2, i) for i in range(1, n + 1)]
        self.trong = {self.dong(41, i)[0] for i in range(1, self.rows.get(41, 0) + 1)}      # số thứ tự các lớp nằm trong lớp khác
        self.stt = 0
        for i, r in enumerate(ds):
            self.stt = i + 1
            het = ds[i + 1][5] if i + 1 < n else nm + 1
            hs = []
            for k in range(r[5], het):
                m = self.dong(6, k)
                if m[0]:
                    hs.append((self.s(m[3]), m[0]))
            yield (self.s(r[2]) + "." if r[2] else "") + self.s(r[1]), self.tdr(r[3]), hs

    def il(self, rva):
        o = self.off(rva)
        x = self.b[o]
        if x & 3 == 2:
            return o + 1, o + 1 + (x >> 2)
        h = (self.u2(o) >> 12) * 4
        return o + h, o + h + self.u4(o + 4)


# ------------------------------------------------------------------ đi theo mã IL
# độ dài phần đi kèm của từng lệnh 1 byte (không có trong bảng = 0)
KEM = {0x0E: 1, 0x0F: 1, 0x10: 1, 0x11: 1, 0x12: 1, 0x13: 1, 0x1F: 1, 0x20: 4, 0x21: 8, 0x22: 4, 0x23: 8, 0x27: 4, 0x28: 4, 0x29: 4, 0x6F: 4, 0x70: 4, 0x71: 4,
       0x72: 4, 0x73: 4, 0x74: 4, 0x75: 4, 0x79: 4, 0x7B: 4, 0x7C: 4, 0x7D: 4, 0x7E: 4, 0x7F: 4, 0x80: 4, 0x81: 4, 0x8C: 4, 0x8D: 4, 0x8F: 4,
       0xA3: 4, 0xA4: 4, 0xA5: 4, 0xC2: 4, 0xC6: 4, 0xD0: 4, 0xDD: 4, 0xDE: 1}
KEM.update({x: 1 for x in range(0x2B, 0x38)})
KEM.update({x: 4 for x in range(0x38, 0x45)})
KEM2 = {0x06: 4, 0x07: 4, 0x09: 2, 0x0A: 2, 0x0B: 2, 0x0C: 2, 0x0D: 2, 0x0E: 2, 0x12: 1, 0x15: 4, 0x16: 4, 0x1C: 4, 0x19: 1}


def lenh(b, o, e):
    """Lần lượt (mã lệnh, giá trị số đi kèm hoặc None)."""
    while o < e:
        c = b[o]
        o += 1
        if c == 0xFE:
            c = b[o]
            o += 1
            n = KEM2.get(c, 0)
            yield 0xFE00 | c, int.from_bytes(b[o:o + n], "little") if n else None
            o += n
        elif c == 0x45:
            o += 4 + 4 * struct.unpack_from("<I", b, o)[0]
            yield c, None
        else:
            n = KEM.get(c, 0)
            yield c, int.from_bytes(b[o:o + n], "little") if n else None
            o += n


def di_theo(net, rva):
    """Chạy "khô" một hàm khởi tạo form → [(điều khiển, thuộc tính, giá trị)]. this = '' ; điều khiển = tên trường."""
    b, (o, e) = net.b, net.il(rva)
    ngan, bien, ra = [], {}, []
    pop = lambda: ngan.pop() if ngan else None                    # noqa: E731
    for c, v in lenh(b, o, e):
        if c == 0x02:
            ngan.append(("f", "", ""))
        elif c in (0x03, 0x04, 0x05, 0x0E, 0x14, 0x7E, 0x7F, 0xFE09, 0xD0):
            ngan.append(None)
        elif c == 0x72:
            ngan.append(net.chu(v))
        elif 0x15 <= c <= 0x1E:
            ngan.append(c - 0x16)
        elif c in (0x1F, 0x20):
            k = 1 << (8 if c == 0x1F else 32)
            ngan.append(v - k if v >= k // 2 else v)
        elif c in (0x21, 0x22, 0x23):
            ngan.append(None)
        elif 0x06 <= c <= 0x09 or c == 0x11:
            ngan.append(bien.get(c - 0x06 if c < 0x0A else v))
        elif 0x0A <= c <= 0x0D or c == 0x13:
            bien[c - 0x0A if c < 0x0E else v] = pop()
        elif c == 0x25:
            ngan.append(ngan[-1] if ngan else None)
        elif c == 0x26:
            pop()
        elif c in (0x7B, 0x7C):
            goc = pop()
            t, k = net.truong(v)
            ngan.append(("f", t, k) if goc == ("f", "", "") else None)
        elif c == 0x7D:
            pop(), pop()
        elif c == 0x80:
            pop()
        elif c in (0x28, 0x6F, 0x73):
            ten, lop, n, co_this, tra = net.goi(v)
            ts = [pop() for _ in range(n)][::-1]
            if c == 0x73:
                ngan.append(("m", lop.rsplit(".", 1)[-1], ts))
                continue
            goc = pop() if co_this else None
            if goc and goc[0] == "f" and ts:
                if ten.startswith("set_") and n == 1:
                    ra.append((goc, ten[4:], ts[0]))
                elif n:
                    ra.append((goc, "()" + ten, ts))
            elif goc and goc[0] == "p" and ts:
                ra.append((goc[1], goc[2] + "." + (ten[4:] if ten.startswith("set_") else "()" + ten), ts[0] if n == 1 else ts))
            if tra:
                ngan.append(("p", goc, ten[4:]) if goc and goc[0] == "f" and ten.startswith("get_") else None)
        elif c == 0x8D:
            pop()
            ngan.append([])
        elif c == 0xA2:
            x, _, m = pop(), pop(), pop()
            if isinstance(m, list):
                m.append(x)
        elif c in (0x74, 0x75, 0x8C, 0xA5, 0x79, 0x67, 0x68, 0x69, 0x6A, 0x6B, 0x6C, 0x6D, 0x6E, 0x00):
            pass
        elif c in (0x58, 0x59, 0x5A, 0x5B, 0x5F, 0x60, 0x61, 0xFE01, 0xFE02, 0xFE04):
            pop(), pop()
            ngan.append(None)
        elif c in (0x2A, 0x2B, 0x38):
            ngan.clear()
        elif 0x2C <= c <= 0x44:                                    # nhánh: không theo, bỏ ngăn xếp
            ngan.clear()
    return ra


def chuoi_trong(net, rva):
    b, (o, e) = net.b, net.il(rva)
    return [net.chu(v) for c, v in lenh(b, o, e) if c == 0x72]


# ------------------------------------------------------------------ gom thành màn hình
# Tên lớp thật của Edusoft (đếm trong các file thiết kế form): AQButton, AQLockUpEdit, AQComboLockUp, UC_ComboxChonTuDien, RangeDateControl, UHocKy…
LOAI = ((r"^UHocKy|TextNHHK", "học kỳ"), (r"RangeDateControl|DateTimeNam|NgaySinhBox|TextDateTime", "ngày"),
        (r"LookUp|LockUp|ComboBox|ComboxChon|CheckListBox|CheckedListBox|UC_ChonDotThi|UCT_ChonNam|_ChonNguon|Chooser", "chọn"), (r"DateEdit|DateTimePicker|TimeEdit", "ngày"),
        (r"CheckEdit|CheckBox|ToggleSwitch", "tick"), (r"RadioGroup|RadioButton", "chọn 1"), (r"SpinEdit|CalcEdit|NumericUpDown", "số"), (r"MemoEdit|RichEdit|RichText", "nhiều dòng"),
        (r"ButtonEdit|^USinhVien|UCChonFile", "nút …"), (r"TextEdit|TextBox", "chữ"))
RE_NUT = re.compile(r"(SimpleButton|DropDownButton|BarButtonItem|BarLargeButtonItem|BarCheckItem|BarSubItem|NavBarItem|ToolStrip(MenuItem|Button|DropDownButton|SplitButton)|"
                    r"CheckButton|LinkLabel|HyperLinkEdit|HyperlinkLabelControl)$|^(AQ|UCT?_?)?Button(Skin)?$", re.I)
RE_COT = re.compile(r"(GridColumn|BandedGridColumn|TreeListColumn|LookUpColumnInfo|GridBand|DataGridView\w*Column)$")
RE_LUOI = re.compile(r"(GridView|TreeList|DataGridView|AQGridView|AQGridControl|PivotGridControl|SourceViewBase|AQViewer)$")
RE_NHAN = re.compile(r"(?<![Ll]ink)(LabelControl|Label)$")
RE_PHU = re.compile(r"^RepositoryItem|Controller$|BarControl$")        # phần tử phụ trong lưới / thanh công cụ, không phải ô riêng
RE_TAM = re.compile(r"^(aq|simple|link|check|radio|labelc)?(button|label|ontrol|checkbox|radiobutton)\d*$", re.I)                      # chữ mặc định lúc thiết kế, không hiện cho người dùng
RE_BO = re.compile(r"^(labelControl|label|panel|layoutControl|separator|splitter)\d*$", re.I)


def _sach(x):
    x = re.sub(r"&(?!&)", "", str(x or "")).replace("&&", "&")
    return re.sub(r"\s+", " ", re.sub(r"<[^<>]{1,40}>", "", x)).strip(" :*\u00a0")[:160]


def gom(ds):
    """[((_, điều khiển, loại), thuộc tính, giá trị)] → (tiêu đề, ô, nút, cột, lưới). Nhãn ghép theo VỊ TRÍ (dòng / cột của bảng, toạ độ), không theo thứ tự khai báo.
    Dùng chung cho file cài (di_theo) và file thiết kế form trong source (tools/nhan_theo_vi_tri.py)."""
    ct, td, cha_cua, o_bang = {}, "", {}, {}
    for (_, tr, kieu), p, v in ds:
        if not tr:
            if p in ("Text", "Caption") and isinstance(v, str):
                td = _sach(v) or td
            continue
        d = ct.setdefault(tr, {"k": kieu.rsplit(".", 1)[-1]})
        if p in ("Name", "Text", "Caption", "FieldName", "ToolTip", "HeaderText", "DataPropertyName", "CustomizationFormText", "Properties.NullText", "Properties.Caption", "LableNgay1Text", "TieuDe") and isinstance(v, str):
            d[p] = v
        elif p in ("Location", "Size") and isinstance(v, tuple) and v[0] == "m" and len(v[2]) == 2 and all(isinstance(x, int) for x in v[2]):
            d[p] = v[2]
        elif p == "Control" and isinstance(v, tuple) and v[0] == "f":
            ct.setdefault(v[1], {"k": v[2].rsplit(".", 1)[-1]})["it"] = tr
        elif p == "Controls.()Add":                              # TableLayoutPanel: Add(ô, cột, dòng)
            o_, v = (v[1:3], v[0]) if isinstance(v, list) and v else (None, v)
            if isinstance(v, tuple) and v[0] == "f":
                cha_cua[v[1]] = tr
                if o_ and len(o_) == 2 and all(isinstance(x, int) for x in o_):
                    o_bang[v[1]] = tuple(o_)
    nhan = [(cha_cua.get(t), d["Location"], _sach(d.get("Text"))) for t, d in ct.items() if RE_NHAN.search(d["k"]) and d.get("Location") and _sach(d.get("Text")) and not RE_TAM.match(_sach(d.get("Text")))]

    nhan_bang = {(cha_cua.get(t), o_bang[t]): _sach(ct[t].get("Text")) for t in o_bang if t in ct and RE_NHAN.search(ct[t]["k"])}

    la_o = lambda t: not RE_PHU.search(ct[t]["k"]) and not RE_NUT.search(ct[t]["k"]) and any(re.search(rx, ct[t]["k"], re.I) for rx, _ in LOAI)   # noqa: E731
    vt_o = [(cha_cua.get(t), d["Location"]) for t, d in ct.items() if d.get("Location") and la_o(t)]

    def nhan_cua(t, d):
        it = ct.get(d.get("it") or "", {})
        for x in (it.get("Text"), it.get("CustomizationFormText"), d.get("Properties.Caption"), d.get("LableNgay1Text"), d.get("TieuDe"), d.get("Text") if re.search("Check|Radio|Toggle", d["k"]) else ""):
            if _sach(x) and not RE_BO.match(_sach(x)):
                return _sach(x)
        if t in o_bang:                                            # bảng TableLayoutPanel: nhãn ở ô ngay bên trái, cùng dòng
            c, r = o_bang[t]
            x = nhan_bang.get((cha_cua.get(t), (c - 1, r)))
            if x and not RE_BO.match(x) and not RE_TAM.match(x):
                return x
        if d.get("Location"):                                      # nhãn đứng ngay bên trái, cùng hàng; không có thì ngay phía trên
            x0, y0 = d["Location"]
            c = [(x0 - x, s) for ch, (x, y), s in nhan if ch == cha_cua.get(t) and abs(y - y0) <= 9 and 0 < x0 - x < 320]
            if c and any(ch == cha_cua.get(t) and abs(y - y0) <= 9 and x0 - min(c)[0] < x < x0 for ch, (x, y) in vt_o):
                return ""                                          # giữa nhãn và ô này còn ô khác: nhãn là của ô kia (vd Mã SV [mã] [tên])
            c = c or [(400 + y0 - y, s) for ch, (x, y), s in nhan if ch == cha_cua.get(t) and abs(x - x0) <= 12 and 8 < y0 - y <= 26]
            if c:
                return min(c)[1]
        return ""
    o, nut, cot, luoi = [], [], [], []
    for t, d in ct.items():
        ten_id = d.get("Name") or t
        if RE_PHU.search(d["k"]):
            continue
        if RE_NUT.search(d["k"]):
            lb = _sach(d.get("Text") or d.get("Caption") or d.get("ToolTip"))
            if lb and not RE_TAM.match(lb):
                nut.append([ten_id, lb])
        elif RE_COT.search(d["k"]):
            lb = _sach(d.get("Caption") or d.get("HeaderText"))
            if lb:
                cot.append([lb, d.get("FieldName") or d.get("DataPropertyName") or ten_id])
        elif RE_LUOI.search(d["k"]):
            luoi.append(ten_id)
        else:
            for rx, l in LOAI:
                if re.search(rx, d["k"], re.I):
                    o.append([ten_id, l, nhan_cua(t, d)])
                    break
    return td, o, nut, cot, luoi


def man_hinh(net, ten, cha, hams):
    init = [r for n, r in hams if n == "InitializeComponent"]
    if not init:
        return None
    td, o, nut, cot, luoi = gom(x for r in init for x in di_theo(net, r))
    tb, thay = [], set()
    for n, r in hams:
        if n == "InitializeComponent":
            continue
        try:
            for x in chuoi_trong(net, r):
                x = re.sub(r"\s+", " ", x).strip()
                if 14 <= len(x) <= 240 and " " in x and VN.search(x) and not BO_CHU.search(x) and x not in thay:
                    thay.add(x)
                    tb.append(x)
        except (IndexError, struct.error, KhongPhaiNet):
            pass
    f = {"cha": cha.rsplit(".", 1)[-1], "o": o, "nut": nut, "cot": cot, "luoi": luoi, "tb": tb[:40]}
    if td:
        f["td"] = td
    return f if o or nut or cot or luoi or tb else None


def phien_ban(b):
    out = {}
    for k in ("FileVersion", "ProductVersion", "Comments"):
        i = b.rfind(k.encode("utf-16-le") + b"\0\0")
        if i > 0:
            s = b[i + len(k) * 2 + 2:i + 400].decode("utf-16-le", "replace").lstrip("\0").split("\0", 1)[0]
            if re.match(r"^[\w. +\-/:()]{1,60}$", s):
                out[k] = s
    return out.get("FileVersion") or out.get("ProductVersion") or ""


def doc_file(p):
    """Một file .exe / .dll → {ten, ban, moc, lop, loi?, forms{}}"""
    b = Path(p).read_bytes()
    net = Net(b)
    forms, n = {}, 0
    for ten, cha, hams in net.lop():
        n += 1
        try:
            f = man_hinh(net, ten, cha, hams)
        except (IndexError, struct.error, KeyError, ValueError, KhongPhaiNet):   # hàm bị làm rối: bỏ lớp đó, đọc tiếp
            f = None
        if f:
            forms[ten] = f
    a = net.dong(32, 1) if net.rows.get(32) else None
    asm = "%d.%d.%d.%d" % a[1:5] if a else ""
    moc = ""
    if 946684800 < net.moc < time.time() + 86400:
        moc = datetime.datetime.fromtimestamp(net.moc).strftime("%Y-%m-%d %H:%M")
    return {"ten": Path(p).name, "ban": phien_ban(b) or asm, "asm": asm, "build": moc, "lop": n, "forms": forms}


def ds_file(exe):
    """File của AQ cạnh Edusoft.NET.exe (bỏ thư viện ngoài)."""
    exe = Path(exe)
    if exe.suffix.lower() not in (".exe", ".dll") or not exe.is_file():
        raise ValueError("Không thấy file: %s" % exe)
    fs = [p for p in sorted(exe.parent.iterdir()) if p.is_file() and p.suffix.lower() in (".dll", ".exe") and not BO_FILE.match(p.name)]
    return [exe] + [p for p in fs if p.name.lower() != exe.name.lower()]


def doc_thu_muc(exe, cu=None, bao=None):
    """Đọc cả bản cài. cu = kết quả lần trước (file không đổi thì dùng lại); bao(i, n, tên) báo tiến độ."""
    fs, files, forms, loi = ds_file(exe), [], {}, []
    cu_f = {x["ten"]: x for x in (cu or {}).get("files", [])}
    for i, p in enumerate(fs):
        if bao:
            bao(i, len(fs), p.name)
        st = p.stat()
        key = "%s-%d-%d" % (BAN_DOC, st.st_size, int(st.st_mtime))
        c = cu_f.get(p.name)
        if c and c.get("key") == key:
            files.append(c)
            forms.update({k: v for k, v in cu["forms"].items() if v.get("f") == p.name})
            continue
        if st.st_size > 120 * 1024 * 1024:
            continue
        try:
            d = doc_file(p)
        except KhongPhaiNet:
            continue
        except (OSError, MemoryError) as e:
            loi.append("%s: %s" % (p.name, type(e).__name__))
            continue
        for k, v in d["forms"].items():
            v["f"] = p.name
            forms[k] = v
        files.append({"ten": p.name, "ban": d["ban"], "build": d["build"], "lop": d["lop"], "form": len(d["forms"]), "key": key})
    return {"exe": str(exe), "luc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "ban": files[0]["ban"] if files else "",
            "files": files, "forms": forms, "loi": loi}


def so_sanh(kq, cat):
    """So bản đang cài với danh mục đọc từ source TFS: màn hình / ô / nút chỉ có ở một bên."""
    A, B = kq.get("forms") or {}, (cat or {}).get("forms") or {}
    khac, theo_ten = [], {}
    for k, v in A.items():
        theo_ten.setdefault(k.rsplit(".", 1)[-1], []).append(v)
    for k in sorted(set(A) & set(B)):
        a, b = A[k], B[k]
        trong_con = {x[0] for c in b.get("con") or [] for v in theo_ten.get(c, []) for x in v.get("o", []) + v.get("nut", [])}   # danh mục đã gộp ô của khung con
        them, bot = [], []
        for nhom in ("o", "nut"):
            ia, ib = {x[0] for x in a.get(nhom, [])}, {x[0] for x in b.get(nhom, [])}
            nh = {x[0]: x[-1] for x in a.get(nhom, []) + b.get(nhom, [])}
            them += [[x, nh[x], nhom] for x in sorted(ia - ib)]
            bot += [[x, nh[x], nhom] for x in sorted(ib - ia - trong_con)]
        if them or bot:
            khac.append({"lop": k, "them": them, "bot": bot})
    return {"chung": len(set(A) & set(B)), "chi_ban_cai": sorted(set(A) - set(B)), "chi_source": sorted(set(B) - set(A)), "khac": khac}


def main():
    ap = argparse.ArgumentParser(description="Đọc ngược bản Edusoft đang cài (chỉ đọc)")
    ap.add_argument("exe")
    ap.add_argument("--tim", default="")
    ap.add_argument("--json")
    a = ap.parse_args()
    t = time.time()
    r = doc_thu_muc(a.exe, bao=lambda i, n, x: print("\r%d/%d %-50s" % (i + 1, n, x[:50]), end="", file=sys.stderr))
    print("\nBản %s · %d file .NET của AQ · %d màn hình · %.1f giây" % (r["ban"] or "?", len(r["files"]), len(r["forms"]), time.time() - t))
    if a.json:
        Path(a.json).write_text(json.dumps(r, ensure_ascii=False), "utf-8")
    q = a.tim.lower()
    for k, f in sorted(r["forms"].items()):
        if q and q in json.dumps([k, f], ensure_ascii=False).lower():
            print("\n%s  “%s”  (%s)" % (k, f.get("td", ""), f["f"]))
            print("  ô:  ", ", ".join("%s #%s" % (x[2] or "?", x[0]) for x in f["o"][:20]))
            print("  nút: ", ", ".join("%s #%s" % (x[1], x[0]) for x in f["nut"][:20]))
            print("  cột: ", ", ".join(x[0] for x in f["cot"][:20]))
            for x in f["tb"][:6]:
                print("  báo: ", x)
    return 0


if __name__ == "__main__":
    sys.exit(main())
