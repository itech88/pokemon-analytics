import sys
import duckdb
from pathlib import Path
import streamlit as st

DB_PATH = Path(__file__).parent.parent / "pokemon.duckdb"

# Add project root to path so build_db can be imported regardless of cwd
_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

TYPE_COLORS = {
    "Normal":"#A8A77A","Fire":"#EE8130","Water":"#6390F0","Electric":"#F7D02C",
    "Grass":"#7AC74C","Ice":"#96D9D6","Fighting":"#C22E28","Poison":"#A33EA1",
    "Ground":"#E2BF65","Flying":"#A98FF3","Psychic":"#F95587","Bug":"#A6B91A",
    "Rock":"#B6A136","Ghost":"#735797","Dragon":"#6F35FC","Dark":"#705746",
    "Steel":"#B7B7CE","Fairy":"#D685AD",
}

TYPE_ORDER = [
    "Normal","Fire","Water","Electric","Grass","Ice","Fighting","Poison",
    "Ground","Flying","Psychic","Bug","Rock","Ghost","Dragon","Dark","Steel","Fairy",
]

@st.cache_resource
def get_con():
    if not DB_PATH.exists():
        from build_db import build
        build(DB_PATH)
    return duckdb.connect(str(DB_PATH), read_only=True)
