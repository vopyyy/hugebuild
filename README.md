# hugebuild

Turn a huge Minecraft build into a datapack. No mods needed, not even on the server.

Structure blocks stop at 48 blocks, and pasting a giant schematic at once can freeze a world. hugebuild cuts the build into pieces and makes a datapack that loads, places and lets go of one stack at a time, so the game keeps running.

- Reads `.litematic` (Litematica), `.schem` (WorldEdit, versions 2 and 3) and `.nbt` (structure blocks)
- Keeps chests, signs and entities
- Works in singleplayer and on servers that allow datapacks
- Plain Python, nothing else to install

## Use it

You need [Python](https://www.python.org/downloads/) 3.10 or newer. Download this repo, open a terminal in its folder and run:

```
pip install .
hugebuild info castle.litematic
hugebuild datapack castle.litematic castle.zip --at 1000 64 -500 --name castle
```

`--at` is where the build's lowest north-west corner goes. **Back up your world first**, because there is no undo yet. Then:

1. Put `castle.zip` in the world's `datapacks` folder.
2. In the game, run `/reload`, then `/function castle:place`.
3. To stop early, run `/function castle:stop`.

| Option | What it does |
|---|---|
| `--mc 26.3` | Game version: 1.21.1, 1.21.11 (default) or 26.3 |
| `--pack-format 88.0` | For a game version that is not listed |
| `--clear` | Also places the build's air, to clear hills and trees out of the way |
| `--heights 0 255` | For dimensions with other height limits |

## Good to know

- Chunks you had force-loaded yourself in the same place are let go too.
- Only use builds you made or have permission to use.
- In 1.21.1 the game may change how some stairs, walls and fences connect. Newer versions place them exactly.

## Tested

See [TESTED.md](TESTED.md) for what has been checked in the real game, and what has not.

## Help out

You don't have to be a programmer. See [CONTRIBUTING.md](CONTRIBUTING.md).

Not made or endorsed by Mojang or Microsoft. [MIT license](LICENSE).
