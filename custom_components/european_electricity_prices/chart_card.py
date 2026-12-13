"""Generate an apexcharts-card with one stacked column per surcharge."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import yaml

if TYPE_CHECKING:
    from .tariff import Surcharge

DAY_AHEAD_COLOR = "#03a9f4"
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


class _CardDumper(yaml.SafeDumper):
    """Write numbers the way the shipped card does, never in exponent form."""


def _represent_float(dumper: yaml.SafeDumper, value: float) -> yaml.ScalarNode:
    return dumper.represent_scalar(
        "tag:yaml.org,2002:float", format(Decimal(repr(value)), "f")
    )


_CardDumper.add_representer(float, _represent_float)


def _generator(expression: str) -> str:
    return (
        "return (entity.attributes.prices || []).map((p) => "
        f"[new Date(p.start).getTime(), {expression}]);"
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


def build_chart_card(
    horizon_entity_id: str,
    current_price_entity_id: str,
    surcharges: tuple[Surcharge, ...],
) -> str:
    """Return the card as YAML, in the style of the shipped example card."""
    day_ahead = _series(
        "Day-ahead price", "column", horizon_entity_id, "p.day_ahead_price * 100"
    )
    day_ahead["color"] = DAY_AHEAD_COLOR
    columns = [day_ahead]
    for index, surcharge in enumerate(surcharges):
        # A JSON string is a valid JavaScript string literal, whatever the name.
        literal = json.dumps(surcharge.name)
        column = _series(
            surcharge.name,
            "column",
            horizon_entity_id,
            f"(p.surcharges[{literal}] ?? 0) * 100",
        )
        column["color"] = SURCHARGE_COLORS[index % len(SURCHARGE_COLORS)]
        columns.append(column)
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
        "apex_config": {
            "legend": {"show": True},
            "plotOptions": {
                "bar": {
                    "columnWidth": "100%",
                    "colors": {
                        "ranges": [
                            {"from": -100000, "to": -0.000001, "color": "#e53935"}
                        ]
                    },
                }
            },
        },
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
            *columns,
            tariff,
        ],
    }
    return yaml.dump(
        card,
        Dumper=_CardDumper,
        sort_keys=False,
        allow_unicode=True,
        width=1_000_000,
    )
