"""What the page on a person's own computer says when it asks for their token."""

import html

from datawrapper_mcp.sign_in.page import SCOPES, TOKENS_URL, SignInPage


class LocalTokenPage(SignInPage):
    """The sign-in page's look, with wording for a server on this computer.

    Attributes:
        connected: True once a working token has been given.
        saved: True if the token was also saved in the keychain.
    """

    connected: bool = False
    saved: bool = False

    def body(self) -> str:
        """Write the form, or the message shown once it has worked.

        Returns:
            The HTML.

        Examples:
            >>> "<form" in LocalTokenPage().body()
            True
            >>> "go back" in LocalTokenPage(connected=True, saved=True).body()
            True
        """
        if self.connected:
            kept = (
                "Your token is saved in this computer's keychain."
                if self.saved
                else "This computer has no keychain we can use, so you will need "
                "to paste your token again next time."
            )
            return (
                "<p><strong>You're connected.</strong> Close this page and go back "
                f"to your chat.</p><p>{kept}</p>"
            )
        scopes = "".join(
            f"<li><code>{name}</code>: {use}</li>" for name, use in SCOPES.items()
        )
        error = (
            f'<p class="error" role="alert" id="problem">{html.escape(self.error)}</p>'
            if self.error
            else ""
        )
        described = (
            ' aria-describedby="problem" aria-invalid="true"' if self.error else ""
        )
        return (
            "<p>The Datawrapper server running on this computer needs an API token "
            "to work with your charts.</p>"
            '<p class="warning">Only go on if you just asked your assistant to do '
            "something with Datawrapper.</p>"
            f'<p><a href="{TOKENS_URL}" target="_blank" rel="noreferrer">Make a '
            "token in Datawrapper</a> with these scopes ticked:</p>"
            f"<ul>{scopes}</ul>"
            "<p>Your token is sent only to Datawrapper, and saved in this computer's "
            "keychain. To cut off access, delete it in Datawrapper.</p>"
            '<form method="post">'
            f'<label for="token">Datawrapper API token</label>{error}'
            '<input type="password" id="token" name="token" required '
            f'autocomplete="off" spellcheck="false"{described}>'
            '<button type="submit">Connect</button></form>'
        )
