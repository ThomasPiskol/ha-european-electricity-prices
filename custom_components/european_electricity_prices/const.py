"""Constants for European Electricity Prices."""

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "european_electricity_prices"
CONF_SECURITY_TOKEN = "security_token"  # noqa: S105 -- Config field name.
ATTRIBUTION = "Source: ENTSO-E Transparency Platform"
CONF_AUCTION = "auction"
CONF_SURCHARGES = "surcharges"
