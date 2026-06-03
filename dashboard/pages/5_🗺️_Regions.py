import streamlit as st
import plotly.express as px
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from db import get_con, TYPE_COLORS

st.set_page_config(page_title="Regions", page_icon="🗺️", layout="wide")
st.title("🗺️ Regions & Encounter Locations")

con = get_con()

# ── Region summary ───────────────────────────────────────────────────────────
st.subheader("Unique Catchable Pokemon per Region")

regions = con.sql("""
    SELECT Region,
           SUM(UniquePokemon)          AS TotalUnique,
           ROUND(AVG(AvgEncounterRate),1) AS AvgRate
    FROM region_encounter_summary
    GROUP BY Region
    ORDER BY TotalUnique DESC
""").df()

fig = px.bar(
    regions, x="Region", y="TotalUnique",
    color="AvgRate", color_continuous_scale="Blues",
    text="TotalUnique",
    labels={"TotalUnique": "Unique Pokemon", "AvgRate": "Avg Encounter %"},
)
fig.update_traces(textposition="outside")
fig.update_layout(
    yaxis_range=[0, regions["TotalUnique"].max() * 1.18],
    plot_bgcolor="rgba(0,0,0,0)",
    paper_bgcolor="rgba(0,0,0,0)",
    coloraxis_colorbar=dict(title="Avg Encounter %"),
)
st.plotly_chart(fig, use_container_width=True)

# ── Per-region drill-down ────────────────────────────────────────────────────
st.divider()
st.subheader("Drill Down by Region")

all_regions = sorted(regions["Region"].tolist())
selected_region = st.selectbox("Select a region", all_regions)

if selected_region:
    detail = con.sql(f"""
        SELECT
            p.Name, p.Type1, p.Type2, p.TotalStats, p.Generation, p.Legendary,
            l.AreaName, l.EncounterRate
        FROM pokemon_with_locations l
        JOIN pokemon_base p ON p.Number = l.Number
        WHERE l.Region = '{selected_region}'
        ORDER BY l.EncounterRate DESC, p.TotalStats DESC
    """).df()

    col1, col2, col3 = st.columns(3)
    col1.metric("Unique Pokemon", detail["Name"].nunique())
    col2.metric("Avg Encounter Rate", f"{detail['EncounterRate'].mean():.1f}%")
    col3.metric("Areas", detail["AreaName"].nunique())

    # Type breakdown for this region
    type_counts = detail.groupby("Type1").size().reset_index(name="Count").sort_values("Count", ascending=False)
    fig2 = px.pie(
        type_counts, names="Type1", values="Count",
        color="Type1", color_discrete_map=TYPE_COLORS,
        title=f"Type Distribution in {selected_region}",
        hole=0.4,
    )
    fig2.update_layout(paper_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig2, use_container_width=True)

    with st.expander(f"All Pokemon in {selected_region}"):
        st.dataframe(
            detail[["Name","Type1","Type2","AreaName","EncounterRate","TotalStats","Generation","Legendary"]],
            use_container_width=True,
            height=400,
        )
