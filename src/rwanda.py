"""The first country: what TFP growth would Rwanda's 2050 target require?

Runs every combination of assumptions and saves data/rwanda_results.csv.
"""

import numpy as np
import pandas as pd

import solow
from load_data import load_population, load_pwt, load_wdi
from settings import END, HIGH_INCOME_LINE, START

TARGETS = {"high-income line": HIGH_INCOME_LINE, "original figure": 12476}


def unflagged_countries():
    """Countries with none of the four exclusion flags in the start year."""
    flags = pd.read_csv("data/flags.csv")
    return set(flags[(flags["start"] == START) & ~flags["flagged"]]["iso"])


def income_slope(sample, dollar_series="NY.GDP.PCAP.CD"):
    """Regress log PPP income on log dollar income. Return e, its se and n."""
    dollars = load_wdi(dollar_series)
    ppp = load_wdi("NY.GDP.PCAP.PP.CD")
    both = dollars.merge(ppp, on=["iso", "year"], suffixes=("_usd", "_ppp"))
    both = both[(both["year"] == START) & both["iso"].isin(sample)]
    x, y = np.log(both["value_usd"]), np.log(both["value_ppp"])
    e = ((x - x.mean()) * (y - y.mean())).sum() / ((x - x.mean()) ** 2).sum()
    errors = y - y.mean() - e * (x - x.mean())
    se = np.sqrt((errors ** 2).sum() / (len(x) - 2) / ((x - x.mean()) ** 2).sum())
    return e, se, len(x)


def investment_p75():
    """75th percentile of average investment rates in the historical record."""
    record = pd.read_csv("data/record.csv")
    return record[~record["flagged"]]["investment"].quantile(0.75)


def plan_investment(iso):
    """Investment rates written in the government's plan: {year: share}."""
    plan = pd.read_csv("data/plan_investment.csv")
    plan = plan[plan["iso"] == iso]
    return dict(zip(plan["year"], plan["investment_pct_gdp"] / 100))


def main():
    pwt = solow.add_investment(load_pwt())
    population = load_population()
    sample = unflagged_countries()
    e, se, n = income_slope(sample)
    p75 = investment_p75()
    dollars = load_wdi("NY.GDP.PCAP.CD")
    income = dollars[(dollars["iso"] == "RWA")
                     & (dollars["year"] == START)]["value"].item()
    print(f"e = {e:.4f} (se {se:.4f}, {n} countries); "
          f"p75 investment = {p75:.4f}; income = ${income:,.2f}")

    rows = []
    for cap_label, cap in [("1% cap", 0.01), ("no cap", None)]:
        inputs = solow.prepare(pwt, population, "RWA", START, END, cap)
        paths = {"current": solow.current_path(inputs),
                 "stretch": solow.stretch_path(inputs, p75),
                 "plan": solow.plan_path(inputs, START, plan_investment("RWA"))}
        for a in (0.30, 1 / 3, 0.40, 0.50):
            for reading, target in TARGETS.items():
                for method, power in [("main (e)", e), ("check (e=1)", 1)]:
                    M = (target / income) ** power
                    for scenario, path in paths.items():
                        rows.append({
                            "human_capital": cap_label, "a": a,
                            "target": reading, "method": method,
                            "investment": scenario,
                            "average_investment": np.mean(path[:-1]), "M": M,
                            "gdp_pc_growth": M ** (1 / (END - START)) - 1,
                            "tfp_growth": solow.required_tfp_growth(
                                inputs, path, a, M),
                            "steady_state_ratio": solow.steady_state_ratio(inputs, a),
                        })
    results = pd.DataFrame(rows)
    results.to_csv("data/rwanda_results.csv", index=False)
    print(results.to_string(index=False, float_format="{:.4f}".format))
    print({k: v for k, v in inputs.items() if k not in "LN"},
          "L x", round(inputs["L"][-1], 4), "N x", round(inputs["N"][-1], 4))


if __name__ == "__main__":
    main()
