import json
from pathlib import Path

cells = []
def md(s): cells.append({"cell_type": "markdown", "id": f"c{len(cells):02d}", "metadata": {}, "source": s.strip("\n")})
def code(s): cells.append({"cell_type": "code", "id": f"c{len(cells):02d}", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n")})

md(r"""
# 01 · Chicagoland's data centers: their neighbors and their power

Data centers have been going up around O'Hare for years, and the AI boom has turned that into a rush. This notebook asks two questions:

1. **Who lives next door?** How many people and homes (and schools) are within a few blocks of a data center, and how do those neighborhoods compare with the region?
2. **How much power are we talking about?** What ComEd's data center requests mean next to the electricity every home in its territory uses, and what has happened to residential electric prices.

**Where the data centers are** comes from three sources, because none is complete on its own:
- **OpenStreetMap:** building footprints tagged as data centers, with operator names.
- **EPA's Facility Registry (FRS):** facilities coded as data centers (NAICS 5182) or named as one, most holding Illinois EPA **air permits**, which data centers need for their diesel backup generators.
- **The state's Data Center Investment Program report (2025):** all 34 projects that got Illinois sales tax breaks, by town. It doesn't give addresses, so it's used for counts by town, not on the map.

**Power** comes from the U.S. Energy Information Administration's utility survey (EIA-861) for ComEd's sales, customers and revenue, plus Exelon's December 2026 investor presentation for data center load at ComEd (entered by hand below).

**Who lives nearby** uses 2020 Census block populations and housing units, ACS 2020-2024 block group demographics, and the 2025-26 school locations from the measles project.

**To run:** Run All with the `geo` kernel. The first run downloads about 100 MB (EPA, EIA, Census) and takes a few minutes.
""")

code(r"""
import io, json, os, re, time, urllib.parse, urllib.request, zipfile
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from shapely.geometry import Point

pd.set_option("display.width", 170)
pd.set_option("display.max_rows", 100)
pd.set_option("display.max_colwidth", 45)

ROOT = Path(os.environ.get("DC_ROOT", Path.home() / "data-centers"))
RAW, OUT, FIG, RES = ROOT / "data" / "raw", ROOT / "data", ROOT / "figures", ROOT / "results"
for p in (RAW, FIG, RES):
    p.mkdir(parents=True, exist_ok=True)

# ---- settings ----
COUNTIES = {"031": "Cook", "043": "DuPage", "089": "Kane", "097": "Lake", "111": "McHenry", "197": "Will",
            "093": "Kendall", "037": "DeKalb", "063": "Grundy"}   # the six plus where the newest campuses are
RINGS = [250, 500, 1000]       # meters from a data center building (500 m is about 5 blocks)
NEAR = 500
CAMPUS_GAP = 150               # buildings closer than this are one campus
EIA_YEARS = range(2016, 2026)
SCHOOLS = Path.home() / "measles-schools" / "data" / "schools_2025-26.gpkg"
PULLED = "2026-12-14"
UTM = 26916
# Data center demand at ComEd (gigawatts), all from one Exelon investor slide.
# The 0.8 GW in use now is read off the slide's bar chart (2026 year to date), so it's approximate.
SRC = "Exelon, Fall 2026 Investor Presentation (December 2026), slide 27"
DEMAND = pd.DataFrame([
    ("Data center load in northern Illinois now (2026, read from chart)", 0.8, SRC),
    ("ComEd high-probability data center load", 9.0, SRC),
    ("ComEd high-probability load plus future pipeline", 23.0, SRC),
], columns=["what", "GW", "source"])
# ------------------
CENSUS_KEY = (Path.home() / ".census_api_key").read_text().strip()

def fetch(url, name, timeout=600):
    f = RAW / name
    if not f.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (data-centers-notebook/1.0)"})
        f.write_bytes(urllib.request.urlopen(req, timeout=timeout).read())
        print("downloaded", name)
    return f

tracts = gpd.read_file(fetch("https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_17_tract_500k.zip",
                             "cb_2024_17_tract_500k.zip"))
tracts = tracts[tracts.COUNTYFP.isin(list(COUNTIES))].to_crs(UTM)
region = tracts.dissolve("COUNTYFP").reset_index()
region["county"] = region.COUNTYFP.map(COUNTIES)
places = gpd.read_file(fetch("https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_17_place_500k.zip",
                             "cb_2024_17_place_500k.zip")).to_crs(UTM)
print(f"{len(COUNTIES)} counties, {len(tracts):,} tracts")
""")

md(r"""
## 1 · Where the data centers are

**OpenStreetMap** first: anything tagged `building=data_center`, `telecom=data_center` or `industrial=data_center`.
""")

code(r"""
osm_file = RAW / f"osm_data_centers_{PULLED}.json"
if not osm_file.exists():
    w, s, e, n = region.to_crs(4326).total_bounds
    q = f'''[out:json][timeout:180];
(nwr["building"~"^data_cent(er|re)$"]({s},{w},{n},{e});
 nwr["telecom"="data_center"]({s},{w},{n},{e});
 nwr["industrial"="data_center"]({s},{w},{n},{e}););
out geom tags;'''
    # Overpass is sometimes busy and answers with an error page; try two servers, a few times each
    for attempt in range(4):
        url = ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter")[attempt % 2]
        try:
            r = requests.post(url, data={"data": q}, timeout=300, headers={"User-Agent": "data-centers-notebook/1.0"})
            if r.ok and r.text.lstrip().startswith("{") and "elements" in r.text[:2000]:
                osm_file.write_text(r.text); break
            print(f"{url}: busy (HTTP {r.status_code}), retrying")
        except requests.RequestException as err:
            print(f"{url}: {type(err).__name__}, retrying")
        time.sleep(30)
    else:
        raise RuntimeError("Overpass didn't answer; run this cell again in a few minutes")

from shapely.geometry import Polygon
rows = []
for el in json.loads(osm_file.read_text())["elements"]:
    t = el.get("tags", {})
    if el["type"] == "way" and el.get("geometry") and len(el["geometry"]) >= 4:
        geom = Polygon([(p["lon"], p["lat"]) for p in el["geometry"]])
    elif el["type"] == "node":
        geom = Point(el["lon"], el["lat"])
    elif el["type"] == "relation" and el.get("bounds"):
        b = el["bounds"]; geom = Point((b["minlon"] + b["maxlon"]) / 2, (b["minlat"] + b["maxlat"]) / 2)
    else:
        continue
    rows.append({"source": "OpenStreetMap", "osm_id": f"{el['type']}/{el['id']}",
                 "name": t.get("name"), "operator": t.get("operator") or t.get("owner") or t.get("brand"), "geometry": geom})
osm = gpd.GeoDataFrame(rows, crs=4326).to_crs(UTM)
osm = osm[osm.within(region.union_all())].copy()
osm["area_m2"] = osm.geometry.area
print(f"{len(osm)} OpenStreetMap data center features in the {len(COUNTIES)} counties, "
      f"{osm.area_m2.sum() / 1e6:.2f} km² of footprint ({osm.area_m2.sum() * 10.764 / 1e6:.1f} million sq ft)")
display(osm.operator.fillna("(no operator tag)").value_counts().head(25).to_frame("buildings"))
""")

md(r"""
**EPA's Facility Registry.** Facilities with a data center industry code (NAICS 518210 and its 2022 successors) or a data center name. The registry also says which ones hold an Illinois EPA air permit, which for a data center means backup generators, usually diesel.
""")

code(r"""
fz = zipfile.ZipFile(fetch("https://ordsext.epa.gov/FLA/www3/state_files/state_combined_il.zip", "frs_state_combined_il.zip"))
fac = pd.read_csv(fz.open("IL_FACILITY_FILE.CSV"), dtype=str, encoding="latin-1",
                  usecols=["REGISTRY_ID", "PRIMARY_NAME", "LOCATION_ADDRESS", "CITY_NAME", "COUNTY_NAME", "LATITUDE83", "LONGITUDE83"])
naics = pd.read_csv(fz.open("IL_NAICS_FILE.CSV"), dtype=str, encoding="latin-1")
prog = pd.read_csv(fz.open("IL_PROGRAM_FILE.CSV"), dtype=str, encoding="latin-1", usecols=["REGISTRY_ID", "PGM_SYS_ACRNM"])

by_code = set(naics.loc[naics.NAICS_CODE.isin(["518210", "518211", "518212"]), "REGISTRY_ID"])
by_name = set(fac.loc[fac.PRIMARY_NAME.str.contains(r"DATA ?CENT|\bDATACENTER|\bCOLO\b|EQUINIX|DIGITAL REALTY|CYRUSONE|"
                                                     r"EDGECONNEX|STACK INFRA|T5@|SERVERFARM|CORESITE|QUALITY TECHNOLOGY",
                                                     na=False, regex=True), "REGISTRY_ID"])
frs = fac[fac.REGISTRY_ID.isin(by_code | by_name)].copy()
air = set(prog.loc[prog.PGM_SYS_ACRNM.isin(["AIR", "AIRS/AFS", "EIS"]), "REGISTRY_ID"])
frs["air permit or emissions record"] = frs.REGISTRY_ID.isin(air)
frs["found by"] = np.where(frs.REGISTRY_ID.isin(by_code), "industry code", "name")
frs = frs.dropna(subset=["LATITUDE83", "LONGITUDE83"])
frs = gpd.GeoDataFrame(frs, geometry=gpd.points_from_xy(frs.LONGITUDE83.astype(float), frs.LATITUDE83.astype(float)),
                       crs=4326).to_crs(UTM)
frs = frs[frs.within(region.union_all())].copy()
print(f"{len(frs)} EPA-registered data center facilities in the region; "
      f"{frs['air permit or emissions record'].sum()} with an air permit or emissions record")
display(frs[["PRIMARY_NAME", "CITY_NAME", "found by", "air permit or emissions record"]].sort_values("CITY_NAME"))
""")

md(r"""
**Check the matches above.** Matching by name or industry code pulls in a few things that aren't data centers. The ones already dropped below were checked by name and address; add any others you find by REGISTRY_ID and rerun.

Some entries are construction or stormwater permits for campuses being built (substations, grading, "proposed data center"). Those are kept: they mark where new data centers are going.
""")

code(r"""
NOT_DATA_CENTERS = [           # REGISTRY_IDs dropped after checking the list above
    "110070029337",  # Nalco Water, Northlake: water treatment company
    "110072187864",  # ComEd Kehoe "data center duct package": utility conduit work along rights-of-way, no single site
    "110067265738",  # Colo Railroad Builders, Minooka: a railroad contractor (matched "COLO")
    "110013956530",  # Motorola Solutions, Schaumburg: corporate campus
    "110005887558",  # Citibank Data Center Operation, 711 W Monroe: old corporate record, can't confirm it's still a data center
]
frs = frs[~frs.REGISTRY_ID.isin(NOT_DATA_CENTERS)]

# combine: every OSM footprint, plus EPA facilities that aren't within 200 m of one
near_osm = gpd.sjoin_nearest(frs[["REGISTRY_ID", "geometry"]], osm[["geometry"]], max_distance=200, how="left")
frs_only = frs[frs.REGISTRY_ID.isin(near_osm.loc[near_osm.index_right.isna(), "REGISTRY_ID"])]
sites = pd.concat([
    osm.assign(label=osm.operator.fillna(osm.name))[["source", "label", "area_m2", "geometry"]],
    frs_only.assign(source="EPA registry", label=frs_only.PRIMARY_NAME.str.title(), area_m2=np.nan)[["source", "label", "area_m2", "geometry"]],
], ignore_index=True)
sites = gpd.GeoDataFrame(sites, crs=UTM)
print(f"{len(sites)} data center sites: {sites.source.value_counts().to_dict()}")

# campuses: buildings within CAMPUS_GAP of each other
blobs = gpd.GeoDataFrame(geometry=list(sites.buffer(CAMPUS_GAP / 2).union_all().geoms), crs=UTM)
blobs["campus"] = range(len(blobs))
sites = gpd.sjoin(sites, blobs, predicate="intersects", how="left").drop(columns="index_right")
sites = sites[~sites.index.duplicated()]
pl = places[["NAME", "geometry"]].rename(columns={"NAME": "town"})
sites = gpd.sjoin(sites, pl, predicate="intersects", how="left").drop(columns="index_right")
sites = sites[~sites.index.duplicated()]
sites["town"] = sites.town.fillna("unincorporated")
campus = sites.groupby("campus").agg(town=("town", lambda s: s.mode()[0]), buildings=("source", "size"),
                                     operators=("label", lambda s: ", ".join(sorted(set(s.dropna())))[:80]),
                                     footprint_m2=("area_m2", "sum"))
print(f"{len(campus)} campuses")
by_town = campus.groupby("town").agg(campuses=("buildings", "size"), buildings=("buildings", "sum"),
                                     footprint_m2=("footprint_m2", "sum")).sort_values("buildings", ascending=False)
by_town["million sq ft"] = by_town.footprint_m2 * 10.764 / 1e6
display(by_town.drop(columns="footprint_m2").head(20).round(2))
""")

md(r"""
**The state's tax-break list.** The Illinois Department of Commerce's *Data Center Investment Program 2025 Annual Report* lists all 34 projects approved from 2019 through 2025 by town. Typed in from the report's table (page 8); the PDF is downloaded alongside for reference. "Underserved" projects are in areas that qualify for an extra construction-wage credit.
""")

code(r"""
fetch("https://dceo.illinois.gov/content/dam/soi/en/web/dceo/aboutdceo/reportsrequiredbystatute/2025-data-centers-annual-report.pdf",
      "dceo_data_center_program_2025.pdf")
DCEO = [  # company, year, town, investment commitment ($), est. tax benefit ($), new jobs, underserved
    ("Digital Realty", 2020, "Franklin Park", 404_482_346, 25_280_147, 20, "Y"),
    ("STACK Infrastructure", 2020, "Elk Grove Village", 250_000_000, 15_625_000, 20, "N"),
    ("NTT Global Data Centers", 2020, "Itasca", 276_000_000, 17_250_000, 20, "N"),
    ("T5@Chicago II", 2020, "Elk Grove Village", 250_000_000, 15_625_000, 20, "N"),
    ("CoreSite", 2020, "Chicago", 250_000_000, 15_625_000, 20, "N"),
    ("Microsoft", 2020, "Elk Grove Village", 252_000_000, 15_750_000, 20, "N"),
    ("Microsoft", 2021, "Northlake", 388_134_927, 24_258_433, 20, "N"),
    ("Microsoft", 2021, "Hoffman Estates", 275_000_000, 17_187_500, 20, "N"),
    ("Quality Technology Services (QTS)", 2021, "Chicago", 250_000_000, 15_625_000, 20, "N"),
    ("Goldframe LLC", 2021, "DeKalb", 800_000_000, 50_000_000, 50, "Y"),
    ("SDC CHI I", 2021, "Elk Grove Village", 250_000_000, 15_625_000, 20, "Y"),
    ("Aligned Data Centers", 2021, "Northlake", 252_500_000, 15_781_250, 20, "N"),
    ("Digital Realty", 2021, "Elk Grove Village", 280_608_349, 17_538_022, 29, "Y"),
    ("CyrusOne (C1 Chicago)", 2022, "Aurora", 250_000_000, 15_625_000, 20, "N"),
    ("SDC CHI II Busse", 2022, "Elk Grove Village", 250_000_000, 15_625_000, 20, "Y"),
    ("MEDP Mission Critical Facility (Metro Edge)", 2023, "Chicago", 257_123_954, 16_070_247, 20, "Y"),
    ("Elk Grove Village Property LLC", 2023, "Elk Grove Village", 517_200_000, 32_325_000, 20, "N"),
    ("Serverfarm (SF CH1)", 2023, "Chicago", 285_000_000, 17_812_500, 29, "Y"),
    ("EdgeConneX", 2023, "Elk Grove Village", 250_000_000, 15_625_000, 20, "Y"),
    ("Aligned Data Centers (EGV)", 2023, "Elk Grove Village", 285_000_000, 17_812_500, 21, "N"),
    ("Chirisa Volo", 2023, "Volo", 262_000_000, 16_375_000, 20, "N"),
    ("Equinix", 2024, "Elk Grove Village", 250_000_000, 15_625_000, 20, "Y"),
    ("Iron Mountain Data Centers", 2024, "Des Plaines", 320_000_000, 20_000_000, 22, "Y"),
    ("T5@Chicago III", 2024, "Northlake", 252_000_000, 15_750_000, 20, "N"),
    ("C1 Chicago Aurora III", 2024, "Aurora", 250_000_000, 15_625_000, 20, "Y"),
    ("C1 Chicago 1 / C1 Chicago 2", 2024, "Wood Dale", 250_000_000, 15_625_000, 20, "N"),
    ("C1 Yorkville", 2024, "Yorkville", 250_000_000, 15_625_000, 20, "N"),
    ("T5@Chicago IV", 2025, "Grayslake", 250_000_000, 15_625_000, 20, "N"),
    ("2425 Busse Road LLC (CenterSquare ORD2)", 2025, "Elk Grove Village", 274_152_813, 17_134_551, 20, "Y"),
    ("4513 Western Avenue LLC (CenterSquare ORD4)", 2025, "Lisle", 258_374_703, 16_148_419, 20, "Y"),
    ("Oracle America", 2025, "Elk Grove Village", 555_000_000, 34_687_500, 20, "N"),
    ("HydraVault", 2025, "Chicago", 270_000_000, 16_875_000, 20, "Y"),
    ("EdgeConneX", 2025, "Elk Grove Village", 501_238_000, 31_327_375, 20, "Y"),
    ("SDC CHI III", 2025, "Elk Grove Village", 450_000_000, 28_125_000, 20, "Y"),
]
dceo = pd.DataFrame(DCEO, columns=["company", "year", "town", "investment", "tax benefit", "jobs", "underserved"])
# check the typing against the report's totals (its tax-benefit rows add to $1 more than its printed total: rounding)
assert len(dceo) == 34 and dceo.investment.sum() == 10_665_815_092 and dceo.jobs.sum() == 731
assert abs(dceo["tax benefit"].sum() - 666_613_443) <= 5 and (dceo.underserved == "Y").sum() == 16
t = dceo.groupby("town").agg(projects=("company", "size"), investment=("investment", "sum"),
                             tax_benefit=("tax benefit", "sum"), jobs=("jobs", "sum"),
                             underserved=("underserved", lambda s: (s == "Y").sum())).sort_values("projects", ascending=False)
t.loc["All 34"] = t.sum()
t["tax benefit per job"] = t.tax_benefit / t.jobs
display(t.style.format({"investment": "${:,.0f}", "tax_benefit": "${:,.0f}", "tax benefit per job": "${:,.0f}"}))
""")

md(r"""
## 2 · Who lives next door

Every 2020 Census block in the nine counties, with its population and housing units, placed at the block's internal point. A block counts as within a distance of a data center if that point is within that many meters of the nearest data center building (or EPA facility point, where there's no footprint). Large blocks are approximate; most residential blocks are small.
""")

code(r"""
blk_file = RAW / "blocks2020.csv"
if not blk_file.exists():
    url = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Tracts_Blocks/MapServer/2/query?"
    where = "STATE='17' AND COUNTY IN (" + ",".join(f"'{c}'" for c in COUNTIES) + ")"
    parts, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"where": where, "outFields": "GEOID,POP100,HU100,INTPTLAT,INTPTLON",
                                    "returnGeometry": "false", "orderByFields": "GEOID", "resultOffset": offset,
                                    "resultRecordCount": 10000, "f": "json"})
        feats = json.loads(urllib.request.urlopen(url + q, timeout=300).read())["features"]
        parts += [f["attributes"] for f in feats]
        offset += len(feats)
        print(f"blocks: {offset:,}", end="\r")
        if len(feats) < 10000:
            break
    pd.DataFrame(parts).to_csv(blk_file, index=False)
blk = pd.read_csv(blk_file, dtype={"GEOID": str})
blk = gpd.GeoDataFrame(blk, geometry=gpd.points_from_xy(blk.INTPTLON.astype(float), blk.INTPTLAT.astype(float)),
                       crs=4326).to_crs(UTM)
blk["bg"] = blk.GEOID.str[:12]
blk = gpd.sjoin_nearest(blk, sites[["campus", "geometry"]], distance_col="dist_m", how="left")
blk = blk[~blk.index.duplicated()].drop(columns="index_right")
print(f"{len(blk):,} blocks, {blk.POP100.sum():,.0f} people, {blk.HU100.sum():,.0f} housing units")

blk["where"] = np.where(blk.GEOID.str[:5].eq("17031") & blk.geometry.within(places.loc[places.NAME.eq("Chicago")].union_all()),
                       "Chicago", "suburbs and beyond")
ring = pd.DataFrame({f"within {r:,} m": {"people": blk.POP100[blk.dist_m <= r].sum(),
                                         "housing units": blk.HU100[blk.dist_m <= r].sum(),
                                         "blocks with residents": ((blk.dist_m <= r) & (blk.POP100 > 0)).sum()}
                     for r in RINGS}).T
display(ring.astype(int))
print("Split: Chicago (downtown 'carrier hotels' in dense neighborhoods) vs everywhere else (campuses near O'Hare and beyond)")
display(blk[blk.dist_m <= NEAR].groupby("where")[["POP100", "HU100"]].sum().rename(
    columns={"POP100": f"people within {NEAR} m", "HU100": f"homes within {NEAR} m"}).astype(int))
""")

md(r"""
**Campuses with the most neighbors** within 500 m.
""")

code(r"""
nb = blk[blk.dist_m <= NEAR].groupby("campus")[["POP100", "HU100"]].sum()
campus = campus.join(nb.rename(columns={"POP100": f"people within {NEAR} m", "HU100": f"homes within {NEAR} m"})).fillna(
    {f"people within {NEAR} m": 0, f"homes within {NEAR} m": 0})
display(campus.sort_values(f"people within {NEAR} m", ascending=False).head(20).round(0))
print("By town")
display(campus.groupby("town")[[f"people within {NEAR} m", f"homes within {NEAR} m"]].sum()
        .sort_values(f"people within {NEAR} m", ascending=False).head(15).astype(int))
""")

md(r"""
**What the neighborhoods are like.** ACS 2020-2024 block group data. Each block's people are given their block group's characteristics, then people within 500 m are compared with everyone in the nine counties.
""")

code(r"""
acs_file = RAW / "acs2024_bg.csv"
VARS = {"B19013_001E": "median household income", "B03002_001E": "population", "B03002_003E": "white", "B03002_004E": "Black",
        "B03002_006E": "Asian", "B03002_012E": "Hispanic or Latino", "B25003_001E": "occupied", "B25003_003E": "renter",
        "B17010_001E": "families", "B17010_002E": "families in poverty"}
if not acs_file.exists():
    frames = []
    for c in COUNTIES:
        r = requests.get("https://api.census.gov/data/2024/acs/acs5", timeout=120,
                         params={"get": ",".join(VARS), "for": "block group:*", "in": f"state:17 county:{c}", "key": CENSUS_KEY})
        r.raise_for_status()
        j = r.json(); frames.append(pd.DataFrame(j[1:], columns=j[0]))
    pd.concat(frames).to_csv(acs_file, index=False)
acs = pd.read_csv(acs_file, dtype=str)
acs["bg"] = acs.state + acs.county + acs.tract + acs["block group"]
acs = acs.set_index("bg")[list(VARS)].apply(pd.to_numeric, errors="coerce").rename(columns=VARS)
acs.loc[acs["median household income"] < 0, "median household income"] = np.nan
share = pd.DataFrame({k: acs[k] / acs["population"] for k in ["white", "Black", "Asian", "Hispanic or Latino"]})
share["renters (households)"] = acs.renter / acs.occupied
share["families in poverty"] = acs["families in poverty"] / acs.families
share["median household income"] = acs["median household income"]
b = blk.join(share, on="bg")

def profile(d):
    w = d.POP100
    out = {k: np.average(d[k].fillna(d[k].median()), weights=w) for k in share.columns}
    return pd.Series(out)
near = b.dist_m <= NEAR
cmp = pd.DataFrame({f"within {NEAR} m, Chicago": profile(b[near & b["where"].eq("Chicago")]),
                    "all of Chicago": profile(b[b["where"].eq("Chicago") & (b.POP100 > 0)]),
                    f"within {NEAR} m, suburbs": profile(b[near & b["where"].ne("Chicago")]),
                    "all suburbs (nine counties)": profile(b[b["where"].ne("Chicago") & (b.POP100 > 0)]),
                    f"within {NEAR} m, everywhere": profile(b[near]),
                    "all nine counties": profile(b[b.POP100 > 0])})
pct = cmp.index != "median household income"
display(pd.concat([(100 * cmp[pct]).round(1), cmp[~pct].round(-2)]))
print("(median household income: people-weighted average of block group medians)")
""")

md(r"""
**Schools nearby.** From the measles project's 2025-26 school locations.
""")

code(r"""
if SCHOOLS.exists():
    sch = gpd.read_file(SCHOOLS).to_crs(UTM)
    sch = sch[sch.within(region.union_all())]
    sch = gpd.sjoin_nearest(sch, sites[["campus", "geometry"]], distance_col="dist_m", how="left")
    sch = sch[~sch.index.duplicated()]
    near_sch = sch[sch.dist_m <= RINGS[-1]].sort_values("dist_m")
    print(f"{(sch.dist_m <= NEAR).sum()} schools within {NEAR} m, {len(near_sch)} within {RINGS[-1]:,} m "
          f"({near_sch.enroll.sum():,.0f} students)")
    display(near_sch[["facility", "City", "sector", "enroll", "dist_m"]].round(0).head(30))
else:
    print("measles-schools results not found; skipping")
""")

md(r"""
## 3 · How much power

ComEd's own sales to its customers, from EIA-861, every year 2016-2025. ComEd's territory covers northern Illinois, including all nine counties here. Residential customers buy either from ComEd ("bundled") or from another supplier with ComEd delivering ("delivery"); both are counted.
""")

code(r"""
def eia_year(y):
    for url in (f"https://www.eia.gov/electricity/data/eia861/zip/f861{y}.zip",
                f"https://www.eia.gov/electricity/data/eia861/archive/zip/f861{y}.zip"):
        try:
            z = zipfile.ZipFile(fetch(url, f"eia861_{y}.zip"))
            break
        except Exception as err:
            (RAW / f"eia861_{y}.zip").unlink(missing_ok=True)
    name = [n for n in z.namelist() if re.match(rf"Sales_Ult_Cust_{y}\.xlsx", n.split("/")[-1])][0]
    d = pd.read_excel(z.open(name), header=2)
    d = d[d["Utility Name"].astype(str).str.contains("Commonwealth Edison") & d.State.eq("IL")]
    num = lambda c: pd.to_numeric(d[c], errors="coerce").sum()
    return {"year": y, "residential MWh": num("Megawatthours"), "residential customers": num("Count"),
            "residential revenue $": 1000 * num("Thousand Dollars"),
            "residential bundled MWh": pd.to_numeric(d.loc[d.Part.eq("A"), "Megawatthours"], errors="coerce").sum(),
            "residential bundled revenue $": 1000 * pd.to_numeric(d.loc[d.Part.eq("A"), "Thousand Dollars"], errors="coerce").sum(),
            "all sectors MWh": num("Megawatthours.4")}

eia = pd.DataFrame([eia_year(y) for y in EIA_YEARS]).set_index("year")
eia["avg home kWh/yr"] = 1000 * eia["residential MWh"] / eia["residential customers"]
eia["avg home kW (around the clock)"] = eia["avg home kWh/yr"] / 8760
eia["bundled residential ¢/kWh"] = 100 * eia["residential bundled revenue $"] / (1000 * eia["residential bundled MWh"])
eia["all ComEd sales, avg GW"] = eia["all sectors MWh"] / 8760 / 1000
display(eia[["residential customers", "avg home kWh/yr", "avg home kW (around the clock)",
             "bundled residential ¢/kWh", "all ComEd sales, avg GW"]].round(2))
""")

md(r"""
**Putting the requests in homes.** A data center runs around the clock, so a gigawatt of data center load uses about as much electricity in a year as this many average ComEd homes. This treats every requested gigawatt as running flat out all year, which real data centers don't quite do; it's an upper-bound comparison, and most requests in a pipeline never get built.
""")

code(r"""
latest = eia.iloc[-1]
DEMAND["as many homes as"] = DEMAND.GW * 1e6 / latest["avg home kW (around the clock)"]
DEMAND["vs all ComEd sales today"] = DEMAND.GW / latest["all ComEd sales, avg GW"]
print(f"{eia.index[-1]}: {latest['residential customers']:,.0f} ComEd residential customers, average home "
      f"{latest['avg home kWh/yr']:,.0f} kWh a year = {latest['avg home kW (around the clock)']:.2f} kW around the clock; "
      f"all ComEd customers together average {latest['all ComEd sales, avg GW']:.1f} GW")
display(DEMAND.style.format({"GW": "{:.1f}", "as many homes as": "{:,.0f}", "vs all ComEd sales today": "{:.0%}"}))
""")

md(r"""
## 4 · Map

Data center buildings and the 500 m around them, with homes shaded by how many people live in each block. All nine counties, and the O'Hare cluster up close.
""")

code(r"""
fig, axes = plt.subplots(1, 2, figsize=(16, 9))
for ax, zoom in zip(axes, [None, "ohare"]):
    region.plot(ax=ax, color="#f2f2f2", edgecolor="white")
    near = blk[(blk.dist_m <= NEAR) & (blk.POP100 > 0)]
    near.plot(ax=ax, color="#e6550d", markersize=np.clip(near.POP100 / 10, 1, 40), alpha=0.6)
    gpd.GeoSeries(sites.buffer(NEAR).union_all(), crs=UTM).boundary.plot(ax=ax, color="#3182bd", linewidth=0.6)
    sites.plot(ax=ax, color="#08306b", markersize=6)
    if zoom:
        c = sites[sites.town.eq("Elk Grove Village")].union_all().centroid
        ax.set_xlim(c.x - 9000, c.x + 9000); ax.set_ylim(c.y - 7000, c.y + 7000)
        ax.set_title("O'Hare / Elk Grove Village area", loc="left")
    else:
        ax.set_title(f"Data centers (navy), {NEAR} m around them (blue line), people living inside (orange)", loc="left")
    ax.set_axis_off()
fig.savefig(FIG / "data_centers_neighbors_map.png", dpi=150, bbox_inches="tight")
plt.show()
""")

md(r"""
## 5 · Save
""")

code(r"""
sites.to_file(OUT / "data_center_sites.gpkg")
campus.to_csv(RES / "campuses.csv")
by_town.to_csv(RES / "sites_by_town.csv")
dceo.to_csv(RES / "dceo_tax_break_projects.csv", index=False)
ring.to_csv(RES / "people_near_data_centers.csv")
cmp.to_csv(RES / "neighbors_profile.csv")
eia.to_csv(RES / "comed_eia861.csv")
DEMAND.to_csv(RES / "data_center_demand_vs_homes.csv", index=False)
if SCHOOLS.exists():
    near_sch[["facility", "City", "sector", "enroll", "dist_m"]].to_csv(RES / "schools_near_data_centers.csv", index=False)
print("saved")
""")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3 (geo)", "language": "python", "name": "python3"}},
      "nbformat": 4, "nbformat_minor": 5}
out = Path(__file__).resolve().parents[1] / "notebooks" / "01-data-centers.ipynb"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(nb, indent=1))
print("wrote", out)
