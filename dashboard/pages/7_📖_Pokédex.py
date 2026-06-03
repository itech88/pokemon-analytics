import random
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))
from db import get_con, TYPE_COLORS, TYPE_ORDER

st.set_page_config(page_title="Visual Pokédex", page_icon="📖", layout="wide")

# ── CSS injection — type badges, stat bars, card hover ───────────────────────
st.markdown("""
<style>
.type-badge {
    display: inline-block;
    padding: 3px 14px;
    border-radius: 20px;
    font-size: 0.85rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    margin-right: 4px;
    color: white;
    text-shadow: 0 1px 2px rgba(0,0,0,0.4);
}
.stat-row {
    display: flex;
    align-items: center;
    margin-bottom: 4px;
    font-size: 0.9rem;
}
.stat-label {
    width: 48px;
    font-weight: 600;
    color: #aaa;
    font-size: 0.78rem;
    text-align: right;
    margin-right: 8px;
    flex-shrink: 0;
}
.stat-bar-bg {
    flex: 1;
    background: #2a2a2a;
    border-radius: 6px;
    height: 10px;
    overflow: hidden;
}
.stat-bar-fill {
    height: 100%;
    border-radius: 6px;
}
.stat-val {
    width: 34px;
    text-align: right;
    font-size: 0.82rem;
    font-weight: 700;
    margin-left: 6px;
    flex-shrink: 0;
}
.pokedex-number {
    color: #888;
    font-size: 1.0rem;
    font-weight: 600;
}
.genus-text {
    color: #aaa;
    font-style: italic;
    font-size: 0.95rem;
}
.flavor-text {
    font-size: 1.05rem;
    line-height: 1.55;
    color: #e8e8e8;
    border-left: 3px solid #EE8130;
    padding-left: 12px;
    margin: 10px 0 16px 0;
}
.physical-stat {
    display: inline-block;
    background: #1e2128;
    border-radius: 10px;
    padding: 6px 14px;
    margin-right: 8px;
    font-size: 0.9rem;
}
.card-grid-img { border-radius: 8px; }
</style>
""", unsafe_allow_html=True)

con = get_con()

# ── Load data ─────────────────────────────────────────────────────────────────
@st.cache_data
def load_all():
    df = con.sql("""
        SELECT Number, Name, Type1, Type2,
               HP, Attack, Defense, SpAtk, SpDef, Speed, TotalStats,
               Generation, Legendary,
               HeightM, WeightKg, BaseExperience,
               ArtworkURL, AnimatedGifURL,
               CaptureRate, Genus, FlavorText, Color, Habitat,
               EggGroup1, EggGroup2, GrowthRate
        FROM pokemon_full_dex
        ORDER BY Number, Name
    """).df()
    # Guard: keep one canonical row per Pokédex number (shortest/cleanest name wins)
    df["_namelen"] = df["Name"].str.len()
    df = df.sort_values(["Number", "_namelen"]).drop_duplicates(subset=["Number"]).drop(columns=["_namelen"])
    return df.reset_index(drop=True)

df_all = load_all()

# ── Sidebar filters ───────────────────────────────────────────────────────────
with st.sidebar:
    st.title("📖 Pokédex")
    st.caption("Find your favorite Pokémon!")

    search = st.text_input("🔍 Search by name", placeholder="e.g. Pikachu")

    selected_types = st.multiselect(
        "Filter by Type", TYPE_ORDER, default=TYPE_ORDER,
        help="Show only Pokémon with this primary type"
    )

    selected_gens = st.multiselect(
        "Generation", list(range(1, 10)), default=list(range(1, 10)),
    )

    show_legendary = st.radio("Legendary", ["All", "Non-Legendary", "Legendary only"])

    st.divider()
    if st.button("🎲 Surprise me!", use_container_width=True):
        surprise = df_all.sample(1).iloc[0]
        st.session_state["selected_number"] = int(surprise["Number"])

# ── Apply filters ─────────────────────────────────────────────────────────────
df = df_all.copy()

if search:
    df = df[df["Name"].str.contains(search, case=False, na=False)]

if selected_types:
    df = df[df["Type1"].isin(selected_types)]

if selected_gens:
    df = df[df["Generation"].isin(selected_gens)]

if show_legendary == "Non-Legendary":
    df = df[~df["Legendary"]]
elif show_legendary == "Legendary only":
    df = df[df["Legendary"]]


# ── Helper: render a type badge ───────────────────────────────────────────────
def type_badge(type_name: str) -> str:
    color = TYPE_COLORS.get(type_name, "#888")
    return (
        f'<span class="type-badge" style="background:{color};">'
        f'{type_name}</span>'
    )


# ── Helper: stat color (green → yellow → red based on value) ─────────────────
def stat_color(val: int) -> str:
    if val >= 100:
        return "#5bde7a"
    if val >= 70:
        return "#f7d02c"
    if val >= 45:
        return "#EE8130"
    return "#C22E28"


# ── Helper: render the stat bar row ──────────────────────────────────────────
def stat_bar(label: str, val: int, max_val: int = 255) -> str:
    pct = min(int(val / max_val * 100), 100)
    color = stat_color(val)
    return f"""
    <div class="stat-row">
      <div class="stat-label">{label}</div>
      <div class="stat-bar-bg">
        <div class="stat-bar-fill" style="width:{pct}%;background:{color};"></div>
      </div>
      <div class="stat-val" style="color:{color};">{val}</div>
    </div>"""


# ── Helper: full Pokédex detail panel ────────────────────────────────────────
def render_detail(row):
    badges = type_badge(row["Type1"])
    if row["Type2"]:
        badges += type_badge(row["Type2"])

    artwork_col, info_col = st.columns([1, 1.6], gap="large")

    with artwork_col:
        st.image(row["ArtworkURL"], use_container_width=True)
        st.markdown(
            f'<div style="text-align:center;margin-top:4px;">'
            f'<img src="{row["AnimatedGifURL"]}" width="96" style="image-rendering:pixelated;"/>'
            f'<br><span style="font-size:0.75rem;color:#888;">Battle sprite</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    with info_col:
        gen_label = f"Gen {int(row['Generation'])}"
        leg_label = " ⭐ Legendary" if row["Legendary"] else ""
        st.markdown(
            f'<span class="pokedex-number">#{int(row["Number"]):04d}</span> '
            f'<span style="font-size:0.85rem;color:#888;">{gen_label}{leg_label}</span>',
            unsafe_allow_html=True,
        )
        st.markdown(f"## {row['Name']}")
        st.markdown(
            f'<span class="genus-text">{row["Genus"]}</span><br>'
            f'{badges}',
            unsafe_allow_html=True,
        )

        st.markdown(
            f'<div class="flavor-text">"{row["FlavorText"]}"</div>',
            unsafe_allow_html=True,
        )

        # Physical stats
        h = f"{row['HeightM']:.1f} m"
        w = f"{row['WeightKg']:.1f} kg"
        st.markdown(
            f'<div>'
            f'<span class="physical-stat">📏 {h}</span>'
            f'<span class="physical-stat">⚖️ {w}</span>'
            f'<span class="physical-stat">🐣 {row["EggGroup1"]}'
            + (f' / {row["EggGroup2"]}' if row["EggGroup2"] else "")
            + f'</span></div>',
            unsafe_allow_html=True,
        )

        st.markdown("<br>", unsafe_allow_html=True)

        # Stat bars
        stat_html = "".join([
            stat_bar("HP",   int(row["HP"])),
            stat_bar("ATK",  int(row["Attack"])),
            stat_bar("DEF",  int(row["Defense"])),
            stat_bar("SpATK", int(row["SpAtk"])),
            stat_bar("SpDEF", int(row["SpDef"])),
            stat_bar("SPD",  int(row["Speed"])),
        ])
        total_pct = min(int(row["TotalStats"]) / 720 * 100, 100)
        total_color = stat_color(int(row["TotalStats"]) // 6)
        stat_html += f"""
        <div style="margin-top:8px;font-size:0.8rem;color:#aaa;">
          Total: <strong style="color:{total_color}">{int(row['TotalStats'])}</strong>
        </div>"""
        st.markdown(stat_html, unsafe_allow_html=True)


# ── Main layout ───────────────────────────────────────────────────────────────
st.title("📖 Visual Pokédex")
st.caption(f"Showing **{len(df):,}** Pokémon — click any card to learn more!")

# Determine selected Pokémon (default: first in filtered list or session state)
if df.empty:
    st.warning("No Pokémon match your filters. Try adjusting the sidebar.")
    st.stop()

default_number = df.iloc[0]["Number"]
selected_number = st.session_state.get("selected_number", default_number)

# If the selected one got filtered out, reset to first visible
if selected_number not in df["Number"].values:
    selected_number = int(df.iloc[0]["Number"])
    st.session_state["selected_number"] = selected_number

selected_row = df[df["Number"] == selected_number].iloc[0]

# Detail panel
with st.container(border=True):
    render_detail(selected_row)

st.divider()

# ── Card grid ────────────────────────────────────────────────────────────────
st.subheader("All Pokémon")
CARDS_PER_ROW = 8
rows_data = [df.iloc[i : i + CARDS_PER_ROW] for i in range(0, len(df), CARDS_PER_ROW)]

for chunk in rows_data:
    cols = st.columns(CARDS_PER_ROW)
    for col, (_, row) in zip(cols, chunk.iterrows()):
        with col:
            # Highlight selected card
            is_selected = int(row["Number"]) == selected_number
            border_style = "2px solid #EE8130" if is_selected else "2px solid transparent"

            st.markdown(
                f'<div style="border:{border_style};border-radius:10px;padding:4px;'
                f'background:{"#1e2128" if is_selected else "transparent"};text-align:center;">'
                f'<img src="{row["AnimatedGifURL"]}" width="64" '
                f'style="image-rendering:pixelated;"/>'
                f'<br><span style="font-size:0.7rem;font-weight:600;">{row["Name"]}</span><br>'
                f'{type_badge(row["Type1"])}'
                f'</div>',
                unsafe_allow_html=True,
            )
            if st.button("", key=f"card_{int(row['Number'])}", help=row["Name"],
                         width="stretch"):
                st.session_state["selected_number"] = int(row["Number"])
                st.rerun()
