#!/usr/bin/env python3
"""Sync PJPlays' Hack The Box profile into static JSON files for the site.

Runs in GitHub Actions with an HTB App Token stored as the repository secret
PJP_APP_TOKEN. The token is only ever sent to HTB in the Authorization header;
it is never written to disk or printed (Actions logs on a public repo are public).

Endpoints used are the ones HTB's own Discord bot (hackthebox/Hackster) calls:
  /api/v4/user/profile/basic/{id}          profile stats
  /api/v4/user/profile/activity/{id}       recent user/root owns
  /api/v4/season/list                      all seasons (active flag)
  /api/v4/user/achievement/season/{id}/{s} tier/rank for one season
Optional (skipped quietly if HTB doesn't answer):
  /api/v4/season/machines                  machines of the active season
  /api/v4/machine/profile/{machine_id}     difficulty / OS / avatar for new owns

Safety rules:
  * Any failure on a required endpoint -> exit 1 and leave existing JSON alone.
  * Machines are merged into data/htb-machines.json, never removed, so the
    hand-curated list survives even though the activity feed is short.
  * Run with --inspect to print the *shape* (keys and types, no values) of each
    response, which is what you need if HTB changes a field name.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

USER_ID = int(os.environ.get("HTB_USER_ID", "1910661"))
BASE = os.environ.get("HTB_API_BASE", "https://labs.hackthebox.com").rstrip("/")
API = f"{BASE}/api/v4"
API_ROOT = f"{BASE}/api"
APP_URL = "https://app.hackthebox.com"
ACHIEVEMENT_URL = "https://labs.hackthebox.com/achievement/machine"
CDN_HOST = "https://cdn.services-k8s.prod.aws.htb.systems"   # host of the existing /content/... logos

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
STATS_PATH = DATA / "htb-stats.json"
MACHINES_PATH = DATA / "htb-machines.json"
SEASONS_PATH = DATA / "htb-seasons.json"

INSPECT = "--inspect" in sys.argv


class SyncError(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #

def token() -> str:
    value = os.environ.get("PJP_APP_TOKEN", "").strip()
    if not value:
        raise SyncError("PJP_APP_TOKEN is not set. Add it under Settings > Secrets and variables > Actions.")
    return value


def get_json(path: str, *, required: bool = True):
    # Paths starting with /v5/ etc. are taken from /api; everything else is v4.
    url = f"{API_ROOT}{path}" if path.startswith("/v") and path[2:3].isdigit() else f"{API}{path}"
    request = Request(url, headers={
        "Accept": "application/json",
        "Authorization": f"Bearer {token()}",
        "User-Agent": "PJunix-Portfolio-Sync/2.0 (+https://pjunix.github.io)",
    })
    try:
        with urlopen(request, timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        hint = " (token missing, expired or revoked?)" if exc.code in (401, 403) else ""
        if required:
            raise SyncError(f"HTB returned HTTP {exc.code} for {path}{hint}") from None
        print(f"  optional {path}: HTTP {exc.code}, skipped")
        return None
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        if required:
            raise SyncError(f"Could not read {path}: {exc.__class__.__name__}") from None
        print(f"  optional {path}: {exc.__class__.__name__}, skipped")
        return None

    if INSPECT:
        print(f"\n{path}\n{shape(payload)}")
    return payload


def shape(value, indent: int = 2, depth: int = 0) -> str:
    """Keys and types only. Never values, so it's safe for public logs."""
    pad = " " * (indent * depth)
    if depth > 4:
        return f"{pad}..."
    if isinstance(value, dict):
        lines = []
        for key, item in value.items():
            if isinstance(item, (dict, list)):
                lines.append(f"{pad}{key}:")
                lines.append(shape(item, indent, depth + 1))
            else:
                lines.append(f"{pad}{key}: {type(item).__name__}")
        return "\n".join(lines) or f"{pad}{{}}"
    if isinstance(value, list):
        if not value:
            return f"{pad}[] (empty)"
        return f"{pad}[{len(value)} items] first:\n" + shape(value[0], indent, depth + 1)
    return f"{pad}{type(value).__name__}"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def pick(obj, *keys, default=None):
    """First non-empty value among keys (HTB renames fields now and then)."""
    if not isinstance(obj, dict):
        return default
    for key in keys:
        value = obj.get(key)
        if value not in (None, ""):
            return value
    return default


def as_int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def unwrap(payload, *keys):
    """HTB wraps payloads in 'profile', 'data', 'info'... depending on endpoint."""
    for key in keys:
        if isinstance(payload, dict) and key in payload:
            payload = payload[key]
    return payload


def avatar_url(path):
    if not path or not isinstance(path, str):
        return None
    if path.startswith("https://"):
        return path
    if path.startswith("/content/"):
        return f"{CDN_HOST}{path}"
    if path.startswith("/"):
        return f"{BASE}{path}"
    return None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- #
# Profile
# --------------------------------------------------------------------------- #

def fetch_profile() -> dict:
    profile = unwrap(get_json(f"/user/profile/basic/{USER_ID}"), "profile")
    if not isinstance(profile, dict) or as_int(profile.get("id")) != USER_ID:
        raise SyncError("Profile response did not match the expected user ID.")
    if profile.get("public") is False:
        raise SyncError("HTB profile is private; refusing to publish its statistics.")

    points = as_int(pick(profile, "points"))
    if points is None:
        raise SyncError("Profile response has no points field; HTB may have changed the format. Run with --inspect.")

    return {
        "username": pick(profile, "name", default="PJPlays"),
        "rankLabel": pick(profile, "rank", default=None),
        "nextRank": pick(profile, "next_rank", default=None),
        "rankProgress": as_int(pick(profile, "current_rank_progress", "rank_ownership")),
        "globalRank": as_int(pick(profile, "ranking")),
        "points": points,
        "machinesRooted": as_int(pick(profile, "system_owns")),
        "userFlags": as_int(pick(profile, "user_owns")),
        "bloods": (as_int(pick(profile, "system_bloods")) or 0) + (as_int(pick(profile, "user_bloods")) or 0),
        "respects": as_int(pick(profile, "respects")),
        "country": pick(profile, "country_name", default=None),
        "profileUrl": f"{APP_URL}/public/users/{USER_ID}",
        "updatedAt": now_iso(),
    }


# --------------------------------------------------------------------------- #
# Activity -> machines
# --------------------------------------------------------------------------- #

ACTIVITY_PATH = "/v5/user/profile/activity/{uid}?page={page}"
MACHINE_OWN_TYPES = {"user", "root"}


def fetch_activity() -> list[dict]:
    """Every own on the profile, newest first (paginated v5 endpoint).

    Optional: if HTB moves it again, the sync still updates stats and seasons.
    """
    items, page, last_page = [], 1, 1
    while page <= last_page and page <= 50:
        payload = get_json(ACTIVITY_PATH.format(uid=USER_ID, page=page), required=False)
        data = unwrap(payload, "data") if isinstance(payload, dict) else None
        if not isinstance(data, list):
            if page == 1:
                print("  activity unavailable; skipping owns history")
                return []
            break
        items.extend(i for i in data if isinstance(i, dict))
        meta = payload.get("meta") or {}
        last_page = as_int(meta.get("lastPage")) or page
        page += 1

    types = sorted({str(i.get("type")) for i in items})
    print(f"  activity: {len(items)} entries over {page - 1} page(s); types seen: {', '.join(types)}")

    activity = []
    for item in items:
        own_type = str(pick(item, "type", default="")).lower()
        if own_type not in MACHINE_OWN_TYPES:
            continue        # challenges, sherlocks, fortresses...
        activity.append({
            "machineId": as_int(pick(item, "id")),
            "name": pick(item, "name"),
            "type": own_type,
            "date": pick(item, "ownDate", "date"),
            "points": as_int(pick(item, "points")),
            "blood": bool(item.get("blood")),
            "avatar": avatar_url(pick(item, "avatarUrl", "avatar")),
        })
    activity = [a for a in activity if a["machineId"] and a["name"]]
    activity.sort(key=lambda a: a["date"] or "", reverse=True)
    return activity


def machine_details(machine_id: int) -> dict:
    info = unwrap(get_json(f"/machine/profile/{machine_id}", required=False) or {}, "info")
    if not isinstance(info, dict):
        return {}
    return {
        "difficulty": pick(info, "difficultyText", "difficulty_text"),
        "os": pick(info, "os"),
        "logo": avatar_url(pick(info, "avatar", "avatar_thumb")),
    }


def merge_machines(activity: list[dict], seasonal_ids: dict[int, str]) -> list[dict]:
    existing = read_json(MACHINES_PATH, {}).get("machines") or []
    by_name = {m["name"].lower(): m for m in existing if isinstance(m, dict) and m.get("name")}

    for owned in activity:
        if owned["type"] != "root":
            continue
        key = owned["name"].lower()
        machine = by_name.get(key)
        if machine is None:
            details = machine_details(owned["machineId"])
            machine = {
                "name": owned["name"],
                "difficulty": details.get("difficulty") or "Unknown",
                "os": details.get("os") or "Unknown",
                "logo": details.get("logo") or owned["avatar"],
                "achievement": f"{ACHIEVEMENT_URL}/{USER_ID}/{owned['machineId']}",
                "htb": f"{APP_URL}/machines/{quote(owned['name'], safe='')}",
                "walkthrough": None,
            }
            by_name[key] = machine
            existing.append(machine)
            print(f"  + new machine: {owned['name']}")
        machine.setdefault("machineId", owned["machineId"])
        if owned.get("date") and not machine.get("rootedAt"):
            machine["rootedAt"] = owned["date"]

    for machine in existing:
        season = seasonal_ids.get(as_int(machine.get("machineId")) or -1)
        if season and not machine.get("season"):
            machine["season"] = season

    # Newest roots first; machines with no date keep their curated order after them.
    dated = sorted((m for m in existing if m.get("rootedAt")), key=lambda m: m["rootedAt"], reverse=True)
    undated = [m for m in existing if not m.get("rootedAt")]
    return dated + undated


# --------------------------------------------------------------------------- #
# Seasons
# --------------------------------------------------------------------------- #

def fetch_seasons() -> tuple[list[dict], dict[int, str]]:
    seasons_raw = unwrap(get_json("/season/list"), "data")
    if not isinstance(seasons_raw, list):
        raise SyncError("Season list is not a list; run with --inspect.")

    seasons = []
    active_name = None
    for raw in seasons_raw:
        season_id = as_int(pick(raw, "id"))
        if season_id is None:
            continue
        name = pick(raw, "name", default=f"Season {season_id}")
        active = bool(pick(raw, "active", default=False))
        if active:
            active_name = name

        result = unwrap(get_json(f"/user/achievement/season/{USER_ID}/{season_id}", required=False) or {}, "data")
        played = isinstance(result, dict) and bool(result.get("season") or result.get("rank"))
        if not played and not active:
            continue        # HTB returns [] for seasons PJPlays didn't play

        result = result if played else {}
        rank = result.get("rank") or {}
        owns = result.get("owns") or {}
        user_flags = as_int((owns.get("user") or {}).get("flags_pawned")) or 0
        root_flags = as_int((owns.get("root") or {}).get("flags_pawned")) or 0
        bloods = sum(as_int((owns.get(k) or {}).get("bloods_obtained")) or 0 for k in ("user", "root"))

        seasons.append({
            "id": season_id,
            "name": name,
            "subtitle": pick(raw, "subtitle"),
            "active": active,
            "start": pick(raw, "start_date"),
            "end": pick(raw, "end_date"),
            "played": played,
            "tier": pick(result.get("season") or {}, "tier"),
            "rank": as_int(rank.get("current")),
            "totalPlayers": as_int(rank.get("total")) or as_int(pick(raw, "players")),
            "userFlags": user_flags if played else None,
            "rootFlags": root_flags if played else None,
            "totalMachines": as_int(owns.get("total_machines")),
            "bloods": bloods or None,
            "logo": avatar_url(pick(raw, "logo")),
        })

    seasons.sort(key=lambda s: s["id"], reverse=True)

    seasonal_ids: dict[int, str] = {}
    machines_raw = unwrap(get_json("/season/machines", required=False) or {}, "data")  # HTTP 400 as of Dec 2026
    if isinstance(machines_raw, list) and active_name:
        for raw in machines_raw:
            machine_id = as_int(pick(raw, "id"))
            if machine_id:
                seasonal_ids[machine_id] = active_name

    return seasons, seasonal_ids


# --------------------------------------------------------------------------- #

def main() -> int:
    try:
        print(f"Syncing HTB profile {USER_ID}")
        stats = fetch_profile()
        activity = fetch_activity()
        seasons, seasonal_ids = fetch_seasons()

        previous = read_json(SEASONS_PATH, {}).get("seasons") or []
        known = {s["id"] for s in seasons}
        # Keep seasons we recorded earlier even if HTB stops returning them.
        seasons += [s for s in previous if isinstance(s, dict) and s.get("id") not in known]
        seasons.sort(key=lambda s: s.get("id", 0), reverse=True)

        machines = merge_machines(activity, seasonal_ids)
        recent = [
            {k: a[k] for k in ("name", "type", "date", "points", "blood")}
            for a in activity[:8]
        ]

        if INSPECT:
            print("\n--inspect run: nothing written.")
            return 0

        # Only bump the timestamp when something actually changed, so the
        # daily run doesn't create an empty commit every day.
        old = read_json(STATS_PATH, {})
        old_stats = old.get("stats") or {}
        same = (
            {k: v for k, v in old_stats.items() if k != "updatedAt"}
            == {k: v for k, v in stats.items() if k != "updatedAt"}
            and old.get("recent") == recent
            and read_json(SEASONS_PATH, {}).get("seasons") == seasons
        )
        if same and old_stats.get("updatedAt"):
            stats["updatedAt"] = old_stats["updatedAt"]

        write_json(STATS_PATH, {"stats": stats, "recent": recent})
        write_json(SEASONS_PATH, {"updatedAt": stats["updatedAt"], "seasons": seasons})
        write_json(MACHINES_PATH, {"machines": machines})
        print(f"Done: rank #{stats['globalRank']}, {stats['points']} pts, "
              f"{len(machines)} machines, {len(seasons)} seasons.")
        return 0
    except SyncError as exc:
        print(f"HTB sync failed, existing data left untouched: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
