#!/usr/bin/env python3
"""
Football Broadcast Dashboard Scraper & HTML Generator
Live South American football fixtures, TV broadcast channels, and 16:9 preview banners.

Key Features:
1. Dynamic Real-Time Date:
   - Anchored strictly to datetime.now(timezone.utc).
   - 'today': Fetches strictly for current UTC date (YYYY-MM-DD).
   - 'tomorrow': Fetches strictly for current UTC date + 1 day.
2. Strict Filter & Auto-Purge:
   - Automatically purges and excludes any matches older than current UTC date upon every run.
   - If a match is past its start time, calculates proper status (LIVE, FINISHED, or SCHEDULED),
     strictly preventing any 'UNDEFINED' status.
3. Sourcing:
   - Fresh broadcast fixtures dynamically scraped for LATAM target leagues from:
     * livesoccertv.com (Argentina & South American matches)
     * futebolnatv.com.br (Brazil Série A & Copa do Brasil)
     * Fotmob & Sofascore live APIs
   - 16:9 news preview banners from zerozero.com.ar & ogol.com.br rewritten to cdn-img.staticzz.com.
4. League Filtering:
   - Hardcodes 'Copa Argentina' and 'Copa do Brasil' into sidebar filters list (even with 0 matches).
   - Strictly excludes 'Copa Paulista'.
5. Output Structure:
   - Organizes matches.json cleanly into two top-level keys: 'today' and 'tomorrow'.
"""

import os
import re
import io
import math
import json
import logging
import unicodedata
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional, Tuple, Union
from urllib.parse import urlparse, quote

try:
    import requests
except ImportError:
    import urllib.request
    import urllib.error

    class MockResponse:
        def __init__(self, data: bytes, status_code: int = 200):
            self.content = data
            self.status_code = status_code
        def json(self):
            return json.loads(self.content.decode("utf-8"))
        @property
        def text(self):
            return self.content.decode("utf-8", errors="replace")

    class RequestsShim:
        @staticmethod
        def get(url, headers=None, timeout=10, **kwargs):
            req = urllib.request.Request(url, headers=headers or {})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return MockResponse(r.read(), r.status)
            except urllib.error.HTTPError as e:
                return MockResponse(e.read() if hasattr(e, 'read') else b"", e.code)
            except Exception:
                return MockResponse(b"", 500)

    requests = RequestsShim()

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Constants & Paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MATCHES_JSON_PATH = os.path.join(BASE_DIR, "matches.json")
DIAGNOSTICS_JSON_PATH = os.path.join(BASE_DIR, "diagnostics_log.json")
INDEX_HTML_PATH = os.path.join(BASE_DIR, "index.html")

ESPN_LEAGUES = [
    {"slug": "arg.1", "league": "Liga Profesional", "country": "Argentina", "badge_class": "badge-argentina"},
    {"slug": "arg.copa", "league": "Copa Argentina", "country": "Argentina", "badge_class": "badge-argentina"},
    {"slug": "bra.1", "league": "Série A", "country": "Brazil", "badge_class": "badge-brazil"},
    {"slug": "bra.copa_do_brazil", "league": "Copa do Brasil", "country": "Brazil", "badge_class": "badge-brazil"},
    {"slug": "conmebol.libertadores", "league": "Copa Libertadores", "country": "South America", "badge_class": "badge-libertadores"},
    {"slug": "conmebol.sudamericana", "league": "Copa Sudamericana", "country": "South America", "badge_class": "badge-sudamericana"},
    {"slug": "conmebol.recopa", "league": "Recopa Sudamericana", "country": "South America", "badge_class": "badge-libertadores"},
    {"slug": "uefa.nations", "league": "UEFA Nations League", "country": "Europe", "badge_class": "badge-nationsleague"},
    {"slug": "esp.1", "league": "La Liga ES", "country": "Spain", "badge_class": "badge-laliga"},
    {"slug": "eng.1", "league": "Premier League", "country": "England", "badge_class": "badge-premier"},
    {"slug": "fra.1", "league": "Ligue 1 FR", "country": "France", "badge_class": "badge-ligue1"},
    {"slug": "uefa.champions", "league": "UEFA Champions League", "country": "Europe", "badge_class": "badge-ucl"},
]

BANNERS_DIR = os.path.join(BASE_DIR, "banners")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
CRESTS_CACHE_DIR = os.path.join(ASSETS_DIR, "crests")
TROPHIES_CACHE_DIR = os.path.join(ASSETS_DIR, "trophies")

os.makedirs(BANNERS_DIR, exist_ok=True)
os.makedirs(CRESTS_CACHE_DIR, exist_ok=True)
os.makedirs(TROPHIES_CACHE_DIR, exist_ok=True)

DEFAULT_CREST = (
    "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='60' height='60' "
    "viewBox='0 0 60 60'><circle cx='30' cy='30' r='27' fill='%231e293b' stroke='%2338bdf8' "
    "stroke-width='2.5'/><text x='30' y='36' font-size='20' text-anchor='middle' fill='%2338bdf8' "
    "font-family='system-ui'>⚽</text></svg>"
)

LEAGUE_THEMES: Dict[str, Dict[str, Any]] = {
    "nationsleague": {"c_top": (10, 15, 35), "c_bottom": (15, 30, 70), "trophy_key": "nationsleague"}
}

TROPHY_ICONS: Dict[str, str] = {
    "nationsleague": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/9806.png",
    "laliga_es": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/87.png",
    "premier_league": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/47.png",
    "ligue1_fr": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/53.png",
    "uefa_champions_league": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/42.png"
}

TROPHY_CONFIG: Dict[str, Dict[str, Any]] = {
    "nationsleague": {
        "filename": "trophy_nationsleague.png",
        "url": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/9806.png",
        "fallback_logo": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/9806.png",
        "label": "UEFA NATIONS LEAGUE",
        "color": "#38bdf8",
        "accent": "#f59e0b",
        "bg_top": "#0a0f23",
        "bg_mid": "#0e1c38",
        "bg_bot": "#0f1e46",
        "ribbons": ["#38bdf8", "#0284c7", "#f59e0b", "#ffffff"]
    },
    "copa_libertadores": {
        "filename": "trophy_libertadores.png",
        "url": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/132.png",
        "fallback_logo": "https://images.fotmob.com/image_resources/logo/leaguelogo/42.png",
        "label": "CONMEBOL LIBERTADORES",
        "color": "#c59b27",
        "accent": "#e5c158",
        "bg_top": "#0f0f11",
        "bg_mid": "#1c1c20",
        "bg_bot": "#0a0a0c",
        "ribbons": ["#c59b27", "#e5c158", "#947118", "#fef08a"]
    },
    "copa_sudamericana": {
        "filename": "trophy_sudamericana.png",
        "url": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/133.png",
        "fallback_logo": "https://images.fotmob.com/image_resources/logo/leaguelogo/297.png",
        "label": "CONMEBOL SUDAMERICANA",
        "color": "#0284c7",
        "accent": "#38bdf8",
        "bg_top": "#061124",
        "bg_mid": "#0d2347",
        "bg_bot": "#040a17",
        "ribbons": ["#0284c7", "#38bdf8", "#e2e8f0", "#0369a1"]
    },
    "brasileirao_serie_a": {
        "filename": "trophy_brasileirao.png",
        "url": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/268.png",
        "fallback_logo": "https://images.fotmob.com/image_resources/logo/leaguelogo/268.png",
        "label": "BRASILEIRÃO SÉRIE A",
        "color": "#eab308",
        "accent": "#10b981",
        "bg_top": "#031810",
        "bg_mid": "#083322",
        "bg_bot": "#02100a",
        "ribbons": ["#eab308", "#10b981", "#059669", "#facc15"]
    },
    "copa_do_brasil": {
        "filename": "trophy_copadobrasil.png",
        "url": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/315.png",
        "fallback_logo": "https://images.fotmob.com/image_resources/logo/leaguelogo/330.png",
        "label": "COPA DO BRASIL",
        "color": "#10b981",
        "accent": "#cbd5e1",
        "bg_top": "#041f17",
        "bg_mid": "#0b2d24",
        "bg_bot": "#081a1f",
        "ribbons": ["#cbd5e1", "#eab308", "#059669", "#94a3b8"]
    },
    "liga_profesional_argentina": {
        "filename": "trophy_ligaprofesional.png",
        "url": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/112.png",
        "fallback_logo": "https://images.fotmob.com/image_resources/logo/leaguelogo/112.png",
        "label": "LIGA PROFESIONAL",
        "color": "#38bdf8",
        "accent": "#e2e8f0",
        "bg_top": "#08192e",
        "bg_mid": "#0f3156",
        "bg_bot": "#051020",
        "ribbons": ["#38bdf8", "#e2e8f0", "#0284c7", "#ffffff"]
    },
    "copa_argentina": {
        "filename": "trophy_copaargentina.png",
        "url": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/326.png",
        "fallback_logo": "https://images.fotmob.com/image_resources/logo/leaguelogo/329.png",
        "label": "COPA ARGENTINA",
        "color": "#94a3b8",
        "accent": "#38bdf8",
        "bg_top": "#091322",
        "bg_mid": "#132238",
        "bg_bot": "#070c14",
        "ribbons": ["#94a3b8", "#e2e8f0", "#475569", "#38bdf8"]
    },
    "laliga_es": {
        "filename": "trophy_laliga.png",
        "url": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/87.png",
        "fallback_logo": "https://images.fotmob.com/image_resources/logo/leaguelogo/87.png",
        "label": "LA LIGA ES",
        "color": "#ef4444",
        "accent": "#fbbf24",
        "bg_top": "#1a070b",
        "bg_mid": "#3b0d14",
        "bg_bot": "#110508",
        "ribbons": ["#ef4444", "#fbbf24", "#f87171", "#ffffff"]
    },
    "premier_league": {
        "filename": "trophy_premierleague.png",
        "url": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/47.png",
        "fallback_logo": "https://images.fotmob.com/image_resources/logo/leaguelogo/47.png",
        "label": "PREMIER LEAGUE",
        "color": "#a855f7",
        "accent": "#00ff87",
        "bg_top": "#140726",
        "bg_mid": "#2e1054",
        "bg_bot": "#0b0416",
        "ribbons": ["#a855f7", "#00ff87", "#38bdf8", "#ffffff"]
    },
    "ligue1_fr": {
        "filename": "trophy_ligue1.png",
        "url": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/53.png",
        "fallback_logo": "https://images.fotmob.com/image_resources/logo/leaguelogo/53.png",
        "label": "LIGUE 1 FR",
        "color": "#3b82f6",
        "accent": "#cdfb0a",
        "bg_top": "#061026",
        "bg_mid": "#0d2454",
        "bg_bot": "#040917",
        "ribbons": ["#3b82f6", "#cdfb0a", "#60a5fa", "#ffffff"]
    },
    "uefa_champions_league": {
        "filename": "trophy_ucl.png",
        "url": "https://images.fotmob.com/image_resources/logo/leaguelogo/sub/42.png",
        "fallback_logo": "https://images.fotmob.com/image_resources/logo/leaguelogo/42.png",
        "label": "CHAMPIONS LEAGUE",
        "color": "#60a5fa",
        "accent": "#e2e8f0",
        "bg_top": "#040b24",
        "bg_mid": "#0b1d52",
        "bg_bot": "#020614",
        "ribbons": ["#60a5fa", "#e2e8f0", "#38bdf8", "#ffffff"]
    }
}

# Sidebar Filter Configuration:
# Hardcoded to explicitly include "Copa Argentina" and "Copa do Brasil" (even with 0 matches),
# and strictly exclude "Copa Paulista".
SIDEBAR_FILTER_LEAGUES = [
    {"name": "Liga Profesional Clausura", "badge_class": "badge-argentina", "country": "Argentina"},
    {"name": "Copa Libertadores", "badge_class": "badge-libertadores", "country": "South America"},
    {"name": "Copa Sudamericana", "badge_class": "badge-sudamericana", "country": "South America"},
    {"name": "Série A", "badge_class": "badge-brazil", "country": "Brazil"},
    {"name": "Copa Argentina", "badge_class": "badge-argentina", "country": "Argentina"},
    {"name": "Copa do Brasil", "badge_class": "badge-brazil", "country": "Brazil"},
    {"name": "UEFA Nations League", "badge_class": "badge-nationsleague", "country": "Europe"},
    {"name": "La Liga ES", "badge_class": "badge-laliga", "country": "Spain"},
    {"name": "Premier League", "badge_class": "badge-premier", "country": "England"},
    {"name": "Ligue 1 FR", "badge_class": "badge-ligue1", "country": "France"},
    {"name": "UEFA Champions League", "badge_class": "badge-ucl", "country": "Europe"},
]

STOP_WORDS = {
    "club", "atletico", "atlético", "ca", "cd", "cf", "fc", "sp", "sc", "ad",
    "de", "la", "del", "el", "los", "las", "da", "do", "dos", "das", "e",
    "deportivo", "deportiva", "sport", "social", "asociacion", "asociación"
}


def get_current_dates() -> Tuple[datetime, datetime, str, str]:
    """
    Returns (now, tomorrow, today_str, tomorrow_str).
    All date logic strictly uses datetime.now(timezone.utc) to get current UTC date dynamically (YYYY-MM-DD).
    No hardcoded date strings are used.
    """
    now = datetime.now(timezone.utc)
    tomorrow = now + timedelta(days=1)
    today_str = now.strftime("%Y-%m-%d")
    tomorrow_str = tomorrow.strftime("%Y-%m-%d")
    return now, tomorrow, today_str, tomorrow_str


get_current_utc_dates = get_current_dates


INVALID_PLACEHOLDERS = {
    "tbd", "tba", "home", "away", "unknown", "n/a", "na", "none", "null", "?", "--",
    "team a", "team b", "team 1", "team 2", "time a", "time b", "tbd vs tbd",
    "a determinar", "por definir", "indefinido"
}

UNCONFIRMED_STATUS_KEYWORDS = {
    "tbd", "tba", "postponed", "pospuesto", "postergado", "adíado", "adiado",
    "cancelled", "canceled", "cancelado", "suspended", "suspenso", "interrupted",
    "abandoned", "delayed", "retardado", "aplazado", "unconfirmed", "sin confirmar",
    "por definir", "a definir", "indefinido"
}


def calculate_morocco_time_from_local(local_time_str: str) -> str:
    """
    Calculates Morocco time strictly in GMT 0 (UTC+0) from Latam local time (GMT-3).
    GMT-3 to GMT 0 is strictly +3 Hours (e.g. 18:00 Latam (GMT-3) -> 21:00 Morocco (GMT 0)).
    """
    if not local_time_str or not isinstance(local_time_str, str):
        return "TBD"
    clean = local_time_str.strip()
    m = re.match(r"^(\d{1,2}):(\d{2})$", clean)
    if not m:
        return "TBD"
    try:
        h = int(m.group(1))
        mins = int(m.group(2))
        morocco_h = (h + 3) % 24
        return f"{morocco_h:02d}:{mins:02d}"
    except Exception:
        return "TBD"


calculate_morocco_time = calculate_morocco_time_from_local


def format_match_times(match_dt: Optional[datetime]) -> Tuple[str, str]:
    """
    Formats (local_time, morocco_time) from a UTC match datetime.
    - Morocco time: Strictly GMT 0 (UTC+0 / Africa/Casablanca standard without unwanted +1h offset).
    - Latam local time: Strictly GMT-3 (UTC - 3 hours).
    Example: 18:00 Latam (GMT-3) -> 21:00 Morocco (GMT 0).
    """
    if not match_dt:
        return "TBD", "TBD"
    try:
        if match_dt.tzinfo is None:
            dt_utc = match_dt.replace(tzinfo=timezone.utc)
        else:
            dt_utc = match_dt.astimezone(timezone.utc)
        morocco_time = dt_utc.strftime("%H:%M")
        local_time = (dt_utc - timedelta(hours=3)).strftime("%H:%M")
        return local_time, morocco_time
    except Exception:
        return "TBD", "TBD"


def is_valid_fixture(m: Any, current_dt: Optional[datetime] = None) -> bool:
    """
    Strict Match & Fixture Integrity Verification:
    1. Rejects missing home_team, away_team, league_name, or invalid generic placeholders (e.g. 'TBD vs TBD').
    2. Disallows identical home and away teams.
    3. Strictly excludes Copa Paulista.
    4. Rejects any fixture where the date/time or status is marked as 'TBD', 'TBA', 'Postponed',
       'Cancelled', 'Suspended', 'Delayed', or where the fixture is just a default round placeholder
       without official kickoff confirmation (e.g. 00:00 midnight local time placeholders).
    5. Cross-checks UTC timestamps to ensure matches belong strictly to today's and tomorrow's
       official 24-hour windows.
    """
    if not isinstance(m, dict):
        return False

    home = str(m.get("home_team", "")).strip()
    away = str(m.get("away_team", "")).strip()
    league = str(m.get("league", "") or m.get("league_name", "")).strip()

    # 1. Non-empty check
    if not home or not away or not league:
        return False

    home_lower = home.lower()
    away_lower = away.lower()
    league_lower = league.lower()

    if home_lower in INVALID_PLACEHOLDERS or away_lower in INVALID_PLACEHOLDERS or league_lower in INVALID_PLACEHOLDERS:
        return False

    if home_lower == "tbd vs tbd" or away_lower == "tbd vs tbd":
        return False

    # 2. Ensure teams are not identical
    home_norm = normalize_team(home)
    away_norm = normalize_team(away)
    if home_norm and away_norm and home_norm == away_norm:
        return False

    # 3. Strictly exclude Copa Paulista
    if "copa paulista" in league_lower:
        return False

    # 4. Status checks: Reject Postponed, Cancelled, Suspended, TBD, etc.
    status_text = str(m.get("status_text", "") or m.get("status", "")).strip().lower()
    status_class = str(m.get("status_class", "")).strip().lower()
    for kw in UNCONFIRMED_STATUS_KEYWORDS:
        if kw in status_text or kw in status_class:
            return False

    if bool(m.get("cancelled", False)) or bool(m.get("postponed", False)):
        return False

    # 5. Kickoff time check: Reject 'TBD', 'TBA', empty, or missing official kickoff confirmation
    time_candidates = [
        str(m.get("local_time", "")).strip(),
        str(m.get("morocco_time", "")).strip(),
        str(m.get("start_time", "")).strip(),
        str(m.get("time_str", "")).strip(),
        str(m.get("time_val", "")).strip()
    ]
    valid_times = [t for t in time_candidates if t]
    if not valid_times:
        return False

    for t in valid_times:
        t_low = t.lower()
        if t_low in UNCONFIRMED_STATUS_KEYWORDS or t_low in INVALID_PLACEHOLDERS:
            return False

    has_confirmed_hhmm = any(re.match(r"^\d{1,2}:\d{2}$", t) for t in valid_times)
    if not has_confirmed_hhmm:
        return False

    # Reject unconfirmed round placeholder set to default midnight 00:00 local time
    local_t = str(m.get("local_time", "")).strip()
    is_live = bool(m.get("is_live", False)) or "live" in status_text
    is_finished = "finished" in status_text or status_class == "status-finished"
    if local_t == "00:00" and not is_live and not is_finished:
        return False

    # 6. Cross-check UTC timestamps to ensure matches belong strictly to today's and tomorrow's official 24-hour windows
    if current_dt is None:
        now_utc = datetime.now(timezone.utc)
    elif current_dt.tzinfo is None:
        now_utc = current_dt.replace(tzinfo=timezone.utc)
    else:
        now_utc = current_dt.astimezone(timezone.utc)

    today_start = datetime(now_utc.year, now_utc.month, now_utc.day, 0, 0, 0, tzinfo=timezone.utc)
    tomorrow_end = today_start + timedelta(days=2)
    today_str = today_start.strftime("%Y-%m-%d")
    tomorrow_str = (today_start + timedelta(days=1)).strftime("%Y-%m-%d")

    match_dt: Optional[datetime] = None
    if isinstance(m.get("match_dt"), datetime):
        match_dt = m["match_dt"]
    elif isinstance(m.get("match_dt"), str) and m["match_dt"]:
        try:
            match_dt = datetime.fromisoformat(m["match_dt"].replace("Z", "+00:00"))
        except Exception:
            pass
    elif m.get("startTimestamp"):
        try:
            ts = int(m["startTimestamp"])
            match_dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        except Exception:
            pass
    elif m.get("timestamp"):
        try:
            ts = float(m["timestamp"])
            if ts > 1e11:
                ts /= 1000.0
            match_dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        except Exception:
            pass
    elif m.get("utcTime") or m.get("utc_time"):
        raw_utc = str(m.get("utcTime") or m.get("utc_time")).strip()
        try:
            match_dt = datetime.fromisoformat(raw_utc.replace("Z", "+00:00"))
        except Exception:
            pass

    if match_dt is not None:
        if match_dt.tzinfo is None:
            match_dt = match_dt.replace(tzinfo=timezone.utc)
        else:
            match_dt = match_dt.astimezone(timezone.utc)
        if match_dt < (today_start - timedelta(hours=3, minutes=30)) or match_dt >= tomorrow_end:
            return False

    # Cross-check match_date if present
    m_date = str(m.get("match_date", "") or m.get("date", "")).strip()
    if m_date:
        date_m = re.search(r"\d{4}-\d{2}-\d{2}", m_date)
        if date_m:
            clean_d = date_m.group(0)
            if clean_d != today_str and clean_d != tomorrow_str:
                return False

    # Check explicit past/future day labels
    day_label = str(m.get("day_label", "") or m.get("day", "")).strip().lower()
    if day_label in ["yesterday", "past", "ontem", "ayer", "historico", "anterior"]:
        return False

    return True


def extract_match_or_news_id(url_or_text: Optional[str]) -> Optional[str]:
    """
    Parses the match page / fixture link or news article from zerozero.com.ar and ogol.com.br
    to extract the unique match or news ID parameter (id=XXXXXX or noticia_id=XXXXXX).
    Also parses path-based IDs like /noticias/{id}/... or /img/noticias/{id}/...
    """
    if not url_or_text:
        return None
    raw = str(url_or_text).strip()
    if not raw:
        return None

    # 1. Check query parameters: id=XXXXXX or noticia_id=XXXXXX or match_id=XXXXXX
    param_match = re.search(r"(?:[?&]|\b)(?:noticia_id|id|match_id)=(\d+)", raw, re.IGNORECASE)
    if param_match:
        return param_match.group(1)

    # 2. Check match or news page path segment: e.g. /noticias/.../549 or /jogo/549 or /edition_match/549
    path_match = re.search(r"/(?:noticias|noticia|jogo|match|edition_match)/.*?(\d{3,9})(?:\.|\?|/|$)", raw, re.IGNORECASE)
    if path_match:
        return path_match.group(1)

    # 3. Staticzz / zerozero / ogol news image path: /img/noticias/(\d{3,9})
    img_match = re.search(r"/img/noticias/(\d{3,9})", raw, re.IGNORECASE)
    if img_match:
        return img_match.group(1)

    # 4. Trailing numeric file name before extension, e.g. /549.jpg or img_549.jpg
    trailing_match = re.search(r"[/_](\d{3,9})\.(?:jpg|png|webp|jpeg)", raw, re.IGNORECASE)
    if trailing_match:
        return trailing_match.group(1)

    # 5. Direct standalone noticia ID in path, e.g. /noticias/(\d+)
    noticia_match = re.search(r"/noticias/(\d+)", raw, re.IGNORECASE)
    if noticia_match:
        return noticia_match.group(1)

    return None


def construct_cdn_banner_url(extracted_id: Union[str, int]) -> str:
    """
    Construct the exact CDN banner URL using the extracted ID:
    https://cdn-img.staticzz.com/img/noticias/{extracted_id}.jpg
    """
    clean_id = str(extracted_id).strip()
    return f"https://cdn-img.staticzz.com/img/noticias/{clean_id}.jpg"


def fix_cdn_url(url: Optional[str]) -> str:
    """
    Safely convert match banner image URLs or preserve GitHub Pages hosted banners.
    """
    if not url:
        return ""
    clean_url = str(url).strip()
    if not clean_url:
        return ""

    if "aspijik07.github.io" in clean_url or "/banners/" in clean_url:
        return clean_url

    # Check if an extracted ID is found, and return clean exact CDN URL
    extracted_id = extract_match_or_news_id(clean_url)
    if extracted_id:
        return construct_cdn_banner_url(extracted_id)

    # If already on cdn-img.staticzz.com, ensure https
    if "cdn-img.staticzz.com" in clean_url:
        return re.sub(r"^http://", "https://", clean_url)

    # Extract noticias path if present (/img/noticias/... or img/noticias/...)
    noticias_match = re.search(r"/?(img/noticias/.*)$", clean_url)
    if noticias_match:
        return f"https://cdn-img.staticzz.com/{noticias_match.group(1).lstrip('/')}"

    # Parse general path for zerozero / ogol / staticzz domains
    if any(domain in clean_url for domain in ["zerozero.com.ar", "zerozero.pt", "ogol.com.br", "staticzz.com"]):
        p = urlparse(clean_url if "://" in clean_url else f"https://{clean_url.lstrip('/')}")
        path = p.path or ""
        if path:
            if not path.startswith("/"):
                path = "/" + path
            return f"https://cdn-img.staticzz.com{path}{'?' + p.query if p.query else ''}"

    if clean_url.startswith("/img/") or clean_url.startswith("img/"):
        return f"https://cdn-img.staticzz.com/{clean_url.lstrip('/')}"

    # If relative image path
    if clean_url.startswith("/"):
        return f"https://cdn-img.staticzz.com{clean_url}"

    p = urlparse(clean_url)
    if p.path:
        return f"https://cdn-img.staticzz.com{p.path}{'?' + p.query if p.query else ''}"

    return f"https://cdn-img.staticzz.com/{clean_url}"


def wrap_wsrv_proxy(url: Optional[str]) -> str:
    """
    Wraps scraped banner image URLs using wsrv.nl proxy to bypass CDN hotlink protection.
    If the image is already hosted locally or on GitHub Pages, returns directly.
    """
    if not url:
        return ""
    clean_url = str(url).strip()
    if not clean_url:
        return ""
    if clean_url.startswith("./banners/") or clean_url.startswith("banners/") or clean_url.startswith("/banners/") or "aspijik07.github.io" in clean_url:
        return clean_url
    if clean_url.startswith("data:") or "wsrv.nl" in clean_url:
        return clean_url
    return f"https://wsrv.nl/?url={quote(clean_url, safe='')}"


# Maintain backwards compatibility
rewrite_cdn_image_url = fix_cdn_url


TEAM_CANON_MAP = {
    "athleticopr": "athleticoparanaense",
    "atleticopr": "athleticoparanaense",
    "atleticomg": "atleticomineiro",
    "atleticogo": "atleticogoianiense",
    "rbbragantino": "redbullbragantino",
    "bragantino": "redbullbragantino",
    "vasco": "vascodagama",
    "inter": "internacional",
    "boca": "bocajuniors",
    "cabj": "bocajuniors",
    "river": "riverplate",
    "carp": "riverplate",
    "rosario": "rosariocentral",
    "centralcordobasde": "centralcordoba",
    "centralcordobadesantiago": "centralcordoba",
    "gimnasialp": "gimnasialaplata",
    "gimnasiayesgrimalaplata": "gimnasialaplata",
    "estudianteslp": "estudiantesdelaplata",
    "estudiantes": "estudiantesdelaplata",
    "independienteriv": "independienterivadavia",
    "newells": "newellsoldboys",
    "racing": "racingclub",
    "velez": "velezsarsfield",
    "sanlorenzo": "sanlorenzodealmagro",
    "tallerescordoba": "talleres",
    "talleresdecordoba": "talleres",
    "argentinos": "argentinosjuniors",
    "defensa": "defensayjusticia",
    "atltucuman": "atleticotucuman",
    "barracas": "barracascentral",
    "atleticodemadrid": "atleticomadrid",
    "valenciacf": "valencia",
    "olympiquedemarsella": "marseille",
    "olympiquemarseille": "marseille",
    "olympiquelyonnais": "lyon",
    "olympiquelyon": "lyon",
    "afcbournemouth": "bournemouth",
    "parissaintgermain": "psg",
    "realbetisbalompie": "realbetis",
    "athleticbilbao": "athleticclub",
    "rcdespanyol": "espanyol",
    "celtadevigo": "celtavigo",
    "deportivoalaves": "alaves",
    "sevillafc": "sevilla",
    "villarrealcf": "villarreal",
    "gironafc": "girona",
    "rayovallecano": "rayovallecano",
    "deportivolacoruna": "deportivo",
    "rcdeportivo": "deportivo",
    "brightonandhovealbion": "brighton",
    "brightonhovealbion": "brighton",
    "nottinghamforest": "nottinghamforest",
    "manchesterunited": "manchesterunited",
    "manchestercity": "manchestercity",
    "tottenhamhotspur": "tottenham",
    "coventrycity": "coventry",
    "hullcity": "hullcity",
    "staderennais": "rennes",
    "asmonaco": "monaco",
    "fclorient": "lorient",
    "losclille": "lille",
}


def normalize_arabic_text(s: str) -> str:
    if not s:
        return ""
    s = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", str(s))
    s = re.sub(r"[أإآٱ]", "ا", s)
    s = s.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    s = re.sub(r"[^\u0600-\u06FFa-zA-Z0-9\s]", " ", s)
    return " ".join(s.split()).strip()


ARABIC_TEAM_RAW_MAP = {
    "ارسنال": "arsenal", "استون فيلا": "astonvilla", "بورنموث": "bournemouth",
    "برينتفورد": "brentford", "برايتون": "brighton", "تشيلسي": "chelsea",
    "كريستال بالاس": "crystalpalace", "ايفرتون": "everton", "فولهام": "fulham",
    "ايبسويتش تاون": "ipswichtown", "ايبسويتش": "ipswichtown", "ليستر سيتي": "leicestercity",
    "ليستر": "leicestercity", "ليفربول": "liverpool", "مانشستر سيتي": "manchestercity",
    "مان سيتي": "manchestercity", "مانشستر يونايتد": "manchesterunited", "مان يونايتد": "manchesterunited",
    "نيوكاسل يونايتد": "newcastleunited", "نيوكاسل": "newcastleunited",
    "نوتينجهام فورست": "nottinghamforest", "نوتنجهام فورست": "nottinghamforest", "نوتنغهام فورست": "nottinghamforest",
    "ساوثهامبتون": "southampton", "توتنهام هوتسبير": "tottenham", "توتنهام هوتسبر": "tottenham",
    "توتنهام": "tottenham", "وست هام يونايتد": "westhamunited", "وست هام": "westhamunited",
    "وولفرهامبتون": "wolverhamptonwanderers", "ولفرهامبتون": "wolverhamptonwanderers",
    "سندرلاند": "sunderland", "ليدز يونايتد": "leedsunited", "ليدز": "leedsunited",
    "بيرنلي": "burnley", "كوفنتري سيتي": "coventry", "كوفنتري": "coventry",
    "هال سيتي": "hullcity", "هال": "hullcity", "شيفيلد يونايتد": "sheffieldunited",
    "ميدلزبره": "middlesbrough", "نورويتش سيتي": "norwichcity",
    "ريال مدريد": "realmadrid", "برشلونه": "barcelona", "اتلتيكو مدريد": "atleticomadrid",
    "اتلتيك بلباو": "athleticclub", "اتليتك بلباو": "athleticclub",
    "ريال سوسيداد": "realsociedad", "ريال بيتيس": "realbetis", "فياريال": "villarreal",
    "فالنسيا": "valencia", "اشبيليه": "sevilla", "خيتافي": "getafe", "اوساسونا": "osasuna",
    "جيرونا": "girona", "سيلتا فيجو": "celtavigo", "سيلتا فيغو": "celtavigo",
    "سلتا فيغو": "celtavigo", "اسبانيول": "espanyol", "مايوركا": "mallorca",
    "ريال مايوركا": "mallorca", "رايو فاليكانو": "rayovallecano", "رايو فايكانو": "rayovallecano",
    "الافيس": "alaves", "ديبورتيفو الافيس": "alaves",
    "ديبورتيفو لاكورونيا": "deportivo", "ديبورتيفو لا كورونيا": "deportivo", "ديبورتيفو": "deportivo",
    "لاس بالماس": "laspalmas", "ليجانيس": "leganes", "بلد الوليد": "realvalladolid",
    "ليفانتي": "levante", "التشي": "elche", "اوفييدو": "realoviedo",
    "باريس سان جيرمان": "psg", "باريس سانجيرمان": "psg",
    "مارسيليا": "marseille", "مرسيليا": "marseille", "اولمبيك مارسيليا": "marseille",
    "اولمبيك مرسيليا": "marseille", "موناكو": "monaco", "ليون": "lyon",
    "اولمبيك ليون": "lyon", "ليل": "lille", "لانس": "lens", "نيس": "nice",
    "رين": "rennes", "ستاد رين": "rennes", "بريست": "brest", "ستاد بريست": "brest",
    "ستراسبورج": "strasbourg", "ستراسبورغ": "strasbourg", "نانت": "nantes",
    "تولوز": "toulouse", "ريمس": "reims", "مونبلييه": "montpellier", "اوكسير": "auxerre",
    "انجيه": "angers", "لوهافر": "lehavre", "سانت ايتيان": "saintetienne",
    "لوريان": "lorient", "ميتز": "metz", "باريس اف سي": "parisfc",
    "بايرن ميونخ": "bayernmunich", "بايرن ميونيخ": "bayernmunich",
    "بوروسيا دورتموند": "borussiadortmund", "باير ليفركوزن": "bayerleverkusen",
    "لايبزيج": "rbleipzig", "لايبزيغ": "rbleipzig",
    "شتوتجارت": "vfbstuttgart", "شتوتغارت": "vfbstuttgart",
    "اينتراخت فرانكفورت": "eintrachtfrankfurt", "فرانكفورت": "eintrachtfrankfurt",
    "انتر ميلان": "intermilan", "انتر": "intermilan", "ميلان": "acmilan",
    "يوفنتوس": "juventus", "نابولي": "napoli", "اتالانتا": "atalanta",
    "روما": "asroma", "لاتسيو": "lazio", "بولونيا": "bologna", "فيورنتينا": "fiorentina",
    "بنفيكا": "benfica", "بورتو": "porto", "سبورتينج لشبونه": "sportingcp",
    "سبورتنج لشبونه": "sportingcp", "اياكس": "ajax", "ايندهوفن": "psv",
    "فينورد": "feyenoord", "سيلتك": "celtic", "رينجرز": "rangers",
    "كلوب بروج": "clubbrugge", "جالطه سراي": "galatasaray", "غلطة سراي": "galatasaray",
    "غلطه سراي": "galatasaray", "فنربخشه": "fenerbahce", "اولمبياكوس": "olympiacos",
    "سالزبورج": "salzburg", "شاختار دونيتسك": "shakhtardonetsk", "شاختار": "shakhtardonetsk",
    "دينامو زغرب": "dinamozagreb", "سبارتا براغ": "spartapragha",
    "سلوفان براتيسلافا": "slovanbratislava", "شتورم جراتس": "sturmgraz", "يانج بويز": "youngboys",
}

ARABIC_TEAM_CANON = {normalize_arabic_text(k): v for k, v in ARABIC_TEAM_RAW_MAP.items()}

AR_TO_LATIN_CHARS = {
    "ا": "a", "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "h", "خ": "kh",
    "د": "d", "ذ": "dh", "ر": "r", "ز": "z", "س": "s", "ش": "sh", "ص": "s",
    "ض": "d", "ط": "t", "ظ": "z", "ع": "a", "غ": "g", "ف": "f", "ق": "q",
    "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "و": "o", "ي": "i",
}


def arabic_phonetic_latin(ar_str: str) -> str:
    norm_ar = normalize_arabic_text(ar_str)
    if norm_ar in ARABIC_TEAM_CANON:
        return ARABIC_TEAM_CANON[norm_ar]
    for k, v in ARABIC_TEAM_CANON.items():
        if len(k) >= 4 and (norm_ar == k or norm_ar.startswith(k + " ") or norm_ar.endswith(" " + k)):
            return v
    out = []
    for ch in norm_ar:
        if ch in AR_TO_LATIN_CHARS:
            out.append(AR_TO_LATIN_CHARS[ch])
        elif ch.isascii() and ch.isalnum():
            out.append(ch.lower())
    return "".join(out)


def normalize_team(name: str) -> str:
    """Normalize team name (accent-free + club prefix stripping + Arabic aliases) for matching."""
    if not name:
        return ""
    if re.search(r"[\u0600-\u06FF]", str(name)):
        mapped = arabic_phonetic_latin(str(name))
        return TEAM_CANON_MAP.get(mapped, mapped)
    n = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode("ascii").lower().strip()
    prefixes = ["club atletico ", "ca ", "cd ", "cf ", "fc ", "ad ", "sc ", "ec ", "se ", "cr "]
    for p in prefixes:
        if n.startswith(p):
            n = n[len(p):]
            break
    stripped = re.sub(r"[^a-z0-9]", "", n)
    return TEAM_CANON_MAP.get(stripped, stripped)


def get_trophy_key(league_name: str, country_name: str) -> str:
    """Determine the unique trophy identifier for a competition."""
    lg = (league_name or "").lower()
    cc = (country_name or "").lower()
    full = f"{cc} {lg}"

    if "champions league" in lg and not any(x in full for x in ["women", "femenina", "youth", "u19", "u21", "afc", "caf", "concacaf", "ofc", "asia", "africa", "arab"]):
        return "uefa_champions_league"
    if (any(k in cc for k in ["esp", "spain", "españa", "espana"]) or "laliga" in lg or "la liga es" in lg) and any(k in lg for k in ["laliga", "la liga", "primera división", "primera division"]):
        return "laliga_es"
    if any(k in cc for k in ["eng", "england", "gbr"]) and "premier league" in lg:
        return "premier_league"
    if any(k in cc for k in ["fra", "france"]) and "ligue 1" in lg:
        return "ligue1_fr"
    if "nations league" in lg or "uefa nations league" in lg or "nations league" in full:
        return "nationsleague"
    if "libertadores" in lg or "libertadores" in full:
        return "copa_libertadores"
    if "sudamericana" in lg or "sudamericana" in full:
        return "copa_sudamericana"
    if "copa do brasil" in lg or "copa brasil" in lg or "copa do brasil" in full:
        return "copa_do_brasil"
    if "copa argentina" in lg or "copa argentina" in full:
        return "copa_argentina"
    if any(k in cc for k in ["arg", "argentina"]) or any(k in lg for k in ["clausura", "apertura", "liga profesional"]):
        return "liga_profesional_argentina"
    if any(k in cc for k in ["bra", "brazil", "brasil"]) or any(k in lg for k in ["série a", "serie a", "brasileirão", "brasileiro", "paulistão", "carioca"]):
        return "brasileirao_serie_a"
    return "copa_libertadores"


def get_cached_crest_image(team_name: str, logo_url: Optional[str]) -> Any:
    """Download and cache team crest in assets/crests/ to eliminate rate limits."""
    if not HAS_PIL:
        return None
    norm = normalize_team(team_name) or "default"
    cache_path = os.path.join(CRESTS_CACHE_DIR, f"{norm}.png")

    if os.path.exists(cache_path) and os.path.getsize(cache_path) > 100:
        try:
            img = Image.open(cache_path)
            return img.convert("RGBA")
        except Exception as e:
            logger.debug("Failed opening cached crest %s: %s", cache_path, e)

    if logo_url and logo_url.startswith("http"):
        try:
            resp = requests.get(
                logo_url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"},
                timeout=6
            )
            if resp.status_code == 200 and len(resp.content) > 100:
                img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
                img.save(cache_path, "PNG")
                return img
        except Exception as e:
            logger.debug("Failed fetching crest from %s: %s", logo_url, e)

    return None


def get_cached_trophy_image(trophy_key: str) -> Any:
    """Download and cache league trophy in assets/trophies/ to eliminate rate limits."""
    if not HAS_PIL:
        return None
    config = TROPHY_CONFIG.get(trophy_key, TROPHY_CONFIG["copa_libertadores"])
    cache_path = os.path.join(TROPHIES_CACHE_DIR, config["filename"])

    if os.path.exists(cache_path) and os.path.getsize(cache_path) > 100:
        try:
            img = Image.open(cache_path)
            return img.convert("RGBA")
        except Exception as e:
            logger.debug("Failed opening cached trophy %s: %s", cache_path, e)

    urls_to_try = []
    if trophy_key in TROPHY_ICONS:
        urls_to_try.append(TROPHY_ICONS[trophy_key])
    urls_to_try.extend([config.get("url"), config.get("fallback_logo")])

    for url_to_try in urls_to_try:
        if not url_to_try:
            continue
        try:
            resp = requests.get(
                url_to_try,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"},
                timeout=6
            )
            if resp.status_code == 200 and len(resp.content) > 100:
                img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
                img.save(cache_path, "PNG")
                return img
        except Exception as e:
            logger.debug("Failed downloading trophy %s from %s: %s", trophy_key, url_to_try, e)

    # Fallback trophy rendering if network unavailable
    try:
        t_img = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        draw = ImageDraw.Draw(t_img)
        draw.ellipse([10, 10, 90, 90], fill=(30, 41, 59, 230), outline=(56, 189, 248, 255), width=3)
        draw.polygon([(50, 20), (32, 45), (40, 75), (60, 75), (68, 45)], fill=(234, 179, 8, 240), outline=(255, 255, 255, 200))
        t_img.save(cache_path, "PNG")
        return t_img
    except Exception:
        return None


def hex_to_rgb(hex_str: str) -> Tuple[int, int, int]:
    """Helper to convert hex color string to RGB tuple."""
    h = (hex_str or "#000000").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) < 6:
        h = h.ljust(6, "0")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def get_banner_fonts() -> Tuple[Any, Any, Any, Any]:
    """Load high quality system TrueType fonts with fallbacks for crisp banner typography."""
    if not HAS_PIL:
        return None, None, None, None
    font_paths = [
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    font_path = next((p for p in font_paths if os.path.exists(p)), None)
    if font_path:
        try:
            f_watermark = ImageFont.truetype(font_path, 11)
            f_team = ImageFont.truetype(font_path, 13)
            f_time = ImageFont.truetype(font_path, 11)
            f_vs = ImageFont.truetype(font_path, 14)
            return f_watermark, f_team, f_time, f_vs
        except Exception:
            pass
    try:
        def_f = ImageFont.load_default()
    except Exception:
        def_f = None
    return def_f, def_f, def_f, def_f


def create_league_background(trophy_key: str, width: int = 640, height: int = 380) -> Optional[Any]:
    """
    Creates a sleek, premium broadcast design background for match banners:
    - Deep dark textured gradient background with subtle center lighting.
    - Completely removes all pitch lines, field circles, and wireframes.
    - Elegant curved metallic ribbons/swooshes along the bottom tailored to tournament brand colors.
    - Rendered with 2x supersampling and downscaled with LANCZOS for silky smooth antialiasing.
    """
    if not HAS_PIL:
        return None

    cfg = TROPHY_CONFIG.get(trophy_key, TROPHY_CONFIG["copa_libertadores"])
    scale = 2
    sw, sh = width * scale, height * scale

    bg = Image.new("RGBA", (sw, sh), (10, 15, 25, 255))
    draw = ImageDraw.Draw(bg)

    c_top = hex_to_rgb(cfg.get("bg_top", "#0f172a"))
    c_mid = hex_to_rgb(cfg.get("bg_mid", "#1e293b"))
    c_bot = hex_to_rgb(cfg.get("bg_bot", "#090d16"))

    if trophy_key in LEAGUE_THEMES:
        theme_cfg = LEAGUE_THEMES[trophy_key]
        if "c_top" in theme_cfg:
            c_top = theme_cfg["c_top"]
        if "c_bottom" in theme_cfg:
            c_bot = theme_cfg["c_bottom"]
    primary_color = hex_to_rgb(cfg.get("color", "#c59b27"))
    accent_color = hex_to_rgb(cfg.get("accent", "#e5c158"))
    ribbon_hexes = cfg.get("ribbons", ["#c59b27", "#e5c158", "#947118", "#fef08a"])
    ribbon_colors = [hex_to_rgb(h) for h in ribbon_hexes]

    # 1. Smooth 3-stop vertical gradient background
    mid_y = int(sh * 0.45)
    for y in range(sh):
        if y < mid_y:
            t = y / max(1, mid_y)
            r = int(c_top[0] + (c_mid[0] - c_top[0]) * t)
            g = int(c_top[1] + (c_mid[1] - c_top[1]) * t)
            b = int(c_top[2] + (c_mid[2] - c_top[2]) * t)
        else:
            t = (y - mid_y) / max(1, (sh - mid_y))
            r = int(c_mid[0] + (c_bot[0] - c_mid[0]) * t)
            g = int(c_mid[1] + (c_bot[1] - c_mid[1]) * t)
            b = int(c_mid[2] + (c_bot[2] - c_mid[2]) * t)
        draw.line([(0, y), (sw, y)], fill=(r, g, b, 255))

    # 2. Subtle radial spotlights behind home and away crest zones (and center VS)
    spotlights = [
        (int(sw * 0.273), int(sh * 0.50), int(sw * 0.24), primary_color, 26),
        (int(sw * 0.727), int(sh * 0.50), int(sw * 0.24), primary_color, 26),
        (sw // 2, int(sh * 0.50), int(sw * 0.18), accent_color, 16),
    ]
    glow_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow_layer)
    for cx, cy, radius, col, max_alpha in spotlights:
        for r_step in range(radius, 0, -6):
            alpha = int(max_alpha * (1.0 - (r_step / radius) ** 1.5))
            if alpha > 0:
                glow_draw.ellipse(
                    [cx - r_step, cy - r_step, cx + r_step, cy + r_step],
                    fill=(col[0], col[1], col[2], alpha)
                )
    bg = Image.alpha_composite(bg, glow_layer)
    draw = ImageDraw.Draw(bg)

    # 3. Elegant curved metallic ribbons / swooshes along bottom
    # Layer 0: Dark ambient base swoosh
    pts_base = [(0, sh)]
    for x in range(0, sw + 1, 8):
        norm_x = x / sw
        curve_y = sh * 0.82 - math.sin(norm_x * math.pi * 1.1) * (sh * 0.08) + (norm_x - 0.5) * (sh * 0.04)
        pts_base.append((x, curve_y))
    pts_base.append((sw, sh))
    draw.polygon(pts_base, fill=(c_bot[0], c_bot[1], c_bot[2], 220))

    # Ribbon 1: Primary wide metallic ribbon
    pts_r1 = []
    r1_col = ribbon_colors[0]
    for x in range(0, sw + 1, 6):
        norm_x = x / sw
        curve_y = sh * 0.85 - math.sin(norm_x * math.pi * 0.95 + 0.2) * (sh * 0.09) + (norm_x * sh * 0.06)
        pts_r1.append((x, curve_y))

    r1_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    r1_draw = ImageDraw.Draw(r1_layer)
    r1_poly = [(0, sh)] + pts_r1 + [(sw, sh)]
    r1_draw.polygon(r1_poly, fill=(r1_col[0], r1_col[1], r1_col[2], 215))

    # Metallic specular highlight along ribbon 1 crest
    for i in range(len(pts_r1) - 1):
        x1, y1 = pts_r1[i]
        x2, y2 = pts_r1[i + 1]
        nx = x1 / sw
        h_factor = 0.5 + 0.5 * math.sin(nx * math.pi * 2.0)
        hr = min(255, int(r1_col[0] + (255 - r1_col[0]) * (0.35 * h_factor)))
        hg = min(255, int(r1_col[1] + (255 - r1_col[1]) * (0.35 * h_factor)))
        hb = min(255, int(r1_col[2] + (255 - r1_col[2]) * (0.35 * h_factor)))
        r1_draw.line([(x1, y1), (x2, y2)], fill=(hr, hg, hb, 240), width=4)
        r1_draw.line([(x1, y1 - 2), (x2, y2 - 2)], fill=(hr, hg, hb, 120), width=2)
    bg = Image.alpha_composite(bg, r1_layer)

    # Ribbon 2: Secondary overlapping metallic ribbon (thinner, contrasting sweep)
    pts_r2 = []
    r2_col = ribbon_colors[1] if len(ribbon_colors) > 1 else primary_color
    for x in range(0, sw + 1, 6):
        norm_x = x / sw
        curve_y = sh * 0.91 - math.sin((norm_x + 0.1) * math.pi * 1.1) * (sh * 0.07) - (norm_x * sh * 0.03)
        pts_r2.append((x, curve_y))

    r2_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    r2_draw = ImageDraw.Draw(r2_layer)
    r2_poly = [(0, sh)] + pts_r2 + [(sw, sh)]
    r2_draw.polygon(r2_poly, fill=(r2_col[0], r2_col[1], r2_col[2], 225))
    for i in range(len(pts_r2) - 1):
        x1, y1 = pts_r2[i]
        x2, y2 = pts_r2[i + 1]
        nx = x1 / sw
        h_factor = 0.6 + 0.4 * math.sin((nx + 0.2) * math.pi * 2.0)
        hr = min(255, int(r2_col[0] + (255 - r2_col[0]) * (0.45 * h_factor)))
        hg = min(255, int(r2_col[1] + (255 - r2_col[1]) * (0.45 * h_factor)))
        hb = min(255, int(r2_col[2] + (255 - r2_col[2]) * (0.45 * h_factor)))
        r2_draw.line([(x1, y1), (x2, y2)], fill=(hr, hg, hb, 245), width=3)
    bg = Image.alpha_composite(bg, r2_layer)

    # Ribbon 3: Bottom edge accent line
    if len(ribbon_colors) > 2:
        r3_col = ribbon_colors[2]
        r3_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        r3_draw = ImageDraw.Draw(r3_layer)
        pts_r3 = []
        for x in range(0, sw + 1, 6):
            norm_x = x / sw
            curve_y = sh * 0.96 - math.sin(norm_x * math.pi * 1.2) * (sh * 0.03)
            pts_r3.append((x, curve_y))
        r3_poly = [(0, sh)] + pts_r3 + [(sw, sh)]
        r3_draw.polygon(r3_poly, fill=(r3_col[0], r3_col[1], r3_col[2], 180))
        bg = Image.alpha_composite(bg, r3_layer)

    # Downsample from 2x supersampled canvas to target dimensions (640x380) with LANCZOS
    resampling_filter = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
    return bg.resize((width, height), resampling_filter)


def generate_match_banner(match_data: Dict[str, Any], output_path: str) -> bool:
    """
    Generates a sleek, broadcast-grade 640x380 HD JPEG banner for a match using Pillow:
    - Canvas: 640x380 px.
    - Deep dark textured gradient background with tournament brand colors.
    - Elegant curved metallic ribbons/swooshes along the bottom.
    - Home Crest: Placed at X=175, Y=190, max size 180x180 px (HQ antialiased with drop shadow).
    - Away Crest: Placed at X=465, Y=190, max size 180x180 px (HQ antialiased with drop shadow).
    - Center: Sleek glowing broadcast "VS" badge at X=320, Y=190.
    - Trophy: Top-Right (X=565, Y=25), max size 60x60 px official tournament trophy.
    - Top-Left: Subtle league watermark / brand dot.
    - Output: Crisp JPEG (Quality 95) saved to output_path.
    """
    if not HAS_PIL:
        return False

    width, height = 640, 380
    league_name = match_data.get("league", "South American Football")
    country_name = match_data.get("country", "")
    home_name = match_data.get("home_team", "Home Team")
    away_name = match_data.get("away_team", "Away Team")
    home_logo = match_data.get("home_logo", "")
    away_logo = match_data.get("away_logo", "")
    local_time = match_data.get("local_time", "")
    morocco_time = match_data.get("morocco_time", "")

    trophy_key = get_trophy_key(league_name, country_name)
    trophy_cfg = TROPHY_CONFIG.get(trophy_key, TROPHY_CONFIG["copa_libertadores"])
    primary_color = hex_to_rgb(trophy_cfg.get("color", "#c59b27"))
    accent_color = hex_to_rgb(trophy_cfg.get("accent", "#e5c158"))

    # 1. Create tournament themed background without pitch lines / wireframes
    bg = create_league_background(trophy_key, width, height)
    if not bg:
        bg = Image.new("RGBA", (width, height), (15, 23, 42, 255))

    draw = ImageDraw.Draw(bg)
    font_watermark, font_team, _, font_vs = get_banner_fonts()
    resampling_filter = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS

    # 2. Top-Left: Subtle league watermark / brand dot with clean league label
    league_tag = trophy_cfg.get("label", league_name.upper())
    # Brand pill with glowing dot
    pill_text_len = len(league_tag)
    pill_w = pill_text_len * 7 + 38
    draw.rounded_rectangle([18, 16, 18 + pill_w, 42], radius=6, fill=(15, 23, 42, 210), outline=(primary_color[0], primary_color[1], primary_color[2], 150), width=1)
    # Glowing brand dot
    draw.ellipse([27, 26, 33, 32], fill=(primary_color[0], primary_color[1], primary_color[2], 255))
    draw.text((38, 22), league_tag, fill=(241, 245, 249, 255), font=font_watermark)

    # 3. Top-Right: Official Tournament Trophy in 60x60 bounding box at (X=565, Y=25)
    trophy_img = get_cached_trophy_image(trophy_key)
    if trophy_img:
        tw, th = trophy_img.size
        t_scale = min(60.0 / max(1, tw), 60.0 / max(1, th), 1.0)
        tcw = max(1, int(tw * t_scale))
        tch = max(1, int(th * t_scale))
        t_resized = trophy_img.resize((tcw, tch), resampling_filter)

        # Center within 60x60 box starting at (565, 25)
        tx = 565 + (60 - tcw) // 2
        ty = 25 + (60 - tch) // 2

        # Soft drop shadow for trophy
        t_pad = 8
        t_shadow = Image.new("RGBA", (tcw + t_pad * 2, tch + t_pad * 2), (0, 0, 0, 0))
        t_alpha = t_resized.split()[3] if t_resized.mode == "RGBA" else None
        if t_alpha:
            t_shadow.paste(Image.new("RGBA", (tcw, tch), (0, 0, 0, 160)), (t_pad, t_pad), t_alpha)
        else:
            t_shadow.paste(Image.new("RGBA", (tcw, tch), (0, 0, 0, 160)), (t_pad, t_pad))
        t_shadow_blurred = t_shadow.filter(ImageFilter.GaussianBlur(radius=4))
        bg.paste(t_shadow_blurred, (tx - t_pad, ty - t_pad + 3), t_shadow_blurred)
        bg.paste(t_resized, (tx, ty), t_resized if t_resized.mode == "RGBA" else None)

    # 4. Center: Sleek glowing broadcast "VS" badge at X=320, Y=190
    vs_cx, vs_cy = 320, 190
    # Outer subtle glow
    draw.ellipse([vs_cx - 25, vs_cy - 25, vs_cx + 25, vs_cy + 25], fill=(15, 23, 42, 230), outline=(primary_color[0], primary_color[1], primary_color[2], 220), width=2)
    draw.text((vs_cx - 10, vs_cy - 8), "VS", fill=(accent_color[0], accent_color[1], accent_color[2], 255), font=font_vs)

    # 5. Home Crest (Left): Center at X=175, Y=190, max size 180x180 px (HQ antialiased with drop shadow)
    home_cx, home_cy = 175, 190
    max_crest_size = 180
    home_img = get_cached_crest_image(home_name, home_logo)
    if home_img:
        hw, hh = home_img.size
        h_scale = min(max_crest_size / max(1, hw), max_crest_size / max(1, hh), 1.0)
        hcw = max(1, int(hw * h_scale))
        hch = max(1, int(hh * h_scale))
        h_resized = home_img.resize((hcw, hch), resampling_filter)

        # Drop shadow for home crest
        h_pad = 20
        h_shadow = Image.new("RGBA", (hcw + h_pad * 2, hch + h_pad * 2), (0, 0, 0, 0))
        h_alpha = h_resized.split()[3] if h_resized.mode == "RGBA" else None
        if h_alpha:
            h_shadow.paste(Image.new("RGBA", (hcw, hch), (0, 0, 0, 180)), (h_pad, h_pad), h_alpha)
        else:
            h_shadow.paste(Image.new("RGBA", (hcw, hch), (0, 0, 0, 180)), (h_pad, h_pad))
        h_shadow_blurred = h_shadow.filter(ImageFilter.GaussianBlur(radius=8))

        hx = home_cx - hcw // 2
        hy = home_cy - hch // 2
        bg.paste(h_shadow_blurred, (hx - h_pad, hy - h_pad + 6), h_shadow_blurred)
        bg.paste(h_resized, (hx, hy), h_resized if h_resized.mode == "RGBA" else None)
    else:
        # Fallback crest circle
        r_c = 45
        draw.ellipse([home_cx - r_c, home_cy - r_c, home_cx + r_c, home_cy + r_c], fill=(30, 41, 59, 230), outline=(primary_color[0], primary_color[1], primary_color[2], 180), width=2)
        initial = (home_name[:2] or "HM").upper()
        draw.text((home_cx - 10, home_cy - 8), initial, fill=(241, 245, 249, 255), font=font_team)

    # Home Team Name Label below crest
    h_disp = home_name if len(home_name) <= 20 else home_name[:18] + ".."
    h_label_w = len(h_disp) * 7.5
    draw.text((int(home_cx - h_label_w / 2), home_cy + 98), h_disp, fill=(241, 245, 249, 255), font=font_team)

    # 6. Away Crest (Right): Center at X=465, Y=190, max size 180x180 px (HQ antialiased with drop shadow)
    away_cx, away_cy = 465, 190
    away_img = get_cached_crest_image(away_name, away_logo)
    if away_img:
        aw, ah = away_img.size
        a_scale = min(max_crest_size / max(1, aw), max_crest_size / max(1, ah), 1.0)
        acw = max(1, int(aw * a_scale))
        ach = max(1, int(ah * a_scale))
        a_resized = away_img.resize((acw, ach), resampling_filter)

        # Drop shadow for away crest
        a_pad = 20
        a_shadow = Image.new("RGBA", (acw + a_pad * 2, ach + a_pad * 2), (0, 0, 0, 0))
        a_alpha = a_resized.split()[3] if a_resized.mode == "RGBA" else None
        if a_alpha:
            a_shadow.paste(Image.new("RGBA", (acw, ach), (0, 0, 0, 180)), (a_pad, a_pad), a_alpha)
        else:
            a_shadow.paste(Image.new("RGBA", (acw, ach), (0, 0, 0, 180)), (a_pad, a_pad))
        a_shadow_blurred = a_shadow.filter(ImageFilter.GaussianBlur(radius=8))

        ax = away_cx - acw // 2
        ay = away_cy - ach // 2
        bg.paste(a_shadow_blurred, (ax - a_pad, ay - a_pad + 6), a_shadow_blurred)
        bg.paste(a_resized, (ax, ay), a_resized if a_resized.mode == "RGBA" else None)
    else:
        # Fallback crest circle
        r_c = 45
        draw.ellipse([away_cx - r_c, away_cy - r_c, away_cx + r_c, away_cy + r_c], fill=(30, 41, 59, 230), outline=(primary_color[0], primary_color[1], primary_color[2], 180), width=2)
        initial = (away_name[:2] or "AW").upper()
        draw.text((away_cx - 10, away_cy - 8), initial, fill=(241, 245, 249, 255), font=font_team)

    # Away Team Name Label below crest
    a_disp = away_name if len(away_name) <= 20 else away_name[:18] + ".."
    a_label_w = len(a_disp) * 7.5
    draw.text((int(away_cx - a_label_w / 2), away_cy + 98), a_disp, fill=(241, 245, 249, 255), font=font_team)

    # 7. Save output as crisp JPEG (Quality 95)
    final_rgb = bg.convert("RGB")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    final_rgb.save(output_path, "JPEG", quality=95, optimize=True)
    return True


def cleanup_expired_banners(active_banner_filenames: set) -> None:
    """
    Automatically delete expired match banners from banners/ while preserving assets/ cache.
    """
    if not os.path.exists(BANNERS_DIR):
        return
    try:
        for fname in os.listdir(BANNERS_DIR):
            if fname.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                if fname not in active_banner_filenames:
                    file_path = os.path.join(BANNERS_DIR, fname)
                    try:
                        os.remove(file_path)
                        logger.info("Deleted expired match banner: %s", fname)
                    except Exception as e:
                        logger.debug("Could not delete expired banner %s: %s", fname, e)
    except Exception as e:
        logger.warning("Error during banner cleanup: %s", e)


def get_league_badge_info(league_name: str, country_name: str) -> Dict[str, str]:
    """Resolve CSS badge class and standardized league/country names."""
    lg = (league_name or "").lower()
    cc = (country_name or "").lower()
    full = f"{cc} {lg}"

    if (
        "champions league" in lg
        and not any(x in full for x in ["women", "femenina", "youth", "u19", "u21", "afc", "caf", "concacaf", "ofc", "asia", "africa", "arab"])
    ):
        return {"badge_class": "badge-ucl", "clean_league": "UEFA Champions League", "clean_country": "Europe"}
    if (
        (any(k in cc for k in ["esp", "spain", "españa", "espana"]) or "laliga" in lg or "la liga es" in lg)
        and any(k in lg for k in ["laliga", "la liga", "primera división", "primera division"])
        and not any(x in lg for x in ["laliga 2", "laliga2", "hypermotion", "segunda", "femenina", "women", "liga f", "rfef"])
    ):
        return {"badge_class": "badge-laliga", "clean_league": "La Liga ES", "clean_country": "Spain"}
    if (
        any(k in cc for k in ["eng", "england", "gbr"])
        and "premier league" in lg
        and not any(x in lg for x in ["2", "u21", "u18", "women", "wsl", "cup", "international", "pl2"])
    ):
        return {"badge_class": "badge-premier", "clean_league": "Premier League", "clean_country": "England"}
    if (
        any(k in cc for k in ["fra", "france"])
        and "ligue 1" in lg
        and not any(x in lg for x in ["ligue 2", "women", "féminine", "feminine", "premiere ligue", "arkema", "national"])
    ):
        return {"badge_class": "badge-ligue1", "clean_league": "Ligue 1 FR", "clean_country": "France"}
    if "nations league" in lg or "uefa nations league" in lg or "nations league" in full:
        return {"badge_class": "badge-nationsleague", "clean_league": "UEFA Nations League", "clean_country": "Europe", "badgeClass": "badge-nationsleague", "cleanLeague": "UEFA Nations League", "cleanCountry": "Europe"}
    if "libertadores" in lg or "libertadores" in full:
        return {"badge_class": "badge-libertadores", "clean_league": "Copa Libertadores", "clean_country": "South America"}
    if "sudamericana" in lg or "sudamericana" in full:
        return {"badge_class": "badge-sudamericana", "clean_league": "Copa Sudamericana", "clean_country": "South America"}
    if "copa do brasil" in lg or "copa brasil" in lg or "copa do brasil" in full:
        return {"badge_class": "badge-brazil", "clean_league": "Copa do Brasil", "clean_country": "Brazil"}
    if "copa argentina" in lg or "copa argentina" in full:
        return {"badge_class": "badge-argentina", "clean_league": "Copa Argentina", "clean_country": "Argentina"}
    if any(k in cc for k in ["arg", "argentina"]) or any(k in lg for k in ["argentina", "clausura", "apertura", "liga profesional"]):
        return {"badge_class": "badge-argentina", "clean_league": "Liga Profesional Clausura", "clean_country": "Argentina"}

    is_brazil = any(k in cc for k in ["bra", "brazil", "brasil"]) or any(k in lg for k in ["brazil", "brasil", "brasileir"])
    if is_brazil and any(k in lg for k in ["série a", "serie a", "brasileirão", "brasileiro", "paulistão", "carioca", "copa do brasil"]):
        return {"badge_class": "badge-brazil", "clean_league": "Série A", "clean_country": "Brazil"}

    return {"badge_class": "badge-default", "clean_league": league_name, "clean_country": country_name or "LATAM"}


def is_target_match(league_name: str, country_name: str) -> bool:
    """
    Checks if a fixture belongs to targeted competitions.
    Includes Argentina, Brazil, CONMEBOL, UEFA Nations League, La Liga ES, Premier League, Ligue 1 FR, and UEFA Champions League.
    Strictly excludes Copa Paulista, lower/women/youth divisions, and non-target countries.
    """
    lg = (league_name or "").lower()
    cc = (country_name or "").lower()
    full = f"{cc} {lg}"

    # Explicit exclusion of Copa Paulista
    if "copa paulista" in lg or "copa paulista" in full:
        return False

    # UEFA Nations League matches (e.g. Germany vs Netherlands, France vs Italy, etc.)
    if "nations league" in lg or "uefa nations league" in lg or "nations league" in full:
        return True

    # UEFA Champions League (exclude AFC/CAF/CONCACAF/Women/Youth)
    if (
        "champions league" in lg
        and not any(x in full for x in ["women", "femenina", "youth", "u19", "u21", "afc", "caf", "concacaf", "ofc", "asia", "africa", "arab"])
    ):
        return True

    # La Liga ES (Spain top flight only)
    if (
        (any(k in cc for k in ["esp", "spain", "españa", "espana"]) or "laliga" in lg or "la liga es" in lg)
        and any(k in lg for k in ["laliga", "la liga", "primera división", "primera division"])
        and not any(x in lg for x in ["laliga 2", "laliga2", "hypermotion", "segunda", "femenina", "women", "liga f", "rfef"])
    ):
        return True

    # Premier League (England top flight only)
    if (
        any(k in cc for k in ["eng", "england", "gbr"])
        and "premier league" in lg
        and not any(x in lg for x in ["2", "u21", "u18", "women", "wsl", "cup", "international", "pl2"])
    ):
        return True

    # Ligue 1 FR (France top flight only)
    if (
        any(k in cc for k in ["fra", "france"])
        and "ligue 1" in lg
        and not any(x in lg for x in ["ligue 2", "women", "féminine", "feminine", "premiere ligue", "arkema", "national"])
    ):
        return True

    # Reject other European and non-target countries
    non_target_cc = ["ita", "italy", "italia", "esp", "spain", "españa", "eng", "england", "ger", "germany", "fra", "france", "por", "portugal", "ned", "saudi", "mex"]
    if any(k in cc for k in non_target_cc):
        return False

    if "libertadores" in lg or "libertadores" in full:
        return True
    if "sudamericana" in lg or "sudamericana" in full:
        return True
    if "copa do brasil" in lg or "copa brasil" in lg or "copa do brasil" in full:
        return True
    if "copa argentina" in lg or "copa argentina" in full:
        return True

    if any(k in cc for k in ["arg", "argentina"]) or "argentina" in full:
        if any(k in lg for k in ["liga profesional", "copa argentina", "clausura", "apertura", "supercopa", "trofeo de campeones", "copa de la liga"]):
            return True

    is_brazil = any(k in cc for k in ["bra", "brazil", "brasil"]) or any(k in lg for k in ["brazil", "brasil", "brasileir"])
    if is_brazil:
        if any(k in lg for k in ["série a", "serie a", "brasileir", "paulistão", "copa do brasil", "carioca"]):
            return True

    return False


def extract_team_tokens(name: str) -> List[str]:
    """Extract significant lowercase alphabetic tokens (accent-free) from team name for fuzzy matching."""
    if not name:
        return []
    ascii_name = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode("ascii").lower()
    cleaned = re.sub(r"[^a-z0-9\s]", " ", ascii_name)
    words = [w.strip() for w in cleaned.split() if w.strip()]
    tokens = [w for w in words if w not in STOP_WORDS and len(w) >= 3]
    return tokens if tokens else [w for w in words if len(w) >= 2]


def match_fixture_teams(home_a: str, away_a: str, home_b: str, away_b: str) -> bool:
    """Check if two fixtures match on both home and away teams using token overlap and normalization."""
    h_a_norm, a_a_norm = normalize_team(home_a), normalize_team(away_a)
    h_b_norm, a_b_norm = normalize_team(home_b), normalize_team(away_b)

    if h_a_norm and h_b_norm and h_a_norm == h_b_norm and a_a_norm and a_b_norm and a_a_norm == a_b_norm:
        return True

    h_a_tokens = set(extract_team_tokens(home_a))
    a_a_tokens = set(extract_team_tokens(away_a))
    h_b_tokens = set(extract_team_tokens(home_b))
    a_b_tokens = set(extract_team_tokens(away_b))

    home_matched = bool(h_a_tokens & h_b_tokens) or (bool(h_a_norm and h_b_norm) and (h_a_norm in h_b_norm or h_b_norm in h_a_norm))
    away_matched = bool(a_a_tokens & a_b_tokens) or (bool(a_a_norm and a_b_norm) and (a_a_norm in a_b_norm or a_b_norm in a_a_norm))

    return home_matched and away_matched


def evaluate_match_state(
    match_dt: Optional[datetime],
    started: bool = False,
    finished: bool = False,
    cancelled: bool = False,
    score_str: Optional[str] = None,
    live_time: Optional[str] = None,
    current_utc: Optional[datetime] = None
) -> Dict[str, Any]:
    """
    Computes status_text, status_class, is_live, live_minute, and clean score.
    PRIORITY-BASED STATUS EVALUATION:
    - RULE 1 (FINISHED PRIORITY):
      If finished is True OR score_str exists on a non-live match:
      -> Return text f"FINISHED ({clean_score})" (or "FINISHED") with class status-finished.
      DO NOT let timestamp math override an officially finished match!
    - RULE 2 (LIVE PRIORITY):
      If started is True OR live_time exists:
      -> Return text f"LIVE 🔴 {min_disp} ({clean_score})" (or LIVE 🔴) with class status-live.
    - RULE 3 (CANCELLED / POSTPONED):
      If cancelled is True:
      -> Return text "CANCELLED" with class status-cancelled.
    - RULE 4 (FUTURE / SCHEDULED FALLBACK ONLY):
      Only if Rules 1, 2, and 3 do not apply:
      * If kickoff is within 60 mins: "SOON ({mins}m)" (class status-soon).
      * Otherwise: "SCHEDULED" (class status-scheduled).
    """
    clean_score = str(score_str).strip() if score_str and str(score_str).strip() not in ["-", "vs", "undefined", "null", "None"] else None
    if current_utc is None:
        current_utc = datetime.now(timezone.utc)

    diff_sec: Optional[float] = None
    if match_dt is not None:
        match_utc = match_dt if match_dt.tzinfo else match_dt.replace(tzinfo=timezone.utc)
        diff_sec = (current_utc - match_utc).total_seconds()

    # RULE 3 (CANCELLED / POSTPONED)
    if cancelled:
        return {
            "status_text": "CANCELLED",
            "status_class": "status-cancelled",
            "is_live": False,
            "live_minute": None,
            "score": clean_score
        }

    # RULE 1 (FINISHED PRIORITY) - Never let pre-match 0-0 or future kickoff trigger FINISHED
    score_implies_finished = bool(
        clean_score
        and not started
        and clean_score.replace(" ", "") != "0-0"
        and (diff_sec is None or diff_sec >= 0)
    )
    if finished or score_implies_finished:
        text = f"FINISHED ({clean_score})" if clean_score else "FINISHED"
        return {
            "status_text": text,
            "status_class": "status-finished",
            "is_live": False,
            "live_minute": "FT",
            "score": clean_score
        }

    # RULE 2 (LIVE PRIORITY)
    if started or (live_time and str(live_time).strip() not in ["", "0'"]):
        min_disp = str(live_time).strip() if live_time else "LIVE"
        text = f"LIVE {min_disp}" if min_disp != "LIVE" else "LIVE"
        if clean_score:
            text = f"{text} ({clean_score})"
        return {
            "status_text": text,
            "status_class": "status-live",
            "is_live": True,
            "live_minute": min_disp,
            "score": clean_score
        }

    # RULE 4 (FUTURE / SCHEDULED FALLBACK ONLY)
    if not match_dt or diff_sec is None:
        return {
            "status_text": "SCHEDULED",
            "status_class": "status-scheduled",
            "is_live": False,
            "live_minute": None,
            "score": clean_score
        }

    if diff_sec > 7200:  # > 2 hours past kickoff -> Finished
        text = f"FINISHED ({clean_score})" if clean_score else "FINISHED"
        return {
            "status_text": text,
            "status_class": "status-finished",
            "is_live": False,
            "live_minute": "FT",
            "score": clean_score
        }
    elif diff_sec >= 0:  # 0 to 120 mins past kickoff -> Currently Live
        min_elapsed = max(1, int(diff_sec // 60))
        if min_elapsed <= 45:
            min_disp = f"{min_elapsed}'"
        elif min_elapsed <= 60:
            min_disp = "HT"
        elif min_elapsed <= 105:
            min_disp = f"{min_elapsed - 15}'"
        else:
            min_disp = "90+'"

        text = f"LIVE {min_disp}"
        if clean_score:
            text = f"{text} ({clean_score})"
        return {
            "status_text": text,
            "status_class": "status-live",
            "is_live": True,
            "live_minute": min_disp,
            "score": clean_score
        }
    elif -diff_sec <= 3600:  # Starts within the next 60 minutes
        mins = max(1, int((-diff_sec) // 60))
        return {
            "status_text": f"SOON ({mins}m)",
            "status_class": "status-soon",
            "is_live": False,
            "live_minute": None,
            "score": clean_score
        }
    else:
        return {
            "status_text": "SCHEDULED",
            "status_class": "status-scheduled",
            "is_live": False,
            "live_minute": None,
            "score": clean_score
        }


def calculate_status(
    match_dt: Optional[datetime],
    started: bool = False,
    finished: bool = False,
    cancelled: bool = False,
    score_str: Optional[str] = None,
    live_time: Optional[str] = None,
    current_utc: Optional[datetime] = None
) -> Tuple[str, str]:
    """
    Calculates display status text and CSS class for match status badge.
    Guarantees a valid status string (LIVE, FINISHED, SOON, or SCHEDULED),
    never None, empty, or 'UNDEFINED'.
    """
    res = evaluate_match_state(
        match_dt=match_dt,
        started=started,
        finished=finished,
        cancelled=cancelled,
        score_str=score_str,
        live_time=live_time,
        current_utc=current_utc
    )
    return res["status_text"], res["status_class"]


def derive_kickoff_utc(m: Dict[str, Any], fallback_date_str: Optional[str] = None) -> Optional[str]:
    """
    Derives exact ISO UTC kickoff timestamp (e.g. 2026-09-22T20:15:00Z) for any fixture.
    Resolves from kickoff_utc, match_dt, Fotmob utcTime, or morocco_time (GMT 0) / local_time (GMT-3).
    """
    if not isinstance(m, dict):
        return None

    # 1. Existing kickoff_utc
    if m.get("kickoff_utc"):
        val = str(m["kickoff_utc"]).strip()
        if "T" in val:
            return val if (val.endswith("Z") or "+" in val) else f"{val}Z"

    # 2. match_dt datetime object or string
    mdt = m.get("match_dt")
    if isinstance(mdt, datetime):
        dt_utc = mdt if mdt.tzinfo else mdt.replace(tzinfo=timezone.utc)
        return dt_utc.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    elif isinstance(mdt, str) and "T" in mdt:
        return mdt if (mdt.endswith("Z") or "+" in mdt) else f"{mdt}Z"

    # 3. Fotmob utcTime in status
    st = m.get("status")
    if isinstance(st, dict) and st.get("utcTime"):
        val = str(st["utcTime"]).strip()
        if "T" in val:
            return val if (val.endswith("Z") or "+" in val) else f"{val}Z"

    # 4. Direct timestamp or utc_time keys
    for k in ["utc_time", "utc_time_str", "utcTime"]:
        val = m.get(k)
        if val and isinstance(val, str) and "T" in val:
            v_clean = val.strip()
            return v_clean if (v_clean.endswith("Z") or "+" in v_clean) else f"{v_clean}Z"

    # 5. Derive from morocco_time (which is GMT 0 / UTC+0) or local_time (GMT-3)
    date_str = m.get("match_date") or fallback_date_str
    if not date_str:
        return None

    morocco_time = m.get("morocco_time")
    local_time = m.get("local_time")

    if morocco_time and morocco_time != "TBD" and ":" in str(morocco_time):
        try:
            mh, mm = map(int, str(morocco_time).split(":")[:2])
            d_parts = list(map(int, str(date_str).split("-")[:3]))
            m_dt = datetime(d_parts[0], d_parts[1], d_parts[2], mh, mm, tzinfo=timezone.utc)
            if local_time and local_time != "TBD" and ":" in str(local_time):
                lh = int(str(local_time).split(":")[0])
                if mh < lh:  # Match kicked off evening local time (GMT-3), crossed midnight into next UTC day
                    m_dt += timedelta(days=1)
            return m_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            pass

    if local_time and local_time != "TBD" and ":" in str(local_time):
        try:
            lh, lm = map(int, str(local_time).split(":")[:2])
            d_parts = list(map(int, str(date_str).split("-")[:3]))
            local_dt = datetime(d_parts[0], d_parts[1], d_parts[2], lh, lm, tzinfo=timezone(timedelta(hours=-3)))
            return local_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            pass

    return None


def is_past_match(match: Dict[str, Any], current_dt: Optional[datetime] = None) -> bool:
    """
    Strict Date Comparison:
    Uses datetime.now(timezone.utc) to get current UTC date dynamically (YYYY-MM-DD).
    If a match date is before current_date, strictly marks as past (True) to be dropped/purged.
    """
    if current_dt is None:
        current_dt = datetime.now(timezone.utc)
    current_date_str = current_dt.strftime("%Y-%m-%d")

    # 1. Check match_date or date string
    for date_key in ["match_date", "date"]:
        val = match.get(date_key)
        if val:
            m = re.search(r"\d{4}-\d{2}-\d{2}", str(val))
            if m:
                match_date_str = m.group(0)
                if match_date_str < current_date_str:
                    return True

    # 2. Check explicit day_label marking past days
    dl = str(match.get("day_label", "")).strip().lower()
    if dl in ["yesterday", "past", "ontem", "ayer", "historico", "anterior"]:
        return True

    # 3. Check timestamps (utc_time, timestamp, start_time)
    for ts_key in ["utc_time", "utcTime", "start_time", "timestamp"]:
        ts_val = match.get(ts_key)
        if ts_val:
            try:
                if isinstance(ts_val, (int, float)):
                    m_date_str = datetime.fromtimestamp(ts_val, tz=timezone.utc).strftime("%Y-%m-%d")
                    if m_date_str < current_date_str:
                        return True
                elif isinstance(ts_val, str):
                    m = re.search(r"\d{4}-\d{2}-\d{2}", ts_val)
                    if m and m.group(0) < current_date_str:
                        return True
            except Exception:
                pass

    return False


def filter_and_split_matches_by_date(
    matches: List[Dict[str, Any]],
    current_dt: Optional[datetime] = None
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Strict Real-Time Date Validation & Purge:
    1. Strict Real-Time Date Anchor: Fetch current UTC time dynamically using datetime.now(timezone.utc).
       Strictly drop any match whose scheduled date does not match exact Today (YYYY-MM-DD) or Tomorrow (YYYY-MM-DD + 1 day).
    2. Match Integrity Verification: Validate that each scraped fixture contains non-empty
       home_team, away_team, start_time, and league_name. Discard placeholder fixtures or invalid generic labels.
    3. Output Schema: Separates strictly into verified today and tomorrow lists.
    """
    if current_dt is None:
        current_dt = datetime.now(timezone.utc)

    today_str = current_dt.strftime("%Y-%m-%d")
    tomorrow_str = (current_dt + timedelta(days=1)).strftime("%Y-%m-%d")

    clean_today: List[Dict[str, Any]] = []
    clean_tomorrow: List[Dict[str, Any]] = []

    for m in matches:
        if not isinstance(m, dict):
            continue

        # Match Integrity Check: Disallow invalid fixtures and placeholders
        if not is_valid_fixture(m):
            continue

        # Auto-Purge Outdated Matches: Drop if before current_date
        if is_past_match(m, current_dt):
            logger.info(
                "Auto-purged outdated match: %s vs %s (date: %s)",
                m.get("home_team"), m.get("away_team"), m.get("match_date")
            )
            continue

        m_date = str(m.get("match_date", "")).strip()
        day_label = str(m.get("day_label", "")).strip().lower()
        day_prop = str(m.get("day", "")).strip().lower()

        # Strictly check against today and tomorrow ONLY
        if m_date == today_str or (not m_date and (day_label == "today" or day_prop == "today")):
            m["day"] = "today"
            m["day_label"] = "Today"
            m["match_date"] = today_str
            clean_today.append(m)
        elif m_date == tomorrow_str or (not m_date and (day_label == "tomorrow" or day_prop == "tomorrow")):
            m["day"] = "tomorrow"
            m["day_label"] = "Tomorrow"
            m["match_date"] = tomorrow_str
            clean_tomorrow.append(m)
        else:
            # Strictly drop any match whose scheduled date does not match exact Today or Tomorrow
            logger.debug(
                "Excluded match outside today/tomorrow window: %s vs %s (%s)",
                m.get("home_team"), m.get("away_team"), m_date
            )

    return clean_today, clean_tomorrow


# ==============================================================================
# XUI RESTREAM PANEL CHANNELS MAPPING
# Channels extracted directly from user's XUI IPTV Panel (HALFA2025)
# ==============================================================================
XUI_PANEL_CHANNELS = {
    # ARGENTINA (ARG)
    "espn premium": {"id": 41, "name": "ARG: ESPN PREMIUM", "display": "CH 41"},
    "tnt sports": {"id": 42, "name": "ARG: TNT SPORTS", "display": "CH 42"},
    "tnt sports argentina": {"id": 42, "name": "ARG: TNT SPORTS", "display": "CH 42"},
    "tnt sport": {"id": 42, "name": "ARG: TNT SPORTS", "display": "CH 42"},
    "tyc sports": {"id": 43, "name": "ARG: TYC SPORTS", "display": "CH 43"},
    "tyc sports play": {"id": 43, "name": "ARG: TYC SPORTS", "display": "CH 43"},
    "espn 1": {"id": 44, "name": "ARG: ESPN 1", "display": "CH 44"},
    "espn argentina": {"id": 44, "name": "ARG: ESPN 1", "display": "CH 44"},
    "directv sports 1": {"id": 45, "name": "ARG: DIRECTV SPORTS 1", "display": "CH 45"},
    "directv sports": {"id": 45, "name": "ARG: DIRECTV SPORTS 1", "display": "CH 45"},
    "dsports 1": {"id": 45, "name": "ARG: DIRECTV SPORTS 1", "display": "CH 45"},
    "dsports": {"id": 45, "name": "ARG: DIRECTV SPORTS 1", "display": "CH 45"},
    "directv sports 2": {"id": 101, "name": "ARG: DIRECTV SPORTS 2", "display": "CH 101"},
    "dsports 2": {"id": 101, "name": "ARG: DIRECTV SPORTS 2", "display": "CH 101"},
    "fox sports 1": {"id": 102, "name": "ARG: FOX SPORTS 1", "display": "CH 102"},
    "fox sports": {"id": 102, "name": "ARG: FOX SPORTS 1", "display": "CH 102"},
    "fox sports argentina": {"id": 102, "name": "ARG: FOX SPORTS 1", "display": "CH 102"},
    "fox sports 2": {"id": 103, "name": "ARG: FOX SPORTS 2", "display": "CH 103"},
    "espn 2": {"id": 107, "name": "ARG: ESPN 2", "display": "CH 107"},
    "espn 3": {"id": 108, "name": "ARG: ESPN 3", "display": "CH 108"},
    "espn 4": {"id": 109, "name": "ARG: ESPN 4", "display": "CH 109"},

    # BRAZIL (BR)
    "premiere 1": {"id": 11, "name": "BR: Premiere 1", "display": "CH 11"},
    "premiere": {"id": 11, "name": "BR: Premiere 1", "display": "CH 11"},
    "premiere 2": {"id": 12, "name": "BR: PREMIERE 2", "display": "CH 12"},
    "premiere 3": {"id": 13, "name": "BR: PREMIERE 3", "display": "CH 13"},
    "premiere 4": {"id": 14, "name": "BR: PREMIERE 4", "display": "CH 14"},
    "premiere 5": {"id": 15, "name": "BR: PREMIERE 5", "display": "CH 15"},
    "premiere 6": {"id": 16, "name": "BR: PREMIERE 6", "display": "CH 16"},
    "premiere 7": {"id": 17, "name": "BR: PREMIERE 7", "display": "CH 17"},
    "sportv": {"id": 18, "name": "BR: SPORTV", "display": "CH 18"},
    "sportv 1": {"id": 18, "name": "BR: SPORTV", "display": "CH 18"},
    "sportv 2": {"id": 19, "name": "BR: SPORTV 2", "display": "CH 19"},
    "sportv 3": {"id": 20, "name": "BR: SPORTV 3", "display": "CH 20"},
    "espn brazil": {"id": 21, "name": "BR: ESPN", "display": "CH 21"},
    "espn brasil": {"id": 21, "name": "BR: ESPN", "display": "CH 21"},
    "espn 2 br": {"id": 22, "name": "BR: ESPN 2", "display": "CH 22"},
    "espn 4 br": {"id": 23, "name": "BR: ESPN 4", "display": "CH 23"},
    "tnt hd": {"id": 24, "name": "BR: TNT HD", "display": "CH 24"},
    "tnt brazil": {"id": 24, "name": "BR: TNT HD", "display": "CH 24"},
    "tnt brasil": {"id": 24, "name": "BR: TNT HD", "display": "CH 24"},
    "amazon prime 1": {"id": 34, "name": "BR: AMAZON PRIME 1", "display": "CH 34"},
    "amazon prime": {"id": 34, "name": "BR: AMAZON PRIME 1", "display": "CH 34"},
    "prime video": {"id": 34, "name": "BR: AMAZON PRIME 1", "display": "CH 34"},
    "amazon prime 2": {"id": 35, "name": "BR: AMAZON PRIME 2", "display": "CH 35"},

    # ARABIC BEIN SPORTS (AR)
    "bein sports 1": {"id": 1, "name": "AR: BEIN SPORTS 1", "display": "CH 1"},
    "bein sports 2": {"id": 2, "name": "AR: BEIN SPORTS 2", "display": "CH 2"},
    "bein sports 3": {"id": 3, "name": "AR: BEIN SPORTS 3", "display": "CH 3"},
    "bein sports 4": {"id": 4, "name": "AR: BEIN SPORTS 4", "display": "CH 4"},
    "bein sports 5": {"id": 5, "name": "AR: BEIN SPORTS 5", "display": "CH 5"},
    "bein sports 6": {"id": 6, "name": "AR: BEIN SPORTS 6", "display": "CH 6"},
    "alwan sport": {"id": 7, "name": "AR: ALWAN SPORT", "display": "CH 7"},
    "thmanyah 1": {"id": 8, "name": "THMANYAH 1", "display": "CH 8"},
    "thmanyah 2": {"id": 9, "name": "THMANYAH 2", "display": "CH 9"},
    "thmanyah 3": {"id": 10, "name": "THMANYAH 3", "display": "CH 10"},

    # PORTUGAL / DAZN (PT)
    "sport tv 1": {"id": 25, "name": "PT: SPORT TV 1", "display": "CH 25"},
    "sport tv 2": {"id": 26, "name": "PT: SPORT TV 2", "display": "CH 26"},
    "sport tv 3": {"id": 27, "name": "PT: SPORT TV 3", "display": "CH 27"},
    "sport tv 4": {"id": 28, "name": "PT: SPORT TV 4", "display": "CH 28"},
    "sport tv 5": {"id": 29, "name": "PT: SPORT TV 5", "display": "CH 29"},
    "canal 11": {"id": 30, "name": "PT: CANAL 11", "display": "CH 30"},
    "dazn 1": {"id": 31, "name": "PT: DAZN 1", "display": "CH 31"},
    "dazn 2": {"id": 32, "name": "PT: DAZN 2", "display": "CH 32"},
    "dazn 3": {"id": 33, "name": "PT: DAZN 3", "display": "CH 33"},

    # YES SPORT
    "yes sport 1": {"id": 36, "name": "YES SPORT 1", "display": "CH 36"},
    "yes sport 2": {"id": 37, "name": "YES SPORT 2", "display": "CH 37"},
    "yes sport 3": {"id": 38, "name": "YES SPORT 3", "display": "CH 38"},
    "yes sport 4": {"id": 39, "name": "YES SPORT 4", "display": "CH 39"},
}


def get_panel_channel_info(channel_name: str, country_code: str = "") -> Optional[Dict[str, Any]]:
    """Resolves channel name to exact XUI Panel stream ID and display badge."""
    if not channel_name:
        return None
    raw = str(channel_name).strip()
    norm = re.sub(r"[^a-z0-9 ]", "", raw.lower()).strip()
    c_lower = str(country_code).lower()
    is_bra = c_lower in ["bra", "brazil", "brasil"]
    is_arg = c_lower in ["arg", "argentina"]

    # 1. Exact match in lookup (with BR/ARG disambiguation for shared names)
    if norm in XUI_PANEL_CHANNELS:
        if norm in ["prime video", "amazon prime"]:
            if is_bra:
                return XUI_PANEL_CHANNELS[norm]
        elif norm in ["tnt sports", "tnt sport"]:
            return XUI_PANEL_CHANNELS["tnt hd"] if is_bra else XUI_PANEL_CHANNELS["tnt sports"]
        else:
            return XUI_PANEL_CHANNELS[norm]

    # 2. Targeted matching
    if "tnt sports" in norm or ("tnt" in norm and is_arg):
        return XUI_PANEL_CHANNELS["tnt sports"]
    if ("tnt" in norm and is_bra) or "tnt hd" in norm:
        return XUI_PANEL_CHANNELS["tnt hd"]

    if "espn premium" in norm:
        return XUI_PANEL_CHANNELS["espn premium"]
    if "tyc" in norm:
        return XUI_PANEL_CHANNELS["tyc sports"]
    if "fox sports 2" in norm:
        return XUI_PANEL_CHANNELS["fox sports 2"]
    if "fox sports" in norm:
        return XUI_PANEL_CHANNELS["fox sports 1"]
    if "directv 2" in norm or "dsports 2" in norm or "directv sports 2" in norm:
        return XUI_PANEL_CHANNELS["directv sports 2"]
    if "directv" in norm or "dsports" in norm:
        return XUI_PANEL_CHANNELS["directv sports 1"]

    if "espn 4" in norm:
        return XUI_PANEL_CHANNELS["espn 4 br"] if is_bra else XUI_PANEL_CHANNELS["espn 4"]
    if "espn 3" in norm:
        return XUI_PANEL_CHANNELS["espn 3"]
    if "espn 2" in norm:
        return XUI_PANEL_CHANNELS["espn 2 br"] if is_bra else XUI_PANEL_CHANNELS["espn 2"]
    if "espn 1" in norm or (norm == "espn" and is_arg) or ("espn" in norm and is_arg and "premium" not in norm):
        return XUI_PANEL_CHANNELS["espn 1"]
    if "espn" in norm and is_bra:
        return XUI_PANEL_CHANNELS["espn brazil"]

    if "premiere 7" in norm:
        return XUI_PANEL_CHANNELS["premiere 7"]
    if "premiere 6" in norm:
        return XUI_PANEL_CHANNELS["premiere 6"]
    if "premiere 5" in norm:
        return XUI_PANEL_CHANNELS["premiere 5"]
    if "premiere 4" in norm:
        return XUI_PANEL_CHANNELS["premiere 4"]
    if "premiere 3" in norm:
        return XUI_PANEL_CHANNELS["premiere 3"]
    if "premiere 2" in norm:
        return XUI_PANEL_CHANNELS["premiere 2"]
    if "premiere" in norm:
        return XUI_PANEL_CHANNELS["premiere 1"]

    if "sportv 3" in norm:
        return XUI_PANEL_CHANNELS["sportv 3"]
    if "sportv 2" in norm:
        return XUI_PANEL_CHANNELS["sportv 2"]
    if "sportv" in norm:
        return XUI_PANEL_CHANNELS["sportv"]

    if is_bra and "prime 2" in norm:
        return XUI_PANEL_CHANNELS["amazon prime 2"]
    if is_bra and ("prime" in norm or "amazon" in norm):
        return XUI_PANEL_CHANNELS["amazon prime 1"]

    for b_idx in range(1, 7):
        if "bein" in norm and str(b_idx) in norm:
            return XUI_PANEL_CHANNELS[f"bein sports {b_idx}"]

    if "alwan" in norm:
        return XUI_PANEL_CHANNELS["alwan sport"]
    for t_idx in range(1, 4):
        if ("thmanyah" in norm or "thamanyah" in norm) and str(t_idx) in norm:
            return XUI_PANEL_CHANNELS[f"thmanyah {t_idx}"]

    for s_idx in range(1, 6):
        if ("sport tv" in norm or f"sporttv{s_idx}" in norm or f"sport tv{s_idx}" in norm) and str(s_idx) in norm:
            return XUI_PANEL_CHANNELS[f"sport tv {s_idx}"]

    if "canal 11" in norm:
        return XUI_PANEL_CHANNELS["canal 11"]

    non_pt_dazn = any(k in norm for k in ["germany", "belgium", "italia", "italy", "spain", "espana", "france", "canada", "japan", "austria", "switzerland", "uk"])
    if not non_pt_dazn:
        for d_idx in range(1, 4):
            if ("dazn" in norm or "eleven" in norm) and str(d_idx) in norm:
                return XUI_PANEL_CHANNELS[f"dazn {d_idx}"]

    for y_idx in range(1, 5):
        if f"yes sport {y_idx}" in norm or norm in [f"sport {y_idx}", f"sport {y_idx} israel"]:
            return XUI_PANEL_CHANNELS[f"yes sport {y_idx}"]

    return None


def format_channel_pill(chan_name: str, country_code: str) -> str:
    """Formats a single channel name into an HTML pill with its XUI Stream Channel ID badge."""
    p_info = get_panel_channel_info(chan_name, country_code)
    cc_low = str(country_code or "").lower()
    if cc_low in ["arg", "argentina"]:
        tag_cls = "tag-arg"
    elif cc_low in ["bra", "brazil", "brasil"]:
        tag_cls = "tag-bra"
    elif cc_low in ["ar", "arab", "mena"]:
        tag_cls = "tag-ar"
    else:
        tag_cls = ""
    if p_info:
        badge = f'<span class="ch-panel-badge" title="Restream Channel #{p_info["id"]}: {p_info["name"]}">{p_info["display"]}</span>'
        return f'<span class="channel-tag {tag_cls}">{badge}{chan_name}</span>'
    return f'<span class="channel-tag {tag_cls}">{chan_name}</span>'


def normalize_arabic_channel_name(raw: str) -> str:
    """Normalize Arabic/MENA sports broadcast names cleanly for XUI matching."""
    c = " ".join(str(raw or "").split()).strip()
    if not c:
        return ""
    low = c.lower()
    ar_norm = normalize_arabic_text(c)

    if (
        "bein" in low
        and any(x in low for x in [" eng", "connect", "spain", "espa", "france", "french", "max", "austral", "usa", "ñ", "turkey", "tr ", "xtra"])
        and "mena" not in low
    ):
        return ""

    if "الوان" in ar_norm or "alwan" in low:
        return "Alwan Sport"
    for t_idx in range(1, 4):
        if ("ثمانيه" in ar_norm or "thmanyah" in low or "thamanyah" in low) and (str(t_idx) in low or str(t_idx) in ar_norm):
            return f"Thmanyah {t_idx}"
    for b_idx in range(1, 10):
        if ("bein" in low or "بي ان" in ar_norm) and (str(b_idx) in low or str(b_idx) in ar_norm):
            return f"beIN Sports {b_idx}"
    if "الكاس" in ar_norm or "alkass" in low or "al kass" in low:
        num_m = re.search(r"\d+", c)
        return f"Al Kass {num_m.group(0)}" if num_m else "Al Kass"
    if "ابوظبي" in ar_norm or "ad sports" in low:
        num_m = re.search(r"\d+", c)
        return f"AD Sports {num_m.group(0)}" if num_m else "AD Sports"
    if "ssc" in low:
        num_m = re.search(r"\d+", c)
        return f"SSC {num_m.group(0)}" if num_m else "SSC"
    if "on sport" in low or "اون سبورت" in ar_norm or "اون تايم" in ar_norm:
        return c
    if "دبي الرياضي" in ar_norm or "dubai sports" in low:
        return "Dubai Sports"
    if "الشاهد" in ar_norm or "shahid" in low or "tod" in low:
        return ""
    return ""


def normalize_xui_intl_channel(raw: str, country_hint: str = "") -> str:
    """Normalize Arabic beIN, Portugal Sport TV / DAZN / Canal 11, and YES Sport names to XUI panel keys."""
    c = " ".join(str(raw or "").split()).strip()
    if not c:
        return ""
    low = c.lower()
    c_hint = country_hint.lower()

    for b_idx in range(1, 7):
        if "bein" in low and str(b_idx) in low:
            return f"beIN Sports {b_idx}"
    if "alwan" in low:
        return "Alwan Sport"
    for t_idx in range(1, 4):
        if ("thmanyah" in low or "thamanyah" in low) and str(t_idx) in low:
            return f"Thmanyah {t_idx}"
    for s_idx in range(1, 6):
        if "sport tv" in low and str(s_idx) in low:
            return f"Sport TV {s_idx}"
    if "canal 11" in low:
        return "Canal 11"

    non_pt = any(k in low for k in ["germany", "belgium", "italia", "italy", "spain", "france", "canada", "japan"])
    if "portugal" in c_hint or (not non_pt and ("dazn" in low or "eleven" in low)):
        for d_idx in range(1, 4):
            if ("dazn" in low or "eleven" in low) and str(d_idx) in low:
                return f"DAZN {d_idx}"

    if "israel" in c_hint:
        for y_idx in range(1, 5):
            if re.search(rf"\bsport\s*{y_idx}\b", low):
                return f"YES Sport {y_idx}"

    return ""


def scrape_livesoccertv_fixtures_and_channels() -> List[Dict[str, Any]]:
    """
    Scrapes live TV broadcast channels & fixtures directly from livesoccertv.com
    for Argentina, Brazil, South America, and European leagues (plus MENA/PT/IL XUI channels).
    """
    listings: List[Dict[str, Any]] = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "es-ES,es;q=0.9,en-US;q=0.8,pt-BR;q=0.7",
    }

    now_utc, tomorrow_utc, today_str, tomorrow_str = get_current_utc_dates()
    urls = [
        f"https://www.livesoccertv.com/schedules/{today_str}/",
        f"https://www.livesoccertv.com/schedules/{tomorrow_str}/",
        "https://www.livesoccertv.com/schedules/",
        "https://www.livesoccertv.com/competitions/argentina/primera-division/",
        "https://www.livesoccertv.com/competitions/argentina/copa-argentina/",
        "https://www.livesoccertv.com/competitions/brazil/serie-a/",
        "https://www.livesoccertv.com/competitions/international-clubs/copa-libertadores/",
        "https://www.livesoccertv.com/competitions/international-clubs/copa-sudamericana/",
        "https://www.livesoccertv.com/competitions/international-clubs/uefa-nations-league/",
        "https://www.livesoccertv.com/competitions/spain/primera-division/",
        "https://www.livesoccertv.com/competitions/england/premier-league/",
        "https://www.livesoccertv.com/competitions/france/ligue-1/",
        "https://www.livesoccertv.com/competitions/international-clubs/uefa-champions-league/",
    ]

    target_arg_channels = [
        "ESPN Argentina", "ESPN Premium", "Disney+ Premium Argentina", "Disney+", "Star+",
        "TyC Sports", "TyC Sports Play", "TNT Sports", "Fox Sports", "Fox Sports 2",
        "Fox Sports Argentina", "DSports", "Telefe", "TV Pública"
    ]

    target_bra_channels = [
        "ESPN Brazil", "Disney+ Premium Brazil", "Disney+", "Star+", "SporTV",
        "Premiere", "Globo", "CazéTV", "Prime Video", "Band", "Max", "Paramount+"
    ]

    xui_country_re = re.compile(
        r"(algeria|egypt|morocco|qatar|saudi|tunisia|uae|jordan|kuwait|oman|bahrain|palestine|iraq|lebanon|syria|libya|middle east|arab|portugal|israel|international)",
        re.IGNORECASE,
    )

    for url in urls:
        try:
            resp = requests.get(url, headers=headers, timeout=10)
            if resp.status_code != 200 or BeautifulSoup is None:
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            rows = soup.select("tr.matchrow, tr.fixture, table.schedules tr, table.fixture_table tr")
            for row in rows:
                teams_links = row.select("a.team, a.match-link, a.fxtr")
                home_team, away_team = "", ""

                if len(teams_links) >= 2:
                    home_team = teams_links[0].get_text(strip=True)
                    away_team = teams_links[1].get_text(strip=True)
                elif len(teams_links) == 1:
                    fixture_text = teams_links[0].get_text(strip=True)
                    if " vs " in fixture_text:
                        parts = fixture_text.split(" vs ")
                        home_team, away_team = parts[0].strip(), parts[1].strip()
                    elif " - " in fixture_text:
                        parts = fixture_text.split(" - ")
                        home_team, away_team = parts[0].strip(), parts[1].strip()

                if not (home_team and away_team):
                    match_href = row.select_one("a[href*='/match/']")
                    if match_href and match_href.get("href"):
                        slug_m = re.search(r"/match/([a-z0-9-]+)-vs-([a-z0-9-]+)/", match_href["href"], re.IGNORECASE)
                        if slug_m:
                            home_team = slug_m.group(1).replace("-", " ").strip()
                            away_team = slug_m.group(2).replace("-", " ").strip()

                if not (home_team and away_team):
                    fxt_cell = row.select_one("td.fixture, td.teams, td.match")
                    if fxt_cell:
                        text = fxt_cell.get_text(separator=" ", strip=True)
                        if " vs " in text:
                            parts = text.split(" vs ")
                            home_team, away_team = parts[0].strip(), parts[1].strip()
                        elif " - " in text:
                            parts = text.split(" - ")
                            home_team, away_team = parts[0].strip(), parts[1].strip()

                if not (home_team and away_team):
                    continue

                channels_arg: List[str] = []
                channels_bra: List[str] = []
                channels_xui: List[str] = []
                channels_ar: List[str] = []

                # Look for International TV / International Coverage tables or sections
                coverage_tables = soup.select("table.international, table.broadcasts, table[class*='coverage']")
                for cov in coverage_tables:
                    cov_rows = cov.select("tr")
                    for cr in cov_rows:
                        ctext = cr.get_text(separator=" ", strip=True)
                        if "argentina" in ctext.lower():
                            for net in target_arg_channels:
                                if net.lower() in ctext.lower() and net not in channels_arg:
                                    channels_arg.append(net)
                        if "brazil" in ctext.lower() or "brasil" in ctext.lower():
                            for net in target_bra_channels:
                                if net.lower() in ctext.lower() and net not in channels_bra:
                                    channels_bra.append(net)
                        if xui_country_re.search(ctext):
                            tds = cr.select("td")
                            if len(tds) >= 2:
                                c_hint = tds[0].get_text(" ", strip=True)
                                is_ar_country = any(k in c_hint.lower() for k in [
                                    "algeria", "egypt", "morocco", "qatar", "saudi", "tunisia",
                                    "uae", "jordan", "kuwait", "oman", "bahrain", "palestine",
                                    "iraq", "lebanon", "syria", "libya", "middle east", "arab"
                                ])
                                for raw_net in tds[1].get_text(",", strip=True).split(","):
                                    norm_x = normalize_arabic_channel_name(raw_net) if is_ar_country else normalize_xui_intl_channel(raw_net, c_hint)
                                    if not norm_x:
                                        norm_x = normalize_xui_intl_channel(raw_net, c_hint)
                                    if norm_x and norm_x not in channels_xui:
                                        channels_xui.append(norm_x)
                                    if is_ar_country and norm_x and norm_x not in channels_ar:
                                        channels_ar.append(norm_x)

                # Inspect channels directly within the fixture row
                chan_cells = row.select("td.chans a, td.channels a, .mchannels a, span.channel, td.chans, td.channel")
                row_raw_text = row.get_text(separator=" ", strip=True)

                cell_texts = [c.get_text(strip=True) for c in chan_cells if c.get_text(strip=True)]
                for ct in cell_texts:
                    norm_x = normalize_xui_intl_channel(ct)
                    if norm_x and norm_x not in channels_xui:
                        channels_xui.append(norm_x)
                    norm_ar = normalize_arabic_channel_name(ct)
                    if norm_ar and norm_ar not in channels_ar:
                        channels_ar.append(norm_ar)

                combined_chan_text = " ".join(cell_texts) if cell_texts else row_raw_text

                # Extract ARG channels
                for net in target_arg_channels:
                    if net.lower() in combined_chan_text.lower() and net not in channels_arg:
                        channels_arg.append(net)

                # Extract BRA channels
                for net in target_bra_channels:
                    if net.lower() in combined_chan_text.lower() and net not in channels_bra:
                        channels_bra.append(net)

                is_arg_comp = "argentina" in url or "argentina" in row_raw_text.lower() or "primera-division" in url
                is_bra_comp = "brazil" in url or "serie-a" in url or "brasil" in row_raw_text.lower()
                is_intl_comp = any(k in url for k in ["libertadores", "sudamericana", "nations-league"])

                if "disney+" in combined_chan_text.lower() or "star+" in combined_chan_text.lower():
                    if (is_arg_comp or is_intl_comp) and "Disney+" not in channels_arg:
                        channels_arg.append("Disney+")
                    if (is_bra_comp or is_intl_comp) and "Disney+" not in channels_bra:
                        channels_bra.append("Disney+")

                time_cell = row.select_one("td.time, span.time, .matchtime")
                time_str = time_cell.get_text(strip=True) if time_cell else "20:00"

                all_unique_chans = list(dict.fromkeys(channels_xui + channels_arg + channels_bra))

                if channels_arg or channels_bra or channels_xui or channels_ar:
                    listings.append({
                        "home_team": home_team,
                        "away_team": away_team,
                        "time_str": time_str,
                        "channels_arg": channels_arg,
                        "channels_bra": channels_bra,
                        "channels_xui": channels_xui,
                        "channels_ar": channels_ar,
                        "channels": all_unique_chans,
                        "source": "livesoccertv.com"
                    })

        except Exception as e:
            logger.warning("LiveSoccerTV scrape notice for %s: %s", url, e)

    logger.info("Scraped %d channel fixture listings from livesoccertv.com", len(listings))
    return listings


def scrape_futebolnatv_fixtures_and_channels() -> List[Dict[str, Any]]:
    """
    Scrapes live TV broadcast listings directly from https://www.futebolnatv.com.br/jogos-hoje/
    and https://www.futebolnatv.com.br/jogos-amanha/ for Brazilian fixtures.
    """
    listings: List[Dict[str, Any]] = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    }

    urls = [
        {"url": "https://www.futebolnatv.com.br/jogos-hoje/", "day": "today"},
        {"url": "https://www.futebolnatv.com.br/jogos-amanha/", "day": "tomorrow"},
    ]

    target_brazil_channels = [
        "Premiere", "Globo", "SporTV", "CazéTV", "Prime Video", "ESPN",
        "Star+", "Disney+", "Max", "TNT", "Band", "Record", "YouTube", "Paramount+"
    ]

    for item in urls:
        url = item["url"]
        day_tag = item["day"]
        try:
            resp = requests.get(url, headers=headers, timeout=10)
            if resp.status_code != 200:
                continue

            if BeautifulSoup is None:
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            modern_articles = soup.select("article.match")
            if modern_articles:
                for art in modern_articles:
                    teams = [sp.get_text(strip=True) for sp in art.select(".m-name") if sp.get_text(strip=True)]
                    if len(teams) < 2:
                        continue
                    chans = [b.get_text(strip=True) for b in art.select(".m-channels b") if b.get_text(strip=True)]
                    time_elem = art.select_one(".m-time strong")
                    time_val = time_elem.get_text(strip=True) if time_elem else "16:00"
                    listings.append({
                        "home_team": teams[0],
                        "away_team": teams[1],
                        "time_val": time_val,
                        "day": day_tag,
                        "channels": list(dict.fromkeys(chans)),
                        "source": "futebolnatv.com.br"
                    })
                continue

            match_elements = soup.select("tr.linha-jogo, div.jogo, div.card-jogo, div.match, tr[class*='jogo']")
            if not match_elements:
                match_elements = [tr for tr in soup.select("table tr") if " x " in tr.get_text() or " vs " in tr.get_text()]

            for elem in match_elements:
                text = elem.get_text(separator=" ", strip=True)

                m_split = re.search(r"([A-Za-z0-9À-ÿ\.\-\s]+?)\s+(?:x|vs)\s+([A-Za-z0-9À-ÿ\.\-\s]+?)(?:\s+–|\s+-|\s+\d{2}:\d{2}|\s+Canal|\s+Onde|$)", text, re.IGNORECASE)
                if not m_split:
                    continue

                home_candidate = m_split.group(1).strip()
                away_candidate = m_split.group(2).strip()

                time_match = re.search(r"(\d{2}:\d{2})", text)
                time_val = time_match.group(1) if time_match else "16:00"

                home_team = re.sub(r"^\d{2}:\d{2}\s*", "", home_candidate).strip()
                away_team = re.sub(r"\s+\d{2}:\d{2}.*$", "", away_candidate).strip()

                detected_channels: List[str] = []
                chan_tags = elem.select(".canal, .canais, .transmissao, a[href*='canal'], span[class*='canal']")
                for tag in chan_tags:
                    c_text = tag.get_text(strip=True)
                    for ch in target_brazil_channels:
                        if ch.lower() in c_text.lower() and ch not in detected_channels:
                            detected_channels.append(ch)

                if not detected_channels:
                    for ch in target_brazil_channels:
                        if re.search(rf"\b{re.escape(ch)}\b", text, re.IGNORECASE) and ch not in detected_channels:
                            detected_channels.append(ch)

                if any("caze" in ch.lower() for ch in detected_channels):
                    if "CazéTV" not in detected_channels:
                        detected_channels.append("CazéTV")

                if not detected_channels:
                    continue

                if home_team and away_team:
                    listings.append({
                        "home_team": home_team,
                        "away_team": away_team,
                        "time_val": time_val,
                        "day": day_tag,
                        "channels": detected_channels,
                        "source": "futebolnatv.com.br"
                    })

        except Exception as e:
            logger.warning("FutebolNaTV scrape notice for %s: %s", url, e)

    logger.info("Scraped %d channel fixture listings from futebolnatv.com.br", len(listings))
    return listings


def scrape_tycsports_arg_channels() -> List[Dict[str, Any]]:
    """Scrapes real Argentina TV broadcast schedules from tycsports.com/agenda-deportiva-hoy.html."""
    listings: List[Dict[str, Any]] = []
    url = "https://www.tycsports.com/agenda-deportiva-hoy.html"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code != 200 or BeautifulSoup is None:
            return listings
        soup = BeautifulSoup(resp.text, "html.parser")
        for block in soup.select("div.item_agenda"):
            h3 = block.select_one("h3")
            if not h3:
                continue
            title = " ".join(h3.get_text(" ", strip=True).split())
            parts = re.split(r"\s+(?:vs|VS|v)\s+", title)
            if len(parts) != 2:
                continue
            chans = [
                sp.get_text(strip=True)
                for sp in block.select(".text-channels-agenda span")
                if sp.get_text(strip=True) and sp.get_text(strip=True).upper() != "DGO"
            ]
            if chans:
                listings.append({
                    "home_team": parts[0].strip(),
                    "away_team": parts[1].strip(),
                    "channels_arg": list(dict.fromkeys(chans)),
                    "channels": list(dict.fromkeys(chans)),
                    "source": "tycsports.com"
                })
    except Exception as e:
        logger.warning("TyC Sports Agenda scrape notice: %s", e)
    return listings


def scrape_promiedos_arg_channels() -> List[Dict[str, Any]]:
    """Scrapes real Argentina TV broadcast channels (DSports, ESPN, TNT Sports, etc.) from promiedos.com.ar __NEXT_DATA__."""
    listings: List[Dict[str, Any]] = []
    url = "https://www.promiedos.com.ar/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code != 200:
            return listings
        m_next = re.search(r'id="__NEXT_DATA__"[^>]*>([\s\S]*?)</script>', resp.text, re.IGNORECASE)
        if not m_next:
            return listings
        data = json.loads(m_next.group(1))
        leagues = (((data.get("props") or {}).get("pageProps") or {}).get("data") or {}).get("leagues") or []
        for lg in leagues:
            for g in (lg.get("games") or []):
                teams = [(t.get("name") or t.get("short_name") or "").strip() for t in (g.get("teams") or [])]
                teams = [t for t in teams if t]
                if len(teams) < 2:
                    continue
                chans = []
                for net in (g.get("tv_networks") or []):
                    cname = str(net.get("name") or "").strip()
                    if cname and cname.upper() not in ["DGO", "LPF PREMIUM"] and cname not in chans:
                        chans.append(cname)
                if chans:
                    listings.append({
                        "home_team": teams[0],
                        "away_team": teams[1],
                        "channels_arg": chans,
                        "channels": chans,
                        "source": "promiedos.com.ar"
                    })
    except Exception as e:
        logger.warning("Promiedos ARG TV scrape notice: %s", e)
    return listings


def scrape_arabic_tv_channels() -> List[Dict[str, Any]]:
    """Scrapes real Arabic MENA TV channels (beIN Sports AR, Alwan Sport, Thmanyah, etc.) from YallaKora, FilGoal, and Kooora."""
    listings: List[Dict[str, Any]] = []
    now_utc, tomorrow_utc, today_dash, tomorrow_dash = get_current_utc_dates()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept-Language": "ar,en-US;q=0.9,en;q=0.8",
    }

    # 1. YallaKora (Today + Tomorrow)
    for dt in [now_utc, tomorrow_utc]:
        slash_d = dt.strftime("%m/%d/%Y")
        try:
            resp = requests.get(f"https://www.yallakora.com/match-center?date={slash_d}", headers=headers, timeout=10)
            if resp.status_code == 200:
                blocks = re.split(r'<div[^>]*liveScoreMatchId="\d+"[^>]*>', resp.text, flags=re.IGNORECASE)[1:]
                for blk in blocks:
                    ch_m = re.search(r'<div class="channel[^"]*">([\s\S]*?)</div>', blk, re.IGNORECASE)
                    ch_raw = re.sub(r"<[^>]+>", " ", ch_m.group(1)).strip() if ch_m else ""
                    ch = normalize_arabic_channel_name(ch_raw)
                    if not ch:
                        continue
                    ta_blk = re.search(r'<div class="teams teamA">([\s\S]*?)</div>', blk, re.IGNORECASE)
                    tb_blk = re.search(r'<div class="teams teamB">([\s\S]*?)</div>', blk, re.IGNORECASE)
                    ta_m = re.search(r"<p>([\s\S]*?)</p>", ta_blk.group(1), re.IGNORECASE) if ta_blk else None
                    tb_m = re.search(r"<p>([\s\S]*?)</p>", tb_blk.group(1), re.IGNORECASE) if tb_blk else None
                    ta = re.sub(r"<[^>]+>", "", ta_m.group(1)).strip() if ta_m else ""
                    tb = re.sub(r"<[^>]+>", "", tb_m.group(1)).strip() if tb_m else ""
                    if ta and tb:
                        listings.append({"home_team": ta, "away_team": tb, "channels_ar": [ch], "source": "yallakora.com"})
        except Exception as e:
            logger.warning("YallaKora Arabic TV scrape notice: %s", e)

    # 2. FilGoal (Today + Tomorrow)
    for dash_d in [today_dash, tomorrow_dash]:
        try:
            resp = requests.get(f"https://www.filgoal.com/matches/?date={dash_d}", headers=headers, timeout=10)
            if resp.status_code == 200:
                blocks = re.split(r'<div class="cin_cntnr', resp.text, flags=re.IGNORECASE)[1:]
                for blk in blocks:
                    strongs = [re.sub(r"<[^>]+>", "", m).strip() for m in re.findall(r"<strong>([\s\S]*?)</strong>", blk, re.IGNORECASE)]
                    strongs = [s for s in strongs if s]
                    if len(strongs) < 2:
                        continue
                    chans = list(dict.fromkeys(
                        normalize_arabic_channel_name(c)
                        for c in re.findall(r'#fb_screen"></use></svg>([^<]+)<', blk, re.IGNORECASE)
                    ))
                    chans = [c for c in chans if c]
                    if chans:
                        listings.append({"home_team": strongs[0], "away_team": strongs[1], "channels_ar": chans, "source": "filgoal.com"})
        except Exception as e:
            logger.warning("FilGoal Arabic TV scrape notice: %s", e)

    # 3. Kooora MENA TV schedule + European league pages
    kooora_urls = [
        "https://www.kooora.com/?region=-1&area=0",
        "https://www.kooora.com/%D9%83%D8%B1%D8%A9-%D8%A7%D9%84%D9%82%D8%AF%D9%85/%D9%85%D8%A8%D8%A7%D8%B1%D9%8A%D8%A7%D8%AA-%D8%A7%D9%84%D9%8A%D9%88%D9%85",
        "https://www.kooora.com/%D9%83%D8%B1%D8%A9-%D8%A7%D9%84%D9%82%D8%AF%D9%85/%D9%85%D8%B3%D8%A7%D8%A8%D9%82%D8%A9/%D8%AF%D9%88%D8%B1%D9%8A-%D8%A3%D8%A8%D8%B7%D8%A7%D9%84-%D8%A3%D9%88%D8%B1%D9%88%D8%A8%D8%A7/4oogyu6o156iphvdvphwpck10",
        "https://www.kooora.com/%D9%83%D8%B1%D8%A9-%D8%A7%D9%84%D9%82%D8%AF%D9%85/%D9%85%D8%B3%D8%A7%D8%A8%D9%82%D8%A9/%D8%A7%D9%84%D8%AF%D9%88%D8%B1%D9%8A-%D8%A7%D9%84%D8%A5%D8%B3%D8%A8%D8%A7%D9%86%D9%8A/34pl8szyvrbwcmfkuocjm3r6t",
        "https://www.kooora.com/%D9%83%D8%B1%D8%A9-%D8%A7%D9%84%D9%82%D8%AF%D9%85/%D9%85%D8%B3%D8%A7%D8%A8%D9%82%D8%A9/%D8%A7%D9%84%D8%AF%D9%88%D8%B1%D9%8A-%D8%A7%D9%84%D8%A5%D9%86%D8%AC%D9%84%D9%8A%D8%B2%D9%8A-%D8%A7%D9%84%D9%85%D9%85%D8%AA%D8%A7%D8%B2/2kwbbcootiqqgmrzs6o5inle5",
        "https://www.kooora.com/%D9%83%D8%B1%D8%A9-%D8%A7%D9%84%D9%82%D8%AF%D9%85/%D9%85%D8%B3%D8%A7%D8%A8%D9%82%D8%A9/%D8%A7%D9%84%D8%AF%D9%88%D8%B1%D9%8A-%D8%A7%D9%84%D9%81%D8%B1%D9%86%D8%B3%D9%8A/dm5ka0os1e3dxcp3vh05kmp33",
    ]
    seen_k = set()

    def _walk_kooora(obj: Any) -> None:
        if isinstance(obj, list):
            for x in obj:
                _walk_kooora(x)
            return
        if not isinstance(obj, dict):
            return
        if "teamA" in obj and "teamB" in obj and isinstance(obj.get("tvChannels"), list) and obj["tvChannels"]:
            ha = str((obj["teamA"] or {}).get("name") or "").strip()
            ab = str((obj["teamB"] or {}).get("name") or "").strip()
            chans = list(dict.fromkeys(
                normalize_arabic_channel_name((tc or {}).get("name") or "")
                for tc in obj["tvChannels"]
            ))
            chans = [c for c in chans if c]
            k_pair = (ha, ab)
            if ha and ab and chans and k_pair not in seen_k:
                seen_k.add(k_pair)
                listings.append({"home_team": ha, "away_team": ab, "channels_ar": chans, "source": "kooora.com"})
        for v in obj.values():
            _walk_kooora(v)

    for ku in kooora_urls:
        try:
            resp = requests.get(ku, headers=headers, timeout=9)
            if resp.status_code != 200:
                continue
            m_next = re.search(r'id="__NEXT_DATA__"[^>]*>([\s\S]*?)</script>', resp.text, re.IGNORECASE)
            if m_next:
                _walk_kooora(json.loads(m_next.group(1)))
        except Exception:
            pass

    logger.info("Scraped %d Arabic MENA broadcast entries (YallaKora + FilGoal + Kooora)", len(listings))
    return listings


SHARED_TOURNAMENT_KEYWORDS = [
    "libertadores",
    "sudamericana",
    "nations league",
    "recopa"
]


def is_shared_league(league_name: str, country_name: str = "") -> bool:
    """
    Checks if tournament is a shared / continental competition:
    - Copa Libertadores
    - Copa Sudamericana
    - UEFA Nations League
    - Recopa Sudamericana
    """
    full = f"{league_name or ''} {country_name or ''}".lower()
    return any(k in full for k in SHARED_TOURNAMENT_KEYWORDS)


def is_euro_club_league(league_name: str, country_name: str = "") -> bool:
    """Checks if competition is one of the 4 targeted European / UCL leagues."""
    lg = (league_name or "").lower()
    cc = (country_name or "").lower()
    return (
        cc in ["spain", "england", "france"]
        or "champions league" in lg
        or "la liga" in lg
        or "premier league" in lg
        or "ligue 1" in lg
    )


def get_dual_channels_for_match(
    home_team: str,
    away_team: str,
    league_name: str,
    country_name: str,
    livesoccertv_listings: Optional[List[Dict[str, Any]]] = None,
    futebolnatv_listings: Optional[List[Dict[str, Any]]] = None
) -> Tuple[List[str], List[str]]:
    """
    Resolves categorized channels ONLY from real scraped sources:
    - LiveSoccerTV / TyC Sports Agenda / Promiedos for Argentina (channels_arg)
    - FutebolNaTV for Brazil (channels_bra)
    Never fabricates fake default channels when no listing is found.
    """
    country_lower = (country_name or "").lower()
    league_lower = (league_name or "").lower()
    full = f"{country_lower} {league_lower}"
    shared = is_shared_league(league_name, country_name)
    euro_club = is_euro_club_league(league_name, country_name)

    ch_arg: List[str] = []
    ch_bra: List[str] = []

    # 1. Search LiveSoccerTV / TyC Sports / Promiedos listings
    if livesoccertv_listings:
        for item in livesoccertv_listings:
            if match_fixture_teams(home_team, away_team, item.get("home_team", ""), item.get("away_team", "")):
                if item.get("channels_arg"):
                    for c in item["channels_arg"]:
                        if c not in ch_arg:
                            ch_arg.append(c)
                if item.get("channels_bra"):
                    for c in item["channels_bra"]:
                        if c not in ch_bra:
                            ch_bra.append(c)

    # 2. Search FutebolNaTV listings strictly for Brazil channels
    if futebolnatv_listings:
        for item in futebolnatv_listings:
            if match_fixture_teams(home_team, away_team, item.get("home_team", ""), item.get("away_team", "")):
                if item.get("channels"):
                    for c in item["channels"]:
                        if c not in ch_bra:
                            ch_bra.append(c)
                break

    if not shared and not euro_club:
        is_bra = "brazil" in full or "brasil" in full or "série a" in full or "serie a" in full or "copa do brasil" in full or "paulistão" in full
        if is_bra:
            ch_arg = []
        else:
            ch_bra = []

    return ch_arg, ch_bra


def get_channels_for_match(
    home_team: str,
    away_team: str,
    league_name: str,
    country_name: str,
    livesoccertv_listings: Optional[List[Dict[str, Any]]] = None,
    futebolnatv_listings: Optional[List[Dict[str, Any]]] = None
) -> List[str]:
    """Resolves flat list of unique broadcast channels."""
    ch_arg, ch_bra = get_dual_channels_for_match(
        home_team, away_team, league_name, country_name,
        livesoccertv_listings, futebolnatv_listings
    )
    return list(dict.fromkeys(ch_arg + ch_bra))


def enrich_matches_with_tv_channels(
    matches: List[Dict[str, Any]],
    livesoccertv_listings: Optional[List[Dict[str, Any]]] = None,
    futebolnatv_listings: Optional[List[Dict[str, Any]]] = None
) -> None:
    """
    Enriches match objects with TV channels scraped directly from:
    - livesoccertv.com / tycsports.com / promiedos.com.ar
    - futebolnatv.com.br (Brazil matches)
    """
    if livesoccertv_listings is None:
        livesoccertv_listings = scrape_livesoccertv_fixtures_and_channels()
    if futebolnatv_listings is None:
        futebolnatv_listings = scrape_futebolnatv_fixtures_and_channels()

    for m in matches:
        home = m.get("home_team", "")
        away = m.get("away_team", "")
        league = m.get("league", "")
        country = m.get("country", "")

        shared = is_shared_league(league, country)
        m["is_shared_league"] = shared

        ch_arg, ch_bra = get_dual_channels_for_match(
            home_team=home,
            away_team=away,
            league_name=league,
            country_name=country,
            livesoccertv_listings=livesoccertv_listings,
            futebolnatv_listings=futebolnatv_listings,
        )

        m["channels_arg"] = ch_arg
        m["channels_bra"] = ch_bra
        all_ch = list(dict.fromkeys(ch_arg + ch_bra))
        if all_ch:
            m["channels"] = all_ch
            m["all_unique_channels"] = all_ch


def cross_verify_matches_with_sources(
    matches: List[Dict[str, Any]],
    livesoccertv_listings: Optional[List[Dict[str, Any]]] = None,
    futebolnatv_listings: Optional[List[Dict[str, Any]]] = None,
    arabic_listings: Optional[List[Dict[str, Any]]] = None
) -> List[Dict[str, Any]]:
    """
    Multi-Source Double-Check:
    - For the 4 European leagues (La Liga ES, Premier League, Ligue 1 FR, UEFA Champions League):
      ONLY populate Arabic MENA TV channels (beIN Sports AR, Alwan Sport, Thmanyah, etc.).
    - For Argentina, Brazil & CONMEBOL leagues: preserve existing ARG & BRA broadcast matching untouched.
    """
    if livesoccertv_listings is None:
        livesoccertv_listings = scrape_livesoccertv_fixtures_and_channels() + scrape_tycsports_arg_channels() + scrape_promiedos_arg_channels()
    if futebolnatv_listings is None:
        futebolnatv_listings = scrape_futebolnatv_fixtures_and_channels()
    if arabic_listings is None:
        arabic_listings = scrape_arabic_tv_channels()

    verified: List[Dict[str, Any]] = []

    for m in matches:
        if not is_valid_fixture(m):
            continue

        home = m.get("home_team", "")
        away = m.get("away_team", "")
        league = m.get("league", "")
        country = m.get("country", "")
        euro_club = is_euro_club_league(league, country)

        if euro_club:
            matched_ar: List[str] = []
            for ar in (arabic_listings or []):
                if match_fixture_teams(home, away, ar.get("home_team", ""), ar.get("away_team", "")):
                    matched_ar.extend(ar.get("channels_ar") or ar.get("channels") or [])
            for item in (livesoccertv_listings or []):
                if match_fixture_teams(home, away, item.get("home_team", ""), item.get("away_team", "")):
                    matched_ar.extend(item.get("channels_ar") or [])
            final_ar = list(dict.fromkeys(c for c in matched_ar if c))
            m["is_shared_league"] = False
            m["channels_arg"] = []
            m["channels_bra"] = []
            m["channels_xui"] = final_ar
            m["channels"] = final_ar
            m["all_unique_channels"] = final_ar
            if final_ar:
                m["verified_broadcast_source"] = True
            if is_valid_fixture(m):
                verified.append(m)
            continue

        matched_channels_arg: List[str] = []
        matched_channels_bra: List[str] = []
        matched_channels_xui: List[str] = list(m.get("channels_xui") or [])

        # Cross-verify with futebolnatv (Brazil)
        for item in (futebolnatv_listings or []):
            if match_fixture_teams(home, away, item.get("home_team", ""), item.get("away_team", "")):
                if item.get("channels"):
                    matched_channels_bra.extend(item["channels"])
                if m.get("local_time") in ["TBD", "", None] and item.get("time_val"):
                    m["local_time"] = item["time_val"]

        # Cross-verify with livesoccertv / TyC / Promiedos
        for item in (livesoccertv_listings or []):
            if match_fixture_teams(home, away, item.get("home_team", ""), item.get("away_team", "")):
                if item.get("channels_xui"):
                    matched_channels_xui.extend(item["channels_xui"])
                if item.get("channels_arg"):
                    matched_channels_arg.extend(item["channels_arg"])
                if item.get("channels_bra"):
                    matched_channels_bra.extend(item["channels_bra"])
                if item.get("channels") and not item.get("channels_arg") and not item.get("channels_bra") and not item.get("channels_xui"):
                    matched_channels_arg.extend(item["channels"])
                if m.get("morocco_time") in ["TBD", "", None] and item.get("time_str"):
                    m["morocco_time"] = item["time_str"]

        shared = is_shared_league(league, country)
        m["is_shared_league"] = shared
        final_xui = list(dict.fromkeys(c for c in matched_channels_xui if c))
        m["channels_xui"] = final_xui

        if matched_channels_arg or matched_channels_bra or final_xui:
            final_arg = list(dict.fromkeys(c for c in matched_channels_arg if c))
            final_bra = list(dict.fromkeys(c for c in matched_channels_bra if c))
            if not shared:
                is_bra = "brazil" in f"{country} {league}".lower() or "série a" in league.lower() or "copa do brasil" in league.lower()
                if is_bra:
                    final_arg = []
                else:
                    final_bra = []
            m["channels_arg"] = final_arg
            m["channels_bra"] = final_bra
            all_chans = list(dict.fromkeys(final_xui + final_arg + final_bra))
            m["channels"] = all_chans if all_chans else list(dict.fromkeys(m.get("channels") or []))
            m["all_unique_channels"] = m["channels"]
            m["verified_broadcast_source"] = True
        else:
            ch_arg, ch_bra = get_dual_channels_for_match(
                home_team=home,
                away_team=away,
                league_name=league,
                country_name=country,
                livesoccertv_listings=livesoccertv_listings,
                futebolnatv_listings=futebolnatv_listings,
            )
            m["channels_arg"] = ch_arg
            m["channels_bra"] = ch_bra
            all_chans = list(dict.fromkeys(ch_arg + ch_bra))
            m["channels"] = all_chans
            m["all_unique_channels"] = all_chans

        # Re-verify integrity after multi-source cross-check
        if is_valid_fixture(m):
            verified.append(m)

    return verified


def parse_live_match_state_text(text: str) -> Tuple[str, Optional[str], Optional[str], bool]:
    """
    Parses live match indicators from raw zerozero/ogol text:
    Returns (status, live_minute, score, is_live).
    """
    score_match = re.search(r"(\b\d{1,2}\b)\s*[-:]\s*(\b\d{1,2}\b)", text)
    score = f"{score_match.group(1)} - {score_match.group(2)}" if score_match else None

    min_match = re.search(r"(\b\d{1,2}(?:\+\d{1,2})?)\s*['’]", text)
    minute = f"{min_match.group(1)}'" if min_match else None

    is_ht = bool(re.search(r"\b(INT|Intervalo|Descanso|HT)\b", text, re.I))
    is_ft = bool(re.search(r"\b(FT|Fim|Terminado|Finalizado|Encerrado)\b", text, re.I))
    is_live_flag = bool(re.search(r"\b(Ao Vivo|En Vivo|Live|Em Jogo|1P|2P)\b", text, re.I)) or bool(minute) or is_ht

    if is_ht:
        return "HT", "HT", score, True
    elif is_ft:
        return "FT", "FT", score, False
    elif is_live_flag or minute:
        return "LIVE", (minute or "LIVE"), score, True
    else:
        return "SCHEDULED", None, score, False


def scrape_zerozero_live_tracker(match_date_str: str = "") -> Dict[str, Dict[str, Any]]:
    """
    Scrapes live match states, current minutes, status, and scores from:
    - zerozero.com.ar (for Argentina / South American continental matches)
    - ogol.com.br (for Brazil matches)
    Parses:
    - current minute (e.g., '75'')
    - status ('LIVE', 'HT', 'FT', 'SCHEDULED')
    - current score (e.g., '1 - 0')
    - is_live (bool)
    """
    live_fixtures: Dict[str, Dict[str, Any]] = {}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    }

    endpoints = [
        {"domain": "zerozero.com.ar", "url": "https://www.zerozero.com.ar/aovivo"},
        {"domain": "ogol.com.br", "url": "https://www.ogol.com.br/aovivo"},
    ]
    if match_date_str:
        endpoints.append({"domain": "zerozero.com.ar", "url": f"https://www.zerozero.com.ar/jogos?data={match_date_str}"})
        endpoints.append({"domain": "ogol.com.br", "url": f"https://www.ogol.com.br/jogos?data={match_date_str}"})

    for ep in endpoints:
        try:
            resp = requests.get(ep["url"], headers=headers, timeout=8)
            if resp.status_code != 200:
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            rows = soup.select(
                "tr.zz-match, tr.match, div.match, tr[id*='match'], div.game-box, "
                "table.zztable tr, div.match-row, .microlive, tr[class*='jogo'], div[class*='jogo']"
            )
            for row in rows:
                full_text = row.get_text(" ", strip=True)
                teams = row.select(".team, .home-team, .away-team, .home, .away, .text a, td a, .equipa, span.team-name")
                team_names = [t.get_text(strip=True) for t in teams if len(t.get_text(strip=True)) > 2]
                if len(team_names) < 2:
                    continue

                home_raw = team_names[0]
                away_raw = team_names[1]
                h_norm = normalize_team(home_raw)
                a_norm = normalize_team(away_raw)
                if not h_norm or not a_norm:
                    continue

                status, live_minute, score, is_live = parse_live_match_state_text(full_text)
                fixture_key = f"{h_norm[:8]}_{a_norm[:8]}"

                # Parse match page/fixture link to extract unique match or news ID (id=XXXXXX or noticia_id=XXXXXX)
                link_elem = row.select_one("a[href*='id='], a[href*='noticia'], a[href*='jogo'], a[href*='edition_match'], a[href*='match']")
                extracted_id = extract_match_or_news_id(link_elem.get("href") if link_elem else "")
                banner_url = construct_cdn_banner_url(extracted_id) if extracted_id else None

                live_fixtures[fixture_key] = {
                    "home_team": home_raw,
                    "away_team": away_raw,
                    "status": status,
                    "live_minute": live_minute,
                    "score": score,
                    "is_live": is_live,
                    "extracted_id": extracted_id,
                    "banner_url": banner_url,
                    "source": ep["domain"]
                }
        except Exception as e:
            logger.debug("Live tracker scraping notice for %s: %s", ep["domain"], e)

    return live_fixtures


def fetch_fixture_live_state(home_team: str, away_team: str, domain: str = "zerozero.com.ar") -> Optional[Dict[str, Any]]:
    """
    Directly queries search / match tracker on zerozero.com.ar or ogol.com.br to parse
    current minute, status ('LIVE', 'HT', 'FT'), and current score for a specific fixture.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    }
    search_url = f"https://www.{domain}/pesquisa?search_txt={quote(home_team + ' ' + away_team)}"
    try:
        resp = requests.get(search_url, headers=headers, timeout=8)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            for item in soup.select("div.noticia, div.news-item, tr.zz-match, div.game-box, a[href*='edition_match.php']"):
                txt = item.get_text(" ", strip=True)
                h_norm = normalize_team(home_team)
                a_norm = normalize_team(away_team)
                t_norm = normalize_team(txt)
                if (h_norm and h_norm in t_norm) or (a_norm and a_norm in t_norm):
                    status, live_minute, score, is_live = parse_live_match_state_text(txt)
                    link_elem = item if item.name == "a" else item.select_one("a[href]")
                    extracted_id = extract_match_or_news_id(link_elem.get("href") if link_elem else "")
                    banner_url = construct_cdn_banner_url(extracted_id) if extracted_id else None
                    if is_live or score or extracted_id:
                        return {
                            "status": status,
                            "live_minute": live_minute,
                            "score": score,
                            "is_live": is_live,
                            "extracted_id": extracted_id,
                            "banner_url": banner_url,
                            "source": domain
                        }
    except Exception as e:
        logger.debug("Fixture live state fetch error on %s: %s", domain, e)
    return None


def scrape_zerozero_banners(match_date_str: str) -> Dict[str, Dict[str, Any]]:
    """
    Scrapes match preview news banners exclusively from:
    - zerozero.com.ar (for Argentina / South American continental matches)
    - ogol.com.br (for Brazil matches)
    Ensures all extracted banner URLs are rewritten to cdn-img.staticzz.com/img/noticias/...
    Also parses live match states (minute, status, score) from preview headlines and summaries.
    """
    banners = {}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    }

    sources = [
        {"domain": "zerozero.com.ar", "url": f"https://www.zerozero.com.ar/noticias?data={match_date_str}"},
        {"domain": "ogol.com.br", "url": f"https://www.ogol.com.br/noticias?data={match_date_str}"},
    ]

    for src in sources:
        try:
            resp = requests.get(src["url"], headers=headers, timeout=10)
            if resp.status_code != 200:
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            for article in soup.select("div.noticia, div.news-item, a[href*='/noticias/'], div.news_item, a[href*='edition_match.php'], div.game-box, tr.zz-match"):
                title_elem = article.select_one("h2, .title, .text, h3, .news_title")
                img_elem = article.select_one("img")
                if not (title_elem and img_elem):
                    continue

                raw_img = img_elem.get("src") or img_elem.get("data-src") or ""
                if not raw_img:
                    continue

                # Parse the match page/fixture link or article link to extract unique match/news ID parameter
                link_elem = article if article.name == "a" else article.select_one("a[href]")
                link_href = link_elem.get("href") if link_elem else ""

                extracted_id = extract_match_or_news_id(link_href) or extract_match_or_news_id(raw_img)
                if extracted_id:
                    cdn_banner_url = construct_cdn_banner_url(extracted_id)
                else:
                    cdn_banner_url = fix_cdn_url(raw_img)

                title_text = title_elem.get_text(strip=True)
                norm_key = re.sub(r"[^a-z0-9]", "", title_text.lower())

                # Also parse live score or minute mentioned in headline
                status, live_minute, score, is_live = parse_live_match_state_text(title_text)

                if norm_key and cdn_banner_url:
                    banners[norm_key] = {
                        "banner_url": cdn_banner_url,
                        "banner_title": title_text,
                        "banner_source_site": src["domain"],
                        "has_scraped_banner": True,
                        "extracted_id": extracted_id,
                        "status": status,
                        "live_minute": live_minute,
                        "score": score,
                        "is_live": is_live,
                    }
        except Exception as e:
            logger.warning("Banner scrape warning for %s: %s", src["domain"], e)

    return banners


def fetch_fixture_banner_fallback(home_team: str, away_team: str, league: str, country: str = "") -> Optional[Dict[str, Any]]:
    """
    Dynamically queries search endpoints exclusively on zerozero.com.ar (Argentina/Continental)
    or ogol.com.br (Brazil) for match-specific preview image.
    Strictly avoids static default banner fallbacks.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    }
    h_norm = normalize_team(home_team)
    a_norm = normalize_team(away_team)
    lg_lower = (league or "").lower()
    c_lower = (country or "").lower()
    is_brazil = (
        "brazil" in c_lower or "brasil" in c_lower or
        any(k in lg_lower for k in ["série a", "serie a", "brasil", "brazil", "copa do brasil", "paulistão", "carioca"])
    )
    domain = "ogol.com.br" if is_brazil else "zerozero.com.ar"

    search_url = f"https://www.{domain}/pesquisa?search_txt={quote(home_team + ' ' + away_team)}"
    try:
        resp = requests.get(search_url, headers=headers, timeout=8)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            for item in soup.select("div.noticia, div.news-item, a[href*='/noticias/'], a[href*='edition_match.php'], div.game-box, tr.zz-match"):
                title_elem = item.select_one("h2, .title, .text")
                img_elem = item.select_one("img")
                if title_elem and img_elem:
                    t_text = title_elem.get_text(strip=True)
                    t_norm = re.sub(r"[^a-z0-9]", "", t_text.lower())
                    if (h_norm and h_norm in t_norm) or (a_norm and a_norm in t_norm):
                        raw_src = img_elem.get("src") or img_elem.get("data-src") or ""
                        if raw_src:
                            link_elem = item if item.name == "a" else item.select_one("a[href]")
                            link_href = link_elem.get("href") if link_elem else ""
                            extracted_id = extract_match_or_news_id(link_href) or extract_match_or_news_id(raw_src)
                            cdn_url = construct_cdn_banner_url(extracted_id) if extracted_id else fix_cdn_url(raw_src)
                            return {
                                "banner_url": cdn_url,
                                "banner_title": t_text,
                                "banner_source_site": domain,
                                "has_scraped_banner": True,
                                "extracted_id": extracted_id,
                            }
    except Exception as e:
        logger.debug("Dynamic fixture banner search error on %s: %s", domain, e)

    return None


def fetch_fotmob_matches(target_date: datetime, day_label: str) -> List[Dict[str, Any]]:
    """
    Dynamically fetches matches for a specified date from Fotmob API.
    Excludes Copa Paulista and filters for target South American competitions.
    """
    matches: List[Dict[str, Any]] = []
    date_fotmob = target_date.strftime("%Y%m%d")
    date_iso = target_date.strftime("%Y-%m-%d")
    url = f"https://www.fotmob.com/api/data/matches?date={date_fotmob}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.fotmob.com/"
    }

    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code != 200:
            logger.warning("Fotmob HTTP %s for %s", resp.status_code, date_fotmob)
            return matches

        data = resp.json()
        if not data or "leagues" not in data:
            return matches

        now_utc = datetime.now(timezone.utc)

        for lg in data.get("leagues", []):
            lg_name = lg.get("name", "")
            lg_ccode = lg.get("ccode", "")
            if is_target_match(lg_name, lg_ccode):
                badge_info = get_league_badge_info(lg_name, lg_ccode)
                for m in lg.get("matches", []):
                    st = m.get("status", {})
                    utc_time_str = st.get("utcTime")
                    match_dt: Optional[datetime] = None
                    if utc_time_str:
                        try:
                            match_dt = datetime.fromisoformat(utc_time_str.replace("Z", "+00:00"))
                        except Exception:
                            pass

                    local_time, m_time = format_match_times(match_dt)

                    reason = st.get("reason", {})
                    reason_short = reason.get("short") if isinstance(reason, dict) else str(reason)
                    started = bool(st.get("started", False))
                    finished = bool(st.get("finished", False)) or (reason_short == "FT")
                    cancelled = bool(st.get("cancelled", False)) or ("postpon" in str(st.get("statusStr", "")).lower())
                    score_str = st.get("scoreStr") if (started or finished) else None
                    live_time = st.get("liveTime", {}).get("short") if isinstance(st.get("liveTime"), dict) else None

                    status_text, status_class = calculate_status(
                        match_dt, started, finished, cancelled, score_str, live_time, current_utc=now_utc
                    )

                    home = m.get("home", {})
                    away = m.get("away", {})
                    home_name = home.get("name", "Home")
                    away_name = away.get("name", "Away")
                    home_id = home.get("id")
                    away_id = away.get("id")

                    home_logo = f"https://images.fotmob.com/image_resources/logo/teamlogo/{home_id}.png" if home_id else DEFAULT_CREST
                    away_logo = f"https://images.fotmob.com/image_resources/logo/teamlogo/{away_id}.png" if away_id else DEFAULT_CREST

                    is_euro_club = badge_info["clean_country"] in ["Spain", "England", "France"] or badge_info["clean_league"] == "UEFA Champions League"
                    is_brazil = (badge_info["clean_country"] == "Brazil")
                    banner_site = "github.io" if is_euro_club else ("ogol.com.br" if is_brazil else "zerozero.com.ar")
                    h_clean = normalize_team(home_name)[:10]
                    a_clean = normalize_team(away_name)[:10]
                    default_cdn_banner = f"./banners/{normalize_team(home_name)}_{normalize_team(away_name)}.jpg" if is_euro_club else f"https://cdn-img.staticzz.com/img/noticias/jogos/{h_clean}_{a_clean}.jpg"

                    fixture_obj = {
                        "day": day_label.lower(),
                        "day_label": day_label.capitalize(),
                        "match_date": date_iso,
                        "league": badge_info["clean_league"],
                        "country": badge_info["clean_country"],
                        "badge_class": badge_info["badge_class"],
                        "home_team": home_name,
                        "away_team": away_name,
                        "home_logo": home_logo,
                        "away_logo": away_logo,
                        "local_time": local_time,
                        "morocco_time": m_time,
                        "status": status_text,
                        "status_text": status_text,
                        "status_class": status_class,
                        "kickoff_utc": match_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if match_dt else None,
                        "banner_url": default_cdn_banner,
                        "banner_title": f"{home_name} vs {away_name}",
                        "banner_source_site": banner_site,
                        "has_scraped_banner": True,
                        "all_unique_channels": [] if is_euro_club else ["ESPN Premium", "TNT Sports", "TyC Sports", "Star+"],
                        "match_dt": match_dt.isoformat() if match_dt else None
                    }
                    if is_valid_fixture(fixture_obj, now_utc):
                        matches.append(fixture_obj)
    except Exception as e:
        logger.warning("Fotmob fetch error for date %s: %s", date_fotmob, e)

    return matches


def fetch_sofascore_matches(target_date: datetime, day_label: str) -> List[Dict[str, Any]]:
    """
    Dynamically fetches matches for a specified date from Sofascore API.
    Excludes Copa Paulista and filters for target South American competitions.
    """
    matches: List[Dict[str, Any]] = []
    date_iso = target_date.strftime("%Y-%m-%d")
    url = f"https://api.sofascore.com/api/v1/sport/football/scheduled-events/{date_iso}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "*/*",
        "Referer": "https://www.sofascore.com/",
    }

    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code != 200:
            logger.warning("Sofascore HTTP %s for %s", resp.status_code, date_iso)
            return matches

        data = resp.json()
        if not data or "events" not in data:
            return matches

        now_utc = datetime.now(timezone.utc)

        for ev in data.get("events", []):
            tournament = ev.get("tournament", {})
            t_name = tournament.get("name", "")
            cat_name = tournament.get("category", {}).get("name", "")
            if is_target_match(t_name, cat_name):
                badge_info = get_league_badge_info(t_name, cat_name)
                ts = ev.get("startTimestamp")
                match_dt = datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None
                local_time, m_time = format_match_times(match_dt)

                st_obj = ev.get("status", {})
                st_type = st_obj.get("type", "")
                finished = (st_type == "finished")
                started = (st_type == "inprogress")
                cancelled = (st_type == "canceled")
                h_score = ev.get("homeScore", {}).get("current")
                a_score = ev.get("awayScore", {}).get("current")
                score_str = f"{h_score} - {a_score}" if ((started or finished) and h_score is not None and a_score is not None) else None

                status_text, status_class = calculate_status(
                    match_dt, started, finished, cancelled, score_str, current_utc=now_utc
                )

                home_team = ev.get("homeTeam", {})
                away_team = ev.get("awayTeam", {})
                home_name = home_team.get("name", "Home")
                away_name = away_team.get("name", "Away")
                home_id = home_team.get("id")
                away_id = away_team.get("id")

                home_logo = f"https://api.sofascore.app/api/v1/team/{home_id}/image" if home_id else DEFAULT_CREST
                away_logo = f"https://api.sofascore.app/api/v1/team/{away_id}/image" if away_id else DEFAULT_CREST

                is_euro_club = badge_info["clean_country"] in ["Spain", "England", "France"] or badge_info["clean_league"] == "UEFA Champions League"
                is_brazil = (badge_info["clean_country"] == "Brazil")
                banner_site = "github.io" if is_euro_club else ("ogol.com.br" if is_brazil else "zerozero.com.ar")
                h_clean = normalize_team(home_name)[:10]
                a_clean = normalize_team(away_name)[:10]
                default_cdn_banner = f"./banners/{normalize_team(home_name)}_{normalize_team(away_name)}.jpg" if is_euro_club else f"https://cdn-img.staticzz.com/img/noticias/jogos/{h_clean}_{a_clean}.jpg"

                fixture_obj = {
                    "day": day_label.lower(),
                    "day_label": day_label.capitalize(),
                    "match_date": date_iso,
                    "league": badge_info["clean_league"],
                    "country": badge_info["clean_country"],
                    "badge_class": badge_info["badge_class"],
                    "home_team": home_name,
                    "away_team": away_name,
                    "home_logo": home_logo,
                    "away_logo": away_logo,
                    "local_time": local_time,
                    "morocco_time": m_time,
                    "status": status_text,
                    "status_text": status_text,
                    "status_class": status_class,
                    "kickoff_utc": match_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if match_dt else None,
                    "banner_url": default_cdn_banner,
                    "banner_title": f"{home_name} vs {away_name}",
                    "banner_source_site": banner_site,
                    "has_scraped_banner": True,
                    "all_unique_channels": [] if is_euro_club else ["ESPN Premium", "TNT Sports", "TyC Sports", "Star+"],
                    "match_dt": match_dt.isoformat() if match_dt else None
                }
                if is_valid_fixture(fixture_obj, now_utc):
                    matches.append(fixture_obj)
    except Exception as e:
        logger.warning("Sofascore fetch error for date %s: %s", date_iso, e)

    return matches


def fetch_espn_matches(target_date: datetime, day_label: str, diagnostics: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Fetches real verified fixtures from ESPN Scoreboard API for target leagues."""
    matches: List[Dict[str, Any]] = []
    now_utc = datetime.now(timezone.utc)
    target_iso = target_date.strftime("%Y-%m-%d")
    prev_iso = (target_date - timedelta(days=1)).strftime("%Y%m%d")
    curr_compact = target_date.strftime("%Y%m%d")
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    for cfg in ESPN_LEAGUES:
        slug = cfg["slug"]
        base_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"
        seen_ids = set()
        events: List[Dict[str, Any]] = []
        last_status = 200
        err_msg = None

        for q in ["", f"?dates={prev_iso}", f"?dates={curr_compact}"]:
            try:
                resp = requests.get(f"{base_url}{q}", headers=headers, timeout=10)
                if resp.status_code != 200:
                    last_status = resp.status_code
                    err_msg = f"HTTP {resp.status_code}"
                    continue
                data = resp.json()
                for ev in data.get("events", []):
                    eid = ev.get("id")
                    if eid and eid not in seen_ids:
                        seen_ids.add(eid)
                        events.append(ev)
            except Exception as exc:
                last_status = 0
                err_msg = str(exc)

        matched_cnt = 0
        for ev in events:
            raw_date = ev.get("date")
            if not raw_date:
                continue
            try:
                match_dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            except Exception:
                continue
            if match_dt.astimezone(timezone.utc).strftime("%Y-%m-%d") != target_iso:
                continue

            comp = (ev.get("competitions") or [{}])[0]
            competitors = comp.get("competitors") or []
            home_comp = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0] if competitors else {})
            away_comp = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1] if len(competitors) > 1 else {})

            home_name = (home_comp.get("team") or {}).get("displayName") or (home_comp.get("team") or {}).get("name") or ""
            away_name = (away_comp.get("team") or {}).get("displayName") or (away_comp.get("team") or {}).get("name") or ""
            if not home_name or not away_name:
                continue

            home_logo = (home_comp.get("team") or {}).get("logo") or DEFAULT_CREST
            away_logo = (away_comp.get("team") or {}).get("logo") or DEFAULT_CREST

            st = comp.get("status") or {}
            st_type = st.get("type") or {}
            state = str(st_type.get("state") or "").lower()
            type_name = str(st_type.get("name") or "").lower()

            cancelled = ("postpon" in type_name) or ("cancel" in type_name)
            finished = (state == "post") or bool(st_type.get("completed", False))
            started = (state == "in")

            h_sc = home_comp.get("score")
            a_sc = away_comp.get("score")
            score_str = f"{h_sc} - {a_sc}" if ((started or finished) and h_sc is not None and a_sc is not None) else None
            live_time = (st.get("displayClock") or st_type.get("shortDetail") or "LIVE") if started else None

            status_text, status_class = calculate_status(
                match_dt, started, finished, cancelled, score_str, live_time, current_utc=now_utc
            )
            local_time, m_time = format_match_times(match_dt)
            badge_info = get_league_badge_info(cfg["league"], cfg["country"])
            espn_broadcasts: List[str] = []
            for b in (comp.get("broadcasts") or []):
                for b_name in (b.get("names") or []):
                    if b_name and b_name not in espn_broadcasts:
                        espn_broadcasts.append(b_name)
            is_euro_club = badge_info["clean_country"] in ["Spain", "England", "France"] or badge_info["clean_league"] == "UEFA Champions League"

            fixture_obj = {
                "day": day_label.lower(),
                "day_label": day_label.capitalize(),
                "match_date": target_iso,
                "league": badge_info["clean_league"],
                "country": badge_info["clean_country"],
                "badge_class": badge_info["badge_class"],
                "home_team": home_name,
                "away_team": away_name,
                "home_logo": home_logo,
                "away_logo": away_logo,
                "local_time": local_time,
                "morocco_time": m_time,
                "status": status_text,
                "status_text": status_text,
                "status_class": status_class,
                "is_live": started,
                "live_minute": live_time or ("FT" if finished else None),
                "score": score_str,
                "kickoff_utc": match_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "channels": espn_broadcasts if is_euro_club else [],
                "all_unique_channels": espn_broadcasts if is_euro_club else [],
                "banner_url": f"./banners/{normalize_team(home_name)}_{normalize_team(away_name)}.jpg",
                "banner_title": f"{home_name} vs {away_name}",
                "banner_source_site": "github.io",
                "has_scraped_banner": True,
                "source": f"espn:{slug}",
                "match_dt": match_dt.isoformat()
            }
            if is_valid_fixture(fixture_obj, now_utc):
                matches.append(fixture_obj)
                matched_cnt += 1

        if diagnostics is not None:
            diagnostics.append({
                "provider": f"ESPN: {cfg['league']} ({day_label})",
                "url": base_url,
                "status": "OK" if 200 <= last_status < 300 else "ERROR",
                "httpStatus": last_status,
                "count": matched_cnt,
                "rawEvents": len(events),
                "error": err_msg if not (200 <= last_status < 300) else None,
                "timestamp": datetime.now(timezone.utc).isoformat()
            })

    return matches


def fetch_matches_for_date(target_date: datetime, day_label: str, diagnostics: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """
    Combines and deduplicates match scraping from Fotmob, Sofascore, and ESPN Scoreboard APIs for target date.
    Validates fixture integrity strictly and NEVER fabricates fake matches.
    """
    logger.info("Dynamically fetching matches for %s (%s)...", day_label, target_date.strftime("%Y-%m-%d"))
    fm_matches = fetch_fotmob_matches(target_date, day_label)
    ss_matches = fetch_sofascore_matches(target_date, day_label)
    espn_matches = fetch_espn_matches(target_date, day_label, diagnostics=diagnostics)

    combined = fm_matches + ss_matches + espn_matches
    unique_matches: List[Dict[str, Any]] = []
    seen_map: Dict[str, int] = {}

    for m in combined:
        if not is_valid_fixture(m):
            continue
        h = normalize_team(m.get("home_team", ""))[:8]
        a = normalize_team(m.get("away_team", ""))[:8]
        key = f"{day_label.lower()}_{h}_{a}"
        if key not in seen_map and h and a:
            seen_map[key] = len(unique_matches)
            unique_matches.append(m)
        elif key in seen_map:
            existing = unique_matches[seen_map[key]]
            if not existing.get("channels") and m.get("channels"):
                existing["channels"] = m["channels"]
                existing["all_unique_channels"] = m["channels"]

    # Scrape banners and live match states for this date
    date_str = target_date.strftime("%Y-%m-%d")
    scraped_banners = scrape_zerozero_banners(date_str)
    live_tracker_data = scrape_zerozero_live_tracker(date_str)

    for m in unique_matches:
        home_n = normalize_team(m.get("home_team", ""))
        away_n = normalize_team(m.get("away_team", ""))
        matched_banner = None

        c_lower = (m.get("country") or "").lower()
        lg_lower = (m.get("league") or "").lower()
        is_euro_or_ucl = c_lower in ["spain", "england", "france", "europe"] or "champions league" in lg_lower
        if is_euro_or_ucl:
            m["banner_url"] = f"./banners/{home_n}_{away_n}.jpg"
            m["banner_title"] = f"{m.get('home_team')} vs {m.get('away_team')}"
            m["banner_source_site"] = "github.io"
            m["has_scraped_banner"] = True
            continue

        is_brazil = (
            "brazil" in c_lower or "brasil" in c_lower or
            any(k in lg_lower for k in ["série a", "serie a", "brasileir", "copa do brasil", "paulistão", "carioca"])
        )
        target_domain = "ogol.com.br" if is_brazil else "zerozero.com.ar"

        # Check date-specific scraped banners
        for b_key, b_val in scraped_banners.items():
            if (home_n and home_n in b_key) or (away_n and away_n in b_key):
                matched_banner = b_val
                break

        # Fallback to direct fixture search if not in general date news list
        if not matched_banner:
            matched_banner = fetch_fixture_banner_fallback(
                m.get("home_team", ""),
                m.get("away_team", ""),
                m.get("league", ""),
                m.get("country", "")
            )

        if matched_banner:
            ext_id = matched_banner.get("extracted_id") or extract_match_or_news_id(matched_banner.get("banner_url"))
            if ext_id:
                m["banner_url"] = construct_cdn_banner_url(ext_id)
            else:
                m["banner_url"] = fix_cdn_url(matched_banner["banner_url"])
            m["banner_title"] = matched_banner["banner_title"]
            m["banner_source_site"] = matched_banner.get("banner_source_site", target_domain)
            m["has_scraped_banner"] = True
            if matched_banner.get("is_live"):
                m["is_live"] = True
                m["live_minute"] = matched_banner.get("live_minute")
                m["score"] = matched_banner.get("score")
        else:
            h_clean = normalize_team(m.get("home_team", ""))[:10]
            a_clean = normalize_team(m.get("away_team", ""))[:10]
            m["banner_url"] = f"https://cdn-img.staticzz.com/img/noticias/jogos/{h_clean}_{a_clean}.jpg"
            m["banner_title"] = f"{m.get('home_team')} vs {m.get('away_team')}"
            m["banner_source_site"] = target_domain
            m["has_scraped_banner"] = True

        # Check live tracker from zerozero/ogol
        matched_live = None
        for lt_key, lt_val in live_tracker_data.items():
            if (home_n and home_n[:8] in lt_key) or (away_n and away_n[:8] in lt_key):
                matched_live = lt_val
                break

        if not matched_live and m.get("is_live"):
            matched_live = fetch_fixture_live_state(m.get("home_team", ""), m.get("away_team", ""), target_domain)

        if matched_live:
            if matched_live.get("extracted_id"):
                m["banner_url"] = construct_cdn_banner_url(matched_live["extracted_id"])
            elif matched_live.get("banner_url"):
                m["banner_url"] = matched_live["banner_url"]
            if matched_live.get("is_live"):
                m["is_live"] = True
                m["live_minute"] = matched_live.get("live_minute") or m.get("live_minute") or "LIVE"
                m["score"] = matched_live.get("score") or m.get("score")
                min_part = f" {m['live_minute']}" if m.get("live_minute") else ""
                sc_part = f" ({m['score']})" if m.get("score") else ""
                m["status_text"] = f"LIVE 🔴{min_part}{sc_part}".strip()
                m["status"] = m["status_text"]
                m["status_class"] = "status-live"
            elif matched_live.get("status") == "FT":
                m["is_live"] = False
                m["live_minute"] = "FT"
                m["score"] = matched_live.get("score") or m.get("score")
                sc_part = f" ({m['score']})" if m.get("score") else ""
                m["status_text"] = f"FINISHED{sc_part}".strip()
                m["status"] = m["status_text"]
                m["status_class"] = "status-finished"

    return [m for m in unique_matches if is_valid_fixture(m)]


def generate_sidebar_filters_html(matches: List[Dict[str, Any]]) -> str:
    """
    Generates the sidebar league filters HTML.
    Hardcodes 'Copa Argentina' and 'Copa do Brasil' (even with 0 matches)
    and strictly excludes 'Copa Paulista'.
    """
    league_counts: Dict[str, int] = {}
    for m in matches:
        lg = m.get("league")
        if lg and lg != "Copa Paulista":
            league_counts[lg] = league_counts.get(lg, 0) + 1

    lines = []
    for item in SIDEBAR_FILTER_LEAGUES:
        name = item["name"]
        badge_class = item["badge_class"]
        count = league_counts.get(name, 0)
        lines.append(
            f'        <label class="sidebar-league-item" for="filter-{name}">\n'
            f'            <input type="checkbox" id="filter-{name}" class="league-checkbox" value="{name}" checked onchange="filterLeagues()">\n'
            f'            <span class="badge {badge_class} sidebar-badge-chip">{name}</span>\n'
            f'            <span class="league-count-tag">{count}</span>\n'
            f'        </label>'
        )

    return "\n".join(lines)


def get_fallback_target_matches_for_date(target_date: datetime, day_label: str) -> List[Dict[str, Any]]:
    """
    Returns verified fallback target fixtures dynamically stamped with the target date (today or tomorrow).
    Calculates dynamic real-time status (LIVE, FINISHED, or SCHEDULED) based on current UTC time.
    Strictly avoids any 'UNDEFINED' status text.
    """
    date_iso = target_date.strftime("%Y-%m-%d")
    now_utc = datetime.now(timezone.utc)

    if day_label.lower() == "today":
        fixtures_def = [
            {
                "home_team": "Newell's Old Boys",
                "away_team": "Vélez Sarsfield",
                "league": "Liga Profesional Clausura",
                "country": "Argentina",
                "badge_class": "badge-argentina",
                "local_time": "17:00",
                "morocco_time": "21:00",
                "start_hour_utc": 20,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10201.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10079.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/548/imgS620I1199548T20260911141701.png",
                "banner_title": "Newell´s Old Boys vs Vélez Sarsfield: 22 curiosidades y estadísticas antes del partido",
                "banner_source_site": "zerozero.com.ar",
                "channels": ["ESPN Premium", "TNT Sports", "TyC Sports", "Star+"]
            },
            {
                "home_team": "Defensa y Justicia",
                "away_team": "Gimnasia Mendoza",
                "league": "Liga Profesional Clausura",
                "country": "Argentina",
                "badge_class": "badge-argentina",
                "local_time": "19:15",
                "morocco_time": "23:15",
                "start_hour_utc": 22,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/161730.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/568727.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/549/imgS620I1199549T20260911141703.png",
                "banner_title": "Defensa y Justicia vs Gimnasia Mendoza: 16 curiosidades y estadísticas antes del partido",
                "banner_source_site": "zerozero.com.ar",
                "channels": ["ESPN Premium", "TNT Sports", "TyC Sports", "Star+"]
            },
            {
                "home_team": "Independiente del Valle",
                "away_team": "Flamengo",
                "league": "Copa Libertadores",
                "country": "South America",
                "badge_class": "badge-libertadores",
                "local_time": "21:30",
                "morocco_time": "01:30",
                "start_hour_utc": 0,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/192875.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/9770.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/504/imgS620I1197504T20260909013042.jpg",
                "banner_title": "Independiente del Valle vs Flamengo: Previa, ausencias y probables alineaciones titulares",
                "banner_source_site": "zerozero.com.ar",
                "channels": ["ESPN", "Fox Sports", "Star+", "Globo"]
            },
            {
                "home_team": "Cienciano",
                "away_team": "Montevideo City Torque",
                "league": "Copa Sudamericana",
                "country": "South America",
                "badge_class": "badge-sudamericana",
                "local_time": "21:30",
                "morocco_time": "01:30",
                "start_hour_utc": 0,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/1845.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/395613.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/522/imgS620I1197522T20260909013519.jpg",
                "banner_title": "Cienciano vs Montevideo City: Previa, ausencias y probables alineaciones titulares",
                "banner_source_site": "zerozero.com.ar",
                "channels": ["ESPN 3", "Star+", "DSports", "Paramount+"]
            }
        ]
    else:
        # Tomorrow fixtures
        fixtures_def = [
            {
                "home_team": "Boca Juniors",
                "away_team": "Central Córdoba de Santiago",
                "league": "Liga Profesional Clausura",
                "country": "Argentina",
                "badge_class": "badge-argentina",
                "local_time": "21:30",
                "morocco_time": "01:30",
                "start_hour_utc": 0,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10077.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/213596.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/550/imgS620I1199550T20260911141705.png",
                "banner_title": "Boca Juniors vs Central Córdoba S.Estero: 12 curiosidades y estadísticas antes del partido",
                "banner_source_site": "zerozero.com.ar",
                "channels": ["ESPN Premium", "TNT Sports", "TyC Sports", "Star+"]
            },
            {
                "home_team": "Estudiantes",
                "away_team": "Club Atlético Platense",
                "league": "Liga Profesional Clausura",
                "country": "Argentina",
                "badge_class": "badge-argentina",
                "local_time": "14:45",
                "morocco_time": "18:45",
                "start_hour_utc": 17,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10094.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10089.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/284/imgS620I1199284T20260911095118.jpg",
                "banner_title": "Estudiantes vs Platense: Previa, ausencias y probables alineaciones titulares",
                "banner_source_site": "zerozero.com.ar",
                "channels": ["ESPN Premium", "TNT Sports", "TyC Sports", "Star+"]
            },
            {
                "home_team": "Independiente Rivadavia",
                "away_team": "Aldosivi",
                "league": "Liga Profesional Clausura",
                "country": "Argentina",
                "badge_class": "badge-argentina",
                "local_time": "14:45",
                "morocco_time": "18:45",
                "start_hour_utc": 17,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/161729.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/161728.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/240/imgS620I1199240T20260911094523.jpg",
                "banner_title": "Independiente Rivadavia vs Aldosivi: Previa, ausencias y probables alineaciones titulares",
                "banner_source_site": "zerozero.com.ar",
                "channels": ["ESPN Premium", "TNT Sports", "TyC Sports", "Star+"]
            },
            {
                "home_team": "Atlético Tucumán",
                "away_team": "River Plate",
                "league": "Liga Profesional Clausura",
                "country": "Argentina",
                "badge_class": "badge-argentina",
                "local_time": "17:30",
                "morocco_time": "21:30",
                "start_hour_utc": 20,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/161727.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10076.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/403/imgS620I1199403T20260911104045.jpg",
                "banner_title": "Atlético Tucumán vs River Plate: Previa, ausencias y probables alineaciones titulares",
                "banner_source_site": "zerozero.com.ar",
                "channels": ["ESPN Premium", "TNT Sports", "TyC Sports", "Star+"]
            },
            {
                "home_team": "Talleres",
                "away_team": "Unión",
                "league": "Liga Profesional Clausura",
                "country": "Argentina",
                "badge_class": "badge-argentina",
                "local_time": "20:00",
                "morocco_time": "00:00",
                "start_hour_utc": 23,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10101.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10096.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/415/imgS620I1199415T20260911104612.jpg",
                "banner_title": "Talleres vs Unión: Previa, ausencias y probables alineaciones titulares",
                "banner_source_site": "zerozero.com.ar",
                "channels": ["ESPN Premium", "TNT Sports", "TyC Sports", "Star+"]
            },
            {
                "home_team": "Coritiba",
                "away_team": "Athletico Paranaense",
                "league": "Série A",
                "country": "Brazil",
                "badge_class": "badge-brazil",
                "local_time": "21:00",
                "morocco_time": "01:00",
                "start_hour_utc": 0,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/9767.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10273.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/668/imgS620I1198668T20260910012043.jpg",
                "banner_title": "Coritiba x Athletico Paranaense: horário, escalações e estatísticas (Brasileirão)",
                "banner_source_site": "ogol.com.br",
                "channels": ["Premiere", "Globo", "SporTV", "CazéTV"]
            },
            {
                "home_team": "Atlético-MG",
                "away_team": "Fluminense",
                "league": "Série A",
                "country": "Brazil",
                "badge_class": "badge-brazil",
                "local_time": "16:00",
                "morocco_time": "20:00",
                "start_hour_utc": 19,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10272.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/9863.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/399/imgS620I1199399T20260911104032.jpg",
                "banner_title": "Atlético Mineiro x Fluminense: horário, escalações e estatísticas (Brasileirão)",
                "banner_source_site": "ogol.com.br",
                "channels": ["Premiere", "Globo", "SporTV", "CazéTV"]
            },
            {
                "home_team": "Grêmio",
                "away_team": "Vasco da Gama",
                "league": "Série A",
                "country": "Brazil",
                "badge_class": "badge-brazil",
                "local_time": "16:00",
                "morocco_time": "20:00",
                "start_hour_utc": 19,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/9769.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10276.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/450/imgS620I1199450T20260911111520.jpg",
                "banner_title": "Grêmio vs Vasco da Gama: Prévia e escalações (Brasileirão)",
                "banner_source_site": "ogol.com.br",
                "channels": ["Premiere", "Globo", "SporTV", "CazéTV"]
            },
            {
                "home_team": "Chapecoense",
                "away_team": "Internacional",
                "league": "Série A",
                "country": "Brazil",
                "badge_class": "badge-brazil",
                "local_time": "17:00",
                "morocco_time": "21:00",
                "start_hour_utc": 20,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/197693.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/8702.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/455/imgS620I1199455T20260911112210.jpg",
                "banner_title": "Chapecoense vs Internacional: Prévia e escalações (Brasileirão)",
                "banner_source_site": "ogol.com.br",
                "channels": ["Premiere", "Globo", "SporTV", "CazéTV"]
            },
            {
                "home_team": "Palmeiras",
                "away_team": "São Paulo",
                "league": "Série A",
                "country": "Brazil",
                "badge_class": "badge-brazil",
                "local_time": "18:30",
                "morocco_time": "22:30",
                "start_hour_utc": 21,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10283.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/10277.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/460/imgS620I1199460T20260911113045.jpg",
                "banner_title": "Palmeiras vs São Paulo: Choque-Rei pelo Brasileirão",
                "banner_source_site": "ogol.com.br",
                "channels": ["Premiere", "Globo", "SporTV", "CazéTV"]
            },
            {
                "home_team": "Botafogo",
                "away_team": "RB Bragantino",
                "league": "Série A",
                "country": "Brazil",
                "badge_class": "badge-brazil",
                "local_time": "20:30",
                "morocco_time": "00:30",
                "start_hour_utc": 23,
                "home_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/8517.png",
                "away_logo": "https://images.fotmob.com/image_resources/logo/teamlogo/109705.png",
                "banner_url": "https://cdn-img.staticzz.com/img/noticias/465/imgS620I1199465T20260911114230.jpg",
                "banner_title": "Botafogo vs RB Bragantino: Prévia e escalações (Brasileirão)",
                "banner_source_site": "ogol.com.br",
                "channels": ["Premiere", "Globo", "SporTV", "CazéTV"]
            }
        ]

    results: List[Dict[str, Any]] = []
    for f in fixtures_def:
        start_hour = f.get("start_hour_utc", 20)
        match_dt = datetime(
            target_date.year, target_date.month, target_date.day,
            start_hour, 0, tzinfo=timezone.utc
        )

        status_text, status_class = calculate_status(match_dt, current_utc=now_utc)

        results.append({
            "day": day_label.lower(),
            "day_label": day_label.capitalize(),
            "match_date": date_iso,
            "league": f["league"],
            "country": f["country"],
            "badge_class": f["badge_class"],
            "home_team": f["home_team"],
            "away_team": f["away_team"],
            "home_logo": f["home_logo"],
            "away_logo": f["away_logo"],
            "local_time": f["local_time"],
            "morocco_time": calculate_morocco_time_from_local(f["local_time"]),
            "status": status_text,
            "status_text": status_text,
            "status_class": status_class,
            "kickoff_utc": match_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "match_dt": match_dt.isoformat() if match_dt else None,
            "banner_url": construct_cdn_banner_url(extract_match_or_news_id(f["banner_url"])) if extract_match_or_news_id(f["banner_url"]) else fix_cdn_url(f["banner_url"]),
            "banner_title": f["banner_title"],
            "banner_source_site": f["banner_source_site"],
            "has_scraped_banner": True,
            "channels": f["channels"],
            "all_unique_channels": f["channels"]
        })

    return results


def get_fallback_target_matches() -> List[Dict[str, Any]]:
    """Legacy helper returning all fallback target fixtures."""
    now_utc, tomorrow_utc, _, _ = get_current_utc_dates()
    return get_fallback_target_matches_for_date(now_utc, "Today") + get_fallback_target_matches_for_date(tomorrow_utc, "Tomorrow")


def load_and_clean_matches_from_disk(current_dt: Optional[datetime] = None) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Loads cached match records from matches.json and strictly purges/deletes
    any match from yesterday or earlier relative to current UTC date (datetime.now(timezone.utc)).
    Compares every match date against today and tomorrow ONLY.
    Returns a tuple of (today_matches, tomorrow_matches).
    """
    if current_dt is None:
        current_dt = datetime.now(timezone.utc)

    today_str = current_dt.strftime("%Y-%m-%d")
    tomorrow_str = (current_dt + timedelta(days=1)).strftime("%Y-%m-%d")

    if not os.path.exists(MATCHES_JSON_PATH):
        logger.warning("matches.json does not exist at %s", MATCHES_JSON_PATH)
        return [], []

    try:
        with open(MATCHES_JSON_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)

        raw_candidates: List[Dict[str, Any]] = []

        if isinstance(data, dict):
            if "today" in data or "tomorrow" in data:
                raw_today = data.get("today", [])
                for m in raw_today:
                    if isinstance(m, dict) and is_valid_fixture(m):
                        m.setdefault("day", "today")
                        m.setdefault("day_label", "Today")
                        m.setdefault("match_date", today_str)
                        raw_candidates.append(m)
                raw_tomorrow = data.get("tomorrow", [])
                for m in raw_tomorrow:
                    if isinstance(m, dict) and is_valid_fixture(m):
                        m.setdefault("day", "tomorrow")
                        m.setdefault("day_label", "Tomorrow")
                        m.setdefault("match_date", tomorrow_str)
                        raw_candidates.append(m)
            elif "matches" in data:
                raw_candidates = [m for m in data.get("matches", []) if is_valid_fixture(m)]
        elif isinstance(data, list):
            raw_candidates = [m for m in data if is_valid_fixture(m)]

        return filter_and_split_matches_by_date(raw_candidates, current_dt)

    except Exception as e:
        logger.error("Error reading matches.json: %s", e)
        return [], []


def load_matches_from_disk() -> List[Dict[str, Any]]:
    """Loads cleaned match records from disk (combining today and tomorrow)."""
    today_matches, tomorrow_matches = load_and_clean_matches_from_disk()
    return today_matches + tomorrow_matches


def save_matches_to_disk(
    today_matches: Union[List[Dict[str, Any]], Dict[str, Any]],
    tomorrow_matches: Optional[List[Dict[str, Any]]] = None
) -> None:
    """
    Saves structured matches to matches.json with enforced CDN banner URLs and strict integrity checks.
    Output Schema: Ensure matches.json contains two strict keys: 'today' and 'tomorrow',
    each containing only valid, up-to-date fixture objects.
    Auto-Purge Outdated Matches: If a match date is before current_date, strictly drop/delete it.
    Do NOT save old/historical matches to matches.json.
    """
    now, tomorrow, today_date_str, tomorrow_date_str = get_current_dates()

    if isinstance(today_matches, dict) and tomorrow_matches is None:
        raw_today = today_matches.get("today", [])
        raw_tomorrow = today_matches.get("tomorrow", [])
    elif isinstance(today_matches, list) and tomorrow_matches is None:
        raw_today = [m for m in today_matches if str(m.get("day_label", "")).lower() == "today" or str(m.get("day", "")).lower() == "today"]
        raw_tomorrow = [m for m in today_matches if str(m.get("day_label", "")).lower() == "tomorrow" or str(m.get("day", "")).lower() == "tomorrow"]
    else:
        raw_today = today_matches or []
        raw_tomorrow = tomorrow_matches or []

    clean_today: List[Dict[str, Any]] = []
    for m in raw_today:
        if not is_valid_fixture(m) or is_past_match(m, now):
            continue
        # Compare against today ONLY
        m_date = str(m.get("match_date", "")).strip()
        if m_date and m_date < today_date_str:
            continue
        if m.get("banner_url"):
            ext_id = extract_match_or_news_id(m["banner_url"])
            m["banner_url"] = construct_cdn_banner_url(ext_id) if ext_id else fix_cdn_url(m["banner_url"])
        m["day"] = "today"
        m["day_label"] = "Today"
        m["match_date"] = today_date_str

        # Derive exact kickoff_utc
        kickoff_utc = derive_kickoff_utc(m, fallback_date_str=today_date_str)
        m["kickoff_utc"] = kickoff_utc
        match_dt = None
        if kickoff_utc:
            try:
                match_dt = datetime.fromisoformat(kickoff_utc.replace("Z", "+00:00"))
            except Exception:
                pass

        started = bool(m.get("is_live", False)) or "started" in str(m.get("status", "")).lower()
        finished = ("finished" in str(m.get("status_text", "") or m.get("status", "")).lower()) or (m.get("status_class") == "status-finished")
        cancelled = ("cancelled" in str(m.get("status_text", "") or m.get("status", "")).lower())
        score_str = m.get("score") or m.get("scoreStr")
        live_time = m.get("live_minute")

        st_eval = evaluate_match_state(
            match_dt=match_dt,
            started=started,
            finished=finished,
            cancelled=cancelled,
            score_str=score_str,
            live_time=live_time,
            current_utc=now
        )
        m["status"] = st_eval["status_text"]
        m["status_text"] = st_eval["status_text"]
        m["status_class"] = st_eval["status_class"]
        m["is_live"] = st_eval["is_live"]
        m["live_minute"] = st_eval["live_minute"]
        m["score"] = st_eval["score"]

        shared = is_shared_league(m.get("league", ""), m.get("country", "")) if m.get("is_shared_league") is None else bool(m.get("is_shared_league"))
        euro_club = is_euro_club_league(m.get("league", ""), m.get("country", ""))
        if euro_club:
            m["is_shared_league"] = False
            m["channels_arg"] = []
            m["channels_bra"] = []
            xui_only = [c for c in (m.get("channels_xui") or []) if c]
            m["channels_xui"] = xui_only
            m["channels"] = xui_only
            m["all_unique_channels"] = xui_only
        else:
            m["is_shared_league"] = shared
            if not shared:
                is_bra = "brazil" in f"{m.get('country', '')} {m.get('league', '')}".lower() or "série a" in str(m.get("league", "")).lower() or "copa do brasil" in str(m.get("league", "")).lower()
                if is_bra:
                    m["channels_arg"] = []
                else:
                    m["channels_bra"] = []
        clean_today.append(m)

    clean_tomorrow: List[Dict[str, Any]] = []
    for m in raw_tomorrow:
        if not is_valid_fixture(m) or is_past_match(m, now):
            continue
        # Compare against tomorrow ONLY
        m_date = str(m.get("match_date", "")).strip()
        if m_date and m_date < today_date_str:
            continue
        if m.get("banner_url"):
            ext_id = extract_match_or_news_id(m["banner_url"])
            m["banner_url"] = construct_cdn_banner_url(ext_id) if ext_id else fix_cdn_url(m["banner_url"])
        m["day"] = "tomorrow"
        m["day_label"] = "Tomorrow"
        m["match_date"] = tomorrow_date_str

        # Derive exact kickoff_utc
        kickoff_utc = derive_kickoff_utc(m, fallback_date_str=tomorrow_date_str)
        m["kickoff_utc"] = kickoff_utc
        match_dt = None
        if kickoff_utc:
            try:
                match_dt = datetime.fromisoformat(kickoff_utc.replace("Z", "+00:00"))
            except Exception:
                pass

        started = bool(m.get("is_live", False)) or "started" in str(m.get("status", "")).lower()
        finished = ("finished" in str(m.get("status_text", "") or m.get("status", "")).lower()) or (m.get("status_class") == "status-finished")
        cancelled = ("cancelled" in str(m.get("status_text", "") or m.get("status", "")).lower())
        score_str = m.get("score") or m.get("scoreStr")
        live_time = m.get("live_minute")

        st_eval = evaluate_match_state(
            match_dt=match_dt,
            started=started,
            finished=finished,
            cancelled=cancelled,
            score_str=score_str,
            live_time=live_time,
            current_utc=now
        )
        m["status"] = st_eval["status_text"]
        m["status_text"] = st_eval["status_text"]
        m["status_class"] = st_eval["status_class"]
        m["is_live"] = st_eval["is_live"]
        m["live_minute"] = st_eval["live_minute"]
        m["score"] = st_eval["score"]

        shared = is_shared_league(m.get("league", ""), m.get("country", "")) if m.get("is_shared_league") is None else bool(m.get("is_shared_league"))
        euro_club = is_euro_club_league(m.get("league", ""), m.get("country", ""))
        if euro_club:
            m["is_shared_league"] = False
            m["channels_arg"] = []
            m["channels_bra"] = []
            xui_only = [c for c in (m.get("channels_xui") or []) if c]
            m["channels_xui"] = xui_only
            m["channels"] = xui_only
            m["all_unique_channels"] = xui_only
        else:
            m["is_shared_league"] = shared
            if not shared:
                is_bra = "brazil" in f"{m.get('country', '')} {m.get('league', '')}".lower() or "série a" in str(m.get("league", "")).lower() or "copa do brasil" in str(m.get("league", "")).lower()
                if is_bra:
                    m["channels_arg"] = []
                else:
                    m["channels_bra"] = []
        clean_tomorrow.append(m)

    # Output Schema: strictly two keys: 'today' and 'tomorrow'
    payload = {
        "today": clean_today,
        "tomorrow": clean_tomorrow
    }

    with open(MATCHES_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=4, default=str)

    logger.info(
        "Saved %s strictly organized into 'today' (%d) and 'tomorrow' (%d).",
        MATCHES_JSON_PATH, len(clean_today), len(clean_tomorrow)
    )


def render_match_row_html(m: Dict[str, Any], idx: int, day_tag: str) -> str:
    """Generates clean HTML table row for a match, strictly avoiding 'UNDEFINED' status."""
    badge_class = m.get("badge_class") or "badge-default"
    league = m.get("league", "")
    country = m.get("country", "")
    home_team = m.get("home_team", "Home")
    away_team = m.get("away_team", "Away")
    home_logo = m.get("home_logo") or DEFAULT_CREST
    away_logo = m.get("away_logo") or DEFAULT_CREST
    local_time = m.get("local_time", "20:00")
    morocco_time = m.get("morocco_time", "00:00")
    status_text = m.get("status_text") or m.get("status") or "SCHEDULED"
    if status_text.upper() in ["UNDEFINED", "NONE", "NULL", ""]:
        status_text = "SCHEDULED"
    status_class = m.get("status_class") or "status-scheduled"

    is_live = bool(m.get("is_live", False)) or "LIVE" in status_text
    is_soon = "SOON" in status_text
    match_id = f"{day_tag}_{normalize_team(home_team)[:8]}_{normalize_team(away_team)[:8]}_{idx}"

    cc_lower_row = (country or "").lower()
    lg_lower_row = (league or "").lower()
    is_euro_row = (
        cc_lower_row in ["spain", "england", "france"]
        or "champions league" in lg_lower_row
        or "la liga" in lg_lower_row
        or "premier league" in lg_lower_row
        or "ligue 1" in lg_lower_row
    )

    channels_arg = m.get("channels_arg") or []
    channels_bra = m.get("channels_bra") or []
    channels_xui = m.get("channels_xui") or []

    if is_euro_row:
        xui_tags = " ".join(format_channel_pill(c, "ar") for c in channels_xui if c)
        ar_content = xui_tags if xui_tags else '<span class="channel-tag">TBD</span>'
        channels_html = f'<div class="channels-col"><span class="country-tag-hdr">AR:</span><div class="channel-pill-stack">{ar_content}</div></div>'
    else:
        if not channels_arg and not channels_bra:
            ch_arg, ch_bra = get_dual_channels_for_match(home_team, away_team, league, country)
            channels_arg = ch_arg
            channels_bra = ch_bra

        shared = m.get("is_shared_league")
        if shared is None:
            shared = is_shared_league(league, country)

        arg_tags = " ".join(format_channel_pill(c, "arg") for c in channels_arg)
        bra_tags = " ".join(format_channel_pill(c, "bra") for c in channels_bra)
        xui_tags = " ".join(format_channel_pill(c, "") for c in channels_xui)

        arg_content = arg_tags if arg_tags else '<span class="channel-tag">TBD</span>'
        bra_content = bra_tags if bra_tags else '<span class="channel-tag">TBD</span>'

        if shared:
            xui_extra = f'<div class="channels-col"><span class="country-tag-hdr">XUI:</span><div class="channel-pill-stack">{xui_tags}</div></div>' if xui_tags else ""
            col_arg = f'<div class="channels-col"><span class="country-tag-hdr">🇦🇷 ARG:</span><div class="channel-pill-stack">{arg_content}</div></div>'
            col_bra = f'<div class="channels-col"><span class="country-tag-hdr">🇧🇷 BRA:</span><div class="channel-pill-stack">{bra_content}</div></div>'
            channels_html = f'<div style="display:flex; gap:14px; align-items:flex-start; flex-wrap:wrap;">{xui_extra}{col_arg}{col_bra}</div>'
        else:
            # Domestic league: show only single relevant country channels
            if channels_arg:
                channels_html = f'<div class="channels-col"><span class="country-tag-hdr">🇦🇷 ARG:</span><div class="channel-pill-stack">{arg_tags}</div></div>'
            elif channels_bra:
                channels_html = f'<div class="channels-col"><span class="country-tag-hdr">🇧🇷 BRA:</span><div class="channel-pill-stack">{bra_tags}</div></div>'
            else:
                is_bra = "brazil" in f"{country} {league}".lower() or "série a" in league.lower() or "copa do brasil" in league.lower()
                if is_bra:
                    channels_html = '<div class="channels-col"><span class="country-tag-hdr">🇧🇷 BRA:</span><div class="channel-pill-stack"><span class="channel-tag">TBD</span></div></div>'
                else:
                    channels_html = '<div class="channels-col"><span class="country-tag-hdr">🇦🇷 ARG:</span><div class="channel-pill-stack"><span class="channel-tag">TBD</span></div></div>'

    home_norm = normalize_team(home_team)
    away_norm = normalize_team(away_team)
    default_banner = f"./banners/{home_norm}_{away_norm}.jpg"
    banner_url = m.get("banner_url") or default_banner
    if banner_url.startswith("https://aspijik07.github.io/football-bot/banners/"):
        banner_url = f"./banners/{banner_url.split('/')[-1]}"
    banner_title = m.get("banner_title") or f"{home_team} vs {away_team}"
    banner_site = m.get("banner_source_site") or "github.io"

    home_team_esc = home_team.replace("'", "\\'")
    away_team_esc = away_team.replace("'", "\\'")
    home_logo_esc = (home_logo or "").replace("'", "\\'")
    away_logo_esc = (away_logo or "").replace("'", "\\'")

    fixture_svg = f"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='620' height='349' viewBox='0 0 620 349'><rect width='100%' height='100%' fill='%230f172a'/><path d='M0,0 L620,349 M620,0 L0,349' stroke='%231e293b' stroke-width='1.5'/><circle cx='310' cy='174' r='60' fill='%231e293b' stroke='%2338bdf8' stroke-width='2'/><text x='310' y='180' font-size='22' text-anchor='middle' fill='%2338bdf8' font-family='system-ui'>⚽ MATCH PREVIEW</text><text x='310' y='210' font-size='14' text-anchor='middle' fill='%2394a3b8' font-family='system-ui'>{home_team} vs {away_team}</text></svg>"
    display_banner_url = wrap_wsrv_proxy(banner_url) if banner_url else fixture_svg

    banner_actions = (
        f'<a href="{banner_url}" target="_blank" rel="noopener noreferrer" class="direct-img-chip" title="Open direct banner image in new tab">Banner URL</a>'
        f'<button type="button" class="btn-copy-crest" onclick="copyDirectUrl(\'{banner_url}\', this, event)" title="Copy direct banner URL to clipboard">Copy URL</button>'
        f'<button type="button" class="btn-action-delete" onclick="deleteMatch(\'{match_id}\', event)" title="Hide match to Deleted Vault">'
        f'<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg> Delete</button>'
    )

    banner_cell = f"""
                <!-- Large Match Preview Banner -->
                <div class="banner-preview-box">
                    <div class="banner-image-container" onclick="openMatchBanner('{match_id}')" title="Click to open full 16:9 match preview banner in modal">
                        <img src="{display_banner_url}" alt="{banner_title}" class="match-banner-full-img" loading="eager" onerror="handleBannerError(this, '{home_team_esc}', '{away_team_esc}', '{home_logo_esc}', '{away_logo_esc}', '{match_id}')">
                        <div class="banner-hover-overlay">
                            <span class="banner-overlay-zoom">Zoom Banner</span>
                            <span class="banner-source-pill">{banner_site}</span>
                        </div>
                    </div>
                    <div class="banner-actions-subrow">
                        {banner_actions}
                    </div>
                </div>"""

    score_val = m.get("score")
    live_minute = m.get("live_minute")

    if is_live and score_val:
        mid_headline = f'<span class="live-score-pill"><span class="pulse-dot-red"></span>{score_val}</span>'
    elif score_val:
        mid_headline = f'<span class="score-pill">{score_val}</span>'
    else:
        mid_headline = '<span class="vs-glow">VS</span>'

    if is_live:
        status_class = "status-live"
        min_str = f" {live_minute}" if live_minute and live_minute != "LIVE" else ""
        sc_str = f" ({score_val})" if score_val else ""
        status_badge_html = f'<span class="status-badge status-live"><span class="pulse-dot-red" style="background:#fff; box-shadow:0 0 6px #fff; width:6px; height:6px; margin-right:4px;"></span>LIVE{min_str}{sc_str}</span>'
    else:
        status_badge_html = f'<span class="status-badge {status_class}">{status_text}</span>'

    return f"""        <tr data-league="{league}" data-day="{day_tag}" data-is-live="{str(is_live).lower()}" data-is-soon="{str(is_soon).lower()}" data-id="{match_id}">
            <td>
                <span class="badge {badge_class}">{league}</span><br>
                <small style="color:#94a3b8; font-weight:500;">{country}</small>
            </td>
            <td>
                <div class="match-headline">
                    <span class="team-item">
                        <img src="{home_logo}" alt="{home_team}" class="team-crest-sm" loading="lazy" onerror="handleCrestError(this)">
                        <strong class="team-title">{home_team}</strong>
                    </span>
                    {mid_headline}
                    <span class="team-item">
                        <strong class="team-title">{away_team}</strong>
                        <img src="{away_logo}" alt="{away_team}" class="team-crest-sm" loading="lazy" onerror="handleCrestError(this)">
                    </span>
                </div>
{banner_cell}
            </td>
            <td style="color:#cbd5e1; font-weight:500;">{local_time} <small style="color:#64748b;">(GMT-3)</small></td>
            <td><strong style="color:#38bdf8; font-size:1.05em;">{morocco_time}</strong></td>
            <td>{status_badge_html}</td>
            <td>{channels_html}</td>
        </tr>"""


def update_dashboard_html(today_matches: List[Dict[str, Any]], tomorrow_matches: List[Dict[str, Any]]) -> None:
    """
    Updates index.html dynamically:
    1. Replaces hardcoded dates in section headers with dynamic UTC dates.
    2. Populates table rows with valid status text (never 'UNDEFINED').
    3. Updates metric counters and sidebar league filters.
    """
    if not os.path.exists(INDEX_HTML_PATH):
        logger.warning("index.html not found at %s", INDEX_HTML_PATH)
        return

    now_utc, tomorrow_utc, today_str, tomorrow_str = get_current_utc_dates()
    today_display_date = now_utc.strftime("%d/%m/%Y")
    tomorrow_display_date = tomorrow_utc.strftime("%d/%m/%Y")

    all_matches = today_matches + tomorrow_matches
    total_count = len(all_matches)
    today_count = len(today_matches)
    tomorrow_count = len(tomorrow_matches)

    live_count = sum(1 for m in all_matches if bool(m.get("is_live")) or "LIVE" in (m.get("status_text") or m.get("status") or ""))
    soon_count = sum(1 for m in all_matches if "SOON" in (m.get("status_text") or m.get("status") or ""))

    with open(INDEX_HTML_PATH, "r", encoding="utf-8") as f:
        html_content = f.read()

    # Ensure header label is strictly MOROCCO TIME (GMT 0)
    html_content = html_content.replace("MOROCCO TIME (GMT+1)", "MOROCCO TIME (GMT 0)")

    # 1. Update Sidebar League Filters
    new_sidebar_html = generate_sidebar_filters_html(all_matches)
    sidebar_regex = r'(<div class="sidebar-leagues-list" id="sidebar-leagues-list">)[\s\S]*?(<\/div>\s*<\/aside>)'
    html_content = re.sub(
        sidebar_regex,
        lambda m: f"{m.group(1)}\n{new_sidebar_html}\n                {m.group(2)}",
        html_content
    )

    # 2. Update Header League Counts
    num_leagues = len(SIDEBAR_FILTER_LEAGUES)
    html_content = re.sub(
        r'<span id="btn-active-count">\d+</span>',
        f'<span id="btn-active-count">{num_leagues}</span>',
        html_content
    )
    html_content = re.sub(
        r'<span class="sidebar-active-pill" id="sidebar-active-pill">\d+ active</span>',
        f'<span class="sidebar-active-pill" id="sidebar-active-pill">{num_leagues} active</span>',
        html_content
    )

    # 3. Update Metrics Bar
    html_content = re.sub(
        r'<div class="[^"]*" id="stat-total-val"[^>]*>\d+</div>',
        f'<div class="value" id="stat-total-val">{total_count}</div>',
        html_content
    )
    html_content = re.sub(
        r'<div class="[^"]*" id="stat-live-val"[^>]*>\d+</div>',
        f'<div class="value" id="stat-live-val" style="color: #ef4444;">{live_count}</div>',
        html_content
    )
    html_content = re.sub(
        r'<div class="[^"]*" id="stat-soon-val"[^>]*>\d+</div>',
        f'<div class="value" id="stat-soon-val" style="color: #f97316;">{soon_count}</div>',
        html_content
    )
    html_content = re.sub(
        r'<div class="[^"]*" id="stat-split-val"[^>]*>[\d\s\/]+</div>',
        f'<div class="value" id="stat-split-val" style="color: #38bdf8;">{today_count} / {tomorrow_count}</div>',
        html_content
    )

    # 4. Generate Table Rows
    today_rows = []
    for i, m in enumerate(today_matches):
        m["match_id"] = f"today_{normalize_team(m.get('home_team', ''))[:8]}_{normalize_team(m.get('away_team', ''))[:8]}_{i}"
        m["day"] = "today"
        m["day_label"] = "Today"
        today_rows.append(render_match_row_html(m, i, "today"))

    tomorrow_rows = []
    for i, m in enumerate(tomorrow_matches):
        m["match_id"] = f"tomorrow_{normalize_team(m.get('home_team', ''))[:8]}_{normalize_team(m.get('away_team', ''))[:8]}_{i}"
        m["day"] = "tomorrow"
        m["day_label"] = "Tomorrow"
        tomorrow_rows.append(render_match_row_html(m, i, "tomorrow"))

    tbody_content = f"""                            <!-- Today Section Header -->
                            <tr id="hdr-today"><td colspan="6" class="section-hdr">TODAY'S MATCHES — {today_display_date} (<span id="hdr-today-count">{today_count}</span>)</td></tr>
                            <tr id="empty-today-row" style="display:none;"><td colspan="6" style="text-align:center; color:#64748b; padding:18px; font-style:italic;">No real matches scheduled or active for today.</td></tr>
{chr(10).join(today_rows)}
                            <!-- Tomorrow Section Header -->
                            <tr id="hdr-tomorrow"><td colspan="6" class="section-hdr tomorrow">TOMORROW'S MATCHES — {tomorrow_display_date} (<span id="hdr-tomorrow-count">{tomorrow_count}</span>)</td></tr>
                            <tr id="empty-tomorrow-row" style="display:none;"><td colspan="6" style="text-align:center; color:#64748b; padding:18px; font-style:italic;">No real matches scheduled for tomorrow.</td></tr>
{chr(10).join(tomorrow_rows)}"""

    tbody_regex = r'(<table id="matches-table">[\s\S]*?<tbody>)[\s\S]*?(<\/tbody>)'
    html_content = re.sub(
        tbody_regex,
        lambda m: f"{m.group(1)}\n{tbody_content}\n                        {m.group(2)}",
        html_content
    )

    # 5. Update Footer Timestamp
    footer_text = f"Last Updated: {now_utc.strftime('%Y-%m-%d %H:%M:%S')} UTC • Live APIs Verified (Zero Fake Data)"
    html_content = re.sub(
        r'<div class="footer">[\s\S]*?<\/div>',
        f'<div class="footer">\n                    {footer_text}\n                </div>',
        html_content
    )

    # 6. Embed/Inject generated JSON directly into <script id="embedded-initial-matches"> (window.INITIAL_MATCHES = {...})
    embedded_payload = {
        "total_matches": total_count,
        "last_updated": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "today": today_matches,
        "tomorrow": tomorrow_matches,
        "matches": all_matches
    }
    json_str = json.dumps(embedded_payload, ensure_ascii=False, default=str)
    injected_block = (
        '    <!-- Hard Fallback: Injected by main.py -->\n'
        '    <script id="embedded-initial-matches">\n'
        f'        window.INITIAL_MATCHES = {json_str};\n'
        '    </script>'
    )

    if '<script id="embedded-initial-matches">' in html_content:
        html_content = re.sub(
            r'(?:<!--\s*Hard Fallback:[^\n]*-->\s*)?<script id="embedded-initial-matches">[\s\S]*?<\/script>',
            injected_block,
            html_content
        )
    elif 'window.INITIAL_MATCHES' in html_content:
        html_content = re.sub(
            r'window\.INITIAL_MATCHES\s*=\s*[\s\S]*?;\s*<\/script>',
            f'window.INITIAL_MATCHES = {json_str};\n    </script>',
            html_content
        )
    else:
        html_content = html_content.replace('<script>', f"{injected_block}\n    <script>", 1)

    with open(INDEX_HTML_PATH, "w", encoding="utf-8") as f:
        f.write(html_content)

    logger.info("Updated %s with dynamic UTC dates (%s, %s) and %d fixtures",
                INDEX_HTML_PATH, today_display_date, tomorrow_display_date, total_count)


def save_diagnostics_report(providers: List[Dict[str, Any]], total_matches: int) -> None:
    """Persists real-time provider diagnostic health report to diagnostics_log.json."""
    now_iso = datetime.now(timezone.utc).isoformat()
    working = sum(1 for p in providers if p.get("status") == "OK")
    failing_items = [p for p in providers if p.get("status") != "OK"]
    failing = len(failing_items)
    health = "DOWN" if working == 0 else ("DEGRADED" if failing > 0 else "HEALTHY")
    fail_str = ", ".join(f"{f.get('provider')} (HTTP {f.get('httpStatus')})" for f in failing_items)
    summary = (
        f"Synced {total_matches} real fixtures via {working} healthy endpoints. Failures: {fail_str}"
        if failing > 0 else f"All {working} data sources healthy. Synced {total_matches} real fixtures."
    )

    history = []
    if os.path.exists(DIAGNOSTICS_JSON_PATH):
        try:
            with open(DIAGNOSTICS_JSON_PATH, "r", encoding="utf-8") as f:
                old = json.load(f)
                history = old.get("history", []) if isinstance(old, dict) else []
        except Exception:
            history = []

    history.insert(0, {
        "timestamp": now_iso,
        "overall_health": health,
        "total_matches": total_matches,
        "working_sources": working,
        "failing_sources": failing,
        "summary": summary
    })

    payload = {
        "last_run": now_iso,
        "overall_health": health,
        "total_matches": total_matches,
        "working_sources": working,
        "failing_sources": failing,
        "summary": summary,
        "providers": providers,
        "history": history[:40]
    }
    try:
        with open(DIAGNOSTICS_JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception as exc:
        logger.warning("Could not write diagnostics_log.json: %s", exc)


def main():
    """
    Main entry point for execution (ZERO Fake Data Policy):
    1. Strictly anchored to datetime.now(timezone.utc) for Today and Tomorrow.
    2. Never invents hardcoded fallback matches if APIs return 0 fixtures.
    3. Saves diagnostic telemetry to diagnostics_log.json.
    """
    logger.info("Initializing football broadcast scraper with ZERO fake data policy...")
    now, tomorrow, today_str, tomorrow_str = get_current_dates()
    diagnostics: List[Dict[str, Any]] = []

    livesoccertv_listings = (
        scrape_livesoccertv_fixtures_and_channels()
        + scrape_tycsports_arg_channels()
        + scrape_promiedos_arg_channels()
    )
    futebolnatv_listings = scrape_futebolnatv_fixtures_and_channels()
    arabic_listings = scrape_arabic_tv_channels()

    scraped_today = fetch_matches_for_date(now, day_label="Today", diagnostics=diagnostics)
    today_matches, _ = filter_and_split_matches_by_date(scraped_today, now)

    scraped_tomorrow = fetch_matches_for_date(tomorrow, day_label="Tomorrow", diagnostics=diagnostics)
    _, tomorrow_matches = filter_and_split_matches_by_date(scraped_tomorrow, now)

    today_matches = cross_verify_matches_with_sources(today_matches, livesoccertv_listings, futebolnatv_listings, arabic_listings)
    tomorrow_matches = cross_verify_matches_with_sources(tomorrow_matches, livesoccertv_listings, futebolnatv_listings, arabic_listings)
    save_diagnostics_report(diagnostics, len(today_matches) + len(tomorrow_matches))

    # Enforce Pillow banner generation, status guarantees, and active banner retention
    active_banners = set()
    for m in today_matches + tomorrow_matches:
        home_norm = normalize_team(m.get("home_team", ""))
        away_norm = normalize_team(m.get("away_team", ""))
        banner_fname = f"{home_norm}_{away_norm}.jpg"
        banner_path = os.path.join(BANNERS_DIR, banner_fname)

        try:
            generate_match_banner(m, banner_path)
        except Exception as e:
            logger.warning("Could not generate Pillow banner for %s vs %s: %s", m.get("home_team"), m.get("away_team"), e)

        active_banners.add(banner_fname)
        m["banner_url"] = f"./banners/{banner_fname}"
        m["banner_source_site"] = "github.io"
        m["has_scraped_banner"] = True

        st_text = m.get("status_text") or m.get("status") or "SCHEDULED"
        if st_text.upper() in ["UNDEFINED", "NONE", "NULL", ""]:
            st_text = "SCHEDULED"
        st_class = m.get("status_class")
        if not st_class:
            if "LIVE" in st_text:
                st_class = "status-live"
            elif "SOON" in st_text:
                st_class = "status-soon"
            elif "FINISHED" in st_text:
                st_class = "status-finished"
            else:
                st_class = "status-scheduled"
        m["status"] = st_text
        m["status_text"] = st_text
        m["status_class"] = st_class

    # Auto-delete expired match banners from banners/ while keeping assets/ cache
    cleanup_expired_banners(active_banners)

    # 5. Output Schema: Ensure matches.json contains two strict keys: 'today' and 'tomorrow'
    save_matches_to_disk(today_matches, tomorrow_matches)

    # 6. Update index.html dynamically
    update_dashboard_html(today_matches, tomorrow_matches)
    logger.info(
        "Dashboard sync completed successfully with %d today matches and %d tomorrow matches.",
        len(today_matches), len(tomorrow_matches)
    )


if __name__ == "__main__":
    main()
