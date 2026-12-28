# 🚲 Which bikes should move tonight?

Overnight redistribution of New York Citi Bikes using Operations Research.

**Live app:** https://citibike-rebalancing-nnhpzadxfvepxgzdegzfjm.streamlit.app/

Operations Research mini project, CHRIST (Deemed to be University).

## Problem
In the morning, some stations have no bikes and others have no free dock.

## Approach
- Used October 2026 trips, weekdays 7–10 AM: 15 days to plan, 7 later days to test.
- Modelled 295 stations as a Transportation Problem, minimising distance moved (3 km limit).
- Solved with North-West Corner, Least Cost and Vogel (VAM), each improved by MODI.
- Cross-checked with linear programming and the Hungarian algorithm.

## Result (simulation)
| | No action | Our plan |
|---|---|---|
| Empty or full station events per morning | 1,818 | 443 |

The plan moves 1,853 bikes (1,936 bike-km), about 76% fewer events than doing nothing.
Some other strategies (nearest first, random) had slightly fewer events but moved bikes farther.

## Limits
- Starting stock is assumed to be 50% of capacity.
- Station capacity is from a November 2026 snapshot.
- Straight-line distances; truck size, routes and staff time are not modelled.
- Not tested on real streets.

## Run it
```bash
pip install -r requirements.txt
streamlit run app_final.py
```

## Files
- `app_final.py`: the live app
- `data/`: saved results the app reads
- `CitiBike_OR_MiniProject.ipynb`: analysis notebook

## Data
- Trip history: `202610-citibike-tripdata.zip` from the [Citi Bike data repository](https://s3.amazonaws.com/tripdata/index.html) (about 5 million records, not included here)
- Station capacity: [Citi Bike GBFS feed](https://citibikenyc.com/system-data), November 2026 snapshot

**Tools:** Python, pandas, NumPy, SciPy, Streamlit

## Author
Devika P
