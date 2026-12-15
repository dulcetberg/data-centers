"""Dark figures for the bergstromgis.com page, built from notebook 01's saved results.

Run after notebook 01:   ~/miniconda3/envs/geo/bin/python make_figures.py
Writes figures/region_map_dark.png, neighbors_dark.png, power_dark.png and hero_dark.png (1200x630 card).
An optional argument sends the output to another folder.
"""
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.lines
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
RES, DATA = ROOT / "results", ROOT / "data"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "figures"
OUT.mkdir(parents=True, exist_ok=True)
UTM = 26916
COUNTY_ZIP = Path.home() / "measles-schools" / "data" / "raw" / "cb_2024_us_county_500k.zip"
PLACE_ZIP = DATA / "raw" / "cb_2024_17_place_500k.zip"
COUNTIES = ["031", "043", "089", "097", "111", "197", "093", "037", "063"]
NEAR = 500
CREDIT = "Brian Bergstrom  ·  December 2026  ·  bergstromgis.com"

# bergstromgis.com brand tokens
BG, TEXT, SUB, MUTED, LAND = "#120D0B", "#F1E7D6", "#D8CAB4", "#B4A28C", "#2A201B"
ORANGE, BLUE = "#e76624", "#338ced"     # validated categorical pair on BG
FAR = "#5c4c42"                         # people farther than 500 m: recessive
HALO = [pe.withStroke(linewidth=3, foreground=BG)]
plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": TEXT, "axes.edgecolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.labelcolor": MUTED})


def pt(lon, lat):
    return gpd.GeoSeries(gpd.points_from_xy([lon], [lat]), crs=4326).to_crs(UTM).iloc[0]


def footer(fig, source, y=0.015, what="Map"):
    fig.text(0.04, y, source + f"\n{what} by " + CREDIT, fontsize=9.5, color=MUTED, va="bottom", linespacing=1.5)


# ---- shared geography ------------------------------------------------------------------------
sites = gpd.read_file(DATA / "data_center_sites.gpkg").to_crs(UTM)
counties = gpd.read_file(f"zip://{COUNTY_ZIP}")
counties = counties[counties.STATEFP.eq("17") & counties.COUNTYFP.isin(COUNTIES)].to_crs(UTM)
chicago = gpd.read_file(f"zip://{PLACE_ZIP}")
chicago = chicago[chicago.NAME.eq("Chicago")].to_crs(UTM)

# one dot per campus, sized by building footprint (EPA-only sites have none: smallest dot)
sites["foot"] = sites.area_m2.fillna(0)
camp = sites.dissolve(by="campus", aggfunc={"foot": "sum", "town": "first"})
camp["geometry"] = camp.geometry.representative_point()
camp["s"] = 14 + np.sqrt(camp.foot) * 0.9

blk = pd.read_csv(DATA / "raw" / "blocks2020.csv", dtype={"GEOID": str})
blk = blk[blk.POP100 > 0]
blk = gpd.GeoDataFrame(blk, geometry=gpd.points_from_xy(blk.INTPTLON, blk.INTPTLAT), crs=4326).to_crs(UTM)
blk = blk[blk.GEOID.str[2:5].isin(COUNTIES)]
blk["dist"] = blk.geometry.distance(sites.union_all())


def region_map(ax, scale=1.0, labels=True, boxes=False):
    ax.set_facecolor(BG)
    counties.plot(ax=ax, color=LAND, edgecolor=BG, linewidth=1.2)
    chicago.boundary.plot(ax=ax, color=MUTED, linewidth=0.6, zorder=2)
    ax.scatter(camp.geometry.x, camp.geometry.y, s=camp.s * scale, color=BLUE, edgecolors=BG, linewidths=0.6,
               alpha=0.95, zorder=4)
    for (lon, lat), n in zip(ZOOMS, ("1", "2")) if boxes else []:
        c = pt(lon, lat)
        ax.add_patch(plt.Rectangle((c.x - HALF, c.y - HALF), 2 * HALF, 2 * HALF, fill=False, ec=TEXT, lw=1, zorder=5))
        ax.text(c.x, c.y + HALF + 900, n, fontsize=10, color=TEXT, ha="center", va="bottom",
                fontweight="bold", path_effects=HALO, zorder=6)
    ax.set_axis_off()
    ax.set_aspect("equal")
    if labels:
        for name, (lon, lat, ha, dx) in {"Elk Grove Village": (-87.99, 42.03, "right", -4500),
                                         "Chicago": (-87.63, 41.87, "left", 5000),
                                         "Aurora": (-88.24, 41.76, "right", -2500),
                                         "DeKalb": (-88.75, 41.93, "left", 2600),
                                         "Northlake": (-87.905, 41.905, "right", -3200)}.items():
            p = pt(lon, lat)
            ax.text(p.x + dx, p.y, name, fontsize=10.5, color=TEXT, ha=ha, va="center", path_effects=HALO,
                    zorder=6, fontweight="bold" if name in ("Elk Grove Village", "Chicago") else "normal")


def zoom(ax, lon, lat, half, title):
    c = pt(lon, lat)
    box = (c.x - half, c.x + half, c.y - half, c.y + half)
    ax.set_facecolor(LAND)
    b = blk.cx[box[0]:box[1], box[2]:box[3]]
    far, near = b[b.dist > NEAR], b[b.dist <= NEAR]
    size = lambda d: 1.5 + d.POP100.clip(upper=1200) / 45
    ax.scatter(far.geometry.x, far.geometry.y, s=size(far), color=FAR, lw=0, zorder=2)
    ax.scatter(near.geometry.x, near.geometry.y, s=size(near), color=ORANGE, lw=0, zorder=3)
    gpd.GeoSeries(sites.buffer(NEAR).union_all(), crs=UTM).boundary.plot(ax=ax, color=BLUE, linewidth=1.1, zorder=4)
    poly = sites[sites.geom_type.eq("Polygon")]
    poly.plot(ax=ax, color=BLUE, edgecolor=BLUE, linewidth=0.6, zorder=5)
    pts = sites[sites.geom_type.eq("Point")]
    ax.scatter(pts.geometry.x, pts.geometry.y, s=18, color=BLUE, edgecolors=BG, linewidths=0.6, zorder=5)
    ax.set_xlim(box[0], box[1]); ax.set_ylim(box[2], box[3])
    ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_color(MUTED); sp.set_linewidth(0.6)
    ax.set_title(title, loc="left", fontsize=11.5, color=TEXT, fontweight="bold", pad=6)
    n = int(near[near.geometry.x.between(box[0], box[1])].POP100.sum())
    return n


HALF = 3500   # both zooms show the same 7 x 7 km square, so density compares directly
egv = sites[sites.town.eq("Elk Grove Village")].union_all().centroid
egv = gpd.GeoSeries([egv], crs=UTM).to_crs(4326).iloc[0]
ZOOMS = [(egv.x, egv.y), (-87.628, 41.866)]

# ---- 1 · Region map with two zooms ----------------------------------------------------------
fig = plt.figure(figsize=(9, 10.4), facecolor=BG)
ax = fig.add_axes([0.0, 0.26, 0.6, 0.58])
region_map(ax, boxes=True)
z1 = fig.add_axes([0.62, 0.48, 0.35, 0.3])
z2 = fig.add_axes([0.62, 0.11, 0.35, 0.3])
zoom(z1, *ZOOMS[0], HALF, "1  Elk Grove Village")
zoom(z2, *ZOOMS[1], HALF, "2  Downtown Chicago")
fig.text(0.04, 0.975, "Where Chicagoland's data centers are,\nand who lives next to them", fontsize=19,
         fontweight="bold", va="top", linespacing=1.2)
fig.text(0.04, 0.885, "Every data center campus I could find in nine counties, and two close-ups",
         fontsize=11.5, color=SUB, va="top")
# legend for the zooms
lx, ly = 0.05, 0.2
fig.text(lx, ly, "Close-ups 1 and 2: same scale, 7 km across", fontsize=10.5, color=TEXT, fontweight="bold")
items = [("s", BLUE, "Data center building"), ("line", BLUE, f"{NEAR} m around a data center"),
         ("o", ORANGE, f"People within {NEAR} m (one dot per census block)"),
         ("o", FAR, "People living farther away")]
for i, (kind, c, lab) in enumerate(items):
    y = ly - 0.035 - i * 0.032
    if kind == "line":
        fig.lines.append(matplotlib.lines.Line2D([lx, lx + 0.025], [y + 0.007] * 2, color=c, lw=1.6,
                                                 transform=fig.transFigure))
    else:
        fig.lines.append(matplotlib.lines.Line2D([lx + 0.012], [y + 0.007], marker=kind, markersize=9, color=c,
                                                 lw=0, transform=fig.transFigure))
    fig.text(lx + 0.035, y, lab, fontsize=10, color=TEXT)
fig.text(0.05, 0.265, "Big map: blue dots are data center campuses, sized by building\nfootprint. Gray line: Chicago city limits.",
         fontsize=9.5, color=MUTED, va="top", linespacing=1.4)
footer(fig, "Data: OpenStreetMap contributors; U.S. EPA Facility Registry Service; U.S. Census Bureau, 2020 Census "
            "blocks.")
fig.savefig(OUT / "region_map_dark.png", dpi=150, facecolor=BG)
plt.close(fig)
print("wrote", OUT / "region_map_dark.png")

# ---- 2 · Neighbors: near data centers vs the wider area, Chicago and suburbs ----------------
prof = pd.read_csv(RES / "neighbors_profile.csv", index_col=0)
ROWS = [("Hispanic or Latino", "Hispanic or Latino"), ("Asian", "Asian"), ("Black", "Black"), ("White", "white"),
        ("Households that rent", "renters (households)"), ("Families in poverty", "families in poverty")]
PANELS = [("Chicago", "within 500 m, Chicago", "all of Chicago", "all of Chicago"),
          ("Suburbs", "within 500 m, suburbs", "all suburbs (nine counties)", "all suburbs")]
fig, axes = plt.subplots(1, 2, figsize=(9, 6.2), facecolor=BG, sharey=True)
fig.subplots_adjust(left=0.22, right=0.97, top=0.67, bottom=0.2, wspace=0.08)
for ax, (title, near_col, all_col, all_lab) in zip(axes, PANELS):
    ax.set_facecolor(BG)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(LAND)
    for i, (lab, key) in enumerate(ROWS):
        a, n = 100 * prof.loc[key, all_col], 100 * prof.loc[key, near_col]
        ax.plot([a, n], [i, i], color=MUTED, lw=1.4, zorder=1, alpha=0.7)
        ax.scatter([a], [i], s=70, color=BLUE, edgecolors=BG, linewidths=1.5, zorder=3)
        ax.scatter([n], [i], s=70, color=ORANGE, edgecolors=BG, linewidths=1.5, zorder=4)
        ax.text(n + (2.2 if n >= a else -2.2), i, f"{n:.0f}%", ha="left" if n >= a else "right", va="center",
                fontsize=9.5, color=TEXT, fontweight="bold")
    inc_n, inc_a = prof.loc["median household income", near_col], prof.loc["median household income", all_col]
    ax.text(0, len(ROWS) + 0.25, f"Typical household income\n\\${inc_n / 1000:.0f}k near data centers, "
            f"\\${inc_a / 1000:.0f}k in {all_lab}", fontsize=9.5, color=SUB, va="top", linespacing=1.4)
    ax.set_xlim(-9, 68)
    ax.spines["bottom"].set_bounds(0, 68)
    ax.tick_params(axis="y", length=0)
    ax.set_xticks([0, 20, 40, 60], ["0%", "20%", "40%", "60%"], fontsize=9.5)
    ax.tick_params(axis="x", length=0, pad=4)
    ax.grid(axis="x", color=LAND, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_title(title, loc="left", fontsize=13, color=TEXT, fontweight="bold", pad=8)
axes[0].set_yticks(range(len(ROWS)), [r[0] for r in ROWS], fontsize=10.5, color=TEXT)
axes[0].tick_params(axis="y", length=0, pad=8)
axes[0].set_ylim(len(ROWS) + 0.6, -0.6)
for ax in axes:
    ax.set_ylim(len(ROWS) + 1.1, -0.6)
fig.legend([matplotlib.lines.Line2D([], [], marker="o", lw=0, markersize=9, color=c) for c in (ORANGE, BLUE)],
           [f"Within {NEAR} m of a data center", "The whole area (all of Chicago, or all the suburbs)"],
           loc="upper left", frameon=False, fontsize=10.5, labelcolor=TEXT, ncol=2, bbox_to_anchor=(0.035, 0.8),
           handletextpad=0.4, columnspacing=1.6)
fig.text(0.04, 0.965, "Downtown, data centers have well-off neighbors.\nIn the suburbs, it's the other way around",
         fontsize=17, fontweight="bold", va="top", linespacing=1.2)
fig.text(0.04, 0.855, "Share of residents. Suburbs = the nine counties outside Chicago.", fontsize=11.5, color=SUB,
         va="top")
footer(fig, "Data: U.S. Census Bureau, 2020 Census blocks and American Community Survey 2020-2024, by block group.",
       what="Chart")
fig.savefig(OUT / "neighbors_dark.png", dpi=150, facecolor=BG)
plt.close(fig)
print("wrote", OUT / "neighbors_dark.png")

# ---- 3 · Power: home price per kWh, and the requests next to ComEd's total ------------------
eia = pd.read_csv(RES / "comed_eia861.csv", index_col=0)
dem = pd.read_csv(RES / "data_center_demand_vs_homes.csv")
fig = plt.figure(figsize=(9, 5.6), facecolor=BG)
a1 = fig.add_axes([0.04, 0.2, 0.38, 0.47])
a2 = fig.add_axes([0.66, 0.2, 0.27, 0.47])
for ax in (a1, a2):
    ax.set_facecolor(BG)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(LAND)
    ax.set_yticks([])
price = eia["bundled residential ¢/kWh"]
x = np.arange(len(price))
a1.bar(x, price, width=0.7, color=[ORANGE if y == price.index[-1] else "#8a5a3f" for y in price.index])
for i, (y, v) in enumerate(price.items()):
    if y in (price.index[0], price.index[-1]) or y == 2022:
        a1.text(i, v + 0.3, f"{v:.1f}¢", ha="center", va="bottom", fontsize=9.5, color=TEXT,
                fontweight="bold" if y == price.index[-1] else "normal")
a1.set_xticks(x, ["'" + str(y)[2:] for y in price.index], fontsize=9.5)
a1.tick_params(axis="x", length=0, pad=6)
a1.set_ylim(0, price.max() * 1.18)
fig.text(0.04, 0.745, "What ComEd homes pay per kWh", fontsize=12.5, color=TEXT, fontweight="bold")

today = eia["all ComEd sales, avg GW"].iloc[-1]
bars = [("All ComEd customers\ntoday (average)", today, BLUE)]
short = {"now": "Data centers in\nuse now (2026)", "high-probability data": "\"High-probability\"\ndata centers",
         "plus future": "High-probability\nplus pipeline"}
for _, r in dem.iterrows():
    lab = next(v for k, v in short.items() if k in r["what"])
    bars.append((lab, r.GW, ORANGE))
bars = [bars[0]] + sorted(bars[1:], key=lambda b: b[1])
y = np.arange(len(bars))[::-1]
for yi, (lab, gw, c) in zip(y, bars):
    a2.barh(yi, gw, height=0.62, color=c)
    a2.text(gw + 0.5, yi, f"{gw:.1f} GW" if c == BLUE or gw != int(gw) else f"{gw:.0f} GW",
            va="center", fontsize=10, color=TEXT, fontweight="bold")
    a2.text(-0.6, yi, lab, va="center", ha="right", fontsize=9.5, color=TEXT, linespacing=1.25)
a2.axvline(today, color=BLUE, lw=1, ls=(0, (3, 3)), alpha=0.8)
a2.set_xlim(0, 28)
a2.set_xticks([])
a2.set_ylim(-0.6, len(bars) - 0.4)
fig.text(0.48, 0.745, "Data centers at ComEd: now and lined up", fontsize=12.5, color=TEXT, fontweight="bold")
fig.text(0.04, 0.965, "Prices are rising, and the data centers lined up\nat ComEd would outgrow its whole load today", fontsize=17,
         fontweight="bold", va="top", linespacing=1.2)
fig.text(0.04, 0.855, "Price: residential customers who buy electricity from ComEd, not adjusted for inflation.\nGigawatts: average power.",
         fontsize=10.5, color=SUB, va="top")
footer(fig, "Data: U.S. Energy Information Administration, Form EIA-861, 2016-2025. Data centers:\nExelon, Fall 2026 Investor "
            "Presentation (December 2026); the 2026 figure is read from a chart.", what="Chart")
fig.savefig(OUT / "power_dark.png", dpi=150, facecolor=BG)
plt.close(fig)
print("wrote", OUT / "power_dark.png")

# ---- 4 · Hero card, 1200 x 630 ----------------------------------------------------------------
fig = plt.figure(figsize=(8, 4.2), dpi=150, facecolor=BG)
ax = fig.add_axes([0.5, 0.02, 0.48, 0.96])
region_map(ax, scale=0.45, labels=False)
fig.text(0.05, 0.84, "Who lives next to\nChicagoland's\ndata centers?", fontsize=21, fontweight="bold", color=TEXT,
         va="top", linespacing=1.15)
near_people = int(blk[blk.dist <= NEAR].POP100.sum())
fig.text(0.05, 0.46, f"About {round(near_people, -2):,} people live within {NEAR} m\nof one. And the power requests "
         f"are\nmore than twice what ComEd delivers today.", fontsize=10, color=SUB, va="top", linespacing=1.5)
fig.text(0.05, 0.04, "bergstromgis.com", fontsize=8, color=MUTED)
fig.savefig(OUT / "hero_dark.png", dpi=150, facecolor=BG)
plt.close(fig)
print("wrote", OUT / "hero_dark.png")
