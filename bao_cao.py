# -*- coding: utf-8 -*-
"""Báo cáo Word của một lượt test case: môi trường, kết quả từng mục, thao tác, chữ đã thấy, ảnh bằng chứng, phần chưa kiểm. Chỉ dùng thư viện chuẩn.

Kết luận do hàm ket_luan() tính từ kết quả từng mục, không lấy từ lời của Antigravity: còn mục cần đạt chưa kiểm thì không bao giờ ra "ĐẠT"."""
import io, re, struct, zipfile
from xml.sax.saxutils import escape

RES = {"ok": ("Đạt", "1E7B34"), "bad": ("Lỗi", "B3261E"), "skip": ("Chưa kiểm", "8A5A00"), "": ("Chưa kiểm", "8A5A00")}
NHOM = {"prep": "Chuẩn bị", "repro": "Thao tác", "check": "Kết quả cần đạt", "reg": "Không được hỏng"}
NOI = {"edusoft": "Edusoft", "web": "Web", "mau-in": "Mẫu in", "app": "App", "api": "API"}


def ket_luan(muc):
    """→ (chữ, màu, giải thích)."""
    dich = [m for m in muc if m.get("g") in ("check", "reg")] or muc
    dem = lambda k: sum(1 for m in dich if (m.get("res") or "skip") == k)
    ok, bad, skip = dem("ok"), dem("bad"), dem("skip")
    tk = "%d mục đạt, %d mục lỗi, %d mục chưa kiểm trên %d mục kết quả" % (ok, bad, skip, len(dich))
    if bad:
        return "KHÔNG ĐẠT", "B3261E", tk
    if not ok:
        return "CHƯA ĐỦ CĂN CỨ", "8A5A00", tk
    if skip:
        return "ĐẠT MỘT PHẦN", "8A5A00", tk + ". Chưa nên kết luận Đạt cho cả case"
    return "ĐẠT", "1E7B34", tk


def kich_thuoc(b):
    """(rộng, cao) px của ảnh PNG / JPEG."""
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", b[16:24])
    if b[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(b):
            if b[i] != 0xFF:
                i += 1
                continue
            m = b[i + 1]
            if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", b[i + 5:i + 9])
                return w, h
            i += 2 if m in (0xFF, 0x01) or 0xD0 <= m <= 0xD9 else 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    return None


def _t(s):
    return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(s or "")))


def _r(s, dam=False, mau="", co=0, nghieng=False):
    pr = ("<w:b/>" if dam else "") + ("<w:i/>" if nghieng else "") + ('<w:color w:val="%s"/>' % mau if mau else "") + ('<w:sz w:val="%d"/>' % co if co else "")
    return '<w:r>%s%s</w:r>' % ("<w:rPr>%s</w:rPr>" % pr if pr else "", '<w:br/>'.join('<w:t xml:space="preserve">%s</w:t>' % _t(x) for x in str(s or "").split("\n")))


def _p(runs, kieu="", giu=False, ds=False):
    pr = ('<w:pStyle w:val="%s"/>' % kieu if kieu else "") + ("<w:keepNext/>" if giu else "") + ('<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>' if ds else "")
    return "<w:p>%s%s</w:p>" % ("<w:pPr>%s</w:pPr>" % pr if pr else "", runs if runs.startswith("<w:") else _r(runs) if runs else "")


def _bang(hang, rong, dau=True):
    """hang: [[ô…]] với ô = chữ hoặc XML đoạn văn."""
    o = lambda c, w, h: '<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/>%s</w:tcPr>%s</w:tc>' % (w, '<w:shd w:val="clear" w:color="auto" w:fill="E4EBF5"/>' if h else "", c if c.startswith("<w:p>") else _p(_r(c, dam=h)))
    x = '<w:tbl><w:tblPr><w:tblW w:w="%d" w:type="dxa"/><w:tblBorders>%s</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:top w:w="50" w:type="dxa"/><w:left w:w="100" w:type="dxa"/><w:bottom w:w="50" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>%s</w:tblGrid>' % (
        sum(rong), "".join('<w:%s w:val="single" w:sz="4" w:space="0" w:color="B8C2D0"/>' % k for k in ("top", "left", "bottom", "right", "insideH", "insideV")), "".join('<w:gridCol w:w="%d"/>' % w for w in rong))
    for i, h in enumerate(hang):
        la = dau and i == 0
        x += "<w:tr><w:trPr><w:cantSplit/>%s</w:trPr>%s</w:tr>" % ("<w:tblHeader/>" if la else "", "".join(o(c, w, la or (not dau and k == 0)) for k, (c, w) in enumerate(zip(h, rong))))
    return x + "</w:tbl>" + _p("")


def _anh(i, w, h, ten):
    cx = 5760000                                            # 16 cm
    cy = int(cx * h / max(1, w))
    if cy > 7560000:
        cx, cy = int(cx * 7560000 / cy), 7560000
    return ('<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="%d" cy="%d"/><wp:docPr id="%d" name="Anh %d" descr="%s"/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic><pic:nvPicPr><pic:cNvPr id="%d" name="Anh %d"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="rImg%d"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:ln w="6350"><a:solidFill><a:srgbClr val="B8C2D0"/></a:solidFill></a:ln></pic:spPr></pic:pic>'
            '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>' % (cx, cy, i, i, escape(ten, {'"': "&quot;"}), i, i, i, cx, cy))


KIEU = """<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial" w:eastAsia="Arial"/><w:sz w:val="21"/><w:lang w:val="vi-VN"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="80" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="60"/></w:pPr><w:rPr><w:b/><w:color w:val="2B5898"/><w:sz w:val="36"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="280" w:after="100"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:color w:val="2B5898"/><w:sz w:val="27"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="200" w:after="60"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:sz w:val="22"/></w:rPr></w:style></w:styles>"""
NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')
DAU = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def lap(d, lay_anh):
    """d: {ma, tieu_de, thong_tin: [[nhãn, chữ]], muc: [{g, t, noi, res, note, lam: [..], shots: [..], trich}], tom_tat, hoi: [..], lai: bool}; lay_anh(id) → bytes | None. → bytes .docx"""
    muc, anh, x = d.get("muc") or [], [], []
    kl, mau, vi = ket_luan(muc)
    x += [_p(_r("Báo cáo test case #" + str(d.get("ma") or "")), "Title"), _p(_r(d.get("tieu_de") or "", dam=True)), _p("")]
    x.append(_bang([[_r_p(k), str(v)] for k, v in d.get("thong_tin") or [] if v] + [[_r_p("Kết luận"), _p(_r(kl, True, mau, 26)) + _p(vi)]], [2500, 6900], dau=False))
    x.append(_p(_r("Kết quả từng mục"), "Heading1"))
    hang = [["STT", "Nội dung kiểm", "Nơi", "Kết quả"]]
    for i, m in enumerate(muc):
        t, c = RES.get(m.get("res") or "", RES[""])
        hang.append([str(i + 1), _p(_r(NHOM.get(m.get("g"), "") + ": ", True) + _r(m.get("t"))), NOI.get(m.get("noi"), "Edusoft"), _p(_r(t, True, c))])
    x.append(_bang(hang, [650, 6150, 1200, 1400]))
    x.append(_p(_r("Chi tiết và bằng chứng"), "Heading1"))
    n = 0
    for i, m in enumerate(muc):
        t, c = RES.get(m.get("res") or "", RES[""])
        x.append(_p(_r("Mục %d. " % (i + 1)) + _r(m.get("t")) + _r("  [%s]" % t, True, c), "Heading2"))
        if m.get("trich"):
            x.append(_p(_r("Căn cứ trong case: ", True) + _r("“%s”" % m["trich"], nghieng=True)))
        if m.get("lam"):
            x.append(_p(_r("Thao tác đã làm", True), giu=True))
            x += [_p(_r(str(l)[:400]), ds=True) for l in m["lam"][:40]]
        x.append(_p(_r("Kết quả ghi nhận: ", True) + _r(m.get("note") or ("chưa kiểm" if (m.get("res") or "skip") == "skip" else "không có ghi chú"))))
        for s in (m.get("shots") or [])[:6]:
            b = lay_anh(s)
            wh = b and kich_thuoc(b)
            if not wh or len(anh) >= 80:
                continue
            n += 1
            anh.append((n, b, "png" if b[:4] == b"\x89PNG" else "jpeg"))
            x += [_p(_anh(n, wh[0], wh[1], "Mục %d" % (i + 1)), giu=True), _p(_r("Hình %d. Màn hình khi kiểm mục %d" % (n, i + 1), nghieng=True, co=18))]
    con = [(i, m) for i, m in enumerate(muc) if (m.get("res") or "skip") == "skip"]
    x.append(_p(_r("Phần chưa kiểm và câu hỏi còn mở"), "Heading1"))
    x += [_p(_r("Mục %d: %s" % (i + 1, m.get("t"))) + _r(" (%s)" % m["note"] if m.get("note") else ""), ds=True) for i, m in con]
    x += [_p(_r(h), ds=True) for h in d.get("hoi") or []]
    if not con and not d.get("hoi"):
        x.append(_p("Không có."))
    if d.get("tom_tat"):
        x += [_p(_r("Tóm tắt của Antigravity"), "Heading1"), _p(_r(d["tom_tat"]))]
    x.append(_p(_r("Báo cáo do AQ Auto Test lập từ kết quả ghi trên máy chạy test" + (", thao tác do Antigravity thực hiện qua bộ test" if d.get("lai") else "") + ". Kết luận tính theo kết quả từng mục.", nghieng=True, co=18, mau="5A6675")))
    than = '%s<w:document %s><w:body>%s<w:sectPr><w:footerReference w:type="default" r:id="rFoot"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1304" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>' % (DAU, NS, "".join(x))
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    rel = lambda l: DAU + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>' % "".join('<Relationship Id="%s" Type="%s" Target="%s"/>' % (i, R + t, f) for i, t, f in l)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", DAU + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   '<Default Extension="png" ContentType="image/png"/><Default Extension="jpeg" ContentType="image/jpeg"/>' + "".join('<Override PartName="/word/%s.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.%s+xml"/>' % k for k in (
                       ("document", "document.main"), ("styles", "styles"), ("numbering", "numbering"), ("footer1", "footer"))) + "</Types>")
        z.writestr("_rels/.rels", rel([("r1", "officeDocument", "word/document.xml")]))
        z.writestr("word/_rels/document.xml.rels", rel([("rSty", "styles", "styles.xml"), ("rNum", "numbering", "numbering.xml"), ("rFoot", "footer", "footer1.xml")] + [("rImg%d" % i, "image", "media/anh%d.%s" % (i, e)) for i, b, e in anh]))
        z.writestr("word/document.xml", than)
        z.writestr("word/styles.xml", DAU + KIEU)
        z.writestr("word/numbering.xml", DAU + '<w:numbering %s><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="454" w:hanging="284"/></w:pPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>' % NS)
        z.writestr("word/footer1.xml", DAU + '<w:ftr %s><w:p><w:pPr><w:jc w:val="right"/></w:pPr>%s<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>' % (NS, _r("Case #%s · trang " % d.get("ma"), co=17, mau="5A6675")))
        for i, b, e in anh:
            z.writestr("word/media/anh%d.%s" % (i, e), b)
    return out.getvalue()


def _r_p(s):
    return _p(_r(s, True))
