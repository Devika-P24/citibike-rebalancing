from pathlib import Path
import pandas as pd
import pydeck as pdk
import streamlit as st

DATA = Path(__file__).parent / "data"
st.set_page_config(page_title="Moving bikes overnight", page_icon="🚲", layout="wide")

@st.cache_data
def load(name):
    return pd.read_csv(DATA / f"{name}.csv",
                       dtype={"station_id": str, "from_station": str, "to_station": str})

stations, flows, names = load("station_instance"), load("optimal_flows"), load("station_names")
plans, budget, sens = load("baseline_comparison"), load("budget_curve"), load("sensitivity")
methods = load("technique_comparison")
name_of = dict(zip(names.station_id, names["name"]))
before = plans.iloc[0]
after = plans[plans.plan.str.contains("need + relief", regex=False)].iloc[0]
cut = 1 - after.failures_per_day / before.failures_per_day

st.title("Which bikes should move tonight?")
st.write("In the morning rush, some Citi Bike stations in New York run out of bikes while others "
         "fill up and can’t take returns. This project plans which bikes to move overnight.")
a, b, c = st.columns(3)
a.metric("Problems per morning, no action", f"{before.failures_per_day:,.0f}")
b.metric("Problems per morning, with our plan", f"{after.failures_per_day:,.0f}")
c.metric("Reduction", f"{cut:.1%}")
st.caption("A “problem” is a simulated moment when a station has no bike to take or no free dock. "
           "Tested on 7 weekdays that were not used to build the plan. Not observed rider data.")

story, plan, compare, what_if, how = st.tabs(
    ["The story", "The plan on a map", "Does it work?", "What if?", "How we did it"])

with story:
    st.subheader("Think of it as a nightly delivery puzzle")
    st.markdown(f"""
1. **Learn the morning pattern.** We studied 7–10 AM trips on 15 weekdays in October 2026.
2. **Find who has spare bikes and who needs them.** {int(stations.surplus.sum()):,} bikes can be spared
   and {int(stations.deficit.sum()):,} are needed, across {len(stations)} stations.
3. **Choose the shortest set of moves.** Bikes go first to stations that would run out,
   then the rest go to stations with room.
4. **Check it on new days.** We replayed 7 later weekdays with and without the plan.
""")
    st.info("Why it matters: a rider who finds an empty or full station has a worse trip.")

with plan:
    pos = stations.set_index("station_id")[["lng", "lat"]]
    lines = flows.join(pos, on="from_station").join(pos, on="to_station", rsuffix="_to")
    lines["label"] = [f"Move {int(r.bikes)} bikes: {name_of.get(r.from_station, r.from_station)} to "
                      f"{name_of.get(r.to_station, r.to_station)}" for r in lines.itertuples()]
    choice = st.selectbox("Show moves for", ["All stations"] + sorted(
        {name_of.get(s, s) for s in pd.concat([flows.from_station, flows.to_station])}))
    if choice != "All stations":
        ids = {s for s in stations.station_id if name_of.get(s, s) == choice}
        lines = lines[lines.from_station.isin(ids) | lines.to_station.isin(ids)]
    st.caption("Each arc runs from blue (pick up) to orange (drop off). Thicker means more bikes. Hover for details.")
    st.pydeck_chart(pdk.Deck(
        map_style=None,
        initial_view_state=pdk.ViewState(latitude=40.74, longitude=-73.98, zoom=11.3, pitch=30),
        layers=[pdk.Layer("ArcLayer", lines, get_source_position=["lng", "lat"],
                          get_target_position=["lng_to", "lat_to"], get_source_color=[0, 87, 184],
                          get_target_color=[232, 119, 34], get_width="1 + bikes / 4", pickable=True)],
        tooltip={"text": "{label}"}))
    table = pd.DataFrame({"From": flows.from_station.map(name_of), "To": flows.to_station.map(name_of),
                          "Bikes": flows.bikes.astype(int), "Metres": flows.dist_m.astype(int)}).loc[lines.index]
    st.dataframe(table.sort_values("Bikes", ascending=False), hide_index=True, width="stretch")

with compare:
    st.subheader("Our plan against other ways of moving bikes")
    st.bar_chart(plans, x="plan", y="failures_per_day", horizontal=True,
                 x_label="", y_label="Problems per morning (lower is better)")
    st.dataframe(plans[["plan", "bikes_moved", "bike_km", "failures_per_day"]].rename(columns={
        "plan": "Plan", "bikes_moved": "Bikes moved", "bike_km": "Total bike-km",
        "failures_per_day": "Problems per morning"}).round(0), hide_index=True, width="stretch")
    st.write("Being honest: the greedy and random plans had slightly fewer problems than ours in this test. "
             "Greedy left 12 needed bikes undelivered, and random moves covered about 1.9 times our distance. "
             "Our method minimises distance while meeting estimated shortages, not the problem count itself.")

with what_if:
    st.subheader("What if we can only move some of the bikes?")
    pct = st.select_slider("Share of spare bikes we can move", budget.pct_of_max.round().astype(int).tolist(), 50,
                           format_func=lambda v: f"{v}%")
    row = budget.iloc[(budget.pct_of_max - pct).abs().idxmin()]
    a, b, c = st.columns(3)
    a.metric("Bikes moved", f"{row.bikes_moved:,.0f}")
    b.metric("Estimated shortages covered", f"{row.deficit_covered_pct:.0f}%")
    c.metric("Problems per morning", f"{row.failures_per_day:,.0f}")
    st.subheader("What if our assumptions are wrong?")
    fill = st.select_slider("How full stations are at the start of the night",
                            sorted(sens.start_frac.unique()), 0.5, format_func=lambda v: f"{v:.0%}")
    view = sens[(sens.start_frac == fill) & (sens.pct == 80)]
    st.dataframe(pd.DataFrame({
        "Longest move (km)": view.max_km, "Bikes moved": view.bikes_moved.astype(int),
        "Fewer problems": (1 - view.failures_optimised / view.failures_no_rebal).map("{:.0%}".format)}),
        hide_index=True, width="stretch")
    st.caption("The result depends a lot on the starting fill, which we had to assume.")

with how:
    st.subheader("Operations Research methods")
    st.write("This is a transportation problem: supply at some stations, demand at others, "
             "and a distance cost for each move. We built a first answer three ways, improved each "
             "with the MODI method, and cross-checked with linear programming and the Hungarian algorithm. "
             "All reached the same minimum: 1,936 bike-km.")
    st.dataframe(methods[["technique", "iterations", "seconds"]], hide_index=True, width="stretch")
    st.caption("Runtimes are from one run and vary by computer.")
    st.subheader("Limits")
    st.markdown("""
- Starting stock is assumed to be 50% of capacity.
- Station capacity comes from a November 2026 snapshot, used for October trips.
- Distances are straight lines, not road routes. Truck size, routes and staff time are not modelled.
- The test covers only 7 weekdays in one month.
""")
    st.write("Tools: Python, pandas, NumPy, SciPy, Streamlit. Course: STA 402 C, Operations Research.")
