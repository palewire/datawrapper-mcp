"""Handler for looking up the settings of a chart type."""

import difflib
import json
from typing import Any

from mcp.types import TextContent

from datawrapper_mcp.config import CHART_TYPES
from datawrapper_mcp.setting_hints import setting_hint
from datawrapper_mcp.types import GetChartSchemaArgs

MAX_LISTED_VALUES = 8
"""Longest set of allowed values to spell out in the short list of settings."""


class ChartSettings:
    """The settings of one chart type, in a short and a detailed form.

    Settings go by their Python names, such as ``sort_bars``, to match the
    library's documentation and our examples.

    Examples:
        >>> ChartSettings("bar").class_name
        'BarChart'
    """

    def __init__(self, chart_type: str) -> None:
        """Read the settings from the library's class for this chart type.

        Args:
            chart_type: The simplified chart type name, such as "bar".
        """
        self.type = CHART_TYPES.get(chart_type)
        chart_class: type[Any] = self.type.chart_class
        schema = chart_class.model_json_schema(by_alias=False)
        self.chart_type = chart_type
        self.class_name = chart_class.__name__
        self.properties: dict[str, Any] = schema["properties"]
        self.definitions: dict[str, Any] = schema.get("$defs", {})

    def summary(self) -> dict[str, str]:
        """Describe every setting in one line.

        Returns:
            The kind of value and the description of each setting, by name.

        Examples:
            >>> ChartSettings("bar").summary()["hide_title"]
            'boolean. Whether or not to hide the title'
        """
        return {
            name: ". ".join(
                part for part in (self._kind(spec), spec.get("description")) if part
            )
            for name, spec in self.properties.items()
        }

    def details(self, names: list[str]) -> dict[str, Any]:
        """Get the JSON schema of some settings and the nested objects they use.

        Args:
            names: The settings to include.

        Returns:
            A JSON schema with only those settings and what they refer to.

        Raises:
            ValueError: If the chart type does not have one of the settings.
                The message lists close spelling matches.

        Examples:
            >>> list(ChartSettings("line").details(["lines"])["properties"])
            ['lines']
        """
        unknown = [name for name in names if name not in self.properties]
        if unknown:
            raise ValueError(
                f"Unknown settings for chart_type '{self.chart_type}': "
                f"{', '.join(self._with_suggestion(name) for name in unknown)}. "
                f"Call get_chart_schema with only chart_type to list every setting."
            )
        schema: dict[str, Any] = {
            "type": "object",
            "properties": {name: self._trim(self.properties[name]) for name in names},
        }
        used = self._definitions_used(schema["properties"])
        if used:
            schema["$defs"] = {
                name: self._trim(spec)
                for name, spec in self.definitions.items()
                if name in used
            }
        return schema

    def _with_suggestion(self, name: str) -> str:
        """Add the most likely real setting to a name that does not exist.

        Args:
            name: The name that was not found.

        Returns:
            The name, with a suggestion if one is close enough.

        Examples:
            >>> ChartSettings("bar")._with_suggestion("sort-bars")
            "'sort-bars' (did you mean 'sort_bars'?)"
        """
        hint = setting_hint(name, self.properties)
        if hint:
            return f"'{name}' ({hint[0].lower()}{hint[1:].rstrip('.')})"
        matches = difflib.get_close_matches(name, self.properties, n=1)
        return f"'{name}' (did you mean '{matches[0]}'?)" if matches else f"'{name}'"

    def _kind(self, spec: dict[str, Any]) -> str:
        """Say in a few words what kind of value a setting takes.

        Args:
            spec: The JSON schema of the setting.

        Returns:
            The kind of value, or an empty string if anything is allowed.

        Examples:
            >>> ChartSettings("bar")._kind(
            ...     {"type": "array", "items": {"type": "string"}}
            ... )
            'list of string'
        """
        if "$ref" in spec:
            name = str(spec["$ref"]).rsplit("/", 1)[-1]
            values = self.definitions[name].get("enum", [])
            return self._kind({"enum": values}) if self._is_short(values) else name
        if "enum" in spec:
            return " | ".join(json.dumps(value) for value in spec["enum"])
        if "anyOf" in spec:
            kinds = [self._kind(option) for option in spec["anyOf"]]
            hidden = {"null"}
            if any("$ref" in option for option in spec["anyOf"]):
                # "This object, or any object" really means this object.
                hidden.add("object")
            if any(kind.startswith('"') for kind in kinds):
                # "One of these values, or any text" really means these values.
                hidden.add("string")
            return " | ".join(k for k in dict.fromkeys(kinds) if k not in hidden)
        if spec.get("type") == "array":
            items = self._kind(spec.get("items", {}))
            return f"list of {items}" if items else "list"
        return str(spec.get("type", ""))

    @staticmethod
    def _is_short(values: list[Any]) -> bool:
        """Check whether a set of allowed values is short enough to spell out.

        Args:
            values: The allowed values.

        Returns:
            True if there are some values, but not too many.

        Examples:
            >>> ChartSettings._is_short(["on", "off"])
            True
        """
        return 0 < len(values) <= MAX_LISTED_VALUES

    def _definitions_used(self, node: object) -> set[str]:
        """Find the nested objects a schema refers to, directly or indirectly.

        Args:
            node: Any part of a JSON schema.

        Returns:
            The names of the definitions needed to understand it.

        Examples:
            >>> ChartSettings("bar")._definitions_used({"type": "string"})
            set()
        """
        used: set[str] = set()
        waiting: list[object] = [node]
        while waiting:
            part = waiting.pop()
            if isinstance(part, list):
                waiting.extend(part)
            elif isinstance(part, dict):
                waiting.extend(part.values())
                reference = part.get("$ref")
                if isinstance(reference, str):
                    name = reference.rsplit("/", 1)[-1]
                    if name not in used:
                        used.add(name)
                        waiting.append(self.definitions[name])
        return used

    @classmethod
    def _trim(cls, spec: dict[str, Any]) -> dict[str, Any]:
        """Drop the titles Pydantic makes up, which only repeat each name.

        A setting that is itself called "title" is kept.

        Args:
            spec: The JSON schema of one setting or nested object.

        Returns:
            A copy without the made-up titles.

        Examples:
            >>> ChartSettings._trim({"title": "Hide Title", "type": "boolean"})
            {'type': 'boolean'}
        """
        trimmed: dict[str, Any] = {}
        for key, value in spec.items():
            if key == "title":
                continue
            if key == "properties":
                trimmed[key] = {name: cls._trim(item) for name, item in value.items()}
            elif key in ("items", "additionalProperties") and isinstance(value, dict):
                trimmed[key] = cls._trim(value)
            elif key in ("anyOf", "prefixItems"):
                trimmed[key] = [cls._trim(item) for item in value]
            else:
                trimmed[key] = value
        return trimmed


async def get_chart_schema(arguments: GetChartSchemaArgs) -> list[TextContent]:
    """Look up the settings of a chart type.

    Args:
        arguments: The simplified chart type name, such as "bar", and
            optionally the names of settings to describe in full.

    Returns:
        A one-item list holding JSON text. Without setting names, it says how
        to lay out the data, with a small sample, and has a short list of every
        setting. With them, it has their JSON schema.
    """
    chart = ChartSettings(arguments["chart_type"])
    names = arguments.get("settings")

    result: dict[str, Any] = {
        "chart_type": chart.chart_type,
        "class_name": chart.class_name,
    }
    if names:
        result["schema"] = chart.details(names)
        result["usage"] = "Use these settings in the chart_config of create_chart."
    else:
        result["data"] = chart.type.data_note
        if chart.type.data_tip:
            result["tip"] = chart.type.data_tip
        result["sample"] = chart.type.sample.as_dict()
        result["settings"] = chart.summary()
        result["usage"] = (
            "The sample shows the data and any settings that a create_chart call for "
            "this type needs. Use these settings in the chart_config of create_chart. For defaults, "
            "allowed values and the fields of nested objects, call get_chart_schema "
            'again with their names, such as settings=["title", "text_annotations"].'
        )

    # No indentation, and symbols as they are, to keep the answer short.
    text = json.dumps(result, separators=(",", ":"), ensure_ascii=False)
    return [TextContent(type="text", text=text)]
