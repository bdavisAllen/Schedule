"""Turn data/scraped.json into the calendar feeds and the schedule web page.

Outputs (inside docs/<private_folder>/):
  index.html        the shareable schedule page
  calendar.ics      every game, for calendar subscriptions
  feeds/<team>.ics  one feed per Allen team
  events.json       the cleaned data (also keeps past games as history)
"""
import hashlib
import html
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
CFG = json.loads((ROOT / "config.json").read_text())
TZ = ZoneInfo(CFG["timezone"])
OUT = ROOT / "docs" / CFG["private_folder"]
HISTORY = OUT / "events.json"

# An Allen team label looks like "Varsity Boys BBall", "Middle School Soccer", "Golf", "MS Track and Field".
SPORTS = r"(BBall|Basketball|Soccer|Baseball|Softball|Volleyball|Football|Golf|Tennis|Track and Field|Track|Cross Country|Swimming|Swim|Cheer|Powerlifting)"
ALLEN_TEAM = re.compile(rf"^(Varsity |JV |Junior Varsity |Middle School |MS |HS |High School |Junior High )?(Boys |Girls )?{SPORTS}$", re.I)
# Opponent cells that are really an event name, so "vs." / "@" would read oddly
NOT_AN_OPPONENT = re.compile(r"\b(Tournament|Tourney|Meet|Relays|Invitational|Camp|Cup|Classic|Battle of|Showcase|Scrimmage)\b", re.I)
WHEN = re.compile(r"^[A-Z]+\s+(\d{1,2})/(\d{1,2})/(\d{4})\s+(.*)$")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def parse_when(text):
    m = WHEN.match(text.strip())
    if not m:
        return None, None
    mo, d, y, t = int(m[1]), int(m[2]), int(m[3]), m[4].strip().upper()
    date = datetime(y, mo, d).date()
    if t in ("TBD", "TBA", "", "12:00 AM"):  # TeamSnap shows midnight when no time is set
        return date, None
    try:
        tm = datetime.strptime(t, "%I:%M %p").time()
    except ValueError:
        return date, None
    return date, datetime.combine(date, tm, TZ)


def hours_for(team, opponent):
    for key, hrs in CFG["long_event_hours"].items():
        if key.lower() in f"{team} {opponent}".lower():
            return hrs
    return CFG["default_hours"]


def clean_rows(rows):
    events, counts = [], {}
    for r in rows:
        home, away, when, loc = r["home"].strip(), r["away"].strip(), r["when"].strip(), r["location"].strip()
        if not when:
            continue  # blank spacer rows
        if any(k.lower() in f"{home} {away}".lower() for k in CFG["exclude_if_contains"]):
            continue
        date, start = parse_when(when)
        if not date:
            continue
        if ALLEN_TEAM.match(home):
            team, opponent, side = home, away, "home"
        elif ALLEN_TEAM.match(away):
            team, opponent, side = away, home, "away"
        else:
            team, opponent, side = "Other Events", " ".join(x for x in (home, away) if x), "event"
        if side == "event":
            title = opponent
        elif NOT_AN_OPPONENT.search(opponent):
            title = f"{team}: {opponent}"
        else:
            title = f"{team} {'vs.' if side == 'home' else '@'} {opponent}" if opponent else team
        base = f"{team}|{opponent}|{date.isoformat()}"
        counts[base] = counts.get(base, 0) + 1
        uid_src = f"{base}|{counts[base]}"
        ev = {
            "uid": hashlib.sha1(uid_src.encode()).hexdigest()[:20] + "@allenacademy-rams",
            "team": team,
            "team_slug": slug(team),
            "opponent": opponent,
            "side": side,
            "title": title,
            "date": date.isoformat(),
            "start": start.isoformat() if start else None,
            "end": (start + timedelta(hours=hours_for(team, opponent))).isoformat() if start else None,
            "time_tba": start is None,
            "location": loc,
        }
        events.append(ev)
    return events


def merge_history(current, scraped_at):
    """Keep games that have already happened (the source page drops them) and
    track when each event last changed so calendar apps pick up edits."""
    old = {}
    if HISTORY.exists():
        old = {e["uid"]: e for e in json.loads(HISTORY.read_text()).get("events", [])}
    today = datetime.now(TZ).date().isoformat()
    fields = ("title", "start", "end", "time_tba", "location", "date")
    merged = {}
    for e in current:
        prev = old.get(e["uid"])
        digest = hashlib.sha1(json.dumps([e[f] for f in fields]).encode()).hexdigest()
        if prev and prev.get("digest") == digest:
            e["modified"], e["sequence"] = prev["modified"], prev.get("sequence", 0)
        else:
            e["modified"] = scraped_at
            e["sequence"] = (prev.get("sequence", 0) + 1) if prev else 0
        e["digest"] = digest
        merged[e["uid"]] = e
    for uid, e in old.items():
        if uid not in merged and e["date"] < today:
            merged[uid] = e  # past game: keep it on calendars
    return sorted(merged.values(), key=lambda e: (e["date"], e["start"] or "", e["team"]))


# ---------- iCalendar ----------

VTIMEZONE = """BEGIN:VTIMEZONE
TZID:America/Chicago
BEGIN:DAYLIGHT
TZOFFSETFROM:-0600
TZOFFSETTO:-0500
TZNAME:CDT
DTSTART:19700308T020000
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU
END:DAYLIGHT
BEGIN:STANDARD
TZOFFSETFROM:-0500
TZOFFSETTO:-0600
TZNAME:CST
DTSTART:19701101T020000
RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU
END:STANDARD
END:VTIMEZONE"""


def ics_text(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    b = line.encode()
    if len(b) <= 74:
        return line
    out, cur = [], b""
    for ch in line:
        c = ch.encode()
        if len(cur) + len(c) > 73:
            out.append(cur.decode())
            cur = b" "
        cur += c
    out.append(cur.decode())
    return "\r\n".join(out)


def utc(iso):
    return datetime.fromisoformat(iso).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def build_ics(events, name, page_url_hint=""):
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Allen Academy Athletics//Rams Schedule//EN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        f"X-WR-CALNAME:{ics_text(name)}", "X-WR-TIMEZONE:America/Chicago",
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H",
    ]
    lines += VTIMEZONE.split("\n")
    for e in events:
        desc = [e["team"]]
        if e["side"] == "home":
            desc.append("Home")
        elif e["side"] == "away":
            desc.append("Away")
        if e["time_tba"]:
            desc.append("Time to be announced")
        desc.append("Latest schedule: https://allenacademy.teamsnapsites.com/schedule/")
        lines += ["BEGIN:VEVENT", f"UID:{e['uid']}", f"DTSTAMP:{utc(e['modified'])}",
                  f"LAST-MODIFIED:{utc(e['modified'])}", f"SEQUENCE:{e.get('sequence', 0)}"]
        if e["time_tba"]:
            d = datetime.fromisoformat(e["date"])
            lines += [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}",
                      "TRANSP:TRANSPARENT"]
            summary = f"{e['title']} (Time TBA)"
        else:
            s, en = datetime.fromisoformat(e["start"]), datetime.fromisoformat(e["end"])
            lines += [f"DTSTART;TZID=America/Chicago:{s:%Y%m%dT%H%M%S}",
                      f"DTEND;TZID=America/Chicago:{en:%Y%m%dT%H%M%S}"]
            summary = e["title"]
        lines += [f"SUMMARY:{ics_text(summary)}", f"LOCATION:{ics_text(e['location'])}",
                  f"DESCRIPTION:{ics_text(chr(10).join(desc))}", "STATUS:CONFIRMED", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in lines) + "\r\n"


# ---------- web page ----------

def build_page(events, teams, scraped_at):
    tpl = (ROOT / "template.html").read_text()
    data = json.dumps({
        "events": [{k: e[k] for k in ("title", "team", "team_slug", "opponent", "side", "date", "start", "time_tba", "location")} for e in events],
        "teams": teams,
        "updated": scraped_at,
        "calendarName": CFG["calendar_name"],
    }, separators=(",", ":"))
    return tpl.replace("/*__DATA__*/null", data.replace("</", "<\\/"))


def main():
    scraped = json.loads((ROOT / "data" / "scraped.json").read_text())
    scraped_at = scraped["scraped_at"]
    events = merge_history(clean_rows(scraped["rows"]), scraped_at)

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "feeds").mkdir(exist_ok=True)

    teams = sorted({(e["team_slug"], e["team"]) for e in events}, key=lambda t: (t[1] == "Other Events", t[1]))
    team_list = [{"slug": s, "name": n, "count": sum(1 for e in events if e["team_slug"] == s)} for s, n in teams]

    (OUT / "calendar.ics").write_text(build_ics(events, CFG["calendar_name"]), newline="")
    keep = {f"{t['slug']}.ics" for t in team_list}
    for f in (OUT / "feeds").glob("*.ics"):
        if f.name not in keep:
            f.unlink()
    for t in team_list:
        sub = [e for e in events if e["team_slug"] == t["slug"]]
        (OUT / "feeds" / f"{t['slug']}.ics").write_text(build_ics(sub, f"Allen Academy {t['name']}"), newline="")

    (OUT / "index.html").write_text(build_page(events, team_list, scraped_at))
    HISTORY.write_text(json.dumps({"updated": scraped_at, "events": events}, indent=1))

    # Site root: nothing to see, and ask search engines to stay away.
    docs = ROOT / "docs"
    (docs / "index.html").write_text("<!doctype html><meta name=robots content=noindex><title>Not found</title><p>Nothing here.</p>")
    (docs / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    (docs / ".nojekyll").write_text("")
    for name in ("ram.png", "favicon.png"):
        src = ROOT / name
        if src.exists():
            (OUT / name).write_bytes(src.read_bytes())

    upcoming = sum(1 for e in events if e["date"] >= datetime.now(TZ).date().isoformat())
    print(f"Built {len(events)} events ({upcoming} upcoming) across {len(team_list)} teams -> {OUT}")


if __name__ == "__main__":
    main()
