# Rich by 2050?

Several governments have official income targets for 2045 or 2050. This project works out how fast productivity would have to grow to reach them, then counts how often countries have grown that fast since 1950.

It only describes the past, so it can't tell you whether a target will be met.

**[Open the interactive map](https://ocereztr.github.io/rich-by-2050/map.html)**

The page has a world map, five government targets and a test of the method, and you can pick any of the 84 countries and change the assumptions. There is also a [two-page summary](note.pdf). To use the page offline, download `map.html` and open it in a browser.

## What it finds

I gave every country the same test: income above $14,375 per person by 2050. That is the World Bank's latest line for high income. Of the 84 countries tested, 39 need productivity growth that has almost never happened. With other assumptions, the number runs from 35 to 50.

I also looked at five official targets:

| Target | Productivity growth needed (range) | Past cases with growth this fast, out of 821 |
|---|---|---|
| Rwanda, $14,375 by 2050 | 4.6% a year (3.4–6.8%) | 5, in 3 countries |
| Indonesia, $23,000–30,300 by 2045, real prices | 4.1–5.0% a year (3.3–7.0%) | 3 to 8, in 2 to 4 countries |
| Indonesia, the same in nominal prices | 2.8–3.7% a year (2.1–5.3%) | 13 to 33, in 7 to 18 countries |
| Vietnam, $38,000 by 2050, nominal prices | 2.4% a year (1.4–3.7%) | 51, in 24 countries |
| Tanzania, $7,000 by 2050, real prices | 2.7% a year (2.0–4.1%) | 39, in 20 countries |
| Tanzania, the same in nominal prices | 1.5% a year (0.9–2.5%) | 152, in 64 countries |
| Nigeria, $33,328 by 2050, nominal prices | 6.3% a year (5.6–8.7%) | 0 |

A *past case* is one country over 25 years. *Almost never* means under 5% of past cases, with each country counting equally. Indonesia and Tanzania don't say whether their targets are in real or nominal prices, so I show both. Rwanda's plan says $12,476, the high-income line for 2015, and the page shows that version too.

To see if the method would have worked in the past, I repeated it from 1990 for 85 countries and compared the answers with their incomes in 2015. When under 5% of past cases had the growth needed, 6% of goals were reached. When 30–50% had it, 40% were.

## How it works

1. The model is a Solow growth model with human capital: `Y = B · K^a · (h · L)^(1 − a)`. Each country keeps its recent investment rate and follows the UN's population projections.
2. I run it backwards to find the growth in `B`, total factor productivity, that brings income to the target.
3. To compare that with history, I measure productivity growth over 25 years in 114 countries, starting every five years from 1950, plus 1998 to 2023. Then I count how many of those 821 cases were as fast.
4. I repeat all of it with a capital share `a` of 0.30, 1/3, 0.40 and 0.50, with and without prices rising as a country gets richer, and with other paths for investment and schooling.

The growth model itself isn't new. The World Bank's [Long Term Growth Model](https://www.worldbank.org/LTGM) (Loayza and Pennings, 2022) already runs simulations like these, and it gives the same answer for Rwanda from the same inputs. I put every country through the same test and compare the answers with history, including the check from 1990.

## Run it yourself

You need Python 3.12 or newer. The commands are for Windows PowerShell. On Mac or Linux, create the environment with `python3` and use `.venv/bin/python` instead of `.venv\Scripts\python`, and write `src/` instead of `src\`. Run every command from the project's main folder, because the scripts look for `data` there.

Set it up once. The last command downloads about 75 MB:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python src\download_data.py
```

Then run the scripts in this order, because the later ones use files saved by the earlier ones. They take about four minutes in total:

```powershell
.venv\Scripts\python src\check_data.py
.venv\Scripts\python src\flags.py
.venv\Scripts\python src\record.py
.venv\Scripts\python src\rwanda.py
.venv\Scripts\python src\promises.py
.venv\Scripts\python src\world.py
.venv\Scripts\python src\backtest.py
.venv\Scripts\python src\build_map.py
```

The World Bank revises its data, so a new download can change the results slightly. `data/sources.csv` lists the files I used, with download dates and checksums.

## Files

The code is in the `src` folder:

| File | What it does |
|---|---|
| `settings.py` | The high-income line, the start and end years, and the last year of the Penn World Table |
| `download_data.py` | Downloads the raw data and records where each file came from |
| `load_data.py` | Reads the raw files into simple tables |
| `check_data.py` | Counts which countries have all the data the model needs |
| `flags.py` | Marks the countries left out of the historical record, with the reasons |
| `solow.py` | The growth model |
| `record.py` | Productivity growth in every past case |
| `rwanda.py` | The first country, worked through in full |
| `promises.py` | The five official targets |
| `world.py` | The same test for every country |
| `backtest.py` | The test starting in 1990, and again in 1998 |
| `build_map.py` | Puts the results and each country's inputs into `map_template.html` and saves `map.html` |
| `map_template.html` | The page's text and design, with the growth model in JavaScript so it can run in the browser |

The `data` folder has the results and a few inputs. `data/targets.csv` has the exact wording, page and source of each official target. `data/plan_investment.csv` has the investment rates in the governments' own plans. No script creates these two files: the figures were copied from the original documents. `data/targets_left_out.csv` lists targets from other countries, with their sources and what was read.

As an extra, `rwanda.xlsx` is the Rwanda case as an Excel workbook, with assumptions you can change.

## Limits

- The five targets are only examples. I chose them before I had any results, and a later search found at least six more countries that fit the same rule: India, Kazakhstan, Mongolia, Nepal, Senegal and Uganda. I haven't worked out what their targets need.
- Productivity is a residual, the growth that capital, schooling and employment don't explain, so a government can't simply decide to raise it.
- The shares describe history, and the past cases overlap in time, so don't read them as probabilities.
- Investment and growth affect each other. These are scenarios, and they don't show what causes what.
- The check from 1990 only covers real income rising up to 3 times. Rwanda needs about 7.
- Countries with under 1 million people, resource rents above 15% of GDP, tax haven status or war in at least 3 of the last 10 years are tested, but their own history isn't counted. The test from 1990 covers 85 of 185 countries, and the page lists the other 100 with the reasons.
- Incomes are for 2025, but the capital, investment and schooling data end in 2023.

## Sources

- [Penn World Table 11.0](https://www.rug.nl/ggdc/productivity/pwt/): Feenstra, Inklaar and Timmer (2015), CC BY 4.0
- World Bank: World Development Indicators and income thresholds
- United Nations: World Population Prospects 2024
- UCDP/PRIO Armed Conflict Dataset 26.1
- Tax haven list: Hines and Rice (1994), as listed in Congressional Research Service report R40623
- Borders: Natural Earth, which shows who controls territory. In four places I follow the United Nations instead: Western Sahara is separate from Morocco, Crimea is part of Ukraine, Northern Cyprus is part of Cyprus and Somaliland is part of Somalia. Ceuta and Melilla, too small for these outlines, are added as dots in Spain's colour.

## Licence

The code is under the [MIT licence](LICENSE). The data keep the terms of the sources listed above.
