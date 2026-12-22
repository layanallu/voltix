"""A stand-in for the LLM that plays back scripted responses.

Each step is either a list of tool calls, plain text, or both. The runtime under
test is the real one: real MCP server subprocess, real SQLite store, real UI
validation. Only the model's choices are scripted, so these tests cost nothing.
"""

import json
from itertools import count

from voltix.assistant.llm import Completion

_ids = count(1)


def tool(name, **arguments):
    return {"id": f"call_{next(_ids)}", "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)}}


class ScriptedModel:
    label = "scripted"

    def __init__(self, *steps):
        self.steps = list(steps)
        self.requests = []  # (messages, tool names, tool_choice) per call

    def queue(self, *steps):
        self.steps.extend(steps)

    async def complete(self, messages, tools, tool_choice="auto"):
        self.requests.append((json.loads(json.dumps(messages)), [t["function"]["name"] for t in tools], tool_choice))
        step = self.steps.pop(0) if self.steps else ""
        if callable(step):
            step = step(messages)
        if isinstance(step, str):
            message = {"role": "assistant", "content": step}
        elif isinstance(step, dict):
            message = {"role": "assistant", **step}
        else:
            message = {"role": "assistant", "content": "", "tool_calls": step}
        return Completion(message=message, finish_reason="tool_calls" if message.get("tool_calls") else "stop",
                          usage={"prompt_tokens": len(json.dumps(messages)) // 4, "completion_tokens": 40})

    def last_tool_results(self):
        messages = self.requests[-1][0]
        return [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
