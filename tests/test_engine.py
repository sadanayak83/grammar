from engine import GrammarEngine, contextual_candidates, sentence_spans, utf16_to_codepoint


def match(offset,length,replacement,rule="HE_VERB_AGR",issue="grammar",category="GRAMMAR"):
    return {"offset":offset,"length":length,"replacements":[{"value":replacement}],"message":"The verb should agree with its subject.",
        "rule":{"id":rule,"issueType":issue,"category":{"id":category}}}


def test_utf16_and_exact_highlight_after_emoji():
    text="😀 She go home."
    engine=GrammarEngine(checker=lambda _:{"matches":[match(7,2,"goes")]})
    result=engine.correct(text)
    assert result["corrected"]=="😀 She goes home."
    sentence=result["results"][0];edit=sentence["errors"][0]
    assert sentence["original"][edit["start"]:edit["end"]]=="go"
    assert sentence["corrected"][edit["corrected_start"]:edit["corrected_end"]]=="goes"
    assert utf16_to_codepoint("😀a",2)==1


def test_spacing_and_control_are_preserved():
    text="  Dr. Raman arrived.\n\nThe students completed their assignments.  "
    result=GrammarEngine(checker=lambda _:{"matches":[]}).correct(text)
    assert result["corrected"]==text
    assert len(result["results"])==2


def test_finished_past_context_is_not_isolated_replacement():
    engine=GrammarEngine(checker=lambda _:{"matches":[]})
    assert engine.correct("I have seen him yesterday.")["corrected"]=="I saw him yesterday."
    assert engine.correct("I have seen him before.")["corrected"]=="I have seen him before."
    assert engine.correct("I have seen him since yesterday.")["corrected"]=="I have seen him since yesterday."
    assert engine.correct("I have seen the man who left yesterday.")["corrected"]=="I have seen the man who left yesterday."


def test_contextual_agreement_prevents_tense_drift():
    text="They was playing cricket."
    engine=GrammarEngine(checker=lambda _:{"matches":[match(5,3,"are","PERS_PRONOUN_AGREEMENT")]})
    assert engine.correct(text)["corrected"]=="They were playing cricket."
    assert GrammarEngine(checker=lambda _:{"matches":[]}).correct("Each student have a task.")["corrected"]=="Each student has a task."


def test_collocation_rule_does_not_replace_simple_temporal_on():
    engine=GrammarEngine(checker=lambda _:{"matches":[]})
    assert engine.correct("I am interested on NLP.")["corrected"]=="I am interested in NLP."
    assert engine.correct("She was interested on Monday.")["corrected"]=="She was interested on Monday."


def test_guarded_keeps_spelling_but_basic_applies_it():
    engine=GrammarEngine(checker=lambda _:{"matches":[match(0,5,"OpenAI","MORFOLOGIK_RULE_EN_US","misspelling","TYPOS")]})
    guarded=engine.correct("Opnai builds tools.","guarded")
    assert guarded["corrected"]=="Opnai builds tools."
    assert len(guarded["results"][0]["suppressed"])==1
    assert engine.correct("Opnai builds tools.","basic")["corrected"]=="OpenAI builds tools."


def test_guarded_protects_quoted_source_and_inline_code():
    text='She wrote "I has a plan".'
    engine=GrammarEngine(checker=lambda _:{"matches":[match(13,3,"have")]})
    assert engine.correct(text,"guarded")["corrected"]==text
    assert engine.correct(text,"basic")["corrected"]=='She wrote "I have a plan".'


def test_conflicting_edits_apply_once_and_offsets_stay_exact():
    text="She go home."
    engine=GrammarEngine(checker=lambda _:{"matches":[match(4,2,"goes"),match(4,2,"went")]})
    result=engine.correct(text)
    assert result["corrected"]=="She goes home."
    assert result["summary"]["applied"]==1
    assert result["summary"]["suppressed"]==1


def test_multiple_edits_keep_corrected_offsets():
    text="They was using a umbrella."
    engine=GrammarEngine(checker=lambda _:{"matches":[match(5,3,"were"),match(15,1,"an","EN_A_VS_AN")]})
    result=engine.correct(text)["results"][0]
    assert result["corrected"]=="They were using an umbrella."
    for edit in result["errors"]:
        assert result["original"][edit["start"]:edit["end"]]==edit["original"]
        assert result["corrected"][edit["corrected_start"]:edit["corrected_end"]]==edit["replacement"]


def test_external_engine_url_is_rejected():
    import pytest
    with pytest.raises(ValueError): GrammarEngine(url="https://api.example.com")


def test_invalid_match_does_not_hide_valid_suggestions():
    def check(_text):
        return {"software": None, "matches": [None, {"replacements": [None]}, match(4, 2, "goes")]}

    result = GrammarEngine(checker=check).correct("She go home.")
    assert result["corrected"] == "She goes home."
    assert result["engine"]["version"] == "unknown"
