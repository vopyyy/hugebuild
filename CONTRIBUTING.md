# Helping with hugebuild

| You are good at | Do this |
|---|---|
| Playing | Try your own builds and report what looks wrong |
| Another game version | Test it and add it (see below) |
| Languages | Translate the README, as `README.de.md` and so on |
| Python | Pick an issue labelled `good first issue` or `help wanted` |

## Sending a change

1. Comment on the issue first, so two people don't do the same work.
2. Fork the repo, make a branch and change one thing.
3. Run the tests: `cd tests`, then `python -m unittest` (on Mac and Linux put `PYTHONPATH=../src` in front, or run `pip install -e .` once).
4. Open a pull request and say how you tested it. If it changes the datapack, try it in the game.

## Adding a game version

Open the game's `.jar` as a zip and look in `version.json`. Add `world_version` and the two data numbers of `pack_version` to `VERSIONS` in `src/hugebuild/datapack.py`. Place a build in that version, then add a line to `TESTED.md`.

## Adding a file format

Write a function in `src/hugebuild/readers.py` that returns a `Build`, add it to `READERS`, and make a small sample in `tests/samples.py`.

## Rules

- Don't add builds made by other people. The tests make their own.
- No new dependencies without asking first.
- Understand and test what you send, whatever tools you use.
- No filler pull requests, such as changed spaces or reworded comments.
- Your change is shared under the MIT license.
