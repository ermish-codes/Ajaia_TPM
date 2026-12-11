# Exceptions Cleaning Summary

## Record Counts
- Total records in: 5
- Total records out: 5

## Count by `event_type`
| event_type | count |
| --- | ---: |
| doc_mismatch | 2 |
| missed_pickup | 2 |
| carrier_substitution | 1 |

## Records requiring manual review
| exception_id | reason | what a human must confirm |
| --- | --- | --- |
| CPX-88213 | Timezone-less timestamp '2026-08-14 09:12:00' assumed UTC | Confirm event_ts '2026-08-14 09:12:00' was recorded in UTC (not local time). |
| CPX-88214 | Timezone-less timestamp '08/14/2026 09:45' assumed UTC | Confirm event_ts '08/14/2026 09:45' was recorded in UTC (not local time). |
| CPX-88215 | Inferred terminal ('T3' -> 'Terminal 3') | Confirm 'T3' refers to Terminal 3. |
| CPX-88216 | Missing carrier_code; Timezone-less timestamp '2026-08-14 11:47:00' assumed UTC | Supply verified 4-letter carrier code from dispatch/manifest records. Confirm event_ts '2026-08-14 11:47:00' was recorded in UTC (not local time). |
| CPX-88217 | Timezone-less timestamp '08/15/2026 08:02' assumed UTC | Confirm event_ts '08/15/2026 08:02' was recorded in UTC (not local time). |

## Data-Quality Note
All 5 flagged records out of 5 total records require verification before downstream SLA or carrier reporting: CPX-88213 (timezone-less timestamp '2026-08-14 09:12:00' assumed UTC); CPX-88214 (timezone-less timestamp '08/14/2026 09:45' assumed UTC); CPX-88215 (inferred terminal ('T3' -> 'Terminal 3')); CPX-88216 (missing carrier_code; Timezone-less timestamp '2026-08-14 11:47:00' assumed UTC); CPX-88217 (timezone-less timestamp '08/15/2026 08:02' assumed UTC).
