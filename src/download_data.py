"""Download the raw data and log where each file came from.

Files go into data/raw and are never edited afterwards. A file that is already
there is skipped, so running this script twice is safe. To refresh a file,
delete it first.
"""

import csv
import hashlib
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

RAW = Path("data/raw")
LOG = Path("data/sources.csv")

PWT = "https://dataverse.nl/api/access/datafile/"
UN = ("https://population.un.org/wpp/assets/Excel%20Files/"
      "1_Indicator%20(Standard)/CSV_FILES/")
WB = "https://api.worldbank.org/v2/"

WDI_SERIES = [
    "NY.GNP.PCAP.CD",     # GNI per capita, Atlas method, current US$
    "NY.GDP.PCAP.CD",     # GDP per capita, current US$
    "NY.GDP.PCAP.PP.CD",  # GDP per capita, PPP, current international $
    "NY.GDP.PCAP.PP.KD",  # GDP per capita, PPP, constant 2021 international $
    "NY.GDP.TOTL.RT.ZS",  # total natural resources rents, % of GDP
    "NE.GDI.FTOT.ZS",     # gross fixed capital formation, % of GDP
    "NE.GDI.TOTL.ZS",     # gross capital formation, % of GDP
]

# file name -> address
FILES = {
    "pwt110.xlsx": PWT + "554105",
    "pwt110_na_data.xlsx": PWT + "554022",
    "pwt110_capital_detail.xlsx": PWT + "554029",
    "pwt110_user_guide.pdf": PWT + "554025",
    "pwt110_whatsnew.pdf": PWT + "554031",
    "wpp2024_age5_medium.csv.gz": UN + "WPP2024_PopulationByAge5GroupSex_Medium.csv.gz",
    "wb_income_thresholds.xlsx": "https://ddh-openapi.worldbank.org/resources/DR0095334/download",
    "ucdp_conflict_v26_1.zip": "https://ucdp.uu.se/downloads/ucdpprio/ucdp-prio-acd-261-csv.zip",
    "ucdp_conflict_codebook.pdf": "https://ucdp.uu.se/downloads/ucdpprio/ucdp-prio-acd-261.pdf",
    "crs_tax_havens_2022.html": ("https://www.everycrsreport.com/files/2022-01-06_"
                                 "R40623_04b999a49144d3756d765de63489d1e6e36752b2.html"),
    "natural_earth_110m.geojson": ("https://raw.githubusercontent.com/nvkelso/"
                                   "natural-earth-vector/v5.1.2/geojson/"
                                   "ne_110m_admin_0_countries.geojson"),
    "wb_countries.json": WB + "country?format=json&per_page=400",
}
for code in WDI_SERIES:
    FILES[f"wdi_{code}.json"] = (
        WB + f"country/all/indicator/{code}?format=json&per_page=30000")


def fetch(url, tries=4):
    """Download one address, retrying if the server is slow or drops out."""
    # One World Bank server refuses Python's default client name.
    request = urllib.request.Request(url, headers={"User-Agent": "data-downloader/1.0"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(request, timeout=20) as reply:
                return reply.read()
        except OSError as error:
            refused = getattr(error, "code", None) in (401, 403, 404)
            if refused or attempt == tries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def check(name, content):
    """Stop if the server sent an error page or only part of the data."""
    if name.endswith(".json"):
        info, rows = json.loads(content)
        if info["pages"] != 1 or len(rows) != int(info["total"]):
            raise ValueError(f"{name}: incomplete reply")
    starts = {".xlsx": b"PK", ".zip": b"PK", ".gz": b"\x1f\x8b", ".pdf": b"%PDF"}
    if name.endswith(".html") and b"Tax Haven" not in content:
        raise ValueError(f"{name}: not the expected page")
    expected = starts.get(Path(name).suffix, b"")
    if not content.startswith(expected):
        raise ValueError(f"{name}: not the expected file type")


def download(name):
    """Save one file, unless it is already there. Return an error message or None."""
    path = RAW / name
    if path.exists():
        return None
    try:
        content = fetch(FILES[name])
        check(name, content)
    except (OSError, ValueError) as error:
        return f"{name}: {error}"
    path.write_bytes(content)
    return None


def write_log():
    """List every raw file with its source, download date and checksum."""
    rows = []
    for name, url in FILES.items():
        path = RAW / name
        if path.exists():
            content = path.read_bytes()
            day = date.fromtimestamp(path.stat().st_mtime).isoformat()
            rows.append([name, url, day, len(content),
                         hashlib.sha256(content).hexdigest()])
    with open(LOG, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["file", "url", "downloaded", "bytes", "sha256"])
        writer.writerows(rows)
    return len(rows)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        errors = [e for e in pool.map(download, FILES) if e]
    print(f"{write_log()} of {len(FILES)} files present, see {LOG}")
    if errors:
        raise SystemExit("FAILED:\n" + "\n".join(errors))


if __name__ == "__main__":
    main()
