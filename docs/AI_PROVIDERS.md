# AI Provider Setup

The application supports multiple AI providers for transaction classification and insights. Switch providers by changing a single environment variable.

## Configuration

Set `BANK_ANALYZER_AI_PROVIDER` in your `.env` file to one of: `openai`, `gemini`, `ollama`.

### OpenAI (default)

```env
BANK_ANALYZER_AI_PROVIDER=openai
BANK_ANALYZER_OPENAI_API_KEY=sk-...
BANK_ANALYZER_OPENAI_BASE_URL=https://api.openai.com/v1
BANK_ANALYZER_OPENAI_MODEL=gpt-4o-mini
```

Any OpenAI-compatible endpoint works (e.g. Azure OpenAI, local proxies) — just change the base URL.

### Gemini (Google)

```env
BANK_ANALYZER_AI_PROVIDER=gemini
BANK_ANALYZER_GEMINI_API_KEY=AIza...
BANK_ANALYZER_GEMINI_MODEL=gemini-2.0-flash
```

Get an API key from [Google AI Studio](https://aistudio.google.com/apikey).

### Ollama (local)

```env
BANK_ANALYZER_AI_PROVIDER=ollama
BANK_ANALYZER_OLLAMA_BASE_URL=http://localhost:11434
BANK_ANALYZER_OLLAMA_MODEL=qwen2.5:7b
```

Requires [Ollama](https://ollama.com) running locally. Pull a model first:

```bash
ollama pull qwen2.5:7b
```

No API key required. Suitable for development and privacy-sensitive deployments.

## Notes

- Switching providers requires **only** changing `BANK_ANALYZER_AI_PROVIDER` (and the relevant key/URL).
- All providers return the same JSON structure — business logic is provider-agnostic.
- Existing caching, prompts, and response schemas are shared across all providers.
- If the configured provider fails to initialize (e.g. missing API key), the error is returned immediately with a clear message.
