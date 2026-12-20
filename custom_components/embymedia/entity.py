"""Base entity for Emby integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_PREFIX_DEVICE_NAMES,
    DEFAULT_PREFIX_DEVICE_NAMES,
    DOMAIN,
)

if TYPE_CHECKING:
    from .coordinator import EmbyDataUpdateCoordinator
    from .models import EmbySession

# Home Assistant replaced DeviceInfo's `via_device` (an identifier tuple) with
# `via_device_id` (the parent device's registry id). `via_device` still works
# but is reported as deprecated and stops working in HA 2027.8.0, while
# `via_device_id` is rejected outright by older versions - device info keys are
# passed straight through to `async_get_or_create` as keyword arguments. Detect
# which one this Home Assistant understands so the integration keeps working on
# the minimum supported version (2025.11.3) as well as current releases.
_SUPPORTS_VIA_DEVICE_ID = "via_device_id" in DeviceInfo.__annotations__


class EmbyEntity(CoordinatorEntity["EmbyDataUpdateCoordinator"]):
    """Base class for Emby entities.

    Provides common functionality including:
    - Device info generation
    - Unique ID management
    - Availability based on session presence
    - Session data access

    Attributes:
        _device_id: The stable device identifier.
    """

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EmbyDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize the entity.

        Args:
            coordinator: The data update coordinator.
            device_id: The stable device identifier for this entity.
        """
        super().__init__(coordinator)
        self._device_id = device_id

    @property
    def session(self) -> EmbySession | None:
        """Return the current session data.

        Returns:
            The session if available, None otherwise.
        """
        result: EmbySession | None = self.coordinator.get_session(self._device_id)
        return result

    @property
    def available(self) -> bool:
        """Return True if entity is available.

        Entity is available when:
        - Coordinator has data
        - Session exists in coordinator data
        """
        return self.coordinator.last_update_success and self.session is not None

    @property
    def device_info(self) -> DeviceInfo:
        """Return device information.

        Phase 11: Uses _get_device_name to support optional 'Emby' prefix.

        Returns:
            DeviceInfo for device registry.
        """
        session = self.session
        device_name = self._get_device_name()

        # Every field is passed to the constructor. Since HA 2026.12 DeviceInfo
        # is a dataclass and setting it like a dict afterwards is deprecated;
        # on older versions it is a TypedDict, i.e. a plain dict. Building the
        # keyword arguments first and constructing once works on both.
        fields: dict[str, Any] = {
            "identifiers": {(DOMAIN, self._device_id)},
            "name": device_name,
            "manufacturer": "Emby",
        }
        if session is not None:
            fields["model"] = session.client_name
            fields["sw_version"] = session.app_version

        fields.update(self._via_device_fields())
        return DeviceInfo(**fields)

    def _via_device_fields(self) -> dict[str, Any]:
        """Return the device info fields linking this device to the server.

        Uses `via_device_id` where Home Assistant supports it and falls back
        to the deprecated `via_device` identifier tuple on older versions.
        Nothing is returned when the server device id is not known yet, which
        leaves the device unlinked rather than failing to register it.

        Returns:
            The server link field, or an empty dict.
        """
        if not _SUPPORTS_VIA_DEVICE_ID:
            return {"via_device": (DOMAIN, self.coordinator.server_id)}

        server_device_id = self.coordinator.server_device_id
        if server_device_id is not None:
            return {"via_device_id": server_device_id}
        return {}

    @property
    def unique_id(self) -> str:
        """Return unique ID for the entity.

        Uses device_id which persists across session reconnections.
        """
        return f"{self.coordinator.server_id}_{self._device_id}"

    def _get_device_name(self) -> str:
        """Get device name with optional 'Emby' prefix.

        The media_player, notify and remote entities for a client all attach
        to one device, so the prefix is a single setting for that device
        rather than a per-platform one.

        Returns:
            Device name with or without 'Emby' prefix based on user setting.
        """
        use_prefix: bool = self.coordinator.config_entry.options.get(
            CONF_PREFIX_DEVICE_NAMES, DEFAULT_PREFIX_DEVICE_NAMES
        )

        session = self.session
        if session is not None and session.device_name.strip():
            device_name = session.device_name
        else:
            # Fallback to short device ID, also used when the client reports
            # no device name (missing, null, empty or blank) so the entity is
            # not called "Emby " or "Emby None"
            device_name = f"Client {self._device_id[:8]}"

        if use_prefix:
            return f"Emby {device_name}"
        return device_name


__all__ = ["EmbyEntity"]
