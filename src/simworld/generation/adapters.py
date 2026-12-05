"""Registered Year-0 BaseGenerator adapters wrapping existing worldgen subsystems (Steps 2.3 & 2.4)."""

from __future__ import annotations

import random
from typing import Any

from simworld.ancients import initialize_ancient_civilizations
from simworld.celestials import initialize_settlement_faith
from simworld.cultures import initialize_cultures
from simworld.ecology import initialize_eco_zones, sync_settlement_eco_defense
from simworld.generation.base import BaseGenerator, GenerationResult
from simworld.generation.context import GenerationContext
from simworld.generation.provenance import ProvenanceRecord
from simworld.generation.registry import GeneratorRegistry
from simworld.guilds import initialize_guilds
from simworld.knowledge import recompute_settlement_derived_stats
from simworld.magic import initialize_magic_ecosystem
from simworld.nobility import initialize_noble_houses
from simworld.pantheon import initialize_pantheon
from simworld.shadow_orders import initialize_shadow_orders
from simworld.urban import initialize_urban_state
from simworld.world_map import generate_world_map
from simworld.worldgen import build_default_global_threats, populate_initial_enclaves


class GeographyMapGenerator(BaseGenerator):
    """Generates the deterministic 60x60 continental geography (elevation, hydrology, climate, biomes, 9 resources & canon pins)."""

    name = "geography"
    domain = "geography"
    version = "3.0.0"
    dependencies = ()
    description = (
        "Generates multi-continent elevation/landforms, sea lanes, D8 hydrology, orographic climate, "
        "ecological biomes, 9 natural resources, and locked canon geography pins."
    )

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        from simworld.canon import extract_geography_pins

        width = int(params.get("width", context.parameters.get("map_width", 60)))
        height = int(params.get("height", context.parameters.get("map_height", 60)))
        map_seed = derived_seed & 0xFFFFFFFF
        canon_pins = extract_geography_pins(context.canon_registry)
        profile = str(params.get("geography_profile", context.parameters.get("geography_profile", "BALANCED")))
        world_map = generate_world_map(
            seed=map_seed, width=width, height=height, canon_pins=canon_pins, profile=profile
        )

        world = context.world
        world.world_map = world_map
        world.map_width = world_map.width
        world.map_height = world_map.height
        world.danger_corridor_x = world_map.danger_corridor_x
        if not world.global_threats:
            world.global_threats = build_default_global_threats()

        pin_refs = tuple(["continent:shattered_continent"] + [p.id for p in world_map.canon_pins])
        records: list[ProvenanceRecord] = [
            self.record_provenance(
                context,
                entity_type="world_map",
                entity_id="primary",
                derived_seed=derived_seed,
                canon_refs=pin_refs,
                parent_entities=(),
                metadata={
                    "width": width,
                    "height": height,
                    "map_seed": map_seed,
                    "rivers": len(world_map.rivers),
                    "lakes": len(world_map.lakes),
                    "watersheds": len(world_map.watersheds),
                    "deltas": len(world_map.deltas),
                    "underground_waters": len(world_map.underground_waters),
                    "continents": len(world_map.continents),
                    "sea_lanes": len(world_map.sea_lanes),
                },
            )
        ]
        for river in world_map.rivers:
            records.append(
                self.record_provenance(
                    context,
                    entity_type="river",
                    entity_id=river.id,
                    derived_seed=derived_seed,
                    canon_refs=("continent:shattered_continent",),
                    parent_entities=("world_map:primary",),
                    metadata={"name": river.name, "length": river.length, "has_delta": river.has_delta},
                )
            )
        for lake in world_map.lakes:
            records.append(
                self.record_provenance(
                    context,
                    entity_type="lake",
                    entity_id=lake.id,
                    derived_seed=derived_seed,
                    canon_refs=("continent:shattered_continent",),
                    parent_entities=("world_map:primary",),
                    metadata={"name": lake.name, "tiles": len(lake.tiles)},
                )
            )
        for delta in world_map.deltas:
            records.append(
                self.record_provenance(
                    context,
                    entity_type="river_delta",
                    entity_id=delta.id,
                    derived_seed=derived_seed,
                    canon_refs=("continent:shattered_continent",),
                    parent_entities=("world_map:primary", f"river:{delta.river_id}"),
                    metadata={"name": delta.name, "tiles": len(delta.tiles)},
                )
            )
        for aq in world_map.underground_waters:
            records.append(
                self.record_provenance(
                    context,
                    entity_type="underground_water",
                    entity_id=aq.id,
                    derived_seed=derived_seed,
                    canon_refs=("continent:shattered_continent",),
                    parent_entities=("world_map:primary",),
                    metadata={"name": aq.name, "tiles": len(aq.tiles), "springs": len(aq.spring_tiles)},
                )
            )

        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=world_map,
            provenance_records=records,
            canon_refs=pin_refs,
        )


class SettlementsBootstrapGenerator(BaseGenerator):
    """Seeds Year-0 multi-race enclaves, regions, founding characters, and city-states."""

    name = "settlements"
    domain = "settlements"
    version = "2.0.0"
    dependencies = ("geography",)
    description = "Places Year-0 human and native race enclaves using 6-factor placement fitness."

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        world = context.world
        populate_initial_enclaves(world, rng)
        records: list[ProvenanceRecord] = []

        for r in sorted(world.regions.values(), key=lambda reg: reg.id):
            records.append(
                self.record_provenance(
                    context,
                    entity_type="region",
                    entity_id=r.id,
                    derived_seed=derived_seed,
                    canon_refs=("continent:shattered_continent",),
                    parent_entities=("world_map:primary",),
                    metadata={"biome": r.biome.value, "name": r.name},
                )
            )

        for s in sorted(world.settlements.values(), key=lambda st: st.id):
            canon_refs = [f"race:{s.subrace_id}", "continent:shattered_continent"]
            if s.id == 1:
                canon_refs.append("anchor:riftfall_arrival")
            records.append(
                self.record_provenance(
                    context,
                    entity_type="settlement",
                    entity_id=s.id,
                    derived_seed=derived_seed,
                    template_id="settlement:enclave_profile",
                    canon_refs=canon_refs,
                    parent_entities=("world_map:primary", f"region:{s.region_id}"),
                    metadata={
                        "name": s.name,
                        "race": s.race,
                        "subrace_id": s.subrace_id,
                        "biome": s.biome.value,
                        "placement_total": s.placement_scores.get("total", 0.0),
                    },
                )
            )

        for c in sorted(world.characters.values(), key=lambda ch: ch.id):
            parents = [f"settlement:{c.settlement_id}"] if c.settlement_id is not None else []
            if c.parent_id is not None:
                parents.append(f"character:{c.parent_id}")
            records.append(
                self.record_provenance(
                    context,
                    entity_type="character",
                    entity_id=c.id,
                    derived_seed=derived_seed,
                    canon_refs=(f"race:{c.subrace_id}",),
                    parent_entities=parents,
                    metadata={"name": c.name, "house": c.house, "role": c.role},
                )
            )

        for f in sorted(world.factions.values(), key=lambda fac: fac.id):
            records.append(
                self.record_provenance(
                    context,
                    entity_type="faction",
                    entity_id=f.id,
                    derived_seed=derived_seed,
                    canon_refs=(f"race:{f.subrace_id}",),
                    parent_entities=(f"settlement:{f.capital_settlement_id}",),
                    metadata={"name": f.name, "ruling_house": f.ruling_house},
                )
            )

        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=list(world.settlements.values()),
            provenance_records=records,
            template_id="settlement:enclave_profile",
            canon_refs=("anchor:riftfall_arrival",),
        )


class EcoZonesGenerator(BaseGenerator):
    """Partitions the biome map into EcoZones, distributes species by habitat suitability & syncs settlement eco-defense."""

    name = "eco_zones"
    domain = "geography"
    version = "2.0.0"
    dependencies = ("geography", "settlements")
    description = (
        "Initializes spatial EcoZones with Phase 3 climate/resource profiles, species database "
        "habitat distributions, food webs, and canopy cover."
    )

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        from simworld.species import SPECIES_BY_NAME

        world = context.world
        initialize_eco_zones(world, rng)
        for s in sorted(world.settlements.values(), key=lambda st: st.id):
            sync_settlement_eco_defense(world, s)
            recompute_settlement_derived_stats(s)

        records: list[ProvenanceRecord] = []
        for ez in sorted(world.eco_zones.values(), key=lambda z: z.id):
            canon_sp_refs = tuple(
                f"species:{SPECIES_BY_NAME[sp].id}"
                for sp in sorted(ez.species_populations.keys())
                if sp in SPECIES_BY_NAME and SPECIES_BY_NAME[sp].canonical
            )
            records.append(
                self.record_provenance(
                    context,
                    entity_type="eco_zone",
                    entity_id=ez.id,
                    derived_seed=derived_seed,
                    canon_refs=("continent:shattered_continent",) + canon_sp_refs[:6],
                    parent_entities=("world_map:primary",),
                    metadata={
                        "biome": ez.biome.value,
                        "tiles": ez.tile_count,
                        "species_count": len(ez.species_populations),
                        "canopy_cover": ez.canopy_cover,
                    },
                )
            )
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=world.eco_zones,
            provenance_records=records,
        )


class ShadowOrdersGenerator(BaseGenerator):
    """Initializes covert landless Shadow Orders and Year-0 city cells."""

    name = "shadow_orders"
    domain = "political"
    version = "1.0.0"
    dependencies = ("settlements",)
    description = "Seeds covert Shadow Orders and initial city cells."

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        world = context.world
        initialize_shadow_orders(world, rng)
        records = [
            self.record_provenance(
                context,
                entity_type="shadow_order",
                entity_id=so.id,
                derived_seed=derived_seed,
                parent_entities=tuple(f"settlement:{sid}" for sid in sorted(so.cell_settlement_ids)),
                metadata={"name": so.name},
            )
            for so in sorted(world.shadow_orders.values(), key=lambda o: o.id)
        ]
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=world.shadow_orders,
            provenance_records=records,
        )


class PantheonGenerator(BaseGenerator):
    """Initializes the 10-domain canonical Pantheon and assigns Year-0 settlement faiths."""

    name = "pantheon"
    domain = "pantheon"
    version = "1.0.0"
    dependencies = ("settlements", "eco_zones")
    description = "Bootstraps the canonical 10-domain Pantheon and Year-0 settlement devotion."

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        world = context.world
        for s in sorted(world.settlements.values(), key=lambda st: st.id):
            initialize_settlement_faith(world, s)
            recompute_settlement_derived_stats(s)
        initialize_pantheon(world, rng)

        records = [
            self.record_provenance(
                context,
                entity_type="deity",
                entity_id=d.id,
                derived_seed=derived_seed,
                canon_refs=(f"deity:{d.id}",),
                parent_entities=(),
                metadata={"name": d.name, "domain": d.domain, "alignment": d.alignment},
            )
            for d in sorted(world.pantheon.values(), key=lambda dt: dt.id)
        ]
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=world.pantheon,
            provenance_records=records,
            canon_refs=tuple(f"deity:{did}" for did in sorted(world.pantheon.keys())),
        )


class MagicEcosystemGenerator(BaseGenerator):
    """Generates continental Ley Lines and Ley Nexuses and syncs settlement ley flux."""

    name = "magic"
    domain = "magic"
    version = "1.0.0"
    dependencies = ("geography", "settlements")
    description = "Generates continental Ley Lines, Ley Nexuses, and settlement arcane flux."

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        world = context.world
        initialize_magic_ecosystem(world, rng)
        records = [
            self.record_provenance(
                context,
                entity_type="ley_line",
                entity_id=ll.id,
                derived_seed=derived_seed,
                canon_refs=("magic_law:ley_conduits", "magic_law:the_weave"),
                parent_entities=("world_map:primary",),
                metadata={"name": ll.name, "power": ll.power},
            )
            for ll in world.ley_lines
        ]
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=world.ley_lines,
            provenance_records=records,
            canon_refs=("magic_law:ley_conduits", "magic_law:the_weave"),
        )


class GuildsGenerator(BaseGenerator):
    """Seeds Year-0 supra-kingdom Guilds and Institutional Orders."""

    name = "guilds"
    domain = "political"
    version = "1.0.0"
    dependencies = ("settlements", "pantheon")
    description = "Seeds supra-kingdom guilds anchored in starting settlements."

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        world = context.world
        initialize_guilds(world, rng)
        records = [
            self.record_provenance(
                context,
                entity_type="guild",
                entity_id=g.id,
                derived_seed=derived_seed,
                canon_refs=((f"deity:{g.deity_id}",) if g.deity_id else ()),
                parent_entities=(
                    (f"settlement:{g.headquarters_settlement_id}",)
                    if g.headquarters_settlement_id is not None
                    else ()
                ),
                metadata={"name": g.name, "guild_type": g.guild_type},
            )
            for g in sorted(world.guilds.values(), key=lambda x: x.id)
        ]
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=world.guilds,
            provenance_records=records,
        )


class UrbanBootstrapGenerator(BaseGenerator):
    """Initializes Year-0 urban tiers and defense bonuses for starting settlements."""

    name = "urban"
    domain = "settlements"
    version = "2.0.0"
    dependencies = ("settlements",)
    description = "Computes Year-0 Hamlet-to-City tiers, urban layout patterns, districts & urban defense."

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        world = context.world
        initialize_urban_state(world)
        records = [
            self.record_provenance(
                context,
                entity_type="urban_state",
                entity_id=s.id,
                derived_seed=derived_seed,
                parent_entities=(f"settlement:{s.id}",),
                metadata={
                    "urban_tier": s.urban_tier,
                    "layout_pattern": s.urban_layout_pattern,
                    "districts_count": len(s.urban_districts),
                },
            )
            for s in sorted(world.settlements.values(), key=lambda st: st.id)
        ]
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs={s.id: s.urban_tier for s in world.settlements.values()},
            provenance_records=records,
        )


class NobilityBootstrapGenerator(BaseGenerator):
    """Registers first-class NobleHouse dynasties (motto, heraldry, bloodline traits) & Year-0 mentorship ties."""

    name = "nobility"
    domain = "political"
    version = "2.0.0"
    dependencies = ("settlements",)
    description = "Registers Year-0 NobleHouse dynasties with mottos, heraldry, bloodline traits & family ties."

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        from simworld.characters import RelationshipType, add_or_update_relationship

        world = context.world
        initialize_noble_houses(world)
        # Seed initial royal mentorship ties between Year-0 founders and their heirs
        for s in sorted(world.settlements.values(), key=lambda st: st.id):
            if s.ruler_id is not None and s.ruler_id in world.characters:
                founder = world.characters[s.ruler_id]
                for ch_id in founder.children_ids:
                    add_or_update_relationship(
                        world,
                        founder.id,
                        ch_id,
                        RelationshipType.MENTOR,
                        f"founding tutelage in {s.name}",
                        strength=70.0,
                    )
        records = [
            self.record_provenance(
                context,
                entity_type="noble_house",
                entity_id=nh.name,
                derived_seed=derived_seed,
                parent_entities=((f"character:{nh.founder_id}",) if nh.founder_id else ()),
                metadata={
                    "race": nh.race,
                    "founded_year": nh.founded_year,
                    "motto": nh.motto,
                    "heraldry": nh.heraldry,
                    "bloodline_traits": list(nh.bloodline_traits),
                },
            )
            for nh in sorted(world.noble_houses.values(), key=lambda h: h.name)
        ]
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=world.noble_houses,
            provenance_records=records,
        )


class AncientCivilizationsGenerator(BaseGenerator):
    """Generates pre-timeline Ancient Civilizations, Primordial Ruins, and buried ancient artifacts."""

    name = "ancients"
    domain = "ancient_civilizations"
    version = "2.0.0"
    dependencies = ("geography", "settlements")
    description = "Seeds extinct pre-timeline empires, 7-pillar profiles, ancient settlements, 5-type ruins & provenance-linked relics."

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        world = context.world
        initialize_ancient_civilizations(world, rng)
        records: list[ProvenanceRecord] = []
        for civ in sorted(world.ancient_civilizations.values(), key=lambda c: c.id):
            canon_ref = f"ancient_civ:{civ.id}"
            anchor_refs = (canon_ref, civ.canon_anchor_id) if civ.canon_anchor_id else (canon_ref,)
            records.append(
                self.record_provenance(
                    context,
                    entity_type="ancient_civilization",
                    entity_id=civ.id,
                    derived_seed=derived_seed,
                    canon_refs=anchor_refs,
                    parent_entities=("world_map:primary",),
                    metadata={
                        "name": civ.name,
                        "rise_year": civ.rise_year,
                        "fall_year": civ.fall_year,
                        "ancient_settlements": len(civ.ancient_settlement_ids),
                        "ruins": len(civ.ruin_ids),
                    },
                )
            )
            for asid in civ.ancient_settlement_ids:
                aset = world.ancient_settlements.get(asid)
                if aset is not None:
                    records.append(
                        self.record_provenance(
                            context,
                            entity_type="ancient_settlement",
                            entity_id=asid,
                            derived_seed=derived_seed,
                            canon_refs=anchor_refs,
                            parent_entities=(f"ancient_civilization:{civ.id}",),
                            metadata={
                                "name": aset.name,
                                "role": aset.role,
                                "ruin_type": aset.ruin_type.value,
                            },
                        )
                    )
            for did in civ.ruin_ids:
                d = world.dungeons.get(did)
                if d is not None:
                    parents = [f"ancient_civilization:{civ.id}"]
                    if d.ancient_settlement_id is not None:
                        parents.append(f"ancient_settlement:{d.ancient_settlement_id}")
                    records.append(
                        self.record_provenance(
                            context,
                            entity_type="dungeon",
                            entity_id=did,
                            derived_seed=derived_seed,
                            canon_refs=anchor_refs,
                            parent_entities=tuple(parents),
                            metadata={"name": d.name, "primordial": d.is_primordial, "ruin_type": d.ruin_type},
                        )
                    )
            for aid in civ.artifact_ids:
                art = world.artifacts.get(aid)
                if art is not None:
                    parents = [f"ancient_civilization:{civ.id}"]
                    if art.origin_ruin_id is not None:
                        parents.append(f"dungeon:{art.origin_ruin_id}")
                    records.append(
                        self.record_provenance(
                            context,
                            entity_type="artifact",
                            entity_id=aid,
                            derived_seed=derived_seed,
                            template_id="artifact:forging_motif",
                            canon_refs=anchor_refs,
                            parent_entities=tuple(parents),
                            metadata={"name": art.name, "archetype": art.archetype},
                        )
                    )

        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=world.ancient_civilizations,
            provenance_records=records,
            canon_refs=tuple(f"ancient_civ:{cid}" for cid in sorted(world.ancient_civilizations.keys())),
        )


class CulturesBootstrapGenerator(BaseGenerator):
    """Seeds independent 11-pillar Cultures and living procedural Languages for all Year-0 settlements."""

    name = "cultures"
    domain = "cultures"
    version = "2.0.0"
    dependencies = ("geography", "settlements", "urban")
    description = (
        "Generates Year-0 11-pillar cultural identities and living procedural Languages "
        "(phonology, grammar, naming conventions, lexicon) shaped by biome, race, and settlement context."
    )

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        from simworld.languages import Language

        world = context.world
        initialize_cultures(world, rng)
        records: list[ProvenanceRecord] = []
        for s in sorted(world.settlements.values(), key=lambda st: st.id):
            if s.culture_id and s.culture_id in world.cultures:
                cul = world.cultures[s.culture_id]
                records.append(
                    self.record_provenance(
                        context,
                        entity_type="culture",
                        entity_id=cul.id,
                        derived_seed=derived_seed,
                        template_id="culture:founding_ethos",
                        canon_refs=(f"race:{s.subrace_id}", "continent:shattered_continent"),
                        parent_entities=(f"settlement:{s.id}", f"region:{s.region_id}"),
                        metadata={
                            "name": cul.name,
                            "language": cul.native_language,
                            "language_id": cul.language_id,
                            "ethos": cul.ethos,
                            "family_structure": cul.family_structure,
                            "social_hierarchy": cul.social_hierarchy,
                        },
                    )
                )
                if cul.language_id and cul.language_id in world.languages:
                    lang = world.languages[cul.language_id]
                    if isinstance(lang, Language):
                        records.append(
                            self.record_provenance(
                                context,
                                entity_type="language",
                                entity_id=lang.id,
                                derived_seed=derived_seed,
                                canon_refs=(f"race:{s.subrace_id}",),
                                parent_entities=(f"culture:{cul.id}",),
                                metadata={
                                    "name": lang.name,
                                    "family": lang.family_name,
                                    "word_order": lang.grammar.word_order.value,
                                    "morphology": lang.grammar.morphology.value,
                                    "script": lang.grammar.script_name,
                                },
                            )
                        )

        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=world.cultures,
            provenance_records=records,
            template_id="culture:founding_ethos",
        )


class CivilizationIdentityGenerator(BaseGenerator):
    """Assigns Phase 5 9-pillar settlement identity, specializations, validated polities & dynamic urban layouts."""

    name = "civilizations"
    domain = "settlements"
    version = "1.0.0"
    dependencies = ("geography", "settlements", "eco_zones", "pantheon", "magic", "urban", "cultures")
    description = (
        "Computes 6-factor placement scores, 9-pillar settlement identities, resource-matched specializations, "
        "validated 5-polity civilization forms, and culture/economy-aligned urban layouts."
    )

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        from simworld.civilizations import initialize_civilization_identities

        world = context.world
        report = initialize_civilization_identities(world)
        records: list[ProvenanceRecord] = []
        for s in sorted(world.settlements.values(), key=lambda st: st.id):
            parents = [f"settlement:{s.id}", f"region:{s.region_id}"]
            if s.culture_id:
                parents.append(f"culture:{s.culture_id}")
            records.append(
                self.record_provenance(
                    context,
                    entity_type="settlement_identity",
                    entity_id=s.id,
                    derived_seed=derived_seed,
                    canon_refs=(f"race:{s.subrace_id}", "continent:shattered_continent"),
                    parent_entities=tuple(parents),
                    metadata={
                        "name": s.name,
                        "specialization": s.specialization,
                        "economy_type": s.economy_type,
                        "government_type": s.government_type,
                        "architecture_style": s.architecture_style,
                        "layout_pattern": s.urban_layout_pattern,
                        "districts": len(s.urban_districts),
                    },
                )
            )
        for fac in sorted(world.factions.values(), key=lambda f: f.id):
            if fac.is_planar:
                continue
            records.append(
                self.record_provenance(
                    context,
                    entity_type="civilization_polity",
                    entity_id=fac.id,
                    derived_seed=derived_seed,
                    canon_refs=(f"race:{fac.subrace_id}",),
                    parent_entities=(f"faction:{fac.id}", f"settlement:{fac.capital_settlement_id}"),
                    metadata={
                        "name": fac.name,
                        "tier": fac.tier.value,
                        "government_type": fac.government_type,
                        "valid": fac.civilization_valid,
                    },
                )
            )
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=report,
            provenance_records=records,
        )


class PoliticalEconomyGenerator(BaseGenerator):
    """Generates Phase 8 6-form governments, 6-domain law codes, 6-pillar militaries, 5-factor economies & institutions."""

    name = "politics"
    domain = "political"
    version = "1.0.0"
    dependencies = ("geography", "settlements", "pantheon", "magic", "guilds", "urban", "nobility", "cultures", "civilizations")
    description = (
        "Generates validated GovernmentForms, 6-domain LawCodes, 6-pillar MilitaryDoctrines, "
        "5-factor EconomicProfiles, and live 6-category PoliticalInstitutions."
    )

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        from simworld.politics import PoliticalProfile, initialize_political_profiles

        world = context.world
        report = initialize_political_profiles(world)
        records: list[ProvenanceRecord] = []
        for fac in sorted(world.living_factions(), key=lambda f: f.id):
            prof = fac.political_profile
            if isinstance(prof, PoliticalProfile):
                records.append(
                    self.record_provenance(
                        context,
                        entity_type="political_profile",
                        entity_id=fac.id,
                        derived_seed=derived_seed,
                        canon_refs=(f"race:{fac.subrace_id}",),
                        parent_entities=(f"faction:{fac.id}", f"settlement:{fac.capital_settlement_id}"),
                        metadata={
                            "name": fac.name,
                            "government_form": prof.government_form.value,
                            "primary_sector": prof.economy.primary_sector,
                            "primary_military": prof.military.primary_pillar,
                            "institutions": len(prof.institutions),
                            "valid": prof.valid,
                        },
                    )
                )
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs=report,
            provenance_records=records,
        )


class ReligionMagicGenerator(BaseGenerator):
    """Generates Phase 9 Religious Institutions, Regional Practices, Doctrines, Arcane Institutions & Initial Research."""

    name = "religion_magic"
    domain = "religion_magic"
    version = "1.0.0"
    dependencies = ("pantheon", "magic", "guilds", "cultures", "politics")
    description = (
        "Initializes Phase 9 Religious Institutions (5 types), Regional Religious Practices, "
        "Canon-validated Doctrine Variations, Arcane Institutions (5 types), and foundational Magical Research."
    )

    def generate(
        self,
        context: GenerationContext,
        rng: random.Random,
        *,
        derived_seed: int,
        **params: Any,
    ) -> GenerationResult:
        from simworld.arcane_research import initialize_arcane_institutions
        from simworld.religion import initialize_religion_system

        world = context.world
        initialize_religion_system(world, rng)
        initialize_arcane_institutions(world, rng)

        records: list[ProvenanceRecord] = []
        for inst in sorted(world.religious_institutions.values(), key=lambda i: i.id):  # type: ignore[attr-defined]
            records.append(
                self.record_provenance(
                    context,
                    entity_type="religious_institution",
                    entity_id=inst.id,
                    derived_seed=derived_seed,
                    canon_refs=(f"deity:{inst.deity_id}",),
                    parent_entities=(f"settlement:{inst.settlement_id}",),
                    metadata={
                        "name": inst.name,
                        "type": inst.institution_type.value,
                        "deity_id": inst.deity_id,
                    },
                )
            )
        for inst in sorted(world.arcane_institutions.values(), key=lambda i: i.id):  # type: ignore[attr-defined]
            records.append(
                self.record_provenance(
                    context,
                    entity_type="arcane_institution",
                    entity_id=inst.id,
                    derived_seed=derived_seed,
                    canon_refs=("magic_law:the_weave", "magic_law:ley_conduits"),
                    parent_entities=(f"settlement:{inst.settlement_id}",),
                    metadata={
                        "name": inst.name,
                        "type": inst.institution_type.value,
                        "school": inst.school,
                    },
                )
            )
        return GenerationResult(
            generator_name=self.name,
            domain=self.domain,
            generator_version=self.version,
            derived_seed=derived_seed,
            outputs={
                "religious_institutions": len(world.religious_institutions),
                "regional_practices": len(world.regional_practices),
                "doctrine_variations": len(world.doctrine_variations),
                "arcane_institutions": len(world.arcane_institutions),
                "magical_discoveries": len(world.magical_discoveries),
            },
            provenance_records=records,
            canon_refs=("magic_law:the_weave", "magic_law:ley_conduits"),
        )


def build_default_generator_registry() -> GeneratorRegistry:
    """Create and populate the standard GeneratorRegistry with all 14 Year-0 domain adapters."""
    registry = GeneratorRegistry()
    for gen in (
        GeographyMapGenerator(),
        SettlementsBootstrapGenerator(),
        EcoZonesGenerator(),
        ShadowOrdersGenerator(),
        PantheonGenerator(),
        MagicEcosystemGenerator(),
        GuildsGenerator(),
        UrbanBootstrapGenerator(),
        NobilityBootstrapGenerator(),
        AncientCivilizationsGenerator(),
        CulturesBootstrapGenerator(),
        CivilizationIdentityGenerator(),
        PoliticalEconomyGenerator(),
        ReligionMagicGenerator(),
    ):
        registry.register(gen)
    return registry
