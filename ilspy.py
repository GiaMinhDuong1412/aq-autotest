# -*- coding: utf-8 -*-
"""ILSpy: dịch từng lớp trong Edusoft.NET.exe / .dll đang cài ra C# để đọc (trang Bản đang cài, MCP `doc_ma_nguon`).

Dùng ilspycmd (giấy phép MIT, nhóm ICSharpCode) – một file .exe không cần cài .NET, tải từ nuget.org đúng bản đã ghim và so sha256 trước khi dùng.
CHỈ ĐỌC file người dùng khai báo; không chạy, không sửa Edusoft. Bỏ *.config, che dòng giống mật khẩu / chuỗi kết nối.
Mã dịch ra nằm trong bộ nhớ, không ghi ra đĩa, không đưa vào repo.
Dòng lệnh: python ilspy.py <Edusoft.NET.exe> <tên lớp>"""
import hashlib
import os
import re
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

import doc_nguoc
from code_case import BO_DONG

BAN = "11.3.0.10298"
GOI = {"nt": ("win-x64", "ilspycmd.exe", "c4ba6a51bbf3cea9d5411622b845a5506267e91e8da6ec2620ee3f60fbacb8c9"),
       "posix": ("linux-x64", "ilspycmd", "3b903b2d54eca2a1efa5299a4020acde4908edafd8a3162beb90e822f135fc03")}
URL = "https://api.nuget.org/v3-flatcontainer/ilspycmd.%s/%s/ilspycmd.%s.%s.nupkg"
NHO, LOP = {}, {}                                                      # mã đã dịch (tối đa 60 lớp) · danh sách lớp theo file


class LoiIlspy(Exception):
    pass


def file_chay(goc):
    rid, ten, _ = GOI[os.name]
    return Path(goc) / "ilspy" / BAN / ten


def tai(goc, bao=None):
    """Tải ilspycmd đã ghim về <goc>/ilspy/<bản>/, kiểm sha256 rồi mới giải nén đúng một file chạy."""
    dich = file_chay(goc)
    if dich.is_file():
        return dich
    rid, ten, sha = GOI[os.name]
    h, b = hashlib.sha256(), bytearray()
    try:
        with urllib.request.urlopen(URL % (rid, BAN, rid, BAN), timeout=60) as r:
            tong = int(r.headers.get("Content-Length") or 0)
            while True:
                x = r.read(1 << 18)
                if not x:
                    break
                h.update(x)
                b += x
                if len(b) > 60 << 20:
                    raise LoiIlspy("File ILSpy lớn bất thường, đã dừng tải.")
                if bao:
                    bao(len(b), tong)
    except OSError as e:
        raise LoiIlspy("Không tải được ILSpy từ api.nuget.org: %s" % e)
    if h.hexdigest() != sha:
        raise LoiIlspy("File ILSpy tải về không khớp mã kiểm (sha256), đã bỏ. Thử lại sau.")
    dich.parent.mkdir(parents=True, exist_ok=True)
    tam = dich.with_suffix(".tai")
    import io
    with zipfile.ZipFile(io.BytesIO(bytes(b))) as z:
        tam.write_bytes(z.read("tools/any/%s/%s" % (rid, ten)))
    tam.chmod(0o755)
    os.replace(tam, dich)
    return dich


def _khoa(p):
    st = p.stat()
    return "%s|%d|%d" % (p, st.st_size, int(st.st_mtime))


def ds_lop(exe):
    """[(tên lớp, tên file, lớp cha)] của mọi file AQ cạnh Edusoft.NET.exe – đọc metadata, không cần ILSpy."""
    ra = []
    for p in doc_nguoc.ds_file(exe):
        k = _khoa(p)
        if k not in LOP:
            try:
                net = doc_nguoc.Net(p.read_bytes())
                LOP[k] = [(t, c or "") for t, c, _ in net.lop() if t and net.stt not in net.trong and not re.search(r"[<>]|^\W|PrivateImplementation", t)]
            except (doc_nguoc.KhongPhaiNet, OSError, MemoryError, IndexError):
                LOP[k] = []
        ra += [(t, p.name, c) for t, c in LOP[k]]
    return ra


def tim(exe, q, gioi_han=200):
    tu = [w for w in str(q or "").lower().split() if w]
    ds = [x for x in ds_lop(exe) if all(w in (x[0] + " " + x[1] + " " + x[2]).lower() for w in tu)]
    ds.sort(key=lambda x: (not x[0].rsplit(".", 1)[-1].lower().startswith(tu[0] if tu else ""), len(x[0]), x[0]))
    return {"tong": len(ds), "ds": [list(x) for x in ds[:gioi_han]]}


def che(ma):
    """Che dòng giống mật khẩu / chuỗi kết nối. → (chữ, số dòng đã che)"""
    n, ra = 0, []
    for d in ma.split("\n"):
        if BO_DONG.search(d) and re.search(r'"[^"]{3,}"', d):
            n += 1
            d = re.match(r"\s*", d).group(0) + "// (dòng giống mật khẩu / chuỗi kết nối – đã che)"
        ra.append(d)
    return "\n".join(ra), n


def dich(goc, exe, lop, file=""):
    """Dịch một lớp ra C#. → {lop, file, ma, dong, che}"""
    lop = str(lop or "").strip()
    if not re.match(r"^[\w.`]{2,300}$", lop):
        raise LoiIlspy("Tên lớp không hợp lệ")
    chay = file_chay(goc)
    if not chay.is_file():
        raise LoiIlspy("Chưa có ILSpy – bấm Tải ILSpy trước.")
    co = [x for x in ds_lop(exe) if (x[0] == lop or x[0].rsplit(".", 1)[-1] == lop) and (not file or x[1] == file)]
    if not co:
        raise LoiIlspy("Bản đang cài không có lớp %s" % lop)
    ten, f, _ = sorted(co, key=lambda x: x[0] != lop)[0]
    p = Path(exe).parent / f
    k = _khoa(p) + "|" + ten
    if k not in NHO:
        try:
            r = subprocess.run([str(chay), "--disable-updatecheck", "-t", ten, "-r", str(p.parent), str(p)], capture_output=True, timeout=120, cwd=str(chay.parent),
                               env=dict(os.environ, DOTNET_BUNDLE_EXTRACT_BASE_DIR=str(chay.parent / "tam")), creationflags=0x08000000 if os.name == "nt" else 0)
        except subprocess.TimeoutExpired:
            raise LoiIlspy("Dịch lớp %s quá 2 phút, đã dừng." % ten)
        except OSError as e:
            raise LoiIlspy("Không chạy được ILSpy: %s" % e)
        ma = r.stdout.decode("utf-8", "replace").replace("\r", "").lstrip("\ufeff")
        if r.returncode or not ma.strip():
            raise LoiIlspy("ILSpy không dịch được lớp %s: %s" % (ten, r.stderr.decode("utf-8", "replace").strip()[:300] or "file có thể đã bị làm rối"))
        if len(NHO) >= 60:
            NHO.pop(next(iter(NHO)))
        NHO[k] = che(ma)
    ma, n = NHO[k]
    return {"lop": ten, "file": f, "ma": ma, "dong": ma.count("\n") + 1, "che": n, "khac": [x[1] for x in co if x[1] != f][:5]}


def co_sua(goc, exe, lop, chu):
    """Bản đang cài đã có phần sửa của PR chưa: lớp nào có, chữ mới nào đã nằm trong mã dịch ra."""
    ma, ds = "", []
    for x in lop[:12]:
        try:
            d = dich(goc, exe, x)
            ma += d["ma"]
            ds.append({"lop": d["lop"], "file": d["file"], "co": True})
        except LoiIlspy as e:
            ds.append({"lop": x, "co": False, "vi": str(e)[:200]})
    c = [{"chu": s, "co": s in ma} for s in chu[:20]] if ma else []
    n = sum(1 for x in c if x["co"])
    kl = ("Không thấy lớp nào của PR trong bản đang cài." if not ma else "PR không thêm chữ mới nên chưa so được, đọc mã để kiểm." if not c else
          "Bản đang cài đã có phần sửa (%d/%d chữ mới)." % (n, len(c)) if n == len(c) else "Bản đang cài CHƯA có phần sửa." if not n else "Bản đang cài mới có một phần (%d/%d chữ mới)." % (n, len(c)))
    return {"lop": ds, "chu": c, "ket_luan": kl, "du": bool(c) and n == len(c)}


if __name__ == "__main__":
    goc = Path(__file__).resolve().parent / "local"
    tai(goc)
    print(dich(goc, sys.argv[1], sys.argv[2])["ma"])
