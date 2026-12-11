# `User.properties` OpenAPI schema does not match what `/api/user` returns

> **Filed 2026-12-10:** [Hyland/OpenArch#16](https://github.com/Hyland/OpenArch/issues/16)

## Summary
`UserDTO.properties` is a `Map<String, Serializable>`, and the file-based user
store fills it from the users file's `attributes`, which are `Map<String, String>`.
`/api/user` therefore returns flat string values, but the published OpenAPI
schema (`/v3/api-docs`) declares each value as an `object`. Clients generated
from the spec fail to decode any user that has attributes.

## Observed (OpenArch 1.0.952, openarch-cli 0.15.0)
- `GET /api/user?name=sam` →
  `[{"username":"sam", ..., "properties":{"studioPersona":"Sales rep"}}]`
- `components.schemas.User.properties.properties` →
  `{"type":"object","additionalProperties":{"type":"object"}}`
- `openarch api ping` as that user (and the MCP `api_ping` tool) fails:
  `json: cannot unmarshal string into Go struct field .0.properties.studioPersona of type map[string]interface {}`
- The stock `openarch-users.yml` has the same problem for `testuser`
  (`attributes: {YOJ, empId, favouriteColor}`).

## Expected behaviour
The schema describes the values the server sends (string or any scalar), or the
server nests attributes so they match the schema. The CLI client is then
regenerated.

## Workaround in Studio
The persona label is a top-level `studioPersona` key on the user entry rather than
an attribute. OpenArch ignores unknown keys, so the key never reaches `/api/user`.
