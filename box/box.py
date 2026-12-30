#!/usr/bin/env python3
"""기프티콘 보관함의 속: 설정, 명단, 발송, 기록. 직원 명단과 API 키는 여기서만 읽는다.

요청서가 들어오면 web.py가 내 컴퓨터에 승인 창을 열고, 사람이 누른 뒤에만 여기 있는 send()를 부른다.
클로드에게는 인원, 금액, 결과만 돌려준다.
"""
import base64, csv, datetime, hashlib, json, os, re, subprocess, tempfile, time
import urllib.error, urllib.parse, urllib.request
from pathlib import Path

BOX = Path.home() / ".giftishow-box"    # 비공개: 설정, 키, 명단, 발송 기록
DESK = Path.home() / ".giftishow-desk"  # 클로드와 주고받는 곳: 개인정보를 쓰지 않는다
API_URL = "https://bizapi.giftishow.com/bizApi/send"
API_CODE, OK_CODE = "0204", "0000"
KEYS = ["GIFTISHOW_AUTH_CODE", "GIFTISHOW_AUTH_TOKEN", "GIFTISHOW_USER_ID", "GIFTISHOW_CALLBACK_NO"]


class Problem(Exception):
    """클로드에게 보여도 되는 설명만 담는다."""


def inside(value, default):
    """보관함 폴더 안의 파일만 쓴다. 밖에 있으면 클로드가 읽을 수 있다."""
    path = (BOX / (value or default)).expanduser().resolve()
    if BOX.resolve() not in path.parents:
        raise Problem("명단과 키 파일은 보관함 폴더 안에 두어야 합니다.")
    return path


def digits(s):
    return re.sub(r"\D", "", str(s or ""))


def mask(p):
    return f"{p[:3]}-****-{p[-4:]}"


def write_text(path, text):
    fd, tmp = tempfile.mkstemp(dir=path.parent)  # 권한 600으로 새로 만든다
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def write_private(path, data):
    write_text(path, json.dumps(data, ensure_ascii=False, indent=1))


def read_config():
    path = BOX / "config.env"
    if not path.exists():
        raise Problem("보관함 설정 파일이 없습니다.")
    env = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip("\"'")
    return env


def number(env, key, default):
    try:
        return int(env.get(key) or default)
    except ValueError:
        raise Problem(f"설정의 {key}는 숫자여야 합니다.")


# ---------- 명단 읽기 ----------

def from_csv(env):
    path = inside(env.get("GIFT_CSV"), "people")
    if path.is_dir():  # 인사 프로그램에서 내려받은 파일 가운데 가장 최근 것
        files = sorted((p for p in path.glob("*.csv") if not p.is_symlink()), key=lambda p: p.stat().st_mtime)
        if not files:
            raise Problem("명단 폴더에 CSV 파일이 없습니다.")
        path = files[-1]
    if not path.exists():
        raise Problem("명단 파일을 찾을 수 없습니다.")
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp949")
    return list(csv.reader(text.splitlines()))


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def from_google(env):
    """비공개 시트를 읽기 전용 서비스 계정으로 읽는다. 시트를 공개하지 않아도 된다."""
    key = json.loads(inside(env.get("GIFT_GOOGLE_KEY"), "google-key.json").read_text())
    now, aud = int(time.time()), "https://oauth2.googleapis.com/token"
    claim = {"iss": key["client_email"], "scope": "https://www.googleapis.com/auth/spreadsheets.readonly",
             "aud": aud, "iat": now, "exp": now + 600}
    head = b64(b'{"alg":"RS256","typ":"JWT"}') + "." + b64(json.dumps(claim).encode())
    fd, pem = tempfile.mkstemp(dir=BOX)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(key["private_key"])
        sign = subprocess.run(["openssl", "dgst", "-sha256", "-sign", pem], input=head.encode(), capture_output=True, check=True).stdout
    finally:
        os.unlink(pem)
    body = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": head + "." + b64(sign)}).encode()
    with urllib.request.urlopen(aud, data=body, timeout=20) as r:
        token = json.load(r)["access_token"]
    url = "https://sheets.googleapis.com/v4/spreadsheets/{}/values/{}".format(
        urllib.parse.quote(env.get("GIFT_SHEET_ID", ""), safe=""), urllib.parse.quote(env.get("GIFT_SHEET_NAME") or "직원명단", safe=""))
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": "Bearer " + token}), timeout=20) as r:
        return json.load(r).get("values", [])


SOURCES = {"csv": from_csv, "google": from_google}


def fill(message, p):
    """문자 양식의 {이름}, {부서} 같은 변수를 그 사람 값으로 바꾼다. 클로드는 양식만 알고 결과는 모른다."""
    return re.sub(r"\{([^{}]+)\}", lambda m: p["vars"][m[1].strip()], message)


def variables(message):
    return {v.strip() for v in re.findall(r"\{([^{}]+)\}", message)}


def people(env, month):
    kind = env.get("GIFT_SOURCE") or "csv"
    if kind not in SOURCES:
        raise Problem("설정의 GIFT_SOURCE는 csv 또는 google이어야 합니다.")
    try:
        rows = SOURCES[kind](env)
    except Problem:
        raise
    except Exception as e:  # 오류 내용에 개인정보나 키가 섞일 수 있어 종류만 알린다
        raise Problem(f"명단을 읽지 못했습니다({type(e).__name__}).")
    head = [str(c).strip() for c in rows[0]] if rows else []
    want = {"name": env.get("GIFT_COL_NAME") or "이름", "phone": env.get("GIFT_COL_PHONE") or "휴대폰"}
    if month:
        want["date"] = env.get("GIFT_COL_DATE") or "생일"
    if any(v not in head for v in want.values()):
        raise Problem("명단 첫 줄에서 설정한 칸 이름을 찾지 못했습니다.")
    at = {k: head.index(v) for k, v in want.items()}
    # 휴대폰을 뺀 모든 칸을 문자 양식의 변수로 쓸 수 있다
    names = [h for h in head if h and h != want["phone"]]
    out, bad, seen = [], [], set()
    for no, r in enumerate(rows[1:], 2):
        if not any(str(c).strip() for c in r):
            continue
        m = None
        get = lambda k: str(r[at[k]]).strip() if at[k] < len(r) else ""
        if month:
            m = re.fullmatch(r"(?:\d{4}\s*[-./년]\s*)?(\d{1,2})\s*[-./월]\s*(\d{1,2})\s*[.일]?", get("date"))
            if not m or not 1 <= int(m[1]) <= 12:
                bad.append(no)
                continue
            if int(m[1]) != month:
                continue
        phone = digits(get("phone"))
        if len(phone) == 10 and phone.startswith("10"):  # 엑셀이 앞자리 0을 지운 경우
            phone = "0" + phone
        if not re.fullmatch(r"010\d{8}", phone) or phone in seen:
            bad.append(no)
            continue
        seen.add(phone)
        v = {h: str(r[i]).strip() if i < len(r) else "" for i, h in enumerate(head) if h in names}
        v["이름"] = get("name")
        if m:
            v.update(월=str(int(m[1])), 일=str(int(m[2])))
        out.append({"name": get("name"), "phone": phone, "vars": v})
    return out, bad, sorted(set(names) | {"이름"} | ({"월", "일"} if month else set()))


# ---------- 요청서 ----------

def text(q, key, size):
    v = q.get(key)
    if not isinstance(v, str) or not v.strip() or len(v) > size or not all(c.isprintable() or c == "\n" for c in v):
        raise Problem(f"요청서의 {key} 값이 올바르지 않습니다.")
    return v.strip()


def parse(q):
    if not isinstance(q, dict) or q.get("action") not in ("count", "send", "dashboard"):
        raise Problem("알 수 없는 요청입니다.")
    month = q.get("month")
    if month is not None and (type(month) is not int or not 1 <= month <= 12):
        raise Problem("요청서의 month 값이 올바르지 않습니다.")
    o = {"action": q["action"], "month": month}
    if o["action"] == "send":
        o.update(goods=text(q, "goods", 30), name=text(q, "name", 60), title=text(q, "title", 20), message=text(q, "message", 500))
        if not re.fullmatch(r"[A-Za-z0-9]+", o["goods"]):
            raise Problem("상품 코드가 올바르지 않습니다.")
        if type(q.get("price")) is not int or q["price"] <= 0:
            raise Problem("가격이 올바르지 않습니다.")
        o["price"] = q["price"]
        o["face"] = q.get("face") or q["price"]  # 정가. 없으면 결제가와 같다고 본다
        if type(o["face"]) is not int or o["face"] <= 0:
            raise Problem("정가가 올바르지 않습니다.")
        o["pick"] = q.get("pick") is True
        o["event"] = text(q, "event", 40) if q.get("event") else (f"{datetime.date.today().year}-{month:02d} 생일" if month else "")
        if not o["event"]:
            raise Problem("행사 이름이 필요합니다.")
    return o


# ---------- 발송 ----------

def find(data, key):
    if isinstance(data, dict):
        if isinstance(data.get(key), (str, int)):
            return str(data[key])
        for v in data.values():
            got = find(v, key)
            if got:
                return got
    return ""


def send_one(env, q, p, tr_id):
    if practice(env):
        time.sleep(0.15)
        return "성공", "연습"
    msg = fill(q["message"], p)
    body = urllib.parse.urlencode({
        "api_code": API_CODE, "custom_auth_code": env["GIFTISHOW_AUTH_CODE"], "custom_auth_token": env["GIFTISHOW_AUTH_TOKEN"],
        "dev_yn": "N", "user_id": env["GIFTISHOW_USER_ID"], "goods_code": q["goods"], "tr_id": tr_id, "phone_no": p["phone"],
        "callback_no": digits(env["GIFTISHOW_CALLBACK_NO"]), "mms_title": q["title"], "mms_msg": msg, "gubun": "N"}).encode()
    try:
        with urllib.request.urlopen(API_URL, data=body, timeout=20) as r:
            res = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError):
        return "확인 필요", ""
    code, order = find(res, "code"), find(res, "orderNo")
    if code == OK_CODE and order:
        return "성공", order
    return ("실패", code) if code and code != OK_CODE else ("확인 필요", "")


def practice(env):
    """연습 모드에서는 아무것도 보내지 않고 기록도 따로 둔다."""
    return env.get("GIFT_PRACTICE") == "1"


def ledger_path(env):
    return BOX / ("ledger-practice.json" if practice(env) else "ledger.json")


def load_ledger(env):
    path = ledger_path(env)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def prepare(q):
    """보낼 사람을 정한다. 돈이 나가는 일은 아직 하지 않는다."""
    env = read_config()
    if not practice(env) and any(not env.get(k) for k in KEYS):
        raise Problem("API 키가 아직 없습니다. 사용자 화면에 설정 창을 열었습니다.")
    who, bad, names = people(env, q["month"])
    if bad:
        raise Problem("명단에 고칠 줄이 있습니다: " + ", ".join(map(str, bad)) + "번째 줄")
    used = variables(q["message"])
    if used - set(names):
        raise Problem("명단에 없는 변수입니다: " + ", ".join(sorted(used - set(names))) + ". 쓸 수 있는 변수: " + ", ".join(names))
    blank = sum(any(not p["vars"].get(v) for v in used) for p in who)
    if blank:
        raise Problem(f"문자에 넣을 칸이 비어 있는 사람이 {blank}명 있습니다. 명단을 채우거나 그 변수를 빼 주세요.")
    ledger = load_ledger(env)
    for p in who:  # 같은 행사, 같은 상품은 한 사람에게 한 번만
        p["key"] = hashlib.sha256("|".join([q["event"], q["goods"], p["phone"]]).encode()).hexdigest()[:20]
    todo = [p for p in who if p["key"] not in ledger]
    return todo, len(who) - len(todo)


def check_limits(env, count, total):
    if count > number(env, "GIFT_MAX_PEOPLE", 50):
        raise Problem(f"{count}명은 정해 둔 인원 한도를 넘습니다.")
    if total > number(env, "GIFT_MAX_TOTAL", 1000000):
        raise Problem(f"{total:,}원은 정해 둔 금액 한도를 넘습니다.")


def send(q, batch, done):
    """승인받은 사람에게 차례로 보낸다. 하나라도 성공하지 못하면 멈추고 False를 돌려준다."""
    env = read_config()
    check_limits(env, len(batch), q["price"] * len(batch))
    ledger = load_ledger(env)
    for p in batch:
        if p["key"] in ledger:
            continue
        # 먼저 기록하고 보낸다. 중간에 꺼져도 같은 사람에게 두 번 가지 않는다.
        row = ledger[p["key"]] = {
            "상태": "확인 필요", "시각": datetime.datetime.now().isoformat(timespec="seconds"), "행사": q["event"], "이름": p["name"],
            "번호": mask(p["phone"]), "상품": q["name"], "상품코드": q["goods"], "정가": q["face"], "금액": q["price"]}
        write_private(ledger_path(env), ledger)
        row["상태"], row["메모"] = send_one(env, q, p, "g" + p["key"])
        write_private(ledger_path(env), ledger)
        done[p["key"]] = row["상태"]
        if row["상태"] != "성공":
            return False
    return True
