from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
    _env_path = Path(__file__).resolve().parent.parent.parent / ".env"
    load_dotenv(dotenv_path=_env_path, override=False)
except ImportError:
    pass  

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def load_llm_config() -> dict[str, Any]:
    from src.config.llm_config import get_llm_config
    return get_llm_config()


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    prompt_tokens: int   = 0
    output_tokens: int   = 0
    latency_ms: int      = 0
    from_cache: bool     = False

    def as_json(self) -> dict[str, Any]:
        try:
            return json.loads(self.text)
        except json.JSONDecodeError as e:
            import re
            m = re.search(r"```(?:json)?\s*([\s\S]+?)\s*```", self.text)
            if m:
                return json.loads(m.group(1))
            raise ValueError(f"LLM did not return valid JSON: {self.text[:200]}") from e


class LLMClient:

    def __init__(self, provider: str, config: dict[str, Any]) -> None:
        self.provider = provider
        self.config   = config
        self._provider_cfg = config.get("llm", {}).get(provider, {})


    @classmethod
    def from_config(cls) -> "LLMClient":
        cfg      = load_llm_config()
        provider = os.environ.get("LLM_PROVIDER") or cfg.get("llm", {}).get("provider", "stub")

        if provider == "openai":
            try:
                return OpenAIClient(provider, cfg)
            except (ImportError, EnvironmentError) as e:
                print(f"[LLMClient][WARN] Cannot use OpenAI ({e}). Falling back to stub.")
        return StubClient("stub", cfg)

    @classmethod
    def from_config_for_stage(cls, stage: str) -> "LLMClient":
        import copy
        cfg      = copy.deepcopy(load_llm_config())
        provider = os.environ.get("LLM_PROVIDER") or cfg.get("llm", {}).get("provider", "stub")

        stage_cfg = cfg.get("agents", {}).get(stage, {})
        if stage_cfg:
            if "openai" in cfg.get("llm", {}):
                cfg["llm"]["openai"] = {**cfg["llm"]["openai"], **stage_cfg}

        if provider == "openai":
            try:
                return OpenAIClient(provider, cfg)
            except (ImportError, EnvironmentError) as e:
                print(f"[LLMClient][WARN] Cannot use OpenAI for stage '{stage}' ({e}). Falling back to stub.")
        return StubClient("stub", cfg)

    def complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        response = self._complete(system_prompt, user_prompt)
        
        try:
            from src.utils.llm_logger import log_llm_call
            log_llm_call(
                provider=response.provider,
                model=response.model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_text=response.text,
                prompt_tokens=response.prompt_tokens,
                output_tokens=response.output_tokens,
                latency_ms=response.latency_ms
            )
        except Exception as e:
            print(f"[LLMClient][WARN] Failed to log LLM response: {e}")
            
        return response

    def _complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        raise NotImplementedError

    def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        return self.complete(system_prompt, user_prompt).as_json()


    def _with_retry(self, fn, *args, **kwargs) -> Any:
        attempts = int(self._provider_cfg.get("retry_attempts", 3))
        delay    = float(self._provider_cfg.get("retry_delay_seconds", 2))
        last_err: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                return fn(*args, **kwargs)
            except Exception as e:
                last_err = e
                if attempt < attempts:
                    time.sleep(delay * attempt)
        raise last_err  

class OpenAIClient(LLMClient):

    def __init__(self, provider: str, config: dict) -> None:
        super().__init__(provider, config)
        try:
            import openai as _openai
            self._openai = _openai
        except ImportError:
            raise ImportError("openai package not installed. Run: pip install openai")

        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise EnvironmentError(
                "[LLMClient][ERROR] OPENAI_API_KEY is not set. Add it to your .env file."
            )
        self._client = self._openai.OpenAI(
            api_key=api_key,
            timeout=float(self._provider_cfg.get("timeout_seconds", 20)),
        )
        self._model = (
            os.environ.get("OPENAI_MODEL")
            or self._provider_cfg.get("model", "gpt-4o-mini")
        )

    def _complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        def _call():
            t0   = time.perf_counter()
            
            model_lower = self._model.lower()
            is_new_model = any(m in model_lower for m in ["o1", "o3", "gpt-5"])
            
            if is_new_model:
                # Reasoning models often need a combined user prompt and higher token limits
                combined_prompt = f"INSTRUCTIONS:\n{system_prompt}\n\nINPUT:\n{user_prompt}"
                kwargs = {
                    "model": self._model,
                    "messages": [{"role": "user", "content": combined_prompt}],
                    "max_completion_tokens": max(2048, int(self._provider_cfg.get("max_tokens", 600) * 2)),
                }
                if "temperature" in self._provider_cfg:
                    kwargs["temperature"] = 1.0
            else:
                kwargs = {
                    "model": self._model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user",   "content": user_prompt},
                    ],
                    "max_tokens": int(self._provider_cfg.get("max_tokens", 600)),
                    "temperature": float(self._provider_cfg.get("temperature", 0.3)),
                    "response_format": {"type": "json_object"},
                }

            resp = self._client.chat.completions.create(**kwargs)
            latency = int((time.perf_counter() - t0) * 1000)
            
            content = resp.choices[0].message.content or ""
            
            return LLMResponse(
                text=content,
                provider="openai",
                model=self._model,
                prompt_tokens=resp.usage.prompt_tokens,
                output_tokens=resp.usage.completion_tokens,
                latency_ms=latency,
            )
        return self._with_retry(_call)




class StubClient(LLMClient):

    STUB_TEMPLATES: dict[str, dict] = {
        "scoring": {
            "novelty_score":       55,
            "novelty_reason":      "Stub: moderate novelty assumed.",
            "novelty_keywords":    ["ai", "tool"],
            "reusability_score":   55,
            "reusability_reason":  "Stub: moderate reusability assumed.",
            "reusability_keywords": ["pattern", "approach"],
            "recommendation":      "include",
        },
        "success_story": {
            "headline": "Enterprise AI Platform Delivers Real-Time Intelligence at Scale",
            "insight":  (
                "An engineering team shipped an AI-powered platform using "
                "Graph + Vector RAG architecture, enabling natural-language "
                "queries over live enterprise data. The system integrates "
                "multi-tenant isolation and role-based access, making it "
                "a strong reference pattern for secure, production-grade AI."
            ),
            "takeaway": (
                "Consider Graph + Vector RAG with role-based access as a "
                "reusable architecture for enterprise intelligence platforms."
            ),
        },
        "tool_review": {
            "headline": "Tool Evaluation: Key Findings and Tradeoffs Surfaced",
            "insight":  (
                "A hands-on evaluation surfaces practical tradeoffs teams "
                "should weigh before adoption. Vendor lock-in, migration "
                "cost, and embedding model compatibility emerged as the "
                "primary engineering concerns."
            ),
            "takeaway": (
                "Negotiate embedding export guarantees with vendors before "
                "committing to large-scale production deployment."
            ),
        },
        "event": {
            "headline": "Apexon AI Initiative: Register and Build",
            "insight":  (
                "An upcoming Apexon AI initiative invites engineers to "
                "experiment, build, and share practical AI solutions. "
                "These events have historically accelerated adoption of "
                "new tools and patterns across delivery teams."
            ),
            "takeaway": "Check event details and register if this aligns with your AI focus area.",
        },
        "experiment": {
            "headline": "Early Experiment: Promising Signal on AI Approach Worth Watching",
            "insight":  (
                "An engineer is testing a novel approach to AI-driven automation "
                "using prototype tooling and custom eval harnesses. Early results "
                "are mixed but the methodology surfaces a reusable testing pattern "
                "for validating LLM behaviour at the boundary of determinism."
            ),
            "takeaway": "Replicate the eval harness design even if you skip the specific approach.",
        },
        "general": {
            "headline": "Emerging AI Pattern Worth Your Attention",
            "insight":  (
                "The community surfaces a practical insight around AI "
                "tooling and delivery that challenges default assumptions. "
                "The framing is broadly applicable across engineering "
                "and product contexts."
            ),
            "takeaway": "Apply this lens to your current AI project to identify hidden leverage.",
        },
    }

    def _complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        sp_upper = system_prompt.upper()
        up       = user_prompt.upper()

        if "NOVELTY" in up and "REUSABILITY" in up:
            category = "scoring"
        else:
            category = "general"
            for cat, marker in (
                ("success_story", "[SUCCESS STORY"),
                ("tool_review",   "[TOOL REVIEW"),
                ("experiment",    "[EXPERIMENT"),
                ("event",         "[EVENT"),
            ):
                if marker in up:
                    category = cat
                    break

        template = self.STUB_TEMPLATES.get(category, self.STUB_TEMPLATES["general"])
        text = json.dumps(template, ensure_ascii=False)
        return LLMResponse(
            text=text,
            provider="stub",
            model="stub-v1",
            prompt_tokens=0,
            output_tokens=0,
            latency_ms=0,
        )

