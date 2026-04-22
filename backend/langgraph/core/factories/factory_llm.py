from typing import TypedDict, Required, NotRequired
from enum import Enum
from langchain_core.language_models.chat_models import BaseChatModel


class LLMFactory:
    class Config(TypedDict):
        model_name: Required[str]
        api_key: NotRequired[str]
        region_name: NotRequired[str]
        aws_access_key_id: NotRequired[str]
        aws_secret_access_key: NotRequired[str]
        aws_session_token: NotRequired[str]
        api_endpoint: NotRequired[str]
        max_tokens: NotRequired[int]
        temperature: NotRequired[float]
        timeout: NotRequired[float]
        max_retries: NotRequired[int]

    class Provider(Enum):
        OPENAI = "openai"
        BEDROCK = "bedrock"
        GROQ = "groq"

    @staticmethod
    def create_llm(llm_provider: Provider, config: Config) -> BaseChatModel:
        if llm_provider == LLMFactory.Provider.OPENAI:
            from langchain_openai import ChatOpenAI

            if not config.get("api_key"):
                raise ValueError("OPENAI provider requires api_key")

            kwargs = {"model": config["model_name"], "api_key": config["api_key"]}

            if "api_endpoint" in config:
                kwargs["base_url"] = config["api_endpoint"]
            if "max_tokens" in config:
                kwargs["max_tokens"] = config["max_tokens"]
            if "temperature" in config:
                kwargs["temperature"] = config["temperature"]
            if "max_retries" in config:
                kwargs["max_retries"] = config["max_retries"]
            if "timeout" in config:
                kwargs["timeout"] = config["timeout"]
            return ChatOpenAI(**kwargs)

        if llm_provider == LLMFactory.Provider.BEDROCK:
            from langchain_aws import ChatBedrockConverse

            if not config.get("region_name"):
                raise ValueError("BEDROCK provider requires region_name")

            kwargs = {
                "model": config["model_name"],
                "region_name": config["region_name"],
            }

            if "max_tokens" in config:
                kwargs["max_tokens"] = config["max_tokens"]
            if "temperature" in config:
                kwargs["temperature"] = config["temperature"]
            if "timeout" in config:
                kwargs["timeout"] = config["timeout"]
            if "aws_access_key_id" in config:
                kwargs["aws_access_key_id"] = config["aws_access_key_id"]
            if "aws_secret_access_key" in config:
                kwargs["aws_secret_access_key"] = config["aws_secret_access_key"]
            if "aws_session_token" in config:
                kwargs["aws_session_token"] = config["aws_session_token"]

            return ChatBedrockConverse(**kwargs)

        if llm_provider == LLMFactory.Provider.GROQ:
            from langchain_groq import ChatGroq

            if not config.get("api_key"):
                raise ValueError("GROQ provider requires api_key")

            kwargs = {"model": config["model_name"], "api_key": config["api_key"]}

            if "api_endpoint" in config:
                kwargs["api_endpoint"] = config["api_endpoint"]
            if "max_tokens" in config:
                kwargs["max_tokens"] = config["max_tokens"]
            if "temperature" in config:
                kwargs["temperature"] = config["temperature"]
            if "max_retries" in config:
                kwargs["max_retries"] = config["max_retries"]
            if "timeout" in config:
                kwargs["timeout"] = config["timeout"]

            return ChatGroq(**kwargs)

        raise ValueError(f"Not supported LLM Provider: {llm_provider}")
