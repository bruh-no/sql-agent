import anthropic
from dotenv import load_dotenv

load_dotenv()
_client = anthropic.Anthropic()

MODEL = "claude-haiku-5-5"


def call_llm(system, messages, tools=None, max_tokens=1024, model=MODEL):
    """Send one request to the model and return its full response.

    system: standing instructions for the model
    messages: the conversation so far, as a list of {"role": ..., "content": ...} dicts
    tools: optional list of tool definitions (used from Phase 3 on)
    """
    kwargs = {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages}
    if tools:
        kwargs["tools"] = tools
    return _client.messages.create(**kwargs)


def get_text(response):
    """Pull the plain-text part out of a response."""
    return "".join(block.text for block in response.content if block.type == "text")