import httpx

from app import metrics


class LLMError(Exception):
    pass


class LLMClient:
    """Cliente mínimo para APIs compatibles con OpenAI (chat/completions)."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 20.0, transport=None):
        self._http = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
            transport=transport,
        )
        self._model = model

    def complete(self, system: str, user: str) -> str:
        try:
            response = self._http.post(
                "chat/completions",
                json={
                    "model": self._model,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
            )
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"].strip()
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
            raise LLMError(str(exc)) from exc
        usage = data.get("usage") or {}
        metrics.LLM_TOKENS.labels("prompt").inc(usage.get("prompt_tokens", 0))
        metrics.LLM_TOKENS.labels("completion").inc(usage.get("completion_tokens", 0))
        return content
