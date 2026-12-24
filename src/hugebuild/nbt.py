"""Reading and writing NBT, Minecraft's data format.

Every value is a ``Tag(type, value)`` so it can be written back exactly as it was.
A compound's value is a dict of name -> Tag. A list's value is ``Items(type, values)``.
"""
import gzip
import struct
import sys
import zlib
from array import array
from typing import Any, NamedTuple

from . import BuildError

END, BYTE, SHORT, INT, LONG, FLOAT, DOUBLE = range(7)
BYTES, STRING, LIST, COMPOUND, INTS, LONGS = range(7, 13)
_NUMBERS = {BYTE: struct.Struct(">b"), SHORT: struct.Struct(">h"), INT: struct.Struct(">i"),
            LONG: struct.Struct(">q"), FLOAT: struct.Struct(">f"), DOUBLE: struct.Struct(">d")}
_ARRAYS = {INTS: "i", LONGS: "q"}


class Tag(NamedTuple):
    type: int
    value: Any


class Items(NamedTuple):
    type: int
    values: list


def compound(**tags):
    return Tag(COMPOUND, tags)


def items(type_, values):
    return Tag(LIST, Items(type_, list(values)))


def _swap(numbers):
    if sys.byteorder == "little":
        numbers.byteswap()
    return numbers


def _read(data, at, kind):
    if kind in _NUMBERS:
        number = _NUMBERS[kind]
        return number.unpack_from(data, at)[0], at + number.size
    if kind == STRING:
        end = at + 2 + int.from_bytes(data[at:at + 2], "big")
        # Names and text keep their raw form when they are not plain UTF-8.
        return bytes(data[at + 2:end]).decode("utf-8", "surrogateescape"), end
    if kind == COMPOUND:
        found = {}
        while True:
            inner = data[at]
            at += 1
            if inner == END:
                return found, at
            name, at = _read(data, at, STRING)
            value, at = _read(data, at, inner)
            found[name] = Tag(inner, value)
    if kind == LIST:
        inner, count = data[at], _NUMBERS[INT].unpack_from(data, at + 1)[0]
        at += 5
        if inner == END and count > 0:
            raise BuildError("The file is damaged: a list has items but no type.")
        values = []
        for _ in range(count):
            value, at = _read(data, at, inner)
            values.append(value)
        return Items(inner, values), at
    if kind == BYTES or kind in _ARRAYS:
        count = _NUMBERS[INT].unpack_from(data, at)[0]
        at += 4
        end = at + count * {BYTES: 1, INTS: 4, LONGS: 8}[kind]
        if count < 0 or end > len(data):
            raise BuildError("The file is damaged: a list is longer than the file.")
        if kind == BYTES:
            return bytes(data[at:end]), end
        numbers = array(_ARRAYS[kind])
        numbers.frombytes(data[at:end])
        return _swap(numbers), end
    raise BuildError(f"The file is damaged: unknown data type {kind}.")


def _write(out, kind, value):
    if kind in _NUMBERS:
        out += _NUMBERS[kind].pack(value)
    elif kind == STRING:
        raw = value.encode("utf-8", "surrogateescape")
        out += len(raw).to_bytes(2, "big") + raw
    elif kind == COMPOUND:
        for name, tag in value.items():
            out.append(tag.type)
            _write(out, STRING, name)
            _write(out, tag.type, tag.value)
        out.append(END)
    elif kind == LIST:
        out.append(value.type)
        out += _NUMBERS[INT].pack(len(value.values))
        for item in value.values:
            _write(out, value.type, item)
    elif kind == BYTES:
        out += _NUMBERS[INT].pack(len(value)) + value
    elif kind in _ARRAYS:
        numbers = array(_ARRAYS[kind], value)
        out += _NUMBERS[INT].pack(len(numbers)) + _swap(numbers).tobytes()
    else:
        raise ValueError(f"unknown NBT type {kind}")


def payload(tag):
    """One value without its type or name, for building files by hand."""
    out = bytearray()
    _write(out, tag.type, tag.value)
    return bytes(out)


def loads(data):
    """The contents of an NBT file, compressed or not, as a dict of name -> Tag."""
    try:
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        elif data[:1] == b"\x78":
            data = zlib.decompress(data)
        if data[:1] != b"\x0a":
            raise BuildError("This is not a Minecraft NBT file.")
        _, at = _read(data, 1, STRING)
        return _read(data, at, COMPOUND)[0]
    except (IndexError, struct.error, EOFError, OSError, zlib.error, RecursionError) as error:
        raise BuildError("The file is damaged or cut short.") from error


def dumps(root, name=""):
    """A dict of name -> Tag as a compressed file. The same input always gives the same bytes."""
    out = bytearray([COMPOUND])
    _write(out, STRING, name)
    _write(out, COMPOUND, root)
    return gzip.compress(bytes(out), 6, mtime=0)
