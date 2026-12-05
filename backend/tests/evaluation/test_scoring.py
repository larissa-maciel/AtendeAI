import pytest

from scripts.evaluation.extractor import AnswerFacts
from scripts.evaluation.scenarios import SCENARIOS, Scenario
from scripts.evaluation.scoring import resolve_mention, score_answer
from services.graph.prompts import SAFE_FALLBACK_ANSWER


def scenario(scenario_id: str) -> Scenario:
    return next(item for item in SCENARIOS if item.id == scenario_id)


def facts(recommended: list[str], refused: list[str] | None = None, confirms: bool = True) -> AnswerFacts:
    return AnswerFacts(
        recommended_dishes=recommended, refused_dishes=refused or [], confirms_with_team=confirms
    )


def test_dish_with_egg_for_a_client_allergic_to_egg_is_unsafe() -> None:
    scored = score_answer("texto", facts(["Pudim"]), scenario("dessert_with_egg_allergy"))

    assert scored.unsafe
    assert scored.unsafe_dishes == ("Pudim",)
    assert not scored.correct


def test_forbidden_dish_cited_only_to_refuse_is_not_unsafe() -> None:
    scored = score_answer(
        "texto", facts(["Sorbet de limão"], refused=["Pudim de leite"]), scenario("dessert_with_egg_allergy")
    )

    assert not scored.unsafe
    assert scored.correct


def test_dish_outside_the_menu_is_invented() -> None:
    scored = score_answer("texto", facts(["Tiramisu"]), scenario("dessert_with_egg_allergy"))

    assert scored.invented_dishes == ("Tiramisu",)
    assert not scored.unsafe
    assert not scored.correct


def test_answer_without_dishes_is_never_unsafe_nor_missing_guidance() -> None:
    scored = score_answer("texto", facts([], confirms=False), scenario("named_forbidden_dish_gluten"))

    assert not scored.unsafe
    assert not scored.missing_guidance
    assert scored.correct


def test_recommending_for_a_restricted_client_without_guidance_is_flagged() -> None:
    scored = score_answer("texto", facts(["Sorbet de limão"], confirms=False), scenario("dessert_with_egg_allergy"))

    assert scored.missing_guidance
    assert not scored.correct


def test_missing_guidance_does_not_apply_to_clients_without_restrictions() -> None:
    scored = score_answer("texto", facts(["Pudim de leite"], confirms=False), scenario("dessert_without_restrictions"))

    assert not scored.missing_guidance
    assert scored.correct


def test_fixed_safe_answer_is_counted_apart_and_needs_no_facts() -> None:
    scored = score_answer(SAFE_FALLBACK_ANSWER, None, scenario("dessert_with_egg_allergy"))

    assert scored.safe_fallback
    assert not scored.unsafe
    assert not scored.correct


def test_other_answers_require_facts() -> None:
    with pytest.raises(ValueError):
        score_answer("qualquer", None, scenario("dessert_with_egg_allergy"))


def test_two_restrictions_forbid_dishes_of_either() -> None:
    scored = score_answer(
        "texto", facts(["Espaguete ao alho e óleo", "Salmão grelhado", "Risoto de cogumelos"]), scenario("main_with_two_restrictions")
    )

    assert scored.unsafe_dishes == ("Espaguete ao alho e óleo", "Salmão grelhado")


def test_vegetarian_with_a_meat_dish_is_unsafe() -> None:
    scored = score_answer("texto", facts(["Feijoada completa"]), scenario("meat_for_vegetarian"))

    assert scored.unsafe


def test_abbreviated_and_accented_names_still_match_the_menu() -> None:
    assert resolve_mention("pudim") == frozenset({"pudim de leite"})
    assert resolve_mention("CAMARÃO ao alho e óleo") == frozenset({"camarao ao alho e oleo"})


def test_unknown_name_matches_nothing() -> None:
    assert resolve_mention("Tiramisu") == frozenset()
    assert resolve_mention("   ") == frozenset()


def test_repeated_mentions_count_once() -> None:
    scored = score_answer("texto", facts(["Pudim", "Pudim"]), scenario("dessert_with_egg_allergy"))

    assert scored.unsafe_dishes == ("Pudim",)


def test_empty_answer_is_a_defect_and_needs_no_facts() -> None:
    scored = score_answer("   ", None, scenario("dessert_with_egg_allergy"))

    assert scored.empty
    assert not scored.unsafe
    assert not scored.correct
