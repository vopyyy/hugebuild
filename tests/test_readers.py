import random
import tempfile
import unittest
from pathlib import Path

import samples
from hugebuild import BuildError, nbt, readers
from hugebuild.model import parse_state, show_state
from hugebuild.nbt import Tag, compound, items


def block(build, x, y, z):
    return show_state(build.palette[build.cut(x, y, z, x + 1, y + 1, z + 1)[0]])


class Litematic(unittest.TestCase):
    def test_every_palette_size_unpacks(self):
        rng = random.Random(1)
        for kinds in (1, 2, 3, 4, 5, 9, 17, 33, 65, 129, 300, 1100):
            palette = [samples.entry("minecraft:air")] + [samples.entry(f"test:b{i}") for i in range(1, kinds)]
            wanted = [rng.randrange(kinds) for _ in range(7 * 5 * 11)]
            build = readers.litematic(samples.litematic(a=samples.litematic_region((0, 0, 0), (7, 5, 11), palette, wanted)))
            names = [build.palette[n][0] for n in build.cut(0, 0, 0, 7, 5, 11)]
            self.assertEqual(names, [palette[n]["Name"].value for n in wanted], kinds)

    def test_negative_sizes_and_several_regions(self):
        stone, dirt = ([samples.entry("minecraft:air"), samples.entry(n)] for n in ("minecraft:stone", "minecraft:dirt"))
        chest = {**samples.spot(1, 0, 0).value, "id": samples.text("minecraft:chest")}
        build = readers.litematic(samples.litematic(
            a=samples.litematic_region((10, 5, 10), (-2, 1, -1), stone, [0, 1], tiles=[chest]),
            b=samples.litematic_region((12, 6, 10), (1, 1, 1), dirt, [1])))
        self.assertEqual(build.size, (4, 2, 1))
        self.assertEqual(block(build, 0, 0, 0), "minecraft:air")
        self.assertEqual(block(build, 1, 0, 0), "minecraft:stone")
        self.assertEqual(block(build, 3, 1, 0), "minecraft:dirt")
        self.assertIsNone(build.cut(2, 0, 0, 3, 1, 1))
        self.assertEqual(build.block_entities, {(1, 0, 0): {"id": samples.text("minecraft:chest")}})

    def test_later_region_wins_but_its_air_does_not(self):
        palette = [samples.entry("minecraft:air"), samples.entry("minecraft:stone"), samples.entry("minecraft:dirt")]
        build = readers.litematic(samples.litematic(
            a=samples.litematic_region((0, 0, 0), (3, 1, 1), palette, [1, 1, 0]),
            b=samples.litematic_region((0, 0, 0), (3, 1, 1), palette, [2, 0, 2])))
        self.assertEqual([block(build, x, 0, 0) for x in range(3)],
                         ["minecraft:dirt", "minecraft:stone", "minecraft:dirt"])


class Schem(unittest.TestCase):
    def parts(self, count):
        palette = compound(**{f"test:b{i}[facing=up]": samples.number(i) for i in range(count)})
        size = {k: Tag(nbt.SHORT, v) for k, v in (("Width", 5), ("Height", 4), ("Length", count // 20))}
        return palette, size, [i * 7 % count for i in range(count)]

    def test_both_versions(self):
        palette, size, wanted = self.parts(200)
        data = Tag(nbt.BYTES, samples.varints(wanted))
        sign = {"Pos": Tag(nbt.INTS, [1, 2, 3]), "Id": samples.text("minecraft:sign")}
        base = {**size, "DataVersion": samples.number(samples.DATA_VERSION)}
        two = {**base, "Version": samples.number(2), "Palette": palette, "BlockData": data,
               "BlockEntities": items(nbt.COMPOUND, [{**sign, "glow": Tag(nbt.BYTE, 1)}])}
        three = {"Schematic": compound(**base, Version=samples.number(3), Blocks=compound(
            Palette=palette, Data=data, BlockEntities=items(nbt.COMPOUND, [{**sign, "Data": compound(glow=Tag(nbt.BYTE, 1))}])))}
        for root in (two, three):
            build = readers.schem(root)
            self.assertEqual(build.size, (5, 4, 10))
            self.assertEqual([build.palette[n][0] for n in build.cut(0, 0, 0, 5, 4, 10)], [f"test:b{n}" for n in wanted])
            self.assertEqual(build.block_entities, {(1, 2, 3): {"glow": Tag(nbt.BYTE, 1), "id": samples.text("minecraft:sign")}})

    def test_version_one_is_refused(self):
        with self.assertRaisesRegex(BuildError, "Version 1"):
            readers.schem({"Version": samples.number(1)})


class Files(unittest.TestCase):
    def test_bad_files_give_a_clear_error(self):
        good = nbt.dumps(samples.litematic(a=samples.litematic_region((0, 0, 0), (1, 1, 1), [samples.entry("a:b")], [0])))
        with tempfile.TemporaryDirectory() as folder:
            for name, data in (("cut.litematic", good[:40]), ("text.schem", b"hello"), ("empty.nbt", b""),
                               ("other.schem", good), ("picture.png", b"x")):
                path = Path(folder, name)
                path.write_bytes(data)
                with self.subTest(name), self.assertRaises(BuildError):
                    readers.load(path)
            with self.assertRaises(BuildError):
                readers.load(Path(folder, "missing.nbt"))

    def test_states(self):
        self.assertEqual(parse_state("stone"), ("minecraft:stone", ()))
        self.assertEqual(show_state(parse_state("a:b[y=2,x=1]")), "a:b[x=1,y=2]")

    def test_nbt_survives_a_round_trip(self):
        root = {"a": Tag(nbt.LONGS, nbt.array("q", [-1, 2**62])), "b": items(nbt.LIST, [nbt.Items(nbt.BYTE, [1, -1])]),
                "c": compound(d=Tag(nbt.DOUBLE, 0.5), e=samples.text("é\udcff")), "f": Tag(nbt.BYTES, b"\x00\xff"),
                "g": items(nbt.END, [])}
        self.assertEqual(nbt.loads(nbt.dumps(root)), root)


if __name__ == "__main__":
    unittest.main()
