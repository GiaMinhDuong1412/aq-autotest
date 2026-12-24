#!/usr/bin/env python3
"""Nối menu Edusoft → mã view (lưới, cột, ô nhập dựng từ CSDL) và ô / nút của khung con, đọc từ source.

  python tools/lien_ket_view.py <thư mục source | source.zip> [--trich trich-tat-ca.zip] [--json web/edusoft-catalog.json]

Vì sao cần: phần lớn form Edusoft không vẽ ô trong code mà gọi khung chung  sourceViewBase1.CallSourceView(ViewList.ZDmFormDG);
tên ô / cột nằm ở view ZDmFormDG trong CSDL (đã có trong khóa "views" của danh mục). Ở đây tìm lệnh gọi đó để biết menu nào dùng view nào.
Chỉ ghi MÃ VIEW và TÊN CONTROL vào danh mục, không chép source. Chạy sau lap_danh_muc.py và gan_form_tay.py.

Menu được nối thêm có khóa "lk":
  "goi"  = lớp màn hình (hoặc lớp cha) gọi thẳng view;   "con" = khung con nằm trong màn hình gọi;
  "p1"   = tham số menu là số ID của view;               "nhac" = lớp chỉ nhắc tới view (kém chắc hơn)
"""
import argparse
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gan_form_tay as gf                                      # noqa: E402
from trich_source import Nguon                                 # noqa: E402

RE_NS = re.compile(r"^\s*namespace\s+([\w\.]+)", re.M)
RE_CLASS = re.compile(r"\bclass\s+(\w+)(?:\s*:\s*([\w\.]+))?")
RE_ID = re.compile(r"\b(\w+)\s*\{\s*get\s*\{\s*return\s*(-?\d+)L?\s*;")
RE_GOI = re.compile(r"\.(?:CallSourceView|LoadSourceView|LoadSourceViewExt|AQLoadView)\s*\(([^;]{0,240})")
RE_HANG = re.compile(r"\bViewList\.(\w+)")
RE_GAN = re.compile(r"\b(\w+)\s*=\s*(?:\(\w+\)\s*)?(?:[\w\.]+\.)?ViewList\.(\w+)")
RE_CON = re.compile(r"this\.(\w+)\s*=\s*new\s+([\w\.]+)\s*\(\s*\)")
RE_CON_CS = re.compile(r"\b([A-Z]\w+)\s+\w+\s*=\s*new\s+(?:[\w\.]+\.)?\1\s*\(\s*\)")   # khung con khai trong .cs: UC_X a = new UC_X();
RE_CHU_THICH = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
CHUNG = {"SourceViewBase", "AQViewCommonCtr", "AQViewCommon", "UserControl", "XtraUserControl", "Form", "XtraForm", "AQForm", "Control",
         "UHocKy", "AQViewCommonForm"}                            # khung dùng chung – không đi vào trong


def doc_lop(ng):
    """{tên đầy đủ: {base, src, con}} – gộp các phần partial."""
    lop = {}
    for p in ng.ds:
        if not p.lower().endswith(".cs") or "_gencode/" in p.lower():
            continue
        s = ng.doc(p) or ""
        m = RE_CLASS.search(s)
        if not m:
            continue
        n = RE_NS.search(s)
        k = (n.group(1) + "." if n else "") + m.group(1)
        r = lop.setdefault(k, {"base": "", "src": "", "con": []})
        if m.group(2):
            r["base"] = m.group(2).split(".")[-1]
        r["src"] += "\n" + RE_CHU_THICH.sub("", s)
        if p.lower().endswith(".designer.cs"):
            r["con"] += [t.split(".")[-1] for _, t in RE_CON.findall(s)]
        else:
            r["con"] += RE_CON_CS.findall(r["src"])
    return lop


def view_cua(r, views):
    """(gọi thẳng, chỉ nhắc) – danh sách mã view theo thứ tự trong code."""
    gan = dict(RE_GAN.findall(r["src"]))
    goi, nhac = [], []

    def them(ds, x):
        v = views.get((x or "").lower())
        if v and v not in ds:
            ds.append(v)
    for m in RE_GOI.finditer(r["src"]):
        a = m.group(1)
        for x in RE_HANG.findall(a):
            them(goi, x)
        for x in re.findall(r"\b\w+\b", a):
            if x in gan:
                them(goi, gan[x])
    for x in RE_HANG.findall(r["src"]):
        them(nhac, x)
    return goi, nhac


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("nguon")
    ap.add_argument("--trich", help="trich-tat-ca.zip – để lấy ô / nút của khung con")
    ap.add_argument("--json", default="web/edusoft-catalog.json")
    ap.add_argument("--kiem", action="store_true", help="chỉ so với các menu đã nối sẵn, không ghi")
    a = ap.parse_args()
    ng = Nguon(a.nguon)
    cat = json.load(open(a.json, encoding="utf-8"))
    views = {k.lower(): k for k in cat["views"]}
    so = {}
    for p in ng.ds:
        if p.lower().endswith("_gencode/viewlist.cs"):
            so.update({i: n for n, i in RE_ID.findall(ng.doc(p) or "")})
    lop = doc_lop(ng)
    theo_ten = collections.defaultdict(list)
    for k in lop:
        theo_ten[k.split(".")[-1]].append(k)

    def tim(ten, gan=""):
        if ten in lop:
            return ten
        ds = theo_ten.get(ten.split(".")[-1], [])
        if len(ds) <= 1:
            return ds[0] if ds else None
        seg = set((gan or ten).split(".")[:-1])
        return max(ds, key=lambda k: len(seg & set(k.split("."))))

    def la_khung(k, sau=0):
        """Lớp là khung giao diện (UserControl…), không phải lớp nghiệp vụ / hộp thoại Frm…"""
        b = lop[k]["base"]
        if b.startswith(("AQViewCommon", "UserControl", "XtraUserControl")):
            return True
        kb = tim(b, k) if b and sau < 4 else None
        return bool(kb and kb != k and la_khung(kb, sau + 1))

    nho = {}

    def gom(k, sau=0):
        """{goi, con, nhac, khung}: đi theo lớp cha và khung con (tối đa 2 tầng)."""
        if k in nho:
            return nho[k]
        nho[k] = out = {"goi": [], "con": [], "nhac": [], "khung": []}
        r = lop[k]
        out["goi"], out["nhac"] = view_cua(r, views)
        if r["base"] and r["base"] not in CHUNG:
            b = tim(r["base"], k)
            if b and b != k:
                x = gom(b, sau)
                out["goi"] += [v for v in x["goi"] if v not in out["goi"]]
                out["khung"] += [b] + x["khung"]
        if sau < 2:
            for c in dict.fromkeys(r["con"]):
                if c in CHUNG:
                    continue
                kc = tim(c, k)
                if not kc or kc == k or not la_khung(kc):
                    continue
                x = gom(kc, sau + 1)
                out["con"] += [v for v in x["goi"] + x["con"] if v not in out["con"]]
                out["khung"] += [kc] + x["khung"]
        out["khung"] = list(dict.fromkeys(out["khung"]))
        return out

    trich = collections.defaultdict(list)
    if a.trich:
        for t in gf.doc_trich(a.trich).values():
            for f in gf.tach_form(t):
                trich[f["lop"]].append(f)
    khung = collections.defaultdict(set)                       # lớp cha / khung con → menu dùng nó (code_case.py: sửa lớp này thì test menu nào)
    dem, dung, tong = collections.Counter(), 0, 0
    for m in cat["menus"]:
        if m.pop("lk", None):
            m["views"] = []
        k = tim(m.get("lop") or "")
        g = gom(k) if k else None
        for x in (g["khung"] if g else ()):
            khung[x.split(".")[-1]].add(m["ma"])
        if k and k.split(".")[-1] != (m.get("lop") or "").split(".")[-1]:
            khung[k.split(".")[-1]].add(m["ma"])
        if m.get("views"):                                     # đã nối sẵn → dùng để đo độ đúng
            if g and g["goi"]:
                tong += 1
                dung += bool(set(g["goi"] + g["con"]) & set(m["views"]))
                m["views"] = list(dict.fromkeys(g["goi"] + m["views"]))[:8]      # code gọi thẳng = chắc nhất, đứng trước
        else:
            v = so.get(str(m.get("p1") or "").strip())
            v = views.get((v or "").lower())
            if v:
                m["views"], m["lk"] = [v], "p1"
            elif g:
                for loai in ("goi", "con", "nhac"):
                    if g[loai]:
                        m["views"], m["lk"] = g[loai][:6], loai
                        break
            dem[m.get("lk") or "khong-noi-duoc"] += 1
        if g and trich:
            f = cat["forms"].get(m["lop"])
            if f is None or not f.get("con"):
                f = f or {"o": [], "nut": [], "luoi": []}
                co = {x[0] for x in f["o"]} | {x[0] for x in f["nut"]}
                con = []
                for kc in g["khung"]:
                    uv = trich.get(kc.split(".")[-1])
                    d = gf.gon(gf.chon(kc, uv)) if uv else None
                    if not d:
                        continue
                    n0 = len(co)
                    for loai in ("o", "nut"):
                        for x in d[loai]:
                            if x[0] not in co:
                                co.add(x[0])
                                f[loai].append(x)
                    if len(co) > n0:
                        con.append(kc.split(".")[-1])
                if con:
                    f["con"] = con
                    cat["forms"][m["lop"]] = f
                    m["fm"] = m["lop"]
    cat["khung"] = {k: sorted(v) for k, v in sorted(khung.items()) if len(v) <= 40}
    n = len(cat["menus"])
    co = sum(bool(m.get("views") or m.get("fm")) for m in cat["menus"])
    print("Đối chiếu menu đã nối sẵn: khớp %d/%d" % (dung, tong))
    print("Nối thêm:", dict(dem))
    print("Menu có lưới / ô: %d/%d (%d%%)" % (co, n, 100 * co // n))
    if not a.kiem:
        with open(a.json, "w", encoding="utf-8") as w:
            json.dump(cat, w, ensure_ascii=False, separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
