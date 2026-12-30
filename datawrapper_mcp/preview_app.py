"""The chart preview shown inside apps that support MCP Apps, such as Claude."""

from typing import Any, Literal

from mcp.types import ImageContent
from prefab_ui.actions import SetState, ShowToast
from prefab_ui.actions.mcp import CallTool, DownloadFile
from prefab_ui.app import PrefabApp
from prefab_ui.components import Button, Column, Image, Link, Row, Text
from prefab_ui.components.control_flow import If

# Maximum base64 PNG size (bytes) to include inline in PrefabUI view.
# structuredContent has a 25,000 token limit; 200KB base64 ≈ 67K tokens.
MAX_PREVIEW_BYTES = 200_000

# What the preview library says when the app showing it can't save files.
NO_DOWNLOADS_ERROR = "The host does not support file downloads"


def _check_for_downloads() -> DownloadFile:
    """Find out whether the app showing the preview can save files.

    The preview library doesn't share this directly. It does check for it
    before anything else, so this asks for a download with a file name the
    library always refuses. Nothing is sent to the app and nobody sees it; the
    reason for the refusal says whether downloads work.

    Returns:
        An action to run when the preview opens. It sets ``can_download``.

    Example:
        >>> _check_for_downloads().filename
        '/'
    """
    return DownloadFile(
        filename="/",
        data="",
        on_error=SetState(
            "can_download", f"{{{{ $error != '{NO_DOWNLOADS_ERROR}' }}}}"
        ),
    )


def _download_button(chart_id: str, file_format: Literal["png", "svg", "pdf"]) -> None:
    """Add a button that exports the chart and offers it as a file.

    Args:
        chart_id: ID of the chart to export.
        file_format: File type to export.

    Example:
        >>> with Row() as row:
        ...     _download_button("abc123", "pdf")
        >>> row.children[0].type
        'Button'
    """
    name = file_format.upper()
    done = SetState("downloading", "")
    Button(
        f"{{{{ downloading == '{file_format}' ? 'Preparing {name}…' : 'Download {name}' }}}}",
        variant="outline",
        size="sm",
        # One at a time: Claude refuses a second download while asking about the first.
        disabled="{{ downloading != '' }}",
        on_click=[
            SetState("downloading", file_format),
            CallTool(
                "download_chart",
                arguments={"chart_id": chart_id, "format": file_format},
                on_success=DownloadFile(
                    filename="{{ $result.filename }}",
                    mime_type="{{ $result.mime_type }}",
                    data="{{ $result.data }}",
                    on_success=done,
                    # Also runs when the person cancels, or takes over a minute
                    # to answer, so it can't say that nothing was saved.
                    on_error=[
                        done,
                        ShowToast("If the file wasn't saved, you can try again."),
                    ],
                ),
                on_error=[
                    done,
                    ShowToast(
                        f"The {name} couldn't be made. You can try again.",
                        variant="error",
                    ),
                ],
            ),
        ],
    )


def _publish_button(chart_id: str) -> None:
    """Add a Publish button that turns into the live link once it has worked.

    Clicking it is the person's own request to publish. After it succeeds the
    button is replaced by the link, so the chart can't be published twice by
    accident. If publishing fails, a message appears and the button stays.

    Args:
        chart_id: ID of the chart to publish.

    Example:
        >>> with Row() as row:
        ...     _publish_button("abc123")
        >>> len(row.children)
        2
    """
    done = SetState("publishing", False)
    with If("published_url == ''"):
        Button(
            "{{ publishing ? 'Publishing…' : 'Publish' }}",
            size="sm",
            disabled="{{ publishing }}",
            on_click=[
                SetState("publishing", True),
                CallTool(
                    "publish_for_preview",
                    arguments={"chart_id": chart_id},
                    on_success=[
                        done,
                        SetState("published_url", "{{ $result.public_url }}"),
                    ],
                    on_error=[
                        done,
                        ShowToast(
                            "The chart couldn't be published. You can try again.",
                            variant="error",
                        ),
                    ],
                ),
            ],
        )
    with If("published_url != ''"), Row(gap=2):
        Text("Published:")
        Link("{{ published_url }}", href="{{ published_url }}", target="_blank")


def chart_preview_app(
    *,
    chart_id: str,
    title: str,
    image: ImageContent | None,
    no_image_text: str,
    state: dict[str, Any],
    downloads: bool,
    publish: bool = False,
) -> PrefabApp:
    """Build the preview of a chart that was just created, updated or published.

    Args:
        chart_id: ID of the chart.
        title: Describes the image to people who can't see it.
        image: The PNG preview, if there is one.
        no_image_text: Shown when there is no image, or it is too large.
        state: Values to pass along with the preview, such as the chart's links.
        downloads: Whether to offer the chart as a file. The buttons still only
            appear in apps that can save files.
        publish: Whether to offer a Publish button.

    Returns:
        The preview, ready to use as a tool's structured content.

    Example:
        >>> app = chart_preview_app(
        ...     chart_id="abc123",
        ...     title="Fruit",
        ...     image=None,
        ...     no_image_text="Chart created",
        ...     state={},
        ...     downloads=False,
        ... )
        >>> app.view.children[0].content
        'Chart created'
    """
    with Column(gap=4, css_class="p-4") as view:
        if image and len(image.data) <= MAX_PREVIEW_BYTES:
            Image(
                src=f"data:{image.mime_type};base64,{image.data}",
                alt=title,
                css_class="w-full rounded",
            )
        else:
            Text(no_image_text)
        if downloads:
            with If("can_download"), Row(gap=2):
                _download_button(chart_id, "png")
                _download_button(chart_id, "svg")
                _download_button(chart_id, "pdf")
        if publish:
            with Row(gap=2):
                _publish_button(chart_id)

    if downloads:
        view.on_mount = _check_for_downloads()
        state = state | {"can_download": False, "downloading": ""}
    if publish:
        state = state | {"publishing": False, "published_url": ""}
    return PrefabApp(view=view, state={"chart_id": chart_id} | state)
