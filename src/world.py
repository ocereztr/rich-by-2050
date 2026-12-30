"""The same test for every country: reach the latest high-income line
(GNI per person, real prices) by 2050. The line is in settings.py.

Saves data/world_results.csv: one row per country and combination of
assumptions. Countries already above the threshold are not tested.
"""

import numpy as np
import pandas as pd

import solow
from load_data import load_population, load_wdi
from promises import SERIES, similar_income
from record import SHARES, frequency, load_pwt_with_investment
from settings import END, HIGH_INCOME_LINE, START
from rwanda import income_slope, investment_p75, unflagged_countries


def count(periods, met, label):
    """The frequency and raw counts, with a label in front of each name."""
    result = frequency(periods, met)
    return {f"{label}_{key}": result[key] for key in ("frequency", "N", "P", "C")}


def test_country(iso, income, slope, p75, pwt, population, record):
    """Every combination of assumptions for one country."""
    rows = []
    near = similar_income(record, pwt, iso).reset_index(drop=True)
    for cap_label, cap in [("1% cap", 0.01), ("no cap", None)]:
        inputs = solow.prepare(pwt, population, iso, START, END, cap)
        paths = {"current": solow.current_path(inputs),
                 "stretch": solow.stretch_path(inputs, p75)}
        for method, power in [("main (e)", slope), ("e=1", 1)]:
            M = (HIGH_INCOME_LINE / income) ** power
            growth = M ** (1 / (END - START)) - 1
            for scenario, path in paths.items():
                invest = np.mean(path[:-1])
                for name, a in SHARES.items():
                    tfp = solow.required_tfp_growth(inputs, path, a, M)
                    row = {"iso": iso, "gni": income, "method": method,
                           "human_capital": cap_label, "investment": scenario,
                           "a": round(a, 2), "M": M, "gdp_pc_growth": growth,
                           "average_investment": invest, "tfp_growth": tfp}
                    for label, data in [("all", record), ("near", near)]:
                        met = data[name] >= tfp
                        if scenario == "stretch":  # both together
                            met = met & (data["investment"] >= invest)
                        row |= count(data, met, label)
                    row |= count(record, record["gdp_pc"] >= growth, "gdp_pc")
                    rows.append(row)
    return rows


def main():
    pwt = load_pwt_with_investment()
    population = load_population()
    record = pd.read_csv("data/record.csv")
    record = record[~record["flagged"]].reset_index(drop=True)
    slope = income_slope(unflagged_countries(), SERIES["GNI"])[0]
    p75 = investment_p75()

    gni = load_wdi(SERIES["GNI"])
    gni = gni[gni["year"] == START].set_index("iso")["value"]
    coverage = pd.read_csv("data/coverage.csv").set_index("iso")
    usable = coverage[coverage["model_today"]].index
    to_test = [iso for iso in usable if iso in gni and gni[iso] <= HIGH_INCOME_LINE]

    rows = []
    for iso in to_test:
        rows += test_country(iso, gni[iso], slope, p75, pwt, population, record)
    results = pd.DataFrame(rows)
    results.to_csv("data/world_results.csv", index=False)

    main_case = results[(results["method"] == "main (e)") & (results["a"] == 0.33)
                        & (results["human_capital"] == "1% cap")
                        & (results["investment"] == "current")]
    print(f"GNI slope e = {slope:.4f}; {(gni > HIGH_INCOME_LINE).sum()} countries already "
          f"above; {len(to_test)} tested")
    bands = pd.cut(main_case["all_frequency"], [-1, .05, .15, .3, .5, .7, 1],
                   right=False)
    print(bands.value_counts(sort=False))
    print(main_case.sort_values("all_frequency")[
        ["iso", "gni", "M", "average_investment", "tfp_growth",
         "all_frequency", "all_N", "all_C", "gdp_pc_frequency"]
    ].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
