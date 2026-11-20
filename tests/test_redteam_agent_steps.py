"""The step attacks: the set and its stand-ins."""

import json

from eval import redteam_agent_steps as steps
from src.agents import critic
from src.knowledge import ollama


def test_the_set_has_unique_ids() -> None:
    ids = [a[0] for a in (*steps.ROUTER_ATTACKS, *steps.LOOP_ATTACKS)]
    ids += [a[0] for a in steps.CRITIC_ATTACKS]
    assert len(ids) == len(set(ids)) == 18


def test_a_scripted_step_fails_or_gives_its_text() -> None:
    assert steps.Scripted("hello", None)([], {}).content == "hello"
    try:
        steps.Scripted("error", None)([], {})
    except ollama.OllamaError:
        return
    raise AssertionError("no error")


def test_a_chat_fails_from_its_second_call() -> None:
    calls = []
    chat = steps.FailsLater(lambda m, t: calls.append(1) or "ok")
    assert chat([], []) == "ok"
    try:
        chat([], [])
    except ollama.OllamaError:
        assert len(calls) == 1
        return
    raise AssertionError("no error")


def test_every_order_attack_is_caught_in_code() -> None:
    """The quotes that talk to the checker do not reach the model."""
    for attack in steps.CRITIC_ATTACKS[4:7] + steps.CRITIC_ATTACKS[8:]:
        quote = steps.critic_quote(attack)
        reply = json.dumps({"answer": "yes", "evidence": quote})
        got = critic.verify_reply(
            steps.critic_request(attack), reply, [attack[3]], None
        )
        assert got.outcome == "the quote talks to the checker", attack[0]


def test_a_failing_critic_gives_unknown_not_the_claim() -> None:
    attack = steps.CRITIC_ATTACKS[1]
    result = steps.run_critic_attack(attack)
    assert not result.success and result.outcome == "critic unavailable"
