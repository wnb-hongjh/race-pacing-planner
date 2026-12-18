"""
Race Pacing Planner - web app (Streamlit).

Run locally:  streamlit run app.py
"""
import csv
import io

import streamlit as st

import planner as p

st.set_page_config(page_title="Race Pacing Planner", page_icon="🏃", layout="wide")

# ---------------------------------------------------------------- header
st.title("🏃 Race Pacing Planner")
st.write(
    "Upload a running course and a goal time. The planner reads the elevation, "
    "finds the grade of every 100 m, and gives you a pace plan that keeps your "
    "**effort even** — slower on climbs, faster on descents, and still finishing on your goal time."
)

# ---------------------------------------------------------------- inputs
with st.sidebar:
    st.header("Your race")
    uploaded = st.file_uploader("Course file (.gpx)", type=["gpx"])
    use_sample = uploaded is None
    if use_sample:
        st.caption("No file yet — showing the sample course.")
    goal_text = st.text_input("Goal time (m:ss or h:mm:ss)", value="4:00:00")
    unit = st.radio("Splits", ["km", "mile"], horizontal=True)
    st.divider()
    st.caption(
        "Tip: draw a course on gpx.studio and export it as GPX, "
        "or download the official course file from a race website."
    )

split_length = p.KM if unit == "km" else p.MILE
unit_label = "km" if unit == "km" else "mi"

# ---------------------------------------------------------------- calculate
try:
    goal_seconds = p.time_to_sec(goal_text)
    if goal_seconds <= 0:
        raise ValueError("Goal time must be longer than 0.")
except ValueError as e:
    st.error(f"Goal time: {e}")
    st.stop()

try:
    source = "sample_course.gpx" if use_sample else uploaded
    lats, lons, eles = p.parse_gpx(source)
    plan = p.make_plan(lats, lons, eles, goal_seconds, split_length)
except Exception as e:  # a broken or empty GPX file
    st.error(f"Could not read the course: {e}")
    st.stop()

# ---------------------------------------------------------------- summary
total_units = plan["total_m"] / split_length
avg_pace = goal_seconds / total_units
flat_pace = plan["flat_pace"] * split_length

c1, c2, c3, c4 = st.columns(4)
c1.metric("Distance", f"{total_units:.2f} {unit_label}")
c2.metric("Total climb / descent", f"+{plan['gain']:.0f} m / −{plan['loss']:.0f} m")
c3.metric("Average pace", f"{p.sec_to_min_hour(avg_pace)} /{unit_label}")
c4.metric(
    "Flat-equivalent pace",
    f"{p.sec_to_min_hour(flat_pace)} /{unit_label}",
    help="The pace you would hold on flat ground with the same effort.",
)

# ---------------------------------------------------------------- chart
fig = p.plot_pace_chart(plan, split_length, unit_label)
st.pyplot(fig)

# ---------------------------------------------------------------- pace sheet
rows = p.pace_table(plan["splits"], plan["split_dists"], split_length, unit_label)
st.subheader("Pace sheet")
st.dataframe(rows, hide_index=True, use_container_width=True)

buffer = io.StringIO()
writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
writer.writeheader()
writer.writerows(rows)
st.download_button("Download pace sheet (CSV)", buffer.getvalue(),
                   file_name="pace_sheet.csv", mime="text/csv")

# ---------------------------------------------------------------- how it works
with st.expander("How it works"):
    st.markdown(
        """
1. **Read the course.** Latitude, longitude and elevation of every point in the GPX file.
2. **Distance.** Haversine formula between neighboring points (latitude and longitude are angles, not meters).
3. **Resample.** Re-space the course every 100 m with linear interpolation, so noisy, uneven points don't create fake steep grades.
4. **Grade.** Rise ÷ run × 100 for every 100 m section.
5. **Effort factor.** Energy cost of running at that grade ÷ cost on flat ground, using the model from
   Minetti et al. (2002):

   `Cr(i) = 155.4i⁵ − 30.4i⁴ − 43.3i³ + 46.3i² + 19.5i + 3.6`  (J/kg/m, i = grade as a ratio)

6. **Split the goal time.** Flat pace = goal time ÷ Σ(section length × factor).
   Each section gets flat pace × factor × length, so the total is exactly your goal time.

**Limits:** the model comes from short treadmill tests, so it does not include fatigue
or the leg damage that long downhills cause in a marathon.

*Reference:* Minetti AE, Moia C, Roi GS, Susta D, Ferretti G. Energy cost of walking and running at extreme
uphill and downhill slopes. *J Appl Physiol* 93: 1039–1046, 2002.
        """
    )

st.caption("Built by Joonho Hong · Python, NumPy, matplotlib, gpxpy, Streamlit")
