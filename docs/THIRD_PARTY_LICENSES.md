# Third-party dependencies and licences

cyrrus core has **zero runtime dependencies** — `dependencies = []` in
`pyproject.toml`. Everything below is optional, pulled only when the user
installs an extra. Licences verified against installed package metadata on
2026-12-29 where marked; unverified rows are flagged and must be checked
before any commercial relicensing.

## Optional extras

| Extra | Package | Licence | Verified |
|---|---|---|---|
| `embeddings` | fastembed | Apache-2.0 | yes (0.9.1 metadata) |
| `embeddings` | numpy | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | yes (2.5.5 metadata) |
| `facts-onnx` | onnxruntime | MIT | yes (1.32.0 metadata) |
| `facts-onnx` | gliner2-onnx | **unverified** — confirm before relicensing | no |
| `facts-onnx` | numpy | (as above) | yes |
| `facts-torch` | gliner | **unverified** — confirm before relicensing | no |
| `pdf` | pypdf | BSD-3-Clause (upstream states BSD; confirm at pin time) | no |
| `dev` (tests only, not shipped behaviour) | pytest | MIT | yes (9.2.0 metadata) |
| `dev` | pytest-asyncio | Apache-2.0 | yes (1.4.1 metadata) |

## Notes

- All listed licences are permissive and compatible with AGPL-3.0 distribution
  and with future dual-licensing — **except** the two rows marked unverified,
  which must be confirmed (and their dependency trees checked) before any
  commercial licence is offered.
- `fastembed`/`onnxruntime` pull additional transitive deps (tokenizers,
  onnx, etc.) at install time; a full `pip-licenses` run against a
  `cyrrus[embeddings,facts-onnx]` environment is the release-gate check.
- Bundled web assets in `cyrrus/web/` are first-party (no vendored
  third-party JS/CSS as of this writing).
