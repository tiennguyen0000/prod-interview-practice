import os
import threading
from typing import Any

from dotenv import load_dotenv

from backend.helper.logger import LoggerSingleton
from backend.langgraph.core.factories.factory_llm import LLMFactory


class ConfigSingleton:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        load_dotenv()
        self.logger = LoggerSingleton().get_instance()
        self.selected_provider: str | None = None

    def get_instance(self):
        return self

    @staticmethod
    def _clean(value: str | None) -> str:
        if value is None:
            return ""
        return value.strip()

    @staticmethod
    def _to_int(value: str | None, default: int) -> int:
        try:
            return int(value) if value is not None and value != "" else default
        except ValueError:
            return default

    @staticmethod
    def _to_float(value: str | None, default: float) -> float:
        try:
            return float(value) if value is not None and value != "" else default
        except ValueError:
            return default

    def _has_bedrock(self) -> bool:
        bedrock_target = self._clean(
            os.getenv("BEDROCK_INFERENCE_PROFILE_ID")
        ) or self._clean(os.getenv("BEDROCK_MODEL_NAME"))
        return bool(bedrock_target) and bool(
            self._clean(os.getenv("BEDROCK_MODEL_REGION"))
        )

    def _has_groq(self) -> bool:
        return bool(self._clean(os.getenv("GROQ_API_KEY"))) and bool(
            self._clean(os.getenv("GROQ_MODEL"))
        )

    def provider_priority(self, prioritize_aws: bool = True) -> list[LLMFactory.Provider]:
        providers: list[LLMFactory.Provider] = []

        if prioritize_aws:
            if self._has_bedrock():
                providers.append(LLMFactory.Provider.BEDROCK)
            if self._has_groq():
                providers.append(LLMFactory.Provider.GROQ)
        else:
            if self._has_groq():
                providers.append(LLMFactory.Provider.GROQ)
            if self._has_bedrock():
                providers.append(LLMFactory.Provider.BEDROCK)

        return providers

    def detect_provider(self, prioritize_aws: bool = True) -> LLMFactory.Provider:
        providers = self.provider_priority(prioritize_aws=prioritize_aws)
        if not providers:
            raise ValueError(
                "No LLM provider is configured. Provide BEDROCK_INFERENCE_PROFILE_ID or "
                "BEDROCK_MODEL_NAME together with BEDROCK_MODEL_REGION, or provide "
                "GROQ_API_KEY/GROQ_MODEL in environment variables."
            )
        return providers[0]

    def build_factory_config(self, provider: LLMFactory.Provider) -> dict[str, Any]:
        max_retries = self._to_int(os.getenv("MAX_RETRIES"), 2)
        temperature = self._to_float(os.getenv("MODEL_TEMPERATURE"), 0.2)

        if provider == LLMFactory.Provider.BEDROCK:
            bedrock_target = self._clean(
                os.getenv("BEDROCK_INFERENCE_PROFILE_ID")
            ) or self._clean(os.getenv("BEDROCK_MODEL_NAME"))
            config: dict[str, Any] = {
                "model_name": bedrock_target,
                "region_name": self._clean(os.getenv("BEDROCK_MODEL_REGION")),
                "max_retries": max_retries,
                "temperature": temperature,
            }

            access_key = self._clean(os.getenv("AWS_ACCESS_KEY_ID"))
            secret_key = self._clean(os.getenv("AWS_SECRET_ACCESS_KEY"))
            session_token = self._clean(os.getenv("AWS_SESSION_TOKEN"))

            if access_key and secret_key:
                config["aws_access_key_id"] = access_key
                config["aws_secret_access_key"] = secret_key
            if session_token:
                config["aws_session_token"] = session_token

            return config

        if provider == LLMFactory.Provider.GROQ:
            return {
                "model_name": self._clean(os.getenv("GROQ_MODEL")),
                "api_key": self._clean(os.getenv("GROQ_API_KEY")),
                "max_retries": max_retries,
                "temperature": temperature,
            }

        raise ValueError(f"Unsupported provider: {provider}")

    def create_llm(self, prioritize_aws: bool = True):
        providers = self.provider_priority(prioritize_aws=prioritize_aws)
        if not providers:
            raise ValueError(
                "No LLM provider is configured. Provide AWS Bedrock or Groq environment values."
            )

        last_error: Exception | None = None

        for provider in providers:
            try:
                config = self.build_factory_config(provider)
                llm = LLMFactory.create_llm(provider, config)
                self.selected_provider = provider.value
                self.logger.info(f"Selected LLM provider: {provider.value}")
                return llm
            except Exception as exc:
                last_error = exc
                self.logger.warning(
                    f"Failed to initialize provider '{provider.value}', trying next fallback: {exc}"
                )

        raise ValueError(
            f"Unable to initialize any configured LLM provider. Last error: {last_error}"
        )
