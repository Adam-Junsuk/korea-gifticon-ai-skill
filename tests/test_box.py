import base64, csv, datetime, http.client, io, json, os, re, subprocess, sys, tempfile, threading, time, unittest, urllib.parse, zipfile
import xml.dom.minidom
from pathlib import Path
from unittest import mock
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "box"))
import box, web
RID = "0123456789ab"

class T(unittest.TestCase):
    def setUp(self):
        self.h = Path(tempfile.mkdtemp()); box.BOX, box.DESK = self.h/".giftishow-box", self.h/".giftishow-desk"
        for d in (box.BOX/"people", box.DESK/"requests", box.DESK/"results"): d.mkdir(parents=True)
        self.conf(); self.people((R/"box/examples/명단_예시.csv").read_text(encoding="utf-8"))
        self.sent, self.mode, self.urls, self.seen = [], "ok", [], []
        p = mock.patch.object(box.urllib.request, "urlopen", self.api); p.start(); self.addCleanup(p.stop)
        real = box.write_private
        def spy(path, data):
            if box.DESK in path.parents: self.seen.append(json.dumps(data, ensure_ascii=False))
            real(path, data)
        p = mock.patch.object(box, "write_private", spy); p.start(); self.addCleanup(p.stop)
        self.app = web.App(self.urls.append); threading.Thread(target=self.app.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.app.httpd.server_close); self.addCleanup(self.app.httpd.shutdown); self.cookie = ""
    def conf(self, extra="", keys="SECRETKEY"):
        (box.BOX/"config.env").write_text(f"GIFTISHOW_AUTH_CODE={keys}\nGIFTISHOW_AUTH_TOKEN=b==\nGIFTISHOW_USER_ID=c\nGIFTISHOW_CALLBACK_NO=02-123-4567\n"+extra, encoding="utf-8")
    def people(self, t, enc="utf-8"): (box.BOX/"people/a.csv").write_text(t, encoding=enc)
    def api(self, url, data=None, timeout=0):
        self.sent.append(dict(urllib.parse.parse_qsl(data.decode())))
        if self.mode == "drop": raise OSError("x")
        b = {"ok": {"code":"0000","result":{"result":{"orderNo":"1"}}}, "fail": {"code":"E1","message":"01000000001 오류"}, "odd": {"code":"0000"}}[self.mode]
        m = mock.MagicMock(); m.__enter__.return_value.read.return_value = json.dumps(b).encode(); return m
    def q(self, **k): return {**dict(action="send", month=1, goods="G1", name="신세계 상품권 5만원권", price=50000, title="축하", message="{부서} {이름}님 축하합니다"), **k}
    def ask(self, q, rid=RID):
        (box.DESK/f"requests/{rid}.json").write_text(json.dumps(q), encoding="utf-8"); self.app.poll(); return self.res(rid)
    def res(self, rid=RID): return json.loads((box.DESK/f"results/{rid}.json").read_text(encoding="utf-8"))
    def http(self, method, path, body=None, **h):
        c = http.client.HTTPConnection(self.app.host, timeout=5)
        head = {"Cookie": self.cookie, "Origin": "http://"+self.app.host, "Content-Type": "application/x-www-form-urlencoded", **h}
        c.request(method, path, urllib.parse.urlencode(body, True) if body else None, head); r = c.getresponse(); t = r.read().decode(); return r.status, t, r
    def enter(self):
        s, _, r = self.http("GET", urllib.parse.urlsplit(self.urls[-1]).path+"?"+urllib.parse.urlsplit(self.urls[-1]).query)
        self.assertEqual(s, 303); self.cookie = r.getheader("Set-Cookie").split(";")[0]; return r.getheader("Location")
    def keys(self): return re.findall(r"name=who value=([0-9a-f]+)", self.http("GET", f"/job/{RID}")[1])
    def press(self, who, count=None, do="all", rid=RID):
        r = self.http("POST", f"/job/{rid}", {"who": who, "count": len(who) if count is None else count, "do": do})
        end = time.time()+5
        while self.app.jobs[rid]["busy"] and time.time() < end: time.sleep(.02)
        time.sleep(.05); return r

    def test_seven_people(self):
        r = self.ask(self.q()); self.assertEqual((r["상태"], r["보낼 수 있는 인원"]), ("승인 창에서 승인을 기다리는 중", 7)); self.assertEqual(self.sent, [])
        self.assertEqual(self.enter(), f"/job/{RID}"); s, t, _ = self.http("GET", f"/job/{RID}"); self.assertIn("디자인팀 김하나님 축하합니다", t); self.assertIn("인사팀 최네온님", t)
        self.press(self.keys()); r = self.res(); self.assertEqual((r["상태"], r["성공"], r["성공 금액"]), ("발송 완료", 7, 350000))
        self.assertEqual(self.sent[1]["mms_msg"], "개발팀 이두리님 축하합니다"); self.assertTrue(all(len(x["tr_id"]) <= 25 for x in self.sent)); self.assertEqual(len({x["tr_id"] for x in self.sent}), 7)
    def test_nothing_private_reaches_claude(self):
        for i, m in enumerate(("ok", "fail", "drop", "odd")):
            self.mode, rid = m, f"{i:012x}"; self.ask(self.q(event=m), rid); self.enter()
            k = re.findall(r"name=who value=([0-9a-f]+)", self.http("GET", f"/job/{rid}")[1]); self.press(k[:2], rid=rid)
        self.ask({"action":"count","month":1}, "c"*12); self.ask({"action":"dashboard"}, "d"*12); self.assertGreater(len(self.seen), 10)
        for t in self.seen:
            for bad in ("김하나", "이두리", "0001", "01000000001", "SECRETKEY", "디자인팀", "open?t", self.app.sid): self.assertNotIn(bad, t)
    def test_variables(self):
        self.assertEqual(self.ask({"action":"count","month":1})["문자에 쓸 수 있는 변수"], ["부서", "생일", "월", "이름", "일"])
        self.assertIn("명단에 없는 변수입니다: 직급", self.ask(self.q(message="{직급} {이름}"), "1"*12)["이유"])
        self.assertIn("명단에 없는 변수입니다: 휴대폰", self.ask(self.q(message="{휴대폰}"), "2"*12)["이유"])
        self.people("이름,휴대폰,생일,부서\n가,010-0000-0001,1-4,\n"); self.assertIn("1명", self.ask(self.q(), "3"*12)["이유"])
    def test_wrong_count_or_cancel_sends_nothing(self):
        self.ask(self.q()); self.enter(); k = self.keys()
        for who, n in ((k, 6), (k, ""), ([], 0), (k+["f"*20], 8)): self.assertIn("다릅니다", self.press(who, n)[1])
        self.press(k, do="cancel"); self.assertEqual(self.res()["상태"], "사람이 취소함"); self.assertEqual(self.sent, [])
    def test_one_first_then_rest_and_no_double(self):
        self.ask(self.q()); self.enter(); k = self.keys(); self.press(k[:1]); self.assertEqual(self.res()["성공"], 1)
        self.press(self.keys()); self.assertEqual(len(self.sent), 7); self.press(k); self.assertEqual(len(self.sent), 7)
        self.assertEqual(self.ask(self.q(message="다른 문구", price=1), "a"*12)["상태"], "보낼 사람 없음")
    def test_stop_and_never_resend(self):
        for i, (m, s) in enumerate((("fail","실패"),("drop","확인 필요"),("odd","확인 필요"))):
            self.mode, rid, n = m, f"{i:012x}", len(self.sent); self.ask(self.q(event=m), rid); self.enter()
            self.press(re.findall(r"value=([0-9a-f]{20})", self.http("GET", f"/job/{rid}")[1]), rid=rid)
            self.assertEqual((self.res(rid)[s], len(self.sent)-n), (1, 1)); self.assertEqual(self.ask(self.q(event=m), "a"*11+str(i))["이미 처리한 인원"], 1)
    def test_strangers_cannot_approve(self):
        self.ask(self.q()); url = self.urls[-1].split(self.app.host)[1]; self.assertEqual(self.http("GET", f"/job/{RID}")[0], 403)
        self.enter(); self.assertEqual(self.http("GET", url)[0], 403); k = self.keys(); body = {"who": k, "count": 7, "do": "all"}
        self.assertEqual(self.http("POST", f"/job/{RID}", body, Origin="http://evil.example")[0], 403); self.assertEqual(self.http("GET", "/dashboard", Host="evil.example")[0], 403)
        self.assertEqual(self.http("POST", f"/job/{RID}", body, Cookie="giftbox=x")[0], 403); self.assertEqual(self.sent, [])
    def test_pick(self): self.ask(self.q(pick=True, month=None, event="축하")); self.enter(); self.assertNotIn("checked>", self.http("GET", f"/job/{RID}")[1])
    def test_limits_and_bad_requests(self):
        for i, k in enumerate((dict(price=0), dict(price=True), dict(face=-1), dict(goods="../x"), dict(month=13), dict(name="\x1b[2J"), dict(action="read"), dict(message=""))):
            self.assertEqual(self.ask(self.q(**k), f"{i:012x}")["상태"], "멈춤", k)
        self.assertEqual(self.ask([1], "e"*12)["상태"], "멈춤"); self.ask(self.q(price=200000)); self.enter(); self.assertIn("금액 한도", self.press(self.keys())[1]); self.assertEqual(self.sent, [])
    def test_practice_never_calls_api(self):
        self.conf("GIFT_PRACTICE=1\n", keys=""); r = self.ask(self.q()); self.assertIn("연습 모드", r); self.enter(); self.assertIn("실제로 보내지 않습니다", self.http("GET", f"/job/{RID}")[1])
        self.press(self.keys()); self.assertEqual((self.res()["성공"], self.sent), (7, [])); self.assertFalse((box.BOX/"ledger.json").exists())
    def test_no_key_opens_setup(self): self.conf(keys=""); self.assertIn("API 키", self.ask(self.q())["이유"]); self.assertEqual(self.enter(), "/setup")
    def test_setup_saves(self):
        self.ask({"action":"dashboard"}); self.enter(); self.http("POST", "/setup", {"GIFTISHOW_AUTH_CODE":"", "GIFTISHOW_USER_ID":"new", "GIFT_COL_NAME":"성명", "GIFT_COL_PHONE":"연락처", "GIFT_COL_DATE":"생년월일", "csv":"성명,생년월일,연락처\n가,1990년 1월 8일,1011112222\n나,1990.01.09,123\n다,모름,010-1-1\n"})
        env = box.read_config(); self.assertEqual((env["GIFTISHOW_AUTH_CODE"], env["GIFTISHOW_USER_ID"], env["GIFT_PRACTICE"]), ("SECRETKEY", "new", "0")); self.assertEqual((box.BOX/"config.env").stat().st_mode & 0o777, 0o600)
        self.assertNotIn("SECRETKEY", self.http("GET", "/setup")[1]); r = self.ask({"action":"count","month":1}, "b"*12); self.assertEqual((r["인원"], r["고칠 줄"]), (1, [3, 4]))
    def test_dashboard_and_excel(self):
        self.people("이름,휴대폰,생일,부서\n=1+1<b>,010-0000-0001,1-4,가\n이두리,010-0000-0002,1-5,나\n"); self.ask(self.q(face=50000, price=49500)); self.enter(); self.press(self.keys())
        self.mode = "fail"; self.ask(self.q(event="설문"), "a"*12); self.enter(); self.press(re.findall(r"value=([0-9a-f]{20})", self.http("GET", "/job/"+"a"*12)[1])[:1], rid="a"*12)
        y = datetime.date.today(); t = self.http("GET", "/dashboard")[1]
        for want in ("99,000원", "100,000원", "1,000원", "1건은 금액에서"): self.assertIn(want, t)
        self.assertNotIn("<b>,", t); self.assertIn("&lt;b&gt;", t); self.assertEqual(self.http("GET", "/dashboard?year=x&month=99")[0], 200)
        h = self.http("GET", f"/report?period={y:%Y-%m}")[1]; z = zipfile.ZipFile(io.BytesIO(base64.b64decode(re.search(r"base64,([^\"]+)", h)[1])))
        for n in z.namelist(): xml.dom.minidom.parseString(z.read(n))
        x = z.read("xl/worksheets/sheet1.xml").decode(); self.assertIn("=1+1&lt;b&gt;", x); self.assertNotIn("<f>", x); self.assertEqual(self.http("GET", "/report?period=../x")[0], 404)
    def test_list_outside_box_refused(self):
        (self.h/"out.csv").write_text("이름,휴대폰,생일\n", encoding="utf-8"); self.conf(f"GIFT_CSV={self.h}/out.csv\n"); self.assertIn("보관함 폴더 안", self.ask({"action":"count","month":1})["이유"])
    def test_symlinks_not_followed(self):
        v = self.h/"victim"; v.write_text("keep"); (box.DESK/f"results/{RID}.json").symlink_to(v); self.ask({"action":"count","month":1}); self.assertEqual(v.read_text(), "keep")
        (box.DESK/f"requests/{'9'*12}.json").symlink_to(box.BOX/"config.env"); (box.DESK/"requests/junk").write_text("x"); self.app.poll(); self.assertEqual(self.res("9"*12)["상태"], "멈춤"); self.assertEqual(list((box.DESK/"requests").iterdir()), [])
    def test_refuses_claude(self):
        for f in ("box/web.py", "install.py"):
            r = subprocess.run([sys.executable, R/f], env={**os.environ, "CLAUDECODE":"1", "HOME":str(self.h)}, capture_output=True, text=True); self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("giftishow-box", (R/"skills/giftishow/scripts/ask.py").read_text(encoding="utf-8"))
unittest.main()
