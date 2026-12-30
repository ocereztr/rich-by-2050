"""How often has the record met what each promise requires?

Runs every combination of assumptions and saves data/promise_results.csv.
"""

import math

import numpy as np
import pandas as pd

import solow
from load_data import load_population, load_wdi
from record import SHARES, frequency, load_pwt_with_investment
from settings import HIGH_INCOME_LINE, PWT_YEAR, START
from rwanda import (income_slope, investment_p75, plan_investment,
                    unflagged_countries)

INFLATION = 0.02
SERIES = {"GDP": "NY.GDP.PCAP.CD", "GNI": "NY.GNP.PCAP.CD"}

# country, measure, last year, reading of the target, dollars, price base
READINGS = [
    ("RWA", "GDP", 2050, f"${HIGH_INCOME_LINE:,}, the latest high-income line",
     HIGH_INCOME_LINE, "real"),
    ("RWA", "GDP", 2050, "$12,476 as written", 12476, "real"),
    ("IDN", "GNI", 2045, "$23,000, real prices", 23000, "real"),
    ("IDN", "GNI", 2045, "$23,000, nominal prices", 23000, "nominal"),
    ("IDN", "GNI", 2045, "$30,300, real prices", 30300, "real"),
    ("IDN", "GNI", 2045, "$30,300, nominal prices", 30300, "nominal"),
    ("VNM", "GDP", 2050, "$38,000, nominal prices", 38000, "nominal"),
    ("TZA", "GDP", 2050, "$7,000, real prices", 7000, "real"),
    ("TZA", "GDP", 2050, "$7,000, nominal prices", 7000, "nominal"),
    ("NGA", "GDP", 2050, "$33,328, nominal prices", 33328, "nominal"),
    ("NGA", "GDP", 2050, "$33,328, from the plan's 2020 base", 33328, "nominal"),
]
NIGERIA_2020_BASE = 2084.05


def in_start_dollars(target, year, prices):
    """Take 2% yearly inflation out of a target in nominal prices."""
    if prices == "nominal":
        return target / (1 + INFLATION) ** (year - START)
    return target


def current_income(iso, measure, reading):
    """Income in the start year, or Nigeria's 2020 base in that year's dollars."""
    if "2020 base" in reading:
        return NIGERIA_2020_BASE * (1 + INFLATION) ** (START - 2020)
    series = load_wdi(SERIES[measure])
    return series[(series["iso"] == iso)
                  & (series["year"] == START)]["value"].item()


def similar_income(record, pwt, iso):
    """Periods that began at half to double this country's income today,
    measured relative to the United States."""
    today = pwt[pwt["year"] == PWT_YEAR].set_index("iso")
    income = today["rgdpo"] / today["pop"]
    relative = income[iso] / income["USA"]
    return record[record["income_vs_us"].between(relative / 2, relative * 2)]


def countries_there_today(measure, target):
    """Up to three unflagged countries whose income is within 15% of
    the target. For the headline only: M is never calculated from them."""
    series = load_wdi(SERIES[measure])
    series = series[(series["year"] == START)
                    & series["iso"].isin(unflagged_countries())]
    distance = (series.set_index("iso")["value"] / target - 1).abs()
    return " ".join(distance[distance <= 0.15].sort_values().index[:3])


def investment_paths(inputs, iso, p75):
    paths = {"current": solow.current_path(inputs),
             "stretch": solow.stretch_path(inputs, p75)}
    plan = plan_investment(iso)
    if plan:
        paths["plan"] = solow.plan_path(inputs, START, plan)
    return paths


def main():
    pwt = load_pwt_with_investment()
    population = load_population()
    record = pd.read_csv("data/record.csv")
    record = record[~record["flagged"]].reset_index(drop=True)
    sample = unflagged_countries()
    slopes = {m: income_slope(sample, code)[0] for m, code in SERIES.items()}
    p75 = investment_p75()

    rows = []
    for iso, measure, last, reading, target, prices in READINGS:
        income = current_income(iso, measure, reading)
        real_target = in_start_dollars(target, last, prices)
        peers = countries_there_today(measure, real_target)
        near = similar_income(record, pwt, iso).reset_index(drop=True)
        for cap_label, cap in [("1% cap", 0.01), ("no cap", None)]:
            inputs = solow.prepare(pwt, population, iso, START, last, cap)
            for method, power in [("main (e)", slopes[measure]), ("e=1", 1)]:
                M = (real_target / income) ** power
                growth = M ** (1 / (last - START)) - 1
                for scenario, path in investment_paths(inputs, iso, p75).items():
                    invest = np.mean(path[:-1])
                    for name, a in SHARES.items():
                        tfp = solow.required_tfp_growth(inputs, path, a, M)
                        row = {"iso": iso, "reading": reading, "method": method,
                               "human_capital": cap_label,
                               "investment": scenario, "a": round(a, 2),
                               "target_usd": real_target, "M": M,
                               "income_start": income, "peers": peers,
                               "years": last - START, "average_investment": invest,
                               "gdp_pc_growth": growth, "tfp_growth": tfp}
                        row |= {f"from_{part}": points for part, points in
                                solow.growth_split(inputs, path, a, tfp).items()}
                        for label, data in [("", record), ("near_", near)]:
                            met = data[name] >= tfp
                            if scenario != "current":  # both together
                                met = met & (data["investment"] >= invest)
                            for key, value in frequency(data, met).items():
                                row[label + key] = value
                        simple = frequency(record, record["gdp_pc"] >= growth)
                        row["gdp_pc_frequency"] = simple["frequency"]
                        row["gdp_pc_N"] = simple["N"]
                        rows.append(row)
    results = pd.DataFrame(rows)
    results.to_csv("data/promise_results.csv", index=False)

    main_case = results[(results["method"] == "main (e)") & (results["a"] == 0.33)
                        & (results["human_capital"] == "1% cap")]
    print(main_case[["iso", "reading", "investment", "average_investment", "M",
                     "gdp_pc_growth", "from_capital", "from_human_capital",
                     "from_employment", "tfp_growth", "peers", "frequency", "N", "P", "C",
                     "near_frequency", "near_N", "near_P", "gdp_pc_frequency",
                     "gdp_pc_N"]].round(4).to_string(index=False))
    print("\nRange over every assumption")
    print(results.groupby(["iso", "reading"], sort=False).agg(
        lowest_tfp=("tfp_growth", "min"), highest_tfp=("tfp_growth", "max"),
        lowest_frequency=("frequency", "min"),
        highest_frequency=("frequency", "max")).round(4).to_string())


if __name__ == "__main__":
    main()
