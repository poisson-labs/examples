"""A scripted model: a test double of the Agents SDK's model interface that answers from a list
of steps, with no network and no key.

`use(monkeypatch, steps)` makes every model the SDK's default provider gives out the scripted
one, and returns it. Each step is what the model says at one call: `Call(tool, arguments)` asks
for one tool call, and `Say(text)` gives the final text of the turn. `arguments` may be a
function, called with nothing at the moment the step is played, so a step can read the world
as it stands then. Every call is recorded: the model name asked for, the input, the settings and
the tools offered.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any

from agents.items import ModelResponse
from agents.models.interface import Model
from agents.models.multi_provider import MultiProvider
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText


@dataclass
class Call:
    tool: str
    arguments: dict[str, Any] | Callable[[], dict[str, Any]]


@dataclass
class Say:
    text: str


@dataclass
class Seen:
    input: Any
    settings: Any
    tools: list[str]
    handoffs: int


@dataclass
class ScriptedModel(Model):
    steps: list[Call | Say]
    seen: list[Seen] = field(default_factory=list)
    asked_for: list[str | None] = field(default_factory=list)

    async def get_response(self, system_instructions: str | None, input: Any, model_settings: Any, tools: list[Any],
                           output_schema: Any, handoffs: list[Any], tracing: Any, **rest: Any) -> ModelResponse:
        given = json.loads(json.dumps(input, default=str)) if not isinstance(input, str) else input
        self.seen.append(Seen(given, model_settings, [getattr(t, "name", "") for t in tools], len(handoffs)))
        if not self.steps:
            raise AssertionError("the script has no step left for this model call")
        step = self.steps.pop(0)
        number = len(self.seen)
        if isinstance(step, Say):
            item: Any = ResponseOutputMessage(
                id=f"msg_{number}", type="message", role="assistant", status="completed",
                content=[ResponseOutputText(type="output_text", text=step.text, annotations=[])])
        else:
            arguments = step.arguments() if callable(step.arguments) else step.arguments
            item = ResponseFunctionToolCall(type="function_call", call_id=f"call_{number}", name=step.tool,
                                            arguments=json.dumps(arguments), id=f"fc_{number}", status="completed")
        return ModelResponse(output=[item], usage=Usage(), response_id=None)

    def stream_response(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        raise AssertionError("the desk is run without streaming")

    def left(self) -> int:
        return len(self.steps)


def use(monkeypatch: Any, steps: list[Call | Say]) -> ScriptedModel:
    model = ScriptedModel(list(steps))

    def get_model(self: Any, model_name: str | None) -> Model:
        model.asked_for.append(model_name)
        return model

    monkeypatch.setattr(MultiProvider, "get_model", get_model)
    return model


def tool_outputs(seen: Seen) -> list[str]:
    """The tool results the model was shown at one call."""
    if isinstance(seen.input, str):
        return []
    return [str(item.get("output")) for item in seen.input if isinstance(item, dict) and item.get("type") == "function_call_output"]


def user_texts(seen: Seen) -> list[str]:
    """The customer's messages the model was shown at one call."""
    if isinstance(seen.input, str):
        return [seen.input]
    texts = []
    for item in seen.input:
        if isinstance(item, dict) and item.get("role") == "user":
            content = item.get("content")
            if isinstance(content, str):
                texts.append(content)
            elif isinstance(content, list):
                texts.append(" ".join(str(part.get("text", "")) for part in content if isinstance(part, dict)))
    return texts
