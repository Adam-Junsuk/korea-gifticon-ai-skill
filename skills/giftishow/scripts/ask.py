#!/usr/bin/env python3
"""보관함에 요청서를 넣고 인원, 금액, 결과만 받는다. 명단과 키는 읽지 않는다."""
import argparse, json, os, secrets, sys, time
from pathlib import Path

DESK = Path.home() / ".giftishow-desk"
FORMS = DESK / "messages.json"  # 저장한 문자 양식. 변수만 있고 직원 정보는 없다


def forms():
    return json.loads(FORMS.read_text(encoding="utf-8")) if FORMS.exists() else {}


def show(rid, wait):
    path = DESK / "results" / f"{rid}.json"
    end = time.time() + wait
    while not path.exists() and time.time() < end:
        time.sleep(0.3)
    print("요청 번호:", rid)
    if not path.exists():
        print("아직 답이 없습니다. 설치(install.py)를 마쳤는지 확인하세요.")
        return 1
    print(json.dumps(json.loads(path.read_text(encoding="utf-8")), ensure_ascii=False, indent=1))
    return 0


ap = argparse.ArgumentParser(description="기프티콘 보관함에 요청하기")
sub = ap.add_subparsers(dest="action", required=True)
s = sub.add_parser("count", help="인원과 쓸 수 있는 변수 확인")
s.add_argument("--month", type=int, choices=range(1, 13))
s = sub.add_parser("send", help="승인 창 열기")
s.add_argument("--month", type=int, choices=range(1, 13))
s.add_argument("--event", help="생일이 아닐 때 행사 이름")
s.add_argument("--pick", action="store_true", help="받는 사람을 승인 창에서 고르기")
s.add_argument("--goods", required=True, help="상품 코드")
s.add_argument("--name", required=True, help="상품 이름")
s.add_argument("--price", type=int, required=True, help="실제 결제 금액")
s.add_argument("--face", type=int, help="정가")
s.add_argument("--title", help="문자 제목")
s.add_argument("--message", help="문자 내용. {이름} 같은 변수를 쓸 수 있다")
s.add_argument("--form", help="저장한 문자 양식 이름")
s = sub.add_parser("form", help="문자 양식 저장하거나 보기")
s.add_argument("--save", metavar="이름")
s.add_argument("--title")
s.add_argument("--message")
sub.add_parser("dashboard", help="지출 대시보드 열기")
s = sub.add_parser("status", help="발송 결과")
s.add_argument("--id", required=True)
a = ap.parse_args()

if not (DESK / "requests").is_dir():
    sys.exit("아직 설치하지 않았습니다. 사용자가 자기 터미널에서 install.py를 한 번 실행해야 합니다.")
if a.action == "form":
    saved = forms()
    if a.save:
        if not (a.title and a.message):
            sys.exit("--title과 --message를 함께 적어 주세요.")
        saved[a.save] = {"title": a.title, "message": a.message}
        FORMS.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(saved, ensure_ascii=False, indent=1))
    sys.exit()
if a.action == "status":
    if not (len(a.id) == 12 and all(c in "0123456789abcdef" for c in a.id)):
        sys.exit("요청 번호가 올바르지 않습니다.")
    sys.exit(show(a.id, 0))
req = {k: v for k, v in vars(a).items() if v is not None and k != "form"}
if a.action == "send":
    if a.form:
        if a.form not in forms():
            sys.exit("그 이름으로 저장한 양식이 없습니다: " + a.form)
        req = {**req, **{k: v for k, v in forms()[a.form].items() if not req.get(k)}}
    if not (req.get("title") and req.get("message")):
        sys.exit("문자 제목과 내용을 적거나 저장한 양식을 골라 주세요.")
rid = secrets.token_hex(6)
tmp = DESK / f"{rid}.tmp"
tmp.write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
os.replace(tmp, DESK / "requests" / f"{rid}.json")
sys.exit(show(rid, 25))
