"""Type definitions for handler function arguments."""

from typing import Any, Literal, NotRequired, TypedDict


class CreateChartArgs(TypedDict):
    """Arguments for create_chart handler."""

    data: str | list[dict[str, Any]] | dict[str, list[Any]]
    chart_type: str
    chart_config: dict[str, Any]
    folder: NotRequired[str]
    access_token: NotRequired[str]


class UpdateChartArgs(TypedDict):
    """Arguments for update_chart handler."""

    chart_id: str
    data: NotRequired[str | list[dict[str, Any]] | dict[str, list[Any]]]
    chart_config: NotRequired[dict[str, Any]]
    access_token: NotRequired[str]


class PublishChartArgs(TypedDict):
    """Arguments for publish_chart handler."""

    chart_id: str
    access_token: NotRequired[str]


class GetChartArgs(TypedDict):
    """Arguments for get_chart handler."""

    chart_id: str
    include_data: NotRequired[bool]
    access_token: NotRequired[str]


class DeleteChartArgs(TypedDict):
    """Arguments for delete_chart handler."""

    chart_id: str
    access_token: NotRequired[str]


class GetChartSchemaArgs(TypedDict):
    """Arguments for get_chart_schema handler."""

    chart_type: str
    settings: NotRequired[list[str]]


class CheckDatawrapperConnectionArgs(TypedDict):
    """Arguments for check_datawrapper_connection handler."""

    access_token: NotRequired[str]


class DuplicateChartArgs(TypedDict):
    """Arguments for duplicate_chart handler."""

    chart_id: str
    title: NotRequired[str]
    folder: NotRequired[str]
    access_token: NotRequired[str]


class ExportChartArgs(TypedDict):
    """Arguments for export_chart handler."""

    chart_id: str
    format: NotRequired[Literal["png", "svg", "pdf"]]
    width: NotRequired[int]
    height: NotRequired[int]
    plain: NotRequired[bool]
    zoom: NotRequired[int]
    transparent: NotRequired[bool]
    border_width: NotRequired[int]
    border_color: NotRequired[str]
    mode: NotRequired[Literal["rgb", "cmyk"]]
    access_token: NotRequired[str]
    timeout: NotRequired[int]


class ListFoldersArgs(TypedDict):
    """Arguments for list_folders handler."""

    access_token: NotRequired[str]


class SearchChartsArgs(TypedDict):
    """Arguments for search_charts handler."""

    search: NotRequired[str]
    folder: NotRequired[str]
    team_id: NotRequired[str]
    order_by: NotRequired[Literal["modified", "created", "title"]]
    ascending: NotRequired[bool]
    limit: NotRequired[int]
    access_token: NotRequired[str]


class CreateFolderArgs(TypedDict):
    """Arguments for create_folder handler."""

    name: str
    parent: NotRequired[str]
    team_id: NotRequired[str]
    access_token: NotRequired[str]


class MoveChartArgs(TypedDict):
    """Arguments for move_chart handler."""

    chart_id: str
    folder: str
    access_token: NotRequired[str]
