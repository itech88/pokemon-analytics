import streamlit as st
import plotly.graph_objects as go
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from db import get_con

st.set_page_config(page_title="Power Creep", page_icon="📈", layout="wide")
st.title("📈 Power Creep — Stats Across Generations")

con = get_con()
df = con.sql("SELECT * FROM stat_summary_by_generation ORDER BY Generation").df()

stat_labels = {
    "AvgHP": "HP", "AvgAttack": "Attack", "AvgDefense": "Defense",
    "AvgSpAtk": "Sp. Atk", "AvgSpDef": "Sp. Def", "AvgSpeed": "Speed",
}
stat_colors = {
    "AvgHP": "#EE8130", "AvgAttack": "#C22E28", "AvgDefense": "#B6A136",
    "AvgSpAtk": "#6390F0", "AvgSpDef": "#96D9D6", "AvgSpeed": "#F7D02C",
}

# ── Controls ─────────────────────────────────────────────────────────────────
col1, col2 = st.columns([2, 1])
with col1:
    show_total = st.checkbox("Show Total Stats line", value=True)
with col2:
    selected_stats = st.multiselect(
        "Individual stats to show",
        options=list(stat_labels.keys()),
        default=list(stat_labels.keys()),
        format_func=lambda k: stat_labels[k],
    )

# ── Chart ────────────────────────────────────────────────────────────────────
fig = go.Figure()

for col in selected_stats:
    fig.add_scatter(
        x=df["Generation"], y=df[col],
        mode="lines+markers", name=stat_labels[col],
        line_color=stat_colors[col],
        marker=dict(size=7),
    )

if show_total:
    fig.add_scatter(
        x=df["Generation"], y=df["AvgTotal"],
        mode="lines+markers", name="Total",
        line=dict(width=3, dash="dash", color="white"),
        marker=dict(size=9),
    )

fig.update_layout(
    xaxis_title="Generation",
    yaxis_title="Average Stat Value",
    xaxis=dict(tickmode="linear"),
    legend=dict(orientation="h", yanchor="bottom", y=1.02),
    plot_bgcolor="rgba(0,0,0,0)",
    paper_bgcolor="rgba(0,0,0,0)",
    hovermode="x unified",
)
st.plotly_chart(fig, use_container_width=True)

# ── Generation summary table ─────────────────────────────────────────────────
st.divider()
st.subheader("Generation Summary")
display_df = df.rename(columns={
    "Generation": "Gen", "Count": "Total", "Legendaries": "Legends",
    "AvgTotal": "Avg Total", **{k: v for k, v in stat_labels.items()}
})
st.dataframe(display_df.set_index("Gen"), use_container_width=True)
