import streamlit as st
import plotly.express as px
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from db import get_con, TYPE_COLORS, TYPE_ORDER

st.set_page_config(page_title="Pokemon Explorer", page_icon="🏆", layout="wide")
st.title("🏆 Pokemon Explorer")

con = get_con()

# ── Sidebar filters ──────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Filters")

    generations = st.multiselect(
        "Generation", options=list(range(1, 10)),
        default=list(range(1, 10)),
    )
    types = st.multiselect(
        "Primary Type", options=TYPE_ORDER, default=TYPE_ORDER,
    )
    legendary = st.radio(
        "Legendary status", ["All", "Non-Legendary only", "Legendary only"],
    )
    min_total, max_total = st.slider(
        "Total Stats range", min_value=100, max_value=800, value=(100, 800), step=10,
    )

# ── Build query ──────────────────────────────────────────────────────────────
leg_filter = ""
if legendary == "Non-Legendary only":
    leg_filter = "AND NOT Legendary"
elif legendary == "Legendary only":
    leg_filter = "AND Legendary"

gen_list  = ", ".join(str(g) for g in (generations or [0]))
type_list = ", ".join(f"'{t}'" for t in (types or ["''"]))

df = con.sql(f"""
    SELECT Number, Name, Type1, Type2, HP, Attack, Defense,
           SpAtk, SpDef, Speed, TotalStats, Generation, Legendary
    FROM pokemon_base
    WHERE Generation IN ({gen_list})
      AND Type1 IN ({type_list})
      AND TotalStats BETWEEN {min_total} AND {max_total}
      {leg_filter}
    ORDER BY TotalStats DESC
""").df()

st.caption(f"Showing **{len(df):,}** Pokemon")

# ── Scatter plot ─────────────────────────────────────────────────────────────
st.subheader("Attack vs Speed (bubble = Total Stats)")
if not df.empty:
    fig = px.scatter(
        df, x="Attack", y="Speed", size="TotalStats",
        color="Type1", color_discrete_map=TYPE_COLORS,
        hover_name="Name",
        hover_data={"Type1": True, "Type2": True, "TotalStats": True,
                    "Generation": True, "Legendary": True},
        size_max=25,
        labels={"Type1": "Type"},
    )
    fig.update_layout(
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(fig, use_container_width=True)

# ── Top N rankings ───────────────────────────────────────────────────────────
st.divider()
st.subheader("Top Pokemon Rankings")
col1, col2 = st.columns(2)
with col1:
    rank_stat = st.selectbox(
        "Rank by", ["TotalStats","HP","Attack","Defense","SpAtk","SpDef","Speed"],
    )
with col2:
    top_n = st.slider("Show top N", min_value=5, max_value=30, value=10)

if not df.empty:
    top = df.nlargest(top_n, rank_stat)[["Name","Type1","Type2",rank_stat,"Generation","Legendary"]]
    top.index = range(1, len(top) + 1)

    fig2 = px.bar(
        top.reset_index(), x=rank_stat, y="Name", orientation="h",
        color="Type1", color_discrete_map=TYPE_COLORS,
        text=rank_stat,
        labels={rank_stat: rank_stat, "Name": ""},
    )
    fig2.update_layout(
        yaxis=dict(autorange="reversed"),
        showlegend=False,
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        height=max(300, top_n * 32),
    )
    st.plotly_chart(fig2, use_container_width=True)

# ── Filterable data table ────────────────────────────────────────────────────
st.divider()
st.subheader("Full Table")
st.dataframe(df, use_container_width=True, height=400)
