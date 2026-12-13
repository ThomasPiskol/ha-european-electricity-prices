"""Keep the documented ApexCharts card and its example file in sync."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).parent.parent
EXAMPLE = ROOT / "examples" / "apexcharts-price-chart.yaml"
DEFAULT_ENTITY_IDS = {
    "sensor.european_electricity_prices_current_price",
    "sensor.european_electricity_prices_price_horizon",
}


def test_example_is_a_valid_apexcharts_card_with_default_entities_only() -> None:
    """The pasteable card parses and reads no entity beyond the documented two."""
    text = EXAMPLE.read_text(encoding="utf-8")

    card = yaml.safe_load(text)

    assert card["type"] == "custom:apexcharts-card"
    assert set(re.findall(r"\b(?:sensor|binary_sensor)\.\w+", text)) == (
        DEFAULT_ENTITY_IDS
    )


def test_readme_embeds_the_example_file_verbatim() -> None:
    """Operators who paste from the README get the example file's card."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"^```yaml\n(.*?)^```$", readme, re.DOTALL | re.MULTILINE)

    assert EXAMPLE.read_text(encoding="utf-8") in blocks


def _plotted(card: dict) -> list[dict]:
    """Return the series that draw something in the chart."""
    return [
        series
        for series in card["series"]
        if series.get("show", {}).get("in_chart", True)
    ]


def test_example_stacks_day_ahead_price_and_surcharges_under_the_tariff_line() -> None:
    """Three plotted series in ct/kWh over 48 hours, with the header price kept."""
    card = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))

    assert card["stacked"] is True
    assert card["graph_span"] == "48h"
    assert card["now"]["show"] is True
    assert [(s["name"], s["type"]) for s in _plotted(card)] == [
        ("Day-ahead price", "column"),
        ("All surcharges", "column"),
        ("Dynamic tariff", "line"),
    ]
    assert {s["unit"] for s in card["series"]} == {"ct/kWh"}
    tariff = _plotted(card)[-1]
    assert tariff["curve"] == "stepline"
    header = next(s for s in card["series"] if s not in _plotted(card))
    assert header["entity"] == "sensor.european_electricity_prices_current_price"
    assert header["show"].get("in_header", True)


def test_example_series_read_the_documented_record_fields() -> None:
    """Each column and the line draw their part of the price breakdown."""
    card = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    day_ahead, surcharges, tariff = (s["data_generator"] for s in _plotted(card))

    assert "p.day_ahead_price * 100" in day_ahead
    assert "(p.price - p.day_ahead_price) * 100" in surcharges
    assert "p.price * 100" in tariff


def test_readme_states_the_card_version_and_shows_the_per_surcharge_pattern() -> None:
    """Stacking needs apexcharts-card 3.0.0 or later; names pick single surcharges."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert "apexcharts-card **v3.0.0 or later**" in readme
    assert 'p.surcharges["Name"] * 100' in readme
