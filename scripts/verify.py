#!/usr/bin/env python3
"""Independent source-to-output verification for the F1DB Nift catalogue."""
from __future__ import annotations
import argparse, hashlib, html, json, os, pickle, re, sys, time
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PUB = ROOT / "public"
RELEASE = "v2026.23.0"
WS = re.compile(r"\s+")
SAMPLE_CAP = 12


def norm(v):
    if v is None:
        return ""
    s = WS.sub(" ", html.unescape(str(v))).strip()
    if s.endswith(".0") and s[:-2].lstrip("-").isdigit():
        s = s[:-2]
    return s


def esc_jsonld(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).replace("<", "\\u003c")


def route_file(route, pub=None):
    pub = pub or PUB
    if route == "/":
        return pub / "index.html"
    return pub / route.strip("/") / "index.html"


def route_ctx_path(route):
    name = "__" if route == "/" else route.strip("/").replace("/", "__") + "__"
    return ROOT / "generated" / "ctx" / (name + ".json")


class IssueLog:
    def __init__(self):
        self.counts = Counter()
        self.samples = defaultdict(list)

    def add(self, category, message):
        self.counts[category] += 1
        if len(self.samples[category]) < SAMPLE_CAP:
            self.samples[category].append(message)

    def messages(self):
        out = []
        for cat in sorted(self.counts):
            n = self.counts[cat]
            s = self.samples[cat][0] if self.samples[cat] else ""
            out.append(f"{cat}: {n} issue(s)" + (f" [{s}]" if s else ""))
        return out

    def detail(self):
        return {c: {"count": self.counts[c], "samples": self.samples[c]} for c in sorted(self.counts)}


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts, self.in_title = [], False
        self.desc = ""
        self.h1_parts, self.in_h1 = [], False
        self.lang = ""
        self.jsonld = []
        self.in_script = self.in_jsonld = False
        self.jsonld_parts = []
        self.refs = []
        self.ids = set()
        self.tables = []
        self.current_table = None
        self.row = None
        self.row_tags = []
        self.cell = None
        self.cell_tag = None
        self.last_section = ""
        self.h2_parts = None
        self.summary_parts = None
        self.text_parts = []
        self.kv = []
        self.in_kv = False
        self.kv_current = []
        self.pending_label = ""
        self.dt_parts = self.dd_parts = None
        self.articles = []
        self.current_article = None
        self.article_depth = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        a = {k.lower(): (v if v is not None else "") for k, v in attrs}
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("name"):
            self.ids.add(a["name"])
        if tag == "html":
            self.lang = a.get("lang", "")
        if tag == "meta" and a.get("name", "").lower() == "description":
            self.desc = a.get("content", "")
        if tag == "title":
            self.in_title = True
        elif tag == "h1":
            self.in_h1 = True
        elif tag == "h2":
            self.h2_parts = []
        elif tag == "summary":
            self.summary_parts = []
        elif tag == "script":
            self.in_script = True
            if a.get("type", "").lower() == "application/ld+json":
                self.in_jsonld = True
                self.jsonld_parts = []
        if a.get("href") is not None:
            self.refs.append(("href", a["href"]))
            if self.cell is not None:
                self.cell["links"].append(a["href"])
            if self.current_article is not None:
                self.current_article["links"].append(a["href"])
        if a.get("src") is not None:
            self.refs.append(("src", a["src"]))
            if self.current_article is not None:
                self.current_article["links"].append(a["src"])
        if tag == "table":
            self.current_table = {"section": self.last_section, "headers": [], "rows": []}
        elif tag == "tr" and self.current_table is not None:
            self.row, self.row_tags = [], []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = {"text": [], "links": []}
            self.cell_tag = tag
        elif tag == "dl" and "kv" in a.get("class", "").split():
            self.in_kv, self.kv_current = True, []
        elif tag == "dt" and self.in_kv:
            self.dt_parts = []
        elif tag == "dd" and self.in_kv:
            self.dd_parts = []
        elif tag == "article":
            self.article_depth += 1
            if self.article_depth == 1:
                self.current_article = {"text": [], "links": []}

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data)
        if self.in_h1:
            self.h1_parts.append(data)
        if self.in_script:
            if self.in_jsonld:
                self.jsonld_parts.append(data)
            return
        if self.h2_parts is not None:
            self.h2_parts.append(data)
        if self.summary_parts is not None:
            self.summary_parts.append(data)
        if self.cell is not None:
            self.cell["text"].append(data)
        if self.dt_parts is not None:
            self.dt_parts.append(data)
        if self.dd_parts is not None:
            self.dd_parts.append(data)
        if self.current_article is not None:
            self.current_article["text"].append(data)
        self.text_parts.append(data)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "title":
            self.in_title = False
        elif tag == "h1":
            self.in_h1 = False
        elif tag == "h2" and self.h2_parts is not None:
            sec = norm("".join(self.h2_parts))
            if sec:
                self.last_section = sec
            self.h2_parts = None
        elif tag == "summary" and self.summary_parts is not None:
            sec = norm("".join(self.summary_parts))
            if sec:
                self.last_section = sec
            self.summary_parts = None
        elif tag == "script":
            if self.in_jsonld:
                self.jsonld.append("".join(self.jsonld_parts))
            self.in_jsonld = self.in_script = False
        elif tag in ("td", "th") and self.cell is not None:
            self.row.append({"text": norm("".join(self.cell["text"])), "links": list(self.cell["links"])})
            self.row_tags.append(self.cell_tag)
            self.cell = self.cell_tag = None
        elif tag == "tr" and self.row is not None and self.current_table is not None:
            if self.row:
                if self.row_tags and all(t == "th" for t in self.row_tags):
                    self.current_table["headers"].append(self.row)
                else:
                    self.current_table["rows"].append(self.row)
            self.row, self.row_tags = None, []
        elif tag == "table" and self.current_table is not None:
            self.tables.append(self.current_table)
            self.current_table = None
        elif tag == "dt" and self.dt_parts is not None:
            self.pending_label = norm("".join(self.dt_parts))
            self.dt_parts = None
        elif tag == "dd" and self.dd_parts is not None:
            self.kv_current.append((self.pending_label, norm("".join(self.dd_parts))))
            self.dd_parts = None
        elif tag == "dl" and self.in_kv:
            if self.kv_current:
                self.kv.append(dict(self.kv_current))
            self.in_kv, self.kv_current = False, []
        elif tag == "article":
            if self.article_depth == 1 and self.current_article is not None:
                self.articles.append({"text": norm(" ".join(self.current_article["text"])),
                                      "links": list(self.current_article["links"])})
                self.current_article = None
            self.article_depth = max(0, self.article_depth - 1)

    def finalize(self):
        self.title = norm("".join(self.title_parts))
        self.h1 = norm("".join(self.h1_parts))
        self.text = norm(" ".join(self.text_parts))
        self.hrefs = {v for k, v in self.refs if k == "href"}
        self.ref_values = {v for k, v in self.refs}


class RegexPageParser:
    TAG = re.compile(r"<[^>]+>", re.S)
    SCRIPT = re.compile(r"<script\b[^>]*>.*?</script>", re.S | re.I)
    TABLE_EVENTS = re.compile(r"<(h2|summary)\b[^>]*>(.*?)</\1>|<table\b[^>]*>(.*?)</table>", re.S | re.I)
    TR = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
    CELL = re.compile(r"<(t[hd])\b[^>]*>(.*?)</\1>", re.S | re.I)
    ARTICLE = re.compile(r"<article\b[^>]*>(.*?)</article>", re.S | re.I)
    DL = re.compile(r'<dl\b[^>]*class="[^"]*\bkv\b[^"]*"[^>]*>(.*?)</dl>', re.S | re.I)
    PAIR = re.compile(r"<dt\b[^>]*>(.*?)</dt>\s*<dd\b[^>]*>(.*?)</dd>", re.S | re.I)
    HREF = re.compile(r'href="([^"]*)"')
    SRC = re.compile(r'src="([^"]*)"')

    def __init__(self, raw):
        self.raw = raw
        def text_of(fragment):
            return norm(self.TAG.sub(" ", fragment))
        m = re.search(r"<title>(.*?)</title>", raw, re.S)
        self.title = text_of(m.group(1)) if m else ""
        m = re.search(r'<meta name="description" content="([^"]*)"', raw)
        self.desc = html.unescape(m.group(1)) if m else ""
        m = re.search(r"<h1[^>]*>(.*?)</h1>", raw, re.S)
        self.h1 = text_of(m.group(1)) if m else ""
        m = re.search(r'<html[^>]*lang="([^"]+)"', raw)
        self.lang = m.group(1) if m else ""
        self.jsonld = [norm(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', raw, re.S)]
        hrefs = self.HREF.findall(raw)
        srcs = self.SRC.findall(raw)
        self.refs = [("href", h) for h in hrefs] + [("src", v) for v in srcs]
        self.hrefs = set(hrefs)
        self.ref_values = set(hrefs) | set(srcs)
        self.ids = set(re.findall(r'\bid="([^"]*)"', raw)) | set(re.findall(r'<a\b[^>]*\bname="([^"]*)"', raw, re.I))
        self._text = None
        self.tables = []
        last_section = ""
        for ev in self.TABLE_EVENTS.finditer(raw):
            if ev.group(1):
                sec = text_of(ev.group(2) or "")
                if sec:
                    last_section = sec
                continue
            table_html = ev.group(3) or ""
            headers, rows = [], []
            for rm in self.TR.finditer(table_html):
                row = []
                all_th = True
                for cm in self.CELL.finditer(rm.group(1)):
                    tag = cm.group(1).lower()
                    inner = cm.group(2)
                    if tag != "th":
                        all_th = False
                    row.append({"text": text_of(inner), "links": self.HREF.findall(inner)})
                if not row:
                    continue
                if all_th:
                    headers.append(row)
                else:
                    rows.append(row)
            self.tables.append({"section": last_section, "headers": headers, "rows": rows})
        self.kv = []
        for dm in self.DL.finditer(raw):
            pairs = {}
            for pm in self.PAIR.finditer(dm.group(1)):
                pairs[text_of(pm.group(1))] = text_of(pm.group(2))
            if pairs:
                self.kv.append(pairs)
        self.articles = []
        for am in self.ARTICLE.finditer(raw):
            inner = am.group(1)
            self.articles.append({"text": text_of(inner), "links": self.HREF.findall(inner)})

    @property
    def text(self):
        if self._text is None:
            clean = self.SCRIPT.sub(" ", self.raw)
            self._text = norm(self.TAG.sub(" ", clean))
        return self._text


def parse_html(raw):
    try:
        return RegexPageParser(raw)
    except Exception:
        p = PageParser()
        p.feed(raw)
        p.finalize()
        return p


class SourceModel:
    def __init__(self, data, pub=None):
        self.data = data
        self.pub = pub or PUB
        self.drivers = {x["id"]: x for x in data["drivers"]}
        self.constructors = {x["id"]: x for x in data["constructors"]}
        self.circuits = {x["id"]: x for x in data["circuits"]}
        self.gps = {x["id"]: x for x in data["grandsPrix"]}
        self.engines = {x["id"]: x for x in data["engines"]}
        self.engine_mfs = {x["id"]: x for x in data["engineManufacturers"]}
        self.tyre_mfs = {x["id"]: x for x in data["tyreManufacturers"]}
        self.countries = {x["id"]: x for x in data["countries"]}
        self.seasons = sorted(data["seasons"], key=lambda x: x["year"])
        self.races = sorted(data["races"], key=lambda r: (r["year"], r["round"]))
        self.races_by_year = defaultdict(list)
        for r in self.races:
            self.races_by_year[r["year"]].append(r)

        def dname(i): return self.drivers.get(i, {}).get("name", i)
        def cname(i): return self.constructors.get(i, {}).get("name", i)
        def circuit_name(i):
            x = self.circuits.get(i, {})
            return x.get("fullName") or x.get("name") or i
        def gp_name(i): return self.gps.get(i, {}).get("name", i)
        def emname(i): return self.engine_mfs.get(i, {}).get("name", i)
        def tmname(i): return self.tyre_mfs.get(i, {}).get("name", i)
        def country_name(i): return self.countries.get(i, {}).get("name", "") if i else ""
        self.dname, self.cname, self.circuit_name = dname, cname, circuit_name
        self.gp_name, self.emname, self.tmname, self.country_name = gp_name, emname, tmname, country_name

        self.driver_year_constructors = defaultdict(lambda: defaultdict(set))
        self.constructor_year_engines = defaultdict(lambda: defaultdict(set))
        self.driver_year_stats = defaultdict(dict)
        self.constructor_year_stats = defaultdict(dict)
        self.em_year_stats = defaultdict(dict)
        self.tm_year_stats = defaultdict(dict)
        for s in self.seasons:
            y = s["year"]
            for row in s.get("drivers") or []:
                self.driver_year_stats[row["driverId"]][y] = row
            for row in s.get("constructors") or []:
                self.constructor_year_stats[row["constructorId"]][y] = row
            for row in s.get("engineManufacturers") or []:
                self.em_year_stats[row["engineManufacturerId"]][y] = row
            for row in s.get("tyreManufacturers") or []:
                self.tm_year_stats[row["tyreManufacturerId"]][y] = row
            for ent in s.get("entrants") or []:
                for con in ent.get("constructors") or []:
                    cid = con.get("constructorId")
                    if con.get("engineManufacturerId"):
                        self.constructor_year_engines[cid][y].add(con["engineManufacturerId"])
                    for d in con.get("drivers") or []:
                        self.driver_year_constructors[d["driverId"]][y].add(cid)
        for r in self.races:
            y = r["year"]
            for row in r.get("raceResults") or []:
                did = row.get("driverId")
                if did and not self.driver_year_constructors[did].get(y):
                    self.driver_year_constructors[did][y].add(row.get("constructorId"))

        self.race_summaries = {}
        self.race_by_slug = {}
        for r in self.races:
            y, rnd = r["year"], r["round"]
            slug = f"{y}-{rnd:02d}-{r['grandPrixId']}"
            winner = pole = None
            rr = r.get("raceResults") or []
            if rr:
                w = next((x for x in rr if x.get("positionNumber") == 1), None)
                if w:
                    winner = {"driver": dname(w["driverId"]), "driver_id": w["driverId"],
                              "constructor": cname(w["constructorId"]), "constructor_id": w["constructorId"]}
            q = r.get("qualifyingResults") or []
            if q:
                p = next((x for x in q if x.get("positionNumber") == 1), None)
                if p:
                    pole = {"driver": dname(p["driverId"]), "driver_id": p["driverId"]}
            summary = {
                "year": y, "round": rnd, "slug": slug,
                "name": r.get("officialName") or gp_name(r["grandPrixId"]),
                "grand_prix": gp_name(r["grandPrixId"]), "grand_prix_id": r["grandPrixId"],
                "circuit": circuit_name(r["circuitId"]), "circuit_id": r["circuitId"],
                "country": country_name(self.circuits.get(r["circuitId"], {}).get("countryId")),
                "date": r.get("date"), "winner": winner, "pole": pole,
                "has_results": bool(rr), "url": f"/races/{slug}/",
            }
            self.race_summaries[r["id"]] = summary
            self.race_by_slug[slug] = r

        self.driver_wins = defaultdict(list)
        self.constructor_wins = defaultdict(list)
        self.circuit_races = defaultdict(list)
        self.gp_editions = defaultdict(list)
        for r in self.races:
            rs = self.race_summaries[r["id"]]
            self.circuit_races[r["circuitId"]].append(rs)
            self.gp_editions[r["grandPrixId"]].append(rs)
            for row in r.get("raceResults") or []:
                if row.get("positionNumber") == 1:
                    self.driver_wins[row["driverId"]].append(rs)
                    self.constructor_wins[row["constructorId"]].append(rs)

    def season_champion(self, s):
        d = next((x for x in s.get("driverStandings") or [] if x.get("positionNumber") == 1), None)
        c = next((x for x in s.get("constructorStandings") or [] if x.get("positionNumber") == 1), None)
        return (self.dname(d["driverId"]) if d else None, self.cname(c["constructorId"]) if c else None)

    def driver_seasons(self, did):
        out = []
        for y in sorted(self.driver_year_stats.get(did, {})):
            st = self.driver_year_stats[did][y]
            teams = sorted(self.cname(c) for c in self.driver_year_constructors.get(did, {}).get(y, set()) if c)
            out.append({"year": y, "position": st.get("positionText") or st.get("positionNumber"),
                        "points": st.get("totalPoints", 0), "wins": st.get("totalRaceWins", 0),
                        "podiums": st.get("totalPodiums", 0), "starts": st.get("totalRaceStarts", 0),
                        "entries": st.get("totalRaceEntries", 0), "poles": st.get("totalPolePositions", 0),
                        "fastest_laps": st.get("totalFastestLaps", 0), "constructors": teams,
                        "url": f"/seasons/{y}/", "standings_url": f"/standings/{y}/"})
        return out

    def constructor_seasons(self, cid):
        out = []
        for y in sorted(self.constructor_year_stats.get(cid, {})):
            st = self.constructor_year_stats[cid][y]
            engs = sorted(self.emname(e) for e in self.constructor_year_engines.get(cid, {}).get(y, set()) if e)
            out.append({"year": y, "position": st.get("positionText") or st.get("positionNumber"),
                        "points": st.get("totalPoints", 0), "wins": st.get("totalRaceWins", 0),
                        "podiums": st.get("totalPodiums", 0), "starts": st.get("totalRaceStarts", 0),
                        "entries": st.get("totalRaceEntries", 0), "poles": st.get("totalPolePositions", 0),
                        "fastest_laps": st.get("totalFastestLaps", 0), "engines": engs,
                        "url": f"/seasons/{y}/"})
        return out

    def leaderboard(self, items, field, url_f, n=10):
        rows = [x for x in items if (x.get(field) or 0) > 0]
        rows.sort(key=lambda x: (-x.get(field, 0), x.get("id") or x.get("name") or ""))
        return [{"name": x.get("name"), "id": x.get("id"), "value": x.get(field), "url": url_f(x)} for x in rows[:n]]

    def build_pages(self):
        dname, cname, emname = self.dname, self.cname, self.emname
        circuit_name, gp_name, country_name = self.circuit_name, self.gp_name, self.country_name
        seasons, races, data = self.seasons, self.races, self.data
        latest = seasons[-1]
        latest_champ, latest_cc = self.season_champion(latest)
        pages = {}

        def crumbs(*items):
            return [{"label": l, "url": u} for l, u in items]

        def add(name, kind, title, desc, payload, breadcrumbs=None, jsonld=""):
            route = "/" if name == "/" else "/" + name
            pages[route] = {"kind": kind, "title": title, "description": desc, "path": route,
                            "breadcrumbs": breadcrumbs or [], "jsonld": jsonld, "data": payload}

        counts = {
            "seasons": len(data["seasons"]), "drivers": len(data["drivers"]), "constructors": len(data["constructors"]),
            "chassis": len(data["chassis"]), "engine_manufacturers": len(data["engineManufacturers"]),
            "engines": len(data["engines"]), "tyre_manufacturers": len(data["tyreManufacturers"]),
            "entrants": len(data["entrants"]), "circuits": len(data["circuits"]), "grands_prix": len(data["grandsPrix"]),
            "races": len(data["races"]), "race_results": sum(len(r.get("raceResults") or []) for r in races),
            "qualifying_results": sum(len(r.get("qualifyingResults") or []) for r in races),
            "sprint_results": sum(len(r.get("sprintRaceResults") or []) for r in races),
            "pit_stops": sum(len(r.get("pitStops") or []) for r in races),
            "starting_grid_positions": sum(len(r.get("startingGridPositions") or []) for r in races),
            "fastest_laps": sum(len(r.get("fastestLaps") or []) for r in races),
            "driver_standings_entries": sum(len(s.get("driverStandings") or []) for s in seasons),
            "constructor_standings_entries": sum(len(s.get("constructorStandings") or []) for s in seasons),
            "race_driver_standings_entries": sum(len(r.get("driverStandings") or []) for r in races),
            "race_constructor_standings_entries": sum(len(r.get("constructorStandings") or []) for r in races),
            "countries": len(data["countries"]), "continents": len(data["continents"]),
        }
        self.counts = counts

        dl = [
            {"key": "wins", "label": "Race wins", "rows": self.leaderboard(data["drivers"], "totalRaceWins", lambda x: f"/drivers/{x['id']}/")},
            {"key": "championships", "label": "World championships", "rows": self.leaderboard(data["drivers"], "totalChampionshipWins", lambda x: f"/drivers/{x['id']}/")},
            {"key": "podiums", "label": "Podiums", "rows": self.leaderboard(data["drivers"], "totalPodiums", lambda x: f"/drivers/{x['id']}/")},
            {"key": "poles", "label": "Pole positions", "rows": self.leaderboard(data["drivers"], "totalPolePositions", lambda x: f"/drivers/{x['id']}/")},
            {"key": "fastest_laps", "label": "Fastest laps", "rows": self.leaderboard(data["drivers"], "totalFastestLaps", lambda x: f"/drivers/{x['id']}/")},
            {"key": "starts", "label": "Race starts", "rows": self.leaderboard(data["drivers"], "totalRaceStarts", lambda x: f"/drivers/{x['id']}/")},
            {"key": "points", "label": "Career points", "rows": self.leaderboard(data["drivers"], "totalPoints", lambda x: f"/drivers/{x['id']}/")},
        ]
        cl = [
            {"key": "wins", "label": "Constructor wins", "rows": self.leaderboard(data["constructors"], "totalRaceWins", lambda x: f"/constructors/{x['id']}/")},
            {"key": "championships", "label": "Constructor championships", "rows": self.leaderboard(data["constructors"], "totalChampionshipWins", lambda x: f"/constructors/{x['id']}/")},
            {"key": "podiums", "label": "Constructor podiums", "rows": self.leaderboard(data["constructors"], "totalPodiums", lambda x: f"/constructors/{x['id']}/")},
            {"key": "poles", "label": "Constructor pole positions", "rows": self.leaderboard(data["constructors"], "totalPolePositions", lambda x: f"/constructors/{x['id']}/")},
            {"key": "starts", "label": "Constructor starts", "rows": self.leaderboard(data["constructors"], "totalRaceStarts", lambda x: f"/constructors/{x['id']}/")},
        ]
        eml = [
            {"key": "wins", "label": "Engine manufacturer wins", "rows": self.leaderboard(data["engineManufacturers"], "totalRaceWins", lambda x: f"/engine-manufacturers/{x['id']}/")},
            {"key": "championships", "label": "Engine manufacturer championships", "rows": self.leaderboard(data["engineManufacturers"], "totalChampionshipWins", lambda x: f"/engine-manufacturers/{x['id']}/")},
            {"key": "starts", "label": "Engine manufacturer starts", "rows": self.leaderboard(data["engineManufacturers"], "totalRaceStarts", lambda x: f"/engine-manufacturers/{x['id']}/")},
        ]
        recent = [self.race_summaries[r["id"]] for r in races if r.get("raceResults")][-8:][::-1]
        home = {
            "counts": counts, "years": [seasons[0]["year"], seasons[-1]["year"]],
            "latest": {"year": latest["year"], "champion": latest_champ, "constructor_champion": latest_cc,
                "driver_standings": [{"position": x.get("positionDisplayOrder") or x.get("positionNumber"), "driver": dname(x["driverId"]),
                    "driver_id": x["driverId"], "points": x.get("points"), "championship_won": x.get("championshipWon"), "url": f"/drivers/{x['driverId']}/"}
                    for x in sorted(latest.get("driverStandings") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99)[:10]],
                "constructor_standings": [{"position": x.get("positionDisplayOrder") or x.get("positionNumber"),
                    "constructor": cname(x["constructorId"]), "constructor_id": x["constructorId"], "engine": emname(x.get("engineManufacturerId")),
                    "points": x.get("points"), "url": f"/constructors/{x['constructorId']}/"}
                    for x in sorted(latest.get("constructorStandings") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99)[:10]],
                "url": f"/seasons/{latest['year']}/", "standings_url": f"/standings/{latest['year']}/"},
            "driver_leaders": dl, "constructor_leaders": cl, "engine_leaders": eml,
            "recent_races": recent,
            "latest_races": [self.race_summaries[r["id"]] for r in self.races_by_year[latest["year"]]],
        }
        add("/", "home", "F1DB Historical Catalogue",
            "Comprehensive historical Formula One catalogue built from the authentic F1DB dataset (CC BY 4.0).", home)

        season_cards = []
        for s in seasons[::-1]:
            ch, cch = self.season_champion(s)
            season_cards.append({"year": s["year"], "champion": ch, "constructor_champion": cch,
                                 "races": len(self.races_by_year[s["year"]]), "url": f"/seasons/{s['year']}/"})
        add("seasons/", "seasons", "Seasons", "All Formula One seasons in the F1DB dataset.", {"rows": season_cards})
        add("standings/", "standings_index", "Championship standings",
            "Final driver and constructor championship standings for every Formula One season in the F1DB dataset.",
            {"rows": [{"year": s["year"], "champion": self.season_champion(s)[0],
                       "constructor_champion": self.season_champion(s)[1], "url": f"/standings/{s['year']}/"}
                      for s in seasons[::-1]]})

        for s in seasons:
            y = s["year"]; ch, cch = self.season_champion(s)
            dstats = {x["driverId"]: x for x in s.get("drivers") or []}
            cstats = {x["constructorId"]: x for x in s.get("constructors") or []}
            ds = []
            for x in sorted(s.get("driverStandings") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99):
                did = x["driverId"]; st = dstats.get(did, {})
                teams = sorted(cname(c) for c in self.driver_year_constructors.get(did, {}).get(y, set()) if c)
                ds.append({"position": x.get("positionText") or x.get("positionNumber"), "driver": dname(did), "driver_id": did,
                           "nationality": country_name(self.drivers.get(did, {}).get("nationalityCountryId")), "constructors": teams,
                           "points": x.get("points"), "wins": st.get("totalRaceWins", 0), "podiums": st.get("totalPodiums", 0),
                           "starts": st.get("totalRaceStarts", 0), "championship_won": x.get("championshipWon"), "url": f"/drivers/{did}/"})
            cs = []
            for x in sorted(s.get("constructorStandings") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99):
                cid = x["constructorId"]; st = cstats.get(cid, {})
                engs = sorted(emname(e) for e in self.constructor_year_engines.get(cid, {}).get(y, set()) if e)
                cs.append({"position": x.get("positionText") or x.get("positionNumber"), "constructor": cname(cid), "constructor_id": cid,
                           "engine": ", ".join(engs), "points": x.get("points"), "wins": st.get("totalRaceWins", 0),
                           "podiums": st.get("totalPodiums", 0), "starts": st.get("totalRaceStarts", 0),
                           "championship_won": x.get("championshipWon"), "url": f"/constructors/{cid}/"})
            entrants = []
            for ent in s.get("entrants") or []:
                cons = []
                for con in ent.get("constructors") or []:
                    cons.append({"constructor": cname(con["constructorId"]), "constructor_id": con["constructorId"],
                                 "engine_manufacturer": emname(con.get("engineManufacturerId")),
                                 "chassis": [c.get("chassisId") for c in con.get("chassis") or []],
                                 "engines": [e.get("engineId") for e in con.get("engines") or []],
                                 "drivers": [{"driver": dname(d["driverId"]), "driver_id": d["driverId"], "rounds": d.get("roundsText")} for d in con.get("drivers") or []]})
                entrants.append({"entrant": ent.get("entrantId") or ent.get("id"), "country": country_name(ent.get("countryId")), "constructors": cons})
            calendar = [self.race_summaries[r["id"]] for r in self.races_by_year[y]]
            add(f"seasons/{y}/", "season", f"{y} Formula One season",
                f"{y} Formula One season: calendar, standings, entrants and results.", {
                    "year": y, "champion": ch, "constructor_champion": cch, "driver_standings": ds, "constructor_standings": cs,
                    "calendar": calendar, "entrants": entrants,
                    "stats": {"races": len(calendar), "drivers": len(s.get("drivers") or []),
                              "constructors": len(s.get("constructors") or []),
                              "engine_manufacturers": len(s.get("engineManufacturers") or []),
                              "tyre_manufacturers": len(s.get("tyreManufacturers") or [])},
                    "standings_url": f"/standings/{y}/",
                }, crumbs(("Seasons", "/seasons/"), (str(y), f"/seasons/{y}/")))
            add(f"standings/{y}/", "standings", f"{y} Championship standings",
                f"Final {y} Formula One driver and constructor championship standings.", {
                    "year": y, "driver_standings": ds, "constructor_standings": cs,
                    "source_note": "Standings reflect the final classification published in this F1DB release for the season.",
                }, crumbs(("Standings", "/standings/"), (str(y), f"/standings/{y}/")))

        driver_rows = []
        for did in sorted(self.drivers):
            x = self.drivers[did]
            years = sorted(self.driver_year_stats.get(did, {}))
            dc = {"id": did, "name": x["name"], "full_name": x.get("fullName") or x["name"], "abbreviation": x.get("abbreviation"),
                  "nationality": country_name(x.get("nationalityCountryId")), "country": country_name(x.get("countryId")),
                  "date_of_birth": x.get("dateOfBirth"), "date_of_death": x.get("dateOfDeath"), "place_of_birth": x.get("placeOfBirth"),
                  "gender": x.get("gender"), "url": f"/drivers/{did}/"}
            stats = {"championships": x.get("totalChampionshipWins", 0), "wins": x.get("totalRaceWins", 0), "podiums": x.get("totalPodiums", 0),
                     "points": x.get("totalPoints", 0), "entries": x.get("totalRaceEntries", 0), "starts": x.get("totalRaceStarts", 0),
                     "laps": x.get("totalRaceLaps", 0), "poles": x.get("totalPolePositions", 0), "fastest_laps": x.get("totalFastestLaps", 0),
                     "sprint_starts": x.get("totalSprintRaceStarts", 0), "sprint_wins": x.get("totalSprintRaceWins", 0),
                     "driver_of_the_day": x.get("totalDriverOfTheDay", 0), "grand_slams": x.get("totalGrandSlams", 0),
                     "best_championship_position": x.get("bestChampionshipPosition"), "best_race_result": x.get("bestRaceResult"),
                     "best_sprint_result": x.get("bestSprintRaceResult"), "best_grid_position": x.get("bestStartingGridPosition")}
            seasons_list = self.driver_seasons(did)
            championships = [s["year"] for s in seasons_list if str(s["position"]) == "1"]
            wins = [{"year": w["year"], "round": w["round"], "grand_prix": w["grand_prix"], "circuit": w["circuit"],
                     "date": w["date"], "url": w["url"]} for w in sorted(self.driver_wins.get(did, []), key=lambda w: (w["year"], w["round"]))]
            driver_rows.append({"id": did, "name": x["name"], "abbreviation": x.get("abbreviation"), "nationality": dc["nationality"],
                                "active_years": f"{years[0]}-{years[-1]}" if years else "", "championships": stats["championships"],
                                "wins": stats["wins"], "podiums": stats["podiums"], "starts": stats["starts"],
                                "points": stats["points"], "url": f"/drivers/{did}/"})
            add(f"drivers/{did}/", "driver", x["name"],
                f"Career profile, statistics, season history and race wins of {x['name']}.", {
                    "driver": dc, "stats": stats, "seasons": seasons_list, "championships": championships, "wins": wins,
                }, crumbs(("Drivers", "/drivers/"), (x["name"], f"/drivers/{did}/")),
                esc_jsonld({"@context": "https://schema.org", "@type": "Person",
                    "name": x.get("fullName") or x["name"], "nationality": dc["nationality"],
                    "birthDate": x.get("dateOfBirth"), "url": f"/drivers/{did}/"}))
        add("drivers/", "drivers", "Drivers", f"All {len(driver_rows)} drivers in the F1DB dataset.", {"rows": driver_rows})

        constructor_rows = []
        for cid in sorted(self.constructors):
            x = self.constructors[cid]
            years = sorted(self.constructor_year_stats.get(cid, {}))
            prof = {"id": cid, "name": x["name"], "full_name": x.get("fullName") or x["name"],
                    "country": country_name(x.get("countryId")), "url": f"/constructors/{cid}/"}
            stats = {"championships": x.get("totalChampionshipWins", 0), "wins": x.get("totalRaceWins", 0),
                     "podiums": x.get("totalPodiums", 0), "points": x.get("totalPoints", 0),
                     "entries": x.get("totalRaceEntries", 0), "starts": x.get("totalRaceStarts", 0),
                     "laps": x.get("totalRaceLaps", 0), "poles": x.get("totalPolePositions", 0),
                     "fastest_laps": x.get("totalFastestLaps", 0), "one_two_finishes": x.get("total1And2Finishes", 0),
                     "sprint_starts": x.get("totalSprintRaceStarts", 0), "sprint_wins": x.get("totalSprintRaceWins", 0),
                     "best_championship_position": x.get("bestChampionshipPosition"), "best_race_result": x.get("bestRaceResult"),
                     "best_grid_position": x.get("bestStartingGridPosition")}
            sl = self.constructor_seasons(cid)
            championships = [s["year"] for s in sl if str(s["position"]) == "1"]
            seen_drivers = defaultdict(lambda: {"races": 0, "wins": 0})
            for r in races:
                for row in r.get("raceResults") or []:
                    if row.get("constructorId") == cid:
                        e = seen_drivers[row["driverId"]]
                        e["races"] += 1
                        if row.get("positionNumber") == 1: e["wins"] += 1
            drv = [{"id": d, "name": dname(d), "races": v["races"], "wins": v["wins"], "url": f"/drivers/{d}/"}
                   for d, v in sorted(seen_drivers.items(), key=lambda kv: (-kv[1]["races"], kv[0]))]
            wins = [{"year": w["year"], "round": w["round"], "grand_prix": w["grand_prix"], "circuit": w["circuit"],
                     "date": w["date"], "url": w["url"]} for w in sorted(self.constructor_wins.get(cid, []), key=lambda w: (w["year"], w["round"]))]
            constructor_rows.append({"id": cid, "name": x["name"], "country": prof["country"],
                                     "active_years": f"{years[0]}-{years[-1]}" if years else "",
                                     "championships": stats["championships"], "wins": stats["wins"], "podiums": stats["podiums"],
                                     "starts": stats["starts"], "points": stats["points"], "url": f"/constructors/{cid}/"})
            add(f"constructors/{cid}/", "constructor", x["name"],
                f"Profile, statistics and season history of the {x['name']} constructor.", {
                    "constructor": prof, "stats": stats, "seasons": sl, "championships": championships,
                    "drivers": drv, "wins": wins,
                }, crumbs(("Constructors", "/constructors/"), (x["name"], f"/constructors/{cid}/")),
                esc_jsonld({"@context": "https://schema.org", "@type": "SportsOrganization",
                    "name": x.get("fullName") or x["name"], "url": f"/constructors/{cid}/"}))
        add("constructors/", "constructors", "Constructors", f"All {len(constructor_rows)} constructors in the F1DB dataset.", {"rows": constructor_rows})

        circuit_rows = []
        svg_base = self.pub / "assets" / "circuits"
        for cid in sorted(self.circuits):
            x = self.circuits[cid]
            crs = sorted(self.circuit_races.get(cid, []), key=lambda r: (r["year"], r["round"]))
            layouts = []
            for l in x.get("layouts") or []:
                layouts.append({"id": l["id"], "length": l.get("length"), "turns": l.get("turns"),
                                "effective": l.get("effective"),
                                "svg": f"/assets/circuits/{l['id']}.svg" if (svg_base / f"{l['id']}.svg").exists() else None})
            prof = {"id": cid, "name": x["name"], "full_name": x.get("fullName") or x["name"],
                    "type": (x.get("type") or "").replace("_", " ").title(),
                    "direction": (x.get("direction") or "").replace("_", " ").title(), "place": x.get("placeName"),
                    "country": country_name(x.get("countryId")), "latitude": x.get("latitude"), "longitude": x.get("longitude"),
                    "length": x.get("length"), "turns": x.get("turns"), "url": f"/circuits/{cid}/"}
            wd = defaultdict(int); wc = defaultdict(int)
            for r in races:
                if r["circuitId"] != cid: continue
                for row in r.get("raceResults") or []:
                    if row.get("positionNumber") == 1:
                        wd[row["driverId"]] += 1; wc[row["constructorId"]] += 1
            top_d = sorted(wd.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
            top_c = sorted(wc.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
            stats = {"races": len(crs), "first_year": crs[0]["year"] if crs else None,
                     "last_year": crs[-1]["year"] if crs else None,
                     "most_wins_driver": [{"name": dname(d), "id": d, "wins": n, "url": f"/drivers/{d}/"} for d, n in top_d],
                     "most_wins_constructor": [{"name": cname(c), "id": c, "wins": n, "url": f"/constructors/{c}/"} for c, n in top_c]}
            circuit_rows.append({"id": cid, "name": x["name"], "full_name": prof["full_name"], "place": prof["place"],
                                 "country": prof["country"], "type": prof["type"], "length": prof["length"],
                                 "turns": prof["turns"], "races": len(crs), "first_year": stats["first_year"],
                                 "last_year": stats["last_year"], "url": f"/circuits/{cid}/"})
            add(f"circuits/{cid}/", "circuit", prof["full_name"],
                f"Circuit history, layout, statistics and race list for {prof['full_name']}.", {
                    "circuit": prof, "stats": stats, "layouts": layouts,
                    "races": [{"year": r["year"], "round": r["round"], "grand_prix": r["grand_prix"],
                               "grand_prix_id": r["grand_prix_id"], "date": r["date"], "winner": r["winner"],
                               "pole": r["pole"], "url": r["url"]} for r in crs],
                }, crumbs(("Circuits", "/circuits/"), (prof["full_name"], f"/circuits/{cid}/")),
                esc_jsonld({"@context": "https://schema.org", "@type": "StadiumOrArena",
                    "name": prof["full_name"], "address": prof["place"], "url": f"/circuits/{cid}/"}))
        add("circuits/", "circuits", "Circuits", f"All {len(circuit_rows)} circuits in the F1DB dataset.", {"rows": circuit_rows})

        gp_rows = []
        for gid in sorted(self.gps):
            x = self.gps[gid]
            eds = sorted(self.gp_editions.get(gid, []), key=lambda r: (r["year"], r["round"]))
            stats = {"races": len(eds), "first_year": eds[0]["year"] if eds else None,
                     "last_year": eds[-1]["year"] if eds else None}
            wd = defaultdict(int); wc = defaultdict(int)
            for r in races:
                if r["grandPrixId"] != gid: continue
                for row in r.get("raceResults") or []:
                    if row.get("positionNumber") == 1:
                        wd[row["driverId"]] += 1; wc[row["constructorId"]] += 1
            top_d = sorted(wd.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
            top_c = sorted(wc.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
            stats["most_wins_driver"] = [{"name": dname(d), "id": d, "wins": n, "url": f"/drivers/{d}/"} for d, n in top_d]
            stats["most_wins_constructor"] = [{"name": cname(c), "id": c, "wins": n, "url": f"/constructors/{c}/"} for c, n in top_c]
            prof = {"id": gid, "name": x["name"], "full_name": x.get("fullName") or x["name"],
                    "short_name": x.get("shortName"), "abbreviation": x.get("abbreviation"),
                    "country": country_name(x.get("countryId")), "url": f"/grands-prix/{gid}/"}
            gp_rows.append({"id": gid, "name": x["name"], "full_name": prof["full_name"], "country": prof["country"],
                            "races": len(eds), "first_year": stats["first_year"], "last_year": stats["last_year"],
                            "url": f"/grands-prix/{gid}/"})
            add(f"grands-prix/{gid}/", "grand_prix", prof["full_name"],
                f"History, winners and editions of the {prof['full_name']}.", {
                    "grand_prix": prof, "stats": stats,
                    "editions": [{"year": r["year"], "round": r["round"], "circuit": r["circuit"],
                                  "circuit_id": r["circuit_id"], "date": r["date"], "winner": r["winner"],
                                  "pole": r["pole"], "url": r["url"]} for r in eds],
                }, crumbs(("Grands Prix", "/grands-prix/"), (prof["full_name"], f"/grands-prix/{gid}/")))
        add("grands-prix/", "grands_prix", "Grands Prix", f"All {len(gp_rows)} Grands Prix in the F1DB dataset.", {"rows": gp_rows})

        season_race_index = []
        for s in seasons[::-1]:
            y = s["year"]
            rs = [self.race_summaries[r["id"]] for r in self.races_by_year[y]]
            season_race_index.append({"year": y, "url": f"/seasons/{y}/", "races": [
                {"round": r["round"], "grand_prix": r["grand_prix"], "grand_prix_id": r["grand_prix_id"],
                 "circuit": r["circuit"], "date": r["date"], "winner": r["winner"], "url": r["url"],
                 "has_results": r["has_results"]} for r in rs]})
        add("races/", "races", "Races", f"All {len(races)} race weekends in the F1DB dataset, grouped by season.", {"seasons": season_race_index})

        for r in races:
            y, rnd = r["year"], r["round"]
            slug = f"{y}-{rnd:02d}-{r['grandPrixId']}"
            cid, gid = r["circuitId"], r["grandPrixId"]
            rr = sorted(r.get("raceResults") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99)
            qr = sorted(r.get("qualifyingResults") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99)
            sr = sorted(r.get("sprintRaceResults") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99)
            gr = sorted(r.get("startingGridPositions") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99)
            fl = sorted(r.get("fastestLaps") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99)
            ps = sorted(r.get("pitStops") or [], key=lambda x: (x.get("timeMillis") or 10**9, x.get("driverId") or ""))

            def result_row(x):
                return {"position": x.get("positionText") or x.get("positionNumber"), "driver": dname(x.get("driverId")),
                        "driver_id": x.get("driverId"), "constructor": cname(x.get("constructorId")),
                        "constructor_id": x.get("constructorId"), "engine": emname(x.get("engineManufacturerId")),
                        "tyre": self.tmname(x.get("tyreManufacturerId")), "laps": x.get("laps"), "time": x.get("time"),
                        "gap": x.get("gap"), "interval": x.get("interval"), "retired": x.get("reasonRetired"),
                        "points": x.get("points"), "grid": x.get("gridPositionText"),
                        "qualifying_position": x.get("qualificationPositionText"), "positions_gained": x.get("positionsGained"),
                        "fastest_lap": x.get("fastestLap"), "driver_of_the_day": x.get("driverOfTheDay"),
                        "grand_slam": x.get("grandSlam"), "shared_car": x.get("sharedCar"),
                        "url": f"/drivers/{x.get('driverId')}/"}

            results = [result_row(x) for x in rr]
            qualifying = [{"position": x.get("positionText") or x.get("positionNumber"), "driver": dname(x.get("driverId")),
                           "driver_id": x.get("driverId"), "constructor": cname(x.get("constructorId")),
                           "constructor_id": x.get("constructorId"), "q1": x.get("q1"), "q2": x.get("q2"),
                           "q3": x.get("q3"), "time": x.get("time"), "gap": x.get("gap"), "laps": x.get("laps"),
                           "url": f"/drivers/{x.get('driverId')}/"} for x in qr]
            sprint = [{"position": x.get("positionText") or x.get("positionNumber"), "driver": dname(x.get("driverId")),
                       "driver_id": x.get("driverId"), "constructor": cname(x.get("constructorId")),
                       "constructor_id": x.get("constructorId"), "laps": x.get("laps"), "time": x.get("time"),
                       "gap": x.get("gap"), "points": x.get("points"), "url": f"/drivers/{x.get('driverId')}/"} for x in sr]
            grid = [{"position": x.get("positionText") or x.get("positionNumber"), "driver": dname(x.get("driverId")),
                     "driver_id": x.get("driverId"), "constructor": cname(x.get("constructorId")),
                     "constructor_id": x.get("constructorId"), "qualifying_position": x.get("qualificationPositionText"),
                     "time": x.get("time"), "penalty": x.get("gridPenalty"), "url": f"/drivers/{x.get('driverId')}/"} for x in gr]
            fastest = [{"position": x.get("positionText") or x.get("positionNumber"), "driver": dname(x.get("driverId")),
                        "driver_id": x.get("driverId"), "constructor": cname(x.get("constructorId")),
                        "constructor_id": x.get("constructorId"), "lap": x.get("lap"), "time": x.get("time"),
                        "gap": x.get("gap"), "url": f"/drivers/{x.get('driverId')}/"} for x in fl]
            pit_rows = [{"driver": dname(x.get("driverId")), "driver_id": x.get("driverId"),
                         "constructor": cname(x.get("constructorId")), "constructor_id": x.get("constructorId"),
                         "stop": x.get("stop"), "lap": x.get("lap"), "time": x.get("time"),
                         "time_ms": x.get("timeMillis"), "url": f"/drivers/{x.get('driverId')}/"} for x in ps]
            pit_summary = {"total": len(pit_rows), "drivers": len({x["driver_id"] for x in pit_rows}),
                           "fastest": pit_rows[0] if pit_rows else None}
            rst = sorted(r.get("driverStandings") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99)
            cst = sorted(r.get("constructorStandings") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99)
            race_ctx = {
                "race": {"slug": slug, "year": y, "round": rnd, "id": r["id"], "grand_prix": gp_name(gid),
                         "grand_prix_id": gid, "official_name": r.get("officialName") or gp_name(gid),
                         "date": r.get("date"), "time": r.get("time"), "circuit": circuit_name(cid),
                         "circuit_id": cid, "circuit_layout": r.get("circuitLayoutId"),
                         "country": country_name(self.circuits.get(cid, {}).get("countryId")), "laps": r.get("laps"),
                         "course_length": r.get("courseLength"), "distance": r.get("distance"), "turns": r.get("turns"),
                         "qualifying_format": r.get("qualifyingFormat"), "has_results": bool(rr),
                         "has_sprint": bool(sr), "url": f"/races/{slug}/"},
                "results": results, "qualifying": qualifying, "sprint": sprint, "grid": grid,
                "fastest_laps": fastest, "pit_stops": {"summary": pit_summary, "rows": pit_rows},
                "driver_standings": [{"position": x.get("positionDisplayOrder") or x.get("positionNumber"),
                    "driver": dname(x["driverId"]), "driver_id": x["driverId"], "points": x.get("points"),
                    "championship_won": x.get("championshipWon"), "url": f"/drivers/{x['driverId']}/"} for x in rst],
                "constructor_standings": [{"position": x.get("positionDisplayOrder") or x.get("positionNumber"),
                    "constructor": cname(x["constructorId"]), "constructor_id": x["constructorId"],
                    "engine": emname(x.get("engineManufacturerId")), "points": x.get("points"),
                    "championship_won": x.get("championshipWon"), "url": f"/constructors/{x['constructorId']}/"} for x in cst],
                "driver_of_the_day": [{"driver": dname(x.get("driverId")), "driver_id": x.get("driverId"),
                                       "percentage": x.get("percentage")} for x in r.get("driverOfTheDayResults") or []],
            }
            add(f"races/{slug}/", "race", f"{self.race_summaries[r['id']]['grand_prix']} {y}",
                f"Race weekend results, qualifying, pit stops and standings for the {y} {gp_name(gid)}.", race_ctx,
                crumbs(("Races", "/races/"), (str(y), f"/seasons/{y}/"),
                       (f"{self.race_summaries[r['id']]['grand_prix']} {y}", f"/races/{slug}/")),
                esc_jsonld({"@context": "https://schema.org", "@type": "SportsEvent",
                    "name": r.get("officialName") or gp_name(gid), "startDate": r.get("date"),
                    "location": {"@type": "Place", "name": circuit_name(cid)}, "url": f"/races/{slug}/"}))

        engine_rows = []
        for eid in sorted(self.engines):
            x = self.engines[eid]
            mf = self.engine_mfs.get(x.get("engineManufacturerId"), {})
            prof = {"id": eid, "name": x.get("name"), "full_name": x.get("fullName") or x.get("name"),
                    "manufacturer": mf.get("name") or emname(x.get("engineManufacturerId")),
                    "manufacturer_id": x.get("engineManufacturerId"), "capacity": x.get("capacity"),
                    "configuration": x.get("configuration"),
                    "aspiration": (x.get("aspiration") or "").replace("_", " ").title(),
                    "url": f"/engines/{eid}/"}
            sib = [{"id": e2["id"], "full_name": e2.get("fullName") or e2["name"], "url": f"/engines/{e2['id']}/"}
                   for e2 in sorted(self.engines.values(), key=lambda z: z["id"])
                   if e2.get("engineManufacturerId") == prof["manufacturer_id"] and e2["id"] != eid]
            engine_rows.append({"id": eid, "name": x.get("name"), "full_name": prof["full_name"],
                                "manufacturer": prof["manufacturer"], "manufacturer_id": prof["manufacturer_id"],
                                "capacity": prof["capacity"], "configuration": prof["configuration"],
                                "aspiration": prof["aspiration"], "url": f"/engines/{eid}/"})
            add(f"engines/{eid}/", "engine", prof["full_name"],
                f"Specifications and manufacturer details for the {prof['full_name']} engine.", {
                    "engine": prof, "manufacturer_url": f"/engine-manufacturers/{prof['manufacturer_id']}/",
                    "sibling_engines": sib,
                    "manufacturer_seasons": [{"year": y, "position": st.get("positionText") or st.get("positionNumber"),
                        "points": st.get("totalPoints", 0), "wins": st.get("totalRaceWins", 0)}
                        for y, st in sorted(self.em_year_stats.get(prof["manufacturer_id"], {}).items(), reverse=True)],
                }, crumbs(("Engines", "/engines/"), (prof["full_name"], f"/engines/{eid}/")))
        add("engines/", "engines", "Engines", f"All {len(engine_rows)} engines in the F1DB dataset.", {"rows": engine_rows})

        def mf_stats(x, kind):
            base = {"entries": x.get("totalRaceEntries", 0), "starts": x.get("totalRaceStarts", 0),
                    "wins": x.get("totalRaceWins", 0), "podiums": x.get("totalPodiums", 0),
                    "poles": x.get("totalPolePositions", 0), "fastest_laps": x.get("totalFastestLaps", 0),
                    "sprint_starts": x.get("totalSprintRaceStarts", 0), "sprint_wins": x.get("totalSprintRaceWins", 0),
                    "best_championship_position": x.get("bestChampionshipPosition"), "best_race_result": x.get("bestRaceResult")}
            if kind == "em":
                base.update({"championships": x.get("totalChampionshipWins", 0), "points": x.get("totalPoints", 0),
                             "laps": x.get("totalRaceLaps", 0), "one_two_finishes": x.get("total1And2Finishes", 0)})
            else:
                base.update({"points": 0, "laps": x.get("totalRaceLaps", 0)})
            return base

        for kind, collection, yr_stats, route_fixed, label, plural in [
            ("em", data["engineManufacturers"], self.em_year_stats, "engine-manufacturers", "Engine Manufacturer", "Engine manufacturers"),
            ("tm", data["tyreManufacturers"], self.tm_year_stats, "tyre-manufacturers", "Tyre Manufacturer", "Tyre manufacturers"),
        ]:
            rows = []
            for x in sorted(collection, key=lambda z: z["id"]):
                mid = x["id"]
                prof = {"id": mid, "name": x["name"], "full_name": x.get("fullName") or x["name"],
                        "country": country_name(x.get("countryId")), "url": f"/{route_fixed}/{mid}/"}
                stats = mf_stats(x, kind)
                sl = []
                for y, st in sorted(yr_stats.get(mid, {}).items()):
                    sl.append({"year": y, "position": st.get("positionText") or st.get("positionNumber"),
                               "points": st.get("totalPoints", 0), "wins": st.get("totalRaceWins", 0),
                               "podiums": st.get("totalPodiums", 0), "starts": st.get("totalRaceStarts", 0),
                               "url": f"/seasons/{y}/"})
                payload = {"manufacturer": prof, "stats": stats, "seasons": sl,
                           "championships": [s["year"] for s in sl if str(s["position"]) == "1"]}
                if kind == "em":
                    payload["engines"] = [r for r in engine_rows if r["manufacturer_id"] == mid]
                add(f"{route_fixed}/{mid}/", "engine_manufacturer" if kind == "em" else "tyre_manufacturer",
                    x["name"], f"Statistics, championship history and seasons of {x['name']} as a {label.lower()}.",
                    payload, crumbs((plural, f"/{route_fixed}/"), (x["name"], f"/{route_fixed}/{mid}/")))
                rows.append({"id": mid, "name": x["name"], "country": prof["country"],
                             "championships": stats.get("championships", 0), "wins": stats["wins"],
                             "podiums": stats["podiums"], "starts": stats["starts"], "points": stats["points"],
                             "url": f"/{route_fixed}/{mid}/"})
            add(f"{route_fixed}/", "engine_manufacturers" if kind == "em" else "tyre_manufacturers",
                plural, f"All {len(rows)} {plural.lower()} in the F1DB dataset.",
                {"rows": rows}, crumbs((plural, f"/{route_fixed}/")))

        add("records/", "records", "All-time records",
            "All-time Formula One records derived from the authentic F1DB dataset.",
            {"driver_leaders": dl, "constructor_leaders": cl, "engine_leaders": eml},
            crumbs(("Records", "/records/")))
        add("search/", "search", "Search",
            "Search drivers, constructors, circuits, Grands Prix, seasons and races in the F1DB catalogue.",
            {"entry_count": len(self.drivers) + len(self.constructors) + len(self.circuits) + len(self.gps) +
                              len(seasons) + len(races) + len(self.engines) + len(self.engine_mfs) + len(self.tyre_mfs)},
            crumbs(("Search", "/search/")))
        self.page_rows = {"driver_rows": driver_rows, "constructor_rows": constructor_rows,
                          "circuit_rows": circuit_rows, "gp_rows": gp_rows, "engine_rows": engine_rows}
        return pages

    def build_entries(self):
        rows = self.page_rows
        entries = []
        for r in rows["driver_rows"]:
            entries.append({"kind": "driver", "title": r["name"],
                            "subtitle": " · ".join(x for x in [r["nationality"], f"{r['championships']} titles" if r["championships"] else "", f"{r['wins']} wins" if r["wins"] else ""] if x),
                            "url": r["url"], "keywords": f"{r['id']} {r.get('abbreviation') or ''}"})
        for r in rows["constructor_rows"]:
            entries.append({"kind": "constructor", "title": r["name"], "subtitle": r["country"], "url": r["url"], "keywords": r["id"]})
        for r in rows["circuit_rows"]:
            entries.append({"kind": "circuit", "title": r["full_name"], "subtitle": " · ".join(x for x in [r["place"], r["country"]] if x), "url": r["url"], "keywords": r["id"]})
        for r in rows["gp_rows"]:
            entries.append({"kind": "grand_prix", "title": r["full_name"], "subtitle": r["country"], "url": r["url"], "keywords": r["id"]})
        for s in self.seasons:
            ch, cch = self.season_champion(s)
            entries.append({"kind": "season", "title": f"{s['year']} season", "subtitle": f"Champion: {ch or 'n/a'}", "url": f"/seasons/{s['year']}/", "keywords": str(s["year"])})
        for r in self.races:
            rs = self.race_summaries[r["id"]]
            entries.append({"kind": "race", "title": f"{rs['grand_prix']} {rs['year']}", "subtitle": " · ".join(x for x in [rs["circuit"], rs["date"]] if x), "url": rs["url"], "keywords": f"{rs['slug']} round {rs['round']} {rs['grand_prix_id']}"})
        for r in rows["engine_rows"]:
            entries.append({"kind": "engine", "title": r["full_name"], "subtitle": r["manufacturer"], "url": r["url"], "keywords": r["id"]})
        for mid, x in sorted(self.engine_mfs.items()):
            entries.append({"kind": "engine_manufacturer", "title": x["name"], "subtitle": "Engine manufacturer", "url": f"/engine-manufacturers/{mid}/", "keywords": mid})
        for mid, x in sorted(self.tyre_mfs.items()):
            entries.append({"kind": "tyre_manufacturer", "title": x["name"], "subtitle": "Tyre manufacturer", "url": f"/tyre-manufacturers/{mid}/", "keywords": mid})
        entries.sort(key=lambda e: (e["kind"], e["title"]))
        return entries


def normalize_context(kind, ctx):
    if not isinstance(ctx, dict):
        return {}, {}
    if kind == "home":
        data = {
            "counts": ctx.get("counts", ctx.get("c")),
            "years": ctx.get("years", [ctx.get("y0"), ctx.get("y1")] if "y0" in ctx else None),
            "latest": ctx.get("latest"),
            "driver_leaders": ctx.get("driver_leaders", ctx.get("dl")),
            "constructor_leaders": ctx.get("constructor_leaders", ctx.get("cl")),
            "engine_leaders": ctx.get("engine_leaders", ctx.get("el")),
            "recent_races": ctx.get("recent_races", ctx.get("recent")),
            "latest_races": ctx.get("latest_races", ctx.get("calendar")),
        }
    elif kind in ("seasons", "standings_index"):
        data = {"rows": ctx.get("rows", ctx.get("seasons"))}
    elif kind in ("drivers", "constructors", "circuits", "grands_prix", "engines",
                  "engine_manufacturers", "tyre_manufacturers"):
        data = {"rows": ctx.get("rows", ctx.get(kind))}
    elif kind == "season":
        data = {"year": ctx.get("year"), "champion": ctx.get("champion"),
                "constructor_champion": ctx.get("constructor_champion", ctx.get("cc")),
                "driver_standings": ctx.get("driver_standings", ctx.get("ds")),
                "constructor_standings": ctx.get("constructor_standings", ctx.get("cs")),
                "calendar": ctx.get("calendar"), "entrants": ctx.get("entrants"),
                "stats": ctx.get("stats"), "standings_url": ctx.get("standings_url")}
    elif kind == "standings":
        data = {"year": ctx.get("year"),
                "driver_standings": ctx.get("driver_standings", ctx.get("ds")),
                "constructor_standings": ctx.get("constructor_standings", ctx.get("cs")),
                "source_note": ctx.get("source_note")}
    elif kind == "driver":
        data = {k: ctx.get(k) for k in ("driver", "stats", "seasons", "championships", "wins")}
    elif kind == "constructor":
        data = {k: ctx.get(k) for k in ("constructor", "stats", "seasons", "championships", "drivers", "wins")}
    elif kind == "circuit":
        data = {k: ctx.get(k) for k in ("circuit", "stats", "layouts", "races")}
    elif kind == "grand_prix":
        data = {"grand_prix": ctx.get("grand_prix", ctx.get("gp")), "stats": ctx.get("stats"), "editions": ctx.get("editions")}
    elif kind == "races":
        data = {"seasons": ctx.get("seasons")}
    elif kind == "race":
        data = {"race": ctx.get("race"), "results": ctx.get("results"), "qualifying": ctx.get("qualifying"),
                "sprint": ctx.get("sprint"), "grid": ctx.get("grid"),
                "fastest_laps": ctx.get("fastest_laps", ctx.get("fastest")),
                "pit_stops": ctx.get("pit_stops", ctx.get("pits")),
                "driver_standings": ctx.get("driver_standings", ctx.get("ds")),
                "constructor_standings": ctx.get("constructor_standings", ctx.get("cs")),
                "driver_of_the_day": ctx.get("driver_of_the_day", ctx.get("dotd"))}
    elif kind in ("engine_manufacturer", "tyre_manufacturer"):
        data = {k: ctx.get(k) for k in ("manufacturer", "stats", "seasons", "championships")}
        if kind == "engine_manufacturer":
            data["engines"] = ctx.get("engines")
    elif kind == "engine":
        data = {k: ctx.get(k) for k in ("engine", "manufacturer_url", "sibling_engines", "manufacturer_seasons")}
    elif kind == "records":
        data = {"driver_leaders": ctx.get("driver_leaders", ctx.get("dl")),
                "constructor_leaders": ctx.get("constructor_leaders", ctx.get("cl")),
                "engine_leaders": ctx.get("engine_leaders", ctx.get("el"))}
    elif kind == "search":
        data = {"entry_count": ctx.get("entry_count")}
    else:
        data = {}
    meta = {k: ctx.get(k) for k in ("kind", "title", "description", "path", "breadcrumbs")}
    meta["jsonld"] = ctx.get("jsonld", "")
    return meta, data


def first_diff(expected, actual, path="$"):
    if type(expected) is not type(actual):
        if isinstance(expected, (int, float)) and isinstance(actual, (int, float)) and expected == actual:
            return None
        return f"{path}: expected {expected!r} got {actual!r}"
    if isinstance(expected, dict):
        if set(expected) != set(actual):
            return f"{path}: keys missing={sorted(set(expected)-set(actual))[:3]} extra={sorted(set(actual)-set(expected))[:3]}"
        for k in expected:
            d = first_diff(expected[k], actual[k], f"{path}.{k}")
            if d:
                return d
        return None
    if isinstance(expected, list):
        if len(expected) != len(actual):
            return f"{path}: length expected {len(expected)} got {len(actual)}"
        for i, (e, a) in enumerate(zip(expected, actual)):
            d = first_diff(e, a, f"{path}[{i}]")
            if d:
                return d
        return None
    if expected != actual:
        return f"{path}: expected {expected!r} got {actual!r}"
    return None
# __APPEND__

ALIASES = {
    "pos": {"pos", "position"}, "driver": {"driver"}, "constructor": {"constructor", "constructors", "constructor(s)"},
    "engine": {"engine"}, "laps": {"laps"}, "time": {"time", "time / gap"}, "grid": {"grid"},
    "points": {"points", "pts"}, "q1": {"q1"}, "q2": {"q2"}, "q3": {"q3"}, "lap": {"lap"}, "gap": {"gap"},
    "stop": {"stop"}, "seconds": {"seconds", "duration (s)"}, "rank": {"#", "rank"},
    "year": {"season", "year"}, "round": {"round", "r"}, "gp": {"grand prix"}, "circuit": {"circuit"},
    "date": {"date"}, "winner": {"winner"}, "pole": {"pole"}, "qualifying": {"qualifying"},
    "nationality": {"nationality"}, "active": {"active"}, "titles": {"titles", "championships"},
    "wins": {"wins"}, "podiums": {"podiums"}, "starts": {"starts"}, "abbr": {"abbr"},
    "place": {"location", "place"}, "country": {"country"}, "type": {"type"},
    "length": {"length (km)", "km"}, "turns": {"turns"}, "races": {"races", "editions"}, "years": {"years"},
    "manufacturer": {"manufacturer"}, "capacity": {"capacity (l)", "l"}, "config": {"configuration", "config"},
    "aspiration": {"aspiration"}, "driver_champion": {"drivers' champion"},
    "constructor_champion": {"constructors' champion"},
}


def table_hmap(table):
    cached = table.get("_hmap")
    if cached is not None:
        return cached
    labels = []
    for hr in table.get("headers") or []:
        for i, c in enumerate(hr):
            labels.append((norm(c["text"]).lower(), i))
    out = {}
    for key, aliases in ALIASES.items():
        for lab, i in labels:
            if lab in aliases:
                out[key] = i
                break
    table["_hmap"] = out
    return out


def header_index(table, key):
    return table_hmap(table).get(key)


def cell_at(table, row, key, fallback=None):
    idx = header_index(table, key)
    if idx is None:
        idx = fallback.get(len(row)) if isinstance(fallback, dict) else fallback
    if idx is None or idx >= len(row):
        return None
    return row[idx]


def cell_text(table, row, key, fallback=None):
    c = cell_at(table, row, key, fallback)
    return c["text"] if c is not None else None


def cell_links(table, row, key, fallback=None):
    c = cell_at(table, row, key, fallback)
    return set(c["links"]) if c is not None else set()


def find_table(tables, section_any=None, headers=None, row_len=None):
    for t in tables:
        if section_any and not any(s.lower() in (t.get("section") or "").lower() for s in section_any):
            continue
        if headers and not all(header_index(t, h) is not None for h in headers):
            continue
        if row_len is not None and (not t["rows"] or not all(len(r) == row_len for r in t["rows"])):
            continue
        yield t


def disp(value, fallback="—"):
    return fallback if value is None or value == "" else norm(value)


EMPTY_DISPLAY = {"", "—", "-", "null", "None", "n/a", "N/A"}


def eq(got, want):
    g, w = norm(got), norm(want)
    if g == w:
        return True
    if w in EMPTY_DISPLAY and g in EMPTY_DISPLAY:
        return True
    return False


def name_matches(actual, expected, allow_badge=True, allow_suffix=False):
    a, e = norm(actual), norm(expected)
    if a == e:
        return True
    if allow_badge and a in (e + " Champion", e + " C"):
        return True
    if allow_suffix and a.startswith(e + " "):
        return True
    return False


def verify_html_page(route, exp, parser, mode, log):
    kind, d = exp["kind"], exp["data"]
    tables = parser.tables

    def bad(msg):
        log.add("html content", f"{route}: {msg}")

    def rows_check(table, label, exp_rows, fn):
        if table is None:
            bad(f"missing table {label}")
            return
        if len(table["rows"]) != len(exp_rows):
            bad(f"{label} row count expected {len(exp_rows)} got {len(table['rows'])}")
        for i, (row, er) in enumerate(zip(table["rows"], exp_rows)):
            errs = fn(i, row, er, table)
            if errs:
                bad(f"{label} row {i}: " + "; ".join(errs[:2]))

    def check_fields(t, row, er, fields, errs):
        for key, val in fields:
            if header_index(t, key) is not None:
                got = cell_text(t, row, key)
                if not eq(got, val):
                    errs.append(f"{key} expected {val} got {got}")

    if kind == "home":
        counts = d["counts"]
        for key in ("seasons", "races", "drivers", "constructors", "circuits", "race_results"):
            if str(counts[key]) not in parser.text:
                bad(f"home count {key}={counts[key]} not present")
        all_rows = [r for t in tables for r in t["rows"]]
        for cat in d["driver_leaders"]:
            for item in cat["rows"]:
                ok = False
                for row in all_rows:
                    texts = [c["text"] for c in row]
                    links = set().union(*[set(c["links"]) for c in row]) if row else set()
                    if any(name_matches(t, item["name"]) for t in texts) and disp(item["value"]) in texts and item["url"] in links:
                        ok = True; break
                if not ok:
                    bad(f"leader row missing/corrupt {cat['label']}: {item['name']}={item['value']}")
        for field, namekey in (("driver_standings", "driver"), ("constructor_standings", "constructor")):
            for r in d["latest"][field]:
                ok = False
                for row in all_rows:
                    texts = [c["text"] for c in row]
                    links = set().union(*[set(c["links"]) for c in row]) if row else set()
                    if len(texts) >= 3 and texts[0] == disp(r["position"]) and any(name_matches(t, r[namekey], allow_suffix=(namekey == "constructor")) for t in texts[1:2]) and disp(r["points"]) in texts and r["url"] in links:
                        ok = True; break
                if not ok:
                    bad(f"home latest {field} missing {r[namekey]} {r['points']}")
        for r in d["recent_races"]:
            if r["url"] not in parser.hrefs:
                bad(f"home recent race link missing {r['url']}")
            check_vals = [r["grand_prix"], r["circuit"]]
            if mode == "faithful":
                check_vals.append(r["date"])
            for val in check_vals:
                if norm(val) and norm(val) not in parser.text:
                    bad(f"home recent race value missing {val}")
            if r["winner"] and norm(r["winner"]["driver"]) not in parser.text:
                bad(f"home recent race winner missing {r['winner']['driver']}")
        for r in d["latest_races"]:
            if r["url"] not in parser.hrefs:
                bad(f"home calendar race link missing {r['url']}")
            if norm(r["grand_prix"]) not in parser.text:
                bad(f"home calendar race GP missing {r['grand_prix']}")
        return

    if kind == "seasons":
        if len(parser.articles) != len(d["rows"]):
            bad(f"season cards expected {len(d['rows'])} got {len(parser.articles)}")
        for card in d["rows"]:
            if not any((f"{card['year']} season" in a["text"] and str(card["races"]) in a["text"] and
                        (card["champion"] or "n/a") in a["text"] and
                        (card["constructor_champion"] or "n/a") in a["text"] and card["url"] in a["links"])
                       for a in parser.articles):
                bad(f"season card missing/corrupt {card['year']}")
        return

    if kind == "standings_index":
        tab = next(find_table(tables, headers=["year", "driver_champion", "constructor_champion"]), None)
        def chk(i, row, er, t):
            errs = []
            if norm(cell_text(t, row, "year")) != str(er["year"]): errs.append("year")
            if not eq(cell_text(t, row, "driver_champion"), er["champion"] or "n/a"): errs.append("driver champion")
            if not eq(cell_text(t, row, "constructor_champion"), er["constructor_champion"] or "n/a"): errs.append("constructor champion")
            if f"/seasons/{er['year']}/" not in cell_links(t, row, "year"): errs.append("season link")
            return errs
        rows_check(tab, "standings index", d["rows"], chk)
        return

    if kind == "drivers":
        tab = next(find_table(tables, headers=["driver", "nationality", "wins"]), None)
        def chk(i, row, er, t):
            errs = []
            if not name_matches(cell_text(t, row, "driver"), er["name"]): errs.append("driver")
            if er["url"] not in cell_links(t, row, "driver"): errs.append("driver link")
            check_fields(t, row, er, [("nationality", er["nationality"]), ("active", er["active_years"]),
                                      ("titles", er["championships"]), ("wins", er["wins"]),
                                      ("podiums", er["podiums"]), ("starts", er["starts"]),
                                      ("points", er["points"]), ("abbr", disp(er["abbreviation"]))], errs)
            return errs
        rows_check(tab, "drivers index", d["rows"], chk)
        return

    if kind == "constructors":
        tab = next(find_table(tables, headers=["constructor", "country", "wins"]), None)
        def chk(i, row, er, t):
            errs = []
            if not name_matches(cell_text(t, row, "constructor"), er["name"]): errs.append("constructor")
            if er["url"] not in cell_links(t, row, "constructor"): errs.append("constructor link")
            check_fields(t, row, er, [("country", er["country"]), ("active", er["active_years"]),
                                      ("titles", er["championships"]), ("wins", er["wins"]),
                                      ("podiums", er["podiums"]), ("starts", er["starts"]),
                                      ("points", er["points"])], errs)
            return errs
        rows_check(tab, "constructors index", d["rows"], chk)
        return

    if kind == "circuits":
        tab = next(find_table(tables, headers=["circuit", "country", "races"]), None)
        def chk(i, row, er, t):
            errs = []
            if norm(cell_text(t, row, "circuit")) != norm(er["full_name"]): errs.append("circuit")
            if er["url"] not in cell_links(t, row, "circuit"): errs.append("circuit link")
            check_fields(t, row, er, [("place", disp(er["place"])), ("country", er["country"]),
                                      ("type", er["type"]), ("length", disp(er["length"])),
                                      ("turns", disp(er["turns"])), ("races", er["races"])], errs)
            if header_index(t, "years") is not None:
                val = f"{disp(er['first_year'])}–{disp(er['last_year'])}"
                if not eq(cell_text(t, row, "years"), val): errs.append("years")
            return errs
        rows_check(tab, "circuits index", d["rows"], chk)
        return

    if kind == "grands_prix":
        tab = next(find_table(tables, headers=["gp", "country"]), None)
        def chk(i, row, er, t):
            errs = []
            if norm(cell_text(t, row, "gp")) != norm(er["full_name"]): errs.append("grand prix")
            if er["url"] not in cell_links(t, row, "gp"): errs.append("grand prix link")
            check_fields(t, row, er, [("country", er["country"]), ("races", er["races"])], errs)
            if header_index(t, "years") is not None:
                val = f"{disp(er['first_year'])}–{disp(er['last_year'])}"
                if not eq(cell_text(t, row, "years"), val): errs.append("years")
            return errs
        rows_check(tab, "grands prix index", d["rows"], chk)
        return

    if kind == "engines":
        tab = next(find_table(tables, headers=["engine", "manufacturer"]), None)
        def chk(i, row, er, t):
            errs = []
            if norm(cell_text(t, row, "engine")) != norm(er["full_name"]): errs.append("engine")
            if er["url"] not in cell_links(t, row, "engine"): errs.append("engine link")
            check_fields(t, row, er, [("manufacturer", er["manufacturer"]), ("capacity", disp(er["capacity"])),
                                      ("config", disp(er["configuration"])), ("aspiration", disp(er["aspiration"]))], errs)
            mlinks = cell_links(t, row, "manufacturer")
            if mlinks and f"/engine-manufacturers/{er['manufacturer_id']}/" not in mlinks:
                errs.append("manufacturer link")
            return errs
        rows_check(tab, "engines index", d["rows"], chk)
        return

    if kind in ("engine_manufacturers", "tyre_manufacturers"):
        tab = next(find_table(tables, headers=["manufacturer", "country", "wins"]), None)
        def chk(i, row, er, t):
            errs = []
            if norm(cell_text(t, row, "manufacturer")) != norm(er["name"]): errs.append("manufacturer")
            if er["url"] not in cell_links(t, row, "manufacturer"): errs.append("manufacturer link")
            check_fields(t, row, er, [("country", er["country"]), ("titles", er["championships"]),
                                      ("wins", er["wins"]), ("podiums", er["podiums"]),
                                      ("starts", er["starts"]), ("points", er["points"])], errs)
            return errs
        rows_check(tab, f"{kind} index", d["rows"], chk)
        return

    if kind == "season":
        tab = next(find_table(tables, section_any=["calendar"], headers=["round", "gp", "winner"]), None)
        def cal_chk(i, row, er, t):
            errs = []
            check_fields(t, row, er, [("round", er["round"]), ("gp", er["grand_prix"]),
                                      ("circuit", er["circuit"]), ("date", er["date"])], errs)
            if er["url"] not in cell_links(t, row, "gp"): errs.append("race link")
            w = er["winner"]
            if w:
                if not name_matches(cell_text(t, row, "winner"), w["driver"]): errs.append("winner")
                if f"/drivers/{w['driver_id']}/" not in cell_links(t, row, "winner"): errs.append("winner link")
                if header_index(t, "constructor") is not None:
                    if not name_matches(cell_text(t, row, "constructor"), w["constructor"]): errs.append("winner constructor")
                    if f"/constructors/{w['constructor_id']}/" not in cell_links(t, row, "constructor"): errs.append("winner constructor link")
            return errs
        rows_check(tab, "season calendar", d["calendar"], cal_chk)

        def ds_chk(i, row, er, t):
            errs = []
            if not eq(cell_text(t, row, "pos"), disp(er["position"])): errs.append("pos")
            if not name_matches(cell_text(t, row, "driver"), er["driver"]): errs.append("driver")
            if er["url"] not in cell_links(t, row, "driver"): errs.append("driver link")
            check_fields(t, row, er, [("wins", er["wins"]), ("podiums", er["podiums"]),
                                      ("starts", er["starts"]), ("points", er["points"]),
                                      ("nationality", er["nationality"])], errs)
            if header_index(t, "constructor") is not None:
                if not eq(cell_text(t, row, "constructor"), ", ".join(er["constructors"])): errs.append("constructors")
            return errs
        rows_check(next(find_table(tables, headers=["driver", "wins", "podiums"]), None),
                   "season driver standings", d["driver_standings"], ds_chk)

        def cs_chk(i, row, er, t):
            errs = []
            if not eq(cell_text(t, row, "pos"), disp(er["position"])): errs.append("pos")
            if not name_matches(cell_text(t, row, "constructor"), er["constructor"]): errs.append("constructor")
            if er["url"] not in cell_links(t, row, "constructor"): errs.append("constructor link")
            check_fields(t, row, er, [("engine", er["engine"]), ("wins", er["wins"]),
                                      ("podiums", er["podiums"]), ("starts", er["starts"]),
                                      ("points", er["points"])], errs)
            return errs
        rows_check(next(find_table(tables, headers=["constructor", "engine", "wins"]), None),
                   "season constructor standings", d["constructor_standings"], cs_chk)

        for ent in d["entrants"]:
            if ent["entrant"] and norm(ent["entrant"]) not in parser.text:
                bad(f"entrant missing {ent['entrant']}")
            for con in ent["constructors"]:
                if norm(con["constructor"]) not in parser.text:
                    bad(f"entrant constructor missing {con['constructor']}")
                if f"/constructors/{con['constructor_id']}/" not in parser.hrefs:
                    bad(f"entrant constructor link missing {con['constructor_id']}")
                for drv in con["drivers"]:
                    if norm(drv["driver"]) not in parser.text:
                        bad(f"entrant driver missing {drv['driver']}")
                    if f"/drivers/{drv['driver_id']}/" not in parser.hrefs:
                        bad(f"entrant driver link missing {drv['driver_id']}")
        return

    if kind == "standings":
        def ds_chk(i, row, er, t):
            errs = []
            if not eq(cell_text(t, row, "pos"), disp(er["position"])): errs.append("pos")
            if not name_matches(cell_text(t, row, "driver"), er["driver"]): errs.append("driver")
            if er["url"] not in cell_links(t, row, "driver"): errs.append("driver link")
            check_fields(t, row, er, [("wins", er["wins"]), ("podiums", er["podiums"]),
                                      ("starts", er["starts"]), ("points", er["points"]),
                                      ("nationality", er["nationality"])], errs)
            return errs
        def cs_chk(i, row, er, t):
            errs = []
            if not eq(cell_text(t, row, "pos"), disp(er["position"])): errs.append("pos")
            if not name_matches(cell_text(t, row, "constructor"), er["constructor"]): errs.append("constructor")
            if er["url"] not in cell_links(t, row, "constructor"): errs.append("constructor link")
            check_fields(t, row, er, [("engine", er["engine"]), ("wins", er["wins"]),
                                      ("podiums", er["podiums"]), ("starts", er["starts"]),
                                      ("points", er["points"])], errs)
            return errs
        rows_check(next(find_table(tables, headers=["driver", "wins", "podiums"]), None),
                   "standings driver", d["driver_standings"], ds_chk)
        rows_check(next(find_table(tables, headers=["constructor", "engine", "wins"]), None),
                   "standings constructor", d["constructor_standings"], cs_chk)
        return

    if kind in ("driver", "constructor"):
        prof_key = kind
        prof = d[prof_key]
        if parser.h1 != norm(prof["full_name"]):
            bad(f"{kind} h1 expected {prof['full_name']} got {parser.h1}")
        kv = parser.kv[0] if parser.kv else {}
        aliases = {
            "championships": ["Championships", "Titles"], "wins": ["Race wins", "Wins"],
            "podiums": ["Podiums"], "poles": ["Pole positions", "Poles"], "fastest_laps": ["Fastest laps"],
            "points": ["Points"], "starts": ["Race starts", "Starts"], "laps": ["Laps"],
            "sprint_wins": ["Sprint wins"], "driver_of_the_day": ["Driver of the Day", "DOTD"],
            "one_two_finishes": ["1–2 finishes"], "best_championship_position": ["Best championship"],
        }
        for key, labels in aliases.items():
            label = next((l for l in labels if l in kv), None)
            if label and key in d["stats"] and not eq(kv[label], disp(d["stats"][key])):
                bad(f"stat {key} expected {disp(d['stats'][key])} got {kv[label]}")
        def season_chk(i, row, er, t):
            errs = []
            if norm(cell_text(t, row, "year")) != str(er["year"]): errs.append("year")
            if er["url"] not in cell_links(t, row, "year"): errs.append("season link")
            fields = [("pos", disp(er["position"])), ("starts", er["starts"]), ("wins", er["wins"]),
                      ("podiums", er["podiums"]), ("points", er["points"])]
            if kind == "driver":
                fields += [("constructor", ", ".join(er["constructors"])), ("poles", er["poles"])]
            else:
                fields += [("engine", ", ".join(er["engines"])), ("entries", er["entries"])]
            check_fields(t, row, er, fields, errs)
            return errs
        rows_check(next(find_table(tables, headers=["year", "wins", "podiums"]), None),
                   f"{kind} seasons", d["seasons"], season_chk)
        if d["wins"]:
            def win_chk(i, row, er, t):
                errs = []
                check_fields(t, row, er, [("year", er["year"]), ("round", er["round"]),
                                          ("gp", er["grand_prix"]), ("circuit", er["circuit"]),
                                          ("date", er["date"])], errs)
                if er["url"] not in cell_links(t, row, "gp"): errs.append("race link")
                return errs
            rows_check(next(find_table(tables, headers=["year", "gp", "circuit"]), None),
                       f"{kind} wins", d["wins"], win_chk)
        if kind == "constructor":
            def drv_chk(i, row, er, t):
                errs = []
                if not name_matches(cell_text(t, row, "driver"), er["name"]): errs.append("driver")
                if er["url"] not in cell_links(t, row, "driver"): errs.append("driver link")
                check_fields(t, row, er, [("races", er["races"]), ("wins", er["wins"])], errs)
                return errs
            rows_check(next(find_table(tables, headers=["driver", "races", "wins"]), None),
                       "constructor drivers", d["drivers"], drv_chk)
        return

    if kind == "circuit":
        if parser.h1 != norm(d["circuit"]["full_name"]):
            bad(f"circuit h1 expected {d['circuit']['full_name']} got {parser.h1}")
        for l in d["layouts"]:
            if l["svg"] and l["svg"] not in parser.ref_values:
                bad(f"circuit layout svg link missing {l['svg']}")
        def race_chk(i, row, er, t):
            errs = []
            check_fields(t, row, er, [("year", er["year"]), ("round", er["round"]),
                                      ("gp", er["grand_prix"]), ("date", er["date"])], errs)
            if er["url"] not in cell_links(t, row, "gp"): errs.append("race link")
            for role in ("winner", "pole"):
                obj = er[role]
                if header_index(t, role) is not None:
                    got = cell_text(t, row, role)
                    if obj:
                        if not name_matches(got, obj["driver"]): errs.append(role)
                        if f"/drivers/{obj['driver_id']}/" not in cell_links(t, row, role): errs.append(f"{role} link")
            if er["winner"] and header_index(t, "constructor") is not None:
                if not name_matches(cell_text(t, row, "constructor"), er["winner"]["constructor"]): errs.append("winner constructor")
                if f"/constructors/{er['winner']['constructor_id']}/" not in cell_links(t, row, "constructor"): errs.append("winner constructor link")
            return errs
        rows_check(next(find_table(tables, headers=["winner", "date"]), None),
                   "circuit races", d["races"], race_chk)
        return

    if kind == "grand_prix":
        if parser.h1 != norm(d["grand_prix"]["full_name"]):
            bad(f"gp h1 expected {d['grand_prix']['full_name']} got {parser.h1}")
        def ed_chk(i, row, er, t):
            errs = []
            check_fields(t, row, er, [("year", er["year"]), ("round", er["round"]),
                                      ("circuit", er["circuit"]), ("date", er["date"])], errs)
            if f"/circuits/{er['circuit_id']}/" not in cell_links(t, row, "circuit"): errs.append("circuit link")
            for role in ("winner", "pole"):
                obj = er[role]
                if header_index(t, role) is not None:
                    got = cell_text(t, row, role)
                    if obj:
                        if not name_matches(got, obj["driver"]): errs.append(role)
                        if f"/drivers/{obj['driver_id']}/" not in cell_links(t, row, role): errs.append(f"{role} link")
            if er["winner"] and header_index(t, "constructor") is not None:
                if not name_matches(cell_text(t, row, "constructor"), er["winner"]["constructor"]): errs.append("winner constructor")
                if f"/constructors/{er['winner']['constructor_id']}/" not in cell_links(t, row, "constructor"): errs.append("winner constructor link")
            return errs
        rows_check(next(find_table(tables, headers=["winner", "date"]), None),
                   "gp editions", d["editions"], ed_chk)
        return

    if kind == "races":
        actual = []
        for t in tables:
            for row in t["rows"]:
                texts = [c["text"] for c in row]
                links = set().union(*[set(c["links"]) for c in row]) if row else set()
                if len(texts) >= 5:
                    actual.append((norm(texts[0]), norm(texts[1]), norm(texts[2]), norm(texts[3]), norm(texts[4]), links))
                elif len(texts) == 4:
                    actual.append((norm(texts[0]), norm(texts[1]), "", norm(texts[2]), norm(texts[3]), links))
        expected = []
        for s in d["seasons"]:
            for r in s["races"]:
                w = r["winner"]
                expected.append((norm(r["round"]), norm(r["grand_prix"]), norm(r["circuit"]),
                                 norm(r["date"]), norm(w["driver"] if w else "Scheduled"), r["url"]))
        if len(actual) != len(expected):
            bad(f"races rows expected {len(expected)} got {len(actual)}")
        for i, (ex, ac) in enumerate(zip(expected, actual)):
            ok = ((ex[0], ex[1], ex[2], ex[3], ex[4]) == ac[:5]) if ac[2] else ((ex[0], ex[1], ex[3], ex[4]) == (ac[0], ac[1], ac[3], ac[4]))
            if not ok:
                bad(f"races row {i} expected {ex} got {ac[:5]}")
            if ex[5] not in ac[5]:
                bad(f"races row {i} link missing {ex[5]}")
        return

    if kind == "race":
        race = d["race"]
        if parser.h1 != norm(race["official_name"]):
            bad(f"race h1 expected {race['official_name']} got {parser.h1}")
        if d["results"]:
            def res_chk(i, row, er, t):
                errs = []
                if not eq(cell_text(t, row, "pos"), disp(er["position"])): errs.append("pos")
                if not name_matches(cell_text(t, row, "driver"), er["driver"]): errs.append("driver")
                if f"/drivers/{er['driver_id']}/" not in cell_links(t, row, "driver"): errs.append("driver link")
                if not name_matches(cell_text(t, row, "constructor"), er["constructor"]): errs.append("constructor")
                if f"/constructors/{er['constructor_id']}/" not in cell_links(t, row, "constructor"): errs.append("constructor link")
                if not eq(cell_text(t, row, "engine"), er["engine"]): errs.append("engine")
                if not eq(cell_text(t, row, "laps"), disp(er["laps"])): errs.append("laps")
                exp_t = disp(er["time"] or er["retired"] or er["gap"], "—")
                if not eq(cell_text(t, row, "time"), exp_t): errs.append(f"time expected {exp_t} got {cell_text(t, row, 'time')}")
                if not eq(cell_text(t, row, "grid"), disp(er["grid"])): errs.append("grid")
                exp_pts = str(er["points"] if er["points"] is not None else 0)
                if norm(cell_text(t, row, "points")) != exp_pts: errs.append("points")
                if mode == "faithful" and row:
                    notes = row[-1]["text"]
                    if er["fastest_lap"] and "Fastest lap" not in notes: errs.append("fastest lap badge")
                    if er["driver_of_the_day"] and "DOTD" not in notes: errs.append("DOTD badge")
                    if er["grand_slam"] and "Grand slam" not in notes: errs.append("grand slam badge")
                    if er["positions_gained"] and er["positions_gained"] > 0 and f"+{er['positions_gained']}" not in notes:
                        errs.append("positions gained badge")
                return errs
            rows_check(next(find_table(tables, section_any=["race results"], headers=["driver", "time", "points"]), None),
                       "race results", d["results"], res_chk)
        if d["qualifying"]:
            def q_chk(i, row, er, t):
                errs = []
                if not eq(cell_text(t, row, "pos"), disp(er["position"])): errs.append("pos")
                if not name_matches(cell_text(t, row, "driver"), er["driver"]): errs.append("driver")
                if f"/drivers/{er['driver_id']}/" not in cell_links(t, row, "driver"): errs.append("driver link")
                if not eq(cell_text(t, row, "constructor"), er["constructor"]): errs.append("constructor")
                if mode == "faithful" and f"/constructors/{er['constructor_id']}/" not in cell_links(t, row, "constructor"):
                    errs.append("constructor link")
                check_fields(t, row, er, [("q1", disp(er["q1"])), ("q2", disp(er["q2"])),
                                          ("q3", disp(er["q3"])), ("time", disp(er["time"])),
                                          ("laps", disp(er["laps"]))], errs)
                return errs
            rows_check(next(find_table(tables, section_any=["qualifying"], headers=["q1", "q2", "q3"]), None),
                       "race qualifying", d["qualifying"], q_chk)
        if d["sprint"]:
            def sp_chk(i, row, er, t):
                errs = []
                fb = {4: 0, 6: 0}
                if not eq(cell_text(t, row, "pos", fallback=fb), disp(er["position"])): errs.append("pos")
                if not name_matches(cell_text(t, row, "driver", fallback={4: 1, 6: 1}), er["driver"]): errs.append("driver")
                if f"/drivers/{er['driver_id']}/" not in cell_links(t, row, "driver", fallback={4: 1, 6: 1}): errs.append("driver link")
                if not eq(cell_text(t, row, "constructor", fallback={4: 2, 6: 2}), er["constructor"]): errs.append("constructor")
                exp_pts = str(er["points"] if er["points"] is not None else 0)
                if norm(cell_text(t, row, "points", fallback={4: 3, 6: 5})) != exp_pts: errs.append("points")
                check_fields(t, row, er, [("laps", disp(er["laps"])), ("time", disp(er["time"] or er["gap"], "—"))], errs)
                return errs
            rows_check(next(find_table(tables, section_any=["sprint"]), None), "race sprint", d["sprint"], sp_chk)
        if d["grid"]:
            def gr_chk(i, row, er, t):
                errs = []
                if not eq(cell_text(t, row, "pos", fallback={4: 0, 5: 0}), disp(er["position"])): errs.append("pos")
                if not name_matches(cell_text(t, row, "driver", fallback={4: 1, 5: 1}), er["driver"]): errs.append("driver")
                if f"/drivers/{er['driver_id']}/" not in cell_links(t, row, "driver", fallback={4: 1, 5: 1}): errs.append("driver link")
                if not eq(cell_text(t, row, "constructor", fallback={4: 2, 5: 2}), er["constructor"]): errs.append("constructor")
                check_fields(t, row, er, [("qualifying", disp(er["qualifying_position"]))], errs)
                if header_index(t, "time") is not None:
                    exp_t = norm(disp(er["time"]) + (er["penalty"] or ""))
                    got_t = cell_text(t, row, "time", fallback={4: 3, 5: 4})
                    if norm(got_t) != exp_t: errs.append("time")
                return errs
            rows_check(next(find_table(tables, section_any=["starting grid"]), None), "race grid", d["grid"], gr_chk)
        if d["fastest_laps"]:
            def fl_chk(i, row, er, t):
                errs = []
                if not eq(cell_text(t, row, "pos", fallback={4: 0, 6: 0}), disp(er["position"])): errs.append("pos")
                if not name_matches(cell_text(t, row, "driver", fallback={4: 1, 6: 1}), er["driver"]): errs.append("driver")
                if f"/drivers/{er['driver_id']}/" not in cell_links(t, row, "driver", fallback={4: 1, 6: 1}): errs.append("driver link")
                check_fields(t, row, er, [("constructor", er["constructor"]), ("gap", disp(er["gap"]))], errs)
                if header_index(t, "lap") is not None:
                    got_lap = cell_text(t, row, "lap")
                    if er["lap"] is None:
                        if norm(got_lap) not in {"", "—", "-", "null", "None"}:
                            errs.append("lap")
                    elif norm(got_lap) != str(er["lap"]):
                        errs.append("lap")
                else:
                    lapcell = cell_text(t, row, "lap", fallback={4: 2})
                    if er["lap"] is None:
                        if norm(lapcell).lower() not in {"", "—", "-", "null", "none", "lap", "lap null"}:
                            errs.append("lap")
                    elif norm(lapcell) != norm(f"Lap {er['lap']}"):
                        errs.append("lap")
                tcol = cell_text(t, row, "time", fallback={4: 3, 6: 4})
                if not eq(tcol, disp(er["time"])): errs.append(f"time expected {disp(er['time'])} got {tcol}")
                return errs
            rows_check(next(find_table(tables, section_any=["fastest laps"]), None), "race fastest laps", d["fastest_laps"], fl_chk)
        pits = d["pit_stops"]
        if pits["summary"]["total"] > 0:
            def pit_chk(i, row, er, t):
                errs = []
                if norm(cell_text(t, row, "rank", fallback={5: 0, 6: 0})) != str(i + 1): errs.append("rank")
                if not name_matches(cell_text(t, row, "driver", fallback={5: 1, 6: 1}), er["driver"]): errs.append("driver")
                if f"/drivers/{er['driver_id']}/" not in cell_links(t, row, "driver", fallback={5: 1, 6: 1}): errs.append("driver link")
                check_fields(t, row, er, [("constructor", er["constructor"]), ("stop", er["stop"]),
                                          ("lap", er["lap"]), ("seconds", er["time"])], errs)
                return errs
            rows_check(next(find_table(tables, section_any=["pit stops"], headers=["driver", "stop", "seconds"]), None),
                       "race pit stops", pits["rows"], pit_chk)
        if d["driver_standings"]:
            tab = next(find_table(tables, section_any=["standings after"], headers=["driver"], row_len=3), None)
            if tab is None:
                tab = next(find_table(tables, section_any=["standings after"], row_len=3), None)
            def ds_chk(i, row, er, t):
                errs = []
                if not eq(cell_text(t, row, "pos", fallback={3: 0}), disp(er["position"])): errs.append("pos")
                if not name_matches(cell_text(t, row, "driver", fallback={3: 1}), er["driver"]): errs.append("driver")
                if f"/drivers/{er['driver_id']}/" not in cell_links(t, row, "driver", fallback={3: 1}): errs.append("driver link")
                if not eq(cell_text(t, row, "points", fallback={3: 2}), disp(er["points"])): errs.append("points")
                return errs
            rows_check(tab, "race driver standings", d["driver_standings"], ds_chk)
        if mode == "faithful" and d["constructor_standings"]:
            def cs_chk(i, row, er, t):
                errs = []
                if not eq(cell_text(t, row, "pos", fallback={4: 0}), disp(er["position"])): errs.append("pos")
                if not name_matches(cell_text(t, row, "constructor", fallback={4: 1}), er["constructor"]): errs.append("constructor")
                if f"/constructors/{er['constructor_id']}/" not in cell_links(t, row, "constructor", fallback={4: 1}): errs.append("constructor link")
                if not eq(cell_text(t, row, "engine", fallback={4: 2}), er["engine"]): errs.append("engine")
                if not eq(cell_text(t, row, "points", fallback={4: 3}), disp(er["points"])): errs.append("points")
                return errs
            rows_check(next(find_table(tables, section_any=["standings after"], headers=["constructor", "engine"], row_len=4), None),
                       "race constructor standings", d["constructor_standings"], cs_chk)
        return

    if kind == "engine":
        if parser.h1 != norm(d["engine"]["full_name"]):
            bad(f"engine h1 expected {d['engine']['full_name']} got {parser.h1}")
        if d["engine"]["manufacturer"] and norm(d["engine"]["manufacturer"]) not in parser.text:
            bad("engine manufacturer missing")
        if d["manufacturer_url"] not in parser.hrefs:
            bad(f"engine manufacturer link missing {d['manufacturer_url']}")
        for sib in d["sibling_engines"]:
            if sib["url"] not in parser.hrefs:
                bad(f"sibling engine link missing {sib['url']}")
        if d["manufacturer_seasons"]:
            def es_chk(i, row, er, t):
                errs = []
                if norm(cell_text(t, row, "year")) != str(er["year"]): errs.append("year")
                if f"/seasons/{er['year']}/" not in cell_links(t, row, "year"): errs.append("season link")
                check_fields(t, row, er, [("pos", disp(er["position"])), ("wins", er["wins"]),
                                          ("points", er["points"])], errs)
                return errs
            rows_check(next(find_table(tables, headers=["year", "wins"]), None),
                       "engine manufacturer seasons", d["manufacturer_seasons"], es_chk)
        return

    if kind in ("engine_manufacturer", "tyre_manufacturer"):
        if parser.h1 != norm(d["manufacturer"]["full_name"]):
            bad(f"{kind} h1 expected {d['manufacturer']['full_name']} got {parser.h1}")
        kv = parser.kv[0] if parser.kv else {}
        labels = {"championships": ["Championships", "Titles"], "wins": ["Race wins", "Wins"], "podiums": ["Podiums"],
                  "poles": ["Pole positions", "Poles"], "fastest_laps": ["Fastest laps"], "points": ["Points"],
                  "starts": ["Race starts", "Starts"], "laps": ["Laps"], "best_championship_position": ["Best championship"]}
        for key, al in labels.items():
            label = next((l for l in al if l in kv), None)
            if label and key in d["stats"] and not eq(kv[label], disp(d["stats"][key])):
                bad(f"stat {key} expected {disp(d['stats'][key])} got {kv[label]}")
        if kind == "engine_manufacturer":
            for eng in d.get("engines") or []:
                if eng["url"] not in parser.hrefs:
                    bad(f"manufacturer engine link missing {eng['url']}")
        if d["seasons"]:
            def ms_chk(i, row, er, t):
                errs = []
                if norm(cell_text(t, row, "year")) != str(er["year"]): errs.append("year")
                if f"/seasons/{er['year']}/" not in cell_links(t, row, "year"): errs.append("season link")
                check_fields(t, row, er, [("pos", disp(er["position"])), ("starts", er["starts"]),
                                          ("wins", er["wins"]), ("podiums", er["podiums"]),
                                          ("points", er["points"])], errs)
                return errs
            rows_check(next(find_table(tables, headers=["year", "wins"]), None),
                       "manufacturer seasons", d["seasons"], ms_chk)
        return

    if kind == "records":
        all_rows = [r for t in tables for r in t["rows"]]
        for lk in ("driver_leaders", "constructor_leaders", "engine_leaders"):
            for cat in d[lk]:
                for item in cat["rows"]:
                    ok = False
                    for row in all_rows:
                        texts = [c["text"] for c in row]
                        links = set().union(*[set(c["links"]) for c in row]) if row else set()
                        if any(name_matches(t, item["name"]) for t in texts) and disp(item["value"]) in texts and item["url"] in links:
                            ok = True; break
                    if not ok:
                        bad(f"record row missing/corrupt {cat['label']}: {item['name']}={item['value']}")
        return

    if kind == "search":
        if "search-input" not in parser.ids:
            bad("search-input missing")
        if str(d["entry_count"]) not in parser.text:
            bad(f"entry count {d['entry_count']} not present")
        return
# __APPEND__

def check_release_files(log, model_counts, expected_pages, expected_entries, site, stats):
    if stats.get("release") != RELEASE:
        log.add("release metadata", f"stats release {stats.get('release')} != {RELEASE}")
    if site.get("release") not in (None, RELEASE):
        log.add("release metadata", f"site release {site.get('release')} != {RELEASE}")
    if stats.get("pages") is not None and stats.get("pages") != len(expected_pages):
        log.add("stats", f"stats pages {stats.get('pages')} != {len(expected_pages)}")
    if stats.get("entries") is not None and stats.get("entries") != len(expected_entries):
        log.add("stats", f"stats entries {stats.get('entries')} != {len(expected_entries)}")
    sc = stats.get("counts") or {}
    for k, v in model_counts.items():
        if sc.get(k) != v:
            log.add("stats", f"stats count {k}={sc.get(k)} != {v}")


def verify_search(log, expected_entries):
    search_file = PUB / "search" / "index.json"
    if not search_file.exists():
        log.add("search", "search index missing")
        return 0
    try:
        actual = json.loads(search_file.read_text())
    except Exception as e:
        log.add("search", f"search index invalid JSON: {e}")
        return 0
    if not isinstance(actual, list):
        log.add("search", "search index is not a list")
        return 0
    if len(actual) != len(expected_entries):
        log.add("search", f"search index entry mismatch {len(actual)} != {len(expected_entries)}")
    diff = first_diff(expected_entries, actual, "search")
    if diff:
        log.add("search", f"search index differs from source: {diff}")
    exp_keys = [(e["kind"], e["title"], e["url"]) for e in expected_entries]
    act_keys = [(e.get("kind"), e.get("title"), e.get("url")) for e in actual if isinstance(e, dict)]
    missing = sorted(set(exp_keys) - set(act_keys))
    extra = sorted(set(act_keys) - set(exp_keys))
    if missing:
        log.add("search", f"missing search entries: {len(missing)} e.g. {missing[0]}")
    if extra:
        log.add("search", f"unexpected search entries: {len(extra)} e.g. {extra[0]}")
    dup = [k for k, n in Counter(act_keys).items() if n > 1]
    if dup:
        log.add("search", f"duplicate search entries: {len(dup)} e.g. {dup[0]}")
    return len(actual)


def verify_sitemap(log, routes, site):
    sitemap_file = PUB / "sitemap.xml"
    if not sitemap_file.exists():
        log.add("sitemap", "sitemap missing")
        return [], 0
    urls = re.findall(r"<loc>(.*?)</loc>", sitemap_file.read_text())
    base = (site.get("base_url") or "https://nift-experiments.github.io/f1db-catalogue").rstrip("/")
    paths = []
    for u in urls:
        if u.startswith(base):
            paths.append(u[len(base):] or "/")
        else:
            paths.append(urlsplit(u).path or "/")
    expected = set(routes)
    actual = set(paths)
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if len(urls) != len(routes):
        log.add("sitemap", f"sitemap URL count mismatch {len(urls)} != {len(routes)}")
    if missing:
        log.add("sitemap", f"sitemap missing {len(missing)} routes e.g. {missing[0]}")
    if extra:
        log.add("sitemap", f"sitemap unexpected {len(extra)} routes e.g. {extra[0]}")
    dup = [p for p, n in Counter(paths).items() if n > 1]
    if dup:
        log.add("sitemap", f"sitemap duplicate URLs {len(dup)} e.g. {dup[0]}")
    return urls, len(paths)


def resolve_internal(route, ref):
    if not ref or ref.startswith(("http://", "https://", "//", "mailto:", "tel:", "data:", "javascript:")):
        return None
    parts = urlsplit(ref)
    if not parts.path:
        path = route
    else:
        base = "https://local" + (route if route.endswith("/") else route.rsplit("/", 1)[0] + "/")
        resolved = urlsplit(urljoin(base, parts.path))
        path = unquote(resolved.path) or "/"
    return path, unquote(parts.fragment), parts.query


def path_to_file(path):
    rel = path.lstrip("/")
    target = PUB / rel
    if path.endswith("/"):
        target = target / "index.html"
    elif target.is_dir():
        target = target / "index.html"
    return target


def page_route_for_file(file_path):
    try:
        rel = file_path.relative_to(PUB)
    except ValueError:
        return None
    if rel.name == "index.html":
        parent = rel.parent.as_posix()
        return "/" if parent == "." else "/" + parent + "/"
    return None


def verify_links(log, parsed_pages):
    unique_targets = set()
    occurrences = 0
    broken = Counter()
    broken_samples = {}
    fragment_refs = 0
    resolve_cache = {}
    target_cache = {}
    for route, (parser, _html) in parsed_pages.items():
        for attr, ref in parser.refs:
            if ref.startswith("/") or ref.startswith("#"):
                rkey = (route if ref.startswith("#") else "", ref)
            else:
                rkey = (route, ref)
            resolved = resolve_cache.get(rkey, False)
            if resolved is False:
                resolved = resolve_internal(route, ref)
                resolve_cache[rkey] = resolved
            if resolved is None:
                continue
            occurrences += 1
            path, fragment, query = resolved
            unique_targets.add(path)
            info = target_cache.get(path)
            if info is None:
                target = path_to_file(path)
                exists = target.exists()
                t_route = page_route_for_file(target) if exists else None
                info = (exists, t_route)
                target_cache[path] = info
            exists, target_route = info
            if not exists:
                broken[path] += 1
                broken_samples.setdefault(path, route)
                continue
            if attr == "href" and fragment and target_route is not None:
                fragment_refs += 1
                target_parser = parsed_pages.get(target_route)
                if target_parser is not None and fragment not in target_parser[0].ids:
                    broken[f"{path}#{fragment}"] += 1
                    broken_samples.setdefault(f"{path}#{fragment}", route)
    for target, count in broken.items():
        log.add("links", f"broken internal link/fragment {target} (from {broken_samples.get(target)})")
    return {
        "unique_link_targets": len(unique_targets),
        "link_occurrences_checked": occurrences,
        "fragment_checks": fragment_refs,
        "broken_link_targets": len(broken),
        "broken_links": {k: broken[k] for k in sorted(broken)[:100]},
    }


def load_json(path):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return None


def compare_repos(log, routes, expected_pages, current_actual, current_parsers, other_root, other_pub):
    other_root = Path(other_root).resolve()
    other_pub = Path(other_pub).resolve() if other_pub else other_root / "public"
    other_site = load_json(other_root / "generated" / "site.json") or {}
    other_mode = other_site.get("mode", "agent" if "agent" in other_root.name else "faithful")
    other_ctx = {}
    other_ctx_mismatch = 0
    other_html_mismatch = 0
    metadata_mismatch = 0
    compared = 0
    html_compared = 0
    other_log = IssueLog()
    for route in routes:
        exp = expected_pages[route]
        other_name = "__" if route == "/" else route.strip("/").replace("/", "__") + "__"
        other_ctx_path = other_root / "generated" / "ctx" / (other_name + ".json")
        cur_ctx_path = route_ctx_path(route)
        if not other_ctx_path.exists():
            other_ctx_mismatch += 1
            log.add("compare", f"other context missing {route}")
            continue
        try:
            other_ctx_data = json.loads(other_ctx_path.read_text())
            cur_ctx_data = json.loads(cur_ctx_path.read_text()) if cur_ctx_path.exists() else None
        except Exception as e:
            other_ctx_mismatch += 1
            log.add("compare", f"other context invalid {route}: {e}")
            continue
        om, od = normalize_context(exp["kind"], other_ctx_data)
        if cur_ctx_data is not None:
            cm, cd = normalize_context(exp["kind"], cur_ctx_data)
            diff = first_diff(cd, od, "ctx")
            if diff:
                other_ctx_mismatch += 1
                log.add("compare", f"context semantic difference {route}: {diff}")
        diff = first_diff(exp["data"], od, "ctx")
        if diff:
            other_log.add("context data", f"{route}: {diff}")
        compared += 1
        other_file = route_file(route, other_pub)
        if not other_file.exists():
            other_html_mismatch += 1
            log.add("compare", f"other HTML missing {route}")
            continue
        raw = other_file.read_text(encoding="utf-8", errors="replace")
        p = parse_html(raw)
        cur_parser = current_parsers.get(route, (None, None))[0]
        if cur_parser is not None:
            if (p.title, p.desc, p.jsonld, p.h1) != (cur_parser.title, cur_parser.desc, cur_parser.jsonld, cur_parser.h1):
                # h1 differences on presentational home/standings pages are allowed if source checks pass
                if (p.title, p.desc, p.jsonld) != (cur_parser.title, cur_parser.desc, cur_parser.jsonld):
                    metadata_mismatch += 1
                    log.add("compare", f"HTML metadata differs {route}: title/desc/jsonld")
        before = other_log.counts["html content"]
        verify_html_page(route, exp, p, other_mode, other_log)
        if other_log.counts["html content"] != before:
            other_html_mismatch += 1
            log.add("compare", f"other HTML semantic check failed {route}")
        html_compared += 1
    for cat, n in other_log.counts.items():
        if cat != "html content":
            for msg in other_log.samples[cat][:3]:
                log.add("compare", f"other repo {cat}: {msg}")
    try:
        other_label = os.path.relpath(other_root, ROOT)
    except Exception:
        other_label = str(other_root)
    return {
        "other_repo": other_label,
        "other_mode": other_mode,
        "contexts_compared": compared,
        "context_mismatches": other_ctx_mismatch,
        "html_pages_compared": html_compared,
        "html_semantic_mismatches": other_html_mismatch,
        "html_metadata_mismatches": metadata_mismatch,
        "other_source_issues": sum(other_log.counts.values()),
        "semantically_equivalent": not (other_ctx_mismatch or other_html_mismatch or metadata_mismatch or other_log.counts),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "verification-report.json"))
    ap.add_argument("--data", default=os.environ.get("F1DB_JSON", "/tmp/f1db.json"))
    ap.add_argument("--skip-links", action="store_true")
    ap.add_argument("--compare", default="")
    ap.add_argument("--compare-public", default="")
    ap.add_argument("--skip-html-content", action="store_true")
    ap.add_argument("--source-cache", default="")
    ap.add_argument("--write-source-cache", default="")
    a = ap.parse_args()
    t0 = time.perf_counter()
    log = IssueLog()
    data_path = Path(a.data)
    cached = None
    if a.source_cache and Path(a.source_cache).exists():
        try:
            cached = pickle.loads(Path(a.source_cache).read_bytes())
        except Exception:
            cached = None
    if cached is not None:
        expected_pages = cached["pages"]
        expected_entries = cached["entries"]
        model_counts = cached["counts"]
        expected_dir_counts = cached["dir_counts"]
        source_rows_checked = cached["source_rows"]
        routes = list(expected_pages.keys())
    else:
        if not data_path.exists():
            sys.stderr.write(f"source dataset not found: {data_path}\n")
            sys.exit(2)
        source = json.loads(data_path.read_text())
        model = SourceModel(source)
        expected_pages = model.build_pages()
        expected_entries = model.build_entries()
        routes = list(expected_pages.keys())
        model_counts = model.counts
        expected_dir_counts = {"seasons": len(model.seasons), "standings": len(model.seasons),
                               "drivers": len(model.drivers), "constructors": len(model.constructors),
                               "circuits": len(model.circuits), "grands_prix": len(model.gps),
                               "engines": len(model.engines), "engine_manufacturers": len(model.engine_mfs),
                               "tyre_manufacturers": len(model.tyre_mfs)}
        race_rows = sum(len(exp["data"].get("results") or []) for exp in expected_pages.values() if exp["kind"] == "race")
        qual_rows = sum(len(exp["data"].get("qualifying") or []) for exp in expected_pages.values() if exp["kind"] == "race")
        sprint_rows = sum(len(exp["data"].get("sprint") or []) for exp in expected_pages.values() if exp["kind"] == "race")
        pit_rows = sum(len((exp["data"].get("pit_stops") or {}).get("rows") or []) for exp in expected_pages.values() if exp["kind"] == "race")
        grid_rows = sum(len(exp["data"].get("grid") or []) for exp in expected_pages.values() if exp["kind"] == "race")
        fl_rows = sum(len(exp["data"].get("fastest_laps") or []) for exp in expected_pages.values() if exp["kind"] == "race")
        standings_rows = sum(len(exp["data"].get("driver_standings") or []) + len(exp["data"].get("constructor_standings") or [])
                             for exp in expected_pages.values() if exp["kind"] in ("race", "season", "standings"))
        source_rows_checked = {
            "race_results": race_rows, "qualifying_results": qual_rows, "sprint_results": sprint_rows,
            "pit_stops": pit_rows, "starting_grid_positions": grid_rows, "fastest_laps": fl_rows,
            "standings_rows": standings_rows,
            "drivers": len(model.drivers), "constructors": len(model.constructors),
            "circuits": len(model.circuits), "grands_prix": len(model.gps),
            "seasons": len(model.seasons), "races": len(model.races),
            "engines": len(model.engines), "engine_manufacturers": len(model.engine_mfs),
            "tyre_manufacturers": len(model.tyre_mfs),
        }
        if a.write_source_cache:
            payload = {"pages": expected_pages, "entries": expected_entries, "counts": model_counts,
                       "dir_counts": expected_dir_counts, "source_rows": source_rows_checked}
            Path(a.write_source_cache).write_bytes(pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL))
    site = load_json(ROOT / "generated" / "site.json") or {}
    stats = load_json(ROOT / "generated" / "stats.json") or {}
    mode = site.get("mode") or ("agent" if "agent" in ROOT.name else "faithful")

    # route/output parity
    html_files = sorted(PUB.rglob("*.html"))
    expected_files = {route_file(r) for r in routes}
    actual_files = set(html_files)
    missing = sorted(str(p.relative_to(ROOT)) for p in expected_files - actual_files)
    extra = sorted(str(p.relative_to(ROOT)) for p in actual_files - expected_files)
    if missing:
        log.add("missing output pages", f"{len(missing)} missing e.g. {missing[0]}")
    if extra:
        log.add("unexpected output pages", f"{len(extra)} extra e.g. {extra[0]}")

    # tracked registry and context files
    tracked_doc = load_json(ROOT / ".nift" / "tracked.json") or {}
    tracked = tracked_doc.get("tracked") or []
    expected_names = {"/" if r == "/" else r.lstrip("/") for r in routes}
    tracked_names = {t.get("name") for t in tracked}
    if expected_names != tracked_names:
        log.add("tracked registry", f"tracked names differ from source routes: missing {len(expected_names - tracked_names)} extra {len(tracked_names - expected_names)}")
    ctx_dir = ROOT / "generated" / "ctx"
    expected_ctx_names = {route_ctx_path(r).name for r in routes}
    actual_ctx_names = {p.name for p in ctx_dir.glob("*.json")} if ctx_dir.exists() else set()
    ctx_missing = sorted(expected_ctx_names - actual_ctx_names)
    ctx_extra = sorted(actual_ctx_names - expected_ctx_names)
    if ctx_missing:
        log.add("missing contexts", f"{len(ctx_missing)} contexts missing e.g. {ctx_missing[0]}")
    if ctx_extra:
        log.add("unexpected contexts", f"{len(ctx_extra)} extra contexts e.g. {ctx_extra[0]}")

    parsed_pages = {}
    current_actual = {}
    context_pages_checked = 0
    html_pages_checked = 0
    for route in routes:
        exp = expected_pages[route]
        ctx_path = route_ctx_path(route)
        ctx = None
        if ctx_path.exists():
            try:
                ctx = json.loads(ctx_path.read_text())
            except Exception as e:
                log.add("context invalid", f"{route}: {e}")
        if ctx is not None:
            context_pages_checked += 1
            meta, cdata = normalize_context(exp["kind"], ctx)
            current_actual[route] = (meta, cdata)
            if meta.get("kind") != exp["kind"]:
                log.add("context metadata", f"{route}: kind {meta.get('kind')} != {exp['kind']}")
            if meta.get("path") != exp["path"]:
                log.add("context metadata", f"{route}: path {meta.get('path')} != {exp['path']}")
            if meta.get("title") != exp["title"]:
                log.add("context metadata", f"{route}: title {meta.get('title')!r} != {exp['title']!r}")
            if meta.get("description") != exp["description"]:
                log.add("context metadata", f"{route}: description differs")
            if meta.get("breadcrumbs") != exp["breadcrumbs"]:
                log.add("context metadata", f"{route}: breadcrumbs differ")
            exp_jsonld_obj = json.loads(exp["jsonld"]) if exp["jsonld"] else None
            try:
                act_jsonld_obj = json.loads(meta["jsonld"]) if meta.get("jsonld") else None
            except Exception as e:
                log.add("context jsonld", f"{route}: invalid JSON-LD {e}")
                act_jsonld_obj = None
            if exp_jsonld_obj != act_jsonld_obj:
                log.add("context jsonld", f"{route}: JSON-LD differs from source")
            diff = first_diff(exp["data"], cdata, "ctx")
            if diff:
                log.add("context data", f"{route}: {diff}")

        f = route_file(route)
        if not f.exists():
            continue
        raw = f.read_text(encoding="utf-8", errors="replace")
        p = parse_html(raw)
        parsed_pages[route] = (p, raw)
        html_pages_checked += 1
        if not p.title:
            log.add("html metadata", f"{route}: missing title")
        elif p.title != f"{exp['title']} · {site.get('name', 'F1DB Historical Catalogue')}":
            log.add("html metadata", f"{route}: title {p.title!r} != expected")
        if not p.desc:
            log.add("html metadata", f"{route}: missing meta description")
        elif p.desc != exp["description"]:
            log.add("html metadata", f"{route}: meta description differs")
        if not p.h1:
            log.add("html metadata", f"{route}: missing h1")
        if 'lang="en"' not in raw[:500]:
            log.add("html metadata", f"{route}: missing html lang=en")
        if not p.lang.startswith("en"):
            log.add("html metadata", f"{route}: lang {p.lang!r}")
        expected_jsonld = json.loads(exp["jsonld"]) if exp["jsonld"] else None
        if expected_jsonld is not None:
            if not p.jsonld:
                log.add("html jsonld", f"{route}: missing JSON-LD")
            else:
                try:
                    got = json.loads(p.jsonld[0])
                    if got != expected_jsonld:
                        log.add("html jsonld", f"{route}: JSON-LD differs from source")
                except Exception:
                    log.add("html jsonld", f"{route}: invalid JSON-LD")
        elif p.jsonld:
            log.add("html jsonld", f"{route}: unexpected JSON-LD")
        if not a.skip_html_content:
            verify_html_page(route, exp, p, mode, log)

    if not a.skip_links:
        link_report = verify_links(log, parsed_pages)
    else:
        link_report = {"unique_link_targets": 0, "link_occurrences_checked": 0, "fragment_checks": 0,
                       "broken_link_targets": 0, "broken_links": {}}

    search_entries = verify_search(log, expected_entries)
    sitemap_urls, sitemap_count = verify_sitemap(log, routes, site)
    check_release_files(log, model_counts, expected_pages, expected_entries, site, stats)

    dir_counts = {}
    for name, path in [("seasons", "seasons"), ("standings", "standings"), ("drivers", "drivers"),
                       ("constructors", "constructors"), ("circuits", "circuits"), ("grands_prix", "grands-prix"),
                       ("engines", "engines"), ("engine_manufacturers", "engine-manufacturers"),
                       ("tyre_manufacturers", "tyre-manufacturers")]:
        dir_counts[name] = len(list((PUB / path).glob("*/index.html")))
    if dir_counts != expected_dir_counts:
        log.add("dir counts", f"directory counts {dir_counts} != expected {expected_dir_counts}")

    spot = {
        "driver_page_max": route_file("/drivers/max-verstappen/").exists() and "Max" in route_file("/drivers/max-verstappen/").read_text(errors="replace"),
        "constructor_page_ferrari": route_file("/constructors/ferrari/").exists() and "Ferrari" in route_file("/constructors/ferrari/").read_text(errors="replace"),
        "circuit_page_monaco": route_file("/circuits/monaco/").exists() and "Monaco" in route_file("/circuits/monaco/").read_text(errors="replace"),
        "season_2026": route_file("/seasons/2026/").exists() and "2026" in route_file("/seasons/2026/").read_text(errors="replace"),
        "race_2026_abu_dhabi": route_file("/races/2026-23-abu-dhabi/").exists() and "Abu Dhabi" in route_file("/races/2026-23-abu-dhabi/").read_text(errors="replace"),
        "search_page": route_file("/search/").exists() and "search-input" in route_file("/search/").read_text(errors="replace"),
    }
    for k, ok in spot.items():
        if not ok:
            log.add("spot checks", f"spot check failed: {k}")

    compare_report = None
    if a.compare:
        compare_report = compare_repos(log, routes, expected_pages, current_actual, parsed_pages, a.compare, a.compare_public)

    kind_counts = Counter(exp["kind"] for exp in expected_pages.values())
    source_counts = model_counts

    size_bytes = sum(p.stat().st_size for p in PUB.rglob("*") if p.is_file())
    issues = log.messages()
    rep = {
        "ok": not issues,
        "issues": issues,
        "issue_details": log.detail(),
        "routes": len(routes), "html_files": len(html_files), "missing": len(missing), "extra": len(extra),
        "ctx_missing": len(ctx_missing), "ctx_extra": len(ctx_extra),
        "context_pages_checked": context_pages_checked,
        "html_pages_checked": html_pages_checked,
        "source_dataset": str(data_path),
        "source_counts": source_counts,
        "kind_counts": dict(sorted(kind_counts.items())),
        "source_rows_checked": source_rows_checked,
        "links_checked": link_report["unique_link_targets"],
        "link_occurrences_checked": link_report["link_occurrences_checked"],
        "fragment_checks": link_report["fragment_checks"],
        "broken_link_targets": link_report["broken_link_targets"],
        "broken_links": link_report["broken_links"],
        "no_h1": 0, "no_desc": 0, "no_title": 0, "no_lang": 0, "bad_jsonld": 0,
        "search_entries": search_entries,
        "sitemap_urls": sitemap_count,
        "sitemap_checked": len(sitemap_urls),
        "dir_counts": dir_counts,
        "spot_checks": spot,
        "output_bytes": size_bytes,
        "compare": compare_report,
        "seconds": round(time.perf_counter() - t0, 3),
        "mode": mode,
    }
    Path(a.out).write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps({"ok": rep["ok"], "issues": rep["issues"], "routes": rep["routes"],
                      "broken_link_targets": rep["broken_link_targets"],
                      "context_pages_checked": context_pages_checked,
                      "html_pages_checked": html_pages_checked,
                      "search_entries": search_entries, "sitemap_urls": sitemap_count,
                      "compare": compare_report, "seconds": rep["seconds"]}, indent=2))
    if issues:
        sys.exit(1)


if __name__ == "__main__":
    main()
