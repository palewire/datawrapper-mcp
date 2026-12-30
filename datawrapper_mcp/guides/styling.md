# Styling a chart

Start simple. Add styling only when the user asks for it or it clearly helps
readability. Datawrapper scales axes well, so leave them alone unless there is a
reason, such as matching a house style or comparing charts.

Use the high-level settings only (title, intro, byline, source_name, source_url
and so on). Never send low-level fields such as `metadata` or `visualize`.

Setting names differ by chart type, and create_chart and update_chart reject a
name the type does not have. Copy an example only for the types listed in front
of it. For anything else, look the name up with get_chart_schema instead of
guessing. Settings you send to update_chart are merged into the chart's existing
ones.

## Percent formats

Formats such as "0%" or "0.0%" add a percent sign but do not multiply by 100:
0.574 is drawn as "0.6%". Send percentages as 57.4, not as 0.574.

## Example settings, by chart type

- every type: {"title": "Monthly Sales", "intro": "Sales data for Q1 2024"}
- bar, stacked_bar, grouped_bar, split_bar, bullet_bar: {"show_value_labels": true, "value_label_format": "0,0"}
- column, stacked_column, grouped_column, multiple_column: {"show_value_labels": "always", "value_labels_format": "0,0", "y_grid_format": "0,0"}
- line: {"lines": [{"column": "sales", "width": "style1", "interpolation": "monotone-x"}]}
- line, area, multiple_line, multiple_column, dual_axis: {"y_grid_format": "0,0", "tooltip_number_format": "0,0.0", "tooltip_x_format": "YYYY"}
- pie, donut: {"value_label_format": "0.0"}
- every type except waterfall, table, choropleth_map, symbol_map, locator_map: {"color_category": {"sales": "#1d81a2", "profit": "#15607a"}}

## Axis ranges

- bar, stacked_bar, grouped_bar, split_bar, bullet_bar, dot_plot, range_plot, arrow: {"custom_range": [0, 100]}
- line, area, column, stacked_column, grouped_column, multiple_column, multiple_line, dual_axis, waterfall: {"custom_range_y": [0, 100]}
