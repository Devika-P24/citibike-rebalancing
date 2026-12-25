from pathlib import Path
import altair as alt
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

BLUE, ORANGE, GREY = "#0057B8", "#E87722", "#B8C2CC"

def show(chart, height=320):
    st.altair_chart(chart.properties(height=height), width="stretch")

st.markdown(f"""
<div style="background:linear-gradient(110deg,#00356f,#0057B8);color:#fff;padding:2.2rem;border-radius:14px">
  <h1 style="color:#fff;margin:0">🚲 Which bikes should move tonight?</h1>
  <p style="font-size:1.15rem;margin:.6rem 0 0">Some New York Citi Bike stations run out of bikes in the morning
  while others fill up. An overnight plan could cut these problems by <b style="color:#FFB566">{cut:.0%}</b>
  in our simulation.</p>
</div>""", unsafe_allow_html=True)
st.write("")
a, b, c, d = st.columns(4)
a.metric("Stations studied", f"{len(stations):,}", border=True)
b.metric("Bikes to move", f"{after.bikes_moved:,.0f}", border=True)
c.metric("Problems before", f"{before.failures_per_day:,.0f}", border=True)
d.metric("Problems after", f"{after.failures_per_day:,.0f}", f"-{cut:.0%}", delta_color="inverse", border=True)
st.caption("A “problem” is a simulated moment when a station has no bike or no free dock. "
           "Per morning, averaged over 7 test weekdays.")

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
    left, right = st.columns(2)
    with left:
        st.markdown("**Before and after, by type of problem**")
        both = pd.DataFrame([{"Plan": label, "Problem": kind, "Per morning": row[col]}
            for label, row in [("No action", before), ("With plan", after)]
            for kind, col in [("No bike", "stockouts_per_day"), ("No free dock", "dockfull_per_day")]])
        show(alt.Chart(both).mark_bar().encode(
            x=alt.X("Problem:N", title=None, axis=alt.Axis(labelAngle=0)), xOffset=alt.XOffset("Plan:N", sort=["No action", "With plan"]),
            y="Per morning:Q", color=alt.Color("Plan:N", scale=alt.Scale(domain=["No action", "With plan"], range=[GREY, BLUE]),
            legend=alt.Legend(orient="top", title=None)), tooltip=["Plan", "Problem", alt.Tooltip("Per morning:Q", format=",.0f")]))
    with right:
        st.markdown("**Where the moved bikes go**")
        need = int(stations.deficit.sum())
        use = pd.DataFrame({"Use": ["Fill shortages", "Free up docks"], "Bikes": [need, int(after.bikes_moved) - need]})
        show(alt.Chart(use).mark_arc(innerRadius=70).encode(theta="Bikes:Q", tooltip=["Use", "Bikes"],
            color=alt.Color("Use:N", scale=alt.Scale(range=[ORANGE, BLUE]), legend=alt.Legend(orient="top", title=None))))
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

    left, right = st.columns(2)
    for col, key, title, colour in [(left, "from_station", "Top 10 stations giving bikes", BLUE),
                                    (right, "to_station", "Top 10 stations receiving bikes", ORANGE)]:
        top = flows.groupby(key).bikes.sum().nlargest(10).reset_index()
        top["Station"] = top[key].map(name_of).fillna(top[key])
        with col:
            st.markdown(f"**{title}**")
            show(alt.Chart(top).mark_bar(color=colour, cornerRadiusEnd=4).encode(
                x=alt.X("bikes:Q", title="Bikes"), tooltip=["Station", "bikes"],
                y=alt.Y("Station:N", sort="-x", title=None, axis=alt.Axis(labelLimit=200))))

with compare:
    st.subheader("Our plan against other ways of moving bikes")
    short = ["No action", "Our plan", "Shortages only", "Service priority", "Nearest first", "Random moves"]
    comp = plans.assign(Plan=short)
    colour = alt.condition(alt.datum.Plan == "Our plan", alt.value(ORANGE), alt.value(GREY))
    left, right = st.columns(2)
    for col, field, title in [(left, "failures_per_day", "Problems per morning"), (right, "bike_km", "Distance moved (bike-km)")]:
        with col:
            st.markdown(f"**{title}** (lower is better)")
            show(alt.Chart(comp).mark_bar(cornerRadiusEnd=4).encode(
                x=alt.X(f"{field}:Q", title=None), y=alt.Y("Plan:N", sort=short, title=None),
                color=colour, tooltip=["Plan", alt.Tooltip(f"{field}:Q", format=",.0f")]))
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
    base = alt.Chart(budget).encode(x=alt.X("bikes_moved:Q", title="Bikes moved"))
    mark = alt.Chart(pd.DataFrame([row])).mark_rule(color=ORANGE, strokeWidth=2).encode(x="bikes_moved:Q")
    show(base.mark_area(color=BLUE, opacity=.25, line={"color": BLUE}, point=True).encode(
        y=alt.Y("failures_per_day:Q", title="Problems per morning"),
        tooltip=["bikes_moved", alt.Tooltip("failures_per_day:Q", format=",.0f")]) + mark)
    st.subheader("What if our assumptions are wrong?")
    heat = sens[sens.pct == 80].assign(
        cut=lambda t: 1 - t.failures_optimised / t.failures_no_rebal,
        fill=lambda t: (t.start_frac * 100).round().astype(int).astype(str) + "% full")
    grid = alt.Chart(heat).encode(x=alt.X("max_km:O", title="Longest allowed move (km)", axis=alt.Axis(labelAngle=0)),
                                  y=alt.Y("fill:N", title="Station fill at start", sort="descending"))
    show(grid.mark_rect().encode(color=alt.Color("cut:Q", title="Fewer problems", scale=alt.Scale(scheme="blues"),
                                                 legend=alt.Legend(format="%")))
         + grid.mark_text(fontSize=14).encode(text=alt.Text("cut:Q", format=".0%"),
             color=alt.condition(alt.datum.cut > .5, alt.value("white"), alt.value("black"))))
    st.caption("Darker means a bigger improvement. The result depends a lot on the starting fill, which we had to assume.")

with how:
    st.subheader("How the plan is calculated")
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
    st.write("Tools: Python, pandas, NumPy, SciPy, Streamlit..")
