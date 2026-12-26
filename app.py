"""واجهة المشروع: python app.py"""
import importlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from importlib.util import find_spec
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)  # شغال كبرنامج مستقل (PyInstaller)
HERE = Path(sys.executable if FROZEN else __file__).resolve().parent
WIN = os.name == "nt"
# يمنع ويندوز من فتح شباك cmd لكل أمر (وعلى لينكس مالوش تأثير)
NO_WINDOW = subprocess.CREATE_NO_WINDOW if WIN else 0


def clean_env():
    """البرنامج المستقل بيغير مكتبات النظام، فبنرجعها قبل ما نشغل node و npm."""
    env = dict(os.environ)
    if FROZEN and sys.platform == "linux":
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        env.pop("LD_LIBRARY_PATH", None)
        if original:
            env["LD_LIBRARY_PATH"] = original
    return env


# البرنامج المستقل بيستخدم بايثون العادي اللي على الجهاز لمكتبة الصوت
PYTHON = (shutil.which("python" if WIN else "python3") or "python3") if FROZEN else sys.executable


def has_whisper():
    if not FROZEN:
        return find_spec("faster_whisper") is not None
    check = "import importlib.util as u, sys; sys.exit(u.find_spec('faster_whisper') is None)"
    try:
        return subprocess.run([PYTHON, "-c", check], env=clean_env(), capture_output=True,
                              creationflags=NO_WINDOW).returncode == 0
    except OSError:
        return False


MODEL_URL = "https://huggingface.co/Systran/faster-whisper-small/resolve/main/"
MODEL_FILES = ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin")  # الكبير في الآخر


def has_model():
    if all((HERE / "model" / f).is_file() for f in MODEL_FILES):
        return True
    # لو اتنزل قبل كده في كاش Hugging Face
    cache = Path.home() / ".cache/huggingface/hub/models--Systran--faster-whisper-small/snapshots"
    return any(all((s / f).is_file() for f in MODEL_FILES) for s in cache.glob("*"))


def fetch(url, target, progress):
    """تنزيل بيكمل من مكان ما وقف، وبيبلغ بالبايتات."""
    part = target.with_name(target.name + ".part")
    done = part.stat().st_size if part.exists() else 0
    request = urllib.request.Request(url, headers={"Range": f"bytes={done}-"} if done else {})
    try:
        response = urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as error:
        if error.code != 416:
            raise
        part.unlink()
        return fetch(url, target, progress)
    with response:
        if response.status != 206:
            done = 0
        total = done + int(response.headers.get("Content-Length", 0))
        with open(part, "ab" if done else "wb") as file:
            while chunk := response.read(256 * 1024):
                file.write(chunk)
                done += len(chunk)
                progress(done, total)
    if total and done < total:
        raise OSError("connection lost")
    part.replace(target)


def pip_has_raw_progress():
    """--progress-bar raw موجود من pip 24.1"""
    out = subprocess.run([PYTHON, "-m", "pip", "--version"], capture_output=True, text=True,
                         env=clean_env(), creationflags=NO_WINDOW).stdout
    found = re.match(r"pip (\d+)\.(\d+)", out)
    return bool(found) and (int(found[1]), int(found[2])) >= (24, 1)


def bootstrap():
    """أول مرة: يعمل .venv وينزل pywebview ويشغل نفسه من جواها."""
    if find_spec("webview"):
        return
    venv = HERE / ".venv"
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        subprocess.check_call([sys.executable, "-m", "venv", str(venv)])
    if subprocess.run([str(python), "-c", "import webview"], capture_output=True).returncode:
        package = "pywebview[qt]" if sys.platform == "linux" else "pywebview"
        subprocess.check_call([str(python), "-m", "pip", "install", package])
    sys.exit(subprocess.call([str(python), str(HERE / "app.py")]))


bootstrap()
import webview

LINKS = {"python": "https://www.python.org/downloads/", "node": "https://nodejs.org/en/download"}
if WIN:  # عشان الريفرش يشوف Node اللي لسه متسطب
    os.environ["PATH"] += os.pathsep + r"C:\Program Files\nodejs"


def spawn(cmd):
    env = {**clean_env(), "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    return subprocess.Popen(cmd, cwd=HERE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", start_new_session=not WIN, creationflags=NO_WINDOW)


def kill(proc):
    if not proc or proc.poll() is not None:
        return
    if WIN:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=NO_WINDOW)
    else:
        os.killpg(proc.pid, signal.SIGTERM)


def node_version():
    node = shutil.which("node")
    if not node:
        return None
    return subprocess.run([node, "-v"], capture_output=True, text=True, env=clean_env(),
                          creationflags=NO_WINDOW).stdout.strip() or None


def move_timing():
    """ينقل ملفات التوقيت من النسخة اللي فاتت لمجلد timing."""
    (HERE / "timing").mkdir(exist_ok=True)
    for path in (HERE / "json").glob("*.timing.json"):
        path.replace(HERE / "timing" / path.name.replace(".timing.json", ".json"))


def tidy():
    """يظبط الملفات المنقولة باليد: مكان visuals.jsx ومسارها جوه التصاميم."""
    target = HERE / "tools/visuals.jsx"
    for stray in (HERE / "designs/visuals.jsx", HERE / "visuals.jsx"):
        if stray.exists() and not target.exists():
            stray.replace(target)
    for path in (HERE / "designs").rglob("*.jsx"):
        text = path.read_text(encoding="utf-8")
        fixed = re.sub(r"(['\"])(\./|\.\./tools/)visuals(\.jsx)?\1", "'@tools/visuals'", text)
        if fixed != text:
            path.write_text(fixed, encoding="utf-8")


def broken():
    """ملف بينادي ملف تاني مش موجود."""
    problems = []
    for path in [*(HERE / "designs").rglob("*.jsx"), *(HERE / "tools").rglob("*.js*")]:
        for name in re.findall(r"""^\s*import[^'"\n]*['"]((?:\.{1,2}|@tools)/[^'"]+)['"]""", path.read_text(encoding="utf-8"), re.M):
            target = HERE / "tools" / name[7:] if name.startswith("@tools/") else path.parent / name
            if not any(Path(f"{target}{end}").is_file() for end in ("", ".js", ".jsx", ".json", "/index.js", "/index.jsx")):
                problems.append(f"{path.parent.name}/{path.name} ← {name}")
    return problems


def designs():
    return sorted(p.stem for p in (HERE / "designs").rglob("*.jsx"))


def files(folder):
    """كل ملفات الكود جوه المجلد وأي مجلدات تحته."""
    root = HERE / folder
    return [{"name": p.stem, "folder": p.parent.relative_to(HERE).as_posix(), "tall": p.stem.endswith("reel")}
            for p in sorted(root.rglob("*.js*")) if p.suffix in (".js", ".jsx")]


def special(name):
    return name.endswith("reel") or name == "montage"


def designs_for(data):
    """نفس منطق index.jsx"""
    all_names = designs()
    wanted = data.get("design")
    if not wanted and data.get("reel"):
        wanted = f"{data['reel']}reel"
        wanted = wanted if wanted in all_names else "reel"
    if not wanted and data.get("montage"):
        wanted = "montage"
    if wanted:
        return [wanted] if wanted in all_names else []
    return [n for n in all_names if not special(n)]


def lectures():
    rows = []
    for path in sorted((HERE / "json").glob("*.json")):
        name = path.stem
        options, missing = [], ""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            options = designs_for(data)
            if not options:
                wanted = data.get("design") or (f"{data['reel']}reel" if data.get("reel") else "montage" if data.get("montage") else "")
                missing = f"{wanted or '*'}.jsx"
        except Exception:
            missing = f"{name}.json ⚠"
        audio = any((HERE / f"audio/{name}.{e}").exists() for e in ("wav", "mp3", "m4a"))
        audio = audio or any((HERE / "audio").glob(f"{name}-part*"))
        rows.append({"name": name, "audio": audio, "timing": (HERE / f"timing/{name}.json").exists(),
                     "designs": options, "missing": missing})
    return rows


class Api:
    def __init__(self):
        self._log, self._busy, self._job, self._studio = [], None, None, None
        self._lang = "ar"
        self._runs, self._result, self._start = 0, None, 0
        self._percent, self._detail = None, ""

    def set_lang(self, lang):
        self._lang = "en" if lang == "en" else "ar"
        os.environ["APP_LANG"] = self._lang

    def _t(self, ar, en):
        return en if self._lang == "en" else ar

    def state(self):
        importlib.invalidate_caches()
        tidy()
        node = node_version()
        out = sorted((HERE / "out").glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        return {
            "python": sys.version.split()[0],
            "python_ok": sys.version_info >= (3, 9),
            "node": node,
            "node_ok": bool(node) and int(node.lstrip("v").split(".")[0]) >= 18 and bool(shutil.which("npm")),
            "modules_ok": all((HERE / f"node_modules/{m}/package.json").exists() for m in ("remotion", "@remotion/cli")),
            "whisper_ok": has_whisper(),
            "model_ok": has_model(),
            "broken": broken(),
            "designs": files("designs"), "tools": files("tools"),
            "lectures": lectures(),
            "videos": [{"name": p.name, "size": f"{p.stat().st_size / 1e6:.1f} MB"} for p in out],
        }

    def poll(self):
        return {"percent": self._percent, "detail": self._detail, "busy": self._t(*self._busy) if self._busy else None, "runs": self._runs, "ok": self._result,
                "seconds": int(time.time() - self._start),"log": "".join(self._t(*line) if isinstance(line, tuple) else line for line in self._log[-200:]),
                "studio": bool(self._studio) and self._studio.poll() is None}

    def _progress(self, done, total):
        self._percent = done * 100 / total if total else None
        self._detail = f"{done / 1e6:.1f} / {total / 1e6:.1f} MB"

    def _task(self, title, job):
        if self._busy:
            return
        self._busy, self._log = title, [(f"{title[0]}...\n", f"{title[1]}...\n")]
        self._runs += 1
        self._result, self._start = None, time.time()
        self._percent, self._detail = None, ""

        def work():
            try:
                ok = job()
                self._log.append(("\nتمام ✔\n", "\nDone ✔\n") if ok else ("\nحصلت مشكلة ✘ اقرا الرسايل اللي فوق\n", "\nFailed ✘ see the messages above\n"))
            except Exception as error:
                ok = False
                self._log.append(f"\n{error}\n")
            self._result, self._busy = ok, None

        threading.Thread(target=work, daemon=True).start()

    def _run(self, title, cmd):
        def job():
            self._job = spawn(cmd)
            output = self._job.stdout

            def read():
                for line in iter(output.readline, ""):
                    found = re.match(r"Progress (\d+) of (\d+)", line)
                    if found:
                        self._progress(int(found[1]), int(found[2]))
                    elif line.startswith("[") and str(self._log[-1]).startswith("["):
                        self._log[-1] = line  # يحدّث سطر الشريط مكانه
                    else:
                        self._log.append(line)

            reader = threading.Thread(target=read, daemon=True)
            reader.start()
            ok = self._job.wait() == 0
            reader.join(timeout=2)
            return ok

        self._task(title, job)

    def model_download(self):
        def job():
            folder = HERE / "model"
            folder.mkdir(exist_ok=True)
            for name in MODEL_FILES:
                if (folder / name).is_file():
                    continue
                self._log.append(f"{name}\n")
                fetch(MODEL_URL + name, folder / name, self._progress)
            return True

        self._task(("تنزيل موديل الصوت (حوالي 500 ميجا)", "Downloading speech model (about 500 MB)"), job)

    def download(self, name):
        webbrowser.open(LINKS[name])

    def npm_install(self):
        self._run(("تنزيل ملفات Node", "Installing Node packages"), [shutil.which("npm"), "install"])

    def pip_install(self):
        cmd = [PYTHON, "-m", "pip", "install", "-r", "requirements.txt"]
        if pip_has_raw_progress():
            cmd += ["--progress-bar", "raw"]
        self._run(("تنزيل مكتبات بايثون", "Installing Python packages"), cmd)

    def timing(self, name):
        if any(l["name"] == name for l in lectures()):
            self._run((f"ظبط توقيت {name}", f"Timing {name}"), [PYTHON, "timing.py", name])

    def render(self, name, design):
        if not any(l["name"] == name and design in l["designs"] for l in lectures()):
            return
        title = name if design == "classic" else f"{name}-{design}"
        comp = re.sub(r"[^a-zA-Z0-9-]", lambda c: f"-{ord(c[0]):x}-", title)  # نفس safeId في index.jsx
        (HERE / "out").mkdir(exist_ok=True)
        self._run((f"استخراج المقطع {title}", f"Rendering {title}"), [shutil.which("npm"), "run", "render", "--", comp, f"out/{title}.mp4"])

    def studio(self):
        if self._studio and self._studio.poll() is None:
            kill(self._studio)
            return
        self._studio = spawn([shutil.which("npm"), "run", "studio"])
        proc = self._studio

        def drain():
            for line in proc.stdout:
                if not self._busy:
                    self._log.append(line)

        threading.Thread(target=drain, daemon=True).start()

    def open_video(self, name):
        path = HERE / "out" / Path(name).name
        if not path.exists():
            return
        if WIN:
            os.startfile(path)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)], env=clean_env())

    def _close(self):
        kill(self._studio)
        kill(self._job)


if __name__ == "__main__":
    move_timing()
    api = Api()
    window = webview.create_window("AI Video Maker", url=str(Path(getattr(sys, "_MEIPASS", HERE)) / "ui.html"), js_api=api, width=1100, height=800)
    window.events.closed += api._close
    webview.start(private_mode=False)