from pathlib import Path

import pytest

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


@pytest.fixture
def sample_text():
    return lambda name: (SAMPLES / name).read_text()


class FakeLLM:
    """Stands in for LLMClient: returns a canned JSON reply and records the prompt."""

    def __init__(self, reply):
        self.reply = reply
        self.prompts = []

    @property
    def enabled(self):
        return True

    def complete_json(self, system, user):
        self.prompts.append(user)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture
def fake_llm():
    return FakeLLM
