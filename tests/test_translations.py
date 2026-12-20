"""Verify that every translation stays in step with the English source."""

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from homeassistant.helpers.typing import UNDEFINED

from custom_components.german_electricity_prices import binary_sensor, sensor
from custom_components.german_electricity_prices.config_flow import _error_key
from custom_components.german_electricity_prices.price_source import DataSource
from custom_components.german_electricity_prices.tariff import (
    SurchargeError,
    SurchargeKind,
    SurchargeProblem,
)

TRANSLATIONS = (
    Path(__file__).parents[1]
    / "custom_components"
    / "german_electricity_prices"
    / "translations"
)
PLACEHOLDER = re.compile(r"\{[^{}]*\}")


def _strings(path: Path) -> dict[str, str]:
    """Flatten a translation file into dotted key paths and their texts."""
    flat: dict[str, str] = {}

    def walk(node: object, prefix: str) -> None:
        if isinstance(node, dict):
            for key, child in node.items():
                walk(child, f"{prefix}.{key}" if prefix else key)
        else:
            assert isinstance(node, str), f"{prefix} is not a string"
            flat[prefix] = node

    walk(json.loads(path.read_text(encoding="utf-8")), "")
    return flat


def test_german_has_the_same_keys_as_english() -> None:
    """German translates every English string and adds none of its own."""
    english = _strings(TRANSLATIONS / "en.json")
    german = _strings(TRANSLATIONS / "de.json")

    assert sorted(set(english) - set(german)) == []
    assert sorted(set(german) - set(english)) == []


def test_german_keeps_the_placeholders_of_every_string() -> None:
    """Each German text uses exactly the placeholders of its English text."""
    english = _strings(TRANSLATIONS / "en.json")
    german = _strings(TRANSLATIONS / "de.json")

    mismatched = {
        key: (PLACEHOLDER.findall(text), PLACEHOLDER.findall(german[key]))
        for key, text in english.items()
        if key in german
        and sorted(PLACEHOLDER.findall(text))
        != sorted(PLACEHOLDER.findall(german[key]))
    }

    assert mismatched == {}


@pytest.mark.parametrize("path", sorted(TRANSLATIONS.glob("*.json")))
def test_no_translation_text_is_empty(path: Path) -> None:
    """An empty string would show nothing instead of falling back to English."""
    assert [key for key, text in _strings(path).items() if not text.strip()] == []


@pytest.mark.parametrize("path", sorted(TRANSLATIONS.glob("*.json")))
def test_no_translation_text_has_surrounding_spaces(path: Path) -> None:
    """Hassfest rejects leading and trailing spaces."""
    assert [key for key, text in _strings(path).items() if text != text.strip()] == []


def _is_entity_description(item: object) -> bool:
    """Match by name: Home Assistant's frozen-dataclass shim defeats isinstance."""
    return any(cls.__name__ == "EntityDescription" for cls in type(item).__mro__)


def _entity_descriptions() -> list[tuple[str, Any]]:
    """Collect every platform's module-level entity descriptions."""
    found = []
    for platform, module in (("sensor", sensor), ("binary_sensor", binary_sensor)):
        for value in vars(module).values():
            for candidate in value if isinstance(value, tuple) else (value,):
                item = candidate[0] if isinstance(candidate, tuple) else candidate
                if _is_entity_description(item):
                    found.append((platform, item))
    return found


def test_every_entity_description_is_found() -> None:
    """The check below would pass vacuously if it collected nothing."""
    assert {description.key for _, description in _entity_descriptions()} == {
        "current_price",
        "next_price",
        "today_minimum_price",
        "today_maximum_price",
        "today_average_price",
        "price_horizon",
        "refresh_status",
        "last_successful_refresh",
        "tomorrow_data_available",
    }


def test_entity_names_come_from_the_translations() -> None:
    """A hardcoded name would stay English; a missing translation has no name."""
    english = _strings(TRANSLATIONS / "en.json")

    hardcoded = [d.key for _, d in _entity_descriptions() if d.name is not UNDEFINED]
    unnamed = [
        d.key
        for platform, d in _entity_descriptions()
        if f"entity.{platform}.{d.translation_key}.name" not in english
    ]

    assert hardcoded == []
    assert unnamed == []


@pytest.mark.parametrize("language", ["en", "de"])
def test_price_breakdown_attributes_have_translated_names(language: str) -> None:
    """The current price and price horizon attributes are named in the UI."""
    strings = _strings(TRANSLATIONS / f"{language}.json")

    for key, attributes in (
        ("current_price", ("day_ahead_price", "surcharges", "data_source")),
        ("source_current_price", ("day_ahead_price", "surcharges")),
        ("next_price", ("data_source",)),
    ):
        for attribute in attributes:
            prefix = f"entity.sensor.{key}.state_attributes"
            assert strings[f"{prefix}.{attribute}.name"].strip()


@pytest.mark.parametrize("language", ["en", "de"])
def test_every_surcharge_form_error_has_a_translated_message(language: str) -> None:
    """Each validation outcome the options flow can show is worded."""
    strings = _strings(TRANSLATIONS / f"{language}.json")

    keys = {
        _error_key(SurchargeError(problem, effective_date=effective_date))
        for problem in SurchargeProblem
        for effective_date in (None, date(2027, 1, 1))
    }

    assert {"invalid_scheduled_value", "scheduled_percentage_out_of_range"} <= keys
    for key in (*keys, "invalid_list", "no_current_price"):
        assert strings[f"options.error.{key}"].strip()


@pytest.mark.parametrize("language", ["en", "de"])
def test_surcharge_list_rows_and_summary_are_worded(language: str) -> None:
    """The texts the flow reads itself exist: labels, summary phrases, kinds."""
    strings = _strings(TRANSLATIONS / f"{language}.json")

    for key in (
        "surcharges",
        "row_name",
        "row_kind",
        "row_value",
        "row_absolute",
        "row_schedule",
        "row_effective_date",
        "summary_none",
        "summary_from",
        *(f"summary_{kind.value}" for kind in SurchargeKind),
    ):
        assert strings[f"options.step.surcharges.data.{key}"].strip()
    for kind in SurchargeKind:
        assert strings[f"selector.surcharge_kind.options.{kind.value}"].strip()
    assert strings["options.step.init.menu_options.surcharges"].strip()


@pytest.mark.parametrize("language", ["en", "de"])
def test_setup_flow_is_worded_in_every_language(language: str) -> None:
    """Each setup step, field, source, error and abort the flow can show exists."""
    strings = _strings(TRANSLATIONS / f"{language}.json")

    keys = [
        "config.step.user.description",
        "config.step.user.data.data_sources",
        "config.step.token.description",
        "config.step.token.data.security_token",
        "config.step.reauth_confirm.data.security_token",
        "config.error.no_data_source",
        "config.abort.reauth_not_applicable",
        *(f"selector.data_source.options.{source.value}" for source in DataSource),
    ]
    assert [key for key in keys if not strings.get(key, "").strip()] == []


@pytest.mark.parametrize("language", ["en", "de"])
def test_source_options_are_worded_in_every_language(language: str) -> None:
    """Each menu entry, step, field and error of the source options exists."""
    strings = _strings(TRANSLATIONS / f"{language}.json")

    keys = [
        "options.step.init.menu_options.data_sources",
        "options.step.init.menu_options.source_priority",
        "options.step.data_sources.description",
        "options.step.data_sources.data.data_sources",
        "options.step.confirm_remove_sources.description",
        "options.step.token.description",
        "options.step.token.data.security_token",
        "options.step.source_priority.description",
        "options.step.source_priority.data.source",
        "options.step.source_priority.data.position",
        "options.error.no_data_source",
    ]
    assert [key for key in keys if not strings.get(key, "").strip()] == []


@pytest.mark.parametrize("language", ["en", "de"])
def test_the_actions_are_worded_in_every_language(language: str) -> None:
    """The data source field and its error are described, without a fixed source."""
    strings = _strings(TRANSLATIONS / f"{language}.json")

    keys = [
        "services.get_prices.fields.data_source.name",
        "services.get_prices.fields.data_source.description",
        "exceptions.data_source_not_selected.message",
    ]
    assert [key for key in keys if not strings.get(key, "").strip()] == []
    assert "{data_source}" in strings["exceptions.data_source_not_selected.message"]
    for key in (
        "services.get_prices.description",
        "services.get_chart_card.description",
    ):
        assert "ENTSO-E" not in strings[key]
