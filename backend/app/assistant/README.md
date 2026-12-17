# Assistant: API key and model

The assistant (the witch or wizard in the sidebar) sends questions to an AI model. Without a key and a model it stays visible and tells users that it is not set up. What it does, and what it sends, is described in [Asking the assistant](../../../docs/user-facing/docs/user-guide/assistant.md).

## 1. Get a key

[OpenRouter](https://openrouter.ai) is the default provider: one key gives access to models of many vendors.

1. Create an account and add credit.
2. Create a key on https://openrouter.ai/keys and give it a credit limit. The portal limits questions per user, not what you spend in total.

Use a separate key for each environment, so you can revoke one without breaking the others.

## 2. Choose a model

The model has to support `tools` and `tool_choice`. On https://openrouter.ai/models you can filter on both under supported parameters. Copy the name exactly, including the vendor: `openai/gpt-5.4-mini`.

`openai/gpt-5.4-mini` is the model we have evaluated, see [evals/assistant/results](../../evals/assistant/results). Evaluate another model before you switch to it, see [below](#4-evaluate-a-model).

To use a provider directly, also set `ASSISTANT_BASE_URL` and spell the model the way that provider does. It needs an OpenAI-compatible chat completions API. For OpenAI:

```dotenv
ASSISTANT_BASE_URL=https://api.openai.com/v1
ASSISTANT_MODEL=gpt-5.4-mini
```

After you change the model or the provider, every user has to agree to the privacy notice again.

## 3. Set them

```dotenv
ASSISTANT_API_KEY=<your key>
ASSISTANT_MODEL=openai/gpt-5.4-mini
```

| How you run the portal           | Where to put them                                                                                                                       | Then                       |
|----------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|----------------------------|
| `docker compose up`              | `.env` in the root of the repository                                                                                                    | Run `docker compose up -d` |
| Backend directly, from `backend` | `backend/.env`                                                                                                                          | Restart the backend        |
| Helm                             | `assistant.api_key` and `assistant.model`, see [Installation](../../../docs/user-facing/docs/developer-guide/installation.md#assistant) | Upgrade the release        |

Both `.env` files are ignored by git. Never put the key in `.env.docker` or `example.env`: those are committed.

All other settings, such as the number of questions per hour, are listed in [Installation](../../../docs/user-facing/docs/developer-guide/installation.md#assistant).

## 4. Evaluate a model

`evals/assistant/score.py` asks the questions in `evals/assistant/questions.json` and lets a model judge the answers. It calls the AI provider, so it costs money. Run it against a portal with the sample data and OIDC off:

1. Start the portal with the model you want to test and `ASSISTANT_QUESTIONS_PER_HOUR=1000`.
2. Put the same `ASSISTANT_*` settings in `backend/.env`, because the judge uses them too.
3. Run it from `backend`:

   ```bash
   poetry run python -m evals.assistant.score http://localhost:5050 evals/assistant/results/<date>-<model>.json
   ```

## When it doesn't work

| What you see                               | Likely cause                                                                                                                            |
|--------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| The assistant is not set up on this portal | The key or the model is empty in the running backend. Recreate the container or restart the backend after changing `.env`.              |
| The assistant could not reach its model    | Wrong key, no credit, a misspelled model, or a model without tool support. The backend log line `Model provider failed` has the reason. |
| The assistant took too long                | The model is too slow. Choose a faster one, or raise `ASSISTANT_TIMEOUT_SECONDS`.                                                       |
