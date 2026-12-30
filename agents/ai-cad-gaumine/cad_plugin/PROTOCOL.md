# Gaumine.CadBridge IPC Protocol V0 (Read-Only L0)

- **Protocol Version:** `"1.0"`
- **Transport:** Windows Named Pipe `\\.\pipe\gaumine-cad-v1-<pid>-<session_id>`
- **Security:** `PipeOptions.CurrentUserOnly` + `PipeSecurity` ACL restricted strictly to current Windows user SID. No TCP/HTTP ports opened.
- **Discovery file:** `%LOCALAPPDATA%\Gaumine\bridge-session-<pid>.json` (contains `pipe_name`, `session_id`, `process_id`, `acad_version`, `protocol_version`, `read_only: true`). Supports multiple simultaneous AutoCAD processes.
- **Framing:** UTF-8 JSON-RPC 2.0, **1 JSON object per line (`\n`)**, max payload `10 MB`.

## Allowed Methods (L0 Read-Only Allowlist)
1. `cad.ping` — Handshake returning `session_id`, `document_id`, `process_id`, `acad_version`, `read_only: true`.
2. `cad.get_drawing_state` — Returns `drawing_name`, `active_layer`, `insunits`, `unit_name`, `unit_status`, `layers[]`, `block_names[]`, `modelspace_count`, `selection_count`.
3. `cad.count_blocks` — Counts top-level `BlockReference` entities in ModelSpace (matching COM rules).
   - **Dynamic blocks:** Resolved via `DynamicBlockTableRecord.Name` (equivalent to COM `EffectiveName`). Anonymous `*U...` names that resolve to a real name are counted under that real name.
   - **Internal/anonymous blocks:** Names starting with `*` are skipped.
   - **Xrefs:** Skipped by default (`BlockTableRecord.IsFromExternalReference`).
   - **Nested blocks:** Not double-counted (ModelSpace top-level `INSERT`s only).
   - **Filter:** Case-insensitive substring match on block name; sorted by `(-count, name)`.
4. `cad.sum_lengths_by_layer` — Sums raw drawing-unit lengths of `Line`, `Polyline` (`LWPOLYLINE`), and `Polyline2d` (`POLYLINE`) in ModelSpace grouped by layer.
   - **Units:** Preserves raw `total_length`, `insunits`, `unit_name`, and `unit_status` (`KNOWN` vs `UNKNOWN`).
   - **`UNKNOWN` units (`INSUNITS = 0` or unrecognized):** Strictly never assumed to be `mm`. Python's `sum_lengths_by_layer_mm()` and `strict_units=True` raise `UnitUnknownError`.
   - **Known `LengthSummary` limitation:** Existing `app/cad_bridge/base.py::LengthSummary(layer, entity_count, total_length)` does not carry unit fields; callers must inspect `adapter.last_unit_info` or use `sum_lengths_by_layer_mm()`.

## Document Identity Rules
- Each open `Document` instance receives a **unique UUID `document_id` per open lifetime** via `ConditionalWeakTable<Document, DocumentIdentity>`.
- Closing and reopening the **same file path** produces a **new `document_id`** → stale requests are rejected with `DOC_MISMATCH`.
- Switching tabs produces `DOC_MISMATCH`.
- Unsaved drawings (`Drawing1.dwg`) work seamlessly with their unique `document_id`.
- `Save As` updates `drawing_name` while preserving the live open instance tracking (or invalidates stale path-bound expectations if re-checked).
- When no drawing is open → returns `NO_ACTIVE_DOCUMENT` (`-32014`).
- When AutoCAD has an active command (`CMDACTIVE > 0`) → returns `ACAD_BUSY` (`-32020`).

## Error Codes
| RPC Code | String Code | Meaning |
|---:|---|---|
| `-32700` | `MALFORMED_JSON` | Invalid UTF-8 or JSON |
| `-32600` | `INVALID_REQUEST` | Missing `jsonrpc: "2.0"` or `method` |
| `-32010` | `READ_ONLY_V0` | Method outside L0 allowlist |
| `-32011` | `PROTOCOL_MISMATCH` | `protocol_version != "1.0"` |
| `-32012` | `SESSION_MISMATCH` | Wrong/stale AutoCAD session |
| `-32013` | `DOC_MISMATCH` | Active drawing changed |
| `-32014` | `NO_ACTIVE_DOCUMENT` | No open drawing |
| `-32020` | `ACAD_BUSY` | AutoCAD command active |
| `-32021` | `PAYLOAD_TOO_LARGE` | Exceeds 10 MB |
