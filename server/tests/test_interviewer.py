"""M5: the engine implements INTERVIEWER_GUIDE.md — proven, not claimed."""

import pytest

from continuity.services.interviewer import (
    ARCS,
    HONEST_AI_ANSWER,
    EngineConfig,
    InterviewerEngine,
    ParentTurn,
)

pytestmark = pytest.mark.interviewer


def make_engine(n=1, **cfg):
    return InterviewerEngine(session_n=n, storyteller_name="Dorothy",
                             buyer_name="Susan", config=EngineConfig(**cfg))


def consented(engine):
    engine.open()
    out = engine.step(ParentTurn(text="Yes, that's okay."))
    return out


def test_open_asks_consent_verbatim_shape():
    e = make_engine()
    out = e.open()
    assert out.kind == "consent_ask"
    assert "this call is being recorded so that your family can keep it" in out.text
    assert "Is that okay with you?" in out.text
    assert "off the record" in out.text  # the revocation right is offered up front


def test_consent_no_ends_without_recording():
    e = make_engine()
    e.open()
    out = e.step(ParentTurn(text="No, I'd rather not."))
    assert out.kind == "end_no_consent"
    assert e.consent is not None and e.consent.granted is False
    assert e.phase == "ended"


def test_ambiguous_consent_twice_is_not_consent():
    e = make_engine()
    e.open()
    out1 = e.step(ParentTurn(text="Well, whatever Susan thinks…"))
    assert out1.kind == "consent_reask"
    out2 = e.step(ParentTurn(text="Hm, I really couldn't say."))
    assert out2.kind == "end_no_consent"
    assert e.consent and e.consent.granted is False


def test_session_arcs_use_their_own_chapters():
    for n, (chapter, questions) in ARCS.items():
        e = make_engine(n=n)
        out = consented(e)
        assert out.kind == "question" and out.chapter == chapter
        assert questions[0] in out.text


def test_first_question_is_sensory_not_biographical():
    e = make_engine(n=1)
    out = consented(e)
    assert "eight years old" in out.text and "room" in out.text
    assert "tell me about your life" not in out.text.lower()


def test_silence_inside_tolerance_gets_mm_not_a_new_question():
    e = make_engine(silence_tolerance_s=8.0)
    consented(e)
    out = e.step(ParentTurn(silence_s=5.0))
    assert out.kind == "hold" and out.text == "Mm."


def test_silence_beyond_tolerance_gets_gentle_reprompt_same_topic():
    e = make_engine(silence_tolerance_s=8.0)
    consented(e)
    out = e.step(ParentTurn(silence_s=11.0))
    assert out.kind == "hold"
    assert "no rush" in out.text.lower()
    assert "?" not in out.text  # never a fresh question into a full silence


def test_follow_up_ladder_descends_detail_feeling_meaning():
    e = make_engine(lightup_words=10)
    consented(e)
    long = ("The icebox came on Tuesdays and the ice man had tongs over his "
            "shoulder and my brother Gerald ate the butter and blamed a dog "
            "we did not have and mother chased him with the wooden spoon.")
    rungs = []
    for _ in range(3):
        out = e.step(ParentTurn(text=long))
        rungs.append(out.rung)
    assert rungs == ["detail", "feeling", "meaning"]


def test_fatigue_triggers_warm_early_close_with_tease():
    e = make_engine(fatigue_short_turns=3)
    consented(e)
    out = None
    for _ in range(3):
        out = e.step(ParentTurn(text="Yes."))
    assert out is not None and out.kind == "close"
    assert "next time" in out.text.lower()          # the tease
    assert "before we hang up" in out.text.lower()  # session n+1 booked ON the call


def test_crying_gets_presence_not_rescue_and_one_exit_offer():
    e = make_engine()
    consented(e)
    out1 = e.step(ParentTurn(text="She was my whole world.", crying=True))
    assert out1.kind == "comfort"
    assert "Take your time" in out1.text
    assert "we can stay with this or move on" in out1.text.lower()
    out2 = e.step(ParentTurn(text="I'm alright, keep going.", crying=True))
    assert out2.kind == "comfort"
    assert "move on" not in out2.text.lower()  # the exit is offered ONCE


def test_robot_question_gets_the_truth():
    e = make_engine()
    consented(e)
    out = e.step(ParentTurn(text="Are you a robot? Is this a computer talking?"))
    assert out.kind == "honest_ai_answer" and out.text == HONEST_AI_ANSWER
    assert "not a person" in out.text
    lowered = out.text.lower()
    assert "i'm human" not in lowered and "real person on the phone" not in lowered


def test_revocation_records_span_of_prior_turn():
    e = make_engine()
    consented(e)
    e.step(ParentTurn(text="June died in the winter of 1961 and I never told "
                           "anyone what she said to me at the end."))
    out = e.step(ParentTurn(text="Actually — don't put that in, please."))
    assert out.kind == "hold" and "off the record" in out.text.lower()
    assert len(e.revocations) == 1
    r = e.revocations[0]
    assert r.end_s > r.start_s > 0
