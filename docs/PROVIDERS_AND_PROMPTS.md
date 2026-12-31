# Providers and prompts

## Providers

| Adapter | For | Checked with |
|---|---|---|
| `mock` | Tests and development. Models `text-1`, `no-usage`, `error`, `timeout`, `invalid` | Itself |
| `openai_compatible` | Local servers such as Ollama or vLLM | Hand-written answers; **no real server yet** |
| `anthropic` | Messages API format, to prove neutrality | Hand-written answers; **no real call** |

A model exists only if its adapter is enabled and lists it. Addresses must be on this machine: cloud calls are not
approved. With Ollama, for example: `WAI_PROVIDERS='["mock","openai_compatible"]'`,
`WAI_OPENAI_COMPATIBLE_BASE_URL=http://127.0.0.1:11434/v1`, `WAI_OPENAI_COMPATIBLE_MODELS='["<model>"]'`.

A new adapter: implement `Provider` from `gateway/domain.py` in `gateway/providers/`, raise only `ProviderError`, report
only usage that the provider sent, add it to `ProviderName`, the settings and `main._providers`, and add it to the
shared tests in `tests/unit/test_providers.py`. The timeout, the concurrency limit and the check of the answer are in
the gateway.

## Prompts

`src/wanger_ai/catalog/prompts/<id>/<version>.toml`, listed with a SHA-256 in `index.toml`. A version is never edited:
add the next one, add its checksum, run the evaluation, then change `current`. A wrong checksum, version or variable
stops the start. Values are inserted once and as text, but a model can still follow instructions inside them.

## Evaluation

`src/wanger_ai/catalog/evaluations/*.toml`: synthetic cases with `contains`, `excludes` and `max_characters`. Against the
mock this checks the machinery, not quality.
