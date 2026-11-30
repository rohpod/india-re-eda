"""Shared helpers for the india-re-eda notebooks.

Every notebook does `from src.utils import *` after moving to the repo root,
so paths here are relative to the repository root.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------- paths
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
WEATHER_RAW = RAW / "weather"
EXTERNAL = ROOT / "data" / "external"
PROCESSED = ROOT / "data" / "processed"
FIGURES = ROOT / "figures"

EMBER_MONTHLY = RAW / "india_monthly_full_release_long_format.csv"
EMBER_YEARLY = RAW / "india_yearly_full_release_long_format.csv"
WEATHER_SITES = EXTERNAL / "weather_sites.csv"

# ---------------------------------------------------------------- constants
# Ember fuel-level variables (Subcategory == "Fuel"). Everything else is an aggregate.
FUELS = ["Coal", "Gas", "Other Fossil", "Nuclear", "Hydro",
         "Bioenergy", "Wind", "Solar", "Other Renewables"]
RENEWABLE_FUELS = ["Hydro", "Bioenergy", "Wind", "Solar", "Other Renewables"]
FOSSIL_FUELS = ["Coal", "Gas", "Other Fossil"]

# Units that change between Ember releases are standardised here.
STATE_NAME_MAP = {
    "Andaman and Nicobar": "Andaman and Nicobar Islands",
    "Dadra and Nagar Haveli and Daman and Diu": "Dadra & Nagar Haveli and Daman & Diu",
    "Jammu and Kashmir": "Jammu & Kashmir and Ladakh",
    "Ladakh": "Jammu & Kashmir and Ladakh",   # Ladakh split out from J&K in Jul 2021
    "India Total": "India",
}
NATIONAL = "India"
# "Others" is an Ember residual bucket (central-sector / unallocated) that stops in Aug 2022.
NON_STATE_BUCKETS = ["Others"]

SEASONS = {12: "Winter", 1: "Winter", 2: "Winter",
           3: "Summer", 4: "Summer", 5: "Summer",
           6: "Monsoon", 7: "Monsoon", 8: "Monsoon", 9: "Monsoon",
           10: "Post-monsoon", 11: "Post-monsoon"}
SEASON_ORDER = ["Winter", "Summer", "Monsoon", "Post-monsoon"]


# ---------------------------------------------------------------- loaders
def load_ember(path: Path | str = EMBER_MONTHLY) -> pd.DataFrame:
    """Read an Ember long-format CSV exactly as downloaded (no cleaning)."""
    return pd.read_csv(path)


def load_weather_raw(path: Path | str) -> pd.DataFrame:
    """Read one Open-Meteo CSV. The first 3 lines are site metadata."""
    df = pd.read_csv(path, skiprows=3)
    df.columns = ["date", "radiation_mj_m2", "sunshine_s", "wind_max_kmh",
                  "temp_mean_c", "precip_mm"]
    df["date"] = pd.to_datetime(df["date"])
    return df


def standardise_state(s: pd.Series) -> pd.Series:
    return s.str.strip().replace(STATE_NAME_MAP)


# ---------------------------------------------------------------- features
def hours_in_month(dates) -> pd.Series:
    d = pd.to_datetime(pd.Series(dates))
    return d.dt.days_in_month.astype(float) * 24.0


def capacity_factor(gen_gwh, cap_mw, dates) -> pd.Series:
    """Capacity factor (%) = generation / (capacity x hours in month).

    gen in GWh -> MWh (x1000). Returns NaN where capacity is 0 or missing.
    """
    gen = pd.Series(gen_gwh, dtype=float).reset_index(drop=True)
    cap = pd.Series(cap_mw, dtype=float).reset_index(drop=True).replace(0, np.nan)
    hrs = hours_in_month(dates).reset_index(drop=True)
    return (gen * 1000.0 / (cap * hrs) * 100.0).values


def season_of(month) -> pd.Series:
    return pd.Series(month).map(SEASONS)


def cagr(first: float, last: float, years: float) -> float:
    """Compound annual growth rate in %."""
    if first is None or first <= 0 or years <= 0:
        return np.nan
    return ((last / first) ** (1.0 / years) - 1.0) * 100.0


def hhi(values) -> float:
    """Herfindahl-Hirschman Index on shares in % (0-10,000)."""
    v = np.asarray(values, dtype=float)
    v = v[~np.isnan(v)]
    if v.sum() == 0:
        return np.nan
    shares = v / v.sum() * 100.0
    return float((shares ** 2).sum())


def iqr_flags(s: pd.Series, k: float = 1.5) -> pd.Series:
    q1, q3 = s.quantile([0.25, 0.75])
    iqr = q3 - q1
    return (s < q1 - k * iqr) | (s > q3 + k * iqr)


# ---------------------------------------------------------------- figures
def savefig(fig, name: str, dpi: int = 200) -> Path:
    """Save a matplotlib figure to figures/<name>.png (name like 'fig_03_01_cf_hist')."""
    FIGURES.mkdir(parents=True, exist_ok=True)
    out = FIGURES / f"{name}.png"
    fig.savefig(out, dpi=dpi, bbox_inches="tight")
    return out


def set_style():
    import matplotlib.pyplot as plt
    import seaborn as sns
    sns.set_theme(style="whitegrid", context="notebook")
    plt.rcParams.update({"figure.figsize": (10, 5), "axes.titleweight": "bold"})


# ---------------------------------------------------------------- Q3 (shared by notebooks 04, 06 and the website)
# Which weather anomaly is paired with which capacity-factor anomaly.
Q3_PAIRS = [
    ("solar", "cf_solar_anom", "radiation_sum_anom", "Solar radiation"),
    ("solar", "cf_solar_anom", "sunshine_h_sum_anom", "Sunshine hours"),
    ("solar", "cf_solar_anom", "precip_sum_anom", "Rainfall"),
    ("wind", "cf_wind_anom", "wind_mean_anom", "Wind speed"),
    ("wind", "cf_wind_anom", "precip_sum_anom", "Rainfall"),
]
Q3_MIN_CAPACITY_MW = 500  # a state needs this much of the source (latest month) to be analysed


def q3_correlations(merged: pd.DataFrame, n_boot: int = 2000, seed: int = 42) -> pd.DataFrame:
    """Pearson and Spearman correlation of capacity-factor anomalies with weather anomalies.

    One row per (state, source, weather variable). Spearman is the headline measure
    (capacity factors are not normally distributed, see notebook 06). The 95% CI is a
    percentile bootstrap of the Spearman coefficient (resampling months with replacement).
    """
    from scipy import stats

    rng = np.random.default_rng(seed)
    latest = merged[merged["date"] == merged["date"].max()].set_index("state")
    rows = []
    for state, g in merged.groupby("state"):
        for source, ycol, xcol, label in Q3_PAIRS:
            if latest.loc[state, f"cap_{source}"] < Q3_MIN_CAPACITY_MW:
                continue
            d = g[[xcol, ycol]].dropna()
            x, y = d[xcol].to_numpy(), d[ycol].to_numpy()
            n = len(d)
            r_p, p_p = stats.pearsonr(x, y)
            r_s, p_s = stats.spearmanr(x, y)
            boots = np.empty(n_boot)
            for i in range(n_boot):
                idx = rng.integers(0, n, n)
                boots[i] = stats.spearmanr(x[idx], y[idx])[0]
            lo, hi = np.nanpercentile(boots, [2.5, 97.5])
            rows.append({"state": state, "source": source, "weather": label,
                         "x": xcol, "y": ycol, "n": n,
                         "pearson_r": r_p, "pearson_p": p_p,
                         "spearman_r": r_s, "spearman_p": p_s,
                         "ci_low": lo, "ci_high": hi})
    return pd.DataFrame(rows)
