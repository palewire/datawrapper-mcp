# Notes and shading

Only add these when the user asks. A note in the wrong form is saved without an
error but left out of the chart, so look at the preview to check it.

For types not listed here, look up text_annotations with get_chart_schema.

`align` is the part of the text that sits on the spot: "br" puts the text above
and to the left, "bc" centers it above, and "ml" puts it to the right.

- line, area: {"text_annotations": [{"x": "2023", "y": 50, "text": "Peak", "align": "br"}]}
- bar, stacked_bar, dot_plot, range_plot, arrow: {"text_annotations": [{"x": 50, "row_index": 0, "text": "Peak", "align": "ml"}]}
- column, stacked_column, grouped_column: {"text_annotations": [{"x": 2, "y": 50, "text": "Peak", "align": "bc"}]}
- line, area: {"range_annotations": [{"type": "x", "x0": "2020", "x1": "2021"}]}

On bar, stacked_bar, dot_plot, range_plot and arrow, x is a value and row_index
is the row in your data, counting from 0.

On column, stacked_column and grouped_column, x is the number of the column,
counting from 1. But on column and stacked_column, when the labels are dates or
years, x is the label instead, such as "2023".
