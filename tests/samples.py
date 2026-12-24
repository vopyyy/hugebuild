"""Makes small build files to test with, so the repo needs no builds made by other people."""
from hugebuild import nbt
from hugebuild.nbt import Tag, compound, items

DATA_VERSION = 4671


def text(value):
    return Tag(nbt.STRING, value)


def number(value):
    return Tag(nbt.INT, value)


def spot(x, y, z):
    return compound(x=number(x), y=number(y), z=number(z))


def entry(name, **props):
    tags = {"Name": text(name)}
    if props:
        tags["Properties"] = compound(**{k: text(v) for k, v in props.items()})
    return tags


def pack_bits(numbers, bits):
    whole = 0
    for i, value in enumerate(numbers):
        whole |= value << (i * bits)
    count = (len(numbers) * bits + 63) // 64
    words = [(whole >> (64 * i)) & (2**64 - 1) for i in range(count)]
    return [w - 2**64 if w >= 2**63 else w for w in words]


def litematic_region(position, size, palette, numbers, tiles=(), entities=()):
    bits = max(2, (len(palette) - 1).bit_length())
    return compound(Position=spot(*position), Size=spot(*size), BlockStatePalette=items(nbt.COMPOUND, palette),
                    BlockStates=Tag(nbt.LONGS, pack_bits(numbers, bits)),
                    TileEntities=items(nbt.COMPOUND, tiles), Entities=items(nbt.COMPOUND, entities))


def litematic(**regions):
    return {"MinecraftDataVersion": number(DATA_VERSION), "Regions": compound(**regions)}


def varints(numbers):
    out = bytearray()
    for value in numbers:
        while value > 127:
            out.append(value & 127 | 128)
            value >>= 7
        out.append(value)
    return bytes(out)
