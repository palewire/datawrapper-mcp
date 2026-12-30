"""Ask AI models for charts with this server and compare what they make.

Each model gets one week of TidyTuesday (https://github.com/rfordatascience/tidytuesday)
from each month of 2026: the week's text and the data files.

Run it with ``make benchmark ARGS="run"``. It needs Docker, so the models' code
runs sealed off from this computer. Datawrapper is faked while models work.

The published charts were made with ``run --review``, where models work in a real
Datawrapper account, see their drafts and are asked to check them. That needs a
token, so use ``make run-with-secrets ARGS="python -m benchmarks run --review"``.
Then copy ``runs/review/results`` to ``results`` and ``runs/review/images`` to
``docs/_static/benchmarks``.
"""
