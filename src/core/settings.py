from enum import StrEnum
from json import loads
from typing import Annotated, Any, Literal

from dotenv import find_dotenv
from pydantic import (
    AliasChoices,
    BeforeValidator,
    Field,
    HttpUrl,
    SecretStr,
    TypeAdapter,
    computed_field,
    model_validator,
)
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

from schema.models import (
    AllModelEnum,
    AnthropicModelName,
    AWSModelName,
    AzureOpenAIModelName,
    DeepseekModelName,
    FakeModelName,
    GoogleModelName,
    GroqModelName,
    OllamaModelName,
    OpenAICompatibleName,
    OpenAIModelName,
    OpenRouterModelName,
    Provider,
    VertexAIModelName,
)


class SessionMode(StrEnum):
    MEMORY = "memory"
    POSTGRES = "postgres"


class DatabaseType(StrEnum):
    SQLITE = "sqlite"
    POSTGRES = "postgres"
    MONGO = "mongo"


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"

    def to_logging_level(self) -> int:
        """Convert to Python logging level constant."""
        import logging

        mapping = {
            LogLevel.DEBUG: logging.DEBUG,
            LogLevel.INFO: logging.INFO,
            LogLevel.WARNING: logging.WARNING,
            LogLevel.ERROR: logging.ERROR,
            LogLevel.CRITICAL: logging.CRITICAL,
        }
        return mapping[self]


def check_str_is_http(x: str) -> str:
    http_url_adapter = TypeAdapter(HttpUrl)
    return str(http_url_adapter.validate_python(x))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=find_dotenv(),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="forbid",
        validate_default=True,
        yaml_file="settings.yaml",
        yaml_file_encoding="utf-8",
        populate_by_name=True,
    )
    MODE: Literal["dev", "prod"] | None = Field(
        default=None,
        validation_alias=AliasChoices("MODE", "mode"),
        description="运行模式；dev 启用 reload，prod 关闭 reload",
    )

    # bmad-agent MVP configuration
    # YAML 键使用 kebab-case，环境变量使用大写下划线，通过 AliasChoices 同时接受两种写法。
    # AliasChoices 第一项用于 env 变量匹配（保持大写以兼容 12-factor 约定），
    # 第二项用于 YAML 默认命名（kebab-case 与 Dev Notes 命名约定一致）。
    SESSION_MODE: SessionMode = Field(
        default=SessionMode.MEMORY,
        validation_alias=AliasChoices("SESSION_MODE", "session-mode"),
        description="会话存储模式：memory 或 postgres",
    )
    LLM_PROVIDER: str | None = Field(
        default=None,
        validation_alias=AliasChoices("LLM_PROVIDER", "llm-provider"),
        description=(
            "LLM Provider 标识（read-only metadata）。"
            "仅用于 fail-fast 校验 Provider enum 值，不驱动 provider 选择；"
            "实际选择由 core/llm.py 工厂基于 active credentials 决定。"
        ),
    )
    OCR_MCP_URL: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OCR_MCP_URL", "ocr-mcp-url"),
        description="OCR MCP Server URL",
    )
    RULES_DIR: str = Field(
        default="rules",
        validation_alias=AliasChoices("RULES_DIR", "rules-dir"),
        description="YAML 规则目录",
    )
    IMAGE_STORAGE_ROOT: str = Field(
        default="images",
        validation_alias=AliasChoices("IMAGE_STORAGE_ROOT", "image-storage-root"),
        description="图片二进制本地存储根目录（相对路径会基于项目根解析，避免 cwd 漂移）",
    )

    HOST: str = "0.0.0.0"
    PORT: int = 8080
    GRACEFUL_SHUTDOWN_TIMEOUT: int = 30
    LOG_LEVEL: LogLevel = LogLevel.WARNING

    AUTH_SECRET: SecretStr | None = None

    OPENAI_API_KEY: SecretStr | None = None
    DEEPSEEK_API_KEY: SecretStr | None = None
    ANTHROPIC_API_KEY: SecretStr | None = None
    GOOGLE_API_KEY: SecretStr | None = None
    GOOGLE_APPLICATION_CREDENTIALS: SecretStr | None = None
    GROQ_API_KEY: SecretStr | None = None
    USE_AWS_BEDROCK: bool = False
    OLLAMA_MODEL: str | None = None
    OLLAMA_BASE_URL: str | None = None
    USE_FAKE_MODEL: bool = Field(
        default=False,
        validation_alias=AliasChoices("USE_FAKE_MODEL", "use-fake-model"),
        description="是否使用 fake model；YAML 默认使用 use-fake-model（kebab-case）",
    )
    OPENROUTER_API_KEY: str | None = None

    # If DEFAULT_MODEL is None, it will be set in model_post_init
    DEFAULT_MODEL: AllModelEnum | None = None  # type: ignore[assignment]
    AVAILABLE_MODELS: set[AllModelEnum] = Field(default_factory=set)  # type: ignore[assignment]

    # Set openai compatible api, mainly used for proof of concept
    COMPATIBLE_MODEL: str | None = None
    COMPATIBLE_API_KEY: SecretStr | None = None
    COMPATIBLE_BASE_URL: str | None = None

    OPENWEATHERMAP_API_KEY: SecretStr | None = None

    # MCP Configuration
    GITHUB_PAT: SecretStr | None = None
    MCP_GITHUB_SERVER_URL: str = "https://api.githubcopilot.com/mcp/"

    LANGCHAIN_TRACING_V2: bool = False
    LANGCHAIN_PROJECT: str = "default"
    LANGCHAIN_ENDPOINT: Annotated[str, BeforeValidator(check_str_is_http)] = (
        "https://api.smith.langchain.com"
    )
    LANGCHAIN_API_KEY: SecretStr | None = None

    LANGFUSE_TRACING: bool = False
    LANGFUSE_HOST: Annotated[str, BeforeValidator(check_str_is_http)] = "https://cloud.langfuse.com"
    LANGFUSE_PUBLIC_KEY: SecretStr | None = None
    LANGFUSE_SECRET_KEY: SecretStr | None = None

    # Database Configuration
    DATABASE_TYPE: DatabaseType = (
        DatabaseType.SQLITE
    )  # Options: DatabaseType.SQLITE or DatabaseType.POSTGRES
    SQLITE_DB_PATH: str = "checkpoints.db"

    # PostgreSQL Configuration
    POSTGRES_USER: str | None = None
    POSTGRES_PASSWORD: SecretStr | None = None
    POSTGRES_HOST: str | None = None
    POSTGRES_PORT: int | None = None
    POSTGRES_DB: str | None = None
    POSTGRES_APPLICATION_NAME: str = "agent-service-toolkit"
    POSTGRES_MIN_CONNECTIONS_PER_POOL: int = 1
    POSTGRES_MAX_CONNECTIONS_PER_POOL: int = 1

    # MongoDB Configuration
    MONGO_HOST: str | None = None
    MONGO_PORT: int | None = None
    MONGO_DB: str | None = None
    MONGO_USER: str | None = None
    MONGO_PASSWORD: SecretStr | None = None
    MONGO_AUTH_SOURCE: str | None = None
    MONGO_TLS: bool = False  # opt-in TLS for MongoDB; set to True for production/Atlas

    # Azure OpenAI Settings
    AZURE_OPENAI_API_KEY: SecretStr | None = None
    AZURE_OPENAI_ENDPOINT: str | None = None
    AZURE_OPENAI_API_VERSION: str = "2024-02-15-preview"
    AZURE_OPENAI_DEPLOYMENT_MAP: dict[str, str] = Field(
        default_factory=dict, description="Map of model names to Azure deployment IDs"
    )

    @model_validator(mode="after")
    def _resolve_relative_paths(self) -> "Settings":
        """将 IMAGE_STORAGE_ROOT / RULES_DIR 相对路径基于项目根解析，避免 cwd 漂移。

        先 ``expanduser()`` 处理 ``~/...`` 形式，再判断 ``is_absolute()``。
        """
        from pathlib import Path

        project_root = Path(__file__).resolve().parents[2]

        def _resolve(value: str) -> str:
            expanded = Path(value).expanduser()
            if not expanded.is_absolute():
                expanded = project_root / expanded
            return str(expanded)

        self.IMAGE_STORAGE_ROOT = _resolve(self.IMAGE_STORAGE_ROOT)
        self.RULES_DIR = _resolve(self.RULES_DIR)
        return self

    def model_post_init(self, __context: Any) -> None:
        # AVAILABLE_MODELS / DEFAULT_MODEL 由 ``Field(default_factory=set)`` 在
        # 每次实例化时已经给出独立实例；此处不再 reset，避免误导维护者。
        def _is_set(value: Any) -> bool:
            """非 None 且非空字符串/容器视为已配置。"""
            if value is None:
                return False
            if isinstance(value, str) and value.strip() == "":
                return False
            return True

        # OPENAI_COMPATIBLE 需要 COMPATIBLE_BASE_URL + COMPATIBLE_MODEL 都已配置。
        # 单独配置其中一项视为半配状态，直接报错而非静默忽略。
        if _is_set(self.COMPATIBLE_BASE_URL) != _is_set(self.COMPATIBLE_MODEL):
            raise ValueError(
                "OPENAI_COMPATIBLE requires both COMPATIBLE_BASE_URL and "
                "COMPATIBLE_MODEL to be set (or neither)."
            )
        openai_compatible_active = (
            _is_set(self.COMPATIBLE_BASE_URL) and _is_set(self.COMPATIBLE_MODEL)
        )

        api_keys = {
            Provider.OPENAI: self.OPENAI_API_KEY,
            Provider.OPENAI_COMPATIBLE: openai_compatible_active,
            Provider.DEEPSEEK: self.DEEPSEEK_API_KEY,
            Provider.ANTHROPIC: self.ANTHROPIC_API_KEY,
            Provider.GOOGLE: self.GOOGLE_API_KEY,
            Provider.VERTEXAI: self.GOOGLE_APPLICATION_CREDENTIALS,
            Provider.GROQ: self.GROQ_API_KEY,
            Provider.AWS: self.USE_AWS_BEDROCK,
            Provider.OLLAMA: self.OLLAMA_MODEL,
            Provider.FAKE: self.USE_FAKE_MODEL,
            Provider.AZURE_OPENAI: self.AZURE_OPENAI_API_KEY,
            Provider.OPENROUTER: self.OPENROUTER_API_KEY,
        }

        # LLM_PROVIDER is a hint used downstream by core/llm.py to pick a single
        # factory when multiple providers are active. It is validated here to
        # fail fast on typos, but does NOT filter which providers are considered
        # active (that remains driven by credentials). This preserves the existing
        # auto-detection behavior while exposing the field for downstream use.
        if self.LLM_PROVIDER:
            try:
                Provider(self.LLM_PROVIDER)
            except ValueError:
                raise ValueError(
                    f"Invalid LLM_PROVIDER={self.LLM_PROVIDER!r}; "
                    f"must be one of {[p.value for p in Provider]}"
                ) from None

        active_keys = [k for k, v in api_keys.items() if v]
        if not active_keys:
            raise ValueError("At least one LLM API key must be provided.")

        for provider in active_keys:
            match provider:
                case Provider.OPENAI:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = OpenAIModelName.GPT_5_NANO
                    self.AVAILABLE_MODELS.update(set(OpenAIModelName))
                case Provider.OPENAI_COMPATIBLE:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = OpenAICompatibleName.OPENAI_COMPATIBLE
                    self.AVAILABLE_MODELS.update(set(OpenAICompatibleName))
                case Provider.DEEPSEEK:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = DeepseekModelName.DEEPSEEK_CHAT
                    self.AVAILABLE_MODELS.update(set(DeepseekModelName))
                case Provider.ANTHROPIC:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = AnthropicModelName.HAIKU_45
                    self.AVAILABLE_MODELS.update(set(AnthropicModelName))
                case Provider.GOOGLE:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = GoogleModelName.GEMINI_20_FLASH
                    self.AVAILABLE_MODELS.update(set(GoogleModelName))
                case Provider.VERTEXAI:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = VertexAIModelName.GEMINI_20_FLASH
                    self.AVAILABLE_MODELS.update(set(VertexAIModelName))
                case Provider.GROQ:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = GroqModelName.LLAMA_31_8B
                    self.AVAILABLE_MODELS.update(set(GroqModelName))
                case Provider.AWS:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = AWSModelName.BEDROCK_HAIKU
                    self.AVAILABLE_MODELS.update(set(AWSModelName))
                case Provider.OLLAMA:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = OllamaModelName.OLLAMA_GENERIC
                    self.AVAILABLE_MODELS.update(set(OllamaModelName))
                case Provider.OPENROUTER:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = OpenRouterModelName.GEMINI_25_FLASH
                    self.AVAILABLE_MODELS.update(set(OpenRouterModelName))
                case Provider.FAKE:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = FakeModelName.FAKE
                    self.AVAILABLE_MODELS.update(set(FakeModelName))
                case Provider.AZURE_OPENAI:
                    if self.DEFAULT_MODEL is None:
                        self.DEFAULT_MODEL = AzureOpenAIModelName.AZURE_GPT_4O_MINI
                    self.AVAILABLE_MODELS.update(set(AzureOpenAIModelName))
                    # Validate Azure OpenAI settings if Azure provider is available
                    if not self.AZURE_OPENAI_API_KEY:
                        raise ValueError("AZURE_OPENAI_API_KEY must be set")
                    if not self.AZURE_OPENAI_ENDPOINT:
                        raise ValueError("AZURE_OPENAI_ENDPOINT must be set")
                    if not self.AZURE_OPENAI_DEPLOYMENT_MAP:
                        raise ValueError("AZURE_OPENAI_DEPLOYMENT_MAP must be set")

                    # Parse deployment map if it's a string
                    if isinstance(self.AZURE_OPENAI_DEPLOYMENT_MAP, str):
                        try:
                            self.AZURE_OPENAI_DEPLOYMENT_MAP = loads(
                                self.AZURE_OPENAI_DEPLOYMENT_MAP
                            )
                        except Exception as e:
                            raise ValueError(f"Invalid AZURE_OPENAI_DEPLOYMENT_MAP JSON: {e}")

                    # After loads() the result may legally be a list/dict/scalar;
                    # deployment map contract is `dict[str, str]`, so reject others
                    # with a typed error rather than letting `.keys()` raise
                    # AttributeError downstream.
                    if not isinstance(self.AZURE_OPENAI_DEPLOYMENT_MAP, dict):
                        raise ValueError(
                            "AZURE_OPENAI_DEPLOYMENT_MAP must decode to a JSON object "
                            f"(dict), got {type(self.AZURE_OPENAI_DEPLOYMENT_MAP).__name__}"
                        )

                    # Validate required deployments exist
                    required_models = {"gpt-4o", "gpt-4o-mini"}
                    missing_models = required_models - set(self.AZURE_OPENAI_DEPLOYMENT_MAP.keys())
                    if missing_models:
                        raise ValueError(f"Missing required Azure deployments: {missing_models}")
                case _:
                    raise ValueError(f"Unknown provider: {provider}")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def BASE_URL(self) -> str:
        return f"http://{self.HOST}:{self.PORT}"

    def is_dev(self) -> bool:
        return self.MODE == "dev"

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Load settings.yaml after env/dotenv so env vars still win (AD Conventions)."""
        yaml_settings = YamlConfigSettingsSource(
            settings_cls,
            yaml_file=cls.model_config.get("yaml_file", "settings.yaml"),
            yaml_file_encoding=cls.model_config.get("yaml_file_encoding", "utf-8"),
        )
        return (
            init_settings,
            env_settings,
            yaml_settings,
            dotenv_settings,
            file_secret_settings,
        )


settings = Settings()
