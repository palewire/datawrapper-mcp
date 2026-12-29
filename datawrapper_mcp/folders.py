"""Find Datawrapper folders by the path a person would say."""

from datawrapper import Folder


class Folders:
    """Every folder an account can see, searchable by path.

    A path joins folder names with slashes, as in ``"Newsroom / Elections"``.
    Team folders share names across teams, so a path can match more than one
    folder. Finding one then fails with a message that lists each candidate.

    Examples:
        >>> root = Folder(folder_id=1, name="Newsroom")
        >>> child = Folder(folder_id=2, name="Elections", parent_id=1)
        >>> Folders([root, child]).find("newsroom / elections").folder_id
        2
    """

    def __init__(self, folders: list[Folder]) -> None:
        """Keep the folders and work out each one's path.

        Args:
            folders: The folders to search, as ``Folder.list_all()`` returns them.
        """
        self.folders = folders
        self._by_id = {folder.folder_id: folder for folder in folders}

    @classmethod
    def load(cls, access_token: str | None = None) -> "Folders":
        """Fetch every folder the account can see.

        Args:
            access_token: Optional Datawrapper API token. Without one, the
                DATAWRAPPER_ACCESS_TOKEN environment variable is used.

        Returns:
            The folders, ready to search.
        """
        return cls(Folder.list_all(access_token=access_token))

    def path_of(self, folder: Folder) -> str:
        """Spell out a folder's path from the top of its tree.

        Args:
            folder: A folder from this collection.

        Returns:
            Names joined with " / ", outermost first.
        """
        names = [folder.name]
        seen = {folder.folder_id}
        parent = self._by_id.get(folder.parent_id)
        while parent is not None and parent.folder_id not in seen:
            names.insert(0, parent.name)
            seen.add(parent.folder_id)
            parent = self._by_id.get(parent.parent_id)
        return " / ".join(names)

    def find(self, path: str) -> Folder:
        """Find the one folder a path names.

        Args:
            path: A folder path such as ``"Newsroom / Elections"``, compared
                without regard to case or spacing around the slashes. A folder
                ID from list_folders, such as ``"1234"``, also works.

        Returns:
            The matching folder.

        Raises:
            ValueError: If no folder matches, or more than one does. The message
                lists the folders to choose from.
        """
        wanted = _normalize(path)
        matches = [f for f in self.folders if _normalize(self.path_of(f)) == wanted]
        if not matches and path.strip().isdigit():
            matches = [f for f in self.folders if f.folder_id == int(path.strip())]
        if len(matches) == 1:
            return matches[0]
        if matches:
            raise ValueError(
                f"More than one folder is named '{path}'. Use its ID instead:\n"
                + self._describe(matches)
            )
        raise ValueError(
            f"No folder matches '{path}'. Folders you can use:\n"
            + self._describe(self.folders)
        )

    def _describe(self, folders: list[Folder]) -> str:
        """List folders one per line, with the team and ID to tell them apart.

        Args:
            folders: The folders to list.

        Returns:
            One line per folder.
        """
        return "\n".join(
            f"- {self.path_of(f)} (ID {f.folder_id}"
            + (f", team {f.team_id}" if f.team_id else "")
            + ")"
            for f in folders
        )


def _normalize(path: str) -> str:
    """Make a path comparable: no extra spaces, no capital letters.

    Args:
        path: A folder path.

    Returns:
        The path with each name trimmed, joined by "/" and lowercased.
    """
    return "/".join(part.strip() for part in path.split("/")).lower()
