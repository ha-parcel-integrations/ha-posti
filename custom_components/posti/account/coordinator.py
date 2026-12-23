"""Coordinator for the OmaPosti account-inbox source.

One batched inbox read per cycle — there is no per-parcel fetch to skip, so
polling never suspends and ``delivered_codes`` stays empty by design.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from ..const import (
    CONF_INCLUDE_HISTORY,
    DEFAULT_INCLUDE_HISTORY,
    DOMAIN,
    MID_INTERVAL_MINUTES,
    ParcelStatus,
)
from ..contents import ContentsStore, normalize_code
from ..events import (
    fire_incoming_change_events,
    fire_outgoing_change_events,
    snapshot_delivery_times,
    snapshot_states,
)
from ..tracking.parcels import apply_delivered_filter, sort_parcels_by_ts
from .client import PostiAccountClient
from .errors import PostiAccountApiError, PostiAccountReauthRequired
from .parcels import is_incoming, normalize_account_parcel

_LOGGER = logging.getLogger(__name__)


class PostiAccountCoordinator(DataUpdateCoordinator[list[dict]]):
    """Refresh the full OmaPosti inbox at a fixed cadence."""

    config_entry: ConfigEntry

    def __init__(
        self, hass: HomeAssistant, client: PostiAccountClient, entry: ConfigEntry
    ) -> None:
        """Initialise a continuously-polled account inbox coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} account",
            update_interval=timedelta(minutes=MID_INTERVAL_MINUTES),
        )
        self._client = client
        self.contents_store = ContentsStore(hass, entry.entry_id)
        # Every code this entry lists, outgoing and delivered ones included:
        # update_contents asks which entry a code belongs to.
        self.known_codes: frozenset[str] = frozenset()
        self.delivered: list[dict] = []
        self.outgoing: list[dict] = []
        self.outgoing_delivered: list[dict] = []
        # None on the first refresh deliberately suppresses historical events.
        self._known_state: dict[str, ParcelStatus] | None = None
        self._known_delivery_times: dict[str, tuple[str | None, str | None]] | None = (
            None
        )
        self._known_outgoing_state: dict[str, ParcelStatus] | None = None
        self._cached_device_id: str | None = None
        self.last_success_time: datetime | None = None
        # Fixed cadence — an account inbox is one batched call with nothing
        # to tier on, unlike the per-parcel tracking coordinator.
        self._current_tier_minutes: int | None = MID_INTERVAL_MINUTES

    def _apply_contents(self, parcel: dict) -> dict:
        """Put the user's own contents text over the carrier's, when there is one."""
        user_value = self.contents_store.get(parcel["barcode"] or "")
        if user_value is not None:
            parcel["contents"] = user_value
        return parcel

    @callback
    def async_reapply_contents(self) -> None:
        """Re-read the contents store into the published parcels, without a poll.

        Publishes new dicts: Home Assistant's current states hold the old ones,
        so changing those in place would look like no change at all.
        """

        def reapplied(parcels: list[dict]) -> list[dict]:
            return [self._apply_contents({**p, "contents": None}) for p in parcels]

        self.data = reapplied(self.data or [])
        self.delivered = reapplied(self.delivered)
        self.outgoing = reapplied(self.outgoing)
        self.outgoing_delivered = reapplied(self.outgoing_delivered)
        self.async_update_listeners()

    @property
    def current_tier_minutes(self) -> int | None:
        """Fixed account-polling cadence (diagnostics only)."""
        return self._current_tier_minutes

    @property
    def delivered_codes(self) -> set[str]:
        """Account polls are batched; nothing is ever skipped from the fetch."""
        return set()

    def _device_id(self) -> str | None:
        """Resolve (and cache) this entry's device id for event payloads."""
        if self._cached_device_id is not None:
            return self._cached_device_id
        registry = dr.async_get(self.hass)
        device = next(
            iter(
                dr.async_entries_for_config_entry(registry, self.config_entry.entry_id)
            ),
            None,
        )
        if device is not None:
            self._cached_device_id = device.id
        return self._cached_device_id

    @property
    def _include_history(self) -> bool:
        """Whether the opt-in per-parcel history option is enabled."""
        return bool(
            self.config_entry.options.get(CONF_INCLUDE_HISTORY, DEFAULT_INCLUDE_HISTORY)
        )

    async def _async_update_data(self) -> list[dict]:
        """Fetch the account inbox and split into active vs delivered."""
        try:
            shipments = await self._client.async_get_shipments()
        except PostiAccountReauthRequired as err:
            raise ConfigEntryAuthFailed(
                "OmaPosti sign-in expired; please sign in again"
            ) from err
        except PostiAccountApiError as err:
            raise UpdateFailed("Unable to update the OmaPosti account inbox") from err

        include_history = self._include_history
        incoming_parcels: list[dict] = []
        outgoing_parcels: list[dict] = []
        for raw in shipments:
            parcel = self._apply_contents(
                normalize_account_parcel(raw, include_history=include_history)
            )
            (incoming_parcels if is_incoming(raw) else outgoing_parcels).append(parcel)
        self.known_codes = frozenset(
            normalize_code(parcel["barcode"])
            for parcel in (*incoming_parcels, *outgoing_parcels)
            if parcel["barcode"]
        )

        active = [parcel for parcel in incoming_parcels if not parcel["delivered"]]
        delivered = [parcel for parcel in incoming_parcels if parcel["delivered"]]
        sent_active = [parcel for parcel in outgoing_parcels if not parcel["delivered"]]
        sent_delivered = [parcel for parcel in outgoing_parcels if parcel["delivered"]]

        delivered_sorted = sort_parcels_by_ts(
            delivered, "delivered_at", descending=True
        )
        self.delivered = apply_delivered_filter(delivered_sorted, self.config_entry)
        outgoing_delivered_sorted = sort_parcels_by_ts(
            sent_delivered, "delivered_at", descending=True
        )
        self.outgoing_delivered = apply_delivered_filter(
            outgoing_delivered_sorted, self.config_entry
        )
        normalized_active = sort_parcels_by_ts(active, "planned_from")
        self.outgoing = sort_parcels_by_ts(sent_active, "planned_from")

        # Events and remembered state cover every parcel; the retention option
        # only limits what the delivered sensor shows.
        incoming = normalized_active + delivered_sorted
        outgoing = self.outgoing + outgoing_delivered_sorted
        device_id = self._device_id()
        fire_incoming_change_events(
            self.hass,
            incoming,
            self._known_state,
            self._known_delivery_times,
            device_id,
        )
        fire_outgoing_change_events(
            self.hass, outgoing, self._known_outgoing_state, device_id
        )
        self._known_state = snapshot_states(incoming)
        self._known_delivery_times = snapshot_delivery_times(incoming)
        self._known_outgoing_state = snapshot_states(outgoing)

        self.last_success_time = datetime.now(UTC)
        return normalized_active
