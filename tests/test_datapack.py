import functools
import json
import random
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

import samples
from hugebuild import BuildError, cli, datapack, nbt, readers
from hugebuild.model import VOID
from hugebuild.nbt import Tag, items


class Together(tuple):
    """Entities that can be remembered by the cache."""
    def __hash__(self):
        return id(self)


@functools.cache
def sample(size=(70, 60, 101), kinds=40, entities=()):
    rng = random.Random(2)
    palette = [samples.entry("minecraft:air")] + [samples.entry("minecraft:lever", powered="true", n=str(i)) for i in range(1, kinds)]
    cells = [rng.randrange(kinds) if rng.random() < .3 else 0 for _ in range(size[0] * size[1] * size[2])]
    cells[-1] = 1
    chest = {**samples.spot(*(s - 1 for s in size)).value, "id": samples.text("minecraft:chest")}
    return readers.litematic(samples.litematic(
        a=samples.litematic_region((0, 0, 0), size, palette, cells, tiles=[chest], entities=entities)))


def placed(files, name):
    """Follows the datapack's own commands and returns the world they would make."""
    world, tiles, seen = {}, {}, []
    todo = [f"{name}:place"]
    while todo:
        function = todo.pop()
        seen.append(function)
        lines = files[f"data/{name}/function/{function.split(':')[1]}.mcfunction"].decode().splitlines()
        loaded = next((list(map(int, line.split()[2:])) for line in files_area(files, name, function)), None)
        for line in lines:
            found = re.search(r"place template \S+:(\S+) (\S+) (\S+) (\S+)", line)
            if found:
                x, y, z = map(int, found.groups()[1:])
                root = nbt.loads(files[f"data/{name}/structure/{found[1]}.nbt"])
                piece = readers.structure(root)
                assert loaded[0] >> 4 <= x >> 4 and x + piece.size[0] >> 4 <= loaded[2] >> 4, "chunks not loaded"
                assert loaded[1] >> 4 <= z >> 4 and z + piece.size[2] >> 4 <= loaded[3] >> 4, "chunks not loaded"
                for block in root["blocks"].value.values:
                    bx, by, bz = block["pos"].value.values
                    world[x + bx, y + by, z + bz] = piece.palette[piece.number(piece.palette[
                        piece.cut(bx, by, bz, bx + 1, by + 1, bz + 1)[0]])]
                    if "nbt" in block:
                        tiles[x + bx, y + by, z + bz] = block["nbt"].value
            elif "return run" not in line:
                following = re.search(r"function (\S+:\S+)", line)
                if following and not line.startswith("#"):
                    todo.append(following[1])
    return world, tiles, seen


def files_area(files, name, function):
    if not function.endswith("/place"):
        return []
    load = files[f"data/{name}/function/{function.split(':')[1][:-5]}load.mcfunction"].decode()
    return [line for line in load.splitlines() if line.startswith("forceload add")]


class Datapack(unittest.TestCase):
    def test_every_block_arrives_where_it_should(self):
        build, at = sample(), (-37, -60, 1005)
        files = dict(datapack.files(build, "t", at, (94, 1)))
        world, tiles, seen = placed(files, "t")
        wanted = {}
        width, height, depth = build.size
        for i, cell in enumerate(build.cut(0, 0, 0, width, height, depth)):
            if cell > VOID:
                wanted[at[0] + i % width, at[1] + i // (width * depth), at[2] + i // width % depth] = build.palette[cell]
        self.assertEqual(world, wanted)
        self.assertEqual(tiles, {(32, -1, 1105): {"id": samples.text("minecraft:chest")}})
        self.assertIn("t:done", seen)

    def test_pieces_are_small_enough_and_start_on_chunks(self):
        for start in (-49, -48, -1, 0, 5, 16, 47):
            cuts = datapack._cuts(start, 200)
            self.assertEqual((cuts[0][0], cuts[-1][1]), (0, 200))
            for (low, high), following in zip(cuts, cuts[1:] + [None]):
                self.assertTrue(0 < high - low <= datapack.PIECE)
                if following:
                    self.assertEqual(high, following[0])
                    self.assertEqual((start + high) % 16, 0)

    def test_every_chunk_loaded_is_let_go(self):
        files = dict(datapack.files(sample(), "t", (3, 0, 3), (94, 1)))
        text = "\n".join(data.decode() for path, data in files.items() if path.endswith(".mcfunction"))
        self.assertEqual(sorted(re.findall("forceload add (.*)", text)), sorted(re.findall("forceload remove (.*)", text)))

    def test_air_is_only_placed_when_asked(self):
        build = sample((4, 4, 4))
        for clear, wanted in ((False, sum(build.count().values())), (True, 64)):
            files = dict(datapack.files(build, "t", (0, 0, 0), (94, 1), clear))
            root = nbt.loads(files["data/t/structure/0_0_0.nbt"])
            self.assertEqual(len(root["blocks"].value.values), wanted)

    def test_entities_move_with_the_build(self):
        frame = {"id": samples.text("minecraft:item_frame"), "Pos": items(nbt.DOUBLE, [10.5, 1.5, 0.03]),
                 "block_pos": Tag(nbt.INTS, [9, 9, 9]), "UUID": Tag(nbt.INTS, [1, 2, 3, 4])}
        player = {"id": samples.text("minecraft:player"), "Pos": items(nbt.DOUBLE, [1.0, 1.0, 1.0])}
        files = dict(datapack.files(sample((12, 8, 8), entities=Together([frame, player])), "t", (100, 10, 0), (94, 1)))
        found = [(path, entity) for path, data in files.items() if path.endswith(".nbt")
                 for entity in nbt.loads(data)["entities"].value.values]
        (path, entity), = found
        corner = int(path.split("/")[-1].split("_")[0])
        self.assertEqual(entity["pos"].value.values, [10.5 - corner, 1.5, 0.03])
        self.assertEqual(list(entity["nbt"].value["block_pos"].value), [110, 11, 0])
        self.assertNotIn("UUID", entity["nbt"].value)

    def test_strict_only_where_the_game_knows_it(self):
        for pack_format, wanted in (((48, 0), False), ((94, 1), True)):
            files = dict(datapack.files(sample((4, 4, 4)), "t", (0, 0, 0), pack_format))
            self.assertEqual(b" strict" in files["data/t/function/stack/0/place.mcfunction"], wanted)

    def test_pack_format(self):
        self.assertEqual(datapack._meta("d", (48, 0))["pack"]["pack_format"], 48)
        self.assertEqual(datapack._meta("d", (94, 1))["pack"]["min_format"], [94, 1])


class CommandLine(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.build = self.folder / "b.litematic"
        self.build.write_bytes(nbt.dumps(samples.litematic(
            a=samples.litematic_region((0, 0, 0), (1, 2, 1), [samples.entry("minecraft:stone")], [0, 0]))))

    def run_it(self, target, *more, y="0"):
        return cli.main(["datapack", str(self.build), str(self.folder / target), "--at", "0", y, "0", *more])

    def test_folder_and_zip_hold_the_same(self):
        self.assertEqual((self.run_it("pack"), self.run_it("pack.zip")), (0, 0))
        with zipfile.ZipFile(self.folder / "pack.zip") as pack:
            for name in pack.namelist():
                self.assertEqual(pack.read(name), (self.folder / "pack" / name).read_bytes())
            self.assertIn("pack", json.loads(pack.read("pack.mcmeta")))

    def test_refusals(self):
        self.assertEqual(self.run_it("a", y="319"), 1)
        self.assertEqual(self.run_it("a", y="-65"), 1)
        self.assertEqual(self.run_it("a", "--name", "Bad Name"), 1)
        self.assertFalse((self.folder / "a").exists())
        self.assertEqual((self.run_it("b"), self.run_it("b")), (0, 1))
        self.assertEqual(self.run_it("c", "--heights", "0", "400", y="350"), 0)


if __name__ == "__main__":
    unittest.main()
