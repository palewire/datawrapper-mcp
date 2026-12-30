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

For a locator_map, each row is one pin: give "longitude" and "latitude" columns
(in degrees) and an optional "title" column.

To change a chart's data, get its rows with get_chart, edit them, and send all
the rows to update_chart. The new rows replace the old ones.
