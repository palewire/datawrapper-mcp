"""Short how-to guides, kept as Markdown files and read only when asked for."""

from pathlib import Path

GUIDE_DIR = Path(__file__).parent


class Guides:
    """The how-to guides an assistant can ask for by topic.

    Keeping this advice out of the tool descriptions means models do not pay
    for it on every request, only when they read a guide.

    Examples:
        >>> "styling" in Guides().topics()
        True
        >>> Guides().read("data").startswith("# Passing data")
        True
    """

    def topics(self) -> list[str]:
        """List the topics that have a guide.

        Returns:
            The topic names, in alphabetical order.
        """
        return sorted(path.stem for path in GUIDE_DIR.glob("*.md"))

    def read(self, topic: str) -> str:
        """Read one guide.

        Args:
            topic: The topic name, such as "styling".

        Returns:
            The guide's text.

        Raises:
            ValueError: If there is no guide on that topic. The message lists
                the topics there are.
        """
        if topic not in self.topics():
            msg = f"No guide on '{topic}'. Topics: {', '.join(self.topics())}."
            raise ValueError(msg)
        return (GUIDE_DIR / f"{topic}.md").read_text()

    def index(self) -> str:
        """Describe each topic in a line, for a model choosing which to read.

        Returns:
            One line per topic, made of its name and its title.

        Examples:
            >>> "data: Passing data" in Guides().index()
            True
        """
        lines = []
        for topic in self.topics():
            title = self.read(topic).splitlines()[0].removeprefix("# ")
            lines.append(f"{topic}: {title}")
        return "\n".join(lines)
