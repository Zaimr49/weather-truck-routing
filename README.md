# Weather-Aware Truck Routing

A React and Django app that compares three truck routes by the weather the truck will meet at each point, at the time it gets there, and recommends the safest one.

**Live app:** https://weather-truck-routing-wheat-nine.vercel.app

## What it does

1. Takes an origin, destination, departure time, load weight and checkpoint interval (10, 25 or 50 miles).
2. Finds three different routes.
3. Works out the arrival time at every checkpoint and reads the forecast for that place and time.
4. Rates each checkpoint with the wind, rain, snow and load rules.
5. Ranks the routes and says which factor decided it.
6. Shows routes, checkpoints and a heatmap with a 0 to 48 hour slider. The dot on the map is the truck at that hour.

## Run it

Needs Python 3.12+ and Node 22+. No API keys or database.

```bash
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
DJANGO_DEBUG=1 python manage.py runserver
```

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Run the tests with `python manage.py test` in `backend`.

## Where things are

| File | Job |
|---|---|
| `backend/routing/services/risk.py` | Risk and load rules. Pure functions |
| `backend/routing/services/routes.py` | Three distinct routes, with time at every point |
| `backend/routing/services/weather.py` | Batched hourly forecasts, cached |
| `backend/routing/services/planner.py` | Checkpoints, scoring, ranking, heatmap |
| `frontend/src/heatRaster.ts` | Draws the heatmap |
| `frontend/src/RouteMap.tsx` | Map layers and interaction |

## How the main parts work

**Routes.** Valhalla's truck profile is used up to about 750 straight-line miles, the limit of its public server. Longer trips use OSRM, which has car speeds, so those times are optimistic for a truck. When the engine returns fewer than three clear alternatives, the app routes through points to either side and rejects results that share more than 80% of their road with one already chosen (93% if nothing better exists).

**Arrival times.** Each stretch of road keeps its own speed, so arrival times are not based on the trip average. They do not include rest stops or traffic.

**Risk.** Each condition becomes a score from 0 to 4 in which whole numbers are the brief's thresholds. The worst condition sets the level. The heatmap uses the same function on a wider grid, so it shows the pattern around the route while the checkpoints give the exact spot.

**Ranking.** Fewest Severe miles, then fewest High miles, then lowest average risk, then shortest time.

**Heatmap.** A normal density heatmap adds nearby points together, which would make a cluster of calm points look dangerous. This one interpolates between forecast points, so a colour always means the same risk. The pixel weights are worked out once per trip, which keeps the slider smooth.

## Decisions the brief left open

- **No Travel miles rank above Severe miles.** The brief's order starts at Severe, but a route with a No Travel stretch should not win. If all three routes have one, the app says not to depart.
- **Each checkpoint speaks for the road halfway to its neighbours.** That is how miles per level are counted.
- **Wind is sustained speed, not gusts.** The brief says "wind", and gusts would raise the level often.
- **Average risk is compared to one decimal place**, so a tiny difference cannot justify hours of extra driving.
- **Snow is depth of new snow per hour**, which is how the thresholds read.

## Limits

- The routing, weather and address services are free public ones with usage limits. Open-Meteo allows 600 places a minute, and one plan uses roughly 100 to 300. When a limit is reached, the app says so.
- Weather is read at each checkpoint, up to 240 per plan. Beyond that, nearby checkpoints share a forecast, and the app says so under the table.
- Results depend on a forecast, which changes.
- It does not check bridge heights or road-specific weight limits.

Data: OpenStreetMap contributors, Valhalla, OSRM, Open-Meteo, Photon, OpenFreeMap.
