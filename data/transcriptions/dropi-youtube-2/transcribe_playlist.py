import yt_dlp
import re
import os
import sys
from datetime import datetime, timedelta

# Force UTF-8 output on Windows
if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

PLAYLIST_URL = "https://www.youtube.com/playlist?list=PLIy3CeDkfCxElC1YRKe-HvopilUMCy3ww"
OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))
LANG = "es"

# Filter: only videos from the last 12 months
TODAY = datetime(2026, 6, 6)
CUTOFF = TODAY - timedelta(days=365)
DATE_AFTER = CUTOFF.strftime("%Y%m%d")   # e.g. "20250606"
print(f"Filtrando videos publicados después del: {CUTOFF.strftime('%d/%m/%Y')}\n")


def clean_vtt(vtt_text):
    """Convert VTT subtitle text to clean plain text without timestamps or duplicates."""
    lines = vtt_text.splitlines()
    seen = []
    result = []
    for line in lines:
        line = line.strip()
        if (not line
                or line.startswith("WEBVTT")
                or line.startswith("Kind:")
                or line.startswith("Language:")
                or re.match(r"^\d{2}:\d{2}:\d{2}", line)
                or re.match(r"^align:", line)
                or re.match(r"^\d+$", line)):
            continue
        line = re.sub(r"<[^>]+>", "", line).strip()
        if line and line not in seen[-3:]:
            result.append(line)
            seen.append(line)
    return " ".join(result)


def get_playlist_entries_with_dates(url):
    """Return list of (video_id, title, upload_date) for all videos, fetching real dates."""
    print("Obteniendo lista de videos (esto puede tardar un momento)...")
    opts = {
        "quiet": True,
        "ignoreerrors": True,
        "extract_flat": False,        # full extraction to get upload_date
        "skip_download": True,
        "writesubtitles": False,
        "no_warnings": True,
        "daterange": yt_dlp.utils.DateRange(DATE_AFTER, None),  # server-side filter
    }
    entries = []
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if not info:
        return entries
    for e in info.get("entries", []):
        if not e:
            continue
        vid_id = e.get("id")
        title = e.get("title", vid_id)
        upload_date = e.get("upload_date")  # "YYYYMMDD" or None
        if not vid_id or title in ("[Private video]", "[Deleted video]"):
            continue
        if upload_date:
            dt = datetime.strptime(upload_date, "%Y%m%d")
            if dt < CUTOFF:
                continue  # too old, skip
        entries.append((vid_id, title, upload_date))
    return entries


def download_subtitle(video_id, title, index, total, upload_date):
    """Download subtitle for a single video and return path to saved .txt."""
    safe_title = re.sub(r'[\\/*?:"<>|]', "_", title)[:80]
    date_str = ""
    if upload_date:
        try:
            date_str = datetime.strptime(upload_date, "%Y%m%d").strftime("%Y-%m-%d") + "_"
        except Exception:
            pass
    out_filename = f"{index:02d}_{date_str}{safe_title}"
    txt_path = os.path.join(OUTPUT_DIR, out_filename + ".txt")

    if os.path.exists(txt_path):
        print(f"  [skip] Ya existe: {os.path.basename(txt_path)}")
        return txt_path

    tmp_base = os.path.join(OUTPUT_DIR, f"_tmp_{video_id}")
    url = f"https://www.youtube.com/watch?v={video_id}"

    opts = {
        "quiet": True,
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": [LANG, f"{LANG}-*", "es-*"],
        "subtitlesformat": "vtt",
        "outtmpl": tmp_base,
        "ignoreerrors": True,
        "no_warnings": True,
    }

    date_display = datetime.strptime(upload_date, "%Y%m%d").strftime("%d/%m/%Y") if upload_date else "fecha desconocida"
    print(f"  [{index}/{total}] {date_display} | {title}")

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception as e:
        print(f"    [error] {e}")
        return None

    # Find downloaded VTT
    vtt_file = None
    for f in os.listdir(OUTPUT_DIR):
        if f.startswith(f"_tmp_{video_id}") and f.endswith(".vtt"):
            vtt_file = os.path.join(OUTPUT_DIR, f)
            break

    if not vtt_file:
        print(f"    [warn] Sin subtítulos disponibles")
        return None

    with open(vtt_file, encoding="utf-8") as f:
        raw = f.read()
    os.remove(vtt_file)

    clean = clean_vtt(raw)
    if not clean.strip():
        print(f"    [warn] Subtítulo vacío tras limpiar")
        return None

    header = f"# {title}\nFecha: {date_display}\nURL: {url}\n\n"
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(header + clean)

    print(f"    [ok] Guardado: {os.path.basename(txt_path)}")
    return txt_path


def main():
    entries = get_playlist_entries_with_dates(PLAYLIST_URL)
    total = len(entries)

    if total == 0:
        print("No se encontraron videos en el último año.")
        return

    print(f"Videos del último año: {total}\n")

    ok, skipped, failed = 0, 0, []

    for i, (vid_id, title, upload_date) in enumerate(entries, 1):
        safe_title = re.sub(r'[\\/*?:"<>|]', "_", title)[:80]
        date_str = ""
        if upload_date:
            try:
                date_str = datetime.strptime(upload_date, "%Y%m%d").strftime("%Y-%m-%d") + "_"
            except Exception:
                pass
        txt_path = os.path.join(OUTPUT_DIR, f"{i:02d}_{date_str}{safe_title}.txt")
        already = os.path.exists(txt_path)
        if already:
            skipped += 1

        try:
            result = download_subtitle(vid_id, title, i, total, upload_date)
        except Exception as e:
            print(f"  [error] {title}: {e}")
            result = None

        if result:
            ok += 1
        elif not already:
            failed.append(f"{title} ({upload_date})")

    print(f"\n=== Resumen ===")
    print(f"  Transcritos:  {ok}")
    print(f"  Ya existían:  {skipped}")
    print(f"  Sin subtít.:  {len(failed)}")
    if failed:
        print("\nSin subtítulos:")
        for t in failed:
            print(f"  - {t}")


if __name__ == "__main__":
    main()
