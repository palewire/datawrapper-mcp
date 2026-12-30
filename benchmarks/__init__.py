"""Ask AI models for charts with this server and compare what they make.

Each model gets one week of TidyTuesday (https://github.com/rfordatascience/tidytuesday)
from each month of 2026: its instructions, the week's text and the data files.

Run it with ``make benchmark ARGS="run"``. It needs Docker, so the models' code
runs sealed off from this computer. Datawrapper is faked while models work.
"""
