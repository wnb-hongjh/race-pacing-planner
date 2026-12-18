# 🏃 Race Pacing Planner

**Upload a running course and a goal time — get a pace plan that keeps your effort even on hills.**

When I started running half marathons, I learned how easy it is to go out too fast and pay for it later, especially on hilly courses. This app reads a course's elevation and tells you how fast to run each kilometer (or mile) so that your **effort** stays the same: slower on the climbs, faster on the descents, and still finishing on your goal time.

<img width="1193" height="1338" alt="screenshot" src="https://github.com/user-attachments/assets/9dd0d812-b93a-4efc-9c54-49142153e3c9" />


## Features

- Upload any GPX course (draw one on [gpx.studio](https://gpx.studio) or download an official race course)
- Elevation profile colored by grade (red = uphill, blue = downhill)
- Target pace for every km or mile split, with elapsed time
- Download the pace sheet as CSV

## How it works

1. **Read the course** — latitude, longitude and elevation of every point (`gpxpy`)
2. **Distance** — haversine formula between points (latitude and longitude are angles, not meters)
3. **Resample** — re-space the course every 100 m with linear interpolation (`numpy.interp`). Raw GPS points are unevenly spaced and elevation is stored in ~1 m steps, which creates fake 0% and steep grades. On my test course, resampling reduced the 0% sections from 34 to 1.
4. **Grade** — rise ÷ run × 100 for each section
5. **Effort factor** — energy cost of running at that grade divided by the cost on flat ground, using the model from Minetti et al. (2002):

   `Cr(i) = 155.4i⁵ − 30.4i⁴ − 43.3i³ + 46.3i² + 19.5i + 3.6` (J/kg/m, i = grade as a ratio)

6. **Split the goal time** — flat pace = goal time ÷ Σ(section length × factor); each section gets flat pace × factor × length, so the total equals the goal time exactly.

**Limitations:** the model is based on short treadmill tests, so it does not include fatigue or the muscle damage that long downhills cause late in a marathon.

## Run it locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

Tests (doctest):

```bash
python -m doctest -v planner.py
```

## Project structure

| File | What it does |
|---|---|
| `planner.py` | All calculations: GPX reading, distance, resampling, grade, effort model, splits, chart |
| `app.py` | Streamlit web interface |
| `sample_course.gpx` | Sample course shown before a file is uploaded |

## Reference

Minetti AE, Moia C, Roi GS, Susta D, Ferretti G. Energy cost of walking and running at extreme uphill and downhill slopes. *Journal of Applied Physiology* 93: 1039–1046, 2002.

---

Built by Joonho Hong (BYU Electrical Engineering) — started as a CS 111 free coding project.
