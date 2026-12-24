"""Writes a Build as a datapack that places it piece by piece.

Minecraft can only place a structure where the world is loaded, so the build is cut into pieces of up to
48 x 48 x 48 blocks. For each stack of pieces the datapack loads the chunks, places the pieces from the
bottom up, lets go of the chunks and moves on. The game keeps running in between.
"""
import gzip
import json
import re
import struct
import zipfile
from math import floor
from pathlib import Path

from . import BuildError, nbt
from .model import AIR, VOID

PIECE = 48
# Game version -> (data version, datapack format). Take new ones from version.json inside the game's jar.
VERSIONS = {"1.21.1": (3955, (48, 0)), "1.21.11": (4671, (94, 1)), "26.3": (5023, (121, 0))}
# How often to try again, half a second apart, when a stack's chunks are still loading.
TRIES = 120
# From this datapack format on (1.21.5), the game can place blocks without "fixing" stairs, walls and fences.
STRICT_FROM = (71, 0)

# {state: int, pos: [int, int, int]} without the closing byte, so that "nbt" can follow.
_BLOCK = struct.Struct(">B H5s i B H3s B i iii")


def _blocks(build, cells, low, wide, tall, deep, clear):
    """The piece's own palette, how many blocks it has, and those blocks as NBT.
    Written byte by byte, because a big build has millions of them."""
    numbers, palette, count, body, index = {}, [], 0, bytearray(), 0
    for y in range(tall):
        for z in range(deep):
            row = cells[index:index + wide]
            index += wide
            for x, cell in enumerate(row):
                if cell == VOID or cell == AIR and not clear:
                    continue
                if cell not in numbers:
                    numbers[cell] = len(palette)
                    palette.append(build.palette[cell])
                body += _BLOCK.pack(nbt.INT, 5, b"state", numbers[cell], nbt.LIST, 3, b"pos", nbt.INT, 3, x, y, z)
                tags = build.block_entities.get((low[0] + x, low[1] + y, low[2] + z)) if cell != AIR else None
                if tags is not None:
                    body += b"\x0a\x00\x03nbt" + nbt.payload(nbt.Tag(nbt.COMPOUND, tags))
                body.append(nbt.END)
                count += 1
    return palette, count, body


def _palette_entry(state):
    name, props = state
    entry = {"Name": nbt.Tag(nbt.STRING, name)}
    if props:
        entry["Properties"] = nbt.compound(**{k: nbt.Tag(nbt.STRING, v) for k, v in props})
    return entry


def _entity(entity, low, at):
    x, y, z, tags = entity
    kept = {name: tag for name, tag in tags.items() if name not in ("UUID", "TileX", "TileY", "TileZ")}
    if "block_pos" in tags or "TileX" in tags:
        # Paintings and item frames also remember where they hang, in world coordinates.
        kept["block_pos"] = nbt.Tag(nbt.INTS, [floor(p) + a for p, a in zip((x, y, z), at)])
    place = [p - l for p, l in zip((x, y, z), low)]
    return {"pos": nbt.items(nbt.DOUBLE, place), "blockPos": nbt.items(nbt.INT, map(floor, place)),
            "nbt": nbt.Tag(nbt.COMPOUND, kept)}


def _structure(build, low, high, clear, entities, at):
    """One piece as a structure file, or None when there is nothing in it."""
    cells = build.cut(*low, *high)
    size = [h - l for l, h in zip(low, high)]
    palette, count, body = _blocks(build, cells, low, *size, clear) if cells is not None else ([], 0, b"")
    if not count and not entities:
        return None
    head = nbt.payload(nbt.compound(
        DataVersion=nbt.Tag(nbt.INT, build.data_version),
        size=nbt.items(nbt.INT, size),
        palette=nbt.items(nbt.COMPOUND, map(_palette_entry, palette or [build.palette[AIR]])),
        entities=nbt.items(nbt.COMPOUND, (_entity(e, low, at) for e in entities))))
    # The block list goes in just before the byte that closes the file.
    raw = b"\x0a\x00\x00" + head[:-1] + b"\x09\x00\x06blocks\x0a" + struct.pack(">i", count) + body + b"\x00"
    return gzip.compress(raw, 6, mtime=0)


def _cuts(start, size):
    """Cuts one axis into pieces that begin on chunk borders, as (low, high) inside the build."""
    edge = start // 16 * 16
    marks = [max(0, m - start) for m in range(edge, start + size, PIECE)] + [size]
    return list(zip(marks, marks[1:]))


def _functions(name, stacks, at, strict):
    """The commands that place every stack in turn."""
    total = len(stacks)
    ending = " none none 1.0 0 strict" if strict else ""
    yield "place", [
        "# Places the whole build. Stop it with /function %s:stop" % name,
        "scoreboard objectives add hugebuild dummy",
        "scoreboard players set #stop hugebuild 0",
        "scoreboard players set #missed hugebuild 0",
        f"function {name}:stack/0/load"]
    yield "stop", ["scoreboard objectives add hugebuild dummy", "scoreboard players set #stop hugebuild 1"]
    yield "done", [
        f'execute if score #missed hugebuild matches 0 run tellraw @a {{"text":"{name}: finished."}}',
        f'execute if score #missed hugebuild matches 1.. run tellraw @a ["{name}: finished, but some parts could not be '
        'placed: ",{"score":{"name":"#missed","objective":"hugebuild"}}]']
    for i, ((x0, x1), (z0, z1), pieces) in enumerate(stacks):
        here = f"{name}:stack/{i}"
        # The game also wants the chunk just past the piece's far corner.
        area = f"{at[0] + x0} {at[2] + z0} {at[0] + x1} {at[2] + z1}"
        following = f"{name}:stack/{i + 1}/load" if i + 1 < total else f"{name}:done"
        place = [f"place template {name}:{piece} {at[0] + x0} {at[1] + y0} {at[2] + z0}{ending}" for piece, y0 in pieces]
        yield f"stack/{i}/load", [
            "execute if score #stop hugebuild matches 1 run return 0",
            f"forceload add {area}",
            "scoreboard players set #tries hugebuild 0",
            f"schedule function {here}/place 2t"]
        yield f"stack/{i}/place", [
            f"execute store success score #placed hugebuild run {place[0]}",
            f"execute if score #placed hugebuild matches 0 run return run function {here}/wait",
            *place[1:],
            f"function {here}/next"]
        yield f"stack/{i}/wait", [
            "scoreboard players add #tries hugebuild 1",
            f"execute if score #tries hugebuild matches ..{TRIES} run return run schedule function {here}/place 10t",
            "scoreboard players add #missed hugebuild 1",
            f"function {here}/next"]
        yield f"stack/{i}/next", [
            f"forceload remove {area}",
            f'title @a actionbar {{"text":"{name}: {i + 1} / {total}"}}',
            f"schedule function {following} 1t"]


def _meta(description, pack_format):
    major, minor = pack_format
    if major < 82:
        return {"pack": {"description": description, "pack_format": major}}
    return {"pack": {"description": description, "min_format": [major, minor], "max_format": [major, minor]}}


def files(build, name, at, pack_format, clear=False):
    """Every file of the datapack as (path, contents)."""
    size = build.size
    yield "pack.mcmeta", json.dumps(_meta(f"{name}, made with hugebuild", pack_format), indent=2).encode()
    columns = [(x, z) for x in _cuts(at[0], size[0]) for z in _cuts(at[2], size[2])]
    levels = [(y, min(y + PIECE, size[1])) for y in range(0, size[1], PIECE)]

    def home(entity):
        # Something hanging on the outside still belongs to the nearest piece.
        x, y, z = (min(max(floor(p), 0), s - 1) for p, s in zip(entity, size))
        return next(c for c in columns if c[0][0] <= x < c[0][1] and c[1][0] <= z < c[1][1]), y // PIECE

    entities = {}
    for entity in build.entities:
        if entity[3].get("id", (0, ""))[1] != "minecraft:player":
            entities.setdefault(home(entity), []).append(entity)
    stacks = []
    for column in columns:
        (x0, x1), (z0, z1) = column
        pieces = []
        for level, (y0, y1) in enumerate(levels):
            data = _structure(build, (x0, y0, z0), (x1, y1, z1), clear, entities.get((column, level), []), at)
            if data is not None:
                piece = f"{x0}_{y0}_{z0}"
                pieces.append((piece, y0))
                yield f"data/{name}/structure/{piece}.nbt", data
        if pieces:
            stacks.append((*column, pieces))
    if not stacks:
        raise BuildError("The build has no blocks.")
    for path, lines in _functions(name, stacks, at, pack_format >= STRICT_FROM):
        yield f"data/{name}/function/{path}.mcfunction", ("\n".join(lines) + "\n").encode()


def write(build, target, name, at, pack_format, clear=False, heights=(-64, 319)):
    """Writes the datapack to a folder, or to one file if the target ends in .zip. Returns how many files it has."""
    if not re.fullmatch(r"[a-z0-9_.-]+", name):
        raise BuildError("The name may only have small letters, numbers, '_', '-' and '.'.")
    top = at[1] + build.size[1] - 1
    if at[1] < heights[0] or top > heights[1]:
        raise BuildError(f"The build would reach from Y {at[1]} to {top}, but the world goes from "
                         f"{heights[0]} to {heights[1]}. Pick another Y, or set --heights for a custom dimension.")
    target = Path(target)
    if target.is_file() or target.is_dir() and any(target.iterdir()):
        raise BuildError(f"{target} already exists. Pick another name or delete it first.")
    count = 0
    if target.suffix == ".zip":
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as pack:
                for path, data in files(build, name, at, pack_format, clear):
                    pack.writestr(path, data)
                    count += 1
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    else:
        for path, data in files(build, name, at, pack_format, clear):
            file = target / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
            count += 1
    return count
