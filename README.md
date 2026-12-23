# Nespresso Cloud, Home Assistant integration

Home Assistant integration for the Nespresso Vertuo line over Nespresso's
cloud API. No Bluetooth pairing, no broker to run.

For local BLE control, see [renaudallard/homeassistant_nespresso_smart](https://github.com/renaudallard/homeassistant_nespresso_smart).

## Status

Fork of [piitaya/ha-nespresso-cloud](https://github.com/piitaya/ha-nespresso-cloud) adding maintenance buttons (rinsing, descaling, emptying) plus Exit Maintenance (Go to Ready) (goToReady) and Keep Alive (keepAlive) buttons via the Nespresso cloud API. Unofficial, not affiliated with Nespresso. Original integration by piitaya; licence preserved.

> **Exit Maintenance (Go to Ready)** only exits descaling/cleaning/emptying-ready mode back to Ready, matching the official app; pressing it while already Ready does nothing (the button checks state first instead of sending a command the server would reject). **Keep Alive** prevents sleep while the machine is already awake. Neither button wakes the machine from standby.

> **Test rinsing first**: plain water, capsule ejected, container under the outlet, and stay present. Descaling needs descaling solution in the tank and a large container. Buttons only start the cycle; physical prep is still required.

Status sensors as upstream. Tested against a Vertuo Lattissima. The other Vertuo
models should work; the API surface is the same across the line.

## Maintenance controls

Maintenance only — this integration cannot brew coffee remotely. The
cloud API has no remote-brew endpoint for the Vertuo line; pressing the
machine lever remains a required hardware safety step.

Per machine, five button entities are provided. Machine must be on,
online over Wi-Fi, and physically prepared before pressing any of them.
A cloud-accepted command is not proof the cycle ran — watch machine
state and stay present for first use.

| Button | What it does | Preparation |
| --- | --- | --- |
| Rinsing | Starts rinsing cycle | Plain water, capsule ejected, large container under outlet |
| Descaling | Starts descaling cycle | Descaling solution in tank per Nespresso instructions, large container under outlet |
| Emptying | Starts emptying cycle | Container under outlet, follow machine emptying procedure |
| Exit Maintenance (Go to Ready) | Exits descaling/cleaning/emptying-ready mode back to Ready only | Only works from a maintenance-ready state; pressing it while already Ready is refused locally with an explanation. It does not wake the machine from standby |
| Keep Alive | Resets auto-off timer while machine is already on and connected | Machine must already be awake and online. It cannot wake the machine from standby/offline |

Recommended: put these buttons behind a confirmation in your dashboard
so a stray tap cannot start a cycle.

Test rinsing first, with plain water and a container under the outlet,
before relying on descaling or emptying from Home Assistant.

## Supported machines

The Vertuo line. This matches what the official Nespresso Smart app
supports.

| Model              | Milk frother | Tested |
| ------------------ | ------------ | ------ |
| Vertuo Next        | no           |        |
| Vertuo Pop         | no           |        |
| Vertuo Pop+        | no           |        |
| Vertuo Up          | no           |        |
| Vertuo Creatista   | yes          |        |
| Vertuo Lattissima  | yes          | ✓      |

The Original line (Prodigio, Expert, Lattissima Original, etc.) is not
supported. Those machines use a different protocol that does not go
through this cloud backend.

## Entities

Per machine:

| Entity        | Type          | Description                                              |
| ------------- | ------------- | -------------------------------------------------------- |
| Machine state | sensor (enum) | Primary state (`ready`, `brewing`, `descaling`, …)       |
| Milk unit     | sensor (enum) | Milk frother state on 1+1 models (Lattissima, Creatista) |

Diagnostic:

| Entity             | Type          | Description                                  |
| ------------------ | ------------- | -------------------------------------------- |
| Error              | sensor (enum) | Current error labelled (`lever_open`, …)     |
| Last seen          | sensor (time) | Last cloud ping timestamp                    |
| Connected          | binary sensor | Cloud connectivity                           |
| Water tank empty   | binary sensor |                                              |
| Descaling required | binary sensor |                                              |
| Old capsule        | binary sensor |                                              |
| Error code         | sensor (int)  | Raw error code, disabled by default          |
| Error origin       | sensor (enum) | Error subsystem, disabled by default         |

Firmware version is exposed as the device's `sw_version` on the device
page, not as a separate entity.

When a machine goes to standby, it disconnects from the cloud. Until
it's back online:

- `Machine state` is `off`, `Milk unit` is `offline`, `Error` is
  `none`, `Old capsule` and `Connected` are off.
- `Water tank empty` and `Descaling required` are unavailable: they
  can change, or stay true, while the machine is off.
- `Last seen` shows when the machine was last online.

## Install

Recommended via HACS:

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=qunh&repository=ha-nespresso-cloud&category=integration)

Then restart Home Assistant and add the integration:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=nespresso_cloud)

Or manually: copy `custom_components/nespresso_cloud/` into your HA
`custom_components/`, restart, then **Settings → Devices & Services →
Add Integration → "Nespresso Cloud"**.

Follow the on-screen instructions (see "Authentication" below).

## Authentication

Setup uses a one-time browser bridge to your existing nespresso.com
session. Your password is never entered in Home Assistant.

1. Open `https://www.nespresso.com` in a browser and log in.
2. Open DevTools (F12) and switch to the Console tab.
3. Paste the snippet shown in the integration dialog, then press Enter.
4. A `prompt` dialog appears with an `authorization_code`. Copy it.
5. Paste it back into the HA dialog.

HA stores the resulting refresh token and rotates it on each call. If
it ever gets revoked (for example because you logged out everywhere),
HA triggers a reauth that replays the same browser flow.

## Polling

The integration polls the cloud on an adaptive schedule: every few
seconds while a machine is heating or brewing, every 30 seconds while
it is on but idle, and once a minute while it is offline. Offline polls
are a single lightweight request, and firmware info and the machine
list are cached and refreshed at most once a day, so an idle account
stays light.

### Cut polling with a smart plug

If the machine sits on a power-metering smart plug, you can stop
polling entirely while it is offline and let the plug wake it. Turn on
**Settings → Devices & Services → Nespresso Cloud → Configure → "Stop
polling while the machine is offline"**.

With the option on, an offline machine is never polled, so it takes an
automation to refresh the integration when the machine starts drawing
power. Polling resumes on its own while the machine is online, and that
is what catches it going back offline, so the `Connected` sensor stays
correct without any downward trigger.

Example automation, on the plug's power sensor rising above 1 W:

```yaml
alias: Nespresso - wake polling on power
triggers:
  - trigger: numeric_state
    entity_id: sensor.coffee_machine_plug_power
    above: 1
conditions:
  - condition: state
    entity_id: binary_sensor.coffee_machine_connected
    state: "off"
actions:
  - repeat:
      count: 4
      sequence:
        - delay: "00:00:15"
        - action: homeassistant.update_entity
          target:
            entity_id: binary_sensor.coffee_machine_connected
mode: single
```

The `update_entity` calls force a refresh; the first one that sees the
machine online switches the integration into fast polling for a couple
of minutes, enough to follow the brew. The repeats cover the lag
between the machine drawing power and actually reaching the cloud. The
`Connected` sensor being `off` in the condition keeps the automation
from re-firing mid-session.

## Limitations

- **Maintenance only, no remote brewing**. Rinsing, descaling,
  emptying, Exit Maintenance and Keep Alive are wired up (see above).
  `cupCustomization` and `waterHardness` commands are not wired up.
- **Water hardness** can be set through the cloud API but its current
  value is not cloud-readable. Even with the setter wired, the
  integration cannot display the value the machine currently has stored
  unless you set it through HA at least once.
- **No "brew now"**. The cloud API has no remote-brew endpoint on the
  Vertuo line. Pressing the machine's lever is required as a hardware
  safety step.

## Development

A standalone debug script lives at `scripts/debug.py`. It uses the same
library code as the integration, drives it against your real account,
and renders a live Rich-powered TUI with machine state, presence, and a
diff log of every field change. Read-only, no HA needed.

```bash
uv venv
uv pip install -r requirements_dev.txt
.venv/bin/python scripts/debug.py
```

On Windows, run the script with `.venv\Scripts\python.exe scripts\debug.py`
instead.

On first run it walks you through the same browser bootstrap as the HA
config flow, then writes the refresh token to a local `.env` file that
subsequent runs reuse.

## License

[MIT](LICENSE).

## Disclaimer

Unofficial integration, not affiliated with Nespresso. The cloud API
surface is undocumented and may change without notice. Use at your own
risk.
