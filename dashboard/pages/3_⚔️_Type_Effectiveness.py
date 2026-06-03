import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from db import get_con, TYPE_COLORS, TYPE_ORDER

st.set_page_config(page_title="Type Effectiveness", page_icon="⚔️", layout="wide")
st.title("⚔️ Type Effectiveness")

con = get_con()
matrix = con.sql("SELECT * FROM type_matchup_matrix").df()
pivot = matrix.pivot(index="AttackingType", columns="DefendingType", values="Multiplier")
pivot = pivot.reindex(index=TYPE_ORDER, columns=TYPE_ORDER)

# ── Full heatmap ─────────────────────────────────────────────────────────────
st.subheader("Full 18×18 Matchup Matrix")
st.caption("Row = Attacking type · Column = Defending type")

fig = px.imshow(
    pivot,
    color_continuous_scale=[
        (0.00, "#111111"), (0.01, "#111111"),
        (0.01, "#6390F0"), (0.40, "#6390F0"),
        (0.40, "#e8e8e8"), (0.60, "#e8e8e8"),
        (0.60, "#EE8130"), (1.00, "#C22E28"),
    ],
    zmin=0, zmax=2,
    labels=dict(x="Defending Type", y="Attacking Type", color="Multiplier"),
    aspect="auto",
    text_auto=".4g",
)
fig.update_layout(
    width=900, height=700,
    coloraxis_colorbar=dict(
        tickvals=[0, 0.5, 1, 2],
        ticktext=["0× Immune", "0.5× Resist", "1× Neutral", "2× Super"],
    ),
    paper_bgcolor="rgba(0,0,0,0)",
)
st.plotly_chart(fig, use_container_width=True)

# ── Single-type lookup ───────────────────────────────────────────────────────
st.divider()
st.subheader("Single-Type Lookup")
col1, col2 = st.columns(2)

with col1:
    attack_type = st.selectbox("Attacking type", TYPE_ORDER, index=TYPE_ORDER.index("Fire"))
    row = pivot.loc[attack_type]
    super_eff  = row[row == 2.0].index.tolist()
    not_very   = row[row == 0.5].index.tolist()
    immune_def = row[row == 0.0].index.tolist()

    st.markdown(f"**{attack_type} attacks:**")
    if super_eff:
        badges = " ".join(f"`{t}`" for t in super_eff)
        st.markdown(f"🔴 Super effective (2×): {badges}")
    if not_very:
        badges = " ".join(f"`{t}`" for t in not_very)
        st.markdown(f"🔵 Not very effective (0.5×): {badges}")
    if immune_def:
        badges = " ".join(f"`{t}`" for t in immune_def)
        st.markdown(f"⚫ No effect (0×): {badges}")

with col2:
    defend_type = st.selectbox("Defending type", TYPE_ORDER, index=TYPE_ORDER.index("Water"))
    col_data = pivot[defend_type]
    weak_to    = col_data[col_data == 2.0].index.tolist()
    resists    = col_data[col_data == 0.5].index.tolist()
    immune_atk = col_data[col_data == 0.0].index.tolist()

    st.markdown(f"**{defend_type} when defending:**")
    if weak_to:
        badges = " ".join(f"`{t}`" for t in weak_to)
        st.markdown(f"🔴 Weak to (2×): {badges}")
    if resists:
        badges = " ".join(f"`{t}`" for t in resists)
        st.markdown(f"🔵 Resists (0.5×): {badges}")
    if immune_atk:
        badges = " ".join(f"`{t}`" for t in immune_atk)
        st.markdown(f"⚫ Immune to (0×): {badges}")
