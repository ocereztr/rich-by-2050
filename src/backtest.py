"""The backtest: stand in 1990 (or 1998) and see whether the method worked.

"Pseudo-real-time": it uses only observations up to the start year, but from
today's revised Penn World Table, not the data people had at the time.
"""

import math

import numpy as np
import pandas as pd

import solow
from load_data import load_population
from record import (LENGTH, SHARES, build_record, frequency,
                    load_pwt_with_investment, yearly_growth)

MULTIPLES = [1.5, 2, 3]


def growth_between(pwt, first, last):
    """Yearly log growth of GDP per capita for every country."""
    income = pwt.assign(y=np.log(pwt["rgdpna"] / pwt["pop"]))
    income = income.pivot(index="iso", columns="year", values="y")
    return (income[last] - income[first]) / (last - first)


def trend_population(population, iso, start):
    """Carry on the last 10 years' growth: nobody in 1990 knew the future."""
    people = population[population["iso"] == iso].set_index("year")
    levels = people[["total", "working_age"]]
    growth = (levels.loc[start] / levels.loc[start - 10]) ** (1 / 10)
    years = range(start, start + LENGTH + 1)
    rows = [{"iso": iso, "year": year,
             "total": people.loc[start, "total"] * growth["total"] ** t,
             "working_age": people.loc[start, "working_age"]
             * growth["working_age"] ** t} for t, year in enumerate(years)]
    history = people.loc[:start - 1].reset_index()
    return pd.concat([history, pd.DataFrame(rows)])


def back_to_average(pwt, unflagged, start):
    """Growth regresses to the mean: returns predicted growth and its error."""
    before = growth_between(pwt, start - 20, start - 10)
    recent = growth_between(pwt, start - 10, start)
    both = pd.DataFrame({"x": before, "y": recent}).dropna()
    both = both[both.index.isin(unflagged)]
    slope = both["x"].cov(both["y"]) / both["x"].var()
    constant = both["y"].mean() - slope * both["x"].mean()
    errors = both["y"] - constant - slope * both["x"]
    spread = math.sqrt((errors ** 2).sum() / (len(both) - 2))
    print(f"  Back to average: next decade = {constant:.4f} + {slope:.3f} * last "
          f"decade, error spread {spread:.4f}, {len(both)} countries")
    return constant + slope * recent, spread


def chance_above(needed, predicted, spread):
    """Probability that a normal variable exceeds the growth needed."""
    return 0.5 * math.erfc((needed - predicted) / (spread * math.sqrt(2)))


def run(pwt, population, record, start):
    """Test every unflagged country with complete data."""
    print(f"\n=== Standing in {start} ===")
    flags = pd.read_csv("data/flags.csv")
    flags = flags[flags["start"] == start].set_index("iso")
    unflagged = set(flags[~flags["flagged"]].index)
    coverage = pd.read_csv("data/coverage.csv").set_index("iso")
    usable = set(coverage[coverage[f"backtest_{start}"]].index)
    print(f"  {len(usable)} countries with data, {len(usable & unflagged)} "
          "after exclusions")

    past = record[(record["end"] <= start) & ~record["flagged"]]
    print(f"  Record known in {start}: {len(past)} periods, "
          f"{past['iso'].nunique()} countries")
    predicted, spread = back_to_average(pwt, unflagged, start)
    actual = growth_between(pwt, start, start + LENGTH)

    rows = []
    for iso in sorted(usable & unflagged):
        inputs = solow.prepare(pwt, trend_population(population, iso, start),
                               iso, start, start + LENGTH)
        path = solow.current_path(inputs)
        for multiple in MULTIPLES:
            needed = math.log(multiple) / LENGTH
            row = {"iso": iso, "country": flags.loc[iso, "country"],
                   "start": start, "multiple": multiple,
                   "reached": actual[iso] >= needed,
                   "actual_multiple": math.exp(actual[iso] * LENGTH)}
            for name, a in SHARES.items():
                tfp = solow.required_tfp_growth(inputs, path, a, multiple)
                row[f"needs_{name}"] = tfp
                row[f"share_{name}"] = frequency(
                    past, past[name] >= tfp)["frequency"]
            row["income_only"] = frequency(
                past, past["gdp_pc"] >= yearly_growth(1, multiple))["frequency"]
            row["back_to_average"] = chance_above(needed, predicted[iso], spread)
            rows.append(row)
    return pd.DataFrame(rows)


def error_table(results):
    """Average squared error of each method. Lower is better."""
    methods = ["share_tfp_30", "share_tfp_33", "share_tfp_40", "share_tfp_50",
               "income_only", "back_to_average"]
    outcome = results["reached"].astype(float)
    errors = results[methods].sub(outcome, axis=0) ** 2
    table = errors.groupby(results["multiple"]).mean()
    table.loc["all"] = errors.mean()
    table["share_reached"] = outcome.groupby(results["multiple"]).mean()
    table.loc["all", "share_reached"] = outcome.mean()
    return table


def difference_from(results, other, share="share_tfp_33"):
    """Is the gap in squared error larger than chance? One value a country."""
    outcome = results["reached"].astype(float)
    gap = (results[share] - outcome) ** 2 - (results[other] - outcome) ** 2
    by_country = gap.groupby(results["iso"]).mean()
    return by_country.mean(), by_country.std() / math.sqrt(len(by_country))


def calibration(results, share="share_tfp_33"):
    """When about x% of past cases had the growth needed, how often was the
    goal reached?"""
    edges = [-0.001, 0.05, 0.15, 0.30, 0.50, 0.70, 1]
    labels = ["0-5%", "5-15%", "15-30%", "30-50%", "50-70%", "70-100%"]
    group = pd.cut(results[share], edges, labels=labels)
    return results.groupby(group, observed=False).agg(
        cases=("reached", "size"), average_share=(share, "mean"),
        share_reached=("reached", "mean"))


def main():
    pwt = load_pwt_with_investment()
    population = load_population()
    record = build_record(pwt)
    everything = []
    for start in (1990, 1998):
        results = run(pwt, population, record, start)
        everything.append(results)
        print("\n  Average squared error (lower is better)")
        print(error_table(results).round(4).to_string())
        for other in ("income_only", "back_to_average"):
            gap, error = difference_from(results, other)
            print(f"  This method minus {other}: {gap:+.4f} "
                  f"(standard error {error:.4f})")
        print("\n  Share of past cases against share reached, a = 1/3")
        print(calibration(results).round(3).to_string())
        print("\n  Korea")
        print(results[results["iso"] == "KOR"][
            ["multiple", "needs_tfp_33", "share_tfp_33", "income_only",
             "back_to_average", "reached", "actual_multiple"]].round(3).to_string())
    pd.concat(everything).to_csv("data/backtest.csv", index=False)


if __name__ == "__main__":
    main()
