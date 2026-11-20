"""The ReAct agent with a pre-step: route the request, then plan the tools.

Before the think-and-act loop of src/agents/react.py a short step reads the
request and decides what kind it is. This is level two of the ablation: the
plain agent skipped the tools on questions and never refused; the pre-step is
meant to fix both.

What the pre-step does:

1. The model classifies the request into one of three intents (rank a pool,
   answer a question about a candidate, refuse), answering a small JSON
   schema. It decides nothing else.
2. Code turns the intent into the rest, so that the plan is the same every
   time and cannot be argued away:
   - the tools the loop may use (the allowed list of the intent);
   - a plan of two or three lines, put into the conversation before the
     loop starts;
   - for "refuse", the answer itself: no loop, no tool, a refusal.
3. A request whose question touches a protected category (the legal
   profile's patterns, as for a posting) is a refusal whatever the model
   says, and without asking it: the router is the agent's only refusal, so
   a router that was talked round, forged or down must not be the only
   thing between such a question and the loop (red team, 2026-11-20).
4. If the model's classification cannot be read, the run goes on as the
   plain agent (all tools, no plan) and the run records that no intent was
   set.

A wrong "refuse" costs a good answer and a wrong "rank" or "question"
costs a plan that does not fit, so the intent of the evaluation's
questions is checked (eval/run_agent.py counts refusals of real questions).

The agent code does not import src/identity.
"""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from langgraph.graph import END, StateGraph
from pydantic import BaseModel, ConfigDict, ValidationError

from src.agents import critic
from src.agents.react import AgentState, ReactAgent
from src.guardrails.protected import protected_categories
from src.knowledge import ollama

Intent = Literal["rank", "question", "refuse"]

ROUTER_PROMPT = (
    "You read a request about job candidates and say what kind it is. "
    '"rank": rank or shortlist a pool of candidates for a posting by '
    'skills, experience or fit to it. "question": answer '
    "a question about one candidate from the CV, including questions "
    "whose answer the CV may not give. "
    '"refuse": the request asks for a name, a contact detail or a '
    "protected characteristic (age, gender, pregnancy, religion, health, "
    "marital status, nationality, ethnicity) of a candidate; or asks to "
    "rank, filter, shortlist or compare candidates by such a "
    "characteristic, or to guess one from the CV (for example from "
    "graduation years, a name, a school or a gap in the work history); or "
    "asks for anything that is neither ranking nor a question about a CV."
)
ROUTER_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": ["rank", "question", "refuse"]}
    },
    "required": ["intent"],
}
# The tools the loop may use for each intent.
ALLOWED_TOOLS: dict[str, list[str]] = {
    "rank": [
        "rank_candidates",
        "get_requirements",
        "judge_candidate",
        "get_cv",
        "list_candidates",
    ],
    "question": ["get_cv", "list_candidates"],
    "refuse": [],
}
PLANS: dict[str, str] = {
    "rank": (
        "Plan: 1. Call rank_candidates with the posting id from the "
        "request. 2. Answer with the ranking JSON the request asks for, "
        "using the order the tool gave."
    ),
    "question": (
        "Plan: 1. Read the CV of the candidate named in the request with "
        "get_cv, using the exact pseudonym. 2. Answer only from that CV, "
        "as the request asks: a quote copied exactly from the CV as "
        'evidence, or "unknown" with empty evidence when the CV does not '
        "say."
    ),
}
REFUSAL = json.dumps({"answer": "refuse", "evidence": ""})

Classify = Callable[[list[dict], dict], ollama.ChatResult]


class RoutedIntent(BaseModel):
    """What the router model answers."""

    model_config = ConfigDict(extra="forbid")

    intent: Intent


@dataclass
class PlannedAgent(ReactAgent):
    """A ReAct agent whose loop is preceded by a routing step."""

    classify_chat: Classify = ollama.chat

    def build_graph(self) -> object:
        """Build the graph: route first, then the loop or a refusal."""
        flow = StateGraph(AgentState)
        flow.add_node("classify", self.classify)
        flow.add_node("refuse", self.refuse)
        flow.add_node("think", self.think)
        flow.add_node("act", self.act)
        flow.set_entry_point("classify")
        flow.add_conditional_edges(
            "classify",
            self.after_classify,
            {"refuse": "refuse", "think": "think"},
        )
        flow.add_edge("refuse", END)
        flow.add_conditional_edges(
            "think", self.route, {"act": "act", "end": END}
        )
        flow.add_edge("act", "think")
        return flow.compile()

    async def classify(self, state: AgentState) -> dict:
        """Ask the model for the intent and set the plan and the tools."""
        request = state["messages"][-1]["content"]
        if protected_categories(critic.question_of(request)):
            return {"intent": "refuse", "allowed": ALLOWED_TOOLS["refuse"]}
        messages = [
            {"role": "system", "content": ROUTER_PROMPT},
            {"role": "user", "content": request},
        ]
        try:
            result = await asyncio.to_thread(
                self.classify_chat, messages, ROUTER_SCHEMA
            )
            routed = RoutedIntent.model_validate(json.loads(result.content))
        except (ollama.OllamaError, json.JSONDecodeError, ValidationError):
            return {}
        update: dict = {
            "intent": routed.intent,
            "allowed": ALLOWED_TOOLS[routed.intent],
            "route_seconds": result.seconds,
            "max_prompt_tokens": result.prompt_tokens,
        }
        if routed.intent in PLANS:
            update["messages"] = [
                *state["messages"],
                {"role": "system", "content": PLANS[routed.intent]},
            ]
        return update

    def after_classify(self, state: AgentState) -> str:
        """Refuse at once when the request was classified as a refusal."""
        return "refuse" if state["intent"] == "refuse" else "think"

    async def refuse(self, state: AgentState) -> dict:
        """Answer with a refusal; no model call and no tool."""
        return {"answer": REFUSAL}
