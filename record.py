"""The historical record: what countries achieved in every 25-year period.

Saves data/record.csv, one row per country and period, and provides the
functions that count how often a requirement was met.
"""

import numpy as np
import pandas as pd

import solow
from load_data import load_pwt

PERIOD_STARTS = list(range(1950, 2000, 5)) + [1998]
LENGTH = 25
SHARES = {"tfp_30": 0.30, "tfp_33": 1 / 3, "tfp_40": 0.40, "tfp_50": 0.50}


def yearly_growth(first, last, years=LENGTH):
    return (last / first) ** (1 / years) - 1


def one_period(pwt, start):
    """Growth and investment of every country between start and start + 25.

    Capital here is the end-of-year figure at both ends. The model uses the
    start-of-year figure, but PWT begins in 1950, so using it here would lose
    every country's first period.
    """
    end = start + LENGTH
    needed = pwt[pwt["year"].between(start, end)]
    complete = needed.dropna(subset=["rgdpna", "K_end", "delta"])
    complete = complete.groupby("iso")["year"].count() == LENGTH + 1

    columns = ["rgdpna", "K_end", "hc", "emp", "pop", "rgdpo"]
    first = pwt[pwt["year"] == start].set_index("iso")[columns]
    last = pwt[pwt["year"] == end].set_index("iso")[columns]

    table = pd.DataFrame({"start": start, "end": end}, index=first.index)
    for name, a in SHARES.items():
        B_first = first["rgdpna"] / (
            first["K_end"] ** a * (first["hc"] * first["emp"]) ** (1 - a))
        B_last = last["rgdpna"] / (
            last["K_end"] ** a * (last["hc"] * last["emp"]) ** (1 - a))
        table[name] = yearly_growth(B_first, B_last)
    table["gdp_pc"] = yearly_growth(first["rgdpna"] / first["pop"],
                                    last["rgdpna"] / last["pop"])
    during = needed[needed["year"] > start]
    table["investment"] = during.groupby("iso")["s"].mean()
    income = first["rgdpo"] / first["pop"]
    table["income_vs_us"] = income / income["USA"]
    return table[complete.reindex(table.index, fill_value=False)].dropna()


def build_record(pwt):
    """All periods, with the exclusion flags attached."""
    record = pd.concat([one_period(pwt, s) for s in PERIOD_STARTS]).reset_index()
    flags = pd.read_csv("data/flags.csv")
    return record.merge(flags[["iso", "start", "country", "flagged"]],
                        on=["iso", "start"])


def frequency(periods, met):
    """How often a requirement was met.

    met: True/False for each period. The frequency averages each country's
    own share, so countries with long data series don't dominate.
    """
    shares = met.groupby(periods["iso"]).mean()
    return {"frequency": shares.mean(), "N": int(met.sum()), "P": len(met),
            "C": periods.loc[met, "iso"].nunique(), "countries": len(shares)}


def load_pwt_with_investment():
    return solow.add_investment(load_pwt(extra=["rgdpo"]))


def main():
    record = build_record(load_pwt_with_investment())
    record.to_csv("data/record.csv", index=False)
    clean = record[~record["flagged"]]
    print(f"{len(record)} periods; {len(clean)} after exclusions, "
          f"{clean['iso'].nunique()} countries")
    print(clean[["tfp_30", "tfp_33", "tfp_40", "tfp_50", "gdp_pc", "investment"]]
          .describe(percentiles=[.1, .25, .5, .75, .9, .95]).round(4))
    print("\nHow often was TFP growth at least this high (a = 1/3)?")
    for level in np.arange(0, 0.051, 0.005):
        f = frequency(clean, clean["tfp_33"] >= level)
        print(f"  {level:.1%}: {f['frequency']:6.1%}   {f['N']} of {f['P']} "
              f"periods, {f['C']} countries")


if __name__ == "__main__":
    main()
