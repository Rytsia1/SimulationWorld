# World Generation Audit & Inventory (Phase 0)

This document records the Phase 0 audit of existing world-generation systems in `SimulationWorld` (`src/simworld/`) prior to building the Canon Registry (Phase 1) and future procedural generation expansions.

---

## 1. Core Audit Findings (Step 0.1)

### Modules Audited
- `src/simworld/worldgen.py` — Year-0 multi-race continent setup, region instantiation, character/house spawning, biome/person/house name generators.
- `src/simworld/world_map.py` — 60×60 2D biome & habitat grid via multi-octave Value Noise (`_fbm`), latitude/tectonic rules, 2-pass Cellular Automata smoothing, and race-aware tile fitness/expansion.
- `src/simworld/races.py` + `races.json` — 22 data-driven race/subrace specs (18 starting + 4 emergent: `half_elf`, `half_orc`, `tiefling`, `aasimar`), trait biases, mortality curves, and emergent hybrid race spawning.
- `src/simworld/cultures.py` — Independent 8-pillar cultural entities (language, ethos, values, law, architecture, marriage, funeral, traditions), multi-century hybridization (Creole synthesis), divergence, and institutional reform.
- `src/simworld/pantheon.py` + `pantheon.json` — 10-domain Forgotten Realms-inspired pantheon, Faith=Power rank scaling, faith schisms, mortal ascension, apocalyptic cults, and cross-system combat/diplomacy modifiers.
- `src/simworld/ancients.py` — 4 pre-timeline (`Year < 0`) extinct civilizations with Primordial Ruins (`LivingDungeon`), buried ancient artifacts, forgotten languages, and decipherable magical secrets.
- `src/simworld/artifacts.py` — Unique legendary artifacts (`MAX_ARTIFACTS = 18`) with full object biographies (forging, inheritance, looting, burial, cross-race rediscovery).
- `src/simworld/engine.py` — 4-phase yearly tick pipeline (`SimulationEngine`), orchestrating all Year-0 initializers and periodic 1y/5y/10y updates.
- `src/simworld/models.py` — Core dataclasses (`World`, `Region`, `Settlement`, `Faction`, `Character`, `Culture`, `DeityState`, `AncientCivilization`, `LegendaryArtifact`, `NobleHouse`, `GuildOrganization`, `LeyLine`, `EcoZone`, etc.).
- `src/simworld/config.py` — **Did not exist during initial audit** (`SimulationConfig` lived inline in `engine.py` with 5 fields); introduced in Phase 1 while re-exporting from `engine.py`.
- Supporting domain modules audited: `urban.py`, `nobility.py`, `magic.py`, `weave.py`, `storage.py`, `persistence.py`, `cli.py`.

---

### Answers to the 5 Audit Questions

1. **Which generators already exist?**
   - **Terrain & Biomes**: Procedural 60×60 `WorldMap` (`generate_world_map`) with 8 biomes (`OCEAN`, `PLAINS`, `FOREST`, `VOLCANIC`, `TUNDRA`, `COASTAL`, `UNDERGROUND`, `CORRUPTED_WASTELAND`), eastern volcanic danger corridor, and guaranteed minimum biome clusters.
   - **Year-0 World & Settlements**: `create_initial_world` seeds 8 starting enclaves (100 Outsider Humans at *Riftfall Haven* + 3 Elf enclaves + 1 Dwarf stronghold + 2 Dragonborn clans + 1 Halfling shire), founders, heirs, and city-state factions.
   - **Characters & Noble Houses**: `spawn_character` generates race-biased traits (`random_traits` / `inherit_traits`), D&D classes (`assign_dnd_class`), ages scaled to race lifespan, and house names (`generate_house_name`); `nobility.py` tracks first-class `NobleHouse` records, marriages, rivalries, regencies, and inheritance claims.
   - **Cultures**: `initialize_cultures` and `update_cultures_5y` generate and evolve 8-pillar cultures with biome/race/institution coupling, divergence, and diaspora hybridization.
   - **Pantheon**: `initialize_pantheon` loads 10 canonical domains from `pantheon.json` and updates ranks, schisms, cults, and mortal ascensions.
   - **Ancient Civilizations**: `initialize_ancient_civilizations` creates 4 extinct pre-timeline empires with linked primordial dungeons, buried artifacts, forgotten languages, and unlockable secrets.
   - **Artifacts**: `forge_legendary_artifact` creates up to 18 named heroic/cursed artifacts with multi-millennium biographies.
   - **Magic, Ecology & Institutions**: `magic.py` (4 Ley Lines + Ley Nexuses, Arcane Orders, Academies, Mythals), `ecology.py` (macro-sector Eco-Zones), `guilds.py`, `shadow_orders.py`, `urban.py` (Hamlet→City tiers & 5 districts).

2. **Which generators still rely on simple random selection?**
   - **Personal names** (`worldgen.py:generate_person_name`): flat `rng.choice(GIVEN_NAMES)` (48 race-agnostic names; no race/culture/phonetic rules).
   - **House names** (`worldgen.py:generate_house_name`): simple `HOUSE_PREFIXES` + `HOUSE_SUFFIXES` concatenation (no racial or linguistic differentiation).
   - **Region/settlement names** (`worldgen.py:generate_region_name`): simple biome prefix + suffix concatenation (ignoring culture/language).
   - **Ancient civilizations** (`ancients.py`): picks civilization name, ruin name, artifact name, and rise/fall years uniformly from 4 fixed template tuples.
   - **Artifact names** (`artifacts.py`): draws uniformly from `HEROIC_NAMES` / `CURSED_NAMES` per archetype with no cultural/material/creator naming synthesis.
   - **Regent names** (`nobility.py`): fixed 12-name `_REGENT_NAMES` tuple.
   - **Language naming** (`cultures.py`): simple string templates (`"{city_stem}ish {dialect}"`, `"{root}-{foreign_race} Creole"`) without phonology, lexicon, or naming grammar.

3. **Which generators already model cross-data relationships?**
   - **`world_map.py`**: `compute_habitat_fitness` & `find_best_expansion_tile` strongly couple subrace traits (`forest_synergy`, `fire_immunity`, `cold_immunity`, `subterranean_home`, `coastal_trade`) with biome yields, spacing, maritime reach, and ruins.
   - **`races.py` + `worldgen.py`**: Lifespan-scaled mortality, racial trait biases + parental inheritance, and causal emergent race genesis (`Half-Elf` from 50y Human-Elf peace; `Half-Orc` from frontier conflict heat; `Tiefling` from Infernal Pacts; `Aasimar` from Celestial intervention).
   - **`cultures.py`**: Links biome, race, urban buildings (`academy`, `market`, `temple`), faith devotion, diaspora diversity, diplomacy offsets, and marriage prestige.
   - **`pantheon.py`**: Links population shares to divine rank (`GREATER`..`FORGOTTEN`), ruler empathy/ambition to schisms, mass casualties to apocalyptic cults, and domain ranks to Celestial power, military, trade, and infernal pacts.
   - **`urban.py`**: Links population hysteresis to tiers (`Hamlet`→`City`), coastal biome to harbors, ruler traits & ley flux to district construction.
   - **`ancients.py` + `dungeons.py` + `artifacts.py`**: Links primordial ruins, buried ancient artifacts, forgotten languages, and academy/archive decipherment.

4. **Are generated results stored permanently?**
   - **Yes, across two persistence layers**:
     - `storage.py`: Writes full end-of-run state to SQLite (20+ tables: `run_meta`, `regions`, `settlements`, `factions`, `diplomacy_relations`, `wars`, `artifacts`, `dungeons`, `pantheon`, `ley_lines`, `arcane_orders`, `guilds`, `noble_houses`, `inheritance_claims`, `migration_waves`, `ancient_civilizations`, `cultures`, `characters`, `events`, `snapshots`, `settlement_snapshots`), plus auto-exported `_events.jsonl` and optional `_web.json`.
     - `persistence.py`: Lossless typed-JSON + zlib compressed engine checkpoints in SQLite (`sessions`, `session_checkpoints`) preserving full `World` state and `rng.getstate()`.
   - **Gap prior to Phase 1**: No permanent storage or schema existed for Canon Entities, Canon Constraints, or Historical Anchors.

5. **Do all generators use deterministic seeds?**
   - **Yes.** Static inspection across all `src/simworld/*.py` files confirmed **zero** calls to Python's unseeded global `random.*` functions.
   - `SimulationEngine` initializes a single `self.rng = random.Random(config.seed)` and passes `rng` explicitly to every generator; `world_map.py` uses deterministic 32-bit integer hashing (`_hash2d`) seeded from `config.seed`.
   - `tests/test_simulation.py` and `tests/test_engine_stepping.py` verify deterministic repeatability and checkpoint parity.

---

### Audit Defects & Canon Risks Discovered
1. **`pantheon.json` ↔ `races.json` Subrace ID Mismatch (Fixed in Phase 0)**:
   - `pantheon.json` listed `elf_high`, `elf_wood`, `elf_dark`, `dwarf_hill`, `dwarf_mountain`, `halfling_lightfoot`, `halfling_stout`, `dragonborn_metallic`, and `dragonborn_chromatic`, whereas `races.json` defines `high_elf`, `wood_elf`, `dark_elf`, `hill_dwarf`, `mountain_dwarf`, `lightfoot_halfling`, `stout_halfling`, and 10 individual `dragonborn_<color>` IDs with `alignment_group` (`Metallic` / `Chromatic`).
   - As a result, `if s.subrace_id in pref_races:` in `pantheon.py` failed to match most native races. Fixed in Phase 0 by normalizing `pantheon.json` IDs and adding Dragonborn alignment-group matching in `pantheon.py`.
2. **Unconstrained In-Place Deity Overwrite**:
   - `_check_mortal_ascension` in `pantheon.py` mutated `deity.name` and `deity.epithet` directly without checking canon constraints or distinguishing immutable canon identity from permitted forgotten-domain ascension. Guarded in Phase 1 via `CanonValidator` (Soft-Guard).
3. **No Canon Guardrails or Historical Anchors**:
   - Generators had no central registry to check immutability, forbid unauthorized deities/races/duplicate unique artifacts, or protect immutable historical facts. Resolved in Phase 1.

---

## 2. Generation Inventory (Step 0.2)

| Domain | Existing Implementation | Relational Coupling | Determinism | Permanent Storage | Required Action |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Geography** | `world_map.py` (60×60 FBM+CA biome grid, 8 biomes, danger corridor) + `worldgen.py` (`Region` creation) | High (biome ↔ race habitat fitness, ecology zones, coastal harbors, danger zone defense) | Deterministic (`_hash2d` + seeded `rng`) | `run_meta.biome_grid`, `regions` table, checkpoints | **Expand** (multi-continent / named geographic features, rivers, canon landmarks) |
| **Cultures** | `cultures.py` (8-pillar cultures, divergence, diaspora hybridization, institutional reform) | High (biome, race, buildings, diplomacy, funerals, marriage prestige) | Seeded `rng` | `cultures` table, `settlements.culture_id`, checkpoints | **Expand** (deeper cultural artifacts, naming influence, canon culture anchors) |
| **Races** | `races.py` + `races.json` (18 base + 4 emergent subraces, trait biases, lifespan mortality) | High (habitat fitness, diplomacy matrix, emergent peace/war/planar triggers) | Seeded `rng` | Static JSON + `settlements`/`characters`/`factions` columns | **Audit constraints** (enforce canonical race registry & emergent rules via `CanonValidator`) |
| **Characters** | `worldgen.py` (`spawn_character`, trait inheritance, D&D class assignment) + `engine.py` | Medium (race biases, parent traits, D&D class, ruler AI, lichdom/chosen) | Seeded `rng` | `characters` table, checkpoints | **Expand** (culture-aware naming, deeper life arcs, non-ruler notables) |
| **Pantheon** | `pantheon.py` + `pantheon.json` (10 domains, Faith=Power ranks, schisms, cults, ascension) | High (population share, celestials, fiends, warfare, diplomacy, trade) | Seeded `rng` | `pantheon` table, `settlements` faith columns, checkpoints | **Protect canon** (immutable deity identities, `allow_new_deities=False`, soft-guard ascension, subrace ID fix) |
| **Ancient civilizations** | `ancients.py` (4 pre-timeline archetypes, primordial dungeons, buried artifacts, decipherment) | Medium-High (linked dungeons, artifacts, forgotten languages, secret buffs) | Seeded `rng` | `ancient_civilizations` table, checkpoints | **Expand** (pin canonical ancient facts & anchors, richer pre-history timelines) |
| **Artifacts** | `artifacts.py` (`MAX_ARTIFACTS=18`, heroic/cursed pools, object biographies, looting/burial) | High (forging deeds, city sacks, ruins burial, cross-race rediscovery, combat/tech buffs) | Seeded `rng` | `artifacts` table (`history_json`), checkpoints | **Expand** (protect unique canon artifacts, culture/material-aware forging) |
| **Settlements** | `worldgen.py` + `urban.py` (Hamlet→City hysteresis, 5 buildings) + `engine.py` | High (food, trade, defense, guilds, academies, mythals, diaspora, festivals) | Seeded `rng` | `settlements` & `settlement_snapshots` tables, checkpoints | **Expand** (richer district/landmark generation, culture-driven settlement naming) |
| **Languages** | `cultures.py` (family/dialect strings + Creole labels) + `worldgen.py` (flat name pools) + `ancients.py` (4 forgotten language names) | Low-Medium (shared language family gives diplomacy bonus; ancient decipherment) | Seeded `rng` | `cultures` & `ancient_civilizations` tables | **Build deeper system** (phonology/morpheme lexicons driving person, house, place & artifact names) |
| **Political structures** | `nobility.py` (NobleHouse, marriages, rivalries, claims, regency) + `diplomacy.py` (City-State/Kingdom/Empire tiers, factions) + `guilds.py` + `shadow_orders.py` | High (dynastic claims, succession wars, alliances, vassals, covert cells) | Seeded `rng` | `factions`, `noble_houses`, `inheritance_claims`, `diplomacy_relations`, `wars`, `guilds` | **Expand** (succession laws, government types, noble titles & regional vassalage) |
