#!/usr/bin/env python3
"""Trend scout: ogni giorno cerca i video YouTube che crescono piu' in fretta
sui tuoi temi e le ricerche in tendenza in Italia, poi scrive un rapporto
in Markdown (reports/AAAA-MM-GG.md e reports/latest.md).

Usa solo la libreria standard di Python. Serve una chiave gratuita
YouTube Data API v3 nella variabile d'ambiente YOUTUBE_API_KEY.
Per provare senza chiave: python3 scout.py --demo
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

API = "https://www.googleapis.com/youtube/v3"
HERE = os.path.dirname(os.path.abspath(__file__))


# ---------- rete ----------

def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "trend-scout/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def yt(endpoint, key, **params):
    params["key"] = key
    url = f"{API}/{endpoint}?{urllib.parse.urlencode(params)}"
    try:
        return json.loads(http_get(url))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"YouTube API {endpoint}: HTTP {err.code} {body}") from err


def search_ids(key, query, days, region, lang, n):
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    params = dict(part="snippet", type="video", q=query, order="viewCount",
                  publishedAfter=after, maxResults=n)
    if region:
        params["regionCode"] = region
    if lang:
        params["relevanceLanguage"] = lang
    data = yt("search", key, **params)
    return [i["id"]["videoId"] for i in data.get("items", [])]


def video_details(key, ids):
    out = []
    for i in range(0, len(ids), 50):
        data = yt("videos", key, part="snippet,statistics,contentDetails",
                  id=",".join(ids[i:i + 50]))
        out.extend(data.get("items", []))
    return out


def channel_subs(key, channel_ids):
    subs = {}
    ids = sorted(set(channel_ids))
    for i in range(0, len(ids), 50):
        data = yt("channels", key, part="statistics", id=",".join(ids[i:i + 50]))
        for c in data.get("items", []):
            st = c.get("statistics", {})
            subs[c["id"]] = None if st.get("hiddenSubscriberCount") else int(
                st.get("subscriberCount", 0))
    return subs


def google_trends(geo="IT", n=20):
    raw = http_get(f"https://trends.google.com/trending/rss?geo={geo}")
    root = ET.fromstring(raw)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        traffic = None
        for child in item:
            if child.tag.endswith("approx_traffic"):
                traffic = (child.text or "").strip()
        if title:
            out.append((title, traffic))
    return out[:n]


# ---------- elaborazione ----------

def parse_duration(value):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def build_record(item, subs, now):
    sn = item["snippet"]
    st = item.get("statistics", {})
    cd = item.get("contentDetails", {})
    published = dt.datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
    hours = max((now - published).total_seconds() / 3600, 6)
    views = int(st.get("viewCount", 0))
    sub = subs.get(sn["channelId"])
    return {
        "id": item["id"],
        "title": sn["title"],
        "channel": sn["channelTitle"],
        "views": views,
        "hours": hours,
        "vph": views / hours,
        "subs": sub,
        "ratio": (views / max(sub, 100)) if sub is not None else None,
        "seconds": parse_duration(cd.get("duration")),
        "url": f"https://www.youtube.com/watch?v={item['id']}",
    }


def collect_topic(key, topic, days, per_query):
    ids = []
    for q in topic["queries"]:
        try:
            ids.extend(search_ids(key, q["q"], days, q.get("region"),
                                  q.get("lang"), per_query))
        except RuntimeError as err:
            print(f"  ! ricerca '{q['q']}' fallita: {err}", file=sys.stderr)
    ids = list(dict.fromkeys(ids))
    if not ids:
        return []
    items = video_details(key, ids)
    subs = channel_subs(key, [i["snippet"]["channelId"] for i in items])
    now = dt.datetime.now(dt.timezone.utc)
    return [build_record(i, subs, now) for i in items]


def demo_topic(name):
    base = [
        ("Come creare un header sticky con Divi 5", "WebTutor", 48200, 30, 21000, 612),
        ("Divi 5 vs Elementor: cosa cambia davvero", "Sito Facile", 15100, 14, 900, 48),
        ("Mixare con un vecchio Rane: trucchi", "DJ Retro", 9800, 40, 1500, 55),
        ("Weekend in Salento in 60 secondi", "Puglia Reels", 120400, 20, 8000, 41),
    ]
    now = dt.datetime.now(dt.timezone.utc)
    out = []
    for i, (title, ch, views, hrs, subs, secs) in enumerate(base):
        out.append({
            "id": f"demo{i}", "title": f"[{name}] {title}", "channel": ch,
            "views": views, "hours": float(hrs), "vph": views / hrs,
            "subs": subs, "ratio": views / max(subs, 100), "seconds": secs,
            "url": f"https://www.youtube.com/watch?v=demo{i}",
        })
    _ = now
    return out


# ---------- rapporto ----------

def fmt_num(n):
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(int(n))


def fmt_age(hours):
    return f"{int(hours)}h" if hours < 48 else f"{int(hours // 24)}g"


def fmt_dur(sec):
    return f"{sec // 60}:{sec % 60:02d}"


def esc(text):
    return text.replace("[", "(").replace("]", ")").replace("|", "/")


def line(i, r):
    subs = f" · {fmt_num(r['subs'])} iscritti" if r["subs"] is not None else ""
    return (f"{i}. [{esc(r['title'])}]({r['url']}) — {esc(r['channel'])}{subs} · "
            f"{fmt_num(r['views'])} views · {fmt_age(r['hours'])} fa · "
            f"{fmt_num(r['vph'])} views/ora · {fmt_dur(r['seconds'])}")


def topic_section(name, records, top, small_channel_max):
    out = [f"## {name}", ""]
    if not records:
        return out + ["Nessun risultato oggi.", ""]
    best = sorted(records, key=lambda r: r["vph"], reverse=True)[:top]
    out += ["**Crescono piu' in fretta**", ""]
    out += [line(i, r) for i, r in enumerate(best, 1)]
    outliers = sorted(
        (r for r in records
         if r["ratio"] is not None and r["subs"] is not None
         and r["subs"] <= small_channel_max and r["ratio"] >= 1),
        key=lambda r: r["ratio"], reverse=True)[:3]
    if outliers:
        out += ["", "**Piccoli canali che hanno fatto il botto** (piu' views che iscritti: "
                "il tema funziona anche senza un canale grande)", ""]
        out += [line(i, r) for i, r in enumerate(outliers, 1)]
    shorts = sum(1 for r in best if 0 < r["seconds"] <= 60)
    longs = len(best) - shorts
    out += ["", f"Formato: {shorts} su {len(best)} sono Shorts (60s o meno), "
            f"{longs} {'video lungo' if longs == 1 else 'video lunghi'}.", ""]
    return out


def trends_section(trends, watch):
    out = ["## Ricerche in tendenza in Italia", ""]
    if not trends:
        return out + ["Non disponibili oggi.", ""]
    for title, traffic in trends:
        hit = any(w in title.lower() for w in watch)
        mark = " ← **vicino ai tuoi temi**" if hit else ""
        extra = f" ({traffic})" if traffic else ""
        out.append(f"- {title}{extra}{mark}")
    out.append("")
    return out


def render(date_str, trends, sections, watch):
    lines = [f"# Trend scout — {date_str}", "",
             "Idee, non da copiare: usa questi video per capire cosa funziona "
             "(argomento, formato, titolo) e fai il tuo, con la tua voce.", ""]
    lines += trends_section(trends, watch)
    for sec in sections:
        lines += sec
    return "\n".join(lines).rstrip() + "\n"


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "reports"))
    ap.add_argument("--demo", action="store_true", help="dati finti, nessuna rete")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as fh:
        cfg = json.load(fh)

    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key and not args.demo:
        sys.exit("Manca YOUTUBE_API_KEY (vedi README.md). Per provare: --demo")

    watch = [w.lower() for w in cfg.get("watch_keywords", [])]
    days = cfg.get("days", 7)
    per_query = cfg.get("results_per_query", 15)
    top = cfg.get("top_per_topic", 5)
    small = cfg.get("small_channel_max_subs", 50000)

    if args.demo:
        trends = [("Black Friday offerte", "200+"), ("Concerto a Lecce", "100+"),
                  ("Serato novita", "50+")]
    else:
        try:
            trends = google_trends(cfg.get("geo", "IT"), cfg.get("trends_max", 20))
        except Exception as err:  # il rapporto esce comunque senza questa parte
            print(f"  ! Google Trends non disponibile: {err}", file=sys.stderr)
            trends = []

    sections = []
    for topic in cfg["topics"]:
        print(f"Tema: {topic['name']}")
        records = demo_topic(topic["name"]) if args.demo else collect_topic(
            key, topic, days, per_query)
        sections.append(topic_section(topic["name"], records, top, small))

    today = dt.datetime.now(ZoneInfo("Europe/Rome")).strftime("%Y-%m-%d")
    report = render(today, trends, sections, watch)

    os.makedirs(args.out, exist_ok=True)
    for name in (f"{today}.md", "latest.md"):
        with open(os.path.join(args.out, name), "w", encoding="utf-8") as fh:
            fh.write(report)
    print(f"Rapporto scritto in {args.out}/{today}.md")


if __name__ == "__main__":
    main()
