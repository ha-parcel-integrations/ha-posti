# Posti Parcel Tracker

<!-- ha-marketplace:exclude-start -->
[![Release](https://img.shields.io/github/v/release/ha-parcel-integrations/ha-posti.svg)](https://github.com/ha-parcel-integrations/ha-posti/releases)
[![Downloads](https://img.shields.io/github/downloads/ha-parcel-integrations/ha-posti/total.svg)](https://github.com/ha-parcel-integrations/ha-posti/releases)
[![Marketplace](https://img.shields.io/badge/Marketplace-Default-41BDF5.svg)](https://hacs.xyz)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
<!-- ha-marketplace:exclude-end -->

> 📦 Part of [**ha-parcel-integrations**](https://ha-parcel-integrations.github.io/), a family of package-tracking integrations for Home Assistant that all publish the same parcel format, statuses and events, so they plug into cross-carrier automations and the optional [Parcel Aggregator](https://github.com/ha-parcel-integrations/ha-parcel-aggregator). Browse the other carriers on the website.
>
> 💬 Questions or feedback? Join the discussion on the [Home Assistant community](https://community.home-assistant.io/t/packages-postnl-dhl-nl-dpd-and-gls-parcel-integration/112433/).

A custom Home Assistant integration that tracks your [Posti](https://www.posti.fi/) (Finland) parcels and packages, either by tracking code or through your OmaPosti account. Choose one source when you add the integration:

- **Tracking codes** — no account needed, just the tracking code from your shipping confirmation or missed-delivery card.
- **OmaPosti account** — sign in once with your bank or Mobiilivarmenne and every parcel in your account is discovered automatically. Not yet tried on a real account — see the [open questions](https://github.com/ha-parcel-integrations/ha-posti/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22) if you can help confirm it.

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Options](#options)
- [Dynamic polling](#dynamic-polling)
- [Removal](#removal)
- [Sensors](#sensors)
- [Parcel status reference](#parcel-status-reference)
- [Events](#events)
- [Services](#services)
- [Examples](#examples)
- [Debugging](#debugging)
- [Troubleshooting](#troubleshooting)
- [Related integrations](#related-integrations)
- [Disclaimer](#disclaimer)
- [Contributing](#contributing)
- [License](#license)

## Features

- Two independent sources: keyless tracking codes, or an OmaPosti account inbox
- Per-parcel sensor with the canonical status (`registered` / `in_transit` / `out_for_delivery` / `delivered` / …) and the carrier's own status text
- Summary sensors: incoming parcels, next delivery, en route to pickup point, awaiting pickup, recently delivered parcels
- Read-only **Deliveries** calendar
- `posti.track_parcel` / `posti.untrack_parcel` services on a tracking-code hub, so a dashboard button can add a parcel
- Events + device triggers for no-code automations (parcel registered, status changed, delivered, delivery time changed)
- Opt-in per-parcel status history
- Manual refresh button and a diagnostic last-update sensor

## Requirements

- Home Assistant 2025.12 or newer
- Either a Posti parcel and its tracking code (from the shipping confirmation email or the missed-delivery card), or an OmaPosti account (you sign in with your bank or Mobiilivarmenne)

<!-- ha-marketplace:exclude-start -->
## Installation

### Marketplace (recommended)

1. Open the Marketplace and search for **Posti**.
2. Install it.
3. Restart Home Assistant.

Or click the button below to open it directly in the Marketplace:

[![Open your Home Assistant instance and open a repository inside the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ha-parcel-integrations&repository=ha-posti&category=integration)

### Manual

Copy `custom_components/posti` into your `config/custom_components/` folder and restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Configuration

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=posti)

Or set it up by hand: add the integration via **Settings → Devices & Services → Add Integration → Posti**, then choose a source:

- **Tracking codes** — the hub is created immediately, nothing to fill in. Add parcels afterwards via the integration's **Configure** dialog, the [`posti.track_parcel`](#services) service, or a [dashboard button](examples/dashboards/add_parcel_card.yaml).
- **OmaPosti account** — Posti no longer accepts a password, so you sign in with strong authentication. Pick your bank or Mobiilivarmenne, open the address Home Assistant shows in your own browser, authenticate, then copy the address your browser ends on and paste it back. Parcels are then discovered automatically, including the ones you sent.

  > **Security:** after the sign-in, Home Assistant registers itself as a trusted device of your OmaPosti account and keeps that device's key in the integration's stored data. The key renews the login without your bank, so anyone who can read your Home Assistant configuration or its backups can use your OmaPosti account the same way. It does not give access to your bank. Remove the device under the account's devices in the OmaPosti app to revoke it; removing the integration does this for you.

You can add both a tracking-code hub and one or more OmaPosti accounts side by side — they are entirely independent.

## Options

Open **Configure** on the integration entry. A tracking-code hub gets both sections; an OmaPosti account entry gets **Settings** only (there is no manual parcel list on an account).

| Section | Option | Default | Description |
|---|---|---|---|
| Parcels *(tracking-code hub only)* | Add / remove | — | Manage the tracked tracking codes. Changes apply immediately, no restart. |
| Settings | Delivered parcels: filter by / amount | last 7 days | How long delivered parcels stay visible on the delivered sensor. |
| Settings | Include status history | off | Adds a `history` attribute per parcel with each status update. |

## Dynamic polling

Polling isn't a setting here — the integration adjusts its own cadence:

- **Tracking-code hub** — the same status-driven schedule as the rest of the suite: quiet hours (00:00–06:00 local, with two catch-up anchors), a hot 15-minute tier while a parcel is out for delivery, a normal 45-minute tier otherwise, and a full stop once every tracked parcel is delivered (or nothing is tracked). A small, fixed per-hub offset avoids every install polling at the same second.
- **OmaPosti account** — one batched read of your whole account every 45 minutes, at a fixed cadence. There is no confirmed delivery-window field on this route to key a "hot" tier off, and the account never fully stops polling (a new parcel can appear at any time).

## Removal

Standard HA removal applies: **Settings → Devices & Services → Posti → ⋮ → Delete**. Deleting an OmaPosti account entry also removes the Home Assistant device from your OmaPosti account; if that fails, a warning names the entry and you can remove the device in the OmaPosti app.

## Sensors

| Entity | Description |
|---|---|
| `sensor.posti_incoming_parcels` | Number of active tracked parcels, full list under the `parcels` attribute |
| `sensor.posti_parcel_<code>` | One per tracked parcel; state is the canonical status, attributes carry the full normalised parcel |
| `sensor.posti_next_delivery` | Earliest expected delivery moment across active parcels whose delivery time has not passed *(empty until Posti reports a delivery time — see [Troubleshooting](#troubleshooting))* |
| `sensor.posti_en_route_to_pickup_point` | Parcels heading for a pickup point that have not arrived yet |
| `sensor.posti_awaiting_pickup` | Parcels waiting for collection at a pickup point (needs a `status.main` Posti has not shown on a tracking code yet, so effectively the OmaPosti account) |
| `sensor.posti_delivered_parcels` | Recently delivered parcels (see the retention option) |
| `sensor.posti_outgoing_parcels` | Active parcels you sent, full list under the `parcels` attribute (OmaPosti account only) |
| `sensor.posti_outgoing_delivered_parcels` | Recently delivered parcels you sent (OmaPosti account only) |
| `calendar.posti_deliveries` | Read-only calendar of expected deliveries, no extra API calls |
| `sensor.posti_last_successful_update` | Diagnostic: when Posti was last polled successfully |

A delivered parcel moves from its per-parcel sensor to the delivered sensor automatically.

## Parcel status reference

The `status` field is the carrier-agnostic enum shared by the whole integration family. Not every status is reachable from every source — see the notes below.

| Status | Meaning | Tracking codes | OmaPosti account |
|---|---|---|---|
| `registered` | Announced, not yet handed over | — | `ORDER_RECEIVED`, `WAITING` |
| `in_transit` | In the sorting network | — | `RECEIVED`, `IN_TRANSPORT` |
| `out_for_delivery` | With the courier today | — | `IN_DELIVERY` |
| `at_pickup_point` | Waiting for you at a pickup location | — | `READY_FOR_PICKUP` |
| `delivered` | Delivered | `DELIVERED` | `DELIVERED` |
| `returning` | Going back to the sender | `RETURN_DELIVERED` | `RETURN_DELIVERED`, other `RETURN_*` of a parcel you received |
| `problem` | Posti reports an exception | — | — |
| `unknown` | Not yet scanned, or a status we have not mapped yet | any other `status.main` | any other `status.main` |

The tracking-code route has two confirmed mappings (`DELIVERED`, and `RETURN_DELIVERED` for a parcel returned to its sender, which shows as `returning` and is not counted as delivered) — every other public status literal reports `unknown` until a real parcel confirms it (see [Disclaimer](#disclaimer)). Its history entries do get a canonical status per event, mapped from Posti's English event text, and a parcel that waited at a pickup point shows that point's name as `pickup_point`. The OmaPosti account reads the same `status.main` field; only the two confirmed literals above have been seen on a real parcel, and the rest of its map is provisional. A parcel you sent is listed as outgoing, and as incoming while it comes back to you. The carrier's own text is always available as `raw_status`.

## Events

The integration fires these on the event bus (also available as device triggers on the Posti device):

| Event | When |
|---|---|
| `posti_parcel_registered` | A new parcel appears in the active list |
| `posti_parcel_status_changed` | A parcel's canonical status changes (`old_status` / `new_status` in the payload), except the final hop to delivered |
| `posti_parcel_delivered` | A parcel is delivered |
| `posti_outgoing_parcel_status_changed` | A parcel you sent changes status (`old_status` / `new_status`); account only |
| `posti_outgoing_parcel_delivered` | A parcel you sent is delivered; account only |
| `posti_parcel_delivery_time_changed` | The expected delivery window changes *(neither source currently populates a delivery window, so this does not fire yet)* |

Every payload is the full normalised parcel plus the hub's `device_id`. Events are suppressed on the first refresh after start-up.

## Services

| Service | Fields | Description |
|---|---|---|
| `posti.track_parcel` | `tracking_code`, `contents` (optional) | Start tracking a parcel, optionally noting what is in it (tracking-code hub only) |
| `posti.untrack_parcel` | `tracking_code` | Stop tracking a parcel (tracking-code hub only) |
| `posti.update_contents` | `tracking_code`, `contents`, `config_entry_id` (optional) | Set what is in a parcel, tracked or not; an empty `contents` clears it. It goes to every account or hub that lists the code; name one with `config_entry_id` (needed for a code none lists yet). |

`track_parcel` and `untrack_parcel` are not registered while only an OmaPosti account entry is set up — its parcels come from the account inbox, not a manual list. `update_contents` works with any set-up entry.

The `contents` text you set titles the parcel's calendar event and shows on the next-delivery sensor.

## Examples

Ready-to-paste automations and dashboard snippets live in [`examples/`](examples/), including tracking a new parcel straight from a dashboard.

### Community Lovelace cards

Third-party cards that work with this integration's sensors:

- [jonisnet/ha-parcel-card](https://github.com/jonisnet/ha-parcel-card)
- [klaptafel/ha-package-tracker-card](https://github.com/klaptafel/ha-package-tracker-card)

## Debugging

```yaml
logger:
  logs:
    custom_components.posti: debug
```

## Troubleshooting

- **A parcel shows `unknown`** — on the tracking-code route this is normal until Posti's public tracker maps that particular status; on an OmaPosti account it means that shipment phase hasn't been confirmed yet. Either way it will resolve itself once the parcel reaches a confirmed status (`delivered`, at least).
- **A status logs "Unrecognised Posti … status"** — please [open an issue](https://github.com/ha-parcel-integrations/ha-posti/issues/new?template=unrecognised_status.yml) with the logged line so the mapping can be extended.
- **`next_delivery` is empty** — this is not a bug. `delivery.time` is the only delivery-time field Posti has, and it has only ever been seen empty on a real parcel, so no delivery window is claimed until one shows up. A lone time runs to the end of that day (Finnish time); the window is dropped again at the pickup point, on return and on delivery. `delivered_at` is derived from the newest tracking-code event, only once a parcel is delivered.
- **OmaPosti sign-in fails, or stops working after a while** — the account source relies on the OmaPosti sign-in rather than a published API; if Posti changes that sign-in this can break until the integration is updated. A refused renewal, or a device you removed in the OmaPosti app, triggers Home Assistant's reauthentication flow — sign in again with your bank. An account set up before Posti dropped passwords needs this once.

## Related integrations

This integration is part of [**ha-parcel-integrations**](https://ha-parcel-integrations.github.io/) — a family of
parcel-carrier integrations that all publish the same canonical parcel format,
statuses and events.

- [**Parcel Aggregator**](https://github.com/ha-parcel-integrations/ha-parcel-aggregator) rolls every installed carrier
  up into one set of sensors.
- Browse [the organisation](https://ha-parcel-integrations.github.io/) for the current list of supported carriers.

## Disclaimer

This is an independent, community-built project. It is not affiliated with, endorsed by, sponsored by, or supported by Posti, Home Assistant, or any other third party referenced in this project. Please don't contact Posti for support with this integration.

All third-party trademarks, trade names, product names, logos, and other brand assets are the property of their respective owners. References to them are solely to identify the relevant carrier or service and do not imply affiliation, sponsorship, or endorsement. Nothing in this project grants or implies any licence or right to use third-party brand assets.

This integration may rely on public, unofficial, or undocumented carrier interfaces, accessed with your own account or tracking code where required. These may change or be withdrawn without notice and may be subject to Posti's terms. Data is sent only to Posti's own services; this project operates no servers of its own. You are responsible for ensuring that your use complies with applicable law and those terms. Use is at your own risk; see the [licence](LICENSE) for warranty limitations.

This integration uses the same public tracking endpoint as the Posti consumer website, and the OmaPosti account option signs in with Posti's strong authentication and renews its login as a trusted device.

## Contributing

Pull requests and issues are welcome. Please open an issue before
submitting a large change.

## License

[MIT](LICENSE)
