import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Vancouver")
ESPN_BASE = "https://site.api.espn.com"
COMPETITIONS = [
    ("usa.1", "MLS"),
    ("concacaf.champions", "Concacaf Champions Cup"),
    ("concacaf.leagues", "Leagues Cup"),
    ("can.championship", "Canadian Championship"),
]

def get_json(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))

def find_whitecaps_id():
    data = get_json(f"{ESPN_BASE}/apis/site/v2/sports/soccer/usa.1/teams")
    teams = data.get("sports", [{}])[0].get("leagues", [{}])[0].get("teams", [])
    for entry in teams:
        t = entry.get("team", {})
        if "whitecaps" in t.get("displayName", "").lower():
            return str(t["id"])
    raise RuntimeError("Could not find Vancouver Whitecaps FC team ID")

def fetch_standings():
    data = get_json(f"{ESPN_BASE}/apis/v2/sports/soccer/usa.1/standings")
    rows = []
    for conf in data.get("children", []):
        conf_name = conf.get("name", "").replace("Conference", "").strip()
        for entry in conf.get("standings", {}).get("entries", []):
            stats = {s["name"]: s.get("value", 0) for s in entry.get("stats", [])}
            t = entry.get("team", {})
            logos = t.get("logos", [])
            rows.append({
                "team": t.get("displayName", ""),
                "logo": logos[0]["href"] if logos else "",
                "conf": conf_name,
                "pl": int(stats.get("gamesPlayed", 0)),
                "w": int(stats.get("wins", 0)),
                "d": int(stats.get("ties", stats.get("draws", 0))),
                "l": int(stats.get("losses", 0)),
                "gf": int(stats.get("pointsFor", 0)),
                "ga": int(stats.get("pointsAgainst", 0)),
                "gd": int(stats.get("pointDifferential", 0)),
                "pts": int(stats.get("points", 0)),
            })
    rows.sort(key=lambda r: (r["pts"], r["w"], r["gd"]), reverse=True)
    return rows

def fetch_fixtures(team_id):
    fixtures = {}
    for slug, label in COMPETITIONS:
        try:
            data = get_json(f"{ESPN_BASE}/apis/site/v2/sports/soccer/{slug}/teams/{team_id}/schedule")
        except Exception as e:
            print(f"Skipping {slug}: {e}")
            continue

        for ev in data.get("events", []):
            comp = (ev.get("competitions") or [{}])[0]
            comps = comp.get("competitors") or []
            home = next((c for c in comps if c.get("homeAway") == "home"), None)
            away = next((c for c in comps if c.get("homeAway") == "away"), None)
            if not home or not away:
                continue

            ev_id = str(ev.get("id", ""))
            raw_dt = ev.get("date", "")
            try:
                dt = datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).astimezone(PT)
                date_str = dt.strftime("%Y-%m-%d")
                time_str = dt.strftime("%H:%M")
            except Exception:
                date_str, time_str = raw_dt[:10], ""

            status = comp.get("status", {}).get("type", {})
            completed = bool(status.get("completed", False))
            h_score = home.get("score", {}).get("value") if isinstance(home.get("score"), dict) else home.get("score")
            a_score = away.get("score", {}).get("value") if isinstance(away.get("score"), dict) else away.get("score")

            # Normalize competition name for playoffs vs regular season
            season_type = (ev.get("seasonType") or {}).get("name", "")
            comp_name = "MLS Cup Playoffs" if slug == "usa.1" and "post" in season_type.lower() else label

            fixtures[ev_id] = {
                "id": f"ESPN-{ev_id}",
                "competition": comp_name,
                "date": date_str,
                "time": time_str,
                "home": home.get("team", {}).get("displayName", ""),
                "away": away.get("team", {}).get("displayName", ""),
                "homeLogo": home.get("team", {}).get("logo", ""),
                "awayLogo": away.get("team", {}).get("logo", ""),
                "venue": (comp.get("venue") or {}).get("fullName", ""),
                "completed": completed,
                "homeScore": int(h_score) if completed and h_score is not None else "",
                "awayScore": int(a_score) if completed and a_score is not None else "",
            }

    return sorted(fixtures.values(), key=lambda x: (x["date"], x["time"]))

def main():
    team_id = find_whitecaps_id()
    payload = {
        "updatedAt": datetime.now(PT).strftime("%Y-%m-%d %H:%M PT"),
        "teamId": team_id,
        "fixtures": fetch_fixtures(team_id),
        "standings": fetch_standings(),
    }
    with open("whitecaps-data.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(payload['fixtures'])} fixtures and {len(payload['standings'])} standings rows.")

if __name__ == "__main__":
    main()
