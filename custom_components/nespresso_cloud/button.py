"""Maintenance button entities for the Nespresso Cloud integration.

Buttons start rinsing / descaling / emptying cycles, exit a
maintenance-ready mode back to Ready (goToReady), or prevent sleep
while the machine is already awake (keepAlive) through the Nespresso
cloud API (machine must be online over Wi-Fi). None of these wakes
the machine from standby, and they do not brew coffee. Physical prep
is still required: capsule ejected, container under the outlet,
descaling solution for descaling.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NespressoCloudEntry
from .coordinator import NespressoCoordinator
from .entity import NespressoCloudEntity
from .lib import NespressoError
from .lib.api import machine_status_label

_LOGGER = logging.getLogger(__name__)

# The official app only sends goToReady from these maintenance-ready
# states, to exit back to Ready. Pressing it while already Ready (or
# in any other state) returns a server 400, so gate it locally.
GO_TO_READY_FROM_STATUSES = frozenset(
    {"descaling_ready", "cleaning_ready", "emptying_ready"}
)


@dataclass(frozen=True, kw_only=True)
class NespressoButtonDescription(ButtonEntityDescription):
    """Button description carrying the cloud command name."""

    command: str


BUTTON_DESCRIPTIONS: tuple[NespressoButtonDescription, ...] = (
    NespressoButtonDescription(
        key="rinsing",
        translation_key="rinsing",
        command="rinsing",
        icon="mdi:water-sync",
    ),
    NespressoButtonDescription(
        key="descaling",
        translation_key="descaling",
        command="descaling",
        icon="mdi:flask-outline",
    ),
    NespressoButtonDescription(
        key="emptying",
        translation_key="emptying",
        command="emptying",
        icon="mdi:water-off-outline",
    ),
    NespressoButtonDescription(
        key="go_to_ready",
        translation_key="go_to_ready",
        command="goToReady",
        icon="mdi:coffee-maker-check-outline",
    ),
    NespressoButtonDescription(
        key="keep_alive",
        translation_key="keep_alive",
        command="keepAlive",
        icon="mdi:timer-outline",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NespressoCloudEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up maintenance buttons for each machine on the account."""
    coordinator = entry.runtime_data
    machines = coordinator.data.machines if coordinator.data else {}
    async_add_entities(
        NespressoMaintenanceButton(coordinator, machine_id, desc)
        for machine_id in machines
        for desc in BUTTON_DESCRIPTIONS
    )


class NespressoMaintenanceButton(NespressoCloudEntity, ButtonEntity):
    """Button that starts one maintenance cycle on a machine.

    Availability follows the base entity (coordinator snapshot exists),
    not machine-online state: a Vertuo drops Wi-Fi in standby and
    presence can be stale, so gating on it could make buttons
    permanently unavailable. If the machine is offline the cloud
    call fails and HA shows the error.
    """

    entity_description: NespressoButtonDescription

    def __init__(
        self,
        coordinator: NespressoCoordinator,
        machine_id: str,
        description: NespressoButtonDescription,
    ) -> None:
        """Initialize the button."""
        super().__init__(coordinator, machine_id, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        """Start the maintenance command."""
        command = self.entity_description.command
        if command == "goToReady":
            snap = self._snapshot
            label = (
                machine_status_label(snap.status.reported.machine_status)
                if snap is not None and snap.status is not None
                else None
            )
            if label not in GO_TO_READY_FROM_STATUSES:
                current = label.replace("_", " ") if label else "unknown/offline"
                raise HomeAssistantError(
                    "Exit Maintenance (Go to Ready) only exits "
                    "descaling/cleaning/emptying-ready mode back to Ready; "
                    f"the machine is currently {current}, so there is "
                    "nothing to exit. It does not wake the machine from "
                    "standby."
                )
        try:
            result = await self.coordinator.async_send_command(
                self._machine_id, command
            )
        except NespressoError as err:
            hint = (
                "Check the machine is on, online, capsule ejected and "
                "a container is under the outlet."
                if command in ("rinsing", "descaling", "emptying")
                else "Check the machine is plugged in and online over Wi-Fi."
            )
            raise HomeAssistantError(
                f"Nespresso {command} failed: {err}. {hint}"
            ) from err
        _LOGGER.info(
            "Started Nespresso %s (reqId=%s status=%s)",
            command,
            result.get("reqId"),
            result.get("status"),
        )
        # Poll soon so state reflects the running cycle.
        await self.coordinator.async_request_refresh()
