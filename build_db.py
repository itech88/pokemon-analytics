#!/usr/bin/env python3
"""
build_db.py
Creates pokemon.duckdb and registers all semantic-layer views from the 6 CSVs.
Re-running this script is safe — it drops and recreates every view.

Run:  python3 build_db.py
"""

import duckdb
from pathlib import Path

DATA_DIR = Path(__file__).parent
DB_PATH  = DATA_DIR / "pokemon.duckdb"

# Absolute CSV paths (DuckDB needs them)
CSV = {
    "pokemon":      str(DATA_DIR / "pokemon_data.csv"),
    "abilities":    str(DATA_DIR / "Pokemon_Abilities.csv"),
    "locations":    str(DATA_DIR / "Pokemon_Locations.csv"),
    "type_attrs":   str(DATA_DIR / "Types_Attributes.csv"),
    "type_eff":     str(DATA_DIR / "Type_effectiveness.csv"),
    "pokedex":      str(DATA_DIR / "pokedex_data.csv"),
    "evolution":    str(DATA_DIR / "evolution_chains.csv"),
}

def build(db_path: Path = DB_PATH) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(db_path))

    # ── Raw tables (loaded once from CSV) ────────────────────────────────────
    # DuckDB can query CSVs directly; we materialise them as persistent tables
    # so queries are instant on every notebook open.

    con.execute("DROP TABLE IF EXISTS raw_pokemon   CASCADE")
    con.execute("DROP TABLE IF EXISTS raw_abilities CASCADE")
    con.execute("DROP TABLE IF EXISTS raw_locations CASCADE")
    con.execute("DROP TABLE IF EXISTS raw_type_attrs CASCADE")
    con.execute("DROP TABLE IF EXISTS raw_type_eff  CASCADE")
    con.execute("DROP TABLE IF EXISTS raw_pokedex   CASCADE")
    con.execute("DROP TABLE IF EXISTS raw_evolution CASCADE")

    con.execute(f"""
        CREATE TABLE raw_pokemon AS
        SELECT * FROM read_csv_auto('{CSV["pokemon"]}', header=true)
    """)
    con.execute(f"""
        CREATE TABLE raw_abilities AS
        SELECT * FROM read_csv_auto('{CSV["abilities"]}', header=true)
    """)
    con.execute(f"""
        CREATE TABLE raw_locations AS
        SELECT * FROM read_csv_auto('{CSV["locations"]}', header=true)
    """)
    con.execute(f"""
        CREATE TABLE raw_type_attrs AS
        SELECT * FROM read_csv_auto('{CSV["type_attrs"]}', header=true)
    """)
    con.execute(f"""
        CREATE TABLE raw_type_eff AS
        SELECT * FROM read_csv_auto('{CSV["type_eff"]}', header=true)
    """)
    con.execute(f"""
        CREATE TABLE raw_pokedex AS
        SELECT * FROM read_csv_auto('{CSV["pokedex"]}', header=true)
    """)
    con.execute(f"""
        CREATE TABLE raw_evolution AS
        SELECT * FROM read_csv_auto('{CSV["evolution"]}', header=true)
    """)

    # ── Semantic layer views ──────────────────────────────────────────────────

    # VIEW: pokemon_full
    # One row per Pokemon entry (base + forms). Adds a computed TotalStats column
    # and a clean IsForm flag so you can easily filter to base forms only.
    con.execute("DROP VIEW IF EXISTS pokemon_full")
    con.execute("""
        CREATE VIEW pokemon_full AS
        SELECT
            p.Number,
            p.Name,
            p.Type1,
            p.Type2,
            p.HP,
            p.Attack,
            p.Defense,
            p.SpAtk,
            p.SpDef,
            p.Speed,
            p.HP + p.Attack + p.Defense + p.SpAtk + p.SpDef + p.Speed AS TotalStats,
            p.Generation,
            p.Legendary,
            -- TRUE when the name contains '(' — marks regional/mega/gmax forms
            p.Name LIKE '%(%' AS IsForm,
        FROM raw_pokemon p
    """)

    # VIEW: pokemon_base
    # Only the canonical (non-form) entries — one row per Pokédex number.
    # Useful for generation/legendary analysis where you don't want Mega forms
    # doubling up counts.
    con.execute("DROP VIEW IF EXISTS pokemon_base")
    con.execute("""
        CREATE VIEW pokemon_base AS
        SELECT * FROM pokemon_full WHERE IsForm = false
    """)

    # VIEW: pokemon_full_dex
    # pokemon_base enriched with visual and Pokedex metadata from raw_pokedex.
    # Used by the kid-friendly Visual Pokedex page.
    con.execute("DROP VIEW IF EXISTS pokemon_full_dex")
    con.execute("""
        CREATE VIEW pokemon_full_dex AS
        SELECT
            p.Number,
            p.Name,
            p.Type1,
            p.Type2,
            p.HP,
            p.Attack,
            p.Defense,
            p.SpAtk,
            p.SpDef,
            p.Speed,
            p.HP + p.Attack + p.Defense + p.SpAtk + p.SpDef + p.Speed AS TotalStats,
            p.Generation,
            p.Legendary,
            d.HeightM,
            d.WeightKg,
            d.BaseExperience,
            d.ArtworkURL,
            d.AnimatedGifURL,
            d.CaptureRate,
            d.BaseHappiness,
            d.GenderRate,
            d.Genus,
            d.FlavorText,
            d.Color,
            d.Shape,
            d.Habitat,
            d.EggGroup1,
            d.EggGroup2,
            d.GrowthRate
        FROM pokemon_base p
        LEFT JOIN raw_pokedex d ON d.Number = p.Number
    """)

    # VIEW: pokemon_with_abilities
    # pokemon_base joined to abilities (one row per ability per Pokemon).
    con.execute("DROP VIEW IF EXISTS pokemon_with_abilities")
    con.execute("""
        CREATE VIEW pokemon_with_abilities AS
        SELECT
            p.Number,
            p.Name,
            p.Type1,
            p.Type2,
            p.TotalStats,
            p.Generation,
            p.Legendary,
            a.AbilityName,
            a.IsHidden
        FROM pokemon_base p
        JOIN raw_abilities a ON a.Number = p.Number
    """)

    # VIEW: pokemon_with_locations
    # pokemon_base joined to encounter locations.
    # A Pokemon can appear in multiple areas — this view fans out those rows.
    con.execute("DROP VIEW IF EXISTS pokemon_with_locations")
    con.execute("""
        CREATE VIEW pokemon_with_locations AS
        SELECT
            p.Number,
            p.Name,
            p.Type1,
            p.Type2,
            p.Generation,
            p.Legendary,
            l.Region,
            l.AreaName,
            l.EncounterRate
        FROM pokemon_base p
        JOIN raw_locations l ON l.Number = p.Number
    """)

    # VIEW: type_matchup_matrix
    # Full 18×18 matrix with all relationships spelled out.
    # Rows with no entry in raw_type_eff mean multiplier = 1.0 (neutral).
    con.execute("DROP VIEW IF EXISTS type_matchup_matrix")
    con.execute("""
        CREATE VIEW type_matchup_matrix AS
        WITH all_types AS (
            SELECT DISTINCT AttackingType AS TypeName FROM raw_type_eff
        ),
        cross_join AS (
            SELECT a.TypeName AS AttackingType, d.TypeName AS DefendingType
            FROM all_types a CROSS JOIN all_types d
        )
        SELECT
            c.AttackingType,
            c.DefendingType,
            COALESCE(e.Multiplier, 1.0) AS Multiplier
        FROM cross_join c
        LEFT JOIN raw_type_eff e
            ON e.AttackingType = c.AttackingType
           AND e.DefendingType = c.DefendingType
        ORDER BY c.AttackingType, c.DefendingType
    """)

    # VIEW: stat_summary_by_type
    # Aggregate stats per primary type — average and max of each stat.
    # Uses only base-form Pokemon, excludes legendaries for a fair comparison.
    con.execute("DROP VIEW IF EXISTS stat_summary_by_type")
    con.execute("""
        CREATE VIEW stat_summary_by_type AS
        SELECT
            Type1                          AS Type,
            COUNT(*)                       AS Count,
            ROUND(AVG(TotalStats), 1)      AS AvgTotal,
            ROUND(AVG(HP),      1)         AS AvgHP,
            ROUND(AVG(Attack),  1)         AS AvgAttack,
            ROUND(AVG(Defense), 1)         AS AvgDefense,
            ROUND(AVG(SpAtk),   1)         AS AvgSpAtk,
            ROUND(AVG(SpDef),   1)         AS AvgSpDef,
            ROUND(AVG(Speed),   1)         AS AvgSpeed,
            MAX(TotalStats)                AS MaxTotal
        FROM pokemon_base
        WHERE Legendary = false
        GROUP BY Type1
        ORDER BY AvgTotal DESC
    """)

    # VIEW: stat_summary_by_generation
    # Average stats per generation — reveals power-creep trend.
    con.execute("DROP VIEW IF EXISTS stat_summary_by_generation")
    con.execute("""
        CREATE VIEW stat_summary_by_generation AS
        SELECT
            Generation,
            COUNT(*)                    AS Count,
            COUNT(*) FILTER (WHERE Legendary) AS Legendaries,
            ROUND(AVG(TotalStats), 1)   AS AvgTotal,
            ROUND(AVG(HP),      1)      AS AvgHP,
            ROUND(AVG(Attack),  1)      AS AvgAttack,
            ROUND(AVG(Defense), 1)      AS AvgDefense,
            ROUND(AVG(SpAtk),   1)      AS AvgSpAtk,
            ROUND(AVG(SpDef),   1)      AS AvgSpDef,
            ROUND(AVG(Speed),   1)      AS AvgSpeed
        FROM pokemon_base
        GROUP BY Generation
        ORDER BY Generation
    """)

    # VIEW: legendary_vs_normal
    # Side-by-side stat averages for legendary vs non-legendary base forms.
    con.execute("DROP VIEW IF EXISTS legendary_vs_normal")
    con.execute("""
        CREATE VIEW legendary_vs_normal AS
        SELECT
            CASE WHEN Legendary THEN 'Legendary / Mythical' ELSE 'Non-Legendary' END AS Group,
            COUNT(*)                    AS Count,
            ROUND(AVG(TotalStats), 1)   AS AvgTotal,
            ROUND(AVG(HP),      1)      AS AvgHP,
            ROUND(AVG(Attack),  1)      AS AvgAttack,
            ROUND(AVG(Defense), 1)      AS AvgDefense,
            ROUND(AVG(SpAtk),   1)      AS AvgSpAtk,
            ROUND(AVG(SpDef),   1)      AS AvgSpDef,
            ROUND(AVG(Speed),   1)      AS AvgSpeed
        FROM pokemon_base
        GROUP BY Legendary
        ORDER BY Legendary DESC
    """)

    # VIEW: top_pokemon_by_stat
    # Ranks every base-form Pokemon within its type by a given stat.
    # (Use this in notebook with: WHERE StatRank_Total <= 5)
    con.execute("DROP VIEW IF EXISTS top_pokemon_by_stat")
    con.execute("""
        CREATE VIEW top_pokemon_by_stat AS
        SELECT
            Number,
            Name,
            Type1,
            Type2,
            Generation,
            Legendary,
            TotalStats,
            HP, Attack, Defense, SpAtk, SpDef, Speed,
            RANK() OVER (PARTITION BY Type1 ORDER BY TotalStats DESC) AS StatRank_Total,
            RANK() OVER (PARTITION BY Type1 ORDER BY Speed    DESC) AS StatRank_Speed,
            RANK() OVER (PARTITION BY Type1 ORDER BY Attack   DESC) AS StatRank_Attack,
            RANK() OVER (PARTITION BY Type1 ORDER BY Defense  DESC) AS StatRank_Defense
        FROM pokemon_base
    """)

    # VIEW: region_encounter_summary
    # Count of unique Pokemon catchable per region and generation.
    con.execute("DROP VIEW IF EXISTS region_encounter_summary")
    con.execute("""
        CREATE VIEW region_encounter_summary AS
        SELECT
            l.Region,
            p.Generation,
            COUNT(DISTINCT l.Number)    AS UniquePokemon,
            ROUND(AVG(l.EncounterRate), 1) AS AvgEncounterRate
        FROM raw_locations l
        JOIN pokemon_base p ON p.Number = l.Number
        GROUP BY l.Region, p.Generation
        ORDER BY l.Region, p.Generation
    """)

    # VIEW: dual_type_distribution
    # How many Pokemon have each type combination (Type1 + Type2).
    con.execute("DROP VIEW IF EXISTS dual_type_distribution")
    con.execute("""
        CREATE VIEW dual_type_distribution AS
        SELECT
            Type1,
            COALESCE(Type2, '—') AS Type2,
            COUNT(*) AS Count,
            ROUND(AVG(TotalStats), 1) AS AvgTotal
        FROM pokemon_base
        GROUP BY Type1, Type2
        ORDER BY Count DESC
    """)

    # VIEW: evolution_paths
    # Recursive walk from each chain root (a species that never appears as an
    # evolves_into_id) down to every descendant, recording depth and a readable
    # path string. Validates the recursive CTE on branching chains (Eevee, depth 2).
    con.execute("DROP VIEW IF EXISTS evolution_paths")
    con.execute("""
        CREATE VIEW evolution_paths AS
        WITH RECURSIVE walk AS (
            -- Anchor: each distinct chain root (a species never reached by evolution)
            SELECT DISTINCT
                e.species_id AS root_id,
                e.species_id AS node_id,
                0            AS depth,
                CAST(e.species_id AS VARCHAR) AS path_string,
                e.chain_id
            FROM raw_evolution e
            WHERE NOT EXISTS (
                SELECT 1 FROM raw_evolution p
                WHERE p.evolves_into_id = e.species_id
            )
            UNION ALL
            -- Step from the current node to each of its evolutions
            SELECT
                w.root_id,
                e.evolves_into_id AS node_id,
                w.depth + 1,
                w.path_string || '→' || e.evolves_into_id,
                e.chain_id
            FROM walk w
            JOIN raw_evolution e ON e.species_id = w.node_id
        )
        SELECT * FROM walk
    """)

    con.execute("CHECKPOINT")

    print("pokemon.duckdb built successfully.")
    print()

    views = con.execute("""
        SELECT table_name, table_type
        FROM information_schema.tables
        WHERE table_schema = 'main'
        ORDER BY table_type DESC, table_name
    """).fetchall()

    col_w = max(len(r[0]) for r in views) + 2
    print(f"  {'Name':<{col_w}}  Type")
    print(f"  {'-'*col_w}  ------")
    for name, kind in views:
        icon = "📋" if kind == "BASE TABLE" else "🔍"
        print(f"  {icon} {name:<{col_w - 3}}  {kind}")

    return con


if __name__ == "__main__":
    build()
