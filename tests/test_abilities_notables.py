import json
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from simworld import abilities
from simworld.engine import SimulationConfig, SimulationEngine
from simworld.models import Character
from simworld.notables import NOTABLE_LIMIT, build_notables
from simworld.storage import export_web_json, save_simulation


def _run(seed: int = 7, years: int = 160):
    return SimulationEngine(SimulationConfig(seed=seed, years=years, snapshot_interval=10)).run()


class RulesTests(unittest.TestCase):
    def test_modifier_and_proficiency_tables(self) -> None:
        self.assertEqual([abilities.modifier(s) for s in (3, 8, 10, 11, 15, 20)], [-4, -1, 0, 0, 2, 5])
        self.assertEqual([abilities.proficiency_bonus(lv) for lv in (1, 4, 5, 9, 13, 17, 20)], [2, 2, 3, 4, 5, 6, 6])

    def test_build_sheet_is_deterministic_and_leaves_global_rng_alone(self) -> None:
        world = SimpleNamespace(seed=99)

        def make() -> Character:
            return Character(
                id=5, name="T", house="H", age=30, parent_id=None, alive=True, traits={"courage": 0.9},
                birth_year=1, dnd_class="Wizard", level=5,
            )

        a, b = make(), make()
        random.seed(1234)
        before = random.getstate()
        abilities.build_sheet(world, a)
        self.assertEqual(random.getstate(), before)
        abilities.build_sheet(world, b)
        self.assertEqual((a.abilities, a.proficiencies, a.subclass), (b.abilities, b.proficiencies, b.subclass))
        self.assertEqual(set(a.abilities), set(abilities.ABILITIES))
        self.assertIn(a.subclass, {s.id for s in abilities.features("Wizard").subclasses})

    def test_level_asi_raises_primary_ability_up_to_twenty(self) -> None:
        c = Character(
            id=1, name="T", house="H", age=30, parent_id=None, alive=True, traits={}, birth_year=1,
            dnd_class="Fighter", level=20, abilities={a: 10 for a in abilities.ABILITIES},
        )
        eff = abilities.effective_abilities(c)
        self.assertEqual(sum(eff.values()) - 60, 10)
        self.assertTrue(all(v <= 20 for v in eff.values()))

    def test_subclass_bonuses_and_arcane_flag(self) -> None:
        c = Character(
            id=1, name="T", house="H", age=30, parent_id=None, alive=True, traits={}, birth_year=1,
            dnd_class="Fighter", level=5, subclass="Eldritch Knight",
        )
        self.assertTrue(abilities.is_arcane(c))
        self.assertGreater(abilities.class_bonus(c, "military"), 0.12)
        c.subclass = "Champion"
        self.assertFalse(abilities.is_arcane(c))


class SimulationSheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.result = _run()

    def test_every_character_has_valid_sheet(self) -> None:
        chars = self.result.world.characters.values()
        self.assertGreater(len(chars), 50)
        for c in chars:
            self.assertEqual(set(c.abilities), set(abilities.ABILITIES), c.name)
            self.assertTrue(all(3 <= v <= 20 for v in c.abilities.values()))
            feat = abilities.features(c.dnd_class)
            sub = next((s for s in feat.subclasses if s.id == c.subclass), None)
            if c.level >= abilities.SUBCLASS_LEVEL:
                self.assertIsNotNone(sub, f"{c.name} L{c.level} {c.dnd_class}")
            allowed = set(feat.skills) | set(sub.skills if sub else ())
            self.assertTrue(set(c.proficiencies) <= allowed, c.name)

    def test_same_seed_gives_same_sheets(self) -> None:
        other = _run()
        a = {c.id: (c.abilities, c.proficiencies, c.subclass, c.level) for c in self.result.world.characters.values()}
        b = {c.id: (c.abilities, c.proficiencies, c.subclass, c.level) for c in other.world.characters.values()}
        self.assertEqual(a, b)

    def test_notables_are_ranked_and_capped(self) -> None:
        notes = build_notables(self.result.world, self.result.events)
        self.assertLessEqual(len(notes), NOTABLE_LIMIT)
        self.assertGreater(len(notes), 0)
        self.assertEqual([n["renown"] for n in notes], sorted((n["renown"] for n in notes), reverse=True))
        for n in notes:
            self.assertEqual(set(n["abilities"]), set(abilities.ABILITIES))
            self.assertTrue(set(n["saves"]) <= set(abilities.ABILITIES))

    def test_exports_carry_notables_and_ruler_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            web = export_web_json(self.result, Path(tmp) / "w.json")
            data = json.loads(web.read_text(encoding="utf-8"))
            notes = data["metadata"]["notables"]
            self.assertTrue(0 < len(notes) <= NOTABLE_LIMIT)
            frames = [s for snap in data["snapshots"] for s in snap["settlements"]] if "snapshots" in data else []
            if frames:
                self.assertTrue(any(s.get("rulerId") is not None for s in frames))
            db, _ = save_simulation(self.result, Path(tmp) / "w.db", export_jsonl=False)
            conn = sqlite3.connect(db)
            try:
                rows = conn.execute("SELECT payload_json FROM notables ORDER BY renown DESC").fetchall()
            finally:
                conn.close()
            self.assertEqual(len(rows), len(notes))
            self.assertEqual(json.loads(rows[0][0])["id"], notes[0]["id"])


if __name__ == "__main__":
    unittest.main()
