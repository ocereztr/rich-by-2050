"""Mark the countries to leave out of the historical record, and say why.

Every flag uses only information available at the start year of a period.
Saves data/flags.csv: one row per country and start year. No growth results
are calculated here, so the lists cannot be influenced by them.
"""

import pandas as pd

from load_data import RAW, load_population, load_pwt, load_wdi
from settings import START

START_YEARS = list(range(1950, 2000, 5)) + [1998, START]
MIN_PEOPLE = 1000        # thousands
MAX_RENTS = 15           # % of GDP, average of 10 years
MIN_WAR_YEARS = 3        # years of war in the last 10

# Hines and Rice (1994), as listed in Table 1 of CRS report R40623 (2022).
# Only places in PWT. The table's note d marks the five not on their list.
TAX_HAVENS = ["AIA", "ATG", "ABW", "BHS", "BRB", "VGB", "CYM", "DMA", "GRD",
              "MSR", "CUW", "SXM", "KNA", "LCA", "VCT", "TCA", "BLZ", "PAN",
              "HKG", "MAC", "SGP", "CYP", "IRL", "LUX", "MLT", "CHE", "MDV",
              "SYC", "BHR", "JOR", "LBN", "BMU", "LBR"]

# UCDP country names that differ from PWT's. Former states are matched to
# the country that carries their data in PWT.
WAR_NAMES = {
    "Bolivia": "BOL", "Bosnia-Herzegovina": "BIH",
    "Cambodia (Kampuchea)": "KHM", "Congo": "COG", "DR Congo (Zaire)": "COD",
    "Hyderabad": "IND", "Iran": "IRN", "Laos": "LAO",
    "Madagascar (Malagasy)": "MDG", "Myanmar (Burma)": "MMR",
    "Russia (Soviet Union)": "RUS", "Serbia (Yugoslavia)": "SRB",
    "South Korea": "KOR", "South Vietnam": "VNM",
    "Vietnam (North Vietnam)": "VNM", "South Yemen": "YEM",
    "Yemen (North Yemen)": "YEM", "Syria": "SYR", "Turkey": "TUR",
    "United States of America": "USA", "Zimbabwe (Rhodesia)": "ZWE",
}


def load_wars(names):
    """One row per country and year of war (1,000+ battle deaths)."""
    conflicts = pd.read_csv(RAW / "ucdp_conflict_v26_1.zip")
    wars = conflicts[conflicts["intensity_level"] == 2]
    to_iso = {name: iso for iso, name in names.items()} | WAR_NAMES
    rows = []
    for places, year in zip(wars["location"], wars["year"]):
        for place in places.split(","):
            rows.append([place.strip(), to_iso.get(place.strip()), year])
    wars = pd.DataFrame(rows, columns=["place", "iso", "year"])
    print("War locations not in PWT:",
          sorted(wars[wars["iso"].isna()]["place"].unique()))
    return wars.dropna().drop_duplicates(["iso", "year"])


def rent_years(start, first, last):
    """The 10 years up to the start, or the nearest 10 with data."""
    end = min(max(start, first + 9), last)
    return end - 9, end


def main():
    names = load_pwt().drop_duplicates("iso").set_index("iso")["country"]
    wars = load_wars(names)
    population = load_population()
    rents = load_wdi("NY.GDP.TOTL.RT.ZS")

    tables = []
    for start in START_YEARS:
        table = pd.DataFrame({"country": names, "start": start})
        people = population[population["year"] == start].set_index("iso")["total"]
        table["people_thousands"] = people
        first, last = rent_years(start, rents["year"].min(), rents["year"].max())
        window = rents[rents["year"].between(first, last)]
        table["rents_pct"] = window.groupby("iso")["value"].mean()
        table["rents_years"] = f"{first}-{last}"
        recent = wars[wars["year"].between(start - 9, start)]
        table["war_years"] = recent.groupby("iso")["year"].nunique()
        table["war_years"] = table["war_years"].fillna(0).astype(int)

        table["small"] = table["people_thousands"] < MIN_PEOPLE
        table["resources"] = table["rents_pct"] > MAX_RENTS
        table["tax_haven"] = table.index.isin(TAX_HAVENS)
        table["conflict"] = table["war_years"] >= MIN_WAR_YEARS
        table["flagged"] = table[["small", "resources", "tax_haven",
                                  "conflict"]].any(axis=1)
        tables.append(table)
    flags = pd.concat(tables)
    flags.to_csv("data/flags.csv", index_label="iso")
    print(flags.groupby("start")[["small", "resources", "tax_haven",
                                  "conflict", "flagged"]].sum())


if __name__ == "__main__":
    main()
