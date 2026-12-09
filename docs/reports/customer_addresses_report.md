# Customer Addresses (ship-to / bill-to)

> **Status:** 🔬 Built 2026-12-09, awaiting first run · **Category:** Sales · **Runs:** rides the Sales Orders pipeline, prod 1 PM / 6 PM / 11 PM probe + 4 AM full (`PlexOps.etl_schedule`), test nightly

## What this tells you

Every address Plex holds for every customer, one row per address, with its type. Use it to list a customer's ship-to addresses, find its billing address, or export all ship-tos.

**The type is five yes/no columns, not one.** Plex marks each address as Ship To, Bill To, Remit To, Quote To and/or Sold To, and one address can be several at once. Most customers have one "Bill To + Remit To" address and one or more "Ship To + Quote To" addresses. A customer with a single address has it as both ship-to and bill-to. So:

- **Ship-to addresses:** filter `is_ship_to = TRUE`.
- **Billing address:** filter `is_bill_to = TRUE` (most customers have one; a few have two).
- `address_types` spells the same flags out ("Ship To, Quote To") for reading. Filter on the yes/no columns, not on this text.

## Where it fits

Asked for by Jennilyn on 2026-12-09 ("the ship-to addresses for the customers… which type it is").

## How it's built (high level)

Plex's customer address list (`Common_v_Customer_Address`) joined to the customer (code, name, status) and to the country list. A ship-to that invoices to a specific bill-to shows that bill-to's code in `bill_to_address_code`.

- **Pipeline:** `reports/sales_orders.yaml` → `customer_addresses_report`
- **SQL:** `reports/sql/customer_addresses_view.sql`

## Columns

| Column | Meaning |
|---|---|
| `customer_code`, `customer_name`, `customer_status` | The customer |
| `address_code`, `address_name` | The address's code and name in Plex |
| `is_ship_to`, `is_bill_to`, `is_remit_to`, `is_quote_to`, `is_sold_to` | The address's types (TRUE/FALSE) |
| `address_types` | The same types as text |
| `address`, `city`, `state`, `zip`, `county`, `country` | The address |
| `phone`, `email`, `shipping_instructions` | Contact details and the instructions that pre-fill an order's Special Instructions |
| `is_residential`, `address_active` | Plex flags |
| `bill_to_address_code` | The bill-to this address invoices to, if set |
| `customer_no`, `customer_address_no`, `last_updated` | Plex keys and last change |

## Flags and open questions

- Inactive addresses and inactive customers are included; filter `address_active` / `customer_status` if you want only live ones.
- Sample counts above come from 60 random active customers read from Plex's API on 2026-12-09, before the first run.

## More detail

`reports/sql/customer_addresses_view.sql` header comment.
