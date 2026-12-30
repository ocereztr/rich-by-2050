"""The Solow model: Y = B * K^a * (h * L)^(1-a), run forwards and backwards.

B is TFP, K capital at the START of the year, h human capital per worker,
L employment. Capital: K(t+1) = (1 - d) * K(t) + s(t) * Y(t).
"""

import numpy as np
import pandas as pd

from load_data import RAW


def add_investment(pwt):
    """Add capital in GDP prices, start-of-year capital and investment rates.

    PWT values capital and GDP at different price levels. Multiplying capital
    by pl_n / pl_gdpo (2021, the base year) puts both in the same prices.
    PWT capital is measured at the END of the year, so the start-of-year
    figure is last year's.
    """
    prices = pd.read_excel(RAW / "pwt110.xlsx", sheet_name="Data",
                           usecols=["countrycode", "year", "pl_n", "pl_gdpo"])
    prices = prices[prices["year"] == 2021].set_index("countrycode")
    factor = prices["pl_n"] / prices["pl_gdpo"]

    pwt = pwt.sort_values(["iso", "year"]).copy()
    pwt["K_end"] = pwt["rnna"] * pwt["iso"].map(factor)
    pwt["K_start"] = pwt.groupby("iso")["K_end"].shift(1)
    investment = pwt["K_end"] - (1 - pwt["delta"]) * pwt["K_start"]
    pwt["s"] = investment / pwt["rgdpna"]
    return pwt


def prepare(pwt, population, iso, start, end, h_cap=0.01):
    """Collect one country's inputs. h_cap=None means no upper limit.

    If the start year is after the last PWT year, capital per unit of GDP,
    depreciation, investment and human capital come from the last PWT year.
    """
    data = pwt[pwt["iso"] == iso].set_index("year")
    base = min(start, data.index.max())
    people = population[population["iso"] == iso].set_index("year")
    people = people.loc[start:end]

    h_growth = (data.loc[base, "hc"] / data.loc[base - 20, "hc"]) ** (1 / 20) - 1
    h_growth = max(h_growth, 0)
    if h_cap is not None:
        h_growth = min(h_growth, h_cap)

    return {
        "Y": data.loc[base, "rgdpna"],
        "K": data.loc[base, "K_start"],
        "d": data.loc[base, "delta"],
        "s": data.loc[base - 9:base, "s"].mean(),
        "h_growth": h_growth,
        # Levels relative to the start year are enough: only growth matters.
        "L": (people["working_age"] / people["working_age"].iloc[0]).tolist(),
        "N": (people["total"] / people["total"].iloc[0]).tolist(),
    }


def current_path(inputs):
    """Investment stays at the country's own rate."""
    return [inputs["s"]] * len(inputs["L"])


def stretch_path(inputs, p75, phase_in=10):
    """Investment rises in equal steps to p75 over 10 years (never falls)."""
    own = inputs["s"]
    goal = max(own, p75)
    return [own + (goal - own) * min(t / phase_in, 1)
            for t in range(len(inputs["L"]))]


def plan_path(inputs, start, milestones):
    """Investment moves in a straight line from the country's own rate to
    each milestone in the government's plan, e.g. {2035: 0.324, 2050: 0.352}.
    If the plan gives a rate for the start year itself, that one is used."""
    years = range(start, start + len(inputs["L"]))
    known = {start: inputs["s"], **milestones}
    return [float(np.interp(y, list(known), list(known.values())))
            for y in years]


def run_forwards(inputs, s_path, a, tfp_growth):
    """Run the model forwards. Return final GDP and final capital."""
    Y0, K = inputs["Y"], inputs["K"]
    B0 = Y0 / K ** a                      # h and L both start at 1
    Y = Y0
    for t in range(1, len(inputs["L"])):
        K = (1 - inputs["d"]) * K + s_path[t - 1] * Y
        B = B0 * (1 + tfp_growth) ** t
        h = (1 + inputs["h_growth"]) ** t
        Y = B * K ** a * (h * inputs["L"][t]) ** (1 - a)
    return Y, K


def income_multiple(inputs, s_path, a, tfp_growth):
    """Final / initial GDP per capita."""
    Y, _ = run_forwards(inputs, s_path, a, tfp_growth)
    return (Y / inputs["Y"]) / inputs["N"][-1]


def growth_split(inputs, s_path, a, tfp_growth):
    """Where the growth of GDP per capita comes from, in points a year.

    Capital and employment are per person, so the four parts add up exactly.
    Part of the capital share is itself a result of TFP growth: higher income
    means more investment.
    """
    _, K = run_forwards(inputs, s_path, a, tfp_growth)
    years = len(inputs["L"]) - 1
    people = np.log(inputs["N"][-1])
    return {
        "capital": a * (np.log(K / inputs["K"]) - people) / years,
        "human_capital": (1 - a) * np.log(1 + inputs["h_growth"]),
        "employment": (1 - a) * (np.log(inputs["L"][-1]) - people) / years,
        "tfp": np.log(1 + tfp_growth),
    }


def required_tfp_growth(inputs, s_path, a, multiple):
    """Run the model backwards: halve the search interval until it is tiny."""
    low, high = -0.10, 0.30
    for _ in range(60):
        middle = (low + high) / 2
        if income_multiple(inputs, s_path, a, middle) < multiple:
            low = middle
        else:
            high = middle
    return middle


def steady_state_ratio(inputs, a, g=0.015):
    """Diagnostic only: y*/y, the income growth left from capital alone."""
    years = len(inputs["L"]) - 1
    n = inputs["L"][-1] ** (1 / years) - 1
    capital_output = inputs["K"] / inputs["Y"]
    return ((inputs["s"] / (n + g + inputs["d"])) / capital_output) ** (a / (1 - a))
