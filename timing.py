"""python timing.py NAME  ->  timing/NAME.json"""
import json
import os
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUDIO = HERE / "audio"


def say(ar, en):
    return en if os.environ.get("APP_LANG") == "en" else ar


def clean(text):
    """حروف بس، ونوحد الأشكال اللي بتتكتب بأكتر من طريقة."""
    text = text.lower().translate(str.maketrans("أإآةى", "اااهي"))
    return re.sub(r"[\W_\u064B-\u0652]", "", text)


def align(narrations, words, duration, name):
    """يطابق النص الأصلي على الكلام المسموع ويرجع بداية كل خطوة."""
    original = [clean(n) for n in narrations]
    heard, times = "", []
    for w in words:
        for ch in clean(w.word):
            heard += ch
            times.append(w.start)
    text = "".join(original)
    blocks = SequenceMatcher(None, text, heard, autojunk=False).get_matching_blocks()
    match = sum(b.size for b in blocks) / max(1, len(text))
    if match < 0.4:
        sys.exit(say(f"خطأ: {name} مطابق {match:.0%} بس من الكلام. غالباً ملف غلط أو ناقص.", f"Error: {name} matches only {match:.0%} of the text. Wrong or incomplete file?"))

    starts, position = [0.0], 0
    for i in range(1, len(original)):
        position += len(original[i - 1])
        time = None
        for b in blocks:
            # أول جزء متطابق (3 حروف على الأقل) عند بداية الخطوة أو بعدها
            offset = max(0, position - b.a)
            if b.size - offset >= 3:
                time = float(times[b.b + offset])
                break
        if time is None:
            sys.exit(say(f"خطأ: {name} خلص قبل الكلام ما يخلص. غالباً الصوت مقطوع.", f"Error: {name} ends before the text does."))
        starts.append(round(max(time - 0.15, starts[-1] + 0.1), 2))
    return starts


def find(stem):
    found = [p for ext in ("wav", "mp3", "m4a") if (p := AUDIO / f"{stem}.{ext}").exists()]
    if len(found) > 1:
        sys.exit(say(f"خطأ: فيه أكتر من ملف اسمه {stem}، سيب واحد بس.", f"Error: more than one audio file named {stem}."))
    return found[0] if found else None


def jobs_for(lecture, data):
    """كل ملف صوت ومعاه خطواته. بيتأكد إن كل الملفات موجودة قبل ما يبدأ."""
    scenes = data["scenes"]
    split = data.get("parts")  # مثال: [[1, 7], [8, 14]]
    if find(lecture):
        groups = [(lecture, scenes)]
    elif split:
        if scenes[-1]["scene"] != split[-1][1]:
            sys.exit(say("خطأ: parts مش مغطي كل المشاهد.", "Error: parts does not cover all scenes."))
        groups = [(f"{lecture}-part{n}", [s for s in scenes if a <= s["scene"] <= b])
                  for n, (a, b) in enumerate(split, 1)]
    else:
        groups = [(lecture, scenes)]
    missing = [stem for stem, _ in groups if not find(stem)]
    if missing:
        sys.exit(say("خطأ: ملفات صوت ناقصة: ", "Error: missing audio: ") + ", ".join(missing))
    return [(find(stem), [(sc["scene"], i, st) for sc in part for i, st in enumerate(sc["steps"])])
            for stem, part in groups]


def main():
    if len(sys.argv) != 2:
        sys.exit("python timing.py NAME")
    lecture = sys.argv[1]
    script = HERE / f"json/{lecture}.json"
    if not script.exists():
        sys.exit(say(f"خطأ: مش لاقي {script}", f"Error: {script} not found"))
    data = json.loads(script.read_text(encoding="utf-8"))
    jobs = jobs_for(lecture, data)

    from faster_whisper import WhisperModel
    model = WhisperModel(str(HERE / "model") if (HERE / "model/model.bin").is_file() else "small", device="cpu", compute_type="int8")
    result = []
    for audio, items in jobs:
        segments, info = model.transcribe(str(audio), language=data.get("lang", "ar"), word_timestamps=True)
        words = []
        for segment in segments:
            words += segment.words
            done = min(1, segment.end / info.duration)
            bar = "█" * int(done * 40)
            print(f"\r[{bar:░<40}] {done:4.0%}", end="", flush=True)
        print()
        starts = align([st["narration"] for _, _, st in items], words, info.duration, audio.name)
        result.append({"file": audio.name, "duration": info.duration, "starts": starts,
                       "steps": [[sc, i] for sc, i, _ in items]})

    out = HERE / f"timing/{lecture}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result))
    print(say("تمام:", "Done:"), out)


if __name__ == "__main__":
    main()