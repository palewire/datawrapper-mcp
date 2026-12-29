"""Type definitions for handler function arguments."""

from typing import Any, Literal, NotRequired, TypedDict


class CreateChartArgs(TypedDict):
    """Arguments for create_chart handler."""

    data: str | list[dict[str, Any]] | dict[str, list[Any]]
    chart_type: str
    chart_config: dict[str, Any]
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


class ExportChartPngArgs(TypedDict):
    """Arguments for export_chart_png handler."""

    chart_id: str
    width: NotRequired[int]
    height: NotRequired[int]
    plain: NotRequired[bool]
    zoom: NotRequired[int]
    transparent: NotRequired[bool]
    border_width: NotRequired[int]
    border_color: NotRequired[str]
    access_token: NotRequired[str]
    timeout: NotRequired[int]


class ExportChartFileArgs(TypedDict):
    """Arguments for export_chart_file handler."""

    chart_id: str
    format: Literal["svg", "pdf"]
    width: NotRequired[int]
    height: NotRequired[int]
    plain: NotRequired[bool]
    transparent: NotRequired[bool]
    border_width: NotRequired[int]
    border_color: NotRequired[str]
    mode: NotRequired[Literal["rgb", "cmyk"]]
    access_token: NotRequired[str]
    timeout: NotRequired[int]
