"""The icon that apps such as Claude can show beside our charts."""

import base64
from pathlib import Path

from mcp.types import Icon

ICON_PATH = Path(__file__).with_name("icon.png")


def server_icon() -> Icon:
    """Build the server's icon, with the picture included in it.

    Claude does not fetch icons from a web address and ignores SVG files, so
    this sends the PNG itself. It asks for 64 to 128 pixels and under 10 KB:
    https://claude.com/docs/connectors/building/mcp-apps/design-guidelines

    Keep the file small. Newer clients get it again with every tool result.

    Returns:
        The icon, ready to pass to the server.

    Examples:
        >>> server_icon().mime_type
        'image/png'
    """
    picture = base64.b64encode(ICON_PATH.read_bytes()).decode()
    return Icon(
        src=f"data:image/png;base64,{picture}",
        mime_type="image/png",
        sizes=["128x128"],
    )
