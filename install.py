#!/usr/bin/env python3
"""한 번만 실행한다: python3 install.py / 지울 때: python3 install.py --remove"""
import json, os, plistlib, shutil, subprocess, sys
from pathlib import Path

HERE, HOME = Path(__file__).resolve().parent, Path.home()
BOX, DESK, SKILL = HOME / ".giftishow-box", HOME / ".giftishow-desk", HOME / ".claude/skills/giftishow"
LABEL = "kr.giftishow-skill.box"
PLIST = HOME / f"Library/LaunchAgents/{LABEL}.plist"
UNIT = HOME / ".config/systemd/user"
MAC = sys.platform == "darwin"


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).returncode == 0


def merge(old, new):
    for k, v in new.items():
        if isinstance(v, dict) and isinstance(old.get(k), dict):
            merge(old[k], v)
        elif isinstance(v, list) and isinstance(old.get(k), list):
            old[k] += [x for x in v if x not in old[k]]
        else:
            old[k] = v
    return old


def stop():
    if MAC:
        run("launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}")
    else:
        run("systemctl", "--user", "disable", "--now", "giftishow-box.path")
        run("systemctl", "--user", "stop", "giftishow-box.service")


def main():
    if os.environ.get("CLAUDECODE"):
        sys.exit("설치는 사람이 자기 터미널에서 해야 합니다.")
    stop()
    if "--remove" in sys.argv:
        for p in (PLIST, UNIT / "giftishow-box.path", UNIT / "giftishow-box.service"):
            p.unlink(missing_ok=True)
        shutil.rmtree(SKILL, ignore_errors=True)
        print(f"자동 실행과 스킬을 지웠습니다. 명단과 발송 기록은 {BOX}에 남아 있으니 필요 없으면 직접 지우세요.")
        return
    for d in (BOX, BOX / "people", DESK, DESK / "requests", DESK / "results"):
        if d.is_symlink():
            sys.exit(f"{d}가 다른 곳을 가리킵니다. 확인한 뒤 다시 실행해 주세요.")
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
        d.chmod(0o700)
    for name in ("box.py", "web.py", "report.py"):
        shutil.copy(HERE / "box" / name, BOX / name)
    if not (BOX / "config.env").exists():
        shutil.copy(HERE / "box/config.env", BOX / "config.env")
        shutil.copy(HERE / "box/examples/명단_예시.csv", BOX / "people/명단_예시.csv")
    (BOX / "config.env").chmod(0o600)
    shutil.rmtree(SKILL, ignore_errors=True)
    shutil.copytree(HERE / "skills/giftishow", SKILL)

    cmd = [sys.executable, str(BOX / "web.py")]
    if MAC:  # 요청 폴더에 파일이 생기면 맥이 승인 창을 켠다
        PLIST.parent.mkdir(parents=True, exist_ok=True)
        PLIST.write_bytes(plistlib.dumps({"Label": LABEL, "ProgramArguments": cmd, "QueueDirectories": [str(DESK / "requests")], "ProcessType": "Interactive", "Umask": 0o077}))
        ok = run("launchctl", "bootstrap", f"gui/{os.getuid()}", str(PLIST))
    else:
        UNIT.mkdir(parents=True, exist_ok=True)
        (UNIT / "giftishow-box.service").write_text("[Service]\nUMask=0077\nExecStart=" + " ".join(f'"{c}"' for c in cmd) + "\n")
        (UNIT / "giftishow-box.path").write_text(f"[Path]\nDirectoryNotEmpty={DESK / 'requests'}\n[Install]\nWantedBy=default.target\n")
        run("systemctl", "--user", "daemon-reload")
        ok = run("systemctl", "--user", "enable", "--now", "giftishow-box.path")
    print("자동 실행을 등록했습니다." if ok else f"자동 실행을 등록하지 못했습니다. 쓰기 전에 직접 켜 주세요: python3 {BOX / 'web.py'}")

    settings = HOME / ".claude/settings.json"
    print("\n클로드가 명단 폴더를 열지 못하게 막는 설정을 추가합니다. 클로드 코드의 모든 작업에 샌드박스가 켜집니다.")
    if input("추가할까요? (y/n) ").strip().lower() in ("y", "yes", "ㅛ", "네"):
        old = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
        if settings.exists():
            shutil.copy(settings, settings.with_name("settings.before-giftishow.json"))
        settings.write_text(json.dumps(merge(old, json.loads((HERE / "settings.example.json").read_text())), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("추가했습니다. 원래 설정은 settings.before-giftishow.json에 남겨 두었습니다.")
    else:
        print("건너뛰었습니다. 이 설정이 없으면 클로드가 명단을 읽는 것을 막지 못합니다. settings.example.json을 직접 합쳐 주세요.")
    print("\n끝났습니다. 클로드 코드를 새로 열고 “1월 생일자에게 선물 보내 줘”라고 말해 보세요. 처음에는 연습 모드라 실제로 보내지 않습니다.")


if __name__ == "__main__":
    main()
