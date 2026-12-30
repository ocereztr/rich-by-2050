"""Turn the results into one web page: map.html.

The page's text and design live in map_template.html. This script only
prepares the numbers and the country shapes and puts them into the template.
The page runs the model from solow.py again, in JavaScript, so readers can
change the assumptions. It needs each country's inputs and every past case.
"""

import json
import math

import pandas as pd

import solow
from backtest import MULTIPLES, calibration
from check_data import backtest_inputs
from load_data import RAW, load_population, load_pwt, load_wdi
from promises import READINGS, SERIES
from record import load_pwt_with_investment
from rwanda import (income_slope, investment_p75, plan_investment,
                    unflagged_countries)
from settings import END, HIGH_INCOME_LINE, PWT_YEAR, START

WIDTH = 1000
RARE = 0.05          # below this the page says "almost never" and doesn't rank

SHORT_NAMES = {
    "KOR": "South Korea", "PRK": "North Korea", "RUS": "Russia",
    "COD": "DR Congo", "COG": "Congo", "LAO": "Laos", "SWZ": "Eswatini",
    "GMB": "The Gambia", "BRN": "Brunei", "CIV": "Côte d'Ivoire",
    "HKG": "Hong Kong", "MAC": "Macao", "VNM": "Vietnam", "TZA": "Tanzania", "SVK": "Slovakia",
}


# Two Spanish cities on the African coast, too small for the map's outlines.
# Centres of their shapes in Natural Earth's detailed (1:10m) file.
SPANISH_CITIES = {"Ceuta": (-5.34, 35.89), "Melilla": (-2.94, 35.30)}


def project(lon, lat):
    """Equal Earth projection, which keeps the relative size of countries."""
    a1, a2, a3, a4 = 1.340264, -0.081106, 0.000893, 0.003796
    t = math.asin(math.sqrt(3) / 2 * math.sin(math.radians(lat)))
    x = (2 * math.sqrt(3) * math.radians(lon) * math.cos(t)
         / (3 * (9 * a4 * t**8 + 7 * a3 * t**6 + 3 * a2 * t**2 + a1)))
    y = t * (a4 * t**8 + a3 * t**6 + a2 * t**2 + a1)
    scale = WIDTH / 5.4133
    return round(WIDTH / 2 + x * scale, 1), round(238 - y * scale, 1)


def separate_western_sahara(world):
    """Draw Western Sahara whole and apart from Morocco, as the UN does.

    Natural Earth gives Morocco the part it controls. This cuts Morocco at
    the border (27 degrees 40 minutes north) and joins that part to the rest.
    """
    shape = {c["properties"]["ADM0_A3"]: c["geometry"]["coordinates"]
             for c in world["features"]}
    morocco, sahara = shape["MAR"][0], shape["SAH"][0]
    inland, coast = [-8.66559, 27.656426], [-13.121613, 27.654148]
    south = [-17.020428, 21.42231]           # where the two outlines meet
    first, last = morocco.index(inland), morocco.index(coast)
    controlled = morocco[morocco.index(south):last + 1]
    shape["SAH"][0] = sahara[:sahara.index(south)] + controlled + [inland]
    shape["MAR"][0] = morocco[:first + 1] + morocco[last:]


def join(first, second):
    """One outline from two neighbours, without the border they share."""
    edges = [(tuple(a), tuple(b)) for ring in (first, second)
             for a, b in zip(ring, ring[1:]) if a != b]
    outside = {a: b for a, b in edges if (b, a) not in edges}
    start = point = next(iter(outside))
    outline = [start]
    while outside:
        point = outside.pop(point)
        outline.append(point)
    assert point == start                    # the outline closes
    return outline


def join_disputed_areas(world):
    """Draw three disputed areas inside the country the UN counts them in:
    Crimea in Ukraine, Northern Cyprus in Cyprus and Somaliland in Somalia."""
    shape = {c["properties"]["ADM0_A3"]: c["geometry"]["coordinates"]
             for c in world["features"]}
    on_border = [33.435988, 45.971917]       # only Crimea's outline has it
    crimea = next(p for p in shape["RUS"] if on_border in p[0])
    shape["RUS"].remove(crimea)
    shape["UKR"][0] = join(shape["UKR"][0], crimea[0])
    shape["CYP"][0] = join(shape["CYP"][0], shape["CYN"][0])
    shape["SOM"][0] = join(shape["SOM"][0], shape["SOL"][0])
    world["features"] = [c for c in world["features"]
                         if c["properties"]["ADM0_A3"] not in ("CYN", "SOL")]


def shapes():
    """Country outlines as SVG paths, with their names."""
    world = json.loads((RAW / "natural_earth_110m.geojson").read_text("utf-8"))
    separate_western_sahara(world)
    join_disputed_areas(world)
    paths, names = {}, {}
    for country in world["features"]:
        info = country["properties"]
        iso = info["ISO_A3_EH"]
        if iso == "-99":
            iso = info["ADM0_A3"]
        if iso == "ATA":                      # leave out Antarctica
            continue
        polygons = country["geometry"]["coordinates"]
        if country["geometry"]["type"] == "Polygon":
            polygons = [polygons]
        path = ""
        for polygon in polygons:
            for ring in polygon:
                points = [project(lon, lat) for lon, lat, *_ in ring]
                path += "M" + "L".join(f"{x},{y}" for x, y in points) + "Z"
        paths[iso] = path
        names[iso] = SHORT_NAMES.get(iso, info["NAME_LONG"])
    return paths, names


def flag_reasons(flags):
    """The flags for the start year, in words."""
    reasons = {}
    for row in flags[flags["start"] == START].itertuples():
        found = []
        if row.conflict:
            found.append(f"war in {row.war_years} of the last 10 years")
        if row.resources:
            found.append(f"resource rents of {row.rents_pct:.0f}% of GDP")
        if row.small:
            found.append("fewer than 1 million people")
        if row.tax_haven:
            found.append("on the tax haven list")
        if found:
            reasons[row.iso] = found
    return reasons


def country_result(rows):
    """The main case for one tested country, for the map and the table."""
    main = rows[(rows["investment"] == "current") & (rows["a"] == 0.33)
                & (rows["human_capital"] == "1% cap")
                & (rows["method"] == "main (e)")].iloc[0]
    return {"gni": round(main["gni"]), "tfp": round(main["tfp_growth"], 8),
            "f": round(main["all_frequency"], 4), "N": int(main["all_N"]),
            "C": int(main["all_C"])}


def model_inputs(isos, gni):
    """What the page needs to run the model for each tested country."""
    pwt = load_pwt_with_investment()
    population = load_population()
    today = pwt[pwt["year"] == PWT_YEAR].set_index("iso")
    income = today["rgdpo"] / today["pop"]
    inputs = {}
    for iso in isos:
        x = solow.prepare(pwt, population, iso, START, END, h_cap=None)
        people = population[(population["iso"] == iso)
                            & population["year"].between(START, END)]
        inputs[iso] = {
            "income": float(gni[iso]), "k": round(x["K"] / x["Y"], 10),
            "d": round(float(x["d"]), 10), "s": round(float(x["s"]), 10),
            "h": round(float(x["h_growth"]), 10),
            "people": people["total"].round(3).tolist(),
            "workers": people["working_age"].round(3).tolist(),
            "vsUS": round(float(income[iso] / income["USA"]), 10),
            "plan": sorted(plan_investment(iso).items()),
        }
    return inputs


def official_targets(slopes):
    """The five governments' targets, as choices for the live model."""
    results = pd.read_csv("data/promise_results.csv")
    first = results.drop_duplicates(["iso", "reading"])
    first = first.set_index(["iso", "reading"])
    targets = {}
    for iso, measure, last, reading, *_ in READINGS:
        row = first.loc[(iso, reading)]
        targets.setdefault(iso, []).append({
            "label": reading, "usd": float(row["target_usd"]),
            "income": float(row["income_start"]), "end": last,
            "e": slopes[measure], "measure": measure})
    return targets


def past_cases(record, names):
    """Name, start, productivity growth with a = 1/3, 0.30, 0.40 and 0.50,
    investment, income growth and income relative to the United States."""
    columns = ["tfp_33", "tfp_30", "tfp_40", "tfp_50", "investment", "gdp_pc",
               "income_vs_us"]
    values = record[columns].round(8).values.tolist()
    return [[names[iso], int(start), *row] for iso, start, row
            in zip(record["iso"], record["start"], values)]


def promise_results(record, names):
    """Every reading of the five official targets, for the promise cards."""
    results = pd.read_csv("data/promise_results.csv")
    cards = {}
    for (iso, reading), rows in results.groupby(["iso", "reading"], sort=False):
        base = rows[(rows["method"] == "main (e)") & (rows["a"] == 0.33)
                    & (rows["human_capital"] == "1% cap")]
        main = base[base["investment"] == "current"].iloc[0]
        current = rows[rows["investment"] == "current"]
        who = record[record["tfp_33"] >= main["tfp_growth"]]["iso"].unique()
        cards.setdefault(iso, []).append({
            "reading": reading, "usd": round(main["target_usd"]),
            "peers": [names[i] for i in main["peers"].split()],
            "years": int(main["years"]), "tfp": round(main["tfp_growth"], 8),
            "f": round(main["frequency"], 4), "N": int(main["N"]),
            "C": int(main["C"]),
            "who": sorted(names[i] for i in who) if len(who) <= 8 else [],
            "split": [round(main[f"from_{part}"], 5) for part in
                      ("capital", "human_capital", "employment", "tfp")],
            "scenarios": {r.investment: [round(r.average_investment, 4),
                                         round(r.tfp_growth, 5), int(r.N)]
                          for r in base.itertuples()
                          if r.investment != "stretch"},
            "range": [round(current["tfp_growth"].min(), 5),
                      round(current["tfp_growth"].max(), 5)],
        })
    return cards


def past_test(names):
    """The backtest in the page's words: how each group of goals did, and
    the five promise countries and South Korea."""
    results = pd.read_csv("data/backtest.csv")
    first = results[results["start"] == 1990]
    groups = calibration(first)
    doubling = first[first["multiple"] == 2].set_index("iso")
    doubling = doubling.loc[["IDN", "VNM", "RWA", "NGA", "TZA", "KOR"]]
    tripling = first[(first["multiple"] == 3) & (first["iso"] == "KOR")].iloc[0]
    return {
        "groups": [[label, int(g["cases"]),
                    int(round(g["cases"] * g["share_reached"]))]
                   for label, g in groups.iterrows()],
        "five": [[names[iso], round(r["needs_tfp_33"], 5),
                  round(r["share_tfp_33"], 4), round(r["actual_multiple"], 3),
                  bool(r["reached"])] for iso, r in doubling.iterrows()],
        "koreaTripled": [round(tripling["needs_tfp_33"], 5),
                         round(tripling["share_tfp_33"], 4),
                         bool(tripling["reached"])],
        "goals": len(first), "reached": int(first["reached"].sum()),
        "tested": len(first) // len(MULTIPLES),
    }


def dropped_in_1990(names, flags):
    """Countries the 1990 test leaves out, grouped by the reason.

    Missing data come first: rules are only applied to countries with data.
    """
    pwt = load_pwt()
    needs = backtest_inputs(pwt, load_population(), 1990)
    everyone = set(pwt["iso"])
    missing = everyone - set.intersection(*needs.values())
    late = missing - needs["GDP per capita 20 years before (back to average)"]
    no_schooling = (missing - late
                    - needs["human capital (start and 20 years before)"])
    rules = flags[(flags["start"] == 1990) & flags["flagged"]
                  & ~flags["iso"].isin(missing)].set_index("iso")

    def named(isos):
        return sorted(names[iso] for iso in isos)

    return {
        "all": len(everyone), "noData": len(missing), "rules": len(rules),
        "groups": [
            ["Data start too late", named(late)],
            ["No schooling data", named(no_schooling)],
            ["No capital data", named(missing - late - no_schooling)],
            ["Under 1 million people", named(rules.index[rules["small"]])],
            ["Resource rents above 15% of GDP",
             named(rules.index[rules["resources"]])],
            ["On the tax haven list", named(rules.index[rules["tax_haven"]])],
            ["War in 3 or more of the last 10 years",
             named(rules.index[rules["conflict"]])],
        ],
    }


def main():
    paths, names = shapes()
    flags = pd.read_csv("data/flags.csv")
    for row in flags.drop_duplicates("iso").itertuples():
        names.setdefault(row.iso, SHORT_NAMES.get(row.iso, row.country))

    record = pd.read_csv("data/record.csv")
    left_out = record[record["flagged"]]     # shown as hollow dots, not counted
    record = record[~record["flagged"]]
    results = pd.read_csv("data/world_results.csv")
    tested = {iso: country_result(rows) for iso, rows in results.groupby("iso")}

    gni = load_wdi(SERIES["GNI"])
    gni = gni[gni["year"] == START].set_index("iso")["value"]
    slopes = {measure: float(income_slope(unflagged_countries(), code)[0])
              for measure, code in SERIES.items()}
    above = {iso: round(v) for iso, v in gni.items() if v > HIGH_INCOME_LINE}

    # Places too small for the map get a dot at their capital city.
    coverage = pd.read_csv("data/coverage.csv").set_index("iso")
    _, places = json.loads((RAW / "wb_countries.json").read_text("utf-8"))
    dots = {}
    for place in places:
        iso = place["id"]
        if (iso in tested or iso in above) and iso not in paths \
                and iso in coverage.index and coverage.loc[iso, "model_today"]:
            dots[iso] = project(float(place["longitude"]),
                                float(place["latitude"]))

    rare = sum(c["f"] < RARE for c in tested.values())
    current = results[results["investment"] == "current"]
    by_case = current.groupby(["a", "method", "human_capital"])["all_frequency"]
    rare_by_case = by_case.apply(lambda f: (f < RARE).sum())

    past = past_test(names)
    dropped = dropped_in_1990(names, flags)
    others = pd.read_csv("data/targets_left_out.csv", dtype=str).fillna("")
    assert dropped["all"] - dropped["noData"] - dropped["rules"] == past["tested"]
    data = {
        "paths": paths, "dots": dots,
        "spanishCities": [project(*place) for place in SPANISH_CITIES.values()],
        "tested": tested, "above": above,
        "names": {i: names[i] for i in sorted({*paths, *dots, *tested})},
        "flags": flag_reasons(flags),
        "promises": promise_results(record, names),
        "inputs": model_inputs(tested, gni),
        "targets": official_targets(slopes),
        "e": slopes["GNI"], "p75": float(investment_p75()), "end": END,
        "periods": past_cases(record, names),
        "leftOut": past_cases(left_out, names),
        "past": past, "dropped": dropped["groups"],
        "otherTargets": others[["country", "group", "target", "deadline",
                                "source", "source_url", "page", "note"]]
        .to_numpy().tolist(),
        "line": HIGH_INCOME_LINE, "year": START,
        "P": len(record), "countries": record["iso"].nunique(),
    }
    page = open("src/map_template.html", encoding="utf-8").read()
    for mark, value in {"{{RARE}}": rare, "{{TESTED}}": len(tested),
                        "{{ABOVE}}": len(above), "{{GOALS}}": past["goals"],
                        "{{REACHED}}": past["reached"],
                        "{{PWT}}": dropped["all"],
                        "{{NO_DATA}}": dropped["noData"],
                        "{{RULED_OUT}}": dropped["rules"],
                        "{{PAST}}": past["tested"], "{{PERIODS}}": len(record),
                        "{{COUNTRIES}}": record["iso"].nunique()}.items():
        page = page.replace(mark, str(value))
    page = page.replace("/*DATA*/", json.dumps(data, ensure_ascii=False,
                                               allow_nan=False, separators=(",", ":")))
    open("map.html", "w", encoding="utf-8").write(page)
    print(f"map.html: {len(page) / 1e3:.0f} KB, {len(tested)} tested, "
          f"{rare} almost never ({rare_by_case.min()}-{rare_by_case.max()} "
          f"across assumptions), {len(above)} above, dots: {list(dots)}")


if __name__ == "__main__":
    main()
