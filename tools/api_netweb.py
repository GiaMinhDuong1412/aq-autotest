#!/usr/bin/env python3
"""Lập bảng nối Netweb: trang → API → bảng / cột CSDL → câu SELECT để đối chiếu số liệu.

  python tools/api_netweb.py --web <web-main> [--web <web-admin>…] --libs <libs.service.ts> --api <Edusoft.Api>
                             --lop <Entities> [--lop …] --da <Edusoft.DataAccess> [--da …] --hang <AQData.Contracts> --ra <thư mục ra>

Chỉ đọc source (tải từ TFS bằng GET), không nối CSDL, không gọi API. Ra: netweb-api.json, netweb-api.sql.
Câu SELECT dựng lại từ câu LINQ trong hàm xử lý API; trước khi ghi ra đều chạy thử trên CSDL SQLite trống có đủ bảng / cột của
source, câu nào sai tên bảng / cột thì bỏ. KẾT QUẢ KHÔNG ĐƯA VÀO REPO (app phát hành công khai) – để ở máy người dùng.
"""
import argparse
import json
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import danh_muc_web as DM  # noqa: E402

CAM = re.compile(r"mat_?khau|passw|mail_?pass|pwd|connection_?string|secret|token|salt|hash|otp|private_?key|api_?key", re.I)
KHOI = re.compile(r"\b(?:if|for|foreach|while|switch|using|lock|catch|return|new|nameof|typeof|base|this)$")


def tep_cs(goc):
    for r, _, fs in os.walk(goc):
        for f in sorted(fs):
            if f.endswith(".cs") and not f.endswith(".Designer.cs"):
                yield os.path.join(r, f)


def bo_chu_thich(s):
    """Bỏ chú thích, giữ nguyên chuỗi (chuỗi có thể chứa //)."""
    return re.sub(r'("(?:\\.|[^"\\\n])*"|@"(?:""|[^"])*")|//[^\n]*|/\*.*?\*/', lambda m: m.group(1) or " ", s, flags=re.S)


def dong_ngoac(s, i, mo="{", dong="}"):
    n, k = 0, i
    while k < len(s):
        c = s[k]
        if c == '"':
            m = re.compile(r'"(?:\\.|[^"\\\n])*"').match(s, k)
            k = m.end() if m else k + 1
            continue
        if c == mo:
            n += 1
        elif c == dong:
            n -= 1
            if n == 0:
                return k
        k += 1
    return len(s)


# ------------------------------------------------------------------ bảng CSDL
def doc_bang(ds):
    b = {}
    for goc in ds:
        for p in tep_cs(goc):
            s = bo_chu_thich(DM.doc(p))
            for m in re.finditer(r"((?:\[[^\]]*\]\s*)*)public\s+(?:partial\s+)?class\s+(\w+)\s*:\s*\w*Entity\w*[^{]*\{", s):
                th = s[m.end():dong_ngoac(s, m.end() - 1)]
                t = re.search(r'\[Table\("([^"]+)"', m.group(1))
                e = b.setdefault(m.group(2), {"bang": t.group(1) if t else m.group(2), "cot": {}, "khoa": ""})
                for x in re.finditer(r"((?:\[[^\n]*\]\s*)*)public\s+(?:virtual\s+)?([\w.<>\[\]]+\??)\s+(\w+)\s*\{\s*get", th):
                    if "NotMapped" in x.group(1) or re.match(r"(ICollection|List|IList|IEnumerable)<", x.group(2)) or x.group(3).startswith("_"):
                        continue
                    e["cot"][x.group(3)] = x.group(2).rstrip("?")
                    if "[Key" in x.group(1) and not e["khoa"]:
                        e["khoa"] = x.group(3)
    return {k: v for k, v in b.items() if v["cot"]}


# ------------------------------------------------------------------ LINQ → SELECT
def tach(s, dau):
    """Tách theo dấu ở ngoài mọi ngoặc."""
    out, n, a, i = [], 0, 0, 0
    while i < len(s):
        c = s[i]
        if c == '"':
            m = re.compile(r'"(?:\\.|[^"\\\n])*"').match(s, i)
            i = m.end() if m else i + 1
            continue
        if c in "([{":
            n += 1
        elif c in ")]}":
            n -= 1
        elif n == 0 and s.startswith(dau, i):
            out.append(s[a:i])
            i += len(dau)
            a = i
            continue
        i += 1
    return out + [s[a:]]


KIEU = {"long": "bigint", "BigID": "bigint", "Int64": "bigint", "int": "int", "short": "smallint", "byte": "tinyint", "string": "nvarchar(500)", "DateTime": "datetime", "bool": "bit", "double": "float", "float": "real", "decimal": "decimal(18, 4)"}
DANH_RIENG = {"to", "in", "on", "as", "is", "by", "or", "and", "not", "top", "key", "order", "group", "user", "table", "plan", "file", "add", "all", "any", "end", "use", "view", "set", "case", "if", "index", "function", "percent", "rule", "save", "proc", "current", "open", "close", "check", "default", "distinct", "from", "join", "left", "right", "like", "null", "select", "union", "where", "values", "with", "of", "off", "for", "do", "go", "exec", "read", "print", "public", "return", "schema", "session_user", "then", "when", "while"}


def doc_hang(ds):
    """enum / const trong source: {(Kiểu, Tên): giá trị}."""
    out = {}
    for goc in ds:
        for p in tep_cs(goc):
            s = DM.doc(p)
            if "enum " not in s and "const " not in s:
                continue
            s = bo_chu_thich(s)
            for m in re.finditer(r"\benum\s+(\w+)[^{;]*\{([^}]*)\}", s):
                n = -1
                for x in re.sub(r"\[[^\]]*\]", "", m.group(2)).split(","):
                    k = re.match(r"\s*(\w+)\s*(?:=\s*(-?\d+)\s*)?$", x)
                    if k:
                        n = int(k.group(2)) if k.group(2) else n + 1
                        out.setdefault((m.group(1), k.group(1)), n)
            if "const " in s and "AllFields" not in p:
                lop = [(m.start(), m.group(1)) for m in re.finditer(r"\bclass\s+(\w+)", s)]
                for m in re.finditer(r'\bconst\s+(?:string|int|long)\s+(\w+)\s*=\s*("[^"\\]*"|-?\d+)\s*;', s):
                    l = [t for a, t in lop if a < m.start()]
                    if l:
                        out.setdefault((l[-1], m.group(1)), m.group(2).strip('"') if m.group(2)[0] == '"' else int(m.group(2)))
    return out


class Linq:
    def __init__(self, bang, hang):
        self.b, self.hang, self.ts, self.ng, self.mau = bang, hang, {}, {}, []
        self.thuong = {k: {c.lower(): c for c in v["cot"]} for k, v in bang.items()}

    def cot(self, x, bd):
        """alias.Cột → [alias].[Cột] nếu có thật."""
        m = re.fullmatch(r"\(?\s*(?:\([\w?]+\)\s*)?(\w+)\??\.(\w+)(?:\s*\?\?\s*[^,&|]+|\.Value|\.GetValueOrDefault\(\w*\)|\.ToString\(\)|\.Trim\(\))?\s*\)?", x.strip())
        if m and m.group(1) in bd:
            c = self.thuong[bd[m.group(1)]].get(m.group(2).lower())
            return f"{m.group(1)}.[{c}]" if c else ""
        m = re.fullmatch(r"\(?\s*(\w+)\s*!=\s*null\s*\?\s*(.+?)\s*:\s*[^:]+", x.strip(), re.S)
        return self.cot(m.group(2), bd) if m else ""

    def gia_tri(self, x):
        x = x.strip()
        if re.fullmatch(r"-?\d+", x):
            return x
        if re.fullmatch(r'"[^"\\]*"', x):
            return "N'" + x[1:-1].replace("'", "''") + "'"
        if x in ("true", "false"):
            return "1" if x == "true" else "0"
        m = re.fullmatch(r"(?:\([\w?]+\)\s*)?(?:\w+\.)*(\w+)\.(\w+)(\.ToString\(\))?", x)
        if m and (m.group(1), m.group(2)) in self.hang:
            v = self.hang[(m.group(1), m.group(2))]
            return f"N'{m.group(2)}'" if m.group(3) else f"{v} /* {m.group(2)} */" if isinstance(v, int) else f"N'{v}'"
        m = re.fullmatch(r"(?:\([\w?]+\)\s*)?(\w+)((?:\??\.\w+)+?)(?:\.Value)?(?:\s*\?\?\s*\w+)?", x)
        if m and m.group(1) in self.mau:                       # thẳng từ dữ liệu trang gửi lên: model.filter.hoc_ky
            d = re.sub(r"\?", "", m.group(2)).strip(".")
            self.ng.setdefault(d.split(".")[-1], "body:" + d)
        m = re.fullmatch(r"(?:\([\w?]+\)\s*)?(?:\w+\??\.)*(\w+)(?:\s*\?\?\s*\w+|\.Value)?", x)
        return "@" + m.group(1) if m and m.group(1) not in ("null", "Value", "Empty") else ""

    def dk(self, x, bd):
        """Một điều kiện → SQL; '' = không dịch được."""
        x = x.strip()
        while x.startswith("(") and dong_ngoac(x, 0, "(", ")") == len(x) - 1:
            x = x[1:-1].strip()
        ds = tach(x, "||")
        if len(ds) > 1:
            y = [self.dk(i, bd) for i in ds]
            return "(" + " OR ".join(y) + ")" if all(y) else ""
        ds = tach(x, "&&")
        if len(ds) > 1:
            y = [self.dk(i, bd) for i in ds]
            return "(" + " AND ".join(y) + ")" if all(y) else ""
        m = re.fullmatch(r"(.+?)\s*(==|!=|>=|<=|>|<)\s*(.+)", x, re.S)
        if m:
            a, op, c = m.group(1), {"==": "=", "!=": "<>"}.get(m.group(2), m.group(2)), m.group(3).strip()
            t, p = self.cot(a, bd), self.cot(c, bd)
            if t and c == "null":
                return f"{t} IS {'NOT ' if op == '<>' else ''}NULL"
            p = p or self.gia_tri(c)
            k = re.fullmatch(r"@(\w+)", p)
            if t and k:
                self.ts.setdefault(k.group(1), (bd[t.split(".")[0]], t.split("[")[1][:-1]))
            if not t and p.startswith(tuple(k + "." for k in bd)):
                t = self.gia_tri(a)
            return f"{t} {op} {p}" if t and p else ""
        m = re.fullmatch(r"(!?)\s*(?:\w+\.)*(\w+)\.Contains\((.+)\)", x, re.S)
        if m and self.cot(m.group(3), bd):
            return f"{self.cot(m.group(3), bd)} {'NOT ' if m.group(1) else ''}IN (@{m.group(2)})"
        m = re.fullmatch(r"(!?)\s*(.+)\.HasValue", x, re.S)
        if m and self.cot(m.group(2), bd):
            return f"{self.cot(m.group(2), bd)} IS {'' if m.group(1) else 'NOT '}NULL"
        return ""

    def nguon(self, x):
        m = re.match(r"\(?\s*(?:\w*db\w*|context|ctx)\.(\w+)\b(.*)", x.strip(), re.S | re.I)
        if not m or m.group(1) not in self.b:
            return None, []
        w = []
        for k in re.finditer(r"\.Where\(\s*(\w+)\s*=>\s*", m.group(2)):
            i = m.group(2).index("(", k.start())
            w.append((k.group(1), m.group(2)[k.end():dong_ngoac(m.group(2), i, "(", ")")]))
        return m.group(1), w

    def cau(self, s, i):
        """Câu truy vấn 'from a in db.X …' bắt đầu ở i → (dict | None, vị trí hết)."""
        n, k, moc = 0, i, []
        rx = re.compile(r"\b(from|join|where|orderby|select|group|let)\b")
        while k < len(s):
            c = s[k]
            if c == '"':
                m = re.compile(r'"(?:\\.|[^"\\\n])*"').match(s, k)
                k = m.end() if m else k + 1
                continue
            if c in "([{":
                n += 1
            elif c in ")]}":
                n -= 1
                if n < 0:
                    break
            elif c == ";" and n == 0:
                break
            elif n == 0 and (k == 0 or not (s[k - 1].isalnum() or s[k - 1] in "_.@")):
                m = rx.match(s, k)
                if m:
                    moc.append((m.group(1), k, m.end()))
                    k = m.end()
                    continue
            k += 1
        het, bd, nhom, fr, wh, sel, thieu = k, {}, {}, [], [], [], 0
        for j, (tu, _, b) in enumerate(moc):
            t = s[b:moc[j + 1][1] if j + 1 < len(moc) else het].strip()
            if tu == "from":
                m = re.match(r"(?:\w+\s+)?(\w+)\s+in\s+(.*)", t, re.S)
                if not m:
                    return None, het
                a, src = m.group(1), m.group(2)
                g = re.match(r"(\w+)\.DefaultIfEmpty\(", src)
                if g and g.group(1) in nhom:
                    q = nhom.pop(g.group(1))
                    bd[a] = q["b"]
                    on = q["on"].replace(q["a"] + ".[", a + ".[") if q["a"] != a else q["on"]
                    fr.append(f"LEFT JOIN {self.b[q['b']]['bang']} {a} ON {on}")
                    continue
                if src.strip() in nhom:
                    q = nhom.pop(src.strip())
                    bd[a] = q["b"]
                    fr.append(f"JOIN {self.b[q['b']]['bang']} {a} ON {q['on'].replace(q['a'] + '.[', a + '.[')}")
                    continue
                x, w = self.nguon(src)
                if not x:
                    if not fr:
                        return None, het
                    thieu += 1
                    continue
                bd[a] = x
                fr.append(("CROSS JOIN " if fr else "FROM ") + f"{self.b[x]['bang']} {a}")
                for al, dkien in w:
                    y = self.dk(re.sub(rf"\b{al}\.", a + ".", dkien), bd)
                    wh.append(y) if y else None
                    thieu += not y
            elif tu == "join":
                m = re.match(r"(?:\w+\s+)?(\w+)\s+in\s+(.*?)\s+on\s+(.*?)\s+equals\s+(.*?)(?:\s+into\s+(\w+))?\s*$", t, re.S)
                x, w = self.nguon(m.group(2)) if m else (None, [])
                if not x:
                    thieu += 1
                    continue
                a = m.group(1)
                th = dict(bd)
                th[a] = x
                L, R = m.group(3).strip(), m.group(4).strip()
                on = []
                kl, kr = re.match(r"new\s*\{(.*)\}$", L, re.S), re.match(r"new\s*\{(.*)\}$", R, re.S)
                cap = list(zip(tach(kl.group(1), ","), tach(kr.group(1), ","))) if kl and kr else [(L, R)]
                for u, v in cap:
                    u, v = (re.sub(r"^\s*\w+\s*=(?!=)\s*", "", z) for z in (u, v))
                    cu, cv = self.cot(u, th) or self.gia_tri(u), self.cot(v, th) or self.gia_tri(v)
                    if not cu:                                 # (x != null ? x.A : y.A) → COALESCE
                        q = re.fullmatch(r"\(?\s*(\w+)\s*!=\s*null\s*\?\s*(\S+)\s*:\s*(\S+?)\s*\)?", u.strip())
                        if q and self.cot(q.group(2), th) and self.cot(q.group(3), th):
                            cu = f"COALESCE({self.cot(q.group(2), th)}, {self.cot(q.group(3), th)})"
                    if cu and cv:
                        on.append(f"{cu} = {cv}")
                    else:
                        thieu += 1
                for al, dkien in w:
                    y = self.dk(re.sub(rf"\b{al}\.", a + ".", dkien), th)
                    on.append(y) if y else None
                    thieu += not y
                if not on:
                    thieu += 1
                    continue
                on = " AND ".join(on)
                if m.group(5):
                    nhom[m.group(5)] = {"a": a, "b": x, "on": on}
                else:
                    bd[a] = x
                    fr.append(f"JOIN {self.b[x]['bang']} {a} ON {on}")
            elif tu == "where":
                for y in tach(t, "&&"):
                    z = self.dk(y, bd)
                    wh.append(z) if z else None
                    thieu += not z
            elif tu == "select":
                sel = self.chon(t, bd)
            elif tu == "group":
                thieu += 1
        if not fr:
            return None, het
        if not sel:
            sel = [("", f"{a}.*") for a in list(bd)[:1]]
        if re.match(r"\s*\)?\s*(?:\.\w+\(\)\s*)*\.Where\(", s[het:het + 60]) or not wh:      # lọc thêm ở câu lệnh sau
            thieu += 1
        for a in [x for x in bd if x.lower() in DANH_RIENG]:    # bí danh trùng từ khoá SQL
            d = lambda t: re.sub(rf"(?<![\w@.]){a}(?=\.\[|\.\*| ON |$)", a + "_", t)      # noqa: E731,B023
            sel, fr, wh = [(k, d(c)) for k, c in sel], [d(x) for x in fr], [d(x) for x in wh]
        return {"bang": list(dict.fromkeys(bd.values())), "sel": sel, "fr": fr, "wh": list(dict.fromkeys(wh)), "thieu": thieu}, het

    def chon(self, t, bd):
        m = re.match(r"new\b[^{]*\{", t)
        if not m:
            c = self.cot(t, bd)
            return [("", c)] if c else [("", t.strip() + ".*")] if t.strip() in bd else []
        out, co = [], set()
        for x in tach(t[m.end():dong_ngoac(t, m.end() - 1)], ","):
            k = re.match(r"\s*(\w+)\s*=(?!=)\s*(.*)", x, re.S)
            ten, e = (k.group(1), k.group(2)) if k else ("", x)
            c = self.cot(e, bd)
            ds = [c] if c else list(dict.fromkeys(filter(None, (self.cot(z, bd) for z in re.findall(r"\b\w+\.\w+", e)))))
            for y in ds[:4]:
                if CAM.search(y) or (ten, y) in co:
                    continue
                co.add((ten, y))
                out.append((ten if c else "", y))
        return out

    def tat_ca(self, s):
        out, i = [], 0
        rx = re.compile(r"\bfrom\s+(?:\w+\s+)?\w+\s+in\s+|(?<![\w.])(?:\w*db\w*)\.(\w+)\s*(?:\.AsNoTracking\(\)\s*)?\.(?:Where|FirstOrDefault|Any|Count|SingleOrDefault|First)\(\s*(\w+)\s*=>\s*", re.I)
        while True:
            m = rx.search(s, i)
            if not m:
                return out
            if m.group(1):
                i = m.end()
                if m.group(1) in self.b:
                    a, x = m.group(2), m.group(1)
                    th = s[m.end():dong_ngoac(s, s.rindex("(", m.start(), m.end()), "(", ")")]
                    wh, thieu = [], 0
                    for y in tach(th, "&&"):
                        z = self.dk(y, {a: x})
                        wh.append(z) if z else None
                        thieu += not z
                    out.append({"bang": [x], "sel": [("", a + ".*")], "fr": [f"FROM {self.b[x]['bang']} {a}"], "wh": wh, "thieu": thieu})
                continue
            q, h = self.cau(s, m.start())
            i = max(h, m.end()) if q else m.end()
            if q:
                out.append(q)


def ra_sql(q, bang, top=True):
    sel = []
    for ten, c in q["sel"]:
        if c.endswith(".*") and any(CAM.search(x) for b in q["bang"] for x in bang[b]["cot"]):      # không kéo cột mật khẩu ra
            a = c[:-2]
            b = next((b for b in q["bang"] if any(re.search(rf"\b{re.escape(bang[b]['bang'])} {a}\b", f) for f in q["fr"])), None)
            sel += [f"{a}.[{x}]" for x in bang[b]["cot"] if not CAM.search(x)] if b else []
        else:
            sel.append(c + (f" AS [{ten}]" if ten else ""))
    return "SELECT " + ("TOP 200 " if top else "") + ",\n       ".join(sel or ["1 AS x"]) + "\n" + "\n".join(q["fr"]) + ("\nWHERE " + "\n  AND ".join(q["wh"]) if q["wh"] else "")


# ------------------------------------------------------------------ hàm xử lý API
class Ham:
    def __init__(self, goc_api, goc_da, bang):
        self.h, self.api, self.bang, self.ky = {}, {}, bang, {}
        for goc in [goc_api] + goc_da:
            for p in tep_cs(goc):
                if re.search(r"[\\/](Web References|Areas|Migrations|_TS|Entities)[\\/]", p):
                    continue
                self.doc(p)

    def doc(self, p):
        s = bo_chu_thich(DM.doc(p))
        lop = [(m.start(), m.end() - 1, m.group(2), m.group(1)) for m in re.finditer(r"((?:\[[^\n]*\]\s*)*)(?:public|internal)?\s*(?:static\s+|abstract\s+|sealed\s+)?(?:partial\s+)?class\s+(\w+)[^{;]*\{", s)]
        for a, b, ten, tt in lop:
            het = dong_ngoac(s, b)
            pre = re.search(r'RoutePrefix\("([^"]+)"', tt)
            i = b + 1
            rx = re.compile(r"((?:\[(?:[^\[\]\"]|\"[^\"]*\"|\[[^\]]*\])*\]\s*)*)(?:public|private|protected|internal)\s+(?:static\s+|virtual\s+|override\s+|async\s+)*[\w.<>\[\],? ]+?\s+(\w+)\s*(?:<\w+>)?\(")
            while True:
                m = rx.search(s, i, het)
                if not m:
                    break
                ng = dong_ngoac(s, m.end() - 1, "(", ")")
                n = re.compile(r"\s*(?:where[^{]*)?(\{|=>)").match(s, ng + 1)
                if not n:
                    i = m.end()
                    continue
                e = dong_ngoac(s, n.end() - 1) if n.group(1) == "{" else s.find(";", n.end())
                self.h.setdefault((ten, m.group(2)), []).append(s[n.end():e])
                self.ky[(ten, m.group(2))] = s[m.end():ng]
                for r in re.findall(r'(?<!\w)Route\("([^"]*)"', m.group(1)):
                    if pre and not r.startswith("~"):
                        kieu = re.search(r"Http(Get|Post|Put|Delete)", m.group(1))
                        q = re.findall(r"AqRoleName\.(\w+)", m.group(1) + tt)
                        self.api[(pre.group(1) + "/" + r).lower()] = {"ham": (ten, m.group(2)), "kieu": (kieu.group(1) if kieu else "Post").upper(), "quyen": sorted(set(q)), "than": s[n.end():e], "file": os.path.basename(p)}
                i = e if e > 0 else m.end()

    def goi(self, lop, th):
        ds = set()
        bien = dict(re.findall(r"\b(\w+)\s*=\s*new\s+(\w+)\(", th))
        for a, b in re.findall(r"\bnew\s+(\w+)\([^()]*\)\.(\w+)\s*\(", th):
            ds.add((a, b))
        for a, b in re.findall(r"\b(\w+)\.(\w+)\s*\(", th):
            ds.add((bien.get(a, a), b))
        for b in re.findall(r"(?<![\w.])(?:this\.)?(\w+)\s*\(", th):
            ds.add((lop, b))
        return [x for x in ds if x in self.h]

    def rieng(self, th):
        ghi = set()
        for m in re.finditer(r"\bdb\w*\.(?:Bulk\w+|Insert\w*|Update\w*|Delete\w*|\w*ForceDelete\w*)\s*<\s*(\w+)\s*>", th):
            ghi.add(m.group(1))
        for m in re.finditer(r"\bdb\w*\.(\w+)[^;]{0,400}?\.(?:Delete|Update|BulkDelete|BulkUpdate|ExecuteDelete)\(", th):
            ghi.add(m.group(1))
        for m in re.finditer(r"\bdb\w*\.(?:Bulk\w+|Insert\w*|Update\w*|Delete\w*)\(\s*(?:ref\s+)?(\w+)", th):      # danh sách biến → kiểu
            k = re.search(rf"\bList<(\w+)>\s+{m.group(1)}\b|\b{m.group(1)}\s*=\s*new\s+(?:List<)?(\w+)", th)
            if k:
                ghi.add(k.group(1) or k.group(2))
        doc = set(re.findall(r"\b\w*db\w*\.(\w+)", th, re.I))
        for t in re.findall(r"\b(?:from|join)\s+\[?(?:dbo\]?\.\[?)?(\w+)", " ".join(re.findall(r'"([^"]*\bselect\b[^"]*)"', th, re.I)), re.I):
            doc.add(next((k for k in self.bang if k.lower() == t.lower()), ""))
        return {x for x in doc if x in self.bang}, {x for x in ghi if x in self.bang}

    def bang_cua(self, ham, sau=0, da=None):
        """(đọc, ghi) của hàm, kể cả hàm nó gọi (tối đa 3 lớp)."""
        da = da if da is not None else set()
        if ham in da or sau > 3:
            return set(), set()
        da.add(ham)
        d, g = set(), set()
        for th in self.h.get(ham, []):
            a, b = self.rieng(th)
            d |= a
            g |= b
            for x in self.goi(ham[0], th):
                a, b = self.bang_cua(x, sau + 1, da)
                d |= a
                g |= b
        return d, g


# ------------------------------------------------------------------ trang web → ApiList
def trang_api(goc, ten, tuyen, msg):
    src = os.path.join(goc, "src") if os.path.isdir(os.path.join(goc, "src")) else goc
    lop, sel, dv = {}, {}, {}
    for r, _, fs in os.walk(src):
        for f in fs:
            if not f.endswith(".ts") or f.endswith(".spec.ts"):
                continue
            p = os.path.join(r, f)
            s = bo_chu_thich(DM.doc(p))
            for m in re.finditer(r"export\s+class\s+(\w+)", s):
                h = re.search(r"templateUrl:\s*['\"]([^'\"]+)", s)
                lop[m.group(1)] = {"s": s, "html": DM.doc(os.path.join(r, h.group(1))) if h else ""}
                k = re.search(r"selector:\s*['\"]([^'\"]+)", s)
                if k:
                    sel[k.group(1)] = m.group(1)
                if f.endswith(".service.ts"):
                    for x in re.finditer(r"\n\s*(?:public\s+|async\s+)*(\w+)\s*\([^)]*\)[^{;\n]*\{", s):
                        a = set(re.findall(r"\bApiList\.(\w+)", s[x.end():dong_ngoac(s, x.end() - 1)]))
                        if a:
                            dv.setdefault(m.group(1), {}).setdefault(x.group(1), set()).update(a)

    def cua(l, sau=0, da=None):
        da = da if da is not None else set()
        if l in da or l not in lop or sau > 3:
            return []
        da.add(l)
        s = lop[l]["s"]
        out = re.findall(r"\bApiList\.(\w+)", s)
        for a, t in re.findall(r"(\w+)\s*:\s*(\w+Service\w*)", s):
            for m, ap in dv.get(t, {}).items():
                if re.search(rf"\b{a}\.{m}\b", s):
                    out += sorted(ap)
        con = [sel.get(x) for x in re.findall(r"<([a-z][\w]*-[\w-]+)", re.sub(r"<!--.*?-->", "", lop[l]["html"], flags=re.S))]
        con += re.findall(r"\.open\(\s*(\w+Component)", s)          # hộp thoại mở từ trang
        for c in dict.fromkeys(x for x in con if x):
            out += cua(c, sau + 1, da)
        return list(dict.fromkeys(out))
    out = []
    for t in DM.angular(goc, ten, msg):
        out.append({"sp": ten, "url": t["url"], "td": t["td"], "cot": t["cot"], "lop": t["lop"], "api": [tuyen[a] for a in cua(t["lop"]) if a in tuyen]})
    return out


DON = ("int", "long", "BigID", "string", "short", "byte", "bool", "DateTime", "double")


def nguon_ts(ky, th):
    """Tham số của câu SQL lấy từ đâu: {biến: "sv" | "nv" | "user" | "body:filter.hoc_ky" | "url:tên"}; + tên các tham số kiểu lớp (dữ liệu trang gửi)."""
    ng, mau = {}, []
    for x in tach(ky, ","):
        m = re.match(r"\s*(?:\[\w+\]\s*)?([\w.<>\[\]]+\??)\s+(\w+)", x)
        if m and m.group(1).rstrip("?") in DON:
            ng[m.group(2)] = "url:" + m.group(2)
        elif m:
            mau.append(m.group(2))
    dem = {}
    for a in re.findall(r"(?<![\w.])(\w+)\s*=(?![=>])", th):
        dem[a] = dem.get(a, 0) + 1
    for m in re.finditer(r"\b(?:var|int|long|BigID|string|short|EduUID)\??\s+(\w+)\s*=\s*([^;]+);", th):
        a, v = m.group(1), re.sub(r"\s+", "", m.group(2))
        if dem.get(a, 0) > 1:                                  # gán lại nhiều chỗ → không chắc giá trị
            continue
        k = {"GetIDSVLogin()": "sv", "GetIDNVLogin()": "nv", "User.GetId()": "user", "User.GetIDUser()": "user"}.get(v)
        q = re.fullmatch(r"(?:\(\w+\??\))?(\w+)((?:\??\.\w+)+?)(?:\.Value)?(?:\?\?[\w.]+)?", v)
        if k:
            ng[a] = k
        elif q and q.group(1) in mau:
            ng[a] = "body:" + q.group(2).replace("?", "").strip(".")
    return ng, mau


def doi_ten(th, cot):
    """Cột CSDL → tên trong JSON khi code đổi tên ở bước sau: ma_mon = x.MaMH → {"mamh": ["ma_mon"]}."""
    out = {}
    for a, b in re.findall(r"(?<![\w.])([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\s*=\s*\(?\s*\w+\??\.(\w+)\s*(?:\?\?\s*(?:\"\"|0|\w+)\s*)?(?=[,}\n)])", th):
        if b.lower() in cot and a.lower() != b.lower() and a not in out.setdefault(b.lower(), []):
            out[b.lower()].append(a)
    return out


def khai_bao(ts, ng=()):
    ng = dict(ng)
    out, co = [], set()
    for t, k, c in ts:
        if t.lower() in co:                                    # T-SQL không phân biệt hoa thường tên biến
            continue
        co.add(t.lower())
        if ng.get(t) == "nv":
            out.append(f"DECLARE @{t} bigint = (SELECT IDNV FROM NDMNV WHERE MaNV = N'<mã GV test>');")
        elif ng.get(t) == "sv" or t.lower() == "idsv" and k == "bigint":
            out.append(f"DECLARE @{t} bigint = (SELECT IDSV FROM SDMSV WHERE MaSV = N'<mã SV test>');")
        else:
            out.append(f"DECLARE @{t} {k} = NULL;  -- điền" + (f" ({c})" if c else ""))
    return "\n".join(out)


def cau_day_du(q, ng=()):
    gc = f"-- còn {q['thieu']} điều kiện trong code chưa đổi sang SQL được: kết quả có thể nhiều dòng hơn web\n" if q["thieu"] else ""
    return gc + (khai_bao(q["ts"], ng) + "\n" if q["ts"] else "") + q["sql"] + ";"


def xuat_sql(kq, p):
    tr = {}
    for t in kq["trang"]:
        for a in t["api"]:
            tr.setdefault(a, []).append(f"{t['td'] or t['lop']} ({t['url']})")
    with open(p, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write("-- Netweb: câu SELECT đối chiếu số liệu theo từng API. Chỉ đọc. Chạy trên CSDL TEST / DEMO, từng câu một (bôi đen rồi F5).\n"
                "-- Web còn lọc / tính thêm trong code và theo chỉnh định của trường, nên câu này cho dữ liệu GỐC trước khi web xử lý.\n")
        for a, x in sorted(kq["api"].items()):
            if x.get("cau"):
                f.write(f"\n\n-- ==================== {x['kieu']} /{a}\n" + "".join(f"-- trang: {t}\n" for t in tr.get(a, [])[:6]))
                for i, q in enumerate(x["cau"], 1):
                    f.write(f"\n-- [{i}] {', '.join(q['bang'])}\n{cau_day_du(q, x.get("ng", {}))}\nGO\n")


def xuat_excel(kq, p):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    wb.remove(wb.active)

    def sheet(ten, cot, ds):
        w = wb.create_sheet(ten)
        w.append([c for c, _ in cot])
        for d in ds:
            w.append([("'" + v if isinstance(v, str) and v[:1] in "=+@" else v[:32000] if isinstance(v, str) else v) for v in d])
        for i, (_, r) in enumerate(cot):
            w.column_dimensions[chr(65 + i)].width = r
            w.cell(1, i + 1).font = Font(bold=True, color="FFFFFF")
            w.cell(1, i + 1).fill = PatternFill("solid", fgColor="2B5898")
        for h in w.iter_rows(min_row=2):
            for c in h:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        w.freeze_panes, w.auto_filter.ref = "A2", w.dimensions
    A, B = kq["api"], kq["bang"]
    tb = lambda ds: ", ".join(B[b]["bang"] for b in ds)         # noqa: E731
    ten = {"web-main": "Netweb SV / GV", "web-admin": "Netweb quản trị"}
    sheet("Trang - API", [("Site", 18), ("Đường dẫn trang", 38), ("Tiêu đề", 34), ("API", 46), ("Kiểu", 8), ("Bảng đọc trực tiếp", 60), ("Bảng ghi", 34), ("Số câu SQL", 10)],
          [(ten.get(t["sp"], t["sp"]), t["url"], t["td"] or t["lop"], "/" + a, A[a].get("kieu", ""), tb(A[a].get("chinh", [])) if A[a]["thay"] else "(không thấy hàm trong source)", tb(A[a].get("ghi", [])), len(A[a].get("cau", []))) for t in kq["trang"] for a in t["api"]])
    sheet("SQL", [("API", 46), ("Câu", 6), ("Bảng", 40), ("Điều kiện chưa đổi được", 14), ("Câu SELECT", 110)],
          [("/" + a, i, ", ".join(q["bang"]), q["thieu"], cau_day_du(q, x.get("ng", {}))) for a, x in sorted(A.items()) for i, q in enumerate(x.get("cau", []), 1)])
    dung = {}
    for t in kq["trang"]:
        for a in t["api"]:
            for k in ("chinh", "ghi"):
                for b in A[a].get(k, []):
                    dung.setdefault(b, {"chinh": set(), "ghi": set()})[k].add(t["td"] or t["url"])
    sheet("Bảng", [("Bảng", 24), ("Tên (theo màn hình Edusoft)", 44), ("Khoá", 18), ("Số cột", 8), ("Trang web đọc", 80), ("Trang web ghi", 60)],
          [(x["bang"], x["ten"], x["khoa"], len(x["cot"]), "; ".join(sorted(dung.get(b, {}).get("chinh", []))), "; ".join(sorted(dung.get(b, {}).get("ghi", [])))) for b, x in sorted(B.items(), key=lambda y: -len(dung.get(y[0], {}).get("chinh", [])))])
    sheet("Cột", [("Bảng", 24), ("Cột", 28), ("Kiểu", 14), ("Tên tiếng Việt (gợi ý)", 46)], [(x["bang"], *c) for _, x in sorted(B.items()) for c in x["cot"]])
    wb.save(p)


def main():
    ap = argparse.ArgumentParser()
    for a in ("web", "lop", "da", "hang"):
        ap.add_argument("--" + a, action="append", default=[])
    for a in ("libs", "api", "ra"):
        ap.add_argument("--" + a, required=True)
    o = ap.parse_args()
    bang = doc_bang(o.lop)
    ten_bang, ten_cot = {}, {}
    cat = json.load(open(os.path.join(os.path.dirname(__file__), "..", "web", "edusoft-catalog.json"), encoding="utf-8"))
    for v in cat["views"].values():                              # tên tiếng Việt của bảng / cột theo màn hình Edusoft
        for i, l in enumerate(v.get("luoi") or []):
            if l.get("bang"):
                ten_bang.setdefault(l["bang"].lower(), l.get("td") or v.get("ten") or "")
            for c in l.get("cot") or []:
                ten_cot.setdefault((l.get("bang", "").lower(), c[1].lower()), c[0])
                ten_cot.setdefault(("", c[1].lower()), c[0])
    lib = bo_chu_thich(DM.doc(o.libs))
    tuyen = {a: "api/" + b.split("?")[0].strip("/").lower() for a, b in re.findall(r"static get (\w+)\(\)\s*\{\s*return ApiList\.apiPrefix\s*\+\s*['\"`]([^'\"`]+)", lib)}
    tuyen = {a: re.sub(r"/{2,}", "/", b) for a, b in tuyen.items()}
    ham = Ham(o.api, o.da, bang)
    lq = Linq(bang, doc_hang(o.hang + o.da))
    ko = sqlite3.connect(":memory:")
    for v in bang.values():
        co, c2 = set(), []
        for c in v["cot"]:
            if c.lower() not in co:
                co.add(c.lower())
                c2.append(f"[{c}]")
        ko.execute(f"CREATE TABLE IF NOT EXISTS [{v['bang'].split('.')[-1]}] ({', '.join(c2)})")
    trang = [t for w in o.web for t in trang_api(w, os.path.basename(w.rstrip("/\\")).replace("netweb_projects_", ""), tuyen, DM.doc_msg(os.path.dirname(w.rstrip("/\\"))))]
    api, so = {}, {"cau": 0, "hong": 0}
    for u in sorted({a for t in trang for a in t["api"]} | set(tuyen.values())):
        x = ham.api.get(u)
        if not x:
            api[u] = {"thay": False}
            continue
        d, g = ham.bang_cua(x["ham"])
        d0, _ = ham.rieng(x["than"])
        cau = []
        ng, lq.mau = nguon_ts(ham.ky.get(x["ham"], ""), x["than"])
        lq.ts, lq.ng = {}, {}
        for q in lq.tat_ca(x["than"]) + [q for c in ham.goi(x["ham"][0], x["than"]) if not x["than"].count("db.") for th in ham.h[c] for q in lq.tat_ca(th)]:
            s = ra_sql(q, bang)
            so["cau"] += 1
            try:
                thu = re.sub(r"\bTOP 200 |(?<![\w@])N(?=')", "", s)
                ko.execute(thu, {k: 1 for k in re.findall(r"@(\w+)", thu)}).fetchall()
            except sqlite3.Error as e:
                so["hong"] += 1
                if os.environ.get("AQ_XEM"):
                    print(u, e, "\n" + s[:600], "\n")
                continue
            if not CAM.search(s) and s not in [y["sql"] for y in cau]:
                cau.append({"sql": s, "bang": [bang[b]["bang"] for b in q["bang"]], "thieu": q["thieu"], "ten": sum(bool(c[0]) for c in q["sel"]), "chon": q["sel"],
                            "ts": [[t, *(lambda b, c: (KIEU.get(bang[b]["cot"][c], "int"), bang[b]["bang"] + "." + c))(*lq.ts[t])] if t in lq.ts else [t, "int", ""] for t in dict.fromkeys(re.findall(r"@(\w+)", s))]})
        cau.sort(key=lambda y: (-y["ten"], -len(y["bang"])))
        cot = {(c[0] or c[1].split("[")[-1].strip("]")).lower() for q in cau for c in q.pop("chon")}
        api[u] = {"ng": {**lq.ng, **ng}, "doi": doi_ten(x["than"], cot), "thay": True, "kieu": x["kieu"], "quyen": x["quyen"], "ham": ".".join(x["ham"]), "doc": sorted(d), "chinh": sorted(d0), "ghi": sorted(g), "cau": cau[:8]}
    dung = sorted({b for a in api.values() for b in a.get("doc", []) + a.get("ghi", [])})
    kq = {"ver": 2, "loai": "netweb-api", "trang": trang, "api": api, "bang": {b: {"bang": bang[b]["bang"], "ten": ten_bang.get(b.lower(), ""), "khoa": bang[b]["khoa"], "cot": [[c, k, ten_cot.get((b.lower(), c.lower())) or ten_cot.get(("", c.lower()), "")] for c, k in bang[b]["cot"].items() if not CAM.search(c)]} for b in dung}}
    os.makedirs(o.ra, exist_ok=True)
    json.dump(kq, open(os.path.join(o.ra, "netweb-api.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    xuat_sql(kq, os.path.join(o.ra, "netweb-api.sql"))
    try:
        xuat_excel(kq, os.path.join(o.ra, "netweb-api.xlsx"))
    except ImportError:
        print("chưa có openpyxl – bỏ qua file Excel")
    co = [a for a in api.values() if a["thay"]]
    print(f"bảng source {len(bang)} | trang {len(trang)} (có API {sum(bool(t['api']) for t in trang)}) | ApiList {len(tuyen)} | API {len(api)}, thấy hàm {len(co)}, có bảng {sum(bool(a['doc'] or a['ghi']) for a in co)}, có câu SELECT {sum(bool(a['cau']) for a in co)} | bảng dùng {len(dung)} | câu {so['cau']}, hỏng {so['hong']}")


if __name__ == "__main__":
    main()
