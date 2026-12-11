"""Terrain Mutation for Extreme Battles & Permanent Map Landmarks (pure Python)."""

from __future__ import annotations

import math
import random
from typing import Any, Callable

from simworld.models import Biome, MapLandmark, TerrainScar, World
from simworld.world_map import BIOME_PROFILES, Landform, MapTile

MAX_HISTORY_LANDMARKS = 40
SCAR_DEDUPE_DIST = 4.5

EmitFn = Callable[..., Any]

_SCAR_SPECS: dict[str, dict[str, Any]] = {
    "BONEFIELD": {
        "mutated_biome": None,
        "healable": True,
        "default_radius": 2.0,
        "ley_bonus": 0.05,
        "mineral_bonus": 0.15,
        "defense_bonus": 0.10,
        "prestige_bonus": 0.18,
        "bonus_summary": "+15% relics/minerals, +10% defensive memorial, lingering war-dead aura",
        "impact_mutated": 8,
        "impact_landmark": 7,
        "templates": (
            "Field of Skulls outside {place}",
            "The Ashen Bonefield of {place}",
            "Valley of Broken Banners near {place}",
            "Weeping Barrens of {place}",
        ),
        "generic_names": (
            "Field of Ten Thousand Skulls",
            "The Red Bonefield",
            "Hollow of Broken Swords",
            "The Crimson Barrens",
        ),
    },
    "ARCANE_CRATER": {
        "mutated_biome": Biome.CORRUPTED_WASTELAND,
        "healable": False,
        "default_radius": 2.5,
        "ley_bonus": 0.25,
        "mineral_bonus": 0.30,
        "defense_bonus": 0.0,
        "prestige_bonus": 0.22,
        "bonus_summary": "+0.25 permanent ley flux, +30% arcane crystal deposits, vitrified hazard zone",
        "impact_mutated": 9,
        "impact_landmark": 8,
        "templates": (
            "Glass Crater of {place}",
            "The Vitrified Rift of {place}",
            "Shattered Weave Basin near {place}",
            "Spellscarred Hollow of {place}",
        ),
        "generic_names": (
            "The Glass Crater",
            "Starfall Arcane Basin",
            "The Vitrified Abyss",
            "Shattered Weave Hollow",
        ),
    },
    "DRAGONSCAR": {
        "mutated_biome": Biome.VOLCANIC,
        "healable": False,
        "default_radius": 2.2,
        "ley_bonus": 0.08,
        "mineral_bonus": 0.40,
        "defense_bonus": 0.15,
        "prestige_bonus": 0.20,
        "bonus_summary": "+40% obsidian & fire-forged ores, scorched volcanic caldera",
        "impact_mutated": 9,
        "impact_landmark": 8,
        "templates": (
            "Wyrmscar Caldera of {place}",
            "Cinder Maw outside {place}",
            "The Dragon-Burned Wastes of {place}",
            "Ashwing Crater near {place}",
        ),
        "generic_names": (
            "Wyrmscar Caldera",
            "The Cinder Maw",
            "Scorched Fang Basin",
            "Emberwing Wastes",
        ),
    },
    "HELLFIRE_CHASM": {
        "mutated_biome": Biome.CORRUPTED_WASTELAND,
        "healable": True,
        "default_radius": 2.2,
        "ley_bonus": 0.18,
        "mineral_bonus": 0.28,
        "defense_bonus": 0.25,
        "prestige_bonus": 0.20,
        "bonus_summary": "+25% chasm fortification, +28% brimstone ores, planar fissure aura",
        "impact_mutated": 9,
        "impact_landmark": 8,
        "templates": (
            "Maw of Brimstone near {place}",
            "Hellfire Chasm of {place}",
            "The Infernal Rift of {place}",
            "Cleft of Fallen Wings near {place}",
        ),
        "generic_names": (
            "Maw of Brimstone",
            "The Hellfire Chasm",
            "Scar of the Blood War",
            "Abyssal Cleft",
        ),
    },
    "BLIGHTED_OSSUARY": {
        "mutated_biome": None,
        "healable": True,
        "default_radius": 2.0,
        "ley_bonus": 0.20,
        "mineral_bonus": 0.25,
        "defense_bonus": 0.12,
        "prestige_bonus": 0.18,
        "bonus_summary": "+20% dark ley resonance, +25% buried relics, haunted necropolis ground",
        "impact_mutated": 8,
        "impact_landmark": 7,
        "templates": (
            "The Weeping Ossuary of {place}",
            "Lichfall Barrow near {place}",
            "Blighted Cryptfields of {place}",
            "Ashen Reliquary of {place}",
        ),
        "generic_names": (
            "The Weeping Ossuary",
            "Lichfall Barrow",
            "The Pale Necropolis",
            "Dreadmoor Reliquary",
        ),
    },
    "SHATTERED_MONUMENT": {
        "mutated_biome": None,
        "healable": False,
        "default_radius": 1.6,
        "ley_bonus": 0.08,
        "mineral_bonus": 0.20,
        "defense_bonus": 0.25,
        "prestige_bonus": 0.24,
        "bonus_summary": "+25% ruin bastion defense, +24% pilgrimage prestige, expedition site",
        "impact_mutated": 8,
        "impact_landmark": 7,
        "templates": (
            "Shattered Spire of {place}",
            "Fallen Bastion of {place}",
            "Ruined Colonnade of {place}",
            "Broken Crown of {place}",
        ),
        "generic_names": (
            "The Shattered Spire",
            "Fallen Monument of Ages",
            "Broken Crown Ruins",
            "The Sundered Pillar",
        ),
    },
}

_NATURAL_NAMES: dict[str, tuple[str, ...]] = {
    "NATURAL_PEAK": (
        "Worldspine Spire",
        "Crown of Cinders",
        "Aetherpeak Summit",
        "Skybreaker Crag",
        "Sovereign Caldera",
    ),
    "ANCIENT_GROVE": (
        "Elderwood Heart",
        "Whispering Canopy",
        "Firstbloom Sanctuary",
        "Sylvan Crown",
        "Heartroot Glade",
    ),
    "SUNKEN_ABYSS": (
        "The Deep Delve",
        "Sunken Mithril Vault",
        "Abyssal Karst",
        "Hollow Earth Maw",
        "Sunless Chasm",
    ),
    "TITAN_COAST": (
        "Titan's Promontory",
        "Stormbreak Cape",
        "Gilded Sea-Arch",
        "Horizon's Spire",
        "Tidecaller Headland",
    ),
    "FROST_CROWN": (
        "Glacier Crown",
        "Frostveil Monolith",
        "Rimeheart Peak",
        "Winter's Throne",
        "Shivering Pinnacle",
    ),
}


def invalidate_landmark_cache(world: World) -> None:
    """Clear O(1) spatial lookup cache for landmark bonuses."""
    world.__dict__.pop("_landmark_bonus_cache", None)


def _unique_landmark_name(world: World, base_name: str) -> str:
    existing = {lm.name for lm in world.map_landmarks.values()}
    if base_name not in existing:
        return base_name
    for suffix in ("II", "III", "IV", "V", "VI"):
        cand = f"{base_name} {suffix}"
        if cand not in existing:
            return cand
    return f"{base_name} (Y{world.year})"


def _far_enough(x: float, y: float, chosen: list[tuple[float, float]], min_dist: float) -> bool:
    min_sq = min_dist * min_dist
    for cx, cy in chosen:
        dx = x - cx
        dy = y - cy
        if dx * dx + dy * dy < min_sq:
            return False
    return True


def initialize_natural_landmarks(world: World) -> list[MapLandmark]:
    """Seed 4-6 iconic Year-0 Natural Primordial Landmarks using an isolated sub-RNG.

    Never consumes draws from the shared worldgen RNG so Year-0 settlement names
    and geography remain bit-identical across runs.
    """
    wmap = world.world_map
    if wmap is None or not wmap.tiles:
        return []
    if any(lm.origin == "NATURAL" for lm in world.map_landmarks.values()):
        return [lm for lm in world.map_landmarks.values() if lm.origin == "NATURAL"]

    sub_seed = ((world.seed * 0xA3C59AC3) ^ 0x517CC1B7) & 0xFFFFFFFFFFFFFFFF
    rng = random.Random(sub_seed)

    habitable = [t for t in wmap.tiles if t.habitable]
    if not habitable:
        return []

    min_spacing = max(8.0, min(wmap.width, wmap.height) * 0.14)
    chosen_coords: list[tuple[float, float]] = []
    created: list[MapLandmark] = []

    def _pick_best(candidates: list[MapTile], score_fn: Callable[[MapTile], float]) -> MapTile | None:
        if not candidates:
            return None
        ranked = sorted(candidates, key=score_fn, reverse=True)
        for tile in ranked[:40]:
            if _far_enough(float(tile.x), float(tile.y), chosen_coords, min_spacing):
                return tile
        # Fallback with relaxed spacing if map is cramped
        for tile in ranked[:40]:
            if _far_enough(float(tile.x), float(tile.y), chosen_coords, min_spacing * 0.5):
                return tile
        return None

    def _add_natural(
        kind: str,
        tile: MapTile,
        description: str,
        bonus_summary: str,
        ley: float,
        mineral: float,
        defense: float,
        prestige: float,
    ) -> None:
        names = _NATURAL_NAMES[kind]
        base_name = rng.choice(names)
        name = _unique_landmark_name(world, base_name)
        lid = world.allocate_landmark_id()
        lm = MapLandmark(
            id=lid,
            kind=kind,
            origin="NATURAL",
            name=name,
            x=float(tile.x),
            y=float(tile.y),
            created_year=0,
            biome=tile.biome.value,
            description=description,
            local_bonus_summary=bonus_summary,
            ley_bonus=ley,
            mineral_bonus=mineral,
            defense_bonus=defense,
            prestige_bonus=prestige,
            scar_id=None,
            related_settlement_name=None,
        )
        world.map_landmarks[lid] = lm
        chosen_coords.append((lm.x, lm.y))
        created.append(lm)

    # 1. NATURAL_PEAK — highest volcanic or mountain/plateau summit
    peak_cands = [
        t for t in habitable
        if t.biome == Biome.VOLCANIC or t.landform in (Landform.MOUNTAIN, Landform.PLATEAU)
    ] or habitable
    peak = _pick_best(peak_cands, lambda t: t.elevation * 2.0 + t.mineral_richness * 0.35 + (0.25 if t.biome == Biome.VOLCANIC else 0.0))
    if peak is not None:
        _add_natural(
            "NATURAL_PEAK",
            peak,
            f"A towering primordial {peak.sub_biome.lower()} summit visible across the horizon since the dawn of the world.",
            "+18% mineral richness, +25% highland defense, +12% prestige",
            ley=0.05,
            mineral=0.18,
            defense=0.25,
            prestige=0.12,
        )

    # 2. ANCIENT_GROVE — densest ancient forest
    forest_cands = [t for t in habitable if t.biome == Biome.FOREST]
    grove = _pick_best(forest_cands, lambda t: t.rainfall + t.base_food_yield + (0.25 if t.river_id is not None else 0.0))
    if grove is not None:
        _add_natural(
            "ANCIENT_GROVE",
            grove,
            f"An unbroken primeval {grove.sub_biome.lower()} sanctuary of colossal canopy trees and ancient spirits.",
            "+12% ley resonance, +10% woodland defense, +14% pilgrimage prestige",
            ley=0.12,
            mineral=0.04,
            defense=0.10,
            prestige=0.14,
        )

    # 3. SUNKEN_ABYSS — deepest subterranean cavern or rich underground chasm
    under_cands = [t for t in habitable if t.biome == Biome.UNDERGROUND]
    if not under_cands:
        under_cands = [t for t in habitable if t.landform == Landform.BASIN or t.has_underground_water]
    abyss = _pick_best(under_cands, lambda t: t.mineral_richness * 1.4 + t.base_defense * 0.3 + (0.4 if t.has_underground_water else 0.0))
    if abyss is not None:
        _add_natural(
            "SUNKEN_ABYSS",
            abyss,
            f"A vast subterranean chasm beneath {abyss.sub_biome.lower()} veins, humming with mineral wealth.",
            "+28% mineral richness, +20% subterranean defense, +10% prestige",
            ley=0.08,
            mineral=0.28,
            defense=0.20,
            prestige=0.10,
        )

    # 4. TITAN_COAST — iconic coastal headland or fertile river delta
    coast_cands = [t for t in habitable if t.biome == Biome.COASTAL]
    coast = _pick_best(coast_cands, lambda t: t.base_food_yield + (0.55 if t.is_delta else 0.0) + t.elevation * 0.6)
    if coast is not None:
        _add_natural(
            "TITAN_COAST",
            coast,
            f"A monumental sea-carved headland overlooking open maritime lanes ({coast.sub_biome.lower()}).",
            "+14% harbor defense, +16% maritime prestige, +8% coastal riches",
            ley=0.04,
            mineral=0.08,
            defense=0.14,
            prestige=0.16,
        )

    # 5. FROST_CROWN — highest or coldest tundra spire
    tundra_cands = [t for t in habitable if t.biome == Biome.TUNDRA]
    frost = _pick_best(tundra_cands, lambda t: (25.0 - t.temperature) * 0.08 + t.elevation * 1.5)
    if frost is not None:
        _add_natural(
            "FROST_CROWN",
            frost,
            f"An eternal glacial spire of {frost.sub_biome.lower()} ice where starlight refracts across the northern reaches.",
            "+15% astral ley resonance, +15% frost bastion defense, +12% prestige",
            ley=0.15,
            mineral=0.08,
            defense=0.15,
            prestige=0.12,
        )

    # 6. Optional 6th primordial site on larger maps (or to guarantee >= 4 on atypical maps)
    target_min = 4
    want_sixth = min(wmap.width, wmap.height) >= 80
    if len(created) < target_min or (want_sixth and len(created) < 6):
        extra = _pick_best(
            [t for t in habitable if t.biome in (Biome.VOLCANIC, Biome.FOREST, Biome.COASTAL) or t.landform == Landform.MOUNTAIN],
            lambda t: t.elevation * 1.5 + t.mineral_richness * 0.5 + (0.3 if t.is_delta else 0.0),
        )
        if extra is not None:
            extra_kind = "ANCIENT_GROVE" if extra.biome == Biome.FOREST else ("TITAN_COAST" if extra.biome == Biome.COASTAL else "NATURAL_PEAK")
            _add_natural(
                extra_kind,
                extra,
                f"A legendary primordial {extra.sub_biome.lower()} landmark shaping the continent's skyline.",
                "+15% mineral richness, +15% defensive aura, +15% prestige",
                ley=0.08,
                mineral=0.15,
                defense=0.15,
                prestige=0.15,
            )

    invalidate_landmark_cache(world)
    return created


def _set_tile_biome(world: World, tile: MapTile, new_biome: Biome) -> None:
    old_biome = tile.biome
    if old_biome == new_biome:
        return
    tile.biome = new_biome
    wmap = world.world_map
    if wmap is None:
        return
    by_biome = getattr(wmap, "_habitable_by_biome", None)
    if by_biome is not None:
        old_list = by_biome.get(old_biome)
        if old_list is not None:
            try:
                old_list.remove(tile)
            except ValueError:
                pass
        by_biome.setdefault(new_biome, []).append(tile)


def apply_extreme_terrain_mutation(
    world: World,
    scar_type: str,
    x: float,
    y: float,
    cause_summary: str,
    rng: random.Random,
    emit: EmitFn | None = None,
    *,
    settlement_name: str | None = None,
    casualties: int = 0,
    radius: float | None = None,
    actor_ids: list[int] | None = None,
    settlement_id: int | None = None,
) -> tuple[TerrainScar, MapLandmark] | None:
    """Mutate real MapTiles within radius and forge a permanent TerrainScar + MapLandmark."""
    wmap = world.world_map
    if wmap is None or not wmap.tiles:
        return None
    spec = _SCAR_SPECS.get(scar_type)
    if spec is None:
        return None

    # Cap total history-forged landmarks to keep map readable and fast
    history_count = sum(1 for lm in world.map_landmarks.values() if lm.origin == "HISTORY")
    if history_count >= MAX_HISTORY_LANDMARKS:
        return None

    cx = max(0.0, min(float(wmap.width - 1), float(x)))
    cy = max(0.0, min(float(wmap.height - 1), float(y)))

    # Spatial deduplication for same scar type
    dedupe_sq = SCAR_DEDUPE_DIST * SCAR_DEDUPE_DIST
    for existing in world.terrain_scars.values():
        if existing.scar_type == scar_type:
            dx = existing.x - cx
            dy = existing.y - cy
            if dx * dx + dy * dy <= dedupe_sq:
                return None

    eff_radius = float(radius if radius is not None else spec["default_radius"])
    r_ceil = int(math.ceil(eff_radius))
    ix0 = max(0, int(round(cx)) - r_ceil)
    ix1 = min(wmap.width - 1, int(round(cx)) + r_ceil)
    iy0 = max(0, int(round(cy)) - r_ceil)
    iy1 = min(wmap.height - 1, int(round(cy)) + r_ceil)

    mutated_tiles: list[MapTile] = []
    for ty in range(iy0, iy1 + 1):
        row_offset = ty * wmap.width
        dy = ty - cy
        for tx in range(ix0, ix1 + 1):
            dx = tx - cx
            if dx * dx + dy * dy > eff_radius * eff_radius:
                continue
            tile = wmap.tiles[row_offset + tx]
            if tile.biome == Biome.OCEAN:
                continue
            mutated_tiles.append(tile)

    if not mutated_tiles:
        return None

    mutated_biome: Biome | None = spec["mutated_biome"]
    actually_mutated_biome: str | None = None

    for tile in mutated_tiles:
        if scar_type == "DRAGONSCAR":
            if tile.biome in (Biome.FOREST, Biome.PLAINS):
                _set_tile_biome(world, tile, Biome.VOLCANIC)
                tile.sub_biome = "Scorched Wyrmscar"
                actually_mutated_biome = Biome.VOLCANIC.value
            tile.base_food_yield = max(0.20, round(tile.base_food_yield * 0.62, 3))
            tile.mineral_richness = min(4.0, round(tile.mineral_richness + 0.90, 3))
            tile.disaster_risk = min(0.65, round(tile.disaster_risk + 0.08, 3))
            tile.carrying_capacity = max(600, int(tile.carrying_capacity * 0.78))
            tile.is_danger_zone = True
        elif scar_type == "ARCANE_CRATER":
            _set_tile_biome(world, tile, Biome.CORRUPTED_WASTELAND)
            tile.sub_biome = "Vitrified Arcane Crater"
            actually_mutated_biome = Biome.CORRUPTED_WASTELAND.value
            tile.base_food_yield = max(0.18, round(tile.base_food_yield * 0.45, 3))
            tile.mineral_richness = min(4.0, round(tile.mineral_richness + 0.80, 3))
            tile.disaster_risk = min(0.70, round(tile.disaster_risk + 0.10, 3))
            tile.carrying_capacity = max(550, int(tile.carrying_capacity * 0.70))
            tile.is_danger_zone = True
        elif scar_type == "HELLFIRE_CHASM":
            _set_tile_biome(world, tile, Biome.CORRUPTED_WASTELAND)
            tile.sub_biome = "Brimstone Chasm"
            actually_mutated_biome = Biome.CORRUPTED_WASTELAND.value
            tile.base_food_yield = max(0.18, round(tile.base_food_yield * 0.50, 3))
            tile.base_defense = min(6.0, round(tile.base_defense + 0.60, 3))
            tile.mineral_richness = min(4.0, round(tile.mineral_richness + 0.60, 3))
            tile.disaster_risk = min(0.70, round(tile.disaster_risk + 0.09, 3))
            tile.carrying_capacity = max(600, int(tile.carrying_capacity * 0.74))
            tile.is_danger_zone = True
        elif scar_type == "BONEFIELD":
            tile.base_food_yield = max(0.25, round(tile.base_food_yield * 0.72, 3))
            tile.mineral_richness = min(4.0, round(tile.mineral_richness + 0.35, 3))
            tile.disaster_risk = min(0.60, round(tile.disaster_risk + 0.04, 3))
            tile.carrying_capacity = max(750, int(tile.carrying_capacity * 0.90))
        elif scar_type == "BLIGHTED_OSSUARY":
            tile.base_food_yield = max(0.22, round(tile.base_food_yield * 0.75, 3))
            tile.mineral_richness = min(4.0, round(tile.mineral_richness + 0.55, 3))
            tile.disaster_risk = min(0.65, round(tile.disaster_risk + 0.06, 3))
            tile.is_danger_zone = True
        elif scar_type == "SHATTERED_MONUMENT":
            tile.base_defense = min(6.0, round(tile.base_defense + 0.50, 3))
            tile.mineral_richness = min(4.0, round(tile.mineral_richness + 0.45, 3))
            tile.disaster_risk = min(0.55, round(tile.disaster_risk + 0.02, 3))

    if actually_mutated_biome is None and mutated_biome is not None and scar_type != "DRAGONSCAR":
        actually_mutated_biome = mutated_biome.value

    # Permanent ley_flux surge for nearby cities around an ARCANE_CRATER
    if scar_type == "ARCANE_CRATER":
        for st in world.living_settlements():
            if math.hypot(st.x - cx, st.y - cy) <= 6.0:
                st.ley_flux = min(2.5, round(st.ley_flux + 0.25, 3))

    if settlement_name:
        template = rng.choice(spec["templates"])
        raw_name = template.format(place=settlement_name)
    else:
        raw_name = rng.choice(spec["generic_names"])
    name = _unique_landmark_name(world, raw_name)

    center_tile = wmap.tile_at(cx, cy)
    sid = world.allocate_scar_id()
    lid = world.allocate_landmark_id()

    scar = TerrainScar(
        id=sid,
        scar_type=scar_type,
        name=name,
        x=round(cx, 2),
        y=round(cy, 2),
        radius=round(eff_radius, 2),
        created_year=world.year,
        cause_summary=cause_summary,
        mutated_biome=actually_mutated_biome,
        tiles_mutated=len(mutated_tiles),
        casualties=max(0, int(casualties)),
        healable=bool(spec["healable"]),
        healed_fraction=0.0,
        landmark_id=lid,
    )
    landmark = MapLandmark(
        id=lid,
        kind=scar_type,
        origin="HISTORY",
        name=name,
        x=round(cx, 2),
        y=round(cy, 2),
        created_year=world.year,
        biome=center_tile.biome.value,
        description=cause_summary,
        local_bonus_summary=str(spec["bonus_summary"]),
        ley_bonus=float(spec["ley_bonus"]),
        mineral_bonus=float(spec["mineral_bonus"]),
        defense_bonus=float(spec["defense_bonus"]),
        prestige_bonus=float(spec["prestige_bonus"]),
        scar_id=sid,
        related_settlement_name=settlement_name,
    )
    world.terrain_scars[sid] = scar
    world.map_landmarks[lid] = landmark
    world.terrain_mutations_total += 1
    invalidate_landmark_cache(world)

    if emit is not None:
        impact_m = int(spec["impact_mutated"])
        if casualties >= 2500:
            impact_m = min(9, impact_m + 1)
        biome_note = f", shifting land to {actually_mutated_biome}" if actually_mutated_biome else ""
        actors = list(actor_ids) if actor_ids else []
        emit(
            "TERRAIN_MUTATED",
            impact_m,
            f"TERRAIN MUTATED — {name}: {cause_summary} {len(mutated_tiles)} tiles were permanently scarred as a "
            f"{scar_type.replace('_', ' ').title()}{biome_note}.",
            actors,
            settlement_id,
        )
        emit(
            "LANDMARK_FORGED",
            int(spec["impact_landmark"]),
            f"PERMANENT LANDMARK: Mapmakers etched '{name}' ({int(round(landmark.x))}, {int(round(landmark.y))}) "
            f"onto the atlas of the realm ({landmark.local_bonus_summary}).",
            actors,
            settlement_id,
        )

    return scar, landmark


def update_terrain_scars_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn | None = None,
) -> int:
    """Slowly recover partial soil fertility on healable scars without ever removing landmarks.

    Accelerated by nearby completed World-Tree Bastion wonders or active Celestial Hosts.
    Returns count of scars whose soil reached full partial-recovery this tick.
    """
    if not world.terrain_scars:
        return 0
    wmap = world.world_map
    healed_now = 0

    world_trees = [
        (w.x, w.y)
        for w in world.great_wonders.values()
        if w.status == "COMPLETED" and w.archetype_id.lower() == "world_tree_bastion"
    ]
    celestials = [
        (h.x, h.y)
        for h in world.celestial_hosts.values()
        if h.active
    ]

    for scar in world.terrain_scars.values():
        if not scar.healable or scar.healed_fraction >= 1.0:
            continue
        delta = 0.025
        for wx, wy in world_trees:
            if math.hypot(scar.x - wx, scar.y - wy) <= 12.0:
                delta += 0.08
                break
        for hx, hy in celestials:
            if math.hypot(scar.x - hx, scar.y - hy) <= 12.0:
                delta += 0.07
                break

        prev = scar.healed_fraction
        scar.healed_fraction = min(1.0, round(prev + delta, 3))
        if prev < 1.0 <= scar.healed_fraction:
            healed_now += 1
            if wmap is not None and wmap.tiles:
                r_ceil = int(math.ceil(scar.radius))
                ix0 = max(0, int(round(scar.x)) - r_ceil)
                ix1 = min(wmap.width - 1, int(round(scar.x)) + r_ceil)
                iy0 = max(0, int(round(scar.y)) - r_ceil)
                iy1 = min(wmap.height - 1, int(round(scar.y)) + r_ceil)
                for ty in range(iy0, iy1 + 1):
                    row_offset = ty * wmap.width
                    dy = ty - scar.y
                    for tx in range(ix0, ix1 + 1):
                        dx = tx - scar.x
                        if dx * dx + dy * dy > scar.radius * scar.radius:
                            continue
                        tile = wmap.tiles[row_offset + tx]
                        if tile.biome == Biome.OCEAN:
                            continue
                        profile = BIOME_PROFILES[tile.biome]
                        tile.base_food_yield = min(
                            round(profile.base_food_yield * 1.15, 3),
                            round(tile.base_food_yield + 0.18, 3),
                        )
                        tile.disaster_risk = max(0.03, round(tile.disaster_risk - 0.03, 3))

    return healed_now


def get_nearby_landmark_bonuses(
    world: World,
    x: float,
    y: float,
    max_dist: float = 7.0,
) -> tuple[float, float, float]:
    """Return cached (ley_bonus, mineral_bonus, defense_bonus) from landmarks within max_dist."""
    if not world.map_landmarks:
        return (0.0, 0.0, 0.0)
    cache: dict[tuple[int, int, int], tuple[float, float, float]] = world.__dict__.setdefault(
        "_landmark_bonus_cache", {}
    )
    key = (int(round(x)), int(round(y)), int(round(max_dist * 10)))
    hit = cache.get(key)
    if hit is not None:
        return hit

    ley = 0.0
    mineral = 0.0
    defense = 0.0
    max_sq = max_dist * max_dist
    for lm in world.map_landmarks.values():
        dx = lm.x - x
        dy = lm.y - y
        if dx * dx + dy * dy <= max_sq:
            ley += lm.ley_bonus
            mineral += lm.mineral_bonus
            defense += lm.defense_bonus

    res = (round(min(0.60, ley), 3), round(min(0.80, mineral), 3), round(min(0.60, defense), 3))
    cache[key] = res
    return res


def get_nearest_landmarks(
    world: World,
    x: float,
    y: float,
    max_dist: float = 10.0,
) -> list[tuple[MapLandmark, float]]:
    """Return all permanent landmarks within max_dist sorted by distance."""
    if not world.map_landmarks:
        return []
    out: list[tuple[MapLandmark, float]] = []
    max_sq = max_dist * max_dist
    for lm in world.map_landmarks.values():
        dx = lm.x - x
        dy = lm.y - y
        d2 = dx * dx + dy * dy
        if d2 <= max_sq:
            out.append((lm, round(math.sqrt(d2), 2)))
    out.sort(key=lambda pair: (pair[1], pair[0].id))
    return out
