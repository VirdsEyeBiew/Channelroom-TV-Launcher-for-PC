"""Resolve saved title links without contacting an unavailable provider."""
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit, parse_qsl


EPISODE_SUFFIX = re.compile(
    r"(?ix)(?:[\s._•·|:–—-]+|\s*\(\s*|(?=(?-i:S)\d{1,2}(?:\D|$)))"
    r"(?:(?:season[\s.]*|s)\d{1,2}(?:[\s._•·:–—-]*(?:episode|ep|e)[\s.]*\d+)?"
    r"|(?:episode|ep)[\s.]*\d+)\s*\)?[\s.•·|–—-]*$"
)
RELEASE_YEAR = re.compile(r"(?:\s*[\[(]((?:18|19|20)\d{2})[\])]|[\s•·|–—]+((?:18|19|20)\d{2}))$")


def without_release_year(title):
    year = RELEASE_YEAR.search(title)
    if year and year.start() and (year[1] or int(year[2]) <= date.today().year + 1):
        return title[:year.start()].rstrip(" ._•·|–—-")
    return title


def search_title(title):
    """Strip catalog metadata from the title before querying another provider."""
    original = title
    for _ in range(2):
        title = without_release_year(EPISODE_SUFFIX.sub("", title).strip(" ._•·|–—-"))
    return title or original


def waves_search_url(address, title, source=""):
    parts = urlsplit(address)
    if (parts.hostname or "").removeprefix("www.") != "1waves.gd":
        return ""
    if parts.path.rstrip("/") not in ("", "/search", "/tv/search") or not title.strip():
        return ""
    origin = urlsplit(source)
    series = (parts.path.startswith("/tv/") or EPISODE_SUFFIX.search(without_release_year(title.strip()))
              or re.search(r"/(?:tv|shows?|tv-shows?|series|dramas?|anime|episodes?)(?:/|$)", origin.path, re.I)
              or "episode" in parse_qs(origin.query))
    path = "/tv/search" if series else "/search"
    return urlunsplit(("https", "1waves.gd", path, urlencode({"query":search_title(title).strip()}), ""))


def filter_route(address):
    """Keep browse filters separate from media links and unrelated query data."""
    parts = urlsplit(address)
    base = urlunsplit((parts.scheme, parts.netloc, parts.path or "/", "", ""))
    query = parse_qsl(parts.query, keep_blank_values=True)
    if (re.search(r"/(?:watch|play|player|episode|embed|movie|tv)/[^/]+", parts.path, re.I)
            or any(key.casefold() in {"episode", "play", "video", "tmdb", "imdb"} for key, _ in query)):
        return base, ""
    filters = [(key, value) for key, value in query
               if re.fullmatch(r"(?:filter|genre|country|region|language|year|status|sort|order|rating|category|type)(?:[_-]?(?:by|from|to|min|max)|\[\])?",
                               key, re.I)]
    return base, urlunsplit((parts.scheme, parts.netloc, parts.path or "/", urlencode(filters), "")) if filters else ""


def page_key(url):
    parts = urlsplit(url)
    query = [(k,v) for k,v in parse_qsl(parts.query, keep_blank_values=True)
             if k not in ("play","start","timestamp","t")]
    return urlunsplit((parts.scheme,parts.netloc,parts.path,urlencode(query),parts.fragment))


def media_id(url):
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    if host == "flystream.net":
        path = parts.path.rstrip("/")
        movie = re.fullmatch(r"/movie/([1-9][0-9]*)",path)
        episode = re.fullmatch(r"/tv/([1-9][0-9]*)/([0-9]+)/([1-9][0-9]*)",path)
        if episode:
            return ("tv", *episode.groups())
        if movie:
            return ("movie", movie[1])
    if host == "themoviedb.org":
        movie = re.fullmatch(r"/movie/([1-9][0-9]*)(?:-[^/]*)?/?",parts.path)
        episode = re.fullmatch(r"/tv/([1-9][0-9]*)(?:-[^/]*)?/season/([0-9]+)/episode/([1-9][0-9]*)/?",parts.path)
        if movie:
            return ("movie",movie[1])
        if episode:
            return ("tv",*episode.groups())
    if host == "vidsrc.xyz" and parts.path.rstrip("/") in ("/embed/movie","/embed/tv"):
        query = parse_qs(parts.query)
        keys = ("tmdb",) if parts.path.rstrip("/").endswith("movie") else ("tmdb","season","episode")
        if all(len(query.get(key,[])) == 1 and re.fullmatch(r"[0-9]+",query[key][0]) for key in keys):
            return (parts.path.rstrip("/").split("/")[-1], *(query[key][0] for key in keys))
    return None


def episode_coordinates(url, title):
    identity = media_id(url)
    if identity and identity[0] == "tv":
        return tuple(map(int, identity[2:]))
    query = parse_qs(urlsplit(url).query)
    season, episode = query.get("season", []), query.get("episode", [])
    if len(season) == len(episode) == 1 and re.fullmatch(r"\d{1,3}", season[0]) and re.fullmatch(r"[1-9]\d{0,3}", episode[0]):
        return int(season[0]), int(episode[0])
    marker = EPISODE_SUFFIX.search(without_release_year(title.strip()))
    if marker:
        numbered = re.search(r"(?:season[\s.]*|s)(\d{1,3})[\s._•·:–—-]*(?:episode|ep|e)[\s.]*(\d{1,4})", marker[0], re.I)
        if numbered and int(numbered[2]) > 0:
            return int(numbered[1]), int(numbered[2])
    return None


def alternate(url):
    identity = media_id(url)
    if not identity:
        return ""
    kind,*numbers = identity
    if (urlsplit(url).hostname or "").removeprefix("www.") == "flystream.net":
        query = urlencode(dict(zip(("tmdb","season","episode"), numbers)))
        return f"https://vidsrc.xyz/embed/{kind}?{query}"
    return f"https://flystream.net/{kind}/" + "/".join(numbers)


def search_host_matches(target, current):
    current = current.lower().removeprefix("www.")
    return current == target or current.endswith("." + target)


SEARCH_SCRIPT = (Path(__file__).resolve().parents[1] / "assets" / "provider-search.js").read_text(encoding="utf-8")
EPISODE_SCRIPT = (Path(__file__).resolve().parents[1] / "assets" / "provider-episode.js").read_text(encoding="utf-8")


def fill_search_script(host, title, request, duration, restore=False):
    args = (host, title, request, duration, restore)
    return f"({SEARCH_SCRIPT.strip()})({','.join(map(json.dumps, args))})"


def episode_link_script(title, season, episode, request):
    return f"({EPISODE_SCRIPT.strip()})({json.dumps(title)},{season},{episode},{json.dumps(request)})"
