# Who Lives Next to Chicagoland's Data Centers?

The Chicago area is one of the country's biggest data center markets, and many more are planned. This project maps every data center site I could find in nine counties (Cook, DuPage, Kane, Lake, McHenry, Will, Kendall, DeKalb and Grundy), counts and describes the people who live within 250 m, 500 m and 1 km of them, and puts the region's data center power requests next to what an average ComEd home uses.

Write-up: https://bergstromgis.com/work/data-centers.html

| Finding | |
|---|---|
| Data center sites / campuses | 85 / 58 |
| People (homes) within 500 m of a data center building | 50,490 (26,186) |
| ... of them in Chicago / suburbs | 32,964 / 17,526 |
| Hispanic or Latino, near suburban data centers / all suburbs | 33% / 22% |
| Families in poverty, near suburban data centers / all suburbs | 10% / 6% |
| Typical household income, near Chicago data centers / all of Chicago | $114,000 / $88,000 |
| Schools within 1 km (students) | 43 (about 19,600) |
| Average ComEd home, 2025 | 7,463 kWh a year (0.85 kW around the clock) |
| ComEd bundled residential price, 2016 / 2025 | 12.2 / 17.7 cents per kWh |
| All ComEd sales, 2025 average | 9.9 GW |
| Data center load at ComEd: in use now / high-probability / plus pipeline | about 0.8 / 9 / 23 GW |

## Data

- **Data center buildings:** OpenStreetMap, via the Overpass API (`building`, `telecom` or `industrial` tagged as a data center).
- **Data center facilities and air permits:** U.S. EPA Facility Registry Service, Illinois state file, matched by industry code (NAICS 5182) or name. A few false matches are excluded by ID in the notebook.
- **Tax break projects:** Illinois DCEO, Data Center Investment Program annual report, 2025 (34 projects, typed in and checked against the report's totals).
- **Population and homes:** U.S. Census Bureau, 2020 Census blocks (TIGERweb).
- **Income, race and ethnicity, renting, poverty:** American Community Survey 2020-2024 5-year estimates, by block group, via the Census API (needs a free key in `~/.census_api_key`).
- **Schools:** the geocoded 2025-26 school file from [measles-schools](https://github.com/dulcetberg/measles-schools).
- **ComEd customers, sales and prices:** U.S. EIA Form EIA-861, 2016 to 2025.
- **Data center load at ComEd (GW):** Exelon, Fall 2026 Investor Presentation (December 2026), slide 27, entered by hand in the notebook. The 2026 load in use is read from the slide's chart.

The downloads aren't in this repo; the notebook fetches them.

## How it works

1. `notebooks/01-data-centers.ipynb` finds the sites, groups buildings within 150 m into campuses, measures the distance from every census block to the nearest data center building, compares the people near data centers with the wider area (Chicago and the suburbs separately), finds nearby schools, and reads ten years of ComEd's EIA-861 reports. The first run takes about 5 minutes.
2. `make_figures.py` draws the dark figures for the write-up from the saved results.

`.tools/` holds the script that generates the notebook, and `site/` holds the scripts that build the page on bergstromgis.com.

## Caveats

Only data centers in OpenStreetMap or the EPA registry are included. Distance is measured from building outlines where OpenStreetMap has them, and from a point otherwise. Living near a data center is not the same as being affected by one; this measures who is close. ACS figures for small areas have wide margins of error. The gigawatt "as many homes as" comparisons assume flat-out use all year, so they're upper limits, and most requests in a pipeline never get built.

Analysis by Brian Bergstrom.
