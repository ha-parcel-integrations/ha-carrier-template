# Example Carrier Parcel Tracker

<!-- ha-marketplace:exclude-start -->
[![Release](https://img.shields.io/github/v/release/ha-parcel-integrations/ha-example-carrier.svg)](https://github.com/ha-parcel-integrations/ha-example-carrier/releases)
[![Downloads](https://img.shields.io/github/downloads/ha-parcel-integrations/ha-example-carrier/total.svg)](https://github.com/ha-parcel-integrations/ha-example-carrier/releases)
[![Marketplace](https://img.shields.io/badge/Marketplace-Custom-41BDF5.svg)](https://hacs.xyz)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
<!-- ha-marketplace:exclude-end -->

> 📦 Part of [**ha-parcel-integrations**](https://ha-parcel-integrations.github.io/), a family of package-tracking integrations for Home Assistant that all publish the same parcel format, statuses and events, so they plug into cross-carrier automations and the optional [Parcel Aggregator](https://github.com/ha-parcel-integrations/ha-parcel-aggregator). Browse the other carriers on the website.
>
> 💬 Questions or feedback? Join the discussion on the [Home Assistant community](https://community.home-assistant.io/t/packages-postnl-dhl-nl-dpd-and-gls-parcel-integration/112433/).

<!-- TODO(carrier): rewrite this paragraph, the Requirements and the Disclaimer for the real carrier — country, what a user needs, and whether an account is involved. -->

<!-- >>> variant: auth-none -->
A custom Home Assistant integration that tracks your [Example Carrier](https://example-carrier.test) parcels. No account is needed — you enter the tracking code yourself, just like on the Example Carrier website.
<!-- <<< variant: auth-none -->
<!-- >>> variant: auth-credentials -->
A custom Home Assistant integration that tracks your [Example Carrier](https://example-carrier.test) parcels. Sign in with your own Example Carrier account and every parcel it already knows about is imported automatically.
<!-- <<< variant: auth-credentials -->
<!-- >>> variant: auth-byo-key -->
A custom Home Assistant integration that tracks your [Example Carrier](https://example-carrier.test) parcels through Example Carrier's official tracking API. Bring your own developer API key — you enter the tracking code yourself, just like the account-less variant.
<!-- <<< variant: auth-byo-key -->

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Options](#options)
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

<!-- >>> variant: auth-none -->
- Track any number of Example Carrier parcels by tracking code — no account needed
<!-- <<< variant: auth-none -->
<!-- >>> variant: auth-credentials -->
- Auto-imports every parcel your Example Carrier account already knows about — no per-parcel setup
<!-- <<< variant: auth-credentials -->
<!-- >>> variant: auth-byo-key -->
- Track any number of Example Carrier parcels by tracking code, through Example Carrier's official tracking API — bring your own developer key
<!-- <<< variant: auth-byo-key -->
- Per-parcel sensor with the canonical status (`registered` / `in_transit` / `out_for_delivery` / `delivered` / …), the carrier's own status text, the expected delivery window and a tracking deep-link
- Summary sensors: incoming parcels, next delivery, recently delivered parcels
- Read-only **Deliveries** calendar with the expected delivery windows
- `example_carrier.track_parcel` / `example_carrier.untrack_parcel` services, so a dashboard button can add a parcel
- A `contents` field on every parcel, set in your own words with the `example_carrier.update_contents` service; a change shows at once, without contacting the carrier
- Events + device triggers for no-code automations (parcel registered, status changed, delivered, delivery time changed)
- Opt-in per-parcel status history
- Manual refresh button and a diagnostic last-update sensor

## Requirements

- Home Assistant 2025.12 or newer
<!-- >>> variant: auth-none -->
- An Example Carrier parcel and its tracking code (from the shipping
  confirmation email or the missed-delivery card) — no account needed
<!-- <<< variant: auth-none -->
<!-- >>> variant: auth-credentials -->
- An Example Carrier account (the same one you use on the Example Carrier
  website or app)
<!-- <<< variant: auth-credentials -->
<!-- >>> variant: auth-byo-key -->
- Your own Example Carrier developer API key ([register here](https://example-carrier.test)) and an
  Example Carrier tracking code — no consumer account needed
<!-- <<< variant: auth-byo-key -->

<!-- ha-marketplace:exclude-start -->
## Installation

### Marketplace (recommended)

Click the button below to open this repository in the Marketplace, then install **Example Carrier**:

[![Open your Home Assistant instance and open a repository inside the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ha-parcel-integrations&repository=ha-example-carrier&category=integration)

Or add it by hand: in the Marketplace, choose the three-dot menu → **Custom repositories**, add `https://github.com/ha-parcel-integrations/ha-example-carrier` as an **Integration** and install **Example Carrier**.

Restart Home Assistant if it asks you to.

### Manual

Copy `custom_components/example_carrier` into your `config/custom_components/` folder and restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Configuration

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=example_carrier)

<!-- >>> variant: auth-none -->
Add the integration via **Settings → Devices & Services → Add Integration → Example Carrier**. There is nothing to fill in: the hub is created immediately (Example Carrier tracking needs no account).
<!-- <<< variant: auth-none -->
<!-- >>> variant: auth-credentials -->
Add the integration via **Settings → Devices & Services → Add Integration → Example Carrier** and sign in with your Example Carrier account email and password.
<!-- <<< variant: auth-credentials -->
<!-- >>> variant: auth-byo-key -->
Add the integration via **Settings → Devices & Services → Add Integration → Example Carrier** and enter your own Example Carrier developer API key.
<!-- <<< variant: auth-byo-key -->

Then add parcels via the integration's **Configure** dialog, the [`example_carrier.track_parcel`](#services) service, or a [dashboard button](examples/dashboards/add_parcel_card.yaml). The tracking code is on your shipping confirmation email or the missed-delivery card.

## Options

Open **Configure** on the integration entry:

| Section | Option | Default | Description |
|---|---|---|---|
| Parcels | Add / remove | — | Manage the tracked tracking codes. Changes apply immediately, no restart. |
| Delivered parcels | Filter by / amount | last 7 days | How long delivered parcels stay visible on the delivered sensor. |
| Parcel history | Include status history | off | Adds a `history` attribute per parcel with each status update. |

Polling isn't one of these settings: the integration polls on a dynamic,
status-driven schedule with nothing to configure.

## Dynamic polling

Polling isn't a setting here — the integration adjusts its own cadence to
what your tracked parcels are actually doing:

- **Quiet hours** — no polling between 00:00–06:00 local time, aside from one
  catch-up check at each end of that window (around midnight and around 6
  AM), so an overnight update is never missed.
- **Hot (every 15 minutes)** — while any tracked parcel is out for delivery
  today, starting an hour before its delivery window opens (or immediately if
  no window is known yet).
- **Normal (every 45 minutes)** — for anything else still on its way.
<!-- >>> variant: auth-none -->
- **Fully paused** — once every tracked parcel has been delivered, or nothing
  is tracked at all, polling stops until you add a parcel back (adding one
  always triggers an immediate check, regardless of the pause).
<!-- <<< variant: auth-none -->
<!-- >>> variant: auth-byo-key -->
- **Fully paused** — once every tracked parcel has been delivered, or nothing
  is tracked at all, polling stops until you add a parcel back (adding one
  always triggers an immediate check, regardless of the pause).
<!-- <<< variant: auth-byo-key -->
<!-- >>> variant: auth-credentials -->
- **Never fully stops** — with nothing hot or in transit, polling keeps
  running at the normal cadence, since that's also how a new shipment on your
  account gets discovered.
<!-- <<< variant: auth-credentials -->
- A small, fixed per-hub offset is added on top, so not every Example Carrier
  hub out there polls at exactly the same second.

<!-- TODO(carrier): if this carrier's polling diverges from the schedule above (e.g. no delivery window at all, so it always falls into the hot-tier fallback), say so explicitly here — see AGENTS.md's "Dynamic polling" section for this carrier's specifics. -->

## Removal

Standard HA removal applies: **Settings → Devices & Services → Example Carrier → ⋮ → Delete**. Nothing is stored on Example Carrier's side.

## Sensors

| Entity | Description |
|---|---|
| `sensor.example_carrier_incoming_parcels` | Number of active tracked parcels, full list under the `parcels` attribute |
| `sensor.example_carrier_parcel_<code>` | One per tracked parcel; state is the canonical status, attributes carry the full normalised parcel |
| `sensor.example_carrier_next_delivery` | Earliest expected delivery moment across all active parcels |
| `sensor.example_carrier_en_route_to_pickup_point` | Incoming parcels on their way to a pickup point that have not arrived yet |
| `sensor.example_carrier_awaiting_pickup` | Incoming parcels that are ready to collect at a pickup point |
| `sensor.example_carrier_delivered_parcels` | Recently delivered parcels (see the retention option) |
| `calendar.example_carrier_deliveries` | Read-only calendar of expected deliveries, no extra API calls |
| `sensor.example_carrier_last_successful_update` | Diagnostic: when Example Carrier was last polled successfully |

A delivered parcel moves from its per-parcel sensor to the delivered sensor automatically.

## Parcel status reference

The `status` field is the carrier-agnostic enum shared by the whole integration family:

<!-- TODO(carrier): trim this table to the statuses this carrier can actually
     report — listing states that never occur just confuses users. -->

| Status | Meaning |
|---|---|
| `registered` | Announced / received by Example Carrier |
| `in_transit` | In the sorting network |
| `out_for_delivery` | With the courier today |
| `at_pickup_point` | Waiting for you at a pickup location |
| `delivered` | Delivered |
| `returning` | Going back to the sender |
| `problem` | Example Carrier reports an exception |
| `unknown` | Not yet scanned, or a status we have not mapped yet |

The carrier's own human-readable text is always available as `raw_status`.

The `extra` attribute holds the few other fields Example Carrier sends that can be useful; [API fields](docs/api-fields.md) lists every field and what we do with it.

## Events

The integration fires these on the event bus (also available as device triggers on the Example Carrier device):

| Event | When |
|---|---|
| `example_carrier_parcel_registered` | A new parcel appears in the active list |
| `example_carrier_parcel_status_changed` | A parcel's canonical status changes (`old_status` / `new_status` in the payload), except the final hop to delivered |
| `example_carrier_parcel_delivered` | A parcel is delivered |
| `example_carrier_parcel_delivery_time_changed` | The expected delivery window changes |

Every payload is the full normalised parcel plus the hub's `device_id`. Events are suppressed on the first refresh after start-up.

## Services

| Service | Fields | Description |
|---|---|---|
| `example_carrier.track_parcel` | `tracking_code`, `contents` (optional) | Start tracking a parcel, optionally noting what is in it |
| `example_carrier.untrack_parcel` | `tracking_code` | Stop tracking a parcel |
<!-- >>> variant: auth-none -->
| `example_carrier.update_contents` | `tracking_code`, `contents` | Set what is in a parcel, tracked or not; an empty `contents` clears it. |
<!-- <<< variant: auth-none -->
<!-- >>> variant: auth-byo-key -->
| `example_carrier.update_contents` | `tracking_code`, `contents` | Set what is in a parcel, tracked or not; an empty `contents` clears it. |
<!-- <<< variant: auth-byo-key -->
<!-- >>> variant: auth-credentials -->
| `example_carrier.update_contents` | `tracking_code`, `contents` | Set what is in a parcel, tracked or not; an empty `contents` clears it. With several accounts it goes to every account that lists the code; name one with the optional `config_entry_id` (needed for a code no account lists yet) |
<!-- <<< variant: auth-credentials -->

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
    custom_components.example_carrier: debug
```

## Troubleshooting

- **A parcel shows `unknown`** — Example Carrier has not scanned it yet (their API answers `not_found` until the first scan), or the code is wrong. It will pick up automatically once scanned.
- **A status logs "Unrecognised Example Carrier status"** — please [open an issue](https://github.com/ha-parcel-integrations/ha-example-carrier/issues/new?template=unrecognised_status.yml) with the logged line so the mapping can be extended.

## Related integrations

This integration is part of [**ha-parcel-integrations**](https://ha-parcel-integrations.github.io/) — a family of
parcel-carrier integrations that all publish the same canonical parcel format,
statuses and events.

- [**Parcel Aggregator**](https://github.com/ha-parcel-integrations/ha-parcel-aggregator) rolls every installed carrier
  up into one set of sensors.
- Browse [the organisation](https://ha-parcel-integrations.github.io/) for the current list of supported carriers.

## Disclaimer

This is an independent, community-built project. It is not affiliated with, endorsed by, sponsored by, or supported by Example Carrier, Home Assistant, or any other third party referenced in this project. Please don't contact Example Carrier for support with this integration.

All third-party trademarks, trade names, product names, logos, and other brand assets are the property of their respective owners. References to them are solely to identify the relevant carrier or service and do not imply affiliation, sponsorship, or endorsement. Nothing in this project grants or implies any licence or right to use third-party brand assets.

This integration may rely on public, unofficial, or undocumented carrier interfaces, accessed with your own account or API key where required. These may change or be withdrawn without notice and may be subject to Example Carrier's terms. Data is sent only to Example Carrier's own services or those of its group; this project operates no servers of its own. You are responsible for ensuring that your use complies with applicable law and those terms. Use is at your own risk; see the [licence](LICENSE) for warranty limitations.

<!-- >>> variant: auth-byo-key -->
This integration uses Example Carrier's official tracking API, through a developer API key you provide yourself.
<!-- <<< variant: auth-byo-key -->
<!-- >>> variant: auth-none -->
This integration uses the same public tracking endpoint as the Example Carrier consumer website.
<!-- <<< variant: auth-none -->
<!-- >>> variant: auth-credentials -->
This integration uses the same public tracking endpoint as the Example Carrier consumer website.
<!-- <<< variant: auth-credentials -->

## Contributing

Pull requests and issues are welcome. Please open an issue before
submitting a large change.

## License

[MIT](LICENSE)
