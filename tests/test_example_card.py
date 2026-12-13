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
