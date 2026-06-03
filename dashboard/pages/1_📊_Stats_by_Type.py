import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from db import get_con, TYPE_COLORS

st.set_page_config(page_title="Stats by Type", page_icon="📊", layout="wide")
st.title("📊 Stats by Type")

con = get_con()
df = con.sql("SELECT * FROM stat_summary_by_type ORDER BY AvgTotal DESC").df()

# ── Bar chart ────────────────────────────────────────────────────────────────
st.subheader("Average Total Stats per Primary Type")
st.caption("Non-legendary base forms only")

fig = px.bar(
    df, x="Type", y="AvgTotal",
    color="Type", color_discrete_map=TYPE_COLORS,
    text="AvgTotal",
    labels={"AvgTotal": "Avg Total Stats", "Type": ""},
)
fig.update_traces(texttemplate="%{text:.0f}", textposition="outside")
fig.update_layout(
    showlegend=False,
    yaxis_range=[0, df["AvgTotal"].max() * 1.18],
    plot_bgcolor="rgba(0,0,0,0)",
    paper_bgcolor="rgba(0,0,0,0)",
)
st.plotly_chart(fig, use_container_width=True)

# ── Per-stat breakdown ───────────────────────────────────────────────────────
st.divider()
st.subheader("Per-Stat Breakdown")

stat_map = {
    "HP": "AvgHP", "Attack": "AvgAttack", "Defense": "AvgDefense",
    "Sp. Atk": "AvgSpAtk", "Sp. Def": "AvgSpDef", "Speed": "AvgSpeed",
}
selected_stat = st.selectbox("Stat to rank by", list(stat_map.keys()), index=1)
col = stat_map[selected_stat]

df_sorted = df.sort_values(col, ascending=False)
fig2 = px.bar(
    df_sorted, x="Type", y=col,
    color="Type", color_discrete_map=TYPE_COLORS,
    text=col,
    labels={col: f"Avg {selected_stat}", "Type": ""},
)
fig2.update_traces(texttemplate="%{text:.0f}", textposition="outside")
fig2.update_layout(
    showlegend=False,
    yaxis_range=[0, df_sorted[col].max() * 1.18],
    plot_bgcolor="rgba(0,0,0,0)",
    paper_bgcolor="rgba(0,0,0,0)",
)
st.plotly_chart(fig2, use_container_width=True)

# ── Radar comparison ─────────────────────────────────────────────────────────
st.divider()
st.subheader("Type Comparison — Radar Chart")
st.caption("Select up to 4 types to overlay their stat profiles")

all_types = df["Type"].tolist()
defaults = ["Dragon", "Bug", "Fairy", "Steel"]
selected_types = st.multiselect("Types to compare", all_types, default=defaults, max_selections=4)

if selected_types:
    cats = ["AvgHP","AvgAttack","AvgDefense","AvgSpAtk","AvgSpDef","AvgSpeed"]
    labels = ["HP","Attack","Defense","Sp.Atk","Sp.Def","Speed"]

    fig3 = go.Figure()
    for t in selected_types:
        row = df[df["Type"] == t].iloc[0]
        values = [row[c] for c in cats] + [row[cats[0]]]
        fig3.add_trace(go.Scatterpolar(
            r=values, theta=labels + [labels[0]],
            fill="toself", name=t,
            line_color=TYPE_COLORS.get(t, "#888"),
            fillcolor=TYPE_COLORS.get(t, "#888"),
            opacity=0.35,
        ))
    fig3.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        paper_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig3, use_container_width=True)

# ── Raw table ────────────────────────────────────────────────────────────────
with st.expander("Raw data"):
    st.dataframe(df, use_container_width=True)
