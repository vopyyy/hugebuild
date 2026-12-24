import argparse
import sys

from . import BuildError, __version__, datapack
from .model import show_state
from .readers import READERS, load


def _pack_format(text):
    major, _, minor = text.partition(".")
    return int(major), int(minor or 0)


def _parser():
    parser = argparse.ArgumentParser(prog="hugebuild", description="Turn huge Minecraft builds into datapacks that need no mods.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    kinds = ", ".join(READERS)

    info = commands.add_parser("info", help="show a build's size and blocks")
    info.add_argument("build", help=f"the build ({kinds})")

    pack = commands.add_parser("datapack", help="make a datapack that places the build")
    pack.add_argument("build", help=f"the build ({kinds})")
    pack.add_argument("output", help="a new folder, or a name ending in .zip")
    pack.add_argument("--at", nargs=3, type=int, required=True, metavar=("X", "Y", "Z"),
                      help="where the build's lowest north-west corner goes")
    pack.add_argument("--name", default="build", help="name used in the commands (default: build)")
    pack.add_argument("--mc", choices=datapack.VERSIONS, default="1.21.11", help="game version (default: %(default)s)")
    pack.add_argument("--pack-format", type=_pack_format, help="for a game version not listed, such as 94.1")
    pack.add_argument("--clear", action="store_true", help="also place the build's air, to clear what is in the way")
    pack.add_argument("--heights", nargs=2, type=int, default=(-64, 319), metavar=("LOW", "HIGH"),
                      help="lowest and highest block of the dimension (default: -64 319)")
    return parser


def _info(build):
    blocks = build.count()
    print("Size: {} x {} x {}".format(*build.size))
    print(f"Blocks: {sum(blocks.values()):,} of {len(blocks):,} kinds")
    print(f"Containers, signs and similar: {len(build.block_entities):,}")
    print(f"Entities: {len(build.entities):,}")
    print(f"Data version: {build.data_version}")
    for number, count in blocks.most_common(10):
        print(f"{count:>12,}  {show_state(number)}")


def main(arguments=None):
    options = _parser().parse_args(arguments)
    try:
        build = load(options.build)
        if options.command == "info":
            _info(build)
            return 0
        version, pack_format = datapack.VERSIONS[options.mc]
        if options.pack_format is None and build.data_version > version:
            print(f"Warning: this build was saved in a newer game than {options.mc}. Newer blocks will be missing.",
                  file=sys.stderr)
        count = datapack.write(build, options.output, options.name, tuple(options.at),
                               options.pack_format or pack_format, options.clear, tuple(options.heights))
        print(f"Made {options.output} with {count} files.")
        print(f"Put it in the world's datapacks folder, run /reload, then /function {options.name}:place")
        return 0
    except BuildError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
