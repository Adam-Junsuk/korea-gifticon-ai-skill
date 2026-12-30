#!/usr/bin/env python3
"""승인 창과 대시보드. 내 컴퓨터(127.0.0.1)에서만 열리고, 요청이 들어올 때 켜졌다가 쉬면 스스로 꺼진다."""
import datetime, hmac, http.server, json, os, re, secrets, subprocess, sys, threading, time, urllib.parse, webbrowser
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import box
import report

IDLE = 30 * 60
FIELDS = ["GIFT_COL_NAME", "GIFT_COL_PHONE", "GIFT_COL_DATE", "GIFT_MAX_PEOPLE", "GIFT_MAX_TOTAL"]
e = lambda v: escape(f"{v:,}원" if type(v) is int else str(v))

CSS = """*{box-sizing:border-box}a{color:#0066cc}body{margin:0;background:#f5f5f7;color:#1d1d1f;font:16px/1.6 Pretendard,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;word-break:keep-all}
a.b{color:#fff}a.o{color:#0066cc}main{max-width:960px;margin:0 auto;padding:44px 24px 72px}h1{font-size:32px;letter-spacing:-1.2px;line-height:1.25;margin:0 0 6px}h2{font-size:19px;letter-spacing:-.4px;margin:44px 0 12px}.g{color:#6e6e73}.err{color:#c01f1f;font-weight:600}
.pr{background:#1d1d1f;color:#fff;padding:9px 24px;text-align:center;font-weight:600;font-size:15px}.big{font-size:56px;font-weight:700;letter-spacing:-2.4px;line-height:1.15;margin:22px 0 2px}
.sheet{background:#fff;border-radius:16px;padding:26px 30px;margin-top:24px}table{width:100%;border-collapse:collapse;font-size:15px}th,td{text-align:left;padding:11px 12px 11px 0;border-bottom:1px solid #dcdce0}th{color:#6e6e73;font-weight:500}.n{text-align:right;font-variant-numeric:tabular-nums}.w{overflow-x:auto}.w td,.w th{white-space:nowrap}
label{cursor:pointer}input[type=checkbox]{width:19px;height:19px;accent-color:#0066cc;vertical-align:-3px;margin-right:10px}
input[type=text],input[type=password],select{font:inherit;padding:11px 13px;border:1px solid #a1a1a8;border-radius:10px;width:100%;background:#fff;color:inherit}.f{display:grid;grid-template-columns:190px 1fr;gap:12px 20px;align-items:center}
button,.b{font:inherit;font-weight:600;padding:13px 24px;border-radius:12px;border:1px solid #0066cc;background:#0066cc;color:#fff;cursor:pointer;text-decoration:none;display:inline-block}button:disabled{background:#c7c7cc;border-color:#c7c7cc;cursor:default}.o{background:#fff;color:#0066cc}:focus-visible{outline:3px solid #66a8e6;outline-offset:2px}
details{margin-top:14px}summary{cursor:pointer;color:#0066cc;font-weight:600}td{vertical-align:top}.act{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:26px}.act input{width:120px}
.k{display:flex;flex-wrap:wrap;gap:14px 56px;margin-top:26px}.k b{display:block;font-size:30px;letter-spacing:-1.1px;line-height:1.3}
.c{display:grid;grid-template-columns:repeat(12,1fr);gap:10px;height:250px;margin-top:10px;border-bottom:1px solid #a1a1a8}.c a{display:flex;flex-direction:column;justify-content:flex-end;align-items:center;color:inherit;text-decoration:none;position:relative;border-radius:8px 8px 0 0}.c a:hover{background:#f0f0f3}
.c i{width:min(34px,70%);background:#0066cc;border-radius:4px 4px 0 0;display:block}.c .off i{background:#9cc3ea}.c span{font-size:13px;margin-bottom:5px;font-variant-numeric:tabular-nums;white-space:nowrap}.c em{display:none;position:absolute;bottom:100%;left:50%;transform:translateX(-50%);background:#1d1d1f;color:#fff;font-style:normal;font-size:13px;line-height:1.5;padding:9px 12px;border-radius:8px;white-space:nowrap;z-index:2}.c a:hover em,.c a:focus em{display:block}
.x{display:grid;grid-template-columns:repeat(12,1fr);gap:10px;text-align:center;font-size:13px;color:#6e6e73;padding-top:7px}.bar{height:8px;background:#0066cc;border-radius:0 4px 4px 0;min-width:2px;margin-top:8px}
@media(max-width:640px){.big{font-size:42px}.sheet{padding:20px}.f{grid-template-columns:1fr;gap:4px}.f input{margin-bottom:10px}.c,.x{gap:4px}.c span{font-size:10px}}"""


class App:
    def __init__(self, opener=None):
        self.sid, self.tokens, self.jobs, self.lock = secrets.token_urlsafe(32), {}, {}, threading.Lock()
        self.last, self.opener = time.time(), opener or self.browser
        app = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self): app.serve(self, None)

            def do_POST(self):
                size = int(self.headers.get("Content-Length") or 0)
                if size > 5_000_000:
                    return self.send_error(413)
                app.serve(self, self.rfile.read(size).decode("utf-8", "replace"))

            def log_message(self, *a): pass
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.httpd.server_port}"

    # ----- 접속 확인 -----
    @staticmethod
    def browser(url):
        if sys.platform == "darwin":
            subprocess.run(["open", url], check=False)
        else:
            webbrowser.open(url)

    def show(self, path):
        """한 번만 쓸 수 있는 주소로 연다. 다른 프로그램이 승인 창에 들어오지 못하게 한다."""
        token = secrets.token_urlsafe(32)
        self.tokens[token] = path
        self.opener(f"http://{self.host}/open?t={token}")

    def serve(self, h, body):
        self.last = time.time()
        url = urllib.parse.urlsplit(h.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        if h.headers.get("Host") != self.host:
            return self.reply(h, 403, "허용되지 않은 접속입니다.")
        if body is None and url.path == "/open":
            path = self.tokens.pop(q.get("t", ""), None)
            if path is None:
                return self.reply(h, 403, self.page("창을 다시 열어 주세요", "<h1>창을 다시 열어 주세요</h1><p>이미 쓴 주소입니다. 클로드에게 다시 말하면 새 창이 열립니다.</p>"))
            return self.reply(h, 303, "", {"Location": path, "Set-Cookie": f"giftbox={self.sid}; HttpOnly; SameSite=Strict; Path=/"})
        cookie = re.search(r"(?:^|; )giftbox=([^;]+)", h.headers.get("Cookie") or "")
        if not cookie or not hmac.compare_digest(cookie[1].encode(), self.sid.encode()):
            return self.reply(h, 403, self.page("창을 다시 열어 주세요", "<h1>창을 다시 열어 주세요</h1><p>승인 창이 꺼졌다가 켜졌습니다. 클로드에게 다시 말하면 새 창이 열립니다.</p>"))
        if body is not None and h.headers.get("Origin") != f"http://{self.host}":
            return self.reply(h, 403, "허용되지 않은 접속입니다.")
        try:
            nonce = secrets.token_urlsafe(16)
            out = self.route(url.path, q, None if body is None else urllib.parse.parse_qs(body, keep_blank_values=True), nonce)
        except box.Problem as x:
            out = self.page("확인해 주세요", f"<h1>확인해 주세요</h1><p class=err>{e(x)}</p><p><a class='b o' href=/setup>설정 열기</a></p>")
        except Exception as x:
            return self.reply(h, 500, self.page("오류", f"<h1>처리하지 못했습니다</h1><p>오류 종류: {e(type(x).__name__)}</p>"))
        if out is None:
            return self.reply(h, 404, "없는 화면입니다.")
        if out.startswith("/"):
            return self.reply(h, 303, "", {"Location": out})
        self.reply(h, 200, out, {"Content-Security-Policy": f"default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-{nonce}'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"})

    @staticmethod
    def reply(h, code, text, headers=None):
        data = text.encode()
        h.send_response(code)
        for k, v in {"Content-Type": "text/html; charset=utf-8", "Content-Length": str(len(data)), "Cache-Control": "no-store",
                     "Referrer-Policy": "same-origin", "X-Content-Type-Options": "nosniff", **(headers or {})}.items():
            h.send_header(k, v)
        h.end_headers()
        h.wfile.write(data)

    def route(self, path, q, form, nonce):
        m = re.fullmatch(r"/job/([0-9a-f]{12})", path)
        if m and m[1] in self.jobs:
            return self.approve(m[1], form) if form is not None else self.job_page(m[1], nonce)
        if path == "/setup":
            return self.save_setup(form) if form is not None else self.setup_page(q, nonce)
        if form is None and path in ("/", "/dashboard"):
            return self.dashboard(q)
        if form is None and path == "/report":
            env, period = box.read_config(), q.get("period", "")
            if re.fullmatch(r"20\d\d(-\d\d)?", period):
                return report.html(self.rows(env, period), period, datetime.date.today().isoformat(), nonce, "<p class=no>연습 모드 기록입니다. 실제로 보낸 내역이 아닙니다.</p>" if box.practice(env) else "")

    def page(self, title, body, env=None, refresh=0):
        bar = "<div class=pr>연습 모드입니다. 실제로 보내지 않습니다.</div>" if env and box.practice(env) else ""
        re_ = f"<meta http-equiv=refresh content={refresh}>" if refresh else ""
        return f"<!doctype html><html lang=ko><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>{re_}<title>{e(title)}</title><style>{CSS}</style></head><body>{bar}<main>{body}</main></body></html>"

    # ----- 승인 -----
    def result(self, job):
        n = {s: list(job["done"].values()).count(s) for s in ("성공", "실패", "확인 필요")}
        out = {"상태": job["state"], "보낼 수 있는 인원": len(job["todo"]), "한 명당": job["q"]["price"], **n, "성공 금액": job["q"]["price"] * n["성공"], "이미 처리한 인원": job["skipped"]}
        if job["practice"]:
            out["연습 모드"] = "실제로 보내지 않음"
        return out

    def tell(self, rid):
        box.write_private(box.DESK / "results" / f"{rid}.json", self.result(self.jobs[rid]))

    def job_page(self, rid, nonce):
        job, env = self.jobs[rid], box.read_config()
        q = job["q"]
        left = [p for p in job["todo"] if p["key"] not in job["done"]]
        n = self.result(job)
        head = f"<p class=g>{e(q['event'])}</p><h1>{e(q['name'])}</h1>"
        if job["busy"]:
            return self.page("보내는 중", f"{head}<div class=big>{len(job['done'])} / {job['goal']}명</div><p class=g>보내는 중입니다. 이 창을 닫아도 계속됩니다.</p>", env, 1)
        if job["done"]:
            head += f"<div class=big>{n['성공']}명, {e(n['성공 금액'])}</div><p class=g>{'연습으로 처리했습니다.' if job['practice'] else '보냈습니다.'}</p>"
            if n["실패"] or n["확인 필요"]:
                who = "".join(f"<li>{e(p['name'])} {box.mask(p['phone'])}: {job['done'][p['key']]}" for p in job["todo"] if job["done"].get(p["key"], "성공") != "성공")
                return self.page("멈췄습니다", f"{head}<p class=err>성공하지 못한 건이 있어 멈췄습니다. 이미 갔을 수 있으니 다시 보내기 전에 기프티쇼 비즈 발송 내역을 확인하세요.</p><ul>{who}</ul><p><a class=b href=/dashboard>대시보드 보기</a></p>", env)
        if not left or job["state"] == "사람이 취소함":
            msg = "취소했습니다. 아무것도 더 보내지 않습니다." if job["state"] == "사람이 취소함" else "" if job["done"] else "보낼 사람이 없습니다. 같은 선물을 이미 받은 분은 빠집니다."
            return self.page("완료", f"{head}<p>{msg}</p><p><a class=b href=/dashboard>대시보드 보기</a></p>", env)
        on = "" if q["pick"] else "checked"
        rows = "".join(f"<tr><td><label><input type=checkbox name=who value={p['key']} {on}>{e(p['name'])}</label><td class='n g'>{box.mask(p['phone'])}</tr>" for p in left)
        text = lambda p: e(box.fill(q["message"], p)).replace("\n", "<br>")
        more = "<h2>남은 분들께 보내기</h2>" if job["done"] else ""
        body = f"""{head}{more}<form method=post><div class=big id=sum></div><p class=g>한 명당 {e(q['price'])}, 문자로 갑니다. 보낸 뒤에는 되돌리기 어렵습니다.</p>
<div class=sheet><table><tr><th>받는 사람<th class=n>휴대폰</tr>{rows}</table></div>
<div class=sheet><span class=g>문자</span><br><b>{e(q['title'])}</b><br>{text(left[0])}<details><summary>{len(left)}명에게 갈 문자 모두 보기</summary><table>{''.join(f"<tr><td>{e(p['name'])}<td>{text(p)}</tr>" for p in left)}</table></details></div>
<div class=act><label for=n>인원을 입력하면 버튼이 켜집니다</label><input type=text id=n name=count inputmode=numeric autocomplete=off></div>
<div class=act><button id=go name=do value=all disabled>보내기</button><button class=o name=do value=cancel formnovalidate>취소</button></div></form>
<script nonce="{nonce}">const w=[...document.querySelectorAll('[name=who]')],price={q['price']};
const f=()=>{{const k=w.filter(x=>x.checked).length,t=(k*price).toLocaleString('ko-KR')+'원';sum.textContent=k+'명, '+t;go.textContent=k+'명에게 '+t+' 보내기';go.disabled=!k||n.value.trim()!==String(k)}};
w.forEach(x=>x.onchange=f);n.oninput=f;f()</script>"""
        return self.page("선물 승인", body, env)

    def approve(self, rid, form):
        job = self.jobs[rid]
        with self.lock:
            if any(j["busy"] for j in self.jobs.values()):
                raise box.Problem("다른 선물을 보내는 중입니다. 끝난 뒤 다시 눌러 주세요.")
            if form.get("do") != ["all"]:
                job["state"] = "사람이 취소함"
                self.tell(rid)
                return f"/job/{rid}"
            chosen = set(form.get("who", []))
            batch = [p for p in job["todo"] if p["key"] in chosen and p["key"] not in job["done"]]
            if not batch or len(batch) != len(chosen) or form.get("count", [""])[0].strip() != str(len(batch)):
                raise box.Problem("입력한 인원과 고른 사람 수가 다릅니다. 뒤로 가서 다시 확인하세요.")
            env = box.read_config()
            if box.practice(env) != job["practice"]:
                raise box.Problem("승인 창을 연 뒤 연습 모드 설정이 바뀌었습니다. 클로드에게 다시 요청하세요.")
            box.check_limits(env, len(batch), job["q"]["price"] * len(batch))
            job.update(busy=True, goal=len(job["done"]) + len(batch), state="보내는 중")
        self.tell(rid)

        def work():
            try:
                ok = box.send(job["q"], batch, job["done"])
                left = len(job["todo"]) - len(job["done"])
                job["state"] = "성공하지 못한 건이 있어 멈춤" if not ok else "일부 발송 완료, 나머지는 승인 창에서 보낼 수 있음" if left else "발송 완료"
            except Exception as x:
                job["state"] = str(x) if isinstance(x, box.Problem) else f"오류로 멈춤({type(x).__name__})"
            job["busy"] = False
            self.last = time.time()
            self.tell(rid)
        threading.Thread(target=work).start()
        return f"/job/{rid}"

    # ----- 대시보드 -----
    @staticmethod
    def rows(env, period=""):
        return sorted((r for r in box.load_ledger(env).values() if r["시각"].startswith(period)), key=lambda r: r["시각"])

    def dashboard(self, q):
        env, today = box.read_config(), datetime.date.today()
        rows = self.rows(env)
        years = sorted({r["시각"][:4] for r in rows} | {str(today.year)}, reverse=True)
        year = q["year"] if q.get("year") in years else str(today.year)
        month = q["month"] if re.fullmatch(r"0[1-9]|1[0-2]", q.get("month", "")) else ""
        mine = [r for r in rows if r["시각"][:4] == year]
        good = [r for r in mine if r["상태"] == "성공"]
        by = {f"{m:02d}": [0, 0, 0] for m in range(1, 13)}
        for r in good:
            for i, v in enumerate((1, r["정가"], r["금액"])):
                by[r["시각"][5:7]][i] += v
        top = max(v[2] for v in by.values()) or 1
        short = lambda v: f"{v / 10000:.1f}".rstrip("0").rstrip(".") + "만" if v >= 10000 else f"{v:,}"
        bars = "".join(f"<a href='?year={year}&month={'' if m == month else m}' class='{'off' if month and m != month else ''}' aria-label='{int(m)}월 {v[0]}명 지출 {v[2]:,}원'>"
                       + (f"<em>{int(m)}월, {v[0]}명<br>보낸 금액 {e(v[1])}<br>지출 금액 {e(v[2])}</em><span>{short(v[2])}</span>" if v[0] else "")
                       + f"<i style='height:{v[2] / top * 82:.1f}%'></i></a>" for m, v in by.items())
        months = "".join(f"<tr><td>{int(m)}월<td class=n>{v[0]}명<td class=n>{e(v[1])}<td class=n>{e(v[2])}<td class=n>{e(v[1] - v[2])}<td class=n><a href='/report?period={year}-{m}'>내역서</a></tr>" for m, v in by.items() if v[0])
        part = [r for r in mine if not month or r["시각"][5:7] == month]
        pgood = [r for r in part if r["상태"] == "성공"]

        def group(key):
            g = {}
            for r in pgood:
                v = g.setdefault(r[key], [0, 0])
                v[0] += 1
                v[1] += r["금액"]
            hi = max((v[1] for v in g.values()), default=1)
            return "".join(f"<tr><td>{e(k)}<td style='width:34%'><div class=bar style='width:{v[1] / hi * 100:.1f}%'></div><td class=n>{v[0]}명<td class=n>{e(v[1])}</tr>" for k, v in sorted(g.items(), key=lambda x: -x[1][1]))
        bad = [r for r in part if r["상태"] != "성공"]
        name, period = (f"{year}년 {int(month)}월", f"{year}-{month}") if month else (f"{year}년", year)
        face, paid = sum(r["정가"] for r in pgood), sum(r["금액"] for r in pgood)
        links = " ".join(f"<a href='?year={y}'>{y}년</a>" for y in years if y != year)
        detail = "".join(f"<tr><td>{r['시각'][:16].replace('T', ' ')}<td>{e(r['이름'])}<td>{r['번호']}<td>{e(r['상품'])}<td class=n>{e(r['금액'])}<td class='{'' if r['상태'] == '성공' else 'err'}'>{r['상태']}</tr>" for r in reversed(part))
        empty = "" if mine else "<div class=sheet>아직 보낸 선물이 없습니다. 클로드에게 “1월 생일자에게 선물 보내 줘”라고 말해 보세요.</div>"
        body = f"""<h1>기프티콘 지출 대시보드</h1><p class=g>{name} {links}</p>
<div class=k><div>지출 금액<b>{e(paid)}</b></div><div>보낸 금액(정가)<b>{e(face)}</b></div><div>할인받은 금액<b>{e(face - paid)}</b></div><div>받은 사람<b>{len(pgood)}명</b></div></div>
{f"<p class=err>성공하지 못했거나 확인이 필요한 {len(bad)}건은 금액에서 뺐습니다.</p>" if bad else ""}{empty}"""
        if mine:
            body += f"""<div class=act><a class=b href="/report?period={period}">엑셀·PDF로 저장</a>{f'<a class="b o" href="?year={year}">1년 전체 보기</a>' if month else ''}</div>
<h2>월별 지출 금액</h2><div class=sheet><div class=c>{bars}</div><div class=x>{''.join(f'<div>{m}월</div>' for m in range(1, 13))}</div></div>
<h2>월별 정리</h2><div class="sheet w"><table><tr><th>월<th class=n>인원<th class=n>보낸 금액<th class=n>지출 금액<th class=n>할인<th></tr>{months}</table></div>
<h2>{name} 행사별 지출</h2><div class=sheet><table>{group('행사')}</table></div><h2>{name} 상품별 지출</h2><div class=sheet><table>{group('상품')}</table></div>
<h2>{name} 보낸 내역</h2><div class="sheet w"><table><tr><th>시각<th>받는 사람<th>휴대폰<th>상품<th class=n>지출 금액<th>결과</tr>{detail}</table></div>"""
        return self.page("기프티콘 지출 대시보드", body + "<p class=act><a href=/setup>설정</a></p>", env)

    # ----- 설정 -----
    def setup_page(self, q, nonce):
        env = box.read_config()
        labels = dict(zip(box.KEYS + FIELDS, ["인증 Key", "Token Key", "기프티쇼 비즈 아이디", "보내는 전화번호", "이름 칸 제목", "휴대폰 칸 제목", "날짜 칸 제목", "한 번에 보낼 인원 한도", "한 번에 보낼 금액 한도"]))
        secret = "".join(f"<label for={k}>{labels[k]}</label><input id={k} name={k} type={'password' if 'AUTH' in k else 'text'} autocomplete=off placeholder='{'저장됨. 바꿀 때만 입력' if env.get(k) else ''}'>" for k in box.KEYS)
        plain = "".join(f"<label for={k}>{labels[k]}</label><input id={k} name={k} type=text value='{e(env.get(k, ''))}'>" for k in FIELDS)
        body = f"""<h1>기프티콘 설정</h1><p class=g>여기 적은 내용은 내 컴퓨터에만 저장되고 클로드에게 보내지 않습니다.</p>{'<p><b>저장했습니다.</b> 클로드에게 다시 말해 주세요.</p>' if q.get('ok') else ''}
<form method=post><h2>직원 명단</h2><div class=sheet><p>엑셀이나 인사 프로그램에서 CSV로 내려받은 파일을 고르세요. 첫 줄에는 칸 제목이 있어야 합니다.</p><input type=file id=file accept=.csv><p id=fn class=g></p><textarea name=csv hidden></textarea></div>
<div class=sheet><div class=f>{plain}</div></div>
<h2>기프티쇼 비즈 API</h2><div class=sheet><div class=f>{secret}</div><p><label><input type=checkbox name=GIFT_PRACTICE value=1 {'checked' if box.practice(env) else ''}>연습 모드: 실제로 보내지 않고 화면만 확인하기</label></p></div>
<div class=act><button>저장</button></div></form>
<script nonce="{nonce}">file.onchange=async()=>{{const b=await file.files[0].arrayBuffer();let t;try{{t=new TextDecoder('utf-8',{{fatal:true}}).decode(b)}}catch{{t=new TextDecoder('euc-kr').decode(b)}}document.querySelector('[name=csv]').value=t;fn.textContent=file.files[0].name+' 파일을 저장합니다.'}}</script>"""
        return self.page("기프티콘 설정", body, env)

    def save_setup(self, form):
        env = box.read_config()
        for k in box.KEYS + FIELDS:
            v = form.get(k, [""])[0].strip()
            if v:
                if len(v) > 300 or not v.isprintable():
                    raise box.Problem("설정 값에 쓸 수 없는 글자가 있습니다.")
                env[k] = v
        for k in FIELDS[3:]:
            box.number(env, k, 0)
        env["GIFT_PRACTICE"] = "1" if form.get("GIFT_PRACTICE") == ["1"] else "0"
        csv = form.get("csv", [""])[0]
        if csv.strip():
            env["GIFT_SOURCE"], env["GIFT_CSV"] = "csv", ""
            box.write_text(box.BOX / "people" / "명단.csv", csv)
        box.write_text(box.BOX / "config.env", "".join(f"{k}={v}\n" for k, v in env.items()))
        return "/setup?ok=1"

    # ----- 클로드의 요청 -----
    def take(self, path):
        rid = path.stem
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, encoding="utf-8") as f:
                raw = json.loads(f.read(10000))
        except (OSError, ValueError):
            raw = None
        path.unlink()  # 한 번 읽은 요청은 다시 처리하지 않는다
        if not re.fullmatch(r"[0-9a-f]{12}", rid) or path.suffix != ".json" or rid in self.jobs:
            return
        self.last = time.time()
        try:
            q = box.parse(raw)
            if q["action"] == "dashboard":
                env = box.read_config()
                good = [r for r in self.rows(env, str(datetime.date.today().year)) if r["상태"] == "성공"]
                self.show("/dashboard")
                out = {"상태": "사용자 화면에 대시보드를 열었음", "올해 인원": len(good), "올해 보낸 금액": sum(r["정가"] for r in good), "올해 지출 금액": sum(r["금액"] for r in good)}
                if box.practice(env):
                    out["연습 모드"] = "실제 지출이 아님"
            elif q["action"] == "count":
                who, bad, names = box.people(box.read_config(), q["month"])
                out = {"상태": "확인 완료", "인원": len(who), "고칠 줄": bad, "문자에 쓸 수 있는 변수": names}
            else:
                todo, skipped = box.prepare(q)
                job = self.jobs[rid] = {"q": q, "todo": todo, "skipped": skipped, "done": {}, "busy": False, "goal": 0, "practice": box.practice(box.read_config()),
                                        "state": "승인 창에서 승인을 기다리는 중" if todo else "보낼 사람 없음"}
                out = self.result(job)
                if todo:
                    self.show(f"/job/{rid}")
        except box.Problem as x:
            out = {"상태": "멈춤", "이유": str(x)}
            if "API 키" in str(x) or "명단" in str(x):
                self.show("/setup")
        except Exception as x:
            out = {"상태": "멈춤", "이유": f"보관함 오류({type(x).__name__})"}
        box.write_private(box.DESK / "results" / path.name, out)

    def poll(self):
        for path in sorted((box.DESK / "requests").iterdir()):
            if path.is_dir() and not path.is_symlink():
                continue
            self.take(path)


def main():
    if os.environ.get("CLAUDECODE"):
        sys.exit("승인 창은 클로드가 직접 켤 수 없습니다. 요청서를 넣으면 컴퓨터가 켭니다.")
    app = App()
    threading.Thread(target=app.httpd.serve_forever, daemon=True).start()
    if "--open" in sys.argv:
        app.show("/dashboard")
    while time.time() - app.last < IDLE or any(j["busy"] for j in app.jobs.values()):
        app.poll()
        time.sleep(0.5)


if __name__ == "__main__":
    main()
