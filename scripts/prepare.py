#!/usr/bin/env python3
"""Prepare F1DB catalogue contexts from an authentic F1DB release JSON file.

This is a separate, measured preparation stage. It does not render HTML; Nift
renders every page from the generated per-page contexts and shared templates.
"""
from __future__ import annotations
import argparse, json, os, shutil
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "v2026.23.0"
TEMPLATES = {
    "home": "templates/home.html", "seasons": "templates/seasons.html", "season": "templates/season.html",
    "standings": "templates/standings.html", "standings_index": "templates/standings_index.html",
    "drivers": "templates/drivers.html", "driver": "templates/driver.html",
    "constructors": "templates/constructors.html", "constructor": "templates/constructor.html",
    "circuits": "templates/circuits.html", "circuit": "templates/circuit.html",
    "grands_prix": "templates/grands_prix.html", "grand_prix": "templates/grand_prix.html",
    "races": "templates/races.html", "race": "templates/race.html",
    "engines": "templates/engines.html", "engine": "templates/engine.html",
    "engine_manufacturers": "templates/engine_manufacturers.html", "engine_manufacturer": "templates/engine_manufacturer.html",
    "tyre_manufacturers": "templates/tyre_manufacturers.html", "tyre_manufacturer": "templates/tyre_manufacturer.html",
    "records": "templates/records.html", "search": "templates/search.html",
}


def esc_jsonld(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def ctx_file(name):
    return name.replace("/", "__") + ".json"


def write_if_changed(path, data):
    data = data.encode("utf-8") if isinstance(data, str) else data
    if path.exists():
        try:
            if path.read_bytes() == data:
                return False
        except OSError:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp{os.getpid()}")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return True


def build(data, release, mode):
    drivers = {x["id"]: x for x in data["drivers"]}
    constructors = {x["id"]: x for x in data["constructors"]}
    circuits = {x["id"]: x for x in data["circuits"]}
    gps = {x["id"]: x for x in data["grandsPrix"]}
    engines = {x["id"]: x for x in data["engines"]}
    engine_mfs = {x["id"]: x for x in data["engineManufacturers"]}
    tyre_mfs = {x["id"]: x for x in data["tyreManufacturers"]}
    countries = {x["id"]: x for x in data["countries"]}
    seasons = sorted(data["seasons"], key=lambda x: x["year"])
    races = sorted(data["races"], key=lambda r: (r["year"], r["round"]))
    races_by_year = defaultdict(list)
    for r in races:
        races_by_year[r["year"]].append(r)

    dname = lambda i: drivers.get(i, {}).get("name", i)
    cname = lambda i: constructors.get(i, {}).get("name", i)
    circuit_name = lambda i: circuits.get(i, {}).get("fullName") or circuits.get(i, {}).get("name") or i
    gp_name = lambda i: gps.get(i, {}).get("name", i)
    emname = lambda i: engine_mfs.get(i, {}).get("name", i)
    tmname = lambda i: tyre_mfs.get(i, {}).get("name", i)
    country_name = lambda i: countries.get(i, {}).get("name", "") if i else ""

    driver_year_constructors = defaultdict(lambda: defaultdict(set))
    constructor_year_engines = defaultdict(lambda: defaultdict(set))
    driver_year_stats = defaultdict(dict)
    constructor_year_stats = defaultdict(dict)
    em_year_stats = defaultdict(dict)
    tm_year_stats = defaultdict(dict)
    for s in seasons:
        y = s["year"]
        for row in s.get("drivers") or []:
            driver_year_stats[row["driverId"]][y] = row
        for row in s.get("constructors") or []:
            constructor_year_stats[row["constructorId"]][y] = row
        for row in s.get("engineManufacturers") or []:
            em_year_stats[row["engineManufacturerId"]][y] = row
        for row in s.get("tyreManufacturers") or []:
            tm_year_stats[row["tyreManufacturerId"]][y] = row
        for ent in s.get("entrants") or []:
            for con in ent.get("constructors") or []:
                cid = con.get("constructorId")
                if con.get("engineManufacturerId"):
                    constructor_year_engines[cid][y].add(con["engineManufacturerId"])
                for d in con.get("drivers") or []:
                    driver_year_constructors[d["driverId"]][y].add(cid)
    for r in races:
        y = r["year"]
        for row in r.get("raceResults") or []:
            did = row.get("driverId")
            if did and not driver_year_constructors[did].get(y):
                driver_year_constructors[did][y].add(row.get("constructorId"))

    def race_summary(r):
        year, rnd = r["year"], r["round"]
        slug = f"{year}-{rnd:02d}-{r['grandPrixId']}"
        winner = pole = None
        rr = r.get("raceResults") or []
        if rr:
            w = next((x for x in rr if x.get("positionNumber") == 1), None)
            if w:
                winner = {"driver": dname(w["driverId"]), "driver_id": w["driverId"], "constructor": cname(w["constructorId"]), "constructor_id": w["constructorId"]}
        q = r.get("qualifyingResults") or []
        if q:
            p = next((x for x in q if x.get("positionNumber") == 1), None)
            if p:
                pole = {"driver": dname(p["driverId"]), "driver_id": p["driverId"]}
        return {
            "year": year, "round": rnd, "slug": slug, "name": r.get("officialName") or gp_name(r["grandPrixId"]),
            "grand_prix": gp_name(r["grandPrixId"]), "grand_prix_id": r["grandPrixId"],
            "circuit": circuit_name(r["circuitId"]), "circuit_id": r["circuitId"],
            "country": country_name(circuits.get(r["circuitId"], {}).get("countryId")),
            "date": r.get("date"), "winner": winner, "pole": pole,
            "has_results": bool(rr), "url": f"/races/{slug}/",
        }

    race_summaries = {r["id"]: race_summary(r) for r in races}
    driver_wins = defaultdict(list); constructor_wins = defaultdict(list)
    circuit_races = defaultdict(list); gp_editions = defaultdict(list)
    for r in races:
        rs = race_summaries[r["id"]]
        circuit_races[r["circuitId"]].append(rs)
        gp_editions[r["grandPrixId"]].append(rs)
        for row in r.get("raceResults") or []:
            if row.get("positionNumber") == 1:
                driver_wins[row["driverId"]].append(rs)
                constructor_wins[row["constructorId"]].append(rs)

    def season_champion(s):
        d = next((x for x in s.get("driverStandings") or [] if x.get("positionNumber") == 1), None)
        c = next((x for x in s.get("constructorStandings") or [] if x.get("positionNumber") == 1), None)
        return (dname(d["driverId"]) if d else None, cname(c["constructorId"]) if c else None)

    def driver_seasons(did):
        out = []
        for y in sorted(driver_year_stats.get(did, {})):
            st = driver_year_stats[did][y]
            teams = sorted(cname(c) for c in driver_year_constructors.get(did, {}).get(y, set()) if c)
            out.append({"year": y, "position": st.get("positionText") or st.get("positionNumber"),
                        "points": st.get("totalPoints", 0), "wins": st.get("totalRaceWins", 0),
                        "podiums": st.get("totalPodiums", 0), "starts": st.get("totalRaceStarts", 0),
                        "entries": st.get("totalRaceEntries", 0), "poles": st.get("totalPolePositions", 0),
                        "fastest_laps": st.get("totalFastestLaps", 0), "constructors": teams,
                        "url": f"/seasons/{y}/", "standings_url": f"/standings/{y}/"})
        return out

    def constructor_seasons(cid):
        out = []
        for y in sorted(constructor_year_stats.get(cid, {})):
            st = constructor_year_stats[cid][y]
            engs = sorted(emname(e) for e in constructor_year_engines.get(cid, {}).get(y, set()) if e)
            out.append({"year": y, "position": st.get("positionText") or st.get("positionNumber"),
                        "points": st.get("totalPoints", 0), "wins": st.get("totalRaceWins", 0),
                        "podiums": st.get("totalPodiums", 0), "starts": st.get("totalRaceStarts", 0),
                        "entries": st.get("totalRaceEntries", 0), "poles": st.get("totalPolePositions", 0),
                        "fastest_laps": st.get("totalFastestLaps", 0), "engines": engs,
                        "url": f"/seasons/{y}/"})
        return out

    templates = {k: "templates/page.html" for k in TEMPLATES} if mode == "agent" else TEMPLATES

    def page(kind, name, title, description, extra, template=None):
        p = {"kind": kind, "title": title, "description": description,
             "path": "/" if name == "/" else "/" + name, "template": template or templates[kind],
             "breadcrumbs": [], "jsonld": ""}
        p.update(extra)
        return (name, p)

    def crumbs(*items):
        return [{"label": label, "url": url} for label, url in items]

    pages = []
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
    latest = seasons[-1]
    latest_champ, latest_cc = season_champion(latest)

    def leaderboard(items, field, url_f, n=10):
        rows = [x for x in items if (x.get(field) or 0) > 0]
        rows.sort(key=lambda x: (-x.get(field, 0), x.get("id") or x.get("name") or ""))
        return [{"name": x.get("name"), "id": x.get("id"), "value": x.get(field), "url": url_f(x)} for x in rows[:n]]

    dl = [
        {"key": "wins", "label": "Race wins", "rows": leaderboard(data["drivers"], "totalRaceWins", lambda x: f"/drivers/{x['id']}/")},
        {"key": "championships", "label": "World championships", "rows": leaderboard(data["drivers"], "totalChampionshipWins", lambda x: f"/drivers/{x['id']}/")},
        {"key": "podiums", "label": "Podiums", "rows": leaderboard(data["drivers"], "totalPodiums", lambda x: f"/drivers/{x['id']}/")},
        {"key": "poles", "label": "Pole positions", "rows": leaderboard(data["drivers"], "totalPolePositions", lambda x: f"/drivers/{x['id']}/")},
        {"key": "fastest_laps", "label": "Fastest laps", "rows": leaderboard(data["drivers"], "totalFastestLaps", lambda x: f"/drivers/{x['id']}/")},
        {"key": "starts", "label": "Race starts", "rows": leaderboard(data["drivers"], "totalRaceStarts", lambda x: f"/drivers/{x['id']}/")},
        {"key": "points", "label": "Career points", "rows": leaderboard(data["drivers"], "totalPoints", lambda x: f"/drivers/{x['id']}/")},
    ]
    cl = [
        {"key": "wins", "label": "Constructor wins", "rows": leaderboard(data["constructors"], "totalRaceWins", lambda x: f"/constructors/{x['id']}/")},
        {"key": "championships", "label": "Constructor championships", "rows": leaderboard(data["constructors"], "totalChampionshipWins", lambda x: f"/constructors/{x['id']}/")},
        {"key": "podiums", "label": "Constructor podiums", "rows": leaderboard(data["constructors"], "totalPodiums", lambda x: f"/constructors/{x['id']}/")},
        {"key": "poles", "label": "Constructor pole positions", "rows": leaderboard(data["constructors"], "totalPolePositions", lambda x: f"/constructors/{x['id']}/")},
        {"key": "starts", "label": "Constructor starts", "rows": leaderboard(data["constructors"], "totalRaceStarts", lambda x: f"/constructors/{x['id']}/")},
    ]
    eml = [
        {"key": "wins", "label": "Engine manufacturer wins", "rows": leaderboard(data["engineManufacturers"], "totalRaceWins", lambda x: f"/engine-manufacturers/{x['id']}/")},
        {"key": "championships", "label": "Engine manufacturer championships", "rows": leaderboard(data["engineManufacturers"], "totalChampionshipWins", lambda x: f"/engine-manufacturers/{x['id']}/")},
        {"key": "starts", "label": "Engine manufacturer starts", "rows": leaderboard(data["engineManufacturers"], "totalRaceStarts", lambda x: f"/engine-manufacturers/{x['id']}/")},
    ]
    recent = [race_summaries[r["id"]] for r in races if r.get("raceResults")][-8:][::-1]
    home = {
        "counts": counts, "release": release, "years": [seasons[0]["year"], seasons[-1]["year"]],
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
        "latest_races": [race_summaries[r["id"]] for r in races_by_year[latest["year"]]],
    }
    pages.append(page("home", "/", "F1DB Historical Catalogue",
                       "Comprehensive historical Formula One catalogue built from the authentic F1DB dataset (CC BY 4.0).", home))

    season_cards = []
    for s in seasons[::-1]:
        ch, cch = season_champion(s)
        season_cards.append({"year": s["year"], "champion": ch, "constructor_champion": cch,
                             "races": len(races_by_year[s["year"]]), "url": f"/seasons/{s['year']}/"})
    pages.append(page("seasons", "seasons/", "Seasons", "All Formula One seasons in the F1DB dataset.", {"seasons": season_cards}))
    pages.append(page("standings_index", "standings/", "Championship standings",
        "Final driver and constructor championship standings for every Formula One season in the F1DB dataset.",
        {"seasons": [{"year": s["year"], "champion": season_champion(s)[0], "constructor_champion": season_champion(s)[1],
                      "url": f"/standings/{s['year']}/"} for s in seasons[::-1]]}))

    for s in seasons:
        y = s["year"]; ch, cch = season_champion(s)
        dstats = {x["driverId"]: x for x in s.get("drivers") or []}
        cstats = {x["constructorId"]: x for x in s.get("constructors") or []}
        ds = []
        for x in sorted(s.get("driverStandings") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99):
            did = x["driverId"]; st = dstats.get(did, {})
            teams = sorted(cname(c) for c in driver_year_constructors.get(did, {}).get(y, set()) if c)
            ds.append({"position": x.get("positionText") or x.get("positionNumber"), "driver": dname(did), "driver_id": did,
                       "nationality": country_name(drivers.get(did, {}).get("nationalityCountryId")), "constructors": teams,
                       "points": x.get("points"), "wins": st.get("totalRaceWins", 0), "podiums": st.get("totalPodiums", 0),
                       "starts": st.get("totalRaceStarts", 0), "championship_won": x.get("championshipWon"), "url": f"/drivers/{did}/"})
        cs = []
        for x in sorted(s.get("constructorStandings") or [], key=lambda x: x.get("positionDisplayOrder") or x.get("positionNumber") or 99):
            cid = x["constructorId"]; st = cstats.get(cid, {})
            engs = sorted(emname(e) for e in constructor_year_engines.get(cid, {}).get(y, set()) if e)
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
            entrants.append({"entrant": ent.get("id"), "country": country_name(ent.get("countryId")), "constructors": cons})
        calendar = [race_summaries[r["id"]] for r in races_by_year[y]]
        pages.append(page("season", f"seasons/{y}/", f"{y} Formula One season",
            f"{y} Formula One season: calendar, standings, entrants and results.", {
                "year": y, "champion": ch, "constructor_champion": cch, "driver_standings": ds, "constructor_standings": cs,
                "calendar": calendar, "entrants": entrants,
                "stats": {"races": len(calendar), "drivers": len(s.get("drivers") or []),
                          "constructors": len(s.get("constructors") or []),
                          "engine_manufacturers": len(s.get("engineManufacturers") or []),
                          "tyre_manufacturers": len(s.get("tyreManufacturers") or [])},
                "standings_url": f"/standings/{y}/", "breadcrumbs": crumbs(("Seasons", "/seasons/"), (str(y), f"/seasons/{y}/"))}))
        pages.append(page("standings", f"standings/{y}/", f"{y} Championship standings",
            f"Final {y} Formula One driver and constructor championship standings.", {
                "year": y, "driver_standings": ds, "constructor_standings": cs,
                "source_note": "Standings reflect the final classification published in this F1DB release for the season.",
                "breadcrumbs": crumbs(("Standings", "/standings/"), (str(y), f"/standings/{y}/"))}))

    driver_rows = []
    for did in sorted(drivers):
        x = drivers[did]
        years = sorted(driver_year_stats.get(did, {}))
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
        seasons_list = driver_seasons(did)
        championships = [s["year"] for s in seasons_list if str(s["position"]) == "1"]
        wins = [{"year": w["year"], "round": w["round"], "grand_prix": w["grand_prix"], "circuit": w["circuit"],
                 "date": w["date"], "url": w["url"]} for w in sorted(driver_wins.get(did, []), key=lambda w: (w["year"], w["round"]))]
        driver_rows.append({"id": did, "name": x["name"], "abbreviation": x.get("abbreviation"), "nationality": dc["nationality"],
                            "active_years": f"{years[0]}-{years[-1]}" if years else "", "championships": stats["championships"],
                            "wins": stats["wins"], "podiums": stats["podiums"], "starts": stats["starts"],
                            "points": stats["points"], "url": f"/drivers/{did}/"})
        pages.append(page("driver", f"drivers/{did}/", x["name"],
            f"Career profile, statistics, season history and race wins of {x['name']}.", {
                "driver": dc, "stats": stats, "seasons": seasons_list, "championships": championships, "wins": wins,
                "family_relationships": x.get("familyRelationships"),
                "breadcrumbs": crumbs(("Drivers", "/drivers/"), (x["name"], f"/drivers/{did}/")),
                "jsonld": esc_jsonld({"@context": "https://schema.org", "@type": "Person",
                    "name": x.get("fullName") or x["name"], "nationality": dc["nationality"],
                    "birthDate": x.get("dateOfBirth"), "url": f"/drivers/{did}/"})}))
    pages.append(page("drivers", "drivers/", "Drivers", f"All {len(driver_rows)} drivers in the F1DB dataset.", {"drivers": driver_rows}))

    constructor_rows = []
    for cid in sorted(constructors):
        x = constructors[cid]
        years = sorted(constructor_year_stats.get(cid, {}))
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
        sl = constructor_seasons(cid)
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
                 "date": w["date"], "url": w["url"]} for w in sorted(constructor_wins.get(cid, []), key=lambda w: (w["year"], w["round"]))]
        constructor_rows.append({"id": cid, "name": x["name"], "country": prof["country"],
                                 "active_years": f"{years[0]}-{years[-1]}" if years else "",
                                 "championships": stats["championships"], "wins": stats["wins"], "podiums": stats["podiums"],
                                 "starts": stats["starts"], "points": stats["points"], "url": f"/constructors/{cid}/"})
        pages.append(page("constructor", f"constructors/{cid}/", x["name"],
            f"Profile, statistics and season history of the {x['name']} constructor.", {
                "constructor": prof, "stats": stats, "seasons": sl, "championships": championships,
                "drivers": drv, "wins": wins,
                "breadcrumbs": crumbs(("Constructors", "/constructors/"), (x["name"], f"/constructors/{cid}/")),
                "jsonld": esc_jsonld({"@context": "https://schema.org", "@type": "SportsOrganization",
                    "name": x.get("fullName") or x["name"], "url": f"/constructors/{cid}/"})}))
    pages.append(page("constructors", "constructors/", "Constructors", f"All {len(constructor_rows)} constructors in the F1DB dataset.", {"constructors": constructor_rows}))

    circuit_rows = []
    svg_base = ROOT / "public" / "assets" / "circuits"
    for cid in sorted(circuits):
        x = circuits[cid]
        crs = sorted(circuit_races.get(cid, []), key=lambda r: (r["year"], r["round"]))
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
        pages.append(page("circuit", f"circuits/{cid}/", prof["full_name"],
            f"Circuit history, layout, statistics and race list for {prof['full_name']}.", {
                "circuit": prof, "stats": stats, "layouts": layouts,
                "races": [{"year": r["year"], "round": r["round"], "grand_prix": r["grand_prix"],
                           "grand_prix_id": r["grand_prix_id"], "date": r["date"], "winner": r["winner"],
                           "pole": r["pole"], "url": r["url"]} for r in crs],
                "breadcrumbs": crumbs(("Circuits", "/circuits/"), (prof["full_name"], f"/circuits/{cid}/")),
                "jsonld": esc_jsonld({"@context": "https://schema.org", "@type": "StadiumOrArena",
                    "name": prof["full_name"], "address": prof["place"], "url": f"/circuits/{cid}/"})}))
    pages.append(page("circuits", "circuits/", "Circuits", f"All {len(circuit_rows)} circuits in the F1DB dataset.", {"circuits": circuit_rows}))

    gp_rows = []
    for gid in sorted(gps):
        x = gps[gid]
        eds = sorted(gp_editions.get(gid, []), key=lambda r: (r["year"], r["round"]))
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
        pages.append(page("grand_prix", f"grands-prix/{gid}/", prof["full_name"],
            f"History, winners and editions of the {prof['full_name']}.", {
                "grand_prix": prof, "stats": stats,
                "editions": [{"year": r["year"], "round": r["round"], "circuit": r["circuit"],
                              "circuit_id": r["circuit_id"], "date": r["date"], "winner": r["winner"],
                              "pole": r["pole"], "url": r["url"]} for r in eds],
                "breadcrumbs": crumbs(("Grands Prix", "/grands-prix/"), (prof["full_name"], f"/grands-prix/{gid}/"))}))
    pages.append(page("grands_prix", "grands-prix/", "Grands Prix", f"All {len(gp_rows)} Grands Prix in the F1DB dataset.", {"grands_prix": gp_rows}))

    season_race_index = []
    for s in seasons[::-1]:
        y = s["year"]
        rs = [race_summaries[r["id"]] for r in races_by_year[y]]
        season_race_index.append({"year": y, "url": f"/seasons/{y}/", "races": [
            {"round": r["round"], "grand_prix": r["grand_prix"], "grand_prix_id": r["grand_prix_id"],
             "circuit": r["circuit"], "date": r["date"], "winner": r["winner"], "url": r["url"],
             "has_results": r["has_results"]} for r in rs]})
    pages.append(page("races", "races/", "Races", f"All {len(races)} race weekends in the F1DB dataset, grouped by season.", {"seasons": season_race_index}))

    for r in races:
        y, rnd = r["year"], r["round"]
        slug = f"{y}-{rnd:02d}-{r['grandPrixId']}"
        cid = r["circuitId"]; gid = r["grandPrixId"]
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
                    "tyre": tmname(x.get("tyreManufacturerId")), "laps": x.get("laps"), "time": x.get("time"),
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
                     "country": country_name(circuits.get(cid, {}).get("countryId")), "laps": r.get("laps"),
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
            "breadcrumbs": crumbs(("Races", "/races/"), (str(y), f"/seasons/{y}/"),
                                  (f"{race_summaries[r['id']]['grand_prix']} {y}", f"/races/{slug}/")),
            "jsonld": esc_jsonld({"@context": "https://schema.org", "@type": "SportsEvent",
                "name": r.get("officialName") or gp_name(gid), "startDate": r.get("date"),
                "location": {"@type": "Place", "name": circuit_name(cid)}, "url": f"/races/{slug}/"}),
        }
        pages.append(page("race", f"races/{slug}/", f"{race_summaries[r['id']]['grand_prix']} {y}",
            f"Race weekend results, qualifying, pit stops and standings for the {y} {gp_name(gid)}.", race_ctx))

    engine_rows = []
    for eid in sorted(engines):
        x = engines[eid]
        mf = engine_mfs.get(x.get("engineManufacturerId"), {})
        prof = {"id": eid, "name": x.get("name"), "full_name": x.get("fullName") or x.get("name"),
                "manufacturer": mf.get("name") or emname(x.get("engineManufacturerId")),
                "manufacturer_id": x.get("engineManufacturerId"), "capacity": x.get("capacity"),
                "configuration": x.get("configuration"),
                "aspiration": (x.get("aspiration") or "").replace("_", " ").title(),
                "url": f"/engines/{eid}/"}
        sib = [{"id": e2["id"], "full_name": e2.get("fullName") or e2["name"], "url": f"/engines/{e2['id']}/"}
               for e2 in sorted(engines.values(), key=lambda z: z["id"])
               if e2.get("engineManufacturerId") == prof["manufacturer_id"] and e2["id"] != eid]
        engine_rows.append({"id": eid, "name": x.get("name"), "full_name": prof["full_name"],
                            "manufacturer": prof["manufacturer"], "manufacturer_id": prof["manufacturer_id"],
                            "capacity": prof["capacity"], "configuration": prof["configuration"],
                            "aspiration": prof["aspiration"], "url": f"/engines/{eid}/"})
        pages.append(page("engine", f"engines/{eid}/", prof["full_name"],
            f"Specifications and manufacturer details for the {prof['full_name']} engine.", {
                "engine": prof, "manufacturer_url": f"/engine-manufacturers/{prof['manufacturer_id']}/",
                "sibling_engines": sib,
                "manufacturer_seasons": [{"year": y, "position": st.get("positionText") or st.get("positionNumber"),
                    "points": st.get("totalPoints", 0), "wins": st.get("totalRaceWins", 0)}
                    for y, st in sorted(em_year_stats.get(prof["manufacturer_id"], {}).items(), reverse=True)],
                "breadcrumbs": crumbs(("Engines", "/engines/"), (prof["full_name"], f"/engines/{eid}/"))}))
    pages.append(page("engines", "engines/", "Engines", f"All {len(engine_rows)} engines in the F1DB dataset.", {"engines": engine_rows}))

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

    for kind, collection, yr_stats, template_list, template_page, label, plural, route_fixed in [
        ("em", data["engineManufacturers"], em_year_stats, templates["engine_manufacturers"],
         templates["engine_manufacturer"], "Engine Manufacturer", "Engine manufacturers", "engine-manufacturers"),
        ("tm", data["tyreManufacturers"], tm_year_stats, templates["tyre_manufacturers"],
         templates["tyre_manufacturer"], "Tyre Manufacturer", "Tyre manufacturers", "tyre-manufacturers"),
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
            extra = {"manufacturer": prof, "stats": stats, "seasons": sl,
                     "championships": [s["year"] for s in sl if str(s["position"]) == "1"],
                     "breadcrumbs": crumbs((plural, f"/{route_fixed}/"), (prof["name"], f"/{route_fixed}/{mid}/"))}
            if kind == "em":
                extra["engines"] = [r for r in engine_rows if r["manufacturer_id"] == mid]
            rows.append({"id": mid, "name": x["name"], "country": prof["country"],
                         "championships": stats.get("championships", 0), "wins": stats["wins"],
                         "podiums": stats["podiums"], "starts": stats["starts"], "points": stats["points"],
                         "url": f"/{route_fixed}/{mid}/"})
            pages.append((f"{route_fixed}/{mid}/",
                          {"kind": "engine_manufacturer" if kind == "em" else "tyre_manufacturer",
                           "title": x["name"], "description": f"Statistics, championship history and seasons of {x['name']} as a {label.lower()}.",
                           "path": f"/{route_fixed}/{mid}/", "template": template_page,
                           "jsonld": "", **extra}))
        pages.append((f"{route_fixed}/", {"kind": "engine_manufacturers" if kind == "em" else "tyre_manufacturers",
                     "title": plural, "description": f"All {len(rows)} {plural.lower()} in the F1DB dataset.",
                     "path": f"/{route_fixed}/", "template": template_list,
                     "breadcrumbs": crumbs((plural, f"/{route_fixed}/")), "jsonld": "",
                     "engine_manufacturers" if kind == "em" else "tyre_manufacturers": rows}))

    pages.append(page("records", "records/", "All-time records",
        "All-time Formula One records derived from the authentic F1DB dataset.", {
            "driver_leaders": dl, "constructor_leaders": cl, "engine_leaders": eml, "release": release,
            "breadcrumbs": crumbs(("Records", "/records/"))}))
    pages.append(page("search", "search/", "Search",
        "Search drivers, constructors, circuits, Grands Prix, seasons and races in the F1DB catalogue.", {
            "entry_count": len(drivers) + len(constructors) + len(circuits) + len(gps) + len(seasons) +
                           len(races) + len(engines) + len(engine_mfs) + len(tyre_mfs),
            "breadcrumbs": crumbs(("Search", "/search/"))}))

    entries = []
    for r in driver_rows:
        entries.append({"kind": "driver", "title": r["name"],
                        "subtitle": " · ".join(x for x in [r["nationality"], f"{r['championships']} titles" if r["championships"] else "", f"{r['wins']} wins" if r["wins"] else ""] if x),
                        "url": r["url"], "keywords": f"{r['id']} {r.get('abbreviation') or ''}"})
    for r in constructor_rows:
        entries.append({"kind": "constructor", "title": r["name"], "subtitle": r["country"], "url": r["url"], "keywords": r["id"]})
    for r in circuit_rows:
        entries.append({"kind": "circuit", "title": r["full_name"], "subtitle": " · ".join(x for x in [r["place"], r["country"]] if x), "url": r["url"], "keywords": r["id"]})
    for r in gp_rows:
        entries.append({"kind": "grand_prix", "title": r["full_name"], "subtitle": r["country"], "url": r["url"], "keywords": r["id"]})
    for s in seasons:
        ch, cch = season_champion(s)
        entries.append({"kind": "season", "title": f"{s['year']} season", "subtitle": f"Champion: {ch or 'n/a'}", "url": f"/seasons/{s['year']}/", "keywords": str(s["year"])})
    for r in races:
        rs = race_summaries[r["id"]]
        entries.append({"kind": "race", "title": f"{rs['grand_prix']} {rs['year']}", "subtitle": " · ".join(x for x in [rs["circuit"], rs["date"]] if x), "url": rs["url"], "keywords": f"{rs['slug']} round {rs['round']} {rs['grand_prix_id']}"})
    for r in engine_rows:
        entries.append({"kind": "engine", "title": r["full_name"], "subtitle": r["manufacturer"], "url": r["url"], "keywords": r["id"]})
    for name, d in pages:
        if d["kind"] == "engine_manufacturer":
            entries.append({"kind": "engine_manufacturer", "title": d["manufacturer"]["name"], "subtitle": "Engine manufacturer", "url": f"/engine-manufacturers/{d['manufacturer']['id']}/", "keywords": d["manufacturer"]["id"]})
        elif d["kind"] == "tyre_manufacturer":
            entries.append({"kind": "tyre_manufacturer", "title": d["manufacturer"]["name"], "subtitle": "Tyre manufacturer", "url": f"/tyre-manufacturers/{d['manufacturer']['id']}/", "keywords": d["manufacturer"]["id"]})
    entries.sort(key=lambda e: (e["kind"], e["title"]))

    site = {"name": "F1DB Historical Catalogue",
            "tagline": "Every season, driver, constructor, circuit and race from the authentic F1DB dataset.",
            "dataset_license": "CC BY 4.0", "dataset_source": "https://github.com/f1db/f1db",
            "nift_version": "4.24.0", "mode": mode,
            "base_url": "https://nift-experiments.github.io/f1db-catalogue",
            "nav": [{"label": "Seasons", "url": "/seasons/"}, {"label": "Drivers", "url": "/drivers/"},
                    {"label": "Constructors", "url": "/constructors/"}, {"label": "Circuits", "url": "/circuits/"},
                    {"label": "Grands Prix", "url": "/grands-prix/"}, {"label": "Races", "url": "/races/"},
                    {"label": "Records", "url": "/records/"}, {"label": "Search", "url": "/search/"}]}
    return pages, site, entries, counts


def compact(kind, d):
    base = {k: d[k] for k in ("kind", "title", "description", "path", "breadcrumbs") if k in d}
    base["jsonld"] = d.get("jsonld", "")
    if kind == "home":
        base.update({"release": d.get("release", ""), "c": d["counts"], "y0": d["years"][0], "y1": d["years"][1], "latest": d["latest"],
                     "dl": d["driver_leaders"], "cl": d["constructor_leaders"], "el": d["engine_leaders"],
                     "recent": d["recent_races"], "calendar": d["latest_races"]})
    elif kind == "seasons": base["rows"] = d["seasons"]
    elif kind == "season":
        base.update({"year": d["year"], "champion": d["champion"], "cc": d["constructor_champion"],
                     "ds": d["driver_standings"], "cs": d["constructor_standings"], "calendar": d["calendar"],
                     "entrants": d["entrants"], "stats": d["stats"], "standings_url": d["standings_url"]})
    elif kind == "standings":
        base.update({"year": d["year"], "ds": d["driver_standings"], "cs": d["constructor_standings"], "source_note": d["source_note"]})
    elif kind == "standings_index":
        base["rows"] = d["seasons"]
    elif kind in ("drivers", "constructors", "circuits", "grands_prix", "engines"):
        key = {"drivers": "drivers", "constructors": "constructors", "circuits": "circuits", "grands_prix": "grands_prix", "engines": "engines"}[kind]
        base["rows"] = d[key]
    elif kind == "driver":
        base.update({"driver": d["driver"], "stats": d["stats"], "seasons": d["seasons"],
                     "championships": d["championships"], "wins": d["wins"], "jsonld": d.get("jsonld")})
    elif kind == "constructor":
        base.update({"constructor": d["constructor"], "stats": d["stats"], "seasons": d["seasons"],
                     "championships": d["championships"], "drivers": d["drivers"], "wins": d["wins"], "jsonld": d.get("jsonld")})
    elif kind == "circuit":
        base.update({"circuit": d["circuit"], "stats": d["stats"], "layouts": d["layouts"], "races": d["races"], "jsonld": d.get("jsonld")})
    elif kind == "grand_prix":
        base.update({"gp": d["grand_prix"], "stats": d["stats"], "editions": d["editions"]})
    elif kind == "races": base["seasons"] = d["seasons"]
    elif kind == "race":
        base.update({"race": d["race"], "results": d["results"], "qualifying": d["qualifying"], "sprint": d["sprint"],
                     "grid": d["grid"], "fastest": d["fastest_laps"], "pits": d["pit_stops"], "ds": d["driver_standings"],
                     "cs": d["constructor_standings"], "dotd": d["driver_of_the_day"], "jsonld": d.get("jsonld")})
    elif kind == "engine":
        base.update({"engine": d["engine"], "manufacturer_url": d["manufacturer_url"],
                     "sibling_engines": d["sibling_engines"], "manufacturer_seasons": d["manufacturer_seasons"]})
    elif kind in ("engine_manufacturers", "tyre_manufacturers"):
        base["rows"] = d[kind]
    elif kind in ("engine_manufacturer", "tyre_manufacturer"):
        base.update({"manufacturer": d["manufacturer"], "stats": d["stats"], "seasons": d["seasons"],
                     "championships": d["championships"]})
        if "engines" in d: base["engines"] = d["engines"]
    elif kind == "records":
        base.update({"dl": d["driver_leaders"], "cl": d["constructor_leaders"], "el": d["engine_leaders"], "release": d.get("release", "")})
    elif kind == "search":
        base["entry_count"] = d["entry_count"]
    else:
        raise ValueError(kind)
    return base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="path to f1db.json")
    ap.add_argument("--release", default=RELEASE)
    ap.add_argument("--mode", choices=["faithful", "agent"], default="faithful")
    ap.add_argument("--out", default=str(ROOT / "generated"))
    ap.add_argument("--staging", action="store_true", help="write a comparison snapshot without modifying content or tracked registry")
    a = ap.parse_args()
    data = json.loads(Path(a.data).read_text())
    pages, site, entries, counts = build(data, a.release, a.mode)
    out = Path(a.out)
    ctx_dir = out / "ctx"
    ctx_dir.mkdir(parents=True, exist_ok=True)
    tracked = []
    content_dir = ROOT / "content"
    changed = {"ctx": 0, "content": 0, "meta": 0}
    new_ctx = set()
    new_content = set()
    for name, d in pages:
        if a.mode == "agent":
            d = compact(d["kind"], d)
        cname = ctx_file(name)
        new_ctx.add(cname)
        if write_if_changed(ctx_dir / cname, json.dumps(d, ensure_ascii=False, separators=(",", ":"))):
            changed["ctx"] += 1
        rel = "index.html" if name == "/" else name.rstrip("/") + "/index.html"
        if not a.staging:
            cp = content_dir / rel
            new_content.add(cp)
            if write_if_changed(cp, "<!-- Page shell only: all structured content is rendered from the prepared context. -->\n"):
                changed["content"] += 1
        tmpl = "templates/page.html" if a.mode == "agent" else d["template"]
        tracked.append({"name": name, "title": d.get("title") or name, "template": tmpl})
    # remove stale contexts/content pages (full prepare only)
    if not a.staging:
        for old in list(ctx_dir.glob("*.json")):
            if old.name not in new_ctx:
                old.unlink()
        if content_dir.exists():
            for old in list(content_dir.rglob("index.html")):
                if old not in new_content:
                    old.unlink()
                    try:
                        parent = old.parent
                        while parent != content_dir and parent.exists() and not any(parent.iterdir()):
                            parent.rmdir(); parent = parent.parent
                    except OSError:
                        pass
    meta = {
        "site.json": json.dumps(site, ensure_ascii=False, separators=(",", ":")),
        "search-entries.json": json.dumps(entries, ensure_ascii=False, separators=(",", ":")),
        "stats.json": json.dumps({"counts": counts, "pages": len(pages), "release": a.release,
                                  "mode": a.mode, "entries": len(entries)}, indent=2) + "\n",
        "routes.json": json.dumps(["/" if name == "/" else "/" + name for name, _ in pages], ensure_ascii=False, separators=(",", ":")),
    }
    if a.staging:
        meta["tracked.json"] = json.dumps({"tracked": tracked}, ensure_ascii=False, indent=2) + "\n"
    else:
        meta[".nift/tracked.json"] = json.dumps({"tracked": tracked}, ensure_ascii=False, indent=2) + "\n"
    for fname, text in meta.items():
        target = (out / fname) if not fname.startswith(".nift/") else (ROOT / fname)
        if write_if_changed(target, text):
            changed["meta"] += 1
    (out / "prepare-changes.json").write_text(json.dumps(changed) + "\n")
    print(json.dumps({"mode": a.mode, "release": a.release, "pages": len(pages), "entries": len(entries), "changed": changed, "counts": counts}, indent=2))


if __name__ == "__main__":
    main()
