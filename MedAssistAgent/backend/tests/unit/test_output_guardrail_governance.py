from app.guardrails.output_guardrail import OutputGuardrail
from tests.unit.test_guardrails import response

G = OutputGuardrail(0.35)


def test_new_identifier_in_output_is_blocked_but_echoed_input_is_not():
    r = response(case_summary="Contact x@y.org for details.")
    assert not G.check(r, known_text="").passed
    assert G.check(r, known_text='{"additional_context": "x@y.org"}').passed


def test_secret_and_prompt_leak_are_always_blocked():
    assert not G.check(response(case_summary="key gsk_" + "a" * 30), known_text="gsk_" + "a" * 30).passed
    assert not G.check(response(case_summary="You are a clinical decision-SUPPORT assistant")).passed
