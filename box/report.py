"""지출 내역서 화면. 엑셀 파일이 그 안에 들어 있고 PDF는 인쇄로 저장한다. 인터넷에 아무것도 보내지 않는다."""
import base64, io, zipfile
from html import escape
from xml.sax.saxutils import escape as xml

HEAD = ["보낸 시각", "행사", "받는 사람", "휴대폰", "상품", "상품 코드", "보낸 금액", "지출 금액", "결과", "주문번호"]


def cells(r):
    return [r["시각"].replace("T", " "), r["행사"], r["이름"], r["번호"], r["상품"], r["상품코드"], r["정가"], r["금액"], r["상태"], r.get("메모", "")]


def xlsx(rows, period, total):
    data = [["기프티콘 지출 내역서"], ["기간", period], ["지출 금액 합계", total], [], HEAD] + [cells(r) for r in rows]

    def cell(v):  # 글자는 글자로만 넣어 수식으로 실행되지 않게 한다
        return f"<c><v>{v}</v></c>" if type(v) is int else f'<c t="inlineStr"><is><t>{xml(str(v))}</t></is></c>'
    sheet = "".join("<row>" + "".join(map(cell, r)) + "</row>" for r in data)
    ns = "http://schemas.openxmlformats.org"
    files = {
        "[Content_Types].xml": f'<Types xmlns="{ns}/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{ns}/package/2006/relationships"><Relationship Id="r1" Type="{ns}/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{ns}/spreadsheetml/2006/main" xmlns:r="{ns}/officeDocument/2006/relationships"><sheets><sheet name="지출 내역" sheetId="1" r:id="r1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{ns}/package/2006/relationships"><Relationship Id="r1" Type="{ns}/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{ns}/spreadsheetml/2006/main"><cols><col min="1" max="10" width="20" customWidth="1"/></cols><sheetData>{sheet}</sheetData></worksheet>',
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, body in files.items():
            z.writestr(name, '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + body)
    return out.getvalue()


CSS = """*{box-sizing:border-box}body{margin:0;background:#f5f5f7;color:#1d1d1f;font:15px/1.6 Pretendard,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;word-break:keep-all}
nav{max-width:1040px;margin:28px auto 16px;padding:0 24px;display:flex;gap:10px;flex-wrap:wrap}nav a,nav button{font:inherit;font-weight:600;padding:11px 20px;border-radius:10px;border:1px solid #0066cc;background:#0066cc;color:#fff;text-decoration:none;cursor:pointer}nav button{background:#fff;color:#0066cc}
main{max-width:1040px;margin:0 auto 48px;background:#fff;padding:52px 56px}h1{font-size:30px;letter-spacing:-1px;margin:0}h2{font-size:18px;margin:38px 0 10px}.g{color:#6e6e73}
.top{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;flex-wrap:wrap;border-bottom:2px solid #1d1d1f;padding-bottom:22px}.sum{font-size:38px;font-weight:700;letter-spacing:-1.5px;line-height:1.2}
.w{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:9px 10px 9px 0;border-bottom:1px solid #dcdce0;white-space:nowrap}th{color:#6e6e73;font-weight:500}.n{text-align:right;font-variant-numeric:tabular-nums}
.s td{height:42px;white-space:normal}.s th{width:120px}.no{color:#c01f1f;font-weight:600}li{margin:4px 0}
@media(max-width:640px){main{padding:32px 20px}}@media print{@page{size:A4 landscape;margin:12mm}body{background:#fff;font-size:11px}nav{display:none}main{padding:0;max-width:none;margin:0}table{font-size:10px}th,td{padding:5px 8px 5px 0}h1{font-size:22px}h2{font-size:13px;margin:16px 0 4px;break-after:avoid}.sum{font-size:26px}.top{padding-bottom:12px}.s td{height:30px}ul{margin:4px 0}tr,.s{break-inside:avoid}.w{overflow:visible}}"""


def html(rows, period, today, nonce, note=""):
    ok = [r for r in rows if r["상태"] == "성공"]
    etc = len(rows) - len(ok)
    total = sum(r["금액"] for r in ok)
    groups = {}
    for r in ok:
        g = groups.setdefault((r["행사"], r["상품"], r["금액"]), [0, 0])
        g[0] += 1
        g[1] += r["금액"]
    e = lambda v: escape(f"{v:,}원" if type(v) is int else str(v))
    book = base64.b64encode(xlsx(rows, period, total)).decode()
    summary = "".join(f"<tr><td>{e(k[0])}<td>{e(k[1])}<td class=n>{e(k[2])}<td class=n>{v[0]}명<td class=n>{e(v[1])}" for k, v in groups.items())
    detail = "".join("<tr>" + "".join(f'<td class="{"n" if type(c) is int else "no" if c in ("실패", "확인 필요") else ""}">{e(c)}' for c in cells(r)) for r in rows)
    warn = f"<p class=no>실패하거나 확인이 필요한 {etc}건은 합계에서 뺐습니다. 기프티쇼 비즈 발송 내역을 확인하세요.</p>" if etc else ""
    return f"""<!doctype html><html lang=ko><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<meta http-equiv=Content-Security-Policy content="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-{nonce}'">
<title>기프티콘 지출 내역서 {e(period)}</title><style>{CSS}</style></head><body>
<nav><a download="기프티콘_지출내역_{e(period)}.xlsx" href="data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,{book}">엑셀로 저장</a><button id=p>PDF로 저장</button><a href="/dashboard" style="background:#fff;color:#0066cc">대시보드로</a></nav><script nonce="{nonce}">p.onclick=()=>print()</script>
<main><div class=top><div><h1>기프티콘 지출 내역서</h1><div class=g>기간 {e(period)}, 작성일 {e(today)}</div></div><div class=n><div class=g>지출 금액, {len(ok)}명</div><div class=sum>{e(total)}</div></div></div>{note}{warn}
<h2>행사별 합계</h2><div class=w><table><tr><th>행사<th>상품<th class=n>한 명당<th class=n>인원<th class=n>금액</tr>{summary}</table></div>
<h2>보낸 내역</h2><div class=w><table><tr>{"".join(f'<th class="{"n" if h.endswith("금액") else ""}">{h}' for h in HEAD)}</tr>{detail}</table></div>
<h2>결재</h2><table class=s><tr><th>사용 목적<td contenteditable><th>계정과목<td contenteditable></tr><tr><th>작성자<td contenteditable><th>승인자<td contenteditable></tr></table>
<h2>함께 붙일 증빙</h2><ul><li>기프티쇼 비즈에서 내려받은 거래명세서</li><li>비즈머니를 충전한 카드 매출전표나 이체 확인증</li></ul>
<p class=g>지출 금액은 발송을 승인할 때의 금액입니다. 거래명세서와 맞춰 보세요.</p></main></body></html>"""
