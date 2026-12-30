"""Read the raw files into simple tables. Nothing is changed or filled in."""

import json
from pathlib import Path

import pandas as pd

RAW = Path(__file__).parent / "data" / "raw"


def load_pwt(extra=()):
    """Penn World Table 11.0: one row per country and year."""
    columns = ["countrycode", "country", "year", "rgdpna", "rnna", "delta",
               "emp", "hc", "pop", *extra]
    pwt = pd.read_excel(RAW / "pwt110.xlsx", sheet_name="Data", usecols=columns)
    return pwt.rename(columns={"countrycode": "iso"})


def load_wdi(code):
    """One World Bank series: iso, year, value. Real countries only."""
    _, countries = json.loads((RAW / "wb_countries.json").read_text("utf-8"))
    real = {c["id"] for c in countries if c["region"]["value"] != "Aggregates"}
    _, rows = json.loads((RAW / f"wdi_{code}.json").read_text("utf-8"))
    table = pd.DataFrame({
        "iso": [r["countryiso3code"] for r in rows],
        "year": [int(r["date"]) for r in rows],
        "value": [r["value"] for r in rows],
    })
    return table[table["iso"].isin(real)].dropna()


def load_population():
    """UN population in thousands: total and ages 15-64, 1950-2100.

    Years after 2023 are the UN's medium projection.
    """
    columns = ["ISO3_code", "Time", "AgeGrpStart", "PopTotal"]
    un = pd.read_csv(RAW / "wpp2024_age5_medium.csv.gz", usecols=columns,
                     low_memory=False).dropna(subset=["ISO3_code"])
    un = un.rename(columns={"ISO3_code": "iso", "Time": "year"})
    working_age = un[un["AgeGrpStart"].between(15, 60)]  # 60 means ages 60-64
    keys = ["iso", "year"]
    return pd.DataFrame({
        "total": un.groupby(keys)["PopTotal"].sum(),
        "working_age": working_age.groupby(keys)["PopTotal"].sum(),
    }).reset_index()
