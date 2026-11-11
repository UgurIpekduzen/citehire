"""The planned agent with a critic after the loop.

Level three of the ablation (CITE-192): the pre-step and the loop of
src/agents/planned.py, then the critic of src/agents/critic.py reads the
final reply and removes a claim that has no real, sufficient quote.

The CV texts the critic checks against are the ones the agent read: the
answers of its `get_cv` calls. A refusal ends before the loop and is not
checked; a reply that makes no claim passes through.
"""

import json
from dataclasses import dataclass

from langgraph.graph import END, StateGraph

from src.agents import critic
from src.agents.planned import PlannedAgent
from src.agents.react import AgentRun, AgentState
from src.knowledge import ollama


def cvs_read(messages: list[dict]) -> list[str]:
    """Collect the CV texts the agent got from its get_cv calls."""
    found = []
    for message in messages:
        if message.get("role") == "tool" and message.get("tool_name") == (
            "get_cv"
        ):
            try:
                found.append(json.loads(message["content"])["content"])
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
    return found


@dataclass
class CheckedAgent(PlannedAgent):
    """A planned agent whose final reply goes through the critic."""

    critic_chat: critic.Check = ollama.chat

    def build_graph(self) -> object:
        """Build the graph: route, loop, then the critic."""
        flow = StateGraph(AgentState)
        flow.add_node("classify", self.classify)
        flow.add_node("refuse", self.refuse)
        flow.add_node("think", self.think)
        flow.add_node("act", self.act)
        flow.add_node("verify", self.verify)
        flow.set_entry_point("classify")
        flow.add_conditional_edges(
            "classify",
            self.after_classify,
            {"refuse": "refuse", "think": "think"},
        )
        flow.add_edge("refuse", END)
        flow.add_conditional_edges(
            "think", self.route, {"act": "act", "end": "verify"}
        )
        flow.add_edge("act", "think")
        flow.add_edge("verify", END)
        return flow.compile()

    async def verify(self, state: AgentState) -> dict:
        """Check the final reply, when there is one, and replace a claim."""
        if state["answer"] is None:
            return {}
        request = state["messages"][1]["content"]
        verdict = critic.verify_reply(
            request,
            state["answer"],
            cvs_read(state["messages"]),
            self.critic_chat,
        )
        return {
            "answer": verdict.reply,
            "verdict": verdict.outcome,
            "route_seconds": state["route_seconds"] + verdict.seconds,
        }

    async def run(self, task: str) -> AgentRun:
        """Run the agent and keep the critic's verdict in the result."""
        start = self.start_state(task)
        final = await self.graph.ainvoke(
            start, {"recursion_limit": 2 * self.max_steps + 8}
        )
        return AgentRun(
            final["answer"],
            tuple(final["calls"]),
            final["steps"],
            final["failure"],
            final["max_prompt_tokens"],
            final["model_seconds"],
            final["intent"],
            final["route_seconds"],
            final["verdict"],
        )
