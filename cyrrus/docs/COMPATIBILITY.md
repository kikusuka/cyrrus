# Compatibility matrix (M4.3)

Cyrrus's gateway speaks the OpenAI-compatible surface: `GET /v1/models`,
`POST /v1/chat/completions` (including `stream: true` pass-through),
`GET /health`. Any app that lets you point an OpenAI-compatible client at
a custom base URL can use it — set the base URL to
`http://<host>:8787/v1` and any model id your provider serves.

**Verification levels used below:**

- **Live-tested** — the actual app was run against a Cyrrus gateway and a
  completion round-tripped (date and version recorded).
- **Protocol-verified** — `devtools/compat_probe.py` passes against the
  gateway (all three endpoints), and the app's official docs describe a
  custom OpenAI-compatible base URL. The app itself was *not* run in our
  environment; treat setup notes as a starting point, not a guarantee.

Run the probe any time to re-verify the gateway side:

```
python devtools/compat_probe.py --base-url http://127.0.0.1:8787
```

Apps we could not verify are deliberately not listed.

| App | Integration style | Setup | Verified |
|---|---|---|---|
| **aider** (CLI pair-programmer) | `--openai-api-base` flag or `AIDER_OPENAI_API_BASE` env | `aider --model openai/<model> --openai-api-base http://<host>:8787/v1 --openai-api-key <any-key>` | **Live-tested 2026-12-29**, v0.86.2 — request round-tripped through the gateway including SSE streaming; turn recorded in `/cyrrus/last` |
| **Open WebUI** | Settings → Admin → Connections → OpenAI API | Base URL `http://<host>:8787/v1`, any API key, pick the model | Protocol-verified; docs: docs.openwebui.com |
| **LibreChat** | `librechat.yaml` custom endpoint | `endpoints.custom` with `baseURL: http://<host>:8787/v1`, `apiKey`, `models` | Protocol-verified; docs: www.librechat.ai/docs |
| **LobeChat** | Settings → Language Model → OpenAI provider | Enable "API proxy"/custom address `http://<host>:8787/v1`, enter model id | Protocol-verified; docs: lobehub.com/docs |
| **NextChat** (ChatGPT-Next-Web) | Env vars | `OPENAI_API_BASE=http://<host>:8787/v1` (check current docs for the exact var name) | Protocol-verified; docs: docs.nextchat.dev |
| **Cline** (VS Code) | Provider: "OpenAI Compatible" | Base URL `http://<host>:8787/v1`, Model ID = your model, any API key | Protocol-verified; docs: docs.cline.bot |
| **Roo Code** (VS Code) | Provider: "OpenAI Compatible" | Same fields as Cline | Protocol-verified; docs: docs.roocode.com |
| **Continue** | `~/.continue/config.yaml` | `apiBase: http://<host>:8787/v1`, `apiKey`, `model` under an `openai`-compatible provider | Protocol-verified; docs: docs.continue.dev |
| **Open Interpreter** | CLI flag / profile | `--api_base http://<host>:8787/v1` with an OpenAI-compatible profile | Protocol-verified; docs: docs.openinterpreter.com |
| **TypingMind** | Settings → AI providers | Add provider → OpenAI-compatible → base URL + model | Protocol-verified; docs: typingmind.com |

## Notes

- **Model id**: pass whatever your upstream provider calls the model
  (e.g. `llama3.2`, `gpt-4o`). The gateway forwards it unchanged.
- **API key**: required by some apps even though Cyrrus may not check it —
  any non-empty string works unless `gateway.api_key_env` is set, in which
  case use the configured bearer key.
- **Streaming**: supported end-to-end (verified with aider). Apps that
  require streaming get SSE pass-through; non-streaming requests get a
  normal JSON completion.
- **Session isolation**: apps that send `X-Cyrrus-Session` (or
  `user`/`session_id` in the payload where supported) get per-user memory;
  otherwise everything lands in the default session.
- **Honest gap**: only aider has been exercised as a real app. The rest
  are protocol-compatible by construction but unverified in their own UI —
  if you test one, please report what happened so this table can be
  upgraded from "protocol-verified" to "live-tested".
