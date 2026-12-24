"""Turn huge Minecraft builds into datapacks that need no mods."""

__version__ = "0.1.0"


class BuildError(Exception):
    """Something is wrong with the file or the options. The message is shown to the user."""
