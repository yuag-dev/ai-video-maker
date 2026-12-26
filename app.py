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
import webbrowser
from importlib.util import find_spec
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)  # شغال كبرنامج مستقل (PyInstaller)
HERE = Path(sys.executable if FROZEN else __file__).resolve().parent
WIN = os.name == "nt"


def clean_env():
    """البرنامج المستقل بيغير مكتبات النظام، فبنرجعها قبل ما نشغل node و npm."""
    env = dict(os.environ)
    if FROZEN and sys.platform == "linux":
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        env.pop("LD_LIBRARY_PATH", None)
        if original:
            env["LD_LIBRARY_PATH"] = original
    return env


# البرنامج المستقل مفيهوش بايثون لمكتبة الصوت، فزرار التنزيل بيجهزها في .venv-tools
TOOLS_ENV = HERE / ".venv-tools"
TOOLS_PYTHON = TOOLS_ENV / ("Scripts/python.exe" if WIN else "bin/python")

if FROZEN and sys.argv[1:] == ["--install"]:
    uv = str(Path(sys._MEIPASS) / ("uv.exe" if WIN else "uv"))  # uv متحط جوه البرنامج
    env = clean_env()
    code = subprocess.call([uv, "venv", "--allow-existing", "--python", "3.12", str(TOOLS_ENV)], env=env)
    code = code or subprocess.call([uv, "pip", "install", "--python", str(TOOLS_PYTHON), "-r", str(HERE / "requirements.txt")], env=env)
    sys.exit(code)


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
                            text=True, encoding="utf-8", errors="replace", start_new_session=not WIN)


def kill(proc):
    if not proc or proc.poll() is not None:
        return
    if WIN:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        os.killpg(proc.pid, signal.SIGTERM)


def node_version():
    node = shutil.which("node")
    if not node:
        return None
    return subprocess.run([node, "-v"], capture_output=True, text=True, env=clean_env()).stdout.strip() or None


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
            "whisper_ok": any(TOOLS_ENV.glob("**/site-packages/faster_whisper")) if FROZEN else find_spec("faster_whisper") is not None,
            "broken": broken(),
            "designs": files("designs"), "tools": files("tools"),
            "lectures": lectures(),
            "videos": [{"name": p.name, "size": f"{p.stat().st_size / 1e6:.1f} MB"} for p in out],
        }

    def poll(self):
        return {"busy": self._busy, "runs": self._runs, "ok": self._result,
                "seconds": int(time.time() - self._start),"log": "".join(self._log[-200:]),
                "studio": bool(self._studio) and self._studio.poll() is None}

    def _run(self, title, cmd):
        if self._busy:
            return
        self._busy, self._log = title, [f"{title}...\n"]
        self._runs += 1
        self._result, self._start = None, time.time()

        def work():
            try:
                self._job = spawn(cmd)
                output = self._job.stdout
                reader = threading.Thread(target=lambda: self._log.extend(iter(output.readline, "")), daemon=True)
                reader.start()
                ok = self._job.wait() == 0
                reader.join(timeout=2)
                self._log.append(self._t("\nتمام ✔\n", "\nDone ✔\n") if ok else self._t("\nحصلت مشكلة ✘ اقرا الرسايل اللي فوق\n", "\nFailed ✘ see the messages above\n"))
            except Exception as error:
                self._log.append(f"\n{error}\n")
            else:
                self._result = ok
            self._busy = None

        threading.Thread(target=work, daemon=True).start()

    def download(self, name):
        webbrowser.open(LINKS[name])

    def npm_install(self):
        self._run(self._t("تنزيل ملفات Node", "Installing Node packages"), [shutil.which("npm"), "install"])

    def pip_install(self):
        self._run(self._t("تنزيل مكتبات بايثون", "Installing Python packages"), [sys.executable, "--install"] if FROZEN else [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])

    def timing(self, name):
        if any(l["name"] == name for l in lectures()):
            self._run(self._t("ظبط توقيت ", "Timing ") + name, [str(TOOLS_PYTHON) if FROZEN else sys.executable, "timing.py", name])

    def render(self, name, design):
        if not any(l["name"] == name and design in l["designs"] for l in lectures()):
            return
        title = name if design == "classic" else f"{name}-{design}"
        comp = re.sub(r"[^a-zA-Z0-9-]", lambda c: f"-{ord(c[0]):x}-", title)  # نفس safeId في index.jsx
        (HERE / "out").mkdir(exist_ok=True)
        self._run(self._t("استخراج المقطع ", "Rendering ") + title, [shutil.which("npm"), "run", "render", "--", comp, f"out/{title}.mp4"])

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
    window = webview.create_window("AI Video Maker", url=str(HERE / "ui.html"), js_api=api, width=1100, height=800)
    window.events.closed += api._close
    webview.start(private_mode=False)