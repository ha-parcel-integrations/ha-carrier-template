# API fields

<!-- TODO(carrier): replace the rows with the real response, in step with extra_fields.py. Field names only: no endpoints, sample responses or anything about signing in. -->

Every field we know of in the carrier's tracking response, what the integration
uses it for, and whether it is in a parcel's `extra` attribute.

`extra` holds useful details that have no attribute of their own, exactly as
the carrier sends them. A field the carrier leaves empty is not there. The other
fields are left out because the parcel's own attributes already carry them,
because they are personal, or because nobody has needed them yet.

A field the carrier adds later is left out too, and its name is logged once per
restart so it can be given a place here. Missing a field? Open an issue and say
what you want to use it for.

A type is *not confirmed* until we have seen the field in a real response.

## Top level

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `serviceType` | string, such as `HOME` | `service_type` | – | Tells what kind of delivery the sender chose |
| `trackingNumber` | string | – | `barcode`, `url` | Already in `barcode` |
| `statusCode` | string | – | `status` | Already in `status` |
| `statusText` | string | – | `raw_status` | Already in `raw_status` |
| `sender` | string | – | `sender` | Already in `sender` |
| `recipient` | string | – | `receiver` | Already in `receiver` |
| `deliveredAt` | ISO 8601 string | – | `delivered_at` | Already in `delivered_at` |
| `estimatedDelivery` | object: `from`, `to` | – | `planned_from`, `planned_to` | Already in the delivery window |
| `pickupPoint` | object: `name` | – | `pickup`, `pickup_point` | Already in `pickup_point` |
| `weightKg` | number, kilograms | – | `weight` | Already in `weight` |
| `dimensionsCm` | object: `length`, `width`, `height` | – | `dimensions` | Already in `dimensions` |

## `events`

A list of objects: every scan so far. `events.statusCode` means `statusCode` on
every entry. Turn on the parcel history option to get these as the `history`
attribute.

| Field | Type | In `extra` as | Used by the integration for | Why |
|---|---|---|---|---|
| `events.statusCode` | string | – | `history` | Already in `history` |
| `events.timestamp` | ISO 8601 string or integer, epoch milliseconds | – | `history` | Already in `history` |
| `events.description` | string | – | `history` | Already in `history` |
