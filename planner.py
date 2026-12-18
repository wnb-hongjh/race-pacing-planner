"""
Race Pacing Planner - calculation functions.

Reads a running course (GPX), analyzes elevation and grade, and splits a goal
finish time into target paces so that the effort stays even on hills.
The effort model comes from Minetti et al. (2002), J Appl Physiol 93: 1039-1046.
"""
import gpxpy
import math
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import TwoSlopeNorm

KM = 1000          # meters in 1 km
MILE = 1609.344    # meters in 1 mile


# ---------------------------------------------------------------- reading data

def parse_gpx(gpx_file):
    """
    Read a GPX file (a file name or an opened file) and return every point.
    :param gpx_file: file name, or a file-like object such as an uploaded file
    :return: lats (list of latitudes), lons (list of longitudes), eles (list of elevations in m)
    """
    if isinstance(gpx_file, str):
        with open(gpx_file, encoding="utf-8") as f:
            gpx = gpxpy.parse(f)
    else:
        text = gpx_file.read()
        if isinstance(text, bytes):
            text = text.decode("utf-8")
        gpx = gpxpy.parse(text)

    lats = []
    lons = []
    eles = []
    for track in gpx.tracks:
        for seg in track.segments:
            for point in seg.points:
                lats.append(point.latitude)
                lons.append(point.longitude)
                eles.append(point.elevation)
    if len(lats) < 2:
        raise ValueError("The GPX file needs at least 2 track points.")
    if None in eles:
        raise ValueError("Some points have no elevation. Export the GPX with elevation data.")
    return lats, lons, eles


def haversine(lat1, lon1, lat2, lon2):
    """
    Distance between two points on the Earth.
    :return: distance (m)

    >>> round(haversine(40.252136, -111.660305, 40.251602, -111.66031), 1)
    59.4
    """
    R = 6371000
    arc = math.sin(math.radians(lat2 - lat1) / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * (math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * R * math.asin(math.sqrt(arc))


def compute_distance(lats, lons):
    """
    Cumulative distance from the start to each point.
    :return: list of cumulative distances (m), starting at 0

    >>> [round(d, 1) for d in compute_distance([40.252136, 40.251602, 40.251512], [-111.660305, -111.66031, -111.660173])]
    [0, 59.4, 74.7]
    """
    distance_gap = [0]
    for i in range(len(lats) - 1):
        distance_gap.append(distance_gap[i] + haversine(lats[i], lons[i], lats[i + 1], lons[i + 1]))
    return distance_gap


# ---------------------------------------------------------------- course shape

def resampling(dists, eles, gap=100):
    """
    Re-space the course evenly (every 100 m) with linear interpolation.
    The finish point is always included, so the last section can be shorter than 100 m.
    :return: resampled_dists (array, m), resampled_eles (array, m)

    >>> d, e = resampling([0, 150, 250], [100, 115, 105])
    >>> d.tolist(), e.tolist()
    ([0.0, 100.0, 200.0, 250.0], [100.0, 110.0, 110.0, 105.0])
    """
    resampled_dists = np.arange(dists[0], dists[-1], gap, dtype=float)
    if dists[-1] - resampled_dists[-1] > 1e-9:
        resampled_dists = np.append(resampled_dists, float(dists[-1]))
    resampled_eles = np.interp(resampled_dists, dists, eles)
    return resampled_dists, resampled_eles


def compute_grade(dists, eles):
    """
    Grade (%) of each section: rise / run * 100. Zero-length sections get 0.

    >>> compute_grade([0, 100, 200], [100, 105, 102])
    [5.0, -3.0]
    """
    grades = []
    for i in range(len(dists) - 1):
        eles_diff = eles[i + 1] - eles[i]
        dists_diff = dists[i + 1] - dists[i]
        if dists_diff == 0:
            grades.append(0)
        else:
            grades.append(float(eles_diff / dists_diff * 100))
    return grades


def elevation_gain_loss(eles):
    """
    Total climb and total descent (m).

    >>> elevation_gain_loss([100, 110, 105, 120])
    (25, 5)
    """
    gain = 0
    loss = 0
    for i in range(len(eles) - 1):
        diff = eles[i + 1] - eles[i]
        if diff > 0:
            gain += diff
        else:
            loss -= diff
    return gain, loss


# ---------------------------------------------------------------- effort model

def minetti_cost(grade_percent):
    """
    Energy cost of running (J/kg/m) at a grade, from Minetti et al. (2002).
    Valid for grades between -45% and +45%.

    >>> minetti_cost(0)
    3.6
    >>> round(minetti_cost(5), 3)
    4.685
    """
    i = grade_percent / 100
    return 155.4 * i ** 5 - 30.4 * i ** 4 - 43.3 * i ** 3 + 46.3 * i ** 2 + 19.5 * i + 3.6


def effort_factors(grades):
    """
    How many times harder each section is than flat ground (flat = 1.0).

    >>> [round(f, 2) for f in effort_factors([0, 5, -20])]
    [1.0, 1.3, 0.5]
    """
    flat_cost = minetti_cost(0)
    factors = []
    for g in grades:
        factors.append(minetti_cost(g) / flat_cost)
    return factors


def computing_segment_times(dists, factors, goal_second):
    """
    Split the goal time into a target time for each section.
    flat pace = goal time / sum(section length * factor)
    section time = flat pace * factor * section length
    :return: list of section times (s), flat pace (s per m)

    >>> times, flat = computing_segment_times([0, 100, 200, 300], [1.0, 1.5, 0.5], 120)
    >>> times, flat
    ([40.0, 60.0, 20.0], 0.4)
    """
    gap_list = []
    for i in range(len(dists) - 1):
        gap_list.append(float(dists[i + 1] - dists[i]))
    total = 0
    for i in range(len(gap_list)):
        total += gap_list[i] * factors[i]
    flat_pace = goal_second / total     # seconds per meter on flat ground
    segment_times = []
    for j in range(len(factors)):
        segment_times.append(gap_list[j] * factors[j] * flat_pace)
    return segment_times, flat_pace


def compute_splits(dists, segment_times, split_length=KM):
    """
    Group section times into splits of any length (1 km or 1 mile).
    Uses the elapsed time at every point and reads it at each split mark.
    :param dists: resampled cumulative distances (m)
    :param segment_times: section times (s)
    :param split_length: length of one split (m)
    :return: splits (list of split times in s), split_dists (list of split lengths in m)

    >>> s, d = compute_splits([0, 500, 1000, 1500], [100, 100, 100], 1000)
    >>> s, d
    ([200.0, 100.0], [1000.0, 500.0])
    """
    elapsed = np.concatenate([[0.0], np.cumsum(segment_times)])
    total = float(dists[-1])
    marks = list(np.arange(split_length, total, split_length))
    if total - (marks[-1] if marks else 0) > 1e-6:
        marks.append(total)
    marks = [0.0] + marks
    times_at_marks = np.interp(marks, dists, elapsed)
    splits = [float(times_at_marks[k + 1] - times_at_marks[k]) for k in range(len(marks) - 1)]
    split_dists = [float(marks[k + 1] - marks[k]) for k in range(len(marks) - 1)]
    return splits, split_dists


# ---------------------------------------------------------------- time format

def sec_to_min_hour(seconds):
    """
    Seconds to "m:ss", or "h:mm:ss" if 1 hour or longer.

    >>> sec_to_min_hour(374.8)
    '6:15'
    >>> sec_to_min_hour(359.7)
    '6:00'
    >>> sec_to_min_hour(14340)
    '3:59:00'
    """
    total = round(seconds)
    hour = total // 3600
    minutes = (total % 3600) // 60
    sec = total % 60
    if hour > 0:
        return f"{hour}:{minutes:02d}:{sec:02d}"
    return f"{minutes}:{sec:02d}"


def time_to_sec(time):
    """
    "m:ss" or "h:mm:ss" to seconds.

    >>> time_to_sec("39:00")
    2340
    >>> time_to_sec("3:59:00")
    14340
    """
    parts = time.strip().split(":")
    if len(parts) == 2:
        return int(parts[0]) * 60 + int(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    raise ValueError('Use "m:ss" or "h:mm:ss", for example 52:30 or 3:59:00.')


# ---------------------------------------------------------------- whole plan

def make_plan(lats, lons, eles, goal_seconds, split_length=KM):
    """
    Run every step and return the results in one dictionary.
    """
    distance = compute_distance(lats, lons)
    r_dists, r_eles = resampling(distance, eles)
    grades = compute_grade(r_dists, r_eles)
    factors = effort_factors(grades)
    segment_times, flat_pace = computing_segment_times(r_dists, factors, goal_seconds)
    splits, split_dists = compute_splits(r_dists, segment_times, split_length)
    gain, loss = elevation_gain_loss(r_eles)
    return {
        "total_m": float(distance[-1]),
        "r_dists": r_dists,
        "r_eles": r_eles,
        "grades": grades,
        "splits": splits,
        "split_dists": split_dists,
        "flat_pace": flat_pace,
        "gain": gain,
        "loss": loss,
    }


def pace_table(splits, split_dists, split_length=KM, unit="km"):
    """
    Rows for the pace sheet: split no., distance, split time, pace, elapsed time.
    """
    rows = []
    elapsed = 0
    for k in range(len(splits)):
        dist_unit = split_dists[k] / split_length
        elapsed += splits[k]
        rows.append({
            "Split": k + 1,
            f"Distance ({unit})": round(dist_unit, 2),
            "Split time": sec_to_min_hour(splits[k]),
            f"Pace (/{unit})": sec_to_min_hour(splits[k] / dist_unit),
            "Elapsed": sec_to_min_hour(elapsed),
        })
    return rows


# ---------------------------------------------------------------- chart

def plot_pace_chart(plan, split_length=KM, unit="km"):
    """
    Elevation colored by grade (top) and target pace for each split (bottom).
    :return: matplotlib figure
    """
    r_dists = np.array(plan["r_dists"]) / split_length
    r_eles = np.array(plan["r_eles"])
    grades = np.array(plan["grades"])

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 7), sharex=True, layout="constrained",
                                   gridspec_kw={"height_ratios": [1.1, 1]})

    # top: elevation, colored by grade (red = uphill, blue = downhill)
    points = np.column_stack([r_dists, r_eles]).reshape(-1, 1, 2)
    segments = np.concatenate([points[:-1], points[1:]], axis=1)
    limit = max(4, float(np.max(np.abs(grades))))
    norm = TwoSlopeNorm(vcenter=0, vmin=-limit, vmax=limit)
    lc = LineCollection(segments, cmap="coolwarm", norm=norm, linewidth=3)
    lc.set_array(grades)
    ax1.add_collection(lc)
    ax1.fill_between(r_dists, r_eles, r_eles.min() - 5, color="#e8edf3", zorder=0)
    ax1.set_ylim(r_eles.min() - 5, r_eles.max() + 5)
    ax1.set_ylabel("Elevation (m)")
    ax1.set_title("Course elevation (colored by grade) and target pace", loc="left")
    ax1.grid(True, alpha=0.3)

    # bottom: target pace for each split
    starts = []
    widths = []
    paces = []
    start = 0
    for k in range(len(plan["splits"])):
        dist_unit = plan["split_dists"][k] / split_length
        starts.append(start)
        widths.append(dist_unit)
        paces.append(plan["splits"][k] / dist_unit / 60)
        start += dist_unit
    avg_pace = sum(plan["splits"]) / (plan["total_m"] / split_length) / 60

    ax2.bar(starts, paces, width=widths, align="edge", color="#4a7fb5", edgecolor="white")
    ax2.axhline(avg_pace, color="#555", linestyle="--", linewidth=1)
    ax2.text(start, avg_pace, f" avg {sec_to_min_hour(avg_pace * 60)}", va="center", ha="left", fontsize=9, color="#555")
    for k in range(len(paces)):
        if widths[k] > 0.25:
            ax2.text(starts[k] + widths[k] / 2, paces[k], sec_to_min_hour(paces[k] * 60),
                     ha="center", va="bottom", fontsize=9)
    ax2.set_xlim(0, start)
    ax2.set_ylim(min(paces) * 0.9, max(paces) * 1.08)
    ax2.set_xlabel(f"Distance ({unit})")
    ax2.set_ylabel(f"Target pace (min/{unit})")
    ax2.grid(True, axis="y", alpha=0.3)
    cbar = fig.colorbar(lc, ax=[ax1, ax2], pad=0.01, fraction=0.03, shrink=0.5, anchor=(0, 1))
    cbar.set_label("Grade (%)")
    return fig
