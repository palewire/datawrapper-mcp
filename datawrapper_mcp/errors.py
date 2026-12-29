"""Errors that explain themselves to an AI agent."""

import re

from datawrapper_mcp.config import CHART_TYPES


class ConfigError(ValueError):
    """A chart configuration the library rejected, explained so an agent can fix it.

    The message lists each problem on its own line, naming the setting, then
    says the exact call to make next. Datawrapper 3.0 rejects an unknown setting
    with a "did you mean" hint, which is carried through. Only settings of the
    chart itself go in the next call: aliases such as "sort-bars" become their
    Python names, and a typo inside a nested setting such as ``lines`` is not
    passed on as a setting to look up.

    Attributes:
        problems: One line of text for each problem found.
        settings: The chart settings the problems point to, in order.

    Examples:
        >>> error = ConfigError(
        ...     ValueError(
        ...         "BarChart has no setting 'sort_bar'. Did you mean 'sort_bars'?"
        ...     ),
        ...     "bar",
        ... )
        >>> print(error)
        Invalid chart configuration:
        - BarChart has no setting 'sort_bar'. Did you mean 'sort_bars'?
        <BLANKLINE>
        Next: call get_chart_schema(chart_type='bar', settings=['sort_bars'])
    """

    def __init__(
        self, error: Exception | list[Exception], chart_type: str | None = None
    ) -> None:
        """Explain the errors raised while checking or applying chart_config.

        Args:
            error: The error raised, or a list of them. A pydantic
                ``ValidationError`` is split into one line per problem.
            chart_type: The chart type, to name in the next call. Leave out when
                it is not known, such as when updating an existing chart.
        """
        names: set[str] = set()
        aliases: dict[str, str] = {}
        if chart_type:
            chart_class = CHART_TYPES.get(chart_type).chart_class
            for field, info in chart_class.model_fields.items():
                names.add(field)
                if info.alias:
                    aliases[info.alias] = field

        self.problems: list[str] = []
        self.settings: list[str] = []
        for each in error if isinstance(error, list) else [error]:
            details = getattr(each, "errors", None)
            if not callable(details):
                self.problems.append(str(each))
                continue
            for item in details():
                path = [str(part) for part in item.get("loc", ())]
                if path:
                    path[0] = aliases.get(path[0], path[0])
                    if path[0] in names:
                        self.settings.append(path[0])
                location = ".".join(path)
                message = str(item.get("msg", "")).removeprefix("Value error, ")
                self.problems.append(f"{location}: {message}" if location else message)

        for problem in self.problems:
            self.settings.extend(
                hint
                for hint in re.findall(r"Did you mean '([^']+)'", problem)
                if hint in names
            )
        self.settings = list(dict.fromkeys(self.settings))

        lines = "\n".join(f"- {problem}" for problem in self.problems)
        super().__init__(
            f"Invalid chart configuration:\n{lines}\n\n"
            f"Next: call {self._next_call(chart_type)}"
        )

    def _next_call(self, chart_type: str | None) -> str:
        """Say which get_chart_schema call to make next.

        Args:
            chart_type: The chart type, if known.

        Returns:
            The call, naming the settings to look up when there are any.
        """
        if not chart_type:
            return "get_chart_schema with this chart's type"
        if not self.settings:
            return f"get_chart_schema(chart_type='{chart_type}')"
        names = ", ".join(repr(name) for name in self.settings)
        return f"get_chart_schema(chart_type='{chart_type}', settings=[{names}])"
