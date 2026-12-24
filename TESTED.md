# What has been checked in the real game

Checked on 2026-12-24 with Minecraft's own test runner on a Mac. Every placed block was compared with the original build.

| Game version | Build | Result |
|---|---|---|
| 1.21.11 | `.schem`, 73 x 81 x 203, 37,950 blocks | all blocks right |
| 1.21.11 | `.litematic`, 169 x 189 x 169, 119,134 blocks | all blocks right |
| 1.21.11 | chest with items, coloured sign, armor stand, item frame, painting | all right |
| 26.3 | `.schem`, 73 x 81 x 203, 37,950 blocks | all blocks right |

A build of 3.9 million blocks (651 x 201 x 543) was converted in about 7 seconds, but not placed in the game yet.

## Not checked yet

- Minecraft 1.21.1 in the real game
- `.nbt` input in the real game (the automatic tests cover it)
- Playing on while a build is being placed, and servers with other mods or plugins
- Windows and Linux
- Builds from before Minecraft 1.21.11
