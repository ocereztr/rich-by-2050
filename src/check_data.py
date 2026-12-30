"""Count the countries that have everything the model needs.

"Complete" means every input exists in every year where it is needed.
Results are printed, and saved country by country in data/coverage.csv.
"""

import pandas as pd

from load_data import load_population, load_pwt, load_wdi
from settings import END, PWT_YEAR, START

PERIOD_STARTS = list(range(1950, 2000, 5)) + [1998]
CAPITAL_INPUTS = ["rgdpna", "rnna", "delta"]


def countries_with(table, columns, years):
    """Countries that have all these columns in all these years."""
    rows = table[table["year"].isin(years)].dropna(subset=columns)
    years_found = rows.groupby("iso")["year"].nunique()
    return set(years_found[years_found == len(set(years))].index)


def model_inputs(pwt, population, start, population_years):
    """Which countries have each model input for a given start year."""
    last_10_years = range(start - 10, start + 1)
    return {
        "GDP, capital, depreciation (10 years)":
            countries_with(pwt, CAPITAL_INPUTS, last_10_years),
        "employment (start year)":
            countries_with(pwt, ["emp"], [start]),
        "human capital (start and 20 years before)":
            countries_with(pwt, ["hc"], [start - 20, start]),
        "UN population":
            countries_with(population, ["total", "working_age"], population_years),
    }


def backtest_inputs(pwt, population, start):
    """Model inputs known at the start, plus the outcome and the comparison
    method that expects growth to drift back to the average."""
    inputs = model_inputs(pwt, population, start, [start - 10, start])
    inputs["GDP per capita 25 years later (outcome)"] = countries_with(
        pwt, ["rgdpna", "pop"], [start + 25])
    inputs["GDP per capita 20 years before (back to average)"] = countries_with(
        pwt, ["rgdpna", "pop"], [start - 20, start - 10, start])
    return inputs


def report(title, inputs, everyone, names):
    """Print how many countries have each input, and who misses what."""
    complete = set.intersection(*inputs.values()) & everyone
    print(f"\n=== {title}: {len(complete)} of {len(everyone)} countries complete ===")
    for label, countries in inputs.items():
        print(f"  {len(countries & everyone):4d}  {label}")
    reasons = {}
    for iso in sorted(everyone - complete):
        missing = "; ".join(k for k, v in inputs.items() if iso not in v)
        reasons.setdefault(missing, []).append(names[iso])
    for missing, countries in sorted(reasons.items(), key=lambda x: -len(x[1])):
        print(f"  - missing {missing} [{len(countries)}]: {', '.join(countries)}")
    return complete


def count_periods(pwt, everyone):
    """For each 25-year period, countries with TFP inputs at both ends."""
    periods = {}
    for start in PERIOD_STARTS:
        ends = countries_with(pwt, ["emp", "hc", "pop"], [start, start + 25])
        capital = countries_with(pwt, CAPITAL_INPUTS, range(start, start + 26))
        periods[start] = ends & capital & everyone
    return periods


def report_periods(title, periods, last_end):
    """Print the size of the record using periods finished by last_end."""
    used = {s: c for s, c in periods.items() if s + 25 <= last_end}
    total = sum(len(c) for c in used.values())
    distinct = len(set().union(*used.values()))
    print(f"\n{title}: {total} periods, {distinct} distinct countries")
    print("  " + ", ".join(f"{s}-{s + 25}: {len(c)}" for s, c in used.items()))


def main():
    pwt = load_pwt()
    population = load_population()
    names = pwt.drop_duplicates("iso").set_index("iso")["country"]
    everyone = set(names.index)

    # Today's test: model inputs up to PWT_YEAR, dollar incomes for START
    today = model_inputs(pwt, population, PWT_YEAR, range(PWT_YEAR, END + 1))
    model_today = report(f"Model, inputs up to {PWT_YEAR}", today, everyone, names)
    dollars = {
        f"Atlas GNI per capita {START}": "NY.GNP.PCAP.CD",
        f"market GDP per capita {START}": "NY.GDP.PCAP.CD",
        f"PPP GDP per capita {START}": "NY.GDP.PCAP.PP.CD",
    }
    income = {label: countries_with(load_wdi(code), ["value"], [START])
              for label, code in dollars.items()}
    with_incomes = report(f"Model plus dollar incomes for {START}",
                          {**today, **income}, everyone, names)

    # Backtests
    back_1990 = report("Backtest, start 1990", backtest_inputs(pwt, population, 1990),
                       everyone, names)
    back_1998 = report("Backtest, start 1998", backtest_inputs(pwt, population, 1998),
                       everyone, names)

    # Historical record
    periods = count_periods(pwt, everyone)
    report_periods("Record used for today's promises", periods, PWT_YEAR)
    report_periods("Record known in 1990", periods, 1990)
    report_periods("Record known in 1998", periods, 1998)

    table = pd.DataFrame({"country": names})
    table["model_today"] = table.index.isin(model_today)
    table["model_and_incomes_today"] = table.index.isin(with_incomes)
    table["backtest_1990"] = table.index.isin(back_1990)
    table["backtest_1998"] = table.index.isin(back_1998)
    table["periods_in_record"] = [sum(i in c for c in periods.values())
                                  for i in table.index]
    table.to_csv("data/coverage.csv")


if __name__ == "__main__":
    main()
