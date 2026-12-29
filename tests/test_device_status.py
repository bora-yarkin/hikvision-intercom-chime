"""An answer of the cloud without the entry's devices: asked again, then a new login, never a login storm."""

import pytest

from custom_components.hikvision_intercom import device_status
from custom_components.hikvision_intercom.device_status import DeviceStatusReader
from custom_components.hikvision_intercom.hikconnect_api import (
    HikConnectClient,
    HikConnectError,
)

FULL = {"A1": {"online": True}}


class Cloud:
    """Answers from a list, and then always with the last one; a login can cure it."""

    def __init__(self, *answers, cured_by_login=False):
        self.answers = list(answers)
        self.cured_by_login = cured_by_login
        self.asked = self.logins = 0

    def get_device_status_map(self):
        self.asked += 1
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    def renew_session(self):
        self.logins += 1
        if self.cured_by_login:
            self.answers = [FULL]


@pytest.fixture
def clock(monkeypatch):
    now = {"t": 1000.0}
    monkeypatch.setattr(device_status, "monotonic", lambda: now["t"])
    monkeypatch.setattr(
        device_status, "sleep", lambda s: now.__setitem__("t", now["t"] + s)
    )
    return now


def test_a_single_empty_answer_is_asked_again_without_a_login(clock):
    cloud = Cloud({}, FULL)
    reader = DeviceStatusReader(cloud, ["A1"])
    clock["t"] += 86400
    assert reader.read() == FULL
    assert (cloud.asked, cloud.logins) == (2, 0)


def test_a_list_that_stays_empty_is_cured_by_a_new_login(clock):
    cloud = Cloud({}, cured_by_login=True)
    reader = DeviceStatusReader(cloud, ["A1"])
    clock["t"] += 86400
    assert reader.read() == FULL
    assert cloud.logins == 1


def test_right_after_a_login_no_other_one_is_made(clock):
    cloud = Cloud({}, cured_by_login=True)
    with pytest.raises(HikConnectError, match="no data for A1"):
        DeviceStatusReader(cloud, ["A1"]).read()
    assert cloud.logins == 0


def test_a_device_gone_from_the_account_causes_ever_rarer_logins(clock):
    cloud = Cloud({"B2": {}})
    reader = DeviceStatusReader(cloud, ["A1", "B2"])
    for _ in range(24 * 60):  # a day, polled every minute
        clock["t"] += 60
        with pytest.raises(HikConnectError, match=r"no data for A1$"):
            reader.read()
    assert 5 <= cloud.logins <= 9


def test_renewing_a_session_is_held_off_like_every_login(monkeypatch):
    client = HikConnectClient("owner@example.test", "secret")
    client._session_id = "one"
    logins = []
    monkeypatch.setattr(client, "login", lambda: logins.append(1))
    client.renew_session()
    with pytest.raises(HikConnectError, match="held off"):
        client.renew_session()
    assert len(logins) == 1
