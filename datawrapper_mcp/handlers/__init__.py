"""Handler functions for MCP tool implementations.

Each handler lives in its own module, and the tools import them only when
called. That keeps the server's start-up fast, because the handlers load the
datawrapper library and pandas, which take over a second.
"""
