"""A build in memory, whatever file it came from."""
from array import array
from collections import Counter
from dataclasses import dataclass, field

AIR, VOID = 0, 1
_AIRS = {"minecraft:air", "minecraft:cave_air", "minecraft:void_air"}


def parse_state(text):
    """'minecraft:oak_log[axis=y]' -> ('minecraft:oak_log', (('axis', 'y'),))"""
    name, _, rest = text.partition("[")
    pairs = (pair.partition("=") for pair in rest.rstrip("]").split(",") if pair)
    return (name if ":" in name else "minecraft:" + name), tuple(sorted((k, v) for k, _, v in pairs))


def show_state(state):
    name, props = state
    return name + ("[" + ",".join(f"{k}={v}" for k, v in props) + "]" if props else "")


@dataclass
class Region:
    """A box of blocks. ``cells`` holds palette numbers, x fastest, then z, then y."""
    x: int
    y: int
    z: int
    size_x: int
    size_y: int
    size_z: int
    cells: array


@dataclass
class Build:
    data_version: int
    palette: list = field(default_factory=lambda: [("minecraft:air", ()), ("minecraft:structure_void", ())])
    regions: list = field(default_factory=list)
    block_entities: dict = field(default_factory=dict)  # (x, y, z) -> dict of tags, without a position
    entities: list = field(default_factory=list)  # (x, y, z, dict of tags)

    def __post_init__(self):
        self._numbers = {state: number for number, state in enumerate(self.palette)}

    def number(self, state):
        """The palette number of a block state, added if it is new."""
        if state[0] in _AIRS:
            return AIR
        if state not in self._numbers:
            self._numbers[state] = len(self.palette)
            self.palette.append(state)
        return self._numbers[state]

    def settle(self):
        """Moves everything so that the low corner is 0, 0, 0."""
        low = [min(getattr(r, axis) for r in self.regions) for axis in "xyz"]
        for region in self.regions:
            region.x, region.y, region.z = region.x - low[0], region.y - low[1], region.z - low[2]
        self.block_entities = {(x - low[0], y - low[1], z - low[2]): tags
                               for (x, y, z), tags in self.block_entities.items()}
        self.entities = [(x - low[0], y - low[1], z - low[2], tags) for x, y, z, tags in self.entities]
        return self

    @property
    def size(self):
        return tuple(max(getattr(r, a) + getattr(r, "size_" + a) for r in self.regions) for a in "xyz")

    def cut(self, x0, y0, z0, x1, y1, z1):
        """The box from one corner up to the other, or None if no region touches it.
        Where regions overlap, the later one wins unless it only has air there."""
        wide, deep = x1 - x0, z1 - z0
        cells = None
        for r in self.regions:
            ax, bx = max(x0, r.x), min(x1, r.x + r.size_x)
            ay, by = max(y0, r.y), min(y1, r.y + r.size_y)
            az, bz = max(z0, r.z), min(z1, r.z + r.size_z)
            if ax >= bx or ay >= by or az >= bz:
                continue
            fresh = cells is None
            if fresh:
                cells = array("I", [VOID]) * (wide * deep * (y1 - y0))
            for y in range(ay, by):
                for z in range(az, bz):
                    source = ((y - r.y) * r.size_z + z - r.z) * r.size_x + ax - r.x
                    target = ((y - y0) * deep + z - z0) * wide + ax - x0
                    row = r.cells[source:source + bx - ax]
                    if not fresh:
                        old = cells[target:target + bx - ax]
                        row = array("I", (o if n == VOID or n == AIR and o != VOID else n for n, o in zip(row, old)))
                    cells[target:target + bx - ax] = row
        return cells

    def count(self):
        """How often each block state is used, without air."""
        total = Counter()
        for region in self.regions:
            total.update(region.cells)
        return Counter({self.palette[n]: c for n, c in total.items() if n not in (AIR, VOID)})
