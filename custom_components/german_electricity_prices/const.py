"""Constants for German Electricity Prices."""

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "german_electricity_prices"
CONF_SECURITY_TOKEN = "security_token"  # noqa: S105 -- Config field name.
CONF_SURCHARGES = "surcharges"
CONF_DATA_SOURCES = "data_sources"  # Form field of the setup step.
CONF_SOURCE_PRIORITY = "source_priority"  # Stored: selected sources, best first.
