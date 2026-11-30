# Sun, Wind & States: Weather and India's Renewable Growth

Exploratory data analysis of solar and wind power across Indian states, 2019–2025, and of how strongly weather is associated with their output.
AAT project for **23CS5PCDEV Data Exploration and Visualization**, B.M.S. College of Engineering, Bengaluru (AY 2026–27).

**Live dashboard:** https://rohpod.github.io/india-re-eda/

## Problem statement
How have solar and wind generation grown across Indian states since 2019? Why does renewable generation lag installed capacity? And how strongly are sunshine, wind and monsoon rainfall associated with that gap, state by state?

| # | Question | Notebook |
|---|----------|----------|
| Q1 | How fast have solar and wind capacity and generation grown, nationally and by state? How has the renewable share changed? | 05 |
| Q2 | When in the year do solar and wind peak? How large is the gap between capacity share and generation share? | 03, 05 |
| Q3 | How strongly are capacity factors associated with radiation, sunshine, wind speed and rainfall, and does this differ by state? | 04, 06 |
| Q4 | Which states lead and lag the transition, and how concentrated is renewable capacity? | 04, 06 |

## Data
| Source | What | Licence | Accessed |
|--------|------|---------|----------|
| [Ember: India electricity data](https://ember-energy.org/data/india-electricity-data) ([monthly CSV](https://files.ember-energy.org/public-downloads/india_monthly_full_release_long_format.csv), [yearly CSV](https://files.ember-energy.org/public-downloads/india_yearly_full_release_long_format.csv), [methodology](https://files.ember-energy.org/public-downloads/ember_subnational_data_methodology.pdf)) | State-level monthly generation (GWh), capacity (MW), emissions and CO2 intensity by fuel, Jan 2019 – Nov 2025 | CC BY 4.0 | 2026-12-01 |
| [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) (ERA5 reanalysis) | Daily radiation, sunshine, wind speed, temperature and precipitation at one renewable-hub site in each of 8 states | CC BY 4.0 | 2026-12-01 |
| [Ember: global monthly generation](https://files.ember-energy.org/public-downloads/generation/outputs/release_generation_monthly_global.csv) | Country-level context (documented, not analysed) | CC BY 4.0 | 2026-12-01 |

The weather sites are in [`data/external/weather_sites.csv`](data/external/weather_sites.csv). Column definitions are in [`data/data_dictionary.md`](data/data_dictionary.md), and every cleaning step, with row counts, is in [`data/cleaning_log.md`](data/cleaning_log.md).

## Notebooks
Run them in order. Each one runs top to bottom in a fresh Colab runtime: the first cell clones this repo and installs `requirements.txt`.

| Notebook | Purpose | Colab |
|----------|---------|-------|
| [01_data_acquisition](notebooks/01_data_acquisition.ipynb) | Fetch raw data, first look, data dictionary | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/rohpod/india-re-eda/blob/main/notebooks/01_data_acquisition.ipynb) |
| [02_cleaning_preparation](notebooks/02_cleaning_preparation.ipynb) | Cleaning, validation, features, merge → `data/processed/` | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/rohpod/india-re-eda/blob/main/notebooks/02_cleaning_preparation.ipynb) |
| [03_univariate_descriptive](notebooks/03_univariate_descriptive.ipynb) | Descriptive statistics, single-variable distributions | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/rohpod/india-re-eda/blob/main/notebooks/03_univariate_descriptive.ipynb) |
| [04_bivariate_multivariate](notebooks/04_bivariate_multivariate.ipynb) | Weather vs capacity factor (Q3), state rankings and concentration (Q4) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/rohpod/india-re-eda/blob/main/notebooks/04_bivariate_multivariate.ipynb) |
| [05_time_series_seasonality](notebooks/05_time_series_seasonality.ipynb) | Growth, CAGR, seasonality, decomposition (Q1, Q2) | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/rohpod/india-re-eda/blob/main/notebooks/05_time_series_seasonality.ipynb) |
| [06_distributions_uncertainty](notebooks/06_distributions_uncertainty.ipynb) | Histogram/KDE/ECDF/Q-Q, bootstrap CIs, proportions | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/rohpod/india-re-eda/blob/main/notebooks/06_distributions_uncertainty.ipynb) |

Figures are saved to [`figures/`](figures/) as `fig_<notebook>_<index>_<name>.png` at 200 dpi.

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt jupyter
python src/fetch_data.py        # downloads anything missing from data/raw/
jupyter notebook notebooks/     # run 01 → 06 in order
python src/build_site.py        # regenerates docs/index.html
```

## Repository layout
```
data/raw/            untouched downloads (+ _manifest.json with URLs, sizes, sha256)
data/external/       weather_sites.csv
data/processed/      outputs of notebook 02
notebooks/           01–06
src/fetch_data.py    downloads Ember files and Open-Meteo weather
src/utils.py         paths, state-name map, capacity factor, CAGR, HHI, Q3 correlations
src/build_site.py    builds the static Plotly dashboard in docs/
docs/                GitHub Pages site
figures/             numbered PNGs for the report and slides
report/              final report and slide decks
```

## Method in one paragraph
Raw generation grows every month because more panels and turbines are installed, so we analyse the **capacity factor**: generation ÷ (capacity × hours in the month). To compare weather with output we use **anomalies**, which are each value minus that state's average for the same calendar month, so the normal seasonal cycle does not create a spurious correlation. Associations are measured with **Spearman's ρ**, chosen because Q-Q plots and Shapiro–Wilk tests show the data is not normal, with **95% bootstrap confidence intervals**. These are associations, not causal effects.

## Deploying the dashboard
Settings → Pages → Source: *Deploy from a branch*, branch `main`, folder `/docs`. After changing the data, re-run `python src/build_site.py` and push.

## Attribution
Data: Ember (CC BY 4.0); weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0), based on ERA5 reanalysis (Copernicus Climate Change Service).
