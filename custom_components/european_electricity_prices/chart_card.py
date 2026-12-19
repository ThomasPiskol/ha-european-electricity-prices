"""Generate an apexcharts-card with one stacked area per surcharge."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import yaml

if TYPE_CHECKING:
    from .tariff import Surcharge

DAY_AHEAD_COLOR = "#03a9f4"
NEGATIVE_COLOR = "#e53935"
TARIFF_COLOR = "#212121"
SURCHARGE_COLORS = (
    "#ffb74d",
    "#9575cd",
    "#4db6ac",
    "#f06292",
    "#aed581",
    "#ba68c8",
    "#4dd0e1",
    "#ff8a65",
)
_UNIT = "ct/kWh"


def _generator(expression: str) -> str:
    # A run of intervals ends with a null point, so its last step is drawn to
    # its end and a gap stays empty instead of being bridged.
    return (
        "return (entity.attributes.prices || []).flatMap((p, i, a) => "
        f"[[new Date(p.start).getTime(), {expression}], "
        "...(a[i + 1]?.start === p.end ? [] : [[new Date(p.end).getTime(), null]])]);"
    )


def _series(name: str, kind: str, horizon: str, expression: str) -> dict[str, Any]:
    return {
        "entity": horizon,
        "name": name,
        "type": kind,
        "float_precision": 2,
        "unit": _UNIT,
        "show": {"in_header": False, "legend_value": False},
        "data_generator": _generator(expression),
    }


def _part(
    name: str, horizon: str, expression: str, colors: list[str]
) -> dict[str, Any]:
    """
    Return one part of the price as a stepped area.

    Areas stack as running totals whatever the sign, so the stack always ends
    on the tariff line. Columns stack negative values apart, so surcharges over
    a negative day-ahead price would start at zero and reach above the line.
    """
    part = _series(name, "area", horizon, expression)
    part.update(
        color=colors[-1],
        curve="stepline",
        stroke_width=0,
        color_threshold=[
            {"value": 0, "color": color, "opacity": 1} for color in colors
        ],
    )
    return part


def build_chart_card(
    horizon_entity_id: str,
    current_price_entity_id: str,
    surcharges: tuple[Surcharge, ...],
) -> str:
    """Return the card as YAML, in the style of the shipped example card."""
    parts = [
        _part(
            "Day-ahead price",
            horizon_entity_id,
            "p.day_ahead_price * 100",
            [NEGATIVE_COLOR, DAY_AHEAD_COLOR],
        )
    ]
    for index, surcharge in enumerate(surcharges):
        # A JSON string is a valid JavaScript string literal, whatever the name.
        literal = json.dumps(surcharge.name)
        parts.append(
            _part(
                surcharge.name,
                horizon_entity_id,
                f"(p.surcharges[{literal}] ?? 0) * 100",
                [SURCHARGE_COLORS[index % len(SURCHARGE_COLORS)]],
            )
        )
    tariff = _series("Dynamic tariff", "line", horizon_entity_id, "p.price * 100")
    tariff.update(curve="stepline", stroke_width=2, color=TARIFF_COLOR)

    card = {
        "type": "custom:apexcharts-card",
        "header": {
            "show": True,
            "title": "European Electricity Prices",
            "show_states": True,
            "colorize_states": True,
        },
        "stacked": True,
        "graph_span": "48h",
        "span": {"start": "day"},
        "update_interval": "5min",
        "now": {"show": True, "label": "Now"},
        "apex_config": {"legend": {"show": True}},
        "series": [
            {
                "entity": current_price_entity_id,
                "name": "Current price",
                "type": "line",
                "float_precision": 2,
                "unit": _UNIT,
                "transform": "return x * 100;",
                "show": {"in_chart": False, "legend_value": False},
            },
            *parts,
            tariff,
        ],
    }
    return yaml.dump(
        card,
        Dumper=yaml.SafeDumper,
        sort_keys=False,
        allow_unicode=True,
        width=1_000_000,
    )
