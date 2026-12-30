"""The models that are compared."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Model:
    """One model and how to reach it.

    Attributes:
        key: Short name, used in commands and file names.
        label: Name shown on the site.
        harness: "claude" or "codex".
        name: The name the harness knows it by.
        maker: Who made it.
    """

    key: str
    label: str
    harness: str
    name: str
    maker: str


MODELS = [
    Model("haiku", "Claude Haiku 5.5", "claude", "haiku", "Anthropic"),
    Model("sonnet", "Claude Sonnet 5.6", "claude", "sonnet", "Anthropic"),
    Model("opus", "Claude Opus 5.6", "claude", "opus", "Anthropic"),
    Model("gpt-6-luna", "GPT-6 Luna", "codex", "gpt-6-luna", "OpenAI"),
    Model("gpt-6.1-terra", "GPT-6.1 Terra", "codex", "gpt-6.1-terra", "OpenAI"),
    Model("gpt-6.2-sol", "GPT-6.2 Sol", "codex", "gpt-6.2-sol", "OpenAI"),
]
"""In the order the site shows them."""
