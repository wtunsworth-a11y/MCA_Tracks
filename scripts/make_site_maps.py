"""Village footprints over Sentinel-2, one figure per site.

    python3 scripts/make_site_maps.py [site ...]

Writes outputs/access/fig_<site>_s2.png. With no argument it draws them all.
Adding a site is one entry in SITES - this started as a one-off for Awaru and
was generalised the moment a second was asked for, rather than copied.

Will, 12 Nov 2026: "Show me Awaru on a stellite overlay to the extent where i
can see Numba and Kawowoki as well."

Awaru is the village that had no position in this repository at all, so its old
airstrip was filed at Kaura 1.63 km away - plausible only because the WARD is
Kaura. Its polygon came from Will's village_footprints.kml on 12 Nov. Numba sits
2.6 km north of it and Kawowoki 3.1 km south, so a window holding all three also
holds Kaura, Koeno and Sakarina, which is useful: it shows the ward boundary
problem in one view.

Imagery as in fetch_s2_airstrips.py: the AWS Open Data bucket
sentinel-cogs.s3.us-west-2.amazonaws.com, anonymous, windowed over HTTP, tile
T55LFK (band L - M is the equator to 8 S). Scene of 31 July 2026, the one recent
date with no cloud over this corner of the plateau.

Ten metres per pixel. Footprint outlines are Will's; everything else is
positioned from Russell's recordings.
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("VSI_CACHE", "TRUE")

import numpy as np
import rasterio
from rasterio.windows import from_bounds
from pyproj import Transformer
from shapely.geometry import shape, box

ROOT = Path(__file__).resolve().parent.parent
OUTDIR = ROOT / "outputs" / "access"
SCENE = ("https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs"
         "/55/L/FK/2026/7/S2B_55LFK_20260731_0_L2A")
DATE = "31 July 2026"

SITES = {
    "awaru": dict(
        west=148.3485, east=148.4075, south=-9.1105, north=-9.0420,
        focus=("Awaru",), figsize=(11.5, 13.0),
        title="Awaru, with Numba and Kawowoki",
        note="Awaru had no position here at all until 12 Nov, so its old "
             "airstrip was filed at Kaura 1.63 km away - the WARD is Kaura, "
             "which is why the wrong answer read well."),
    "toma": dict(
        west=148.3930, east=148.4480, south=-9.2205, north=-9.1985,
        focus=("Toma",), figsize=(15.0, 7.2),
        title="Toma and Biriri — Zone 9, recorded 6 November 2026",
        note="Zone 9 arrived 8 Nov and was the last Drive data unused. Toma "
             "Aid Post is CLOSED, Toma Primary School is working with 2 of its "
             "6 buildings vacant, and Toma Elementary School was seen only "
             "through a teacher's house."),
    "dea": dict(
        west=148.3105, east=148.3475, south=-9.0735, north=-9.0475,
        focus=("Dea", "Ugunomo"), figsize=(14.0, 10.4),
        title="Dea and Ugunomo, with the facility cluster",
        note="Every Dea and Ugunomo facility sits 0.63-0.77 km NORTH-EAST of "
             "both outlines, in one tight group. Two outlines 10 m apart in "
             "distance were deciding which village each belonged to."),
    "gora": dict(
        west=148.140, east=148.252, south=-9.075, north=-8.993,
        focus=("Kinado", "Kero", "Gorobuna"), figsize=(21.0, 7.4),
        villages=True,
        # DIFFERENT TILE. 55LFK stops at lat -9.0412 and Gora is at -9.000,
        # so FK returned a window clipped to 338 of 900 rows - read the
        # bounds, do not assume the MCA is all one tile. 55LFL runs
        # -9.1341..-8.1376 and holds this whole window on its own.
        # Cloud: the usual 31 July scene is 85% cloud here; 26 July 2026 on
        # FL is 0.3%, measured on SCL across 39 scenes.
        scene=("https://sentinel-cogs.s3.us-west-2.amazonaws.com/"
               "sentinel-s2-l2a-cogs/55/L/FL/2026/7/S2C_55LFL_20260726_0_L2A"),
        date="26 July 2026",
        # Three panels because the two clusters are a few hundred metres
        # across and 10 km apart: one window put them both in a corner with
        # the labels on top of each other.
        label_fs=1.0,
        panels=[
            dict(west=148.2274, east=148.2474, south=-9.0082, north=-8.9956,
                 title="Gora — schools, aid post site, old airstrip,\n"
                       "and four hamlets. Wholly inside the MCA."),
            dict(west=148.1416, east=148.1616, south=-9.0396, north=-9.0270,
                 title="Gorobuna — village, school and teacher's house,\n"
                       "1.0 km inside the MCA, 83 m from the district line."),
            dict(west=148.140, east=148.200, south=-9.072, north=-9.026,
                 title="Where the Gorobuna OUTLINE sits: 5.5 km south-east\n"
                       "of the Gorobuna Russell walked into."),
        ],
        title="Gora and Gorobuna — Zone 10, recorded 25-28 November 2026",
        note="Every point Russell recorded falls INSIDE the MCA - Gorobuna "
             "village by 1.0 km, the Gora cluster by 5.8 km. There is no "
             "Afore LLG boundary to draw: OSM does not carry PNG's LLG level, "
             "so the dashed line is the DISTRICT above it, and at 83 m from "
             "Gorobuna village an OSM admin line is not survey-grade - treat "
             "it as indicative. The outline named Gorobuna is 5.5 km from the "
             "Gorobuna that Russell stood in and 2.9 km from Rojebe, the "
             "hamlet he calls Gorobuna's; it matches none of the three. There "
             "is no outline named Gora at all: the two in that ward are "
             "Kinado and Kero, both of which he calls hamlets OF Gora, and "
             "the Gora schools fall inside them."),
}


def imagery(WEST, EAST, SOUTH, NORTH, scene=SCENE):
    t = Transformer.from_crs("EPSG:4326", "EPSG:32755", always_xy=True)
    x0, y0 = t.transform(WEST, SOUTH)
    x1, y1 = t.transform(EAST, NORTH)
    chans, tf = [], None
    for b in ("B04", "B03", "B02"):
        with rasterio.open(f"/vsicurl/{scene}/{b}.tif") as ds:
            win = from_bounds(x0, y0, x1, y1, ds.transform)
            chans.append(ds.read(1, window=win).astype("float32"))
            tf = ds.window_transform(win)
    return np.dstack(chans), tf, (x0, x1, y0, y1)


def stretch(a):
    lo, hi = np.percentile(a, 2), np.percentile(a, 98)
    return np.clip((a - lo) / (hi - lo), 0, 1) ** 0.85

def render(ax, fig, win_cfg, cfg, label_fs=1.0):
    """Draw one geographic window onto one axes. Returns (footprints, facilities,
    settlements).

    Split out of draw() when Zone 10 arrived: its two clusters are a few
    hundred metres across and 10 km apart, so a single window put everything
    in one corner with the labels on top of each other. Panels are the fix,
    and a panel is just this function again.
    """
    import csv
    from matplotlib.patheffects import withStroke

    WEST, EAST = win_cfg["west"], win_cfg["east"]
    SOUTH, NORTH = win_cfg["south"], win_cfg["north"]
    FOCUS = set(cfg["focus"])

    rgb, tf, (x0, x1, y0, y1) = imagery(WEST, EAST, SOUTH, NORTH,
                                        cfg.get("scene", SCENE))
    img = np.dstack([stretch(rgb[:, :, i]) for i in range(3)])

    t = Transformer.from_crs("EPSG:4326", "EPSG:32755", always_xy=True)
    win = box(WEST, SOUTH, EAST, NORTH)

    ax.imshow(img, extent=[x0, x1, y0, y1], origin="upper",
              interpolation="bilinear")
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)

    halo = [withStroke(linewidth=3.2, foreground="black")]
    # The limits MUST be set before the first draw or every extent comes back
    # in default axes space and the collision test is nonsense - written
    # wrong twice here already.
    fig.canvas.draw()
    placed = []

    def put(x, y, text, **kw):
        """Place text at the first offset that does not overlap what is there."""
        for dx, dy in ((0, 13), (0, -15), (15, 0), (-15, 0), (13, 13),
                       (-13, -13), (13, -13), (-13, 13), (0, 28), (0, -30),
                       (28, 0), (-28, 0), (24, 24), (-24, -24), (24, -24),
                       (-24, 24), (0, 44), (0, -46)):
            t_ = ax.annotate(text, (x, y), xytext=(dx, dy),
                             textcoords="offset points",
                             ha="center" if abs(dx) < 5 else
                                ("left" if dx > 0 else "right"),
                             va="center", path_effects=halo, **kw)
            fig.canvas.draw()
            bb = t_.get_window_extent().expanded(1.06, 1.20)
            if not any(bb.overlaps(o) for o in placed):
                placed.append(bb)
                return t_
            t_.remove()
        t_ = ax.annotate(text, (x, y), xytext=(0, 13),
                         textcoords="offset points", ha="center", va="center",
                         path_effects=halo, **kw)
        fig.canvas.draw()
        placed.append(t_.get_window_extent())
        return t_

    # Administrative and protected-area lines, clipped to the window. Drawn
    # under everything else so they never hide a recorded point.
    #
    # The MCA boundary is the WDPA polygon. The district is OSM's Ijivitari -
    # NOT the Afore LLG, which Will asked for and which OSM does not carry at
    # all. See the comment in ijivitari_district.geojson.
    for path, colour, style, lw, lab in (
            ("MCA_boundary_WDPA_555651673.geojson", "#ff35d0", "-", 3.0,
             "MCA boundary"),
            ("ijivitari_district.geojson", "#ffffff", (0, (7, 4)), 2.0,
             "Ijivitari District"),
    ):
        src = (ROOT / "data" / "raw" / path)
        if not src.exists():
            src = ROOT / "data" / "reference" / path
        if not src.exists():
            continue
        for f in json.loads(src.read_text())["features"]:
            g = shape(f["geometry"])
            if not g.intersects(win):
                continue
            clipped = g.boundary.intersection(win)
            parts = (clipped.geoms if hasattr(clipped, "geoms") else [clipped])
            for seg in parts:
                if seg.is_empty or seg.geom_type not in ("LineString",
                                                         "LinearRing"):
                    continue
                xs, ys = zip(*[t.transform(a, b) for a, b in seg.coords])
                ax.plot(xs, ys, lw=lw, ls=style, color=colour, zorder=6,
                        solid_capstyle="round")
                mid = len(xs) // 2
                put(xs[mid], ys[mid], lab, fontsize=8.4 * label_fs,
                    color=colour, fontweight="bold", zorder=7)

    gj = json.loads((ROOT / "data" / "reference" /
                     "village_footprints.geojson").read_text())
    shown = 0
    for f in gj["features"]:
        g = shape(f["geometry"])
        if not g.intersects(win):
            continue
        shown += 1
        name = f["properties"]["village"]
        ward = f["properties"]["ward"]
        focus = name in FOCUS
        for poly in (g.geoms if g.geom_type == "MultiPolygon" else [g]):
            xs, ys = zip(*[t.transform(a, b) for a, b in poly.exterior.coords])
            ax.plot(xs, ys, lw=2.6 if focus else 1.6,
                    color="#ffd400" if focus else "#49e0ff", zorder=5)
            ax.fill(xs, ys, color="#ffd400" if focus else "#49e0ff",
                    alpha=0.17 if focus else 0.09, zorder=4)
        c = g.centroid
        cx, _ = t.transform(c.x, c.y)
        _, top = t.transform(c.x, g.bounds[3])
        put(cx, top, f"{name}\nward {ward} · {f['properties']['area_ha']} ha",
            fontsize=10.0 * label_fs if focus else 8.0 * label_fs,
            fontweight="bold" if focus else "normal",
            color="#ffd400" if focus else "white", zorder=7)

    n_fac = 0
    with (ROOT / "outputs" / "gis" /
          "mca_government_facilities.csv").open() as fh:
        for r in csv.DictReader(l for l in fh if not l.startswith("#")):
            lon, lat = float(r["longitude"]), float(r["latitude"])
            if not (WEST <= lon <= EAST and SOUTH <= lat <= NORTH):
                continue
            n_fac += 1
            fx, fy = t.transform(lon, lat)
            ax.plot(fx, fy, marker="o", ms=6.5, mfc="#ff4d4d", mec="white",
                    mew=1.3, zorder=8)
            put(fx, fy, r["name"], fontsize=7.6 * label_fs, color="white",
                zorder=9)

    # Settlements as RECORDED IN THE FIELD. Not the same thing as a facility
    # and not the same thing as an outline, which is the whole point of
    # Zone 10: the outlines and the ground disagree.
    n_vil = 0
    if cfg.get("villages"):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from place_kinds import is_settlement
        from waypoint_drops import load_waypoints
        seen = set()
        for r in load_waypoints():
            name = (r.get("name") or "").strip()
            if not name or not is_settlement(name):
                continue
            try:
                lon, lat = float(r["lon"]), float(r["lat"])
            except (TypeError, ValueError, KeyError):
                continue
            if not (WEST <= lon <= EAST and SOUTH <= lat <= NORTH):
                continue
            if (round(lon, 6), round(lat, 6)) in seen:
                continue
            seen.add((round(lon, 6), round(lat, 6)))
            n_vil += 1
            vx, vy = t.transform(lon, lat)
            ax.plot(vx, vy, marker="s", ms=7.0, mfc="#8cff6b", mec="black",
                    mew=1.2, zorder=8)
            put(vx, vy, name, fontsize=7.8 * label_fs, color="#8cff6b",
                fontweight="bold", zorder=9)

    # scale bar, sized to the window rather than fixed at 1 km
    span = x1 - x0
    bar = 1000 if span > 3000 else 500
    ax.plot([x0 + span * 0.04, x0 + span * 0.04 + bar],
            [y0 + (y1 - y0) * 0.05] * 2, lw=4, color="white",
            solid_capstyle="butt", zorder=10)
    ax.annotate(f"{bar} m" if bar == 500 else "1 km",
                (x0 + span * 0.04 + bar / 2, y0 + (y1 - y0) * 0.05 + span * 0.012),
                ha="center", fontsize=9, color="white", path_effects=halo,
                zorder=10)
    ax.set_xticks([])
    ax.set_yticks([])
    for s_ in ax.spines.values():
        s_.set_visible(False)
    return shown, n_fac, n_vil


def legend_handles():
    from matplotlib.lines import Line2D
    return [
        Line2D([], [], marker="s", ls="", mfc="#8cff6b", mec="black", ms=8,
               label="village or hamlet, recorded on the ground"),
        Line2D([], [], marker="o", ls="", mfc="#ff4d4d", mec="white", ms=8,
               label="government facility, recorded on the ground"),
        Line2D([], [], color="#ffd400", lw=2.6,
               label="village outline drawn beforehand"),
        Line2D([], [], color="#ff35d0", lw=3.0, label="MCA boundary (WDPA)"),
        Line2D([], [], color="#888", lw=2.0, ls=(0, (7, 4)),
               label="Ijivitari District (OSM) — no LLG boundary exists"),
    ]


def draw(key, cfg):
    import matplotlib.pyplot as plt

    date = cfg.get("date", DATE)
    OUT = OUTDIR / f"fig_{key}_s2.png"
    panels = cfg.get("panels")

    if not panels:
        fig, ax = plt.subplots(figsize=cfg["figsize"], dpi=200)
        shown, n_fac, n_vil = render(ax, fig, cfg, cfg)
        if cfg.get("villages"):
            ax.legend(handles=legend_handles(), loc="upper right",
                      fontsize=8.6, framealpha=0.82, facecolor="#111",
                      edgecolor="none", labelcolor="white")
        ax.set_title(f"{cfg['title']} — Sentinel-2, {date}", fontsize=14,
                     pad=10)
        px = ""
    else:
        # Panels share one figure. Widths follow each window's real aspect so
        # no panel is silently stretched - a stretched map is a lying map.
        import matplotlib.gridspec as gridspec
        n = len(panels)
        aspects = []
        for p in panels:
            t_ = Transformer.from_crs("EPSG:4326", "EPSG:32755",
                                      always_xy=True)
            ax0, ay0 = t_.transform(p["west"], p["south"])
            ax1, ay1 = t_.transform(p["east"], p["north"])
            aspects.append((ax1 - ax0) / (ay1 - ay0))
        fig = plt.figure(figsize=cfg["figsize"], dpi=200)
        gs = gridspec.GridSpec(1, n, figure=fig, width_ratios=aspects,
                               wspace=0.04)
        shown = n_fac = n_vil = 0
        for i, p in enumerate(panels):
            ax = fig.add_subplot(gs[0, i])
            a, b, c = render(ax, fig, p, cfg, cfg.get("label_fs", 1.0))
            shown += a
            n_fac += b
            n_vil += c
            ax.set_title(p["title"], fontsize=11.5, pad=6)
        fig.legend(handles=legend_handles(), loc="lower center",
                   ncol=5, fontsize=9.0, framealpha=0.0,
                   bbox_to_anchor=(0.5, 0.045))
        fig.suptitle(f"{cfg['title']} — Sentinel-2, {date}", fontsize=15,
                     y=0.98)
        px = ""

    fig.text(0.5, 0.012,
             cfg["note"] + "  |  Outlines from village_footprints.kml (Will, "
             "12 Nov 2026); everything else positioned by Russell on the "
             "ground. Imagery 10 m/pixel — outlines are extent, not survey.",
             ha="center", fontsize=7.6, color="#444", wrap=True)
    OUTDIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"wrote {OUT.relative_to(ROOT)}  ({shown} footprints, "
          f"{n_fac} facilities, {n_vil} settlements){px}")


def main():
    import matplotlib
    matplotlib.use("Agg")
    want = sys.argv[1:] or list(SITES)
    for key in want:
        if key not in SITES:
            print(f"  no such site: {key} (have {', '.join(SITES)})")
            continue
        draw(key, SITES[key])
    return 0


if __name__ == "__main__":
    sys.exit(main())
