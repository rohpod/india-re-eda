"""Build the static dashboard docs/index.html (GitHub Pages) from data/processed/*.csv.

Run from the repo root:  python src/build_site.py
Pure pandas + plotly; one HTML file, plotly.js loaded once from the CDN.
"""
import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.offline as pyo
from plotly.subplots import make_subplots
from plotly.utils import PlotlyJSONEncoder

from src.utils import PROCESSED, q3_correlations, cagr, hhi

PLOTLY_VER = pyo.get_plotlyjs_version()
DOCS = ROOT / "docs"
CONFIG = {"responsive": True, "displaylogo": False,
          "modeBarButtonsToRemove": ["lasso2d", "select2d"]}

# colour-blind-safe palette
C = {"Solar": "#E69F00", "Wind": "#0072B2", "Coal": "#4D4D4D", "Gas": "#999999",
     "Hydro": "#56B4E9", "Nuclear": "#CC79A7", "Bioenergy": "#009E73",
     "Other fossil": "#8C6D31", "Other renewables": "#7FC97F"}
TPL = dict(template="plotly_white", font=dict(family="system-ui,-apple-system,Segoe UI,Roboto,sans-serif", size=12),
           margin=dict(l=55, r=15, t=60, b=50), autosize=True, hoverlabel=dict(font_size=12))
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# ------------------------------------------------------------------ data
E = pd.read_csv(PROCESSED / "energy_state_month.csv", parse_dates=["date"])
M = pd.read_csv(PROCESSED / "analysis_merged.csv", parse_dates=["date"])
IND = E[E.state == "India"].sort_values("date").reset_index(drop=True)
ST = E[E.state != "India"]
LAST = E.date.max()
D0 = pd.Timestamp("2019-03-01")
YEARS = (LAST.year - D0.year) + (LAST.month - D0.month) / 12


def r(x, n=1):
    return None if pd.isna(x) else round(float(x), n)


def lst(s, n=1):
    return [r(v, n) for v in s]


# Wires the HTML controls above each chart to Plotly.update (replaces in-chart menus).
WIRE_JS = """<script>
document.querySelectorAll('script[id^="opt-"]').forEach(function (el) {
  var opts = JSON.parse(el.textContent), plot = el.dataset.plot;
  var ctl = document.querySelector('[data-ctl="' + el.id.slice(4) + '"]');
  function apply(i) { Plotly.update(plot, opts[i].args[0], opts[i].args[1]); }
  if (ctl.tagName === 'SELECT') {
    ctl.addEventListener('change', function () { apply(+ctl.value); });
  } else {
    ctl.querySelectorAll('button').forEach(function (b) {
      b.addEventListener('click', function () {
        ctl.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); });
        apply(+b.dataset.i);
      });
    });
  }
});
</script>
"""


def controls(fig, div_id, label):
    """Turn the figure's Plotly updatemenus into ordinary HTML controls.

    The menus are removed from the chart itself, so nothing is drawn on top of the
    plot. A dropdown menu becomes a <select>; a row of buttons becomes a toggle
    group. Each option carries the same Plotly.update() arguments the in-chart
    menu used, so behaviour is unchanged.
    """
    menus = list(fig.layout.updatemenus or [])
    fig.layout.updatemenus = []
    parts = []
    for m, menu in enumerate(menus):
        opts = [{"label": b.label, "args": list(b.args) + [{}] * (2 - len(b.args))} for b in menu.buttons]
        data = json.dumps(opts, cls=PlotlyJSONEncoder).replace("</", "<\\/")
        key = f"{div_id}-{m}"
        if menu.type == "buttons":
            btns = "".join(f'<button type="button" data-i="{i}" aria-pressed="{str(i == 0).lower()}">{escape(o["label"])}</button>'
                           for i, o in enumerate(opts))
            widget = f'<div class="seg" role="group" aria-label="{escape(label)}" data-ctl="{key}">{btns}</div>'
        else:
            items = "".join(f'<option value="{i}">{escape(o["label"])}</option>' for i, o in enumerate(opts))
            widget = (f'<label class="sel"><span>{escape(label)}</span>'
                      f'<select data-ctl="{key}">{items}</select></label>')
        parts.append(f'{widget}<script type="application/json" id="opt-{key}" data-plot="{div_id}">{data}</script>')
    return f'<div class="ctrls">{"".join(parts)}</div>' if parts else ""


def html(fig, div_id, height=450, label="Show"):
    """Apply the shared style and return the chart's HTML (controls first, then the chart).

    Margins a chart sets itself are kept; only missing sides fall back to TPL.
    """
    bar = controls(fig, div_id, label)
    own = fig.layout.margin
    margin = {k: (getattr(own, k) if getattr(own, k) is not None else v) for k, v in TPL["margin"].items()}
    fig.update_layout(height=height, **{k: v for k, v in TPL.items() if k != "margin"}, margin=margin)
    return bar + fig.to_html(full_html=False, include_plotlyjs=False, config=CONFIG, div_id=div_id,
                             default_height=f"{height}px", default_width="100%")


# ------------------------------------------------------------------ KPIs
a, b = IND[IND.date == D0].iloc[0], IND[IND.date == LAST].iloc[0]
cagr_s = cagr(a.cap_solar, b.cap_solar, YEARS)
cagr_w = cagr(a.cap_wind, b.cap_wind, YEARS)
y24 = IND[IND.year == 2024]
gen_share24 = (y24.gen_solar.sum() + y24.gen_wind.sum()) / y24.gen_total.sum() * 100
cap_share24 = IND[IND.date == "2024-12-01"].iloc[0].ws_share_cap
gap_pp = cap_share24 - gen_share24

Q3 = q3_correlations(M, n_boot=2000, seed=42)
primary = Q3[((Q3.source == "solar") & (Q3.weather == "Solar radiation")) |
             ((Q3.source == "wind") & (Q3.weather == "Wind speed"))]
top = primary.loc[primary.spearman_r.idxmax()]

KPI = [
    ("Solar capacity", f"{b.cap_solar:,.0f} MW", f"{LAST:%Y-%m}; {a.cap_solar:,.0f} MW in 2019-03"),
    ("Wind capacity", f"{b.cap_wind:,.0f} MW", f"{LAST:%Y-%m}; {a.cap_wind:,.0f} MW in 2019-03"),
    ("Solar capacity CAGR", f"{cagr_s:.1f}% / yr", f"2019-03 to {LAST:%Y-%m} ({YEARS:.1f} yrs)"),
    ("Wind capacity CAGR", f"{cagr_w:.1f}% / yr", f"2019-03 to {LAST:%Y-%m} ({YEARS:.1f} yrs)"),
    ("Wind+solar: capacity vs generation", f"{cap_share24:.1f}% vs {gen_share24:.1f}%",
     f"2024: a {gap_pp:.1f} pp gap (capacity share at Dec 2024; generation share for the full year)"),
    ("Most weather-sensitive state", f"{top.state}",
     f"Spearman ρ = {top.spearman_r:.2f} ({top.source}, {top.weather.lower()})"),
]

# ------------------------------------------------------------------ Q1
latest = E[E.date == LAST]
top12 = (latest[latest.state != "India"].assign(ws=lambda d: d.cap_solar + d.cap_wind)
         .nlargest(12, "ws").state.tolist())
ents = ["India"] + top12
SRC = ["Solar", "Wind", "Hydro", "Coal", "Gas", "Nuclear", "Bioenergy"]
fig1 = make_subplots(rows=2, cols=1, vertical_spacing=0.16,
                     subplot_titles=("Installed capacity by source", "Electricity generation by source"))
for ei, ent in enumerate(ents):
    d = E[E.state == ent].sort_values("date")
    dates = d.date.dt.strftime("%Y-%m").tolist()
    for row, pre, unit, lab in ((1, "cap_", "MW", "capacity"), (2, "gen_", "GWh", "generation")):
        for s in SRC:
            fig1.add_trace(go.Scatter(
                x=dates, y=lst(d[pre + s.lower()], 0), name=s, mode="lines",
                line=dict(color=C[s], width=2.5 if s in ("Solar", "Wind") else 1.5),
                legendgroup=s, showlegend=(ei == 0 and row == 1), visible=(ei == 0),
                hovertemplate=f"{s}: %{{y:,.0f}} {unit}<extra>{ent}, %{{x}}</extra>"), row=row, col=1)
per = len(SRC) * 2
buttons = []
for ei, ent in enumerate(ents):
    vis = [False] * (per * len(ents))
    for k in range(per):
        vis[ei * per + k] = True
    buttons.append(dict(label=ent, method="update", args=[{"visible": vis}]))
fig1.update_layout(updatemenus=[dict(buttons=buttons, direction="down", showactive=True)],
                   legend=dict(orientation="h", y=-0.1), hovermode="x unified", margin=dict(t=115))
fig1.update_yaxes(title_text="Capacity (MW)", row=1, col=1, tickformat=",")
fig1.update_yaxes(title_text="Generation (GWh / month)", row=2, col=1, tickformat=",")
fig1.update_xaxes(title_text="Month", row=2, col=1)
fig1.update_layout(title=dict(text="Growth by source",
                              subtitle=dict(text="India and the 12 states with the most solar + wind capacity")))
q1a = html(fig1, "q1a", 720, label="Region")

f = go.Figure()
f.add_trace(go.Scatter(x=IND.date.dt.strftime("%Y-%m"), y=lst(IND.re_share_gen, 1), name="Renewables share of generation",
                       line=dict(color="#009E73", width=2.5),
                       hovertemplate="Generation share: %{y:.1f}%<extra>%{x}</extra>"))
f.add_trace(go.Scatter(x=IND.date.dt.strftime("%Y-%m"), y=lst(IND.re_share_cap, 1), name="Renewables share of capacity",
                       line=dict(color="#D55E00", width=2.5, dash="dash"),
                       hovertemplate="Capacity share: %{y:.1f}%<extra>%{x}</extra>"))
f.update_layout(title="India: renewables' share of capacity vs generation", hovermode="x unified",
                xaxis_title="Month", yaxis_title="Share of total (%)", legend=dict(orientation="h", y=-0.2))
q1b = html(f, "q1b", 420)

# ------------------------------------------------------------------ Q2
sub = latest.set_index("state")
f = go.Figure()
specs = [("Solar", "cf_solar", "cap_solar"), ("Wind", "cf_wind", "cap_wind")]
for i, (nm, cf, cap) in enumerate(specs):
    keep = sub[(sub[cap] >= 500) & (sub.index != "India")].index
    p = (ST[ST.state.isin(keep)].groupby(["state", "month"])[cf].mean().unstack().reindex(columns=range(1, 13)))
    p = p.loc[p.mean(axis=1).sort_values().index]
    f.add_trace(go.Heatmap(z=[lst(row) for row in p.values], x=MONTHS, y=p.index.tolist(),
                           colorscale="YlOrRd" if nm == "Solar" else "Blues", visible=(i == 0),
                           colorbar=dict(title="CF (%)"),
                           hovertemplate="%{y}, %{x}<br>mean CF %{z:.1f}%<extra>" + nm + "</extra>"))
f.update_layout(title=dict(text="Mean capacity factor by state and month",
                           subtitle=dict(text="States with at least 500 MW of the source")),
                xaxis_title="Month of year", yaxis_title="State", margin=dict(t=75),
                updatemenus=[dict(type="buttons", direction="right",
                                  buttons=[dict(label="Solar", method="update", args=[{"visible": [True, False]}]),
                                           dict(label="Wind", method="update", args=[{"visible": [False, True]}])])])
q2a = html(f, "q2a", 500, label="Source")

f = go.Figure()
for nm, cf in (("Solar", "cf_solar"), ("Wind", "cf_wind")):
    g = IND.groupby("month")[cf].mean()
    f.add_trace(go.Scatter(x=MONTHS, y=lst(g.reindex(range(1, 13))), name=nm, mode="lines+markers",
                           line=dict(color=C[nm], width=2.5),
                           hovertemplate="%{x}: %{y:.1f}%<extra>" + nm + "</extra>"))
f.update_layout(title="National capacity factor by month of year (2019-2025 mean)",
                xaxis_title="Month of year", yaxis_title="Capacity factor (%)", legend=dict(orientation="h", y=-0.2))
q2b = html(f, "q2b", 400)

# ------------------------------------------------------------------ Q3
opts = [(s, x, y, xl, yl)
        for s, x, y, xl, yl in [("solar", "radiation_sum_anom", "cf_solar_anom",
                                 "Radiation anomaly (MJ/m² per month)", "Solar CF anomaly (pp)"),
                                ("wind", "wind_mean_anom", "cf_wind_anom",
                                 "Wind-speed anomaly (km/h)", "Wind CF anomaly (pp)")]]
def q3_title(row, s):
    return f"{row.state}: {s} CF vs {row.weather.lower()}"


def q3_sub(row):
    return f"Monthly anomalies · Spearman ρ = {row.spearman_r:.2f} · n = {int(row.n)} months"


f = go.Figure()
buttons, n = [], 0
plan = []
for s, x, y, xl, yl in opts:
    pr = primary[primary.source == s].sort_values("spearman_r", ascending=False)
    for _, row in pr.iterrows():
        d = M[M.state == row.state][[x, y, "date"]].dropna()
        xs, ys = d[x].to_numpy(), d[y].to_numpy()
        k = np.polyfit(xs, ys, 1)
        xx = np.array([xs.min(), xs.max()])
        first = (len(plan) == 0)
        f.add_trace(go.Scatter(x=lst(xs, 2), y=lst(ys, 2), mode="markers", visible=first,
                               marker=dict(color=C["Solar" if s == "solar" else "Wind"], size=7, opacity=.7),
                               text=d.date.dt.strftime("%Y-%m"), name="Months",
                               hovertemplate="%{text}<br>x: %{x:.2f}<br>y: %{y:.2f} pp<extra></extra>"))
        f.add_trace(go.Scatter(x=lst(xx, 2), y=lst(k[0] * xx + k[1], 2), mode="lines", visible=first,
                               line=dict(color="#333", dash="dash"), name="Linear fit", hoverinfo="skip"))
        plan.append((row, xl, yl, s))
for i, (row, xl, yl, s) in enumerate(plan):
    vis = [False] * (2 * len(plan))
    vis[2 * i] = vis[2 * i + 1] = True
    buttons.append(dict(label=f"{row.state} ({s})", method="update",
                        args=[{"visible": vis}, {"title.text": q3_title(row, s), "title.subtitle.text": q3_sub(row),
                                                 "xaxis.title.text": xl, "yaxis.title.text": yl}]))
row0, xl0, yl0, s0 = plan[0]
f.update_layout(title=dict(text=q3_title(row0, s0), subtitle=dict(text=q3_sub(row0))),
                xaxis_title=xl0, yaxis_title=yl0, showlegend=False, margin=dict(t=75),
                updatemenus=[dict(buttons=buttons, direction="down")])
q3a = html(f, "q3a", 460, label="State (source)")

fq = Q3.copy()
fq["lab"] = fq.state + " · " + fq.source + " · " + fq.weather.str.lower()
fq = fq.sort_values("spearman_r")
f = go.Figure()
for s in ("solar", "wind"):
    d = fq[fq.source == s]
    f.add_trace(go.Scatter(
        x=lst(d.spearman_r, 3), y=d.lab, mode="markers", name=s.title(),
        marker=dict(color=C[s.title()], size=9),
        error_x=dict(type="data", symmetric=False, array=lst(d.ci_high - d.spearman_r, 3),
                     arrayminus=lst(d.spearman_r - d.ci_low, 3), color=C[s.title()], thickness=1.5),
        customdata=np.c_[lst(d.ci_low, 2), lst(d.ci_high, 2), lst(d.spearman_p, 4)],
        hovertemplate="%{y}<br>ρ = %{x:.2f} (95% CI %{customdata[0]} to %{customdata[1]})<br>p = %{customdata[2]}<extra></extra>"))
f.add_vline(x=0, line_color="#888", line_dash="dot")
f.update_layout(title="Spearman correlation of CF anomalies with weather anomalies (95% bootstrap CI)",
                xaxis_title="Spearman ρ (unitless, -1 to 1)", yaxis_title="State · source · weather variable",
                legend=dict(orientation="h", y=-0.08), margin=dict(l=210, t=60))
q3b = html(f, "q3b", max(520, 22 * len(fq) + 150))

# ------------------------------------------------------------------ Q4
y24s = ST[ST.year == 2024].groupby("state")[["gen_solar", "gen_wind", "gen_total", "gen_hydro", "gen_bioenergy",
                                           "gen_nuclear", "gen_other_renewables"]].sum()
y24s = y24s[y24s.gen_total >= 1000]
re_cols = ["gen_solar", "gen_wind", "gen_hydro", "gen_bioenergy", "gen_other_renewables"]
y24s["re"] = y24s[re_cols].sum(axis=1) / y24s.gen_total * 100
y24s = y24s.sort_values("re")
f = go.Figure(go.Bar(x=lst(y24s.re), y=y24s.index.tolist(), orientation="h", marker_color="#009E73",
                     customdata=np.c_[lst(y24s.gen_total, 0)],
                     hovertemplate="%{y}: %{x:.1f}% renewable<br>total generation %{customdata[0]:,} GWh<extra></extra>"))
f.update_layout(title="Renewable share of generation, 2024 (states with >= 1,000 GWh)",
                xaxis_title="Share of generation (%)", yaxis_title="State", margin=dict(l=130))
q4a = html(f, "q4a", max(450, 20 * len(y24s) + 120))

def yearly_int(year):
    g = ST[ST.year == year].groupby("state")[["emissions_kt", "gen_total"]].sum()
    return g.emissions_kt / g.gen_total * 1000  # kt / GWh -> g/kWh
i19, i24 = yearly_int(2019), yearly_int(2024)
chg = (i24 - i19).dropna()
chg = chg[chg.index.isin(y24s.index)].sort_values()
f = go.Figure(go.Bar(x=lst(chg), y=chg.index.tolist(), orientation="h",
                     marker_color=["#009E73" if v < 0 else "#D55E00" for v in chg],
                     customdata=np.c_[lst(i19[chg.index], 0), lst(i24[chg.index], 0)],
                     hovertemplate="%{y}: %{x:+.0f} g/kWh<br>2019: %{customdata[0]} → 2024: %{customdata[1]} g CO₂/kWh<extra></extra>"))
f.update_layout(title="Change in carbon intensity of electricity, 2019 to 2024 (green = cleaner)",
                xaxis_title="Change in intensity (g CO₂ / kWh)", yaxis_title="State", margin=dict(l=130))
q4b = html(f, "q4b", max(450, 20 * len(chg) + 120))

rows = []
for dt, g in ST.groupby("date"):
    v = (g.cap_solar + g.cap_wind).dropna()
    v = v[v > 0]
    if len(v) == 0 or v.sum() == 0:
        continue
    rows.append((dt, v.nlargest(3).sum() / v.sum() * 100, hhi(v.values)))
conc = pd.DataFrame(rows, columns=["date", "top3", "hhi"])
f = make_subplots(specs=[[{"secondary_y": True}]])
x = conc.date.dt.strftime("%Y-%m")
f.add_trace(go.Scatter(x=x, y=lst(conc.top3), name="Top-3 share (%)", line=dict(color="#0072B2", width=2.5),
                       hovertemplate="Top-3 share: %{y:.1f}%<extra>%{x}</extra>"), secondary_y=False)
f.add_trace(go.Scatter(x=x, y=lst(conc.hhi, 0), name="HHI (0-10,000)", line=dict(color="#D55E00", width=2.5, dash="dash"),
                       hovertemplate="HHI: %{y:,.0f}<extra>%{x}</extra>"), secondary_y=True)
f.update_layout(title="Concentration of wind+solar capacity across states", xaxis_title="Month",
                legend=dict(orientation="h", y=-0.2), hovermode="x unified")
f.update_yaxes(title_text="Top-3 states' share of capacity (%)", secondary_y=False)
f.update_yaxes(title_text="HHI (points)", secondary_y=True, showgrid=False)
q4c = html(f, "q4c", 420)
c0, c1 = conc.iloc[0], conc.iloc[-1]

# ------------------------------------------------------------------ page
kpi_html = "".join(f'<div class="kpi"><div class="kl">{l}</div><div class="kv">{v}</div><div class="ks">{s}</div></div>'
                   for l, v, s in KPI)

PAGE = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sun, Wind &amp; States: India renewables dashboard</title>
<meta name="description" content="Interactive EDA of weather and India's solar and wind growth, 2019-2025.">
<script src="https://cdn.plot.ly/plotly-{PLOTLY_VER}.min.js" charset="utf-8"></script>
<style>
:root{{--bg:#f6f7f9;--card:#fff;--fg:#1c2330;--mut:#5c667a;--line:#e1e5ec;--acc:#0072B2;--accbg:#e6f1f8}}
@media (prefers-color-scheme: dark){{:root{{--bg:#12161d;--card:#1b212b;--fg:#e8ecf2;--mut:#9aa6b8;--line:#2c3542;--acc:#6cb8e6;--accbg:#1f2e3b}}}}
*{{box-sizing:border-box}}
html{{scroll-behavior:smooth;scroll-padding-top:60px}}
body{{margin:0;background:var(--bg);color:var(--fg);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-x:hidden}}
nav{{position:sticky;top:0;z-index:50;background:var(--card);border-bottom:1px solid var(--line);display:flex;gap:4px;overflow-x:auto;padding:8px 16px;white-space:nowrap}}
nav a{{color:var(--fg);text-decoration:none;padding:6px 12px;border-radius:999px;font-size:14px}}
nav a:hover{{background:var(--accbg);color:var(--acc)}}
main{{max-width:1000px;margin:0 auto;padding:0 16px 40px}}
header{{padding:40px 0 16px}}
h1{{font-size:clamp(1.7rem,5vw,2.6rem);line-height:1.15;margin:0 0 12px}}
h2{{font-size:1.5rem;margin:0 0 4px}}
section{{margin-top:40px}}
.lead{{color:var(--mut);max-width:70ch}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-top:20px}}
.kpi{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}}
.kl{{font-size:13px;color:var(--mut)}}.kv{{font-size:1.5rem;font-weight:700;margin:2px 0}}.ks{{font-size:12px;color:var(--mut)}}
.ctrls{{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;padding:6px 8px 10px;border-bottom:1px solid #e1e5ec;margin-bottom:4px}}
.sel{{display:flex;align-items:center;gap:8px;font-size:14px;color:#5c667a;max-width:100%}}
.sel select{{font:inherit;color:#1c2330;background:#fff;border:1px solid #c9d0db;border-radius:8px;padding:6px 30px 6px 10px;min-width:0;max-width:100%;appearance:none;background-image:linear-gradient(45deg,transparent 50%,#5c667a 50%),linear-gradient(135deg,#5c667a 50%,transparent 50%);background-position:calc(100% - 15px) 55%,calc(100% - 10px) 55%;background-size:5px 5px;background-repeat:no-repeat;cursor:pointer}}
.sel select:focus-visible,.seg button:focus-visible{{outline:2px solid #0072B2;outline-offset:2px}}
.seg{{display:inline-flex;border:1px solid #c9d0db;border-radius:8px;overflow:hidden}}
.seg button{{font:inherit;font-size:14px;padding:6px 16px;border:0;background:#fff;color:#1c2330;cursor:pointer}}
.seg button+button{{border-left:1px solid #c9d0db}}
.seg button[aria-pressed=true]{{background:#0072B2;color:#fff}}
.card{{background:#fff;border:1px solid var(--line);border-radius:12px;padding:8px;margin:16px 0;overflow:hidden}}
.note{{background:var(--accbg);border-left:4px solid var(--acc);padding:10px 14px;border-radius:6px;margin:12px 0}}
ul{{padding-left:20px}}li{{margin:4px 0}}
a{{color:var(--acc)}}
footer{{border-top:1px solid var(--line);margin-top:40px;padding-top:16px;color:var(--mut);font-size:14px}}
.js-plotly-plot,.plotly-graph-div{{max-width:100%}}
</style></head><body>
<nav><a href="#top">Overview</a><a href="#q1">Growth</a><a href="#q2">Seasonality</a><a href="#q3">Weather</a><a href="#q4">States</a><a href="#method">Data &amp; method</a></nav>
<main id="top">
<header>
<h1>Sun, Wind &amp; States: Weather and India's Renewable Growth</h1>
<p class="lead">India has added solar and wind capacity at a remarkable pace since 2019. This dashboard explores how fast, when in the year the sun and wind deliver, how closely monthly output follows the weather, and which states lead. It combines Ember's monthly electricity data for 35 states and UTs with ERA5 weather at one representative site in each of eight states, covering January 2019 to November 2025.</p>
<div class="kpis">{kpi_html}</div>
</header>

<section id="q1"><h2>Q1. How fast have solar and wind grown?</h2>
<p class="lead">Use the dropdown to switch between India and the 12 states with the most solar+wind capacity. Capacity data start in March 2019.</p>
<div class="card">{q1a}</div>
<div class="card">{q1b}</div>
<div class="note">Renewables' share of generation rose from {IND.re_share_gen.iloc[0]:.1f}% (2019-01) to {IND.re_share_gen.iloc[-1]:.1f}% (2025-11), while wind+solar's share of installed capacity grew faster. Output lags capacity because solar and wind run at lower capacity factors than coal.</div>
</section>

<section id="q2"><h2>Q2. When do solar and wind peak?</h2>
<p class="lead">Capacity factor (CF) is the share of the theoretical maximum output actually generated in a month. Toggle between solar and wind.</p>
<div class="card">{q2a}</div>
<div class="card">{q2b}</div>
</section>

<section id="q3"><h2>Q3. How closely does output follow the weather?</h2>
<p class="lead">Anomalies remove the normal seasonal cycle: each value is the month's reading minus that state's average for the same calendar month. Choose a state and source from the dropdown.</p>
<div class="card">{q3a}</div>
<div class="card">{q3b}</div>
<div class="note"><b>Read with care.</b> Correlation is not causation, and weather is measured at <b>one site per state</b> while generation covers the whole state's fleet. Wind output tracks wind speed strongly in several states; solar output tracks radiation only weakly to moderately. Curtailment, grid limits, dust, and the coarse resolution of reanalysis data may all play a part, so treat these as associations, not proof.</div>
</section>

<section id="q4"><h2>Q4. Which states lead, and how concentrated is it?</h2>
<div class="card">{q4a}</div>
<div class="card">{q4b}</div>
<div class="card">{q4c}</div>
<div class="note">The top three states held {c0.top3:.0f}% of wind+solar capacity in {c0.date:%Y-%m} and {c1.top3:.0f}% in {c1.date:%Y-%m}; HHI moved from {c0.hhi:,.0f} to {c1.hhi:,.0f}.</div>
</section>

<section id="method"><h2>Data &amp; method</h2>
<h3>Sources and licences</h3>
<ul>
<li><a href="https://ember-energy.org/data/india-electricity-data">Ember India electricity data</a> (monthly generation, capacity, emissions by state), CC BY 4.0.</li>
<li><a href="https://open-meteo.com/">Open-Meteo Historical Weather API</a> (ERA5 reanalysis): daily radiation, sunshine, wind, temperature and rainfall at one site per state, CC BY 4.0.</li>
</ul>
<p>Data period: 2019-01 to 2025-11 (83 months). 2025 has only 11 months, so annual comparisons use 2019 to 2024.</p>
<h3>Cleaning summary</h3>
<ul>
<li>Dropped mislabelled percentage rows from the source file.</li>
<li>Merged Jammu &amp; Kashmir and Ladakh into one entity; excluded the "Others" bucket.</li>
<li>Structural zeros and forward-filled capacity values are flagged; capacity series start in March 2019.</li>
<li>Validation: monthly generation matches Ember's yearly file and the national total within 0.05 GWh; state capacity sums differ from the national row by at most 0.16% (177 MW solar), fully explained by the &ldquo;Others&rdquo; bucket and two UTs missing from the source after May 2025.</li>
<li>Suspicious capacity factors (for example Jharkhand solar, Punjab solar in 2023) are treated as reporting artefacts; state CF comparisons use states with at least 500 MW of that source.</li>
</ul>
<h3>Method notes</h3>
<ul>
<li><b>Capacity factor</b> = generation (GWh) / (capacity (MW) x hours in month / 1000) x 100.</li>
<li><b>Anomaly</b> = monthly value minus the state's mean for that calendar month.</li>
<li><b>Association</b> measured with Spearman rank correlation; 95% intervals from a 2,000-resample bootstrap of months (seed 42).</li>
<li><b>Concentration</b>: top-3 share and the Herfindahl-Hirschman Index (sum of squared % shares) of state wind+solar capacity.</li>
<li>Carbon intensity = emissions / generation, compared for 2019 and 2024.</li>
</ul>
<h3>Limitations</h3>
<ul>
<li>Weather comes from a single point per state, so it can miss state-wide conditions.</li>
<li>Only eight states have weather data; Telangana wind (about 128 MW) is excluded.</li>
<li>Monthly data hide daily and hourly variation; correlations are not causal.</li>
</ul>
<p>Supports UN SDG 7 (affordable and clean energy) and SDG 13 (climate action). Code, notebooks and data dictionary: <a href="https://github.com/rohpod/india-re-eda">github.com/rohpod/india-re-eda</a>.</p>
</section>
<footer>Built by the india-re-eda team for 23CS5PCDEV, BMSCE. Charts: Plotly {PLOTLY_VER}.</footer>
{WIRE_JS}
</main></body></html>
"""
DOCS.mkdir(exist_ok=True)
(DOCS / ".nojekyll").touch()
out = DOCS / "index.html"
out.write_text(PAGE, encoding="utf-8")
print(f"wrote {out} ({out.stat().st_size/1e6:.2f} MB)")
for l, v, s in KPI:
    print(f"  {l}: {v}  [{s}]")
