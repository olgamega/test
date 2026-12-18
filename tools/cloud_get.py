# -*- coding: utf-8 -*-
"""Скачивание материалов курса ДНКР с cloud.mail.ru и извлечение текста.

Режимы:
  python tools/cloud_get.py pdf     - скачать PDF и вытащить текст в materials/text
  python tools/cloud_get.py video   - скачать видео, распознать речь, положить текст
"""
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

TEXT_DIR = "materials/text"
AUDIO_DIR = "materials/audio"

PDFS = [
    ("ErZZ/QjsYAnJAS/Учебник ДНКР 5 класс — копия.pdf", "uchebnik_5_klass"),
    ("ErZZ/QjsYAnJAS/Учебник по ДНКР. 6 класс (уроки 1-5) — копия.pdf", "uchebnik_6_klass"),
    ("ErZZ/QjsYAnJAS/Учебник по ДНКР. 7 класс (уроки 1-4) — копия.pdf", "uchebnik_7_klass"),
    ("ig7y/4gw2ahBLt/1.2.2. От текста к смыслам_ методический потенциал современного учебника по духовн.pdf", "saplina_ot_teksta_k_smyslam"),
    ("uxe1/Km72KnTS9/2.1.4. Духовно-нравственная культура как основа формирования целостного мировоззрения обучающихся (видеолекция).pdf", "saplina_mirovozzrenie"),
    ("uxe1/Km72KnTS9/2.1.7. Ценности-учебник-учитель (презентация).pdf", "bagge_cennosti"),
    ("Vhre/Dct65c5Mh/2.2.2. Подходы и принципы формирования списка героев для школьного предмета «Духовно-н.pdf", "gluharev_geroi"),
    ("Vhre/Dct65c5Mh/2.2.4. Биографический подход как средство трансляции традиционных духовно-нравственных.pdf", "kulberg_biografiya"),
    ("i4nr/JoFY1H3aL/3.1.2. Психологические особенности развития личности и формирования ценностно-мотивационной сферы подростка (презентация).pdf", "saharova_psihologiya"),
    ("sxs2/9LQum5dFv/3.4.2. Методические подходы к оцениванию результатов обучения ДНКР (през.pdf", "nesmelova_ocenivanie"),
]

VIDEOS = {
    "vazhno": "5UAL/8s3QqisNT/ВАЖНО!!!!!.mp4",
    "saplina_struktura_uroka": "8gpB/in8fe2kuu/22416586639905.mp4",
    "saplina_instrumentariy": "pwqe/PoGQee7UY/3.2.2. Методический инструментарий преподавания ДНКР.mp4",
    "nesmelova_ocenivanie": "sxs2/9LQum5dFv/3.4.1. Методические подходы к оцениванию результатов обучения ДНКР (видеолекция).mp4",
    "domuschi_sovest": "uxe1/Km72KnTS9/2.1.9. Представления о совести в светском и религиозном контексте (видеолекция).mp4",
    "saharova_psihologiya": "i4nr/JoFY1H3aL/3.1.1. Психологические особенности развития личности и формирования ценностно-мотивационной сферы подростка (видеолекция).mp4",
    "polikarpova_paragraf": "ig7y/4gw2ahBLt/1.2.3. Логика построения параграфа в учебнике по ДНКР и методические приёмы работы с текстом (видеолекция).mp4",
}


def api(endpoint, **params):
    url = "https://cloud.mail.ru/api/v2/" + endpoint
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "application/json",
                                               "Referer": "https://cloud.mail.ru/"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


_DISP = None


def dispatcher():
    global _DISP
    if _DISP is None:
        _DISP = api("dispatcher")["body"]
    return _DISP


def candidate_urls(weblink):
    h1, h2, name = weblink.split("/", 2)
    enc_name = urllib.parse.quote(name)
    out = []
    for key in ("weblink_view", "weblink_get"):
        for entry in dispatcher().get(key, []):
            out.append("%s%s/%s/%s" % (entry["url"], h1, h2, enc_name))
    return out


def download(weblink, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    last = None
    for url in candidate_urls(weblink):
        try:
            print("GET", url[:160])
            req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                       "Referer": "https://cloud.mail.ru/"})
            with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
                total = 0
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    total += len(chunk)
                    if total % (50 << 20) < (1 << 20):
                        print("  ...", total >> 20, "MB")
            if os.path.getsize(dest) > 1000:
                print("OK", dest, os.path.getsize(dest))
                return dest
        except Exception as e:  # noqa
            last = e
            print("  fail:", e)
    raise RuntimeError("не удалось скачать %s: %s" % (weblink, last))


def pdf_to_text(pdf_path, out_txt):
    import pymupdf
    doc = pymupdf.open(pdf_path)
    parts = []
    for i, page in enumerate(doc, 1):
        parts.append("\n\n===== стр. %d =====\n" % i + page.get_text())
    text = "".join(parts)
    os.makedirs(os.path.dirname(out_txt), exist_ok=True)
    with open(out_txt, "w", encoding="utf-8") as f:
        f.write(text)
    chars = len(text.strip())
    print("TEXT", out_txt, "chars:", chars, "pages:", len(doc))
    return chars


def video_to_text(slug, weblink, model_size="small"):
    video = "/tmp/%s.mp4" % slug
    audio = "/tmp/%s.mp3" % slug
    download(weblink, video)
    print("ffmpeg ...")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video,
                    "-vn", "-ac", "1", "-ar", "16000", "-b:a", "40k", audio], check=True)
    from faster_whisper import WhisperModel
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, info = model.transcribe(audio, language="ru", vad_filter=True,
                                      beam_size=1, condition_on_previous_text=False)
    lines = []
    buf = []
    for seg in segments:
        t = seg.text.strip()
        if not t:
            continue
        buf.append(t)
        if len(buf) >= 12:
            lines.append(" ".join(buf))
            buf = []
    if buf:
        lines.append(" ".join(buf))
    os.makedirs(TEXT_DIR, exist_ok=True)
    out = os.path.join(TEXT_DIR, slug + ".txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write("Расшифровка видеолекции: %s\n\n" % weblink)
        f.write("\n\n".join(lines))
    print("TRANSCRIPT", out, "сегментов:", len(lines), "длительность, с:", info.duration)
    for p in (video, audio):
        try:
            os.remove(p)
        except OSError:
            pass
    return out


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "pdf"
    if mode == "pdf":
        for weblink, slug in PDFS:
            try:
                p = download(weblink, "/tmp/%s.pdf" % slug)
                pdf_to_text(p, os.path.join(TEXT_DIR, slug + ".txt"))
                os.remove(p)
            except Exception as e:  # noqa
                print("ERROR", slug, e)
    elif mode == "video":
        only = sys.argv[2] if len(sys.argv) > 2 else None
        for slug, weblink in VIDEOS.items():
            if only and slug != only:
                continue
            try:
                video_to_text(slug, weblink)
            except Exception as e:  # noqa
                print("ERROR", slug, e)
