"""Reads the cloud's device list and gets over an answer without this entry's devices.

Seen on a real account: the cloud answers a valid request with an empty list, usually once, sometimes until the next login, while
its other requests keep working. So it is asked again at once, and then the login is renewed.
"""

from __future__ import annotations

import logging
from time import monotonic, sleep

from .hikconnect_api import HikConnectClient, HikConnectError

_LOGGER = logging.getLogger(__name__)

RETRY_DELAY = 2.0
# Between two logins made for this. It doubles while they do not help: a device that was removed from the account stays missing, and
# the cloud locks an account that logs in too often.
RENEW_MIN_INTERVAL = 600.0
RENEW_MAX_INTERVAL = 21600.0


class DeviceStatusReader:
    """Blocking; made right after a login."""

    def __init__(self, client: HikConnectClient, serials: list[str]) -> None:
        self._client = client
        self._serials = serials
        self._interval = RENEW_MIN_INTERVAL
        self._renew_after = monotonic() + self._interval

    def read(self) -> dict[str, dict]:
        """The status of every device of the entry, or HikConnectError."""
        status = self._client.get_device_status_map()
        if self._missing(status):
            sleep(RETRY_DELAY)
            status = self._client.get_device_status_map()
        if (missing := self._missing(status)) and monotonic() >= self._renew_after:
            self._interval = min(self._interval * 2, RENEW_MAX_INTERVAL)
            self._renew_after = monotonic() + self._interval
            _LOGGER.warning(
                "The cloud's device list has no %s: logging in again", missing
            )
            self._client.renew_session()
            status = self._client.get_device_status_map()
        if missing := self._missing(status):
            raise HikConnectError(f"cloud returned no data for {missing}")
        self._interval = RENEW_MIN_INTERVAL
        return status

    def _missing(self, status: dict[str, dict]) -> str:
        return ", ".join(serial for serial in self._serials if serial not in status)
