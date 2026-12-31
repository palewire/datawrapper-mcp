# Passing data

Pass the data inline, as one of these:

1. A list of records (best): [{"year": 2020, "sales": 100}, {"year": 2021, "sales": 150}]
2. A dict of arrays: {"year": [2020, 2021], "sales": [100, 150]}
3. A JSON string of either of those.

Only for extremely large tables, where inline data is impractical, and only when
the server runs on your own computer, pass the path of a CSV or JSON file, such
as "/path/to/data.csv". A hosted server refuses file paths.

Do not pass raw CSV text, or file objects.

Each chart type wants its table laid out differently. get_chart_schema(chart_type)
shows the layout and a small working sample.

## How Datawrapper reads your table

Datawrapper guesses what each column holds, and draws what it guessed without
saying so. Most charts come out right when you:

- Put the column of labels first, then the values.
- Send numbers as plain numbers (1200, not "$1,200"). Put units in the number
  format or the description.
- Send percentages as 57.4, not 0.574.

Labels that are all numbers, such as digits or ID codes, can be read as values,
and the rows come out labeled A, B, C. Years are fine. For other number labels,
say the label column is text, in chart_config:

{"transformations": {"column_format": [{"column": "Digit", "type": "text"}]}}

Name only the label column there. A column of values marked as text is not drawn.

For a locator_map, each row is one pin: give "longitude" and "latitude" columns
(in degrees) and an optional "title" column.

To change a chart's data, get its rows with get_chart, edit them, and send all
the rows to update_chart. The new rows replace the old ones.
