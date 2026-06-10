import yt_dlp
import json
import re
import os
import sys

# Force UTF-8 output on Windows to handle emoji in video titles
if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

PLAYLIST_URL = "https://www.youtube.com/playlist?list=PLIy3CeDkfCxE4p-Mu9l3sdkNweK2dHG2J"
OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))
LANG = "es"  # Spanish subtitles first, fallback to auto-generated


def clean_vtt(vtt_text):
    """Convert VTT subtitle text to clean plain text without timestamps or duplicates."""
    lines = vtt_text.splitlines()
    seen = []
    result = []

    for line in lines:
        line = line.strip()
        # Skip header, timestamps, positioning tags, and empty lines
        if (not line
                or line.startswith("WEBVTT")
                or line.startswith("Kind:")
                or line.startswith("Language:")
                or re.match(r"^\d{2}:\d{2}:\d{2}", line)
                or re.match(r"^align:", line)
                or re.match(r"^\d+$", line)):
            continue
        # Remove inline VTT tags like <00:00:00.000><c>text</c>
        line = re.sub(r"<[^>]+>", "", line)
        line = line.strip()
        if line and line not in seen[-3:]:  # deduplicate rolling window
            result.append(line)
            seen.append(line)

    return " ".join(result)


def get_playlist_entries(url):
    """Return list of (video_id, title) for all videos in the playlist."""
    opts = {
        "quiet": True,
        "extract_flat": True,
        "skip_download": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    entries = info.get("entries", [])
    return [(e["id"], e.get("title", e["id"])) for e in entries if e]


def download_subtitle(video_id, title, index, total):
    """Download subtitle for a single video and return clean text."""
    # Skip private/unavailable videos
    if not video_id or title in ("[Private video]", "[Deleted video]", None):
        print(f"  [{index}/{total}] [skip] Video privado/eliminado")
        return None

    safe_title = re.sub(r'[\\/*?:"<>|]', "_", title)[:80]
    out_filename = f"{index:02d}_{safe_title}"
    txt_path = os.path.join(OUTPUT_DIR, out_filename + ".txt")

    if os.path.exists(txt_path):
        print(f"  [skip] Ya existe: {os.path.basename(txt_path)}")
        return txt_path

    tmp_base = os.path.join(OUTPUT_DIR, f"_tmp_{video_id}")

    opts = {
        "quiet": True,
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": [LANG, f"{LANG}-*", "es-*"],
        "subtitlesformat": "vtt",
        "outtmpl": tmp_base,
        "ignoreerrors": True,
    }

    url = f"https://www.youtube.com/watch?v={video_id}"
    print(f"  [{index}/{total}] Descargando subtítulos: {title}")

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception as e:
        print(f"  [error] {title}: {e}")
        return None

    # Find the downloaded VTT file
    vtt_file = None
    for f in os.listdir(OUTPUT_DIR):
        if f.startswith(f"_tmp_{video_id}") and f.endswith(".vtt"):
            vtt_file = os.path.join(OUTPUT_DIR, f)
            break

    if not vtt_file:
        print(f"  [warn] No se encontraron subtítulos para: {title}")
        return None

    with open(vtt_file, encoding="utf-8") as f:
        raw = f.read()

    os.remove(vtt_file)

    clean = clean_vtt(raw)
    if not clean.strip():
        print(f"  [warn] Subtítulo vacío tras limpiar: {title}")
        return None

    # Add header with video metadata
    header = f"# {title}\nURL: {url}\n\n"
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(header + clean)

    print(f"  [ok] Guardado: {os.path.basename(txt_path)}")
    return txt_path


def main():
    print(f"Obteniendo lista de videos de la playlist...")
    entries = get_playlist_entries(PLAYLIST_URL)
    total = len(entries)
    print(f"Total de videos: {total}\n")

    ok, skipped, failed = 0, 0, []

    for i, (vid_id, title) in enumerate(entries, 1):
        safe_title = re.sub(r'[\\/*?:"<>|]', "_", (title or ""))[:80]
        txt_path = os.path.join(OUTPUT_DIR, f"{i:02d}_{safe_title}.txt")
        already_exists = os.path.exists(txt_path)
        if already_exists:
            skipped += 1

        try:
            result = download_subtitle(vid_id, title, i, total)
        except Exception as e:
            print(f"  [error] {title}: {e}")
            result = None

        if result:
            ok += 1
        elif not already_exists and title not in ("[Private video]", "[Deleted video]", None):
            failed.append(title or vid_id)

    print(f"\n=== Resumen ===")
    print(f"  Transcritos:  {ok}")
    print(f"  Ya existían:  {skipped}")
    print(f"  Fallidos:     {len(failed)}")
    if failed:
        print("\nSin subtítulos:")
        for t in failed:
            print(f"  - {t}")


if __name__ == "__main__":
    main()
