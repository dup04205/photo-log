"""Galaxy S25 크기(1080x2340, 420dpi) 에뮬레이터에서 스토어 스크린샷을 찍는다.

GitHub Actions의 Build screenshots 워크플로가 실행한다. 미리 받아 둔 샘플 사진(seed/*.jpg)과
seed.json의 기록을 디버그 빌드의 앱 전용 저장 공간에 넣고, 화면을 차례로 열어 캡처한다.
"""
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

PKG = "com.dup04205.photolog"
OUT = sys.argv[1] if len(sys.argv) > 1 else "shots"
HERE = os.path.dirname(os.path.abspath(__file__))
os.makedirs(OUT, exist_ok=True)


def adb(*args, check=True, capture=False):
    r = subprocess.run(["adb", *args], check=check, capture_output=capture, text=capture)
    return r.stdout if capture else None


def sh(cmd, check=True):
    return adb("shell", cmd, check=check, capture=True)


def shot(name):
    time.sleep(2.5)
    with open(os.path.join(OUT, name), "wb") as f:
        f.write(subprocess.run(["adb", "exec-out", "screencap", "-p"], check=True, capture_output=True).stdout)
    print("saved", name)


def nodes():
    sh("uiautomator dump /sdcard/ui.xml")
    xml = adb("exec-out", "cat", "/sdcard/ui.xml", capture=True)
    return list(ET.fromstring(xml).iter("node"))


def tap(text=None, desc=None, timeout=40):
    # uiautomator dump는 화면이 바쁘면 가끔 실패하므로 실패해도 다시 시도한다
    end = time.time() + timeout
    last = []
    while time.time() < end:
        try:
            last = nodes()
        except Exception as e:
            print("dump retry:", str(e)[:120])
            time.sleep(2)
            continue
        for n in last:
            if (text and n.get("text") == text) or (desc and n.get("content-desc") == desc):
                x1, y1, x2, y2 = map(int, re.findall(r"\d+", n.get("bounds")))
                sh(f"input tap {(x1 + x2) // 2} {(y1 + y2) // 2}")
                time.sleep(1.5)
                return
        time.sleep(2)
    shot(f"fail-{text or desc}.png")
    print("visible:", [(n.get("text"), n.get("content-desc")) for n in last if n.get("text") or n.get("content-desc")])
    raise SystemExit(f"not found: text={text} desc={desc}")


def launch():
    sh(f"am force-stop {PKG}")
    sh(f"am start -W -n {PKG}/.MainActivity")
    time.sleep(4)


# ---- 기기 설정: 갤럭시 S25 화면, 깔끔한 상태 표시줄 ----
sh("wm size 1080x2340")
sh("wm density 420")
sh("settings put global sysui_demo_allowed 1")
for c in [
    "-e command enter",
    "-e command clock -e hhmm 0941",
    "-e command battery -e level 100 -e plugged false",
    "-e command network -e wifi hide",
    "-e command network -e mobile show -e datatype none -e level 4",
    "-e command notifications -e visible false",
]:
    sh(f"am broadcast -a com.android.systemui.demo {c}")
sh("cmd uimode night no")

# ---- 권한을 미리 허용해 첫 실행 팝업이 뜨지 않게 ----
for p in ["ACCESS_MEDIA_LOCATION", "ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION"]:
    sh(f"pm grant {PKG} android.permission.{p}", check=False)

# ---- 샘플 기록 넣기 ----
launch()
sh(f"am force-stop {PKG}")
seed = json.load(open(os.path.join(HERE, "seed.json"), encoding="utf-8"))
sh("rm -rf /data/local/tmp/seed && mkdir -p /data/local/tmp/seed")
entries = []
base = int(time.time() * 1000)
for i, s in enumerate(seed):
    name = f"PHOTOLOG_{s['date'].replace('-', '')}_{i:02d}.jpg"
    adb("push", os.path.join("seed", f"{s['photo']}.jpg"), f"/data/local/tmp/seed/{name}")
    e = {
        "id": f"seed{i:02d}",
        "uri": f"file:///data/user/0/{PKG}/files/photos/{name}",
        "date": s["date"],
        "note": s["note"],
        "created": base - i * 60000,
    }
    if s["lat"] is not None:
        e["lat"], e["lon"] = s["lat"], s["lon"]
    entries.append(e)
with open("entries.json", "w", encoding="utf-8") as f:
    json.dump(entries, f, ensure_ascii=False)
adb("push", "entries.json", "/data/local/tmp/seed/entries.json")
sh("chmod -R 755 /data/local/tmp/seed")
sh(f"run-as {PKG} mkdir -p files/photos")
sh(f"run-as {PKG} sh -c 'cp /data/local/tmp/seed/*.jpg files/photos/ && cp /data/local/tmp/seed/entries.json files/entries.json'")
print(sh(f"run-as {PKG} ls -la files files/photos"))

# ---- 1. 메인: 날짜 메뉴 + 사진 그리드 ----
launch()
shot("01-main.png")

# ---- 2. 사진 상세: 기록과 장소 ----
tap(desc="2026-11-14 사진")
shot("02-detail.png")

# ---- 3. 공유 편집: 사진 + 기록 카드 ----
tap(text="공유")
tap(text="크기 조절해서 공유")
tap(text="4:5")
tap(text="사진 + 기록 카드")
shot("03-share-card.png")
tap(text="사진 위에 기록")
shot("04-share-overlay.png")

# ---- 4. 다크 모드 ----
sh("cmd uimode night yes")
launch()
shot("05-main-dark.png")
tap(desc="2026-11-28 사진")
shot("06-detail-dark.png")
sh("cmd uimode night no")
