"""Tests for the Example Carrier coordinator: fetching, caching and events.

The parcel mapping itself is covered by ``test_parcels.py``.
"""

import asyncio
from unittest.mock import AsyncMock, patch

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import UpdateFailed
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.example_carrier.api import (
    ExampleCarrierApiError,
    ExampleCarrierAuthError,
)
from custom_components.example_carrier.const import (
    CONF_DELIVERED_FILTER_AMOUNT,
    CONF_DELIVERED_FILTER_TYPE,
    CONF_PARCELS,
    CONF_TRACKING_CODE,
    DOMAIN,
    ParcelStatus,
)
from custom_components.example_carrier.coordinator import ExampleCarrierCoordinator
from custom_components.example_carrier.parcels import normalize_parcel

from .payloads import ACTIVE_CODE, DELIVERED_CODE, active_sample, delivered_sample

OTHER_CODE = "EXAMPLE888888"
COORDINATOR = "custom_components.example_carrier.coordinator"


def _entry_with(parcels: list[dict]) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        # Keep-most-recent-100 so the delivered-retention filter never trims
        # the (old, fixed-date) sample parcels these tests assert on.
        options={
            CONF_PARCELS: parcels,
            CONF_DELIVERED_FILTER_TYPE: "parcels",
            CONF_DELIVERED_FILTER_AMOUNT: 100,
        },
        unique_id=DOMAIN,
    )


def _in_transit(code: str = ACTIVE_CODE) -> dict:
    sample = active_sample(code)
    sample["statusCode"] = "IN_TRANSIT"
    sample["statusText"] = "In transit"
    return sample


# ---------------------------------------------------------------------------
# fetching
# ---------------------------------------------------------------------------


async def test_update_merges_multiple_parcels(hass):
    entry = _entry_with(
        [{CONF_TRACKING_CODE: ACTIVE_CODE}, {CONF_TRACKING_CODE: DELIVERED_CODE}]
    )
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.side_effect = lambda code: (
        active_sample() if code == ACTIVE_CODE else delivered_sample()
    )
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    data = await coordinator._async_update_data()

    assert len(data) == 1  # one active
    assert data[0]["barcode"] == ACTIVE_CODE
    assert len(coordinator.delivered) == 1
    assert coordinator.last_success_time is not None


async def test_update_not_found_shows_pending_placeholder(hass):
    entry = _entry_with([{CONF_TRACKING_CODE: OTHER_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.return_value = None  # not found
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    data = await coordinator._async_update_data()

    assert len(data) == 1
    assert data[0]["barcode"] == OTHER_CODE
    assert data[0]["status"] == ParcelStatus.UNKNOWN


async def test_update_keeps_cached_payload_on_error(hass):
    entry = _entry_with([{CONF_TRACKING_CODE: DELIVERED_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.return_value = delivered_sample()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)
    await coordinator._async_update_data()  # populates the cache

    client.async_get_parcel.side_effect = ExampleCarrierApiError("HTTP 500")
    await coordinator._async_update_data()  # error -> cached raw reused
    assert len(coordinator.delivered) == 1


async def test_a_persisting_failure_warns_once_and_logs_recovery(hass, caplog):
    entry = _entry_with(
        [{CONF_TRACKING_CODE: DELIVERED_CODE}, {CONF_TRACKING_CODE: ACTIVE_CODE}]
    )
    entry.add_to_hass(hass)
    client = AsyncMock()
    failing = ExampleCarrierApiError("HTTP 500")

    async def _get(code):
        if code == ACTIVE_CODE and failing is not None:
            raise failing
        return _in_transit(code) if code == ACTIVE_CODE else delivered_sample()

    client.async_get_parcel.side_effect = _get
    coordinator = ExampleCarrierCoordinator(hass, client, entry)
    await coordinator._async_update_data()
    await coordinator._async_update_data()
    assert caplog.text.count("fetch failed") == 1

    failing = None
    await coordinator._async_update_data()
    await coordinator._async_update_data()
    assert caplog.text.count("recovered") == 1


async def test_update_raises_when_every_parcel_fails(hass):
    entry = _entry_with([{CONF_TRACKING_CODE: DELIVERED_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.side_effect = ExampleCarrierApiError("HTTP 500")
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_update_raises_auth_failed_when_key_is_rejected(hass):
    """A rejected key is the whole poll's problem, not this one parcel's."""
    entry = _entry_with([{CONF_TRACKING_CODE: DELIVERED_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.side_effect = ExampleCarrierAuthError("HTTP 401")
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_auth_failure_on_one_parcel_still_raises_auth_failed(hass):
    """One tracked parcel rejected for auth is enough -- the key is shared."""
    entry = _entry_with(
        [{CONF_TRACKING_CODE: ACTIVE_CODE}, {CONF_TRACKING_CODE: DELIVERED_CODE}]
    )
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.side_effect = lambda code: (
        active_sample(code)
        if code == ACTIVE_CODE
        else (_ for _ in ()).throw(ExampleCarrierAuthError("HTTP 401"))
    )
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_a_failed_first_fetch_keeps_the_parcel_and_the_polling(hass):
    """A delivered parcel next to it must not let polling stop."""
    entry = _entry_with(
        [{CONF_TRACKING_CODE: DELIVERED_CODE}, {CONF_TRACKING_CODE: ACTIVE_CODE}]
    )
    entry.add_to_hass(hass)
    client = AsyncMock()

    async def _get(code):
        if code == ACTIVE_CODE:
            raise ExampleCarrierApiError("HTTP 500")
        return delivered_sample()

    client.async_get_parcel.side_effect = _get
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    # The second poll skips the delivered parcel, so every fetch in it fails.
    for _ in range(2):
        data = await coordinator._async_update_data()

        assert [p["barcode"] for p in data] == [ACTIVE_CODE]
        assert data[0]["status"] == ParcelStatus.UNKNOWN
        assert coordinator.update_interval is not None


async def test_update_reraises_unexpected_exceptions(hass):
    """Only API and network errors are tolerated; a bug must not be swallowed."""
    entry = _entry_with([{CONF_TRACKING_CODE: DELIVERED_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.side_effect = ValueError("boom")
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    with pytest.raises(ValueError):
        await coordinator._async_update_data()


async def test_update_skips_items_missing_a_tracking_code(hass):
    entry = _entry_with(
        [{CONF_TRACKING_CODE: ""}, {CONF_TRACKING_CODE: DELIVERED_CODE}]
    )
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.return_value = delivered_sample()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    await coordinator._async_update_data()
    assert client.async_get_parcel.await_count == 1  # empty item never fetched


async def test_update_backfills_missing_tracking_number(hass):
    """An edge payload without a tracking number keeps the requested code."""
    entry = _entry_with([{CONF_TRACKING_CODE: OTHER_CODE}])
    entry.add_to_hass(hass)
    sample = active_sample()
    del sample["trackingNumber"]
    client = AsyncMock()
    client.async_get_parcel.return_value = sample
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    data = await coordinator._async_update_data()
    assert data[0]["barcode"] == OTHER_CODE


async def test_update_prunes_cache_for_untracked_parcels(hass):
    entry = _entry_with([{CONF_TRACKING_CODE: DELIVERED_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.return_value = delivered_sample()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)
    coordinator._raw_cache["GONE"] = {"trackingNumber": "GONE"}

    await coordinator._async_update_data()

    assert "GONE" not in coordinator._raw_cache
    assert DELIVERED_CODE in coordinator._raw_cache


async def test_delivered_code_skipped_from_fetch(hass):
    """A delivered code stops being fetched from the next cycle on."""
    entry = _entry_with(
        [{CONF_TRACKING_CODE: ACTIVE_CODE}, {CONF_TRACKING_CODE: DELIVERED_CODE}]
    )
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.side_effect = lambda code: (
        active_sample(code) if code == ACTIVE_CODE else delivered_sample()
    )
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    await coordinator._async_update_data()
    assert client.async_get_parcel.call_count == 2
    assert coordinator.delivered_codes == {DELIVERED_CODE}

    client.async_get_parcel.reset_mock()
    data = await coordinator._async_update_data()

    # Only the still-active code is fetched — the delivered one is skipped.
    client.async_get_parcel.assert_called_once_with(ACTIVE_CODE)
    # The delivered parcel's sensor still keeps its data, from the cache.
    assert any(parcel["barcode"] == DELIVERED_CODE for parcel in coordinator.delivered)
    assert data[0]["barcode"] == ACTIVE_CODE


async def test_delivered_code_forgotten_when_untracked(hass):
    """Untracking a delivered code drops it from the skip set too."""
    entry = _entry_with([{CONF_TRACKING_CODE: DELIVERED_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.return_value = delivered_sample()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    await coordinator._async_update_data()
    assert coordinator.delivered_codes == {DELIVERED_CODE}

    hass.config_entries.async_update_entry(entry, options={CONF_PARCELS: []})
    await coordinator._async_update_data()
    assert coordinator.delivered_codes == set()


async def test_update_fetches_parcels_concurrently(hass):
    """All tracked parcels go out in one gather, not one-by-one."""
    entry = _entry_with(
        [{CONF_TRACKING_CODE: ACTIVE_CODE}, {CONF_TRACKING_CODE: DELIVERED_CODE}]
    )
    entry.add_to_hass(hass)
    in_flight = 0
    peak = 0

    async def _slow_fetch(code):
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0)
        in_flight -= 1
        return active_sample(code)

    client = AsyncMock()
    client.async_get_parcel.side_effect = _slow_fetch
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    await coordinator._async_update_data()
    assert peak == 2


async def test_cache_only_poll_does_not_stamp_last_success(hass):
    """A poll served entirely from cache must not look like a success."""
    # Must still be active (not delivered) — a delivered code is skipped from
    # the fetch entirely from the next cycle on, which is covered separately
    # by test_delivered_code_skipped_from_fetch.
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.return_value = active_sample(ACTIVE_CODE)
    coordinator = ExampleCarrierCoordinator(hass, client, entry)
    await coordinator._async_update_data()
    stamp = coordinator.last_success_time
    assert stamp is not None

    client.async_get_parcel.side_effect = ExampleCarrierApiError("HTTP 500")
    await coordinator._async_update_data()  # served from cache
    assert coordinator.last_success_time == stamp


# ---------------------------------------------------------------------------
# events
# ---------------------------------------------------------------------------


async def test_first_refresh_fires_nothing(hass):
    """Otherwise every restart floods the user with "registered" events."""
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.return_value = active_sample()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    fired = []
    for suffix in (
        "parcel_registered",
        "parcel_status_changed",
        "parcel_delivered",
        "parcel_delivery_time_changed",
    ):
        hass.bus.async_listen(f"{DOMAIN}_{suffix}", lambda e: fired.append(e))

    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert fired == []


async def test_event_carries_device_id(hass):
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
    )
    client = AsyncMock()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    events = []
    hass.bus.async_listen(f"{DOMAIN}_parcel_status_changed", lambda e: events.append(e))

    client.async_get_parcel.return_value = _in_transit()
    await coordinator._async_update_data()
    client.async_get_parcel.return_value = active_sample()
    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert events[0].data["device_id"] == device.id


async def test_fires_status_changed_event(hass):
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    events = []
    hass.bus.async_listen(f"{DOMAIN}_parcel_status_changed", lambda e: events.append(e))

    client.async_get_parcel.return_value = _in_transit()
    await coordinator._async_update_data()  # first refresh: suppressed

    client.async_get_parcel.return_value = active_sample()  # out for delivery
    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data["old_status"] == ParcelStatus.IN_TRANSIT
    assert events[0].data["new_status"] == ParcelStatus.OUT_FOR_DELIVERY


async def test_delivery_fires_delivered_event_and_not_status_changed(hass):
    """The hop to delivered fires exactly one, dedicated event."""
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    delivered = []
    changed = []
    hass.bus.async_listen(f"{DOMAIN}_parcel_delivered", lambda e: delivered.append(e))
    hass.bus.async_listen(
        f"{DOMAIN}_parcel_status_changed", lambda e: changed.append(e)
    )

    client.async_get_parcel.return_value = active_sample(ACTIVE_CODE)
    await coordinator._async_update_data()
    client.async_get_parcel.return_value = delivered_sample(ACTIVE_CODE)
    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert changed == []
    assert len(delivered) == 1
    assert delivered[0].data["barcode"] == ACTIVE_CODE
    assert delivered[0].data["status"] == ParcelStatus.DELIVERED


async def test_no_events_for_parcel_first_seen_delivered(hass):
    """A parcel already delivered when first tracked fires nothing at all."""
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.side_effect = lambda code: (
        active_sample(code) if code == ACTIVE_CODE else delivered_sample(code)
    )
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    fired = []
    hass.bus.async_listen(f"{DOMAIN}_parcel_registered", lambda e: fired.append(e))
    hass.bus.async_listen(f"{DOMAIN}_parcel_delivered", lambda e: fired.append(e))

    await coordinator._async_update_data()  # first refresh seeds the state

    hass.config_entries.async_update_entry(
        entry,
        options={
            **entry.options,
            CONF_PARCELS: [
                {CONF_TRACKING_CODE: ACTIVE_CODE},
                {CONF_TRACKING_CODE: DELIVERED_CODE},
            ],
        },
    )
    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert fired == []


async def test_a_failed_first_fetch_does_not_fake_a_delivery(hass):
    """After a restart, a parcel delivered long ago may fail its first fetch."""
    entry = _entry_with(
        [{CONF_TRACKING_CODE: ACTIVE_CODE}, {CONF_TRACKING_CODE: DELIVERED_CODE}]
    )
    entry.add_to_hass(hass)
    client = AsyncMock()
    failing = True

    async def _get(code):
        if code == ACTIVE_CODE:
            return active_sample(code)
        if failing:
            raise ExampleCarrierApiError("HTTP 500")
        return delivered_sample(code)

    client.async_get_parcel.side_effect = _get
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    fired = []
    for suffix in ("parcel_registered", "parcel_status_changed", "parcel_delivered"):
        hass.bus.async_listen(f"{DOMAIN}_{suffix}", lambda e: fired.append(e))

    await coordinator._async_update_data()
    await coordinator._async_update_data()
    failing = False
    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert len(coordinator.delivered) == 1
    assert fired == []


async def test_a_failed_fetch_does_not_forget_an_unknown_parcel(hass):
    """Its delivery must still fire when a request failed in between."""
    entry = _entry_with(
        [{CONF_TRACKING_CODE: ACTIVE_CODE}, {CONF_TRACKING_CODE: DELIVERED_CODE}]
    )
    entry.add_to_hass(hass)
    client = AsyncMock()
    step = "unknown"

    async def _get(code):
        if code == ACTIVE_CODE:
            return active_sample(code)
        if step == "unknown":
            return None
        if step == "failing":
            raise ExampleCarrierApiError("HTTP 500")
        return delivered_sample(code)

    client.async_get_parcel.side_effect = _get
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    fired = []
    for suffix in ("parcel_registered", "parcel_status_changed", "parcel_delivered"):
        hass.bus.async_listen(f"{DOMAIN}_{suffix}", lambda e: fired.append(e))

    await coordinator._async_update_data()
    step = "failing"
    await coordinator._async_update_data()
    step = "delivered"
    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert len(coordinator.delivered) == 1
    assert [event.event_type for event in fired] == [f"{DOMAIN}_parcel_delivered"]


async def test_fires_registered_event_for_new_parcel(hass):
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.return_value = active_sample(ACTIVE_CODE)
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    events = []
    hass.bus.async_listen(f"{DOMAIN}_parcel_registered", lambda e: events.append(e))

    await coordinator._async_update_data()  # first refresh: suppressed

    hass.config_entries.async_update_entry(
        entry,
        options={
            **entry.options,
            CONF_PARCELS: [
                {CONF_TRACKING_CODE: ACTIVE_CODE},
                {CONF_TRACKING_CODE: OTHER_CODE},
            ],
        },
    )
    client.async_get_parcel.side_effect = lambda code: active_sample(code)
    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data["barcode"] == OTHER_CODE


async def test_fires_delivery_time_changed_event(hass):
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    events = []
    hass.bus.async_listen(
        f"{DOMAIN}_parcel_delivery_time_changed", lambda e: events.append(e)
    )

    client.async_get_parcel.return_value = active_sample()
    await coordinator._async_update_data()  # first refresh: suppressed

    moved = active_sample()
    moved["estimatedDelivery"] = {
        "from": "2026-04-29T16:00:00Z",
        "to": "2026-04-29T18:00:00Z",
    }
    client.async_get_parcel.return_value = moved
    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data["old_planned_from"] == "2026-04-29T13:00:00Z"
    assert events[0].data["new_planned_from"] == "2026-04-29T16:00:00Z"


async def test_losing_the_eta_is_silent(hass):
    """value -> null just means the carrier lost the window; not worth an alert."""
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    events = []
    hass.bus.async_listen(
        f"{DOMAIN}_parcel_delivery_time_changed", lambda e: events.append(e)
    )

    client.async_get_parcel.return_value = active_sample()
    await coordinator._async_update_data()

    dropped = active_sample()
    dropped["estimatedDelivery"] = {"from": None, "to": None}
    client.async_get_parcel.return_value = dropped
    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert events == []


async def test_a_parcel_the_delivered_list_leaves_out_still_fires_delivered(hass):
    """The retention option limits the delivered sensor, never the events."""
    entry = _entry_with(
        [{CONF_TRACKING_CODE: ACTIVE_CODE}, {CONF_TRACKING_CODE: OTHER_CODE}]
    )
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_DELIVERED_FILTER_AMOUNT: 1}
    )
    client = AsyncMock()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    delivered = []
    hass.bus.async_listen(f"{DOMAIN}_parcel_delivered", lambda e: delivered.append(e))

    client.async_get_parcel.side_effect = lambda code: active_sample(code)
    await coordinator._async_update_data()

    older = delivered_sample(ACTIVE_CODE)
    newer = delivered_sample(OTHER_CODE)
    newer["deliveredAt"] = "2026-04-30T13:12:42Z"
    client.async_get_parcel.side_effect = lambda code: (
        older if code == ACTIVE_CODE else newer
    )
    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert sorted(event.data["barcode"] for event in delivered) == sorted(
        [ACTIVE_CODE, OTHER_CODE]
    )
    assert [parcel["barcode"] for parcel in coordinator.delivered] == [OTHER_CODE]


# ---------------------------------------------------------------------------
# contents overlay
# ---------------------------------------------------------------------------


def _carrier_text(raw: dict, **kwargs) -> dict:
    parcel = normalize_parcel(raw, **kwargs)
    parcel["contents"] = "Carrier text"
    return parcel


async def test_user_contents_overlays_the_carrier_value(hass):
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.return_value = active_sample()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    with patch(f"{COORDINATOR}.normalize_parcel", side_effect=_carrier_text):
        data = await coordinator._async_update_data()
        assert data[0]["contents"] == "Carrier text"

        coordinator.contents_store.async_set(ACTIVE_CODE, "Running shoes")
        data = await coordinator._async_update_data()
        assert data[0]["contents"] == "Running shoes"

        coordinator.contents_store.async_set(ACTIVE_CODE, None)
        data = await coordinator._async_update_data()
        assert data[0]["contents"] == "Carrier text"


async def test_user_contents_is_keyed_on_the_requested_code(hass):
    """A response carrying another number still finds the value stored for the code."""
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.return_value = active_sample("EXAMPLE000777")
    coordinator = ExampleCarrierCoordinator(hass, client, entry)
    coordinator.contents_store.async_set(ACTIVE_CODE, "Running shoes")

    data = await coordinator._async_update_data()

    assert data[0]["barcode"] == "EXAMPLE000777"
    assert data[0]["contents"] == "Running shoes"


async def test_user_contents_reaches_the_delivered_list_and_events(hass):
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    coordinator = ExampleCarrierCoordinator(hass, client, entry)
    coordinator.contents_store.async_set(ACTIVE_CODE, "Running shoes")
    delivered = []
    hass.bus.async_listen(f"{DOMAIN}_parcel_delivered", lambda e: delivered.append(e))

    client.async_get_parcel.return_value = active_sample(ACTIVE_CODE)
    await coordinator._async_update_data()
    client.async_get_parcel.return_value = delivered_sample(ACTIVE_CODE)
    await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert coordinator.delivered[0]["contents"] == "Running shoes"
    assert delivered[0].data["contents"] == "Running shoes"


async def test_unknown_fields_are_reported_and_kept_for_diagnostics(hass, caplog):
    entry = _entry_with([{CONF_TRACKING_CODE: ACTIVE_CODE}])
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.async_get_parcel.return_value = {**active_sample(), "brandNew": 1}
    coordinator = ExampleCarrierCoordinator(hass, client, entry)

    data = await coordinator._async_update_data()

    assert "brandNew" in caplog.text
    assert "brandNew" not in data[0]["extra"]
    assert coordinator.payloads[0]["brandNew"] == 1
