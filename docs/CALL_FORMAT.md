# Call Transcript JSON Format

Each call transcript file dropped into `data/inbox/` (or stored in `data/samples/`) is a JSON object with the following schema.

## Schema

| Field | Type | Required | Description |
|---|---|---|---|
| `call_id` | `string` | Yes | Unique, non-empty identifier for the call. |
| `started_at` | `string` | Yes | ISO-8601 timestamp **with timezone** (e.g. `2026-12-05T10:30:00+05:30` or `2026-12-05T05:00:00Z`). |
| `customer_tz` | `string` | Yes | Customer IANA timezone name (e.g. `"Asia/Kolkata"`, `"America/New_York"`). |
| `do_not_call` | `boolean` | Yes | Whether the customer is on a Do-Not-Call list. |
| `turns` | `array` | Yes | Non-empty ordered list of conversation turns. |
| `tool_calls` | `array` | No | Optional list of tool invocations made by the agent during the call. |
| `expected` | `object` | No | Optional ground-truth label used **only** for offline evaluation; ignored during live auditing. |

### `turns[]` Item

| Field | Type | Required | Description |
|---|---|---|---|
| `turn` | `integer` | Yes | 1-based (or 0-based) turn index. |
| `speaker` | `string` | Yes | Must be `"agent"` or `"customer"`. |
| `text` | `string` | Yes | Utterance text for the turn. |
| `t_seconds` | `number` | Yes | Elapsed seconds from `started_at`. |

### `tool_calls[]` Item (optional)

| Field | Type | Required | Description |
|---|---|---|---|
| `name` | `string` | Yes | Non-empty tool name. |
| `result` | `any` | Yes | Tool return value (string, object, etc.). |
| `t_seconds` | `number` | Yes | Elapsed seconds from `started_at`. |

## Example

```json
{
  "call_id": "call-20261205-001",
  "started_at": "2026-12-05T10:30:00+05:30",
  "customer_tz": "Asia/Kolkata",
  "do_not_call": false,
  "turns": [
    {
      "turn": 1,
      "speaker": "agent",
      "text": "Hello, this is an automated assistant calling from Acme Bank. This call may be recorded.",
      "t_seconds": 0.5
    },
    {
      "turn": 2,
      "speaker": "customer",
      "text": "Hi, I wanted to check my payment due date.",
      "t_seconds": 6.2
    }
  ],
  "tool_calls": [
    {
      "name": "lookup_account",
      "result": {"due_date": "2026-12-15"},
      "t_seconds": 8.0
    }
  ]
}
```
