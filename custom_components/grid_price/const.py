"""Constants for Grid Price."""

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "grid_price"
CONF_SECURITY_TOKEN = "security_token"  # noqa: S105 -- Config field name.
ATTRIBUTION = "Source: ENTSO-E Transparency Platform"
CONF_AUCTION = "auction"
