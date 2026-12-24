"""Reads .litematic, .schem and .nbt files into a Build.

To support another format, write a function that takes the file's NBT and returns a Build,
then add its ending to READERS.
"""
import sys
from array import array
from pathlib import Path

from . import BuildError, nbt
from .model import Build, Region, parse_state

# More than this is almost certainly a damaged file, and would fill the computer's memory.
MOST_CELLS = 2_000_000_000


def _need(tags, name, kind):
    tag = tags.get(name)
    if tag is None or tag.type != kind:
        raise BuildError(f"The file has no usable '{name}'.")
    return tag.value


def _list(tags, name):
    tag = tags.get(name)
    return tag.value.values if tag is not None and tag.type == nbt.LIST else []


def _state(entry):
    props = entry["Properties"].value if "Properties" in entry else {}
    return _need(entry, "Name", nbt.STRING), tuple(sorted((k, v.value) for k, v in props.items()))


def _check_size(*size):
    if min(size) < 1:
        raise BuildError("The build is empty.")
    if size[0] * size[1] * size[2] > MOST_CELLS:
        raise BuildError(f"The build is too big: {size[0]} x {size[1]} x {size[2]}.")


def _renumber(numbers, remap):
    try:
        return array("I", map(remap.__getitem__, numbers))
    except (IndexError, KeyError) as error:
        raise BuildError("The file uses a block that is not in its own block list.") from error


def _unpack(longs, bits, count):
    """Numbers of ``bits`` bits packed tightly into 64-bit words, lowest bits first."""
    if len(longs) * 64 < count * bits:
        raise BuildError("The file has fewer blocks than its size says.")
    raw = array("q", longs)
    if sys.byteorder == "big":
        raw.byteswap()
    raw = raw.tobytes()
    mask, step, shifts = (1 << bits) - 1, bits * 8, range(0, bits * 64, bits)
    # 64 numbers always fill a whole number of words.
    for at in range(0, (count + 63) // 64):
        word = int.from_bytes(raw[at * step:(at + 1) * step], "little")
        left = count - at * 64
        for shift in shifts if left >= 64 else shifts[:left]:
            yield word >> shift & mask


def litematic(root):
    build = Build(_need(root, "MinecraftDataVersion", nbt.INT))
    for tag in _need(root, "Regions", nbt.COMPOUND).values():
        region = tag.value
        place, size = ([_need(_need(region, name, nbt.COMPOUND), axis, nbt.INT) for axis in "xyz"]
                       for name in ("Position", "Size"))
        # A negative size runs backwards from the position.
        x, y, z = (p + s + 1 if s < 0 else p for p, s in zip(place, size))
        size_x, size_y, size_z = map(abs, size)
        _check_size(size_x, size_y, size_z)
        remap = [build.number(_state(entry)) for entry in _list(region, "BlockStatePalette")]
        bits = max(2, (len(remap) - 1).bit_length())
        numbers = _unpack(_need(region, "BlockStates", nbt.LONGS), bits, size_x * size_y * size_z)
        build.regions.append(Region(x, y, z, size_x, size_y, size_z, _renumber(numbers, remap)))
        for tags in _list(region, "TileEntities"):
            tags = dict(tags)
            tx, ty, tz = (tags.pop(axis).value for axis in "xyz")
            build.block_entities[x + tx, y + ty, z + tz] = tags
        for tags in _list(region, "Entities"):
            # Entities are measured from the region's position, not from its low corner.
            build.entities.append((*(p + e for p, e in zip(place, _list(tags, "Pos"))), tags))
    if not build.regions:
        raise BuildError("The file has no regions.")
    return build.settle()


def _varints(data):
    number = shift = 0
    for byte in data:
        number |= (byte & 127) << shift
        if byte & 128:
            shift += 7
        else:
            yield number
            number = shift = 0


def schem(root):
    """Sponge schematics (WorldEdit), versions 2 and 3."""
    if "Schematic" in root:
        root = root["Schematic"].value
    version = _need(root, "Version", nbt.INT)
    if version not in (2, 3):
        raise BuildError(f"Version {version} .schem files are not supported, only 2 and 3.")
    build = Build(_need(root, "DataVersion", nbt.INT))
    size_x, size_y, size_z = (_need(root, n, nbt.SHORT) & 0xFFFF for n in ("Width", "Height", "Length"))
    _check_size(size_x, size_y, size_z)
    blocks = _need(root, "Blocks", nbt.COMPOUND) if version == 3 else root
    remap = {tag.value: build.number(parse_state(name)) for name, tag in _need(blocks, "Palette", nbt.COMPOUND).items()}
    data = _need(blocks, "Data" if version == 3 else "BlockData", nbt.BYTES)
    cells = _renumber(_varints(data) if max(data, default=0) > 127 else data, remap)
    if len(cells) != size_x * size_y * size_z:
        raise BuildError("The file has fewer blocks than its size says.")
    build.regions.append(Region(0, 0, 0, size_x, size_y, size_z, cells))
    for kind, target in (("BlockEntities", "block"), ("Entities", "entity")):
        for entry in _list(blocks if target == "block" else root, kind):
            if version == 3:
                tags = dict(entry["Data"].value) if "Data" in entry else {}
            else:
                tags = {k: v for k, v in entry.items() if k not in ("Pos", "Id")}
            tags["id"] = entry["Id"]
            if target == "block":
                for axis in "xyz":
                    tags.pop(axis, None)
                build.block_entities[tuple(_need(entry, "Pos", nbt.INTS))] = tags
            else:
                build.entities.append((*_list(entry, "Pos"), tags))
    return build.settle()


def structure(root):
    """Minecraft's own structure files, as saved by a structure block."""
    build = Build(_need(root, "DataVersion", nbt.INT))
    size_x, size_y, size_z = _list(root, "size")
    _check_size(size_x, size_y, size_z)
    palette = _list(root, "palette")
    if not palette and _list(root, "palettes"):
        palette = _list(root, "palettes")[0].values
    remap = [build.number(_state(entry)) for entry in palette]
    cells = array("I", [1]) * (size_x * size_y * size_z)
    for block in _list(root, "blocks"):
        x, y, z = _list(block, "pos")
        if not (0 <= x < size_x and 0 <= y < size_y and 0 <= z < size_z):
            raise BuildError("The file has a block outside its own size.")
        cells[(y * size_z + z) * size_x + x] = _renumber([block["state"].value], remap)[0]
        if "nbt" in block:
            build.block_entities[x, y, z] = block["nbt"].value
    build.regions.append(Region(0, 0, 0, size_x, size_y, size_z, cells))
    build.entities = [(*_list(entity, "pos"), entity["nbt"].value) for entity in _list(root, "entities")]
    return build


READERS = {".litematic": litematic, ".schem": schem, ".nbt": structure}


def load(path):
    path = Path(path)
    reader = READERS.get(path.suffix.lower())
    if reader is None:
        raise BuildError(f"Cannot read '{path.suffix or path.name}' files. Supported: {', '.join(READERS)}.")
    try:
        data = path.read_bytes()
    except OSError as error:
        raise BuildError(f"Cannot open {path}: {error.strerror}.") from error
    try:
        return reader(nbt.loads(data))
    except (KeyError, ValueError, AttributeError, TypeError) as error:
        raise BuildError(f"{path.name} is not laid out like a {path.suffix} file.") from error
