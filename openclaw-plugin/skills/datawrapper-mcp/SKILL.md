---
name: datawrapper-mcp
description: Create, find, update, publish and export Datawrapper charts, maps and tables. Use when someone wants a chart made or changed in their Datawrapper account.
license: MIT
metadata:
  { "openclaw": { "emoji": "📊", "requires": { "config": ["plugins.entries.datawrapper-mcp.enabled"] } } }
---

# Datawrapper

The tools come from the `datawrapper` server, so their names start with `datawrapper__`. This guide leaves that part off.

## Making a chart

1. Pick a chart type that fits the data. `list_chart_types` shows them all.
2. Call `get_chart_schema` for that type before you write any settings. Names differ from one type to the next, so don't guess.
3. Call `create_chart` with the data as a list of records. The chart starts as a private draft.
4. Look at the preview that comes back. Check the labels, the order and the numbers against the data, and fix what is wrong with `update_chart`.

`get_guide` has short how-to guides on styling, annotations, data and folders.

## Changing what already exists

- Find a chart with `search_charts`, then read it with `get_chart` before you change it. If more than one could be the right chart, ask.
- `update_chart` changes only the settings you send. New data replaces all the old data.
- To try something out on a chart that matters, use `duplicate_chart` and work on the copy.

## Ask first

- `publish_chart` makes a chart public. Use it only when the user asks to publish that chart.
- `export_chart` makes an image or PDF. Use it only when the user asks for a file.
- `delete_chart` can't be undone. Name the chart and get a yes first.

## Reporting back

- Use only the numbers you were given. Don't fill gaps or invent a source.
- An error means it was not done. Say so, and never report it as a success or as "nothing found".
- If the token is refused, say that it is wrong or lacks access. Don't ask for the token in the chat.
- Give the user the link to edit the chart.
