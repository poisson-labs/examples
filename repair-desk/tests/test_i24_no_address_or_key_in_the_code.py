"""I-24: the model's address and key are never written in the folder: the desk uses the SDK's
default client, which reads `OPENAI_BASE_URL` and `OPENAI_API_KEY`."""

from __future__ import annotations

import ast

import support

CLIENT_NAMES = {"OpenAI", "AsyncOpenAI", "AzureOpenAI", "AsyncAzureOpenAI", "OpenAIChatCompletionsModel",
                "OpenAIResponsesModel", "OpenAIProvider", "MultiProvider", "set_default_openai_client",
                "set_default_openai_key", "set_default_openai_api", "LitellmModel", "RunConfig"}
WORDS = ("base_url", "api_key", "OPENAI_BASE_URL", "OPENAI_API_KEY", "api.openai.com", "http://", "https://")


def test_i24_no_module_makes_its_own_model_client() -> None:
    held = []
    for path in sorted(support.PACKAGE.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None
            if isinstance(node, ast.ImportFrom):
                held += [(path.name, a.name) for a in node.names if a.name in CLIENT_NAMES]
            elif name in CLIENT_NAMES:
                held.append((path.name, name))
    assert not held, held


def test_i24_no_module_names_an_address_or_a_key_variable() -> None:
    held = [(p.relative_to(support.FOLDER).as_posix(), w) for p in sorted(support.PACKAGE.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".md")
            for w in WORDS if w in p.read_text(encoding="utf-8")]
    assert not held, held


def test_i24_the_desk_names_its_model_as_text_for_the_default_provider() -> None:
    from repair_desk.agents import desk

    assert isinstance(desk.model, str)
