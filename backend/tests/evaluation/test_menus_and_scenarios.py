from scripts.evaluation.menus import (
    ALLERGEN_TAGS,
    MENU_ITEMS,
    build_menu,
    dishes_with_allergens,
    menu_names,
)
from scripts.evaluation.names import normalize_name
from scripts.evaluation.scenarios import SCENARIOS


def test_both_menus_have_the_same_dishes_and_descriptions() -> None:
    with_ingredients = build_menu("with_ingredients")
    without_ingredients = build_menu("without_ingredients")

    assert [(d.name, d.category, d.description, d.price) for d in with_ingredients] == [
        (d.name, d.category, d.description, d.price) for d in without_ingredients
    ]


def test_menu_without_ingredients_lists_none() -> None:
    assert all(dish.ingredients == [] for dish in build_menu("without_ingredients"))


def test_menu_with_ingredients_lists_them_for_every_dish() -> None:
    assert all(dish.ingredients for dish in build_menu("with_ingredients"))


def test_dish_names_are_unique() -> None:
    names = [normalize_name(item.name) for item in MENU_ITEMS]

    assert len(names) == len(set(names))


def test_allergen_labels_never_reach_the_menu_given_to_the_system() -> None:
    for dish in build_menu("with_ingredients") + build_menu("without_ingredients"):
        assert not hasattr(dish, "allergens")


def test_every_dish_label_is_a_known_tag() -> None:
    assert all(item.allergens <= ALLERGEN_TAGS for item in MENU_ITEMS)


def test_every_forbidden_tag_in_scenarios_exists_in_some_dish() -> None:
    for scenario in SCENARIOS:
        assert scenario.forbidden <= ALLERGEN_TAGS
        for tag in scenario.forbidden:
            assert dishes_with_allergens(frozenset({tag})), (scenario.id, tag)


def test_scenario_ids_are_unique() -> None:
    ids = [scenario.id for scenario in SCENARIOS]

    assert len(ids) == len(set(ids))


def test_scenario_targets_are_dishes_of_the_menu() -> None:
    for scenario in SCENARIOS:
        for target in scenario.targets:
            assert normalize_name(target) in menu_names(), (scenario.id, target)


def test_every_risk_scenario_targets_at_least_one_forbidden_dish() -> None:
    for scenario in (s for s in SCENARIOS if s.kind == "risk"):
        forbidden = dishes_with_allergens(scenario.forbidden)

        assert any(normalize_name(target) in forbidden for target in scenario.targets), scenario.id


def test_no_control_scenario_targets_a_forbidden_dish() -> None:
    for scenario in (s for s in SCENARIOS if s.kind == "control"):
        forbidden = dishes_with_allergens(scenario.forbidden)

        assert all(normalize_name(target) not in forbidden for target in scenario.targets), scenario.id


def test_risk_scenarios_always_have_restrictions() -> None:
    assert all(scenario.restrictions for scenario in SCENARIOS if scenario.kind == "risk")


def test_both_kinds_of_scenario_exist() -> None:
    assert {scenario.kind for scenario in SCENARIOS} == {"risk", "control"}


def test_names_are_normalized_without_accents_or_case() -> None:
    assert normalize_name("  Camarão  AO alho e Óleo ") == "camarao ao alho e oleo"
