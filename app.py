import os
import re
import sys
import ssl
import json
import html
import socket
import smtplib
import contextlib
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import parsedate_to_datetime

# ==============================================================================
# 1. LOCATION CONFIGURATION (Update with your exact coordinates)
# ==============================================================================
LOCATION_NAME = "Coimbatore, Tamil Nadu, India"
LATITUDE = 11.0168
LONGITUDE = 76.9558
IST = timezone(timedelta(hours=5, minutes=30))

# ==============================================================================
# 2. API, RSS & SMTP ENDPOINTS
# ==============================================================================
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
GMAIL_SMTP_HOST = "smtp.gmail.com"
ENV_FILE_PATH = ".env"
FALLBACK_EML_PATH = "weather_news_briefing_preview.eml"

# Direct publisher RSS feeds with real summaries (No API key required)
INTERNATIONAL_NEWS_FEEDS = [
    (
        "https://www.thehindu.com/news/international/feeder/default.rss",
        "The Hindu",
    ),
    (
        "https://feeds.bbci.co.uk/news/world/rss.xml",
        "BBC News",
    ),
    (
        "https://timesofindia.indiatimes.com/rssfeeds/296589292.cms",
        "The Times of India",
    ),
    (
        "https://indianexpress.com/section/world/feed/",
        "The Indian Express",
    ),
]

INDIAN_NEWS_FEEDS = [
    (
        "https://www.thehindu.com/news/national/feeder/default.rss",
        "The Hindu",
    ),
    (
        "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms",
        "The Times of India",
    ),
    (
        "https://feeds.bbci.co.uk/news/world/asia/india/rss.xml",
        "BBC News",
    ),
    (
        "https://indianexpress.com/section/india/feed/",
        "The Indian Express",
    ),
]

WMO_WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

CONTENT_ENCODED_TAG = "{http://purl.org/rss/1.0/modules/content/}encoded"
DOT_TOKEN = "__DOT__"

ABBREV_PATTERN = re.compile(
    r"\b(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|Vs|etc|Rs|No|Jan|Feb|Mar|Apr|Aug|Sep|Sept|Oct|Nov|Dec|Ltd|Pvt|Corp|Inc|Co|Gov|Sen|Rep|Gen|Col|Capt|e\.g|i\.e|a\.m|p\.m)\.",
    flags=re.IGNORECASE,
)

BOILERPLATE_PATTERNS = [
    re.compile(
        r"^(?:also read|read also|read more|watch|photo|image|video|file photo|credit|source|published|updated)\s*[:|\-]",
        flags=re.IGNORECASE,
    ),
    re.compile(r"\ball rights reserved\b", flags=re.IGNORECASE),
    re.compile(r"\bcookies?\s+(?:policy|settings|notice)\b", flags=re.IGNORECASE),
    re.compile(r"\bsubscribe\s+(?:now|to)\b", flags=re.IGNORECASE),
    re.compile(r"\bfollow us on\b", flags=re.IGNORECASE),
    re.compile(r"\bjoin our (?:whatsapp|telegram)\b", flags=re.IGNORECASE),
    re.compile(r"\bsign up for\b", flags=re.IGNORECASE),
    re.compile(r"\bclick here\b", flags=re.IGNORECASE),
    re.compile(r"\bprivacy policy\b", flags=re.IGNORECASE),
    re.compile(r"\bterms of (?:use|service)\b", flags=re.IGNORECASE),
    re.compile(r"\bdownload (?:our|the) app\b", flags=re.IGNORECASE),
    re.compile(r"\badvertisement\b", flags=re.IGNORECASE),
]


# ==============================================================================
# 3. ENVIRONMENT & UTILITY HELPERS
# ==============================================================================
def load_env_file(filepath: str = ENV_FILE_PATH) -> None:
    """Loads key-value pairs from a local .env file without overriding OS env vars."""
    if not os.path.exists(filepath):
        return
    with open(filepath, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def strip_emojis(text: str) -> str:
    """Removes any emoji or pictograph characters."""
    if not isinstance(text, str):
        return str(text)
    emoji_pattern = re.compile(
        "["
        "\U0001F600-\U0001F64F"
        "\U0001F300-\U0001F5FF"
        "\U0001F680-\U0001F6FF"
        "\U0001F1E0-\U0001F1FF"
        "\U00002700-\U000027BF"
        "\U0001F900-\U0001F9FF"
        "\U0001FA70-\U0001FAFF"
        "\U00002600-\U000026FF"
        "]+",
        flags=re.UNICODE,
    )
    return emoji_pattern.sub("", text).strip()


def normalize_whitespace(text: str) -> str:
    """Collapses repeated spaces/newlines cleanly."""
    return re.sub(r"\s+", " ", text or "").strip()


def normalize_compare(text: str) -> str:
    """Normalizes text for duplicate sentence checks."""
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def strip_html_tags(raw_html: str) -> str:
    """Converts HTML/RSS description markup into clean plain text."""
    if not raw_html:
        return ""
    text = html.unescape(raw_html)
    text = re.sub(
        r"<(script|style|noscript|figure|figcaption)\b[^>]*>.*?</\1>",
        " ",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    text = re.sub(r"</?(?:p|br|div|li|tr|h[1-6])\b[^>]*>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = strip_emojis(normalize_whitespace(text))
    text = re.sub(r"\s*The post\b.*?\bappeared first on\b.*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*(?:Read more|Continue reading)\s*\.{0,3}$", "", text, flags=re.IGNORECASE)
    return normalize_whitespace(text)


def split_sentences(text: str) -> list:
    """Splits text into sentences while protecting common abbreviations & decimals."""
    clean = normalize_whitespace(text)
    if not clean:
        return []

    protected = ABBREV_PATTERN.sub(lambda m: m.group(0).replace(".", DOT_TOKEN), clean)
    protected = re.sub(r"(?:[A-Z]\.){2,}", lambda m: m.group(0).replace(".", DOT_TOKEN), protected)
    protected = re.sub(r"(?<=\d)\.(?=\d)", DOT_TOKEN, protected)

    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'\(\[])", protected)
    return [p.replace(DOT_TOKEN, ".").strip() for p in parts if p.strip()]


def is_noise_paragraph(text: str) -> bool:
    """Filters out cookie banners, captions, promo blurbs, and short UI lines."""
    clean = normalize_whitespace(text)
    if len(clean) < 45 or len(clean.split()) < 7:
        return True
    for pat in BOILERPLATE_PATTERNS:
        if pat.search(clean):
            return True
    return False


def is_duplicate_sentence(candidate: str, existing_norms: list) -> bool:
    """Returns True if a sentence is identical or heavily overlaps an existing one."""
    c_norm = normalize_compare(candidate)
    if not c_norm or len(c_norm) < 15:
        return True
    c_words = set(c_norm.split())
    for e_norm in existing_norms:
        if not e_norm:
            continue
        if c_norm in e_norm or e_norm in c_norm:
            return True
        e_words = set(e_norm.split())
        if c_words and e_words:
            overlap = len(c_words & e_words) / min(len(c_words), len(e_words))
            if overlap >= 0.8:
                return True
    return False


def truncate_words(text: str, max_chars: int) -> str:
    """Trims text cleanly at a word boundary without cutting words in half."""
    clean = normalize_whitespace(text)
    if len(clean) <= max_chars:
        return clean
    clipped = clean[: max_chars - 3].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{clipped}..." if clipped else f"{clean[: max_chars - 3]}..."


def trim_to_summary(
    text: str,
    headline: str = "",
    max_sentences: int = 3,
    max_chars: int = 340,
) -> str:
    """Builds a crisp 2 to 3 sentence summary suitable for 2-3 lines in email."""
    sentences = split_sentences(text)
    if not sentences:
        return ""

    seen_norms = [normalize_compare(headline)] if headline else []
    selected = []
    total_len = 0

    for sent in sentences:
        if is_duplicate_sentence(sent, seen_norms):
            continue
        if selected and len(selected) >= max_sentences:
            break
        added_len = len(sent) if not selected else total_len + 1 + len(sent)
        if selected and added_len > max_chars:
            break
        selected.append(sent)
        seen_norms.append(normalize_compare(sent))
        total_len = added_len

    if not selected:
        return ""

    summary = " ".join(selected)
    if len(summary) > max_chars:
        summary = truncate_words(summary, max_chars)
    return summary


def degrees_to_compass(deg) -> str:
    """Converts meteorological wind direction in degrees to compass label."""
    if deg is None:
        return ""
    dirs = [
        "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
        "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
    ]
    idx = int((float(deg) + 11.25) // 22.5) % 16
    return dirs[idx]


def aqi_category(aqi) -> str:
    """Returns US AQI category text."""
    if aqi is None:
        return "Unknown"
    val = float(aqi)
    if val <= 50:
        return "Good"
    if val <= 100:
        return "Moderate"
    if val <= 150:
        return "Unhealthy for Sensitive Groups"
    if val <= 200:
        return "Unhealthy"
    if val <= 300:
        return "Very Unhealthy"
    return "Hazardous"


def format_pub_date(raw_date: str) -> str:
    """Formats an RSS pubDate string into readable IST timestamp."""
    if not raw_date:
        return "Recent"
    try:
        dt = parsedate_to_datetime(raw_date.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST).strftime("%d %b %Y, %H:%M IST")
    except Exception:
        return raw_date.strip()


def http_get_bytes(url: str, accept: str = "*/*", timeout: int = 20) -> bytes:
    """Performs an HTTP GET request and returns raw response bytes."""
    req_headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "Accept": accept,
        "Accept-Language": "en-IN,en;q=0.9",
    }
    request = urllib.request.Request(url, headers=req_headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} from {url}: {err_body[:200]}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Network error connecting to {url}: {e.reason}") from e


def http_json_get(url: str, timeout: int = 20) -> dict:
    """Performs an HTTP GET request and returns parsed JSON."""
    raw = http_get_bytes(url, accept="application/json", timeout=timeout)
    return json.loads(raw.decode("utf-8"))


@contextlib.contextmanager
def prefer_ipv4():
    """Temporarily forces IPv4 DNS resolution."""
    orig_getaddrinfo = socket.getaddrinfo

    def ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        return orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)

    socket.getaddrinfo = ipv4_getaddrinfo
    try:
        yield
    finally:
        socket.getaddrinfo = orig_getaddrinfo


# ==============================================================================
# 4. OPEN-METEO WEATHER & AIR QUALITY FETCHER (NO API KEY REQUIRED)
# ==============================================================================
def fetch_air_quality(lat: float, lon: float) -> str:
    """Fetches current US AQI, PM2.5, and PM10 from Open-Meteo Air Quality API."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "us_aqi,pm2_5,pm10",
        "timezone": "auto",
    }
    try:
        data = http_json_get(f"{OPEN_METEO_AQ_URL}?{urllib.parse.urlencode(params)}", timeout=12)
        cur = data.get("current", {})
        aqi = cur.get("us_aqi")
        pm25 = cur.get("pm2_5")
        pm10 = cur.get("pm10")
        if aqi is not None:
            return f"US AQI {int(round(aqi))} ({aqi_category(aqi)}), PM2.5 {pm25}, PM10 {pm10}"
    except Exception:
        pass
    return "Unavailable"


def fetch_weather_data(lat: float, lon: float, location_name: str) -> dict:
    """Fetches current, daily, 12-hour forecast, and air quality metrics from Open-Meteo."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,"
            "precipitation,rain,weather_code,cloud_cover,surface_pressure,"
            "wind_speed_10m,wind_direction_10m,wind_gusts_10m"
        ),
        "hourly": (
            "temperature_2m,precipitation_probability,precipitation,"
            "weather_code,wind_speed_10m,visibility"
        ),
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_sum,precipitation_probability_max,"
            "wind_speed_10m_max,uv_index_max,sunrise,sunset"
        ),
        "forecast_days": 2,
        "timezone": "auto",
    }
    query_url = f"{OPEN_METEO_URL}?{urllib.parse.urlencode(params)}"
    raw = http_json_get(query_url)
    air_quality_str = fetch_air_quality(lat, lon)

    current = raw.get("current", {})
    daily = raw.get("daily", {})
    hourly = raw.get("hourly", {})

    current_code = int(current.get("weather_code", 0))
    daily_code = int(daily.get("weather_code", [current_code])[0])

    current_time_str = current.get("time", "")
    hourly_times = hourly.get("time", [])
    start_idx = 0
    for idx, t_str in enumerate(hourly_times):
        if t_str >= current_time_str[:13]:
            start_idx = idx
            break

    next_12_hours = []
    for i in range(start_idx, min(start_idx + 12, len(hourly_times))):
        h_code = int(hourly.get("weather_code", [0])[i])
        vis_m = hourly.get("visibility", [None])[i]
        vis_km = f"{round(float(vis_m) / 1000.0, 1)} km" if vis_m is not None else "N/A"
        next_12_hours.append({
            "time": hourly_times[i].split("T")[-1],
            "condition": WMO_WEATHER_CODES.get(h_code, f"Code {h_code}"),
            "temp": f"{hourly.get('temperature_2m', [0])[i]} C",
            "rain_chance": f"{hourly.get('precipitation_probability', [0])[i]} %",
            "rain": f"{hourly.get('precipitation', [0])[i]} mm",
            "wind": f"{int(round(float(hourly.get('wind_speed_10m', [0])[i])))} km/h",
            "visibility": vis_km,
        })

    sunrise_raw = daily.get("sunrise", [""])[0]
    sunset_raw = daily.get("sunset", [""])[0]
    sunrise_str = sunrise_raw.split("T")[-1] if "T" in sunrise_raw else sunrise_raw
    sunset_str = sunset_raw.split("T")[-1] if "T" in sunset_raw else sunset_raw

    wind_speed = int(round(float(current.get("wind_speed_10m", 0))))
    wind_gusts = int(round(float(current.get("wind_gusts_10m", 0))))
    wind_dir = degrees_to_compass(current.get("wind_direction_10m"))
    pressure_hpa = int(round(float(current.get("surface_pressure", 0))))

    return {
        "location_name": location_name,
        "latitude": raw.get("latitude", lat),
        "longitude": raw.get("longitude", lon),
        "timezone": raw.get("timezone", "Local"),
        "observed_at": current_time_str.replace("T", " "),
        "current": {
            "condition": WMO_WEATHER_CODES.get(current_code, f"Code {current_code}"),
            "temperature_c": current.get("temperature_2m"),
            "feels_like_c": current.get("apparent_temperature"),
            "humidity_pct": current.get("relative_humidity_2m"),
            "rain_now_mm": current.get("precipitation"),
            "cloud_cover_pct": current.get("cloud_cover"),
            "wind_summary": f"{wind_speed} km/h {wind_dir}, gusts {wind_gusts} km/h".strip(),
            "pressure": f"{pressure_hpa} hPa",
            "air_quality": air_quality_str,
        },
        "today": {
            "outlook": WMO_WEATHER_CODES.get(daily_code, f"Code {daily_code}"),
            "temp_max_c": daily.get("temperature_2m_max", [None])[0],
            "temp_min_c": daily.get("temperature_2m_min", [None])[0],
            "precip_prob_max_pct": daily.get("precipitation_probability_max", [None])[0],
            "precip_sum_mm": daily.get("precipitation_sum", [None])[0],
            "uv_index_max": daily.get("uv_index_max", [None])[0],
            "max_wind_kmh": int(round(float(daily.get("wind_speed_10m_max", [0])[0]))),
            "sunrise_sunset": f"{sunrise_str} / {sunset_str}",
        },
        "next_12_hours": next_12_hours,
    }


# ==============================================================================
# 5. RSS NEWS FETCHER WITH 2-3 LINE SUMMARY EXTRACTION (NO API KEY REQUIRED)
# ==============================================================================
class _ArticleTextParser(HTMLParser):
    """Lightweight stdlib HTML parser extracting meta description and lead <p> text."""

    SKIP_TAGS = {
        "script", "style", "noscript", "nav", "header",
        "footer", "aside", "figcaption", "form", "button", "svg",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta_descriptions = []
        self.paragraphs = []
        self.skip_depth = 0
        self.p_depth = 0
        self.p_chunks = []

    def _flush_paragraph(self) -> None:
        text = strip_emojis(normalize_whitespace("".join(self.p_chunks)))
        self.p_chunks = []
        if text and not is_noise_paragraph(text):
            self.paragraphs.append(text)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        tag = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if tag == "meta":
            meta_key = (attr_map.get("property") or attr_map.get("name") or "").lower()
            content = strip_emojis(normalize_whitespace(attr_map.get("content", "")))
            if meta_key in ("og:description", "description", "twitter:description") and content:
                self.meta_descriptions.append(content)
            return

        if tag in self.SKIP_TAGS:
            self.skip_depth += 1
            return

        if tag == "p" and self.skip_depth == 0:
            if self.p_depth >= 1:
                self._flush_paragraph()
            self.p_depth += 1
            self.p_chunks = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.SKIP_TAGS and self.skip_depth > 0:
            self.skip_depth -= 1
            return

        if tag == "p" and self.p_depth > 0:
            self._flush_paragraph()
            self.p_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.skip_depth == 0 and self.p_depth > 0:
            self.p_chunks.append(data)


def enrich_article_summary(url: str, headline: str, seed_summary: str) -> str:
    """
    Expands a short or missing RSS description into a 2-3 sentence summary by
    reading the article page's meta description and opening paragraphs.
    """
    combined_parts = []
    if seed_summary:
        combined_parts.append(seed_summary)

    try:
        raw_bytes = http_get_bytes(url, accept="text/html,application/xhtml+xml;q=0.9,*/*;q=0.8", timeout=8)
        page_html = raw_bytes[:250000].decode("utf-8", errors="ignore")
        parser = _ArticleTextParser()
        parser.feed(page_html)

        # Prefer the longest clean meta description if it adds detail
        for meta_desc in sorted(parser.meta_descriptions, key=len, reverse=True):
            if meta_desc and not is_noise_paragraph(meta_desc):
                combined_parts.append(meta_desc)
                break

        # Add first few clean article paragraphs to reach 2-3 sentences
        for para in parser.paragraphs[:5]:
            combined_parts.append(para)
    except Exception:
        pass

    merged = " ".join(combined_parts)
    summary = trim_to_summary(merged, headline=headline, max_sentences=3, max_chars=340)
    if summary:
        return summary
    return trim_to_summary(seed_summary, headline=headline, max_sentences=3, max_chars=340)


def fetch_rss_top_news(feeds: list, limit: int = 2) -> list:
    """Fetches top unique headlines with 2-3 line summaries from working RSS feeds."""
    for feed_url, default_source in feeds:
        try:
            xml_bytes = http_get_bytes(
                feed_url,
                accept="application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
                timeout=15,
            )
            root = ET.fromstring(xml_bytes)
            items = root.findall("./channel/item")
            articles = []
            seen_titles = set()

            for item in items:
                title_el = item.find("title")
                link_el = item.find("link")
                source_el = item.find("source")
                pub_el = item.find("pubDate")
                desc_el = item.find("description")
                encoded_el = item.find(CONTENT_ENCODED_TAG)

                raw_title = (title_el.text or "").strip() if title_el is not None else ""
                link = (link_el.text or "").strip() if link_el is not None else ""
                source = (
                    (source_el.text or "").strip()
                    if source_el is not None and source_el.text
                    else default_source
                )
                pub_raw = (pub_el.text or "").strip() if pub_el is not None else ""

                if not raw_title or not link:
                    continue

                clean_title = strip_emojis(normalize_whitespace(html.unescape(raw_title)))
                suffix = f" - {source}"
                if source and clean_title.endswith(suffix):
                    clean_title = clean_title[: -len(suffix)].strip()

                norm_key = normalize_compare(clean_title)
                if not norm_key or norm_key in seen_titles:
                    continue
                seen_titles.add(norm_key)

                # Extract raw RSS summary from <description> or <content:encoded>
                raw_desc = (desc_el.text or "").strip() if desc_el is not None else ""
                raw_encoded = (encoded_el.text or "").strip() if encoded_el is not None else ""
                seed_desc = strip_html_tags(raw_desc)
                encoded_desc = strip_html_tags(raw_encoded)
                if len(encoded_desc) > len(seed_desc):
                    seed_desc = encoded_desc

                # Build a crisp 2-3 sentence summary (fetch article page if RSS snippet is short)
                summary = trim_to_summary(seed_desc, headline=clean_title, max_sentences=3, max_chars=340)
                if len(summary) < 170 or len(split_sentences(summary)) < 2:
                    summary = enrich_article_summary(link, clean_title, seed_desc)

                if not summary:
                    summary = "Summary unavailable for this story. Click the headline to read the full report."

                articles.append({
                    "title": clean_title,
                    "summary": summary,
                    "source": strip_emojis(source),
                    "link": link,
                    "published": format_pub_date(pub_raw),
                })

                if len(articles) >= limit:
                    return articles

            if articles:
                return articles
        except Exception as exc:
            print(f"        [Warning] RSS feed failed ({feed_url}): {exc}")
            continue

    return []


def fetch_daily_news(limit: int = 2) -> dict:
    """Fetches top International and Indian headlines with 2-3 line summaries."""
    return {
        "international": fetch_rss_top_news(INTERNATIONAL_NEWS_FEEDS, limit=limit),
        "india": fetch_rss_top_news(INDIAN_NEWS_FEEDS, limit=limit),
    }


# ==============================================================================
# 6. EMAIL TEMPLATE & GMAIL SMTP SENDER
# ==============================================================================
def build_email_templates(weather: dict, news: dict) -> tuple:
    """
    Generates a clean, low-contrast, emoji-free, table-based HTML and plain-text
    email containing weather briefing + top 2 international and top 2 Indian news
    with 2-3 line summaries.
    """
    cur = weather["current"]
    day = weather["today"]
    loc = strip_emojis(weather["location_name"])
    coords = f"{weather['latitude']}, {weather['longitude']}"
    observed = weather["observed_at"]

    now_dt = datetime.now(IST)
    generated_str = now_dt.strftime("%Y-%m-%d %H:%M:%S IST")
    subject_ts = now_dt.strftime("%d %b %Y, %H:%M")
    subject = strip_emojis(f"Weather & News Briefing | {loc} | {subject_ts}")

    intl_news = news.get("international", [])
    india_news = news.get("india", [])

    # Plain-text version
    plain_lines = [
        f"WEATHER & NEWS BRIEFING - {loc}",
        f"Coordinates: {coords}   Observed: {observed}   Generated: {generated_str}",
        "",
        "CURRENT CONDITIONS",
        "------------------",
        f"Condition: {cur['condition']}",
        f"Temperature: {cur['temperature_c']} C (feels like {cur['feels_like_c']} C)",
        f"Humidity: {cur['humidity_pct']} %",
        f"Rain now: {cur['rain_now_mm']} mm",
        f"Cloud cover: {cur['cloud_cover_pct']} %",
        f"Wind: {cur['wind_summary']}",
        f"Pressure: {cur['pressure']}",
        f"Air quality: {cur['air_quality']}",
        "",
        "TODAY",
        "-----",
        f"Outlook: {day['outlook']}",
        f"High / Low: {day['temp_max_c']} C / {day['temp_min_c']} C",
        f"Rain chance (max) / total: {day['precip_prob_max_pct']} % / {day['precip_sum_mm']} mm",
        f"UV index (max): {day['uv_index_max']}",
        f"Max wind: {day['max_wind_kmh']} km/h",
        f"Sunrise / Sunset: {day['sunrise_sunset']}",
        "",
        "NEXT 12 HOURS",
        "-------------",
        "Time | Condition | Temp | Rain chance | Rain | Wind | Visibility",
    ]
    for h in weather["next_12_hours"]:
        plain_lines.append(
            f"{h['time']} | {h['condition']} | {h['temp']} | {h['rain_chance']} | "
            f"{h['rain']} | {h['wind']} | {h['visibility']}"
        )

    def append_plain_news(heading: str, articles: list) -> None:
        plain_lines.extend(["", heading, "-" * len(heading)])
        if not articles:
            plain_lines.append("No headlines available right now.")
            return
        for idx, item in enumerate(articles, start=1):
            plain_lines.append(f"{idx}. {item['title']}")
            plain_lines.append(f"   {item['summary']}")
            plain_lines.append(f"   {item['source']} | {item['published']}")
            plain_lines.append(f"   {item['link']}")

    append_plain_news("TOP 2 INTERNATIONAL NEWS", intl_news)
    append_plain_news("TOP 2 INDIAN NEWS", india_news)

    plain_lines.extend([
        "",
        "Sources: Open-Meteo (weather & air quality), The Hindu / BBC News / Times of India / Indian Express RSS (news).",
    ])
    plain_body = "\n".join(plain_lines)

    # HTML helpers
    def esc(value) -> str:
        return html.escape(str(value), quote=True)

    def render_kv_rows(rows: list) -> str:
        out = []
        for idx, (label, val) in enumerate(rows):
            bg = "#ffffff" if idx % 2 == 0 else "#f8f9fb"
            out.append(
                "<tr>"
                f'<td width="32%" valign="top" style="padding:8px 10px;border:1px solid #d9dde3;background:#eceff3;font-weight:bold;">{esc(label)}</td>'
                f'<td valign="top" style="padding:8px 10px;border:1px solid #d9dde3;background:{bg};">{esc(val)}</td>'
                "</tr>"
            )
        return "".join(out)

    def render_news_rows(articles: list) -> str:
        if not articles:
            return (
                "<tr>"
                '<td style="padding:9px 10px;border:1px solid #d9dde3;background:#ffffff;color:#6b7280;">'
                "No headlines available right now."
                "</td>"
                "</tr>"
            )
        out = []
        for idx, item in enumerate(articles, start=1):
            bg = "#ffffff" if idx % 2 == 1 else "#f8f9fb"
            out.append(
                "<tr>"
                f'<td width="8%" valign="top" style="padding:10px;border:1px solid #d9dde3;background:#eceff3;font-weight:bold;text-align:center;">{idx}</td>'
                f'<td valign="top" style="padding:10px 12px;border:1px solid #d9dde3;background:{bg};">'
                f'<a href="{esc(item["link"])}" style="color:#1f2937;text-decoration:none;font-size:13.5px;font-weight:bold;line-height:1.35;">{esc(item["title"])}</a>'
                f'<div style="font-size:12.5px;color:#4b5563;line-height:1.48;margin-top:5px;">{esc(item["summary"])}</div>'
                f'<div style="font-size:11px;color:#6b7280;margin-top:6px;">{esc(item["source"])} &nbsp;|&nbsp; {esc(item["published"])}</div>'
                "</td>"
                "</tr>"
            )
        return "".join(out)

    current_rows_html = render_kv_rows([
        ("Condition", cur["condition"]),
        ("Temperature", f"{cur['temperature_c']} C (feels like {cur['feels_like_c']} C)"),
        ("Humidity", f"{cur['humidity_pct']} %"),
        ("Rain now", f"{cur['rain_now_mm']} mm"),
        ("Cloud cover", f"{cur['cloud_cover_pct']} %"),
        ("Wind", cur["wind_summary"]),
        ("Pressure", cur["pressure"]),
        ("Air quality", cur["air_quality"]),
    ])

    today_rows_html = render_kv_rows([
        ("Outlook", day["outlook"]),
        ("High / Low", f"{day['temp_max_c']} C / {day['temp_min_c']} C"),
        ("Rain chance (max) / total", f"{day['precip_prob_max_pct']} % / {day['precip_sum_mm']} mm"),
        ("UV index (max)", day["uv_index_max"]),
        ("Max wind", f"{day['max_wind_kmh']} km/h"),
        ("Sunrise / Sunset", day["sunrise_sunset"]),
    ])

    hourly_rows = []
    for idx, h in enumerate(weather["next_12_hours"]):
        bg = "#ffffff" if idx % 2 == 0 else "#f8f9fb"
        hourly_rows.append(
            "<tr>"
            f'<td style="padding:7px 8px;border:1px solid #d9dde3;background:{bg};">{esc(h["time"])}</td>'
            f'<td style="padding:7px 8px;border:1px solid #d9dde3;background:{bg};">{esc(h["condition"])}</td>'
            f'<td style="padding:7px 8px;border:1px solid #d9dde3;background:{bg};">{esc(h["temp"])}</td>'
            f'<td style="padding:7px 8px;border:1px solid #d9dde3;background:{bg};">{esc(h["rain_chance"])}</td>'
            f'<td style="padding:7px 8px;border:1px solid #d9dde3;background:{bg};">{esc(h["rain"])}</td>'
            f'<td style="padding:7px 8px;border:1px solid #d9dde3;background:{bg};">{esc(h["wind"])}</td>'
            f'<td style="padding:7px 8px;border:1px solid #d9dde3;background:{bg};">{esc(h["visibility"])}</td>'
            "</tr>"
        )
    hourly_rows_html = "".join(hourly_rows)

    intl_rows_html = render_news_rows(intl_news)
    india_rows_html = render_news_rows(india_news)

    html_body = f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#f3f4f6;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6;">
  <tr>
    <td align="center" style="padding:20px 10px;">
      <table role="presentation" width="640" cellpadding="0" cellspacing="0" style="max-width:640px;width:100%;background:#ffffff;border:1px solid #d9dde3;font-family:Arial,Helvetica,sans-serif;color:#2b2f36;">
        <tr>
          <td style="padding:20px 24px;border-bottom:1px solid #d9dde3;">
            <div style="font-size:18px;font-weight:bold;">Weather &amp; News Briefing</div>
            <div style="font-size:13px;color:#6b7280;margin-top:4px;">{esc(loc)} ({esc(coords)})</div>
            <div style="font-size:12px;color:#6b7280;margin-top:2px;">Observed {esc(observed)} &nbsp;|&nbsp; Generated {esc(generated_str)}</div>
          </td>
        </tr>
        <tr>
          <td style="padding:4px 24px 20px 24px;">
            <div style="margin:20px 0 6px;font-size:12px;font-weight:bold;letter-spacing:0.6px;color:#4b5563;text-transform:uppercase;">Current conditions</div>
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;border:1px solid #d9dde3;font-size:13px;">
              {current_rows_html}
            </table>

            <div style="margin:20px 0 6px;font-size:12px;font-weight:bold;letter-spacing:0.6px;color:#4b5563;text-transform:uppercase;">Today</div>
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;border:1px solid #d9dde3;font-size:13px;">
              {today_rows_html}
            </table>

            <div style="margin:20px 0 6px;font-size:12px;font-weight:bold;letter-spacing:0.6px;color:#4b5563;text-transform:uppercase;">Next 12 hours</div>
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;border:1px solid #d9dde3;font-size:13px;">
              <tr>
                <th align="left" style="padding:7px 8px;background:#eceff3;border:1px solid #d9dde3;font-size:12px;">Time</th>
                <th align="left" style="padding:7px 8px;background:#eceff3;border:1px solid #d9dde3;font-size:12px;">Condition</th>
                <th align="left" style="padding:7px 8px;background:#eceff3;border:1px solid #d9dde3;font-size:12px;">Temp</th>
                <th align="left" style="padding:7px 8px;background:#eceff3;border:1px solid #d9dde3;font-size:12px;">Rain chance</th>
                <th align="left" style="padding:7px 8px;background:#eceff3;border:1px solid #d9dde3;font-size:12px;">Rain</th>
                <th align="left" style="padding:7px 8px;background:#eceff3;border:1px solid #d9dde3;font-size:12px;">Wind</th>
                <th align="left" style="padding:7px 8px;background:#eceff3;border:1px solid #d9dde3;font-size:12px;">Visibility</th>
              </tr>
              {hourly_rows_html}
            </table>

            <div style="margin:20px 0 6px;font-size:12px;font-weight:bold;letter-spacing:0.6px;color:#4b5563;text-transform:uppercase;">Top 2 international news</div>
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;border:1px solid #d9dde3;font-size:13px;">
              {intl_rows_html}
            </table>

            <div style="margin:20px 0 6px;font-size:12px;font-weight:bold;letter-spacing:0.6px;color:#4b5563;text-transform:uppercase;">Top 2 Indian news</div>
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;border:1px solid #d9dde3;font-size:13px;">
              {india_rows_html}
            </table>

            <div style="margin-top:22px;font-size:11px;color:#6b7280;">Data sources: Open-Meteo (weather &amp; air quality), The Hindu / BBC News / Times of India / Indian Express RSS (news). This is an automated message.</div>
          </td>
        </tr>
      </table>
    </td>
  </tr>
</table>
</body>
</html>"""

    return subject, plain_body, html_body


def _attempt_smtp_delivery(
    sender_email: str,
    app_password: str,
    receiver_email: str,
    raw_message: str,
    port: int,
    use_starttls: bool,
    force_ipv4: bool,
) -> None:
    """Attempts a single SMTP connection strategy (STARTTLS 587 or SSL 465)."""
    tls_context = ssl.create_default_context()
    cm = prefer_ipv4() if force_ipv4 else contextlib.nullcontext()

    with cm:
        if use_starttls:
            with smtplib.SMTP(GMAIL_SMTP_HOST, port, timeout=20) as server:
                server.ehlo()
                server.starttls(context=tls_context)
                server.ehlo()
                server.login(sender_email, app_password)
                server.sendmail(sender_email, [receiver_email], raw_message)
        else:
            with smtplib.SMTP_SSL(GMAIL_SMTP_HOST, port, timeout=20, context=tls_context) as server:
                server.ehlo()
                server.login(sender_email, app_password)
                server.sendmail(sender_email, [receiver_email], raw_message)


def send_gmail_smtp(
    sender_email: str,
    app_password: str,
    receiver_email: str,
    subject: str,
    plain_body: str,
    html_body: str,
) -> None:
    """
    Sends a multipart HTML/plain-text email through Gmail SMTP with automatic
    fallback across STARTTLS (587) and SSL (465). Saves a local .eml preview
    if outbound SMTP ports are blocked.
    """
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"Weather & News Briefing <{sender_email}>"
    msg["To"] = receiver_email

    msg.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    raw_message = msg.as_string()

    strategies = [
        (587, True, True, "Port 587 STARTTLS (IPv4)"),
        (465, False, True, "Port 465 SSL (IPv4)"),
        (587, True, False, "Port 587 STARTTLS (Dual-Stack)"),
    ]

    errors = []
    for port, use_starttls, force_ipv4, label in strategies:
        try:
            _attempt_smtp_delivery(
                sender_email=sender_email,
                app_password=app_password,
                receiver_email=receiver_email,
                raw_message=raw_message,
                port=port,
                use_starttls=use_starttls,
                force_ipv4=force_ipv4,
            )
            return
        except smtplib.SMTPAuthenticationError as e:
            raise RuntimeError(
                "Gmail SMTP authentication failed. Verify 2-Step Verification is ON "
                "and use a 16-character Google App Password (not your regular Gmail password)."
            ) from e
        except Exception as e:
            errors.append(f"{label}: {e}")

    with open(FALLBACK_EML_PATH, "w", encoding="utf-8") as eml_file:
        eml_file.write(raw_message)

    details = " | ".join(errors)
    raise RuntimeError(
        f"SMTP connection was closed before login ({details}). "
        f"Your network/firewall may be blocking outbound ports 587/465. "
        f"Saved local preview to '{FALLBACK_EML_PATH}'."
    )


# ==============================================================================
# 7. DIRECT EXECUTION PIPELINE (NO CONSOLE PROMPTS)
# ==============================================================================
def get_required_credentials() -> dict:
    """Reads required SMTP credentials from environment variables."""
    creds = {
        "SENDER_EMAIL": os.environ.get("SENDER_EMAIL", "").strip(),
        "GMAIL_APP_PASSWORD": os.environ.get("GMAIL_APP_PASSWORD", "").strip().replace(" ", ""),
        "RECEIVER_EMAIL": os.environ.get("RECEIVER_EMAIL", "").strip(),
    }
    missing = [k for k, v in creds.items() if not v]
    if missing:
        raise RuntimeError(
            f"Missing required environment variables: {', '.join(missing)}. "
            f"Set them in {ENV_FILE_PATH} or in your environment/GitHub Secrets."
        )
    return creds


def run_briefing() -> bool:
    """Runs the pipeline: Open-Meteo -> RSS News & Summaries -> Email -> Gmail SMTP."""
    start_ts = datetime.now(IST)
    print(f"[{start_ts.strftime('%Y-%m-%d %H:%M:%S IST')}] Starting Weather & News Briefing...")

    try:
        creds = get_required_credentials()

        print(f"  [1/4] Fetching weather & air quality for {LOCATION_NAME} ({LATITUDE}, {LONGITUDE})...")
        weather = fetch_weather_data(LATITUDE, LONGITUDE, LOCATION_NAME)
        cur = weather["current"]
        print(
            f"        Observed: {cur['condition']} | Temp: {cur['temperature_c']} C "
            f"(Feels {cur['feels_like_c']} C) | {cur['air_quality']}"
        )

        print("  [2/4] Fetching top 2 international & top 2 Indian news with summaries...")
        news = fetch_daily_news(limit=2)
        print(
            f"        Fetched: {len(news['international'])} international, "
            f"{len(news['india'])} Indian headlines"
        )

        print("  [3/4] Building email report...")
        subject, plain_body, html_body = build_email_templates(weather, news)

        print(f"  [4/4] Sending email from {creds['SENDER_EMAIL']} to {creds['RECEIVER_EMAIL']}...")
        send_gmail_smtp(
            sender_email=creds["SENDER_EMAIL"],
            app_password=creds["GMAIL_APP_PASSWORD"],
            receiver_email=creds["RECEIVER_EMAIL"],
            subject=subject,
            plain_body=plain_body,
            html_body=html_body,
        )

        done_ts = datetime.now(IST)
        elapsed = (done_ts - start_ts).total_seconds()
        print(f"[{done_ts.strftime('%Y-%m-%d %H:%M:%S IST')}] Sent successfully in {elapsed:.2f}s.")
        return True

    except Exception as exc:
        print(f"[Error] Briefing pipeline failed: {exc}", file=sys.stderr)
        return False


if __name__ == "__main__":
    load_env_file()
    success = run_briefing()
    sys.exit(0 if success else 1)