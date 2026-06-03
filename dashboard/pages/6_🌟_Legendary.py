import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from db import get_con, TYPE_COLORS

st.set_page_config(page_title="Legendary", page_icon="🌟", layout="wide")
st.title("🌟 Legendary vs Non-Legendary")

con = get_con()

# ── Side-by-side stat comparison ─────────────────────────────────────────────
st.subheader("Average Stats Comparison")
leg = con.sql("SELECT * FROM legendary_vs_normal").df()

stat_cols  = ["AvgHP","AvgAttack","AvgDefense","AvgSpAtk","AvgSpDef","AvgSpeed"]
stat_labels = ["HP","Attack","Defense","Sp. Atk","Sp. Def","Speed"]

fig = go.Figure()
colors = {"Legendary / Mythical": "#F7D02C", "Non-Legendary": "#6390F0"}
for _, row in leg.iterrows():
    fig.add_bar(
        name=row["Group"], x=stat_labels,
        y=[row[c] for c in stat_cols],
        text=[f"{row[c]:.0f}" for c in stat_cols],
        textposition="outside",
        marker_color=colors.get(row["Group"], "#888"),
    )
fig.update_layout(
    barmode="group",
    yaxis_range=[0, 135],
    legend=dict(orientation="h", yanchor="bottom", y=1.02),
    plot_bgcolor="rgba(0,0,0,0)",
    paper_bgcolor="rgba(0,0,0,0)",
)
st.plotly_chart(fig, use_container_width=True)

col1, col2 = st.columns(2)
for _, row in leg.iterrows():
    target = col1 if row["Group"] == "Legendary / Mythical" else col2
    with target:
        st.markdown(f"### {row['Group']} ({int(row['Count'])} Pokemon)")
        st.metric("Avg Total Stats", f"{row['AvgTotal']:.0f}")

# ── Legendaries by generation ─────────────────────────────────────────────────
st.divider()
st.subheader("Legendaries per Generation")

leg_gen = con.sql("""
    SELECT Generation,
           COUNT(*) FILTER (WHERE Legendary)     AS Legendaries,
           COUNT(*) FILTER (WHERE NOT Legendary)  AS Normal
    FROM pokemon_base
    GROUP BY Generation ORDER BY Generation
""").df()

fig2 = go.Figure()
fig2.add_bar(x=leg_gen["Generation"], y=leg_gen["Normal"],
             name="Non-Legendary", marker_color="#6390F0")
fig2.add_bar(x=leg_gen["Generation"], y=leg_gen["Legendaries"],
             name="Legendary/Mythical", marker_color="#F7D02C")
fig2.update_layout(
    barmode="stack", xaxis=dict(tickmode="linear"),
    xaxis_title="Generation", yaxis_title="Count",
    legend=dict(orientation="h", yanchor="bottom", y=1.02),
    plot_bgcolor="rgba(0,0,0,0)",
    paper_bgcolor="rgba(0,0,0,0)",
)
st.plotly_chart(fig2, use_container_width=True)

# ── Legendary type distribution ───────────────────────────────────────────────
st.divider()
st.subheader("Legendary Type Distribution")

leg_types = con.sql("""
    SELECT Type1, COUNT(*) AS Count
    FROM pokemon_base
    WHERE Legendary
    GROUP BY Type1
    ORDER BY Count DESC
""").df()

fig3 = px.bar(
    leg_types, x="Type1", y="Count",
    color="Type1", color_discrete_map=TYPE_COLORS,
    text="Count",
    labels={"Type1": "", "Count": "Legendary Count"},
)
fig3.update_traces(textposition="outside")
fig3.update_layout(
    showlegend=False,
    yaxis_range=[0, leg_types["Count"].max() * 1.2],
    plot_bgcolor="rgba(0,0,0,0)",
    paper_bgcolor="rgba(0,0,0,0)",
)
st.plotly_chart(fig3, use_container_width=True)

# ── Legendary table ───────────────────────────────────────────────────────────
st.divider()
with st.expander("All Legendaries & Mythicals"):
    all_leg = con.sql("""
        SELECT Name, Type1, Type2, TotalStats, HP, Attack, Defense,
               SpAtk, SpDef, Speed, Generation
        FROM pokemon_base
        WHERE Legendary
        ORDER BY TotalStats DESC
    """).df()
    st.dataframe(all_leg, use_container_width=True, height=400)
