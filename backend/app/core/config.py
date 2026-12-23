import os
import re
import secrets
import warnings
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    AnyUrl,
    BeforeValidator,
    EmailStr,
    Field,
    HttpUrl,
    PostgresDsn,
    computed_field,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing_extensions import Self

# The directory goes unquoted into the generated config, and tac_plus-ng runs
# each destination through strftime while the log readers do not: a "%" would
# send the writer and the readers to different files again (#465).
_UNSAFE_LOG_DIRECTORY = re.compile(r"""[\s{}"'#%\\]""")


def check_log_directory(value: str) -> str:
    """Refuse a TACACS_LOG_DIRECTORY the generated config cannot carry as is."""
    if not os.path.isabs(value):
        raise ValueError(f"TACACS_LOG_DIRECTORY must be an absolute path: {value!r}")
    if _UNSAFE_LOG_DIRECTORY.search(value):
        raise ValueError(
            "TACACS_LOG_DIRECTORY must not contain whitespace, quotes, braces, "
            f"'#', '%' or a backslash: {value!r}"
        )
    return value


def parse_cors(v: Any) -> list[str] | str:
    if isinstance(v, str) and not v.startswith("["):
        return [i.strip() for i in v.split(",") if i.strip()]
    elif isinstance(v, list | str):
        return v
    raise ValueError(v)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
    )
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = secrets.token_urlsafe(32)
    # 60 minutes * 24 hours * 8 days = 8 days
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8
    FRONTEND_HOST: str = "http://localhost:5173"
    ENVIRONMENT: Literal["local", "staging", "production"] = "local"

    BACKEND_CORS_ORIGINS: Annotated[
        list[AnyUrl] | str, BeforeValidator(parse_cors)
    ] = []

    @computed_field  # type: ignore[prop-decorator]
    @property
    def all_cors_origins(self) -> list[str]:
        return [str(origin).rstrip("/") for origin in self.BACKEND_CORS_ORIGINS] + [
            self.FRONTEND_HOST
        ]

    PROJECT_NAME: str
    SENTRY_DSN: HttpUrl | None = None
    POSTGRES_SERVER: str
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DB: str = ""

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> PostgresDsn:
        return PostgresDsn.build(
            scheme="postgresql+psycopg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_SERVER,
            port=self.POSTGRES_PORT,
            path=self.POSTGRES_DB,
        )

    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: EmailStr | None = None

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    EMAIL_RESET_TOKEN_EXPIRE_HOURS: int = 48

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    EMAIL_TEST_USER: EmailStr = "test@example.com"
    FIRST_SUPERUSER: EmailStr
    FIRST_SUPERUSER_PASSWORD: str

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changethis":
            message = (
                f'The value of {var_name} is "changethis", '
                "for security, please change it, at least for deployments."
            )
            if self.ENVIRONMENT == "local":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        self._check_default_secret("POSTGRES_PASSWORD", self.POSTGRES_PASSWORD)
        self._check_default_secret(
            "FIRST_SUPERUSER_PASSWORD", self.FIRST_SUPERUSER_PASSWORD
        )

        return self

    # Demo TACACS+ data (DEMO_HOSTS, user_admin / user_read_only with password
    # "change_this", their groups, profiles and ruleset). Seeded on the very
    # first initialization only and never re-applied; setup.sh turns it off.
    SEED_DEMO_DATA: bool = True

    # Tacacs-ng-gui specific settings
    IPV4_ENABLED: bool = True
    IPV4_ADDRESS: str = "0.0.0.0"
    IPV4_PORT: int = 49
    IPV6_ENABLED: bool = False
    IPV6_ADDRESS: str = "::"
    IPV6_PORT: int = 49
    INSTANCES_MIN: int = 1
    INSTANCES_MAX: int = 10
    BACKGROUND: str = "no"
    # The one place log locations come from: the generated config writes to,
    # and every reader looks in, {dir}/%Y/%m/<type>-%Y-%m-%d.log
    # (app/core/log_paths.py). Must be the same on every HA node.
    TACACS_LOG_DIRECTORY: Annotated[str, AfterValidator(check_log_directory)] = (
        "/var/log/tacacs/"
    )
    # IANA tz name, e.g. "Asia/Ho_Chi_Minh". Seeds TacacsNgSetting.timezone, the
    # day boundary of AAA statistics. Defaults to TZ, the zone tac_plus-ng in
    # this container names its log files in; a fixed "UTC" default ignored a
    # non-UTC TZ and put "today" on the wrong log file (#356).
    TACACS_TIMEZONE: str = Field(default_factory=lambda: os.environ.get("TZ") or "UTC")
    # Seed TacacsNgSetting.radius_* on first initialization only; the UI owns
    # them afterwards. RADIUS stays off unless asked for.
    RADIUS_ENABLED: bool = False
    RADIUS_AUTH_PORT: int = 1812
    RADIUS_ACCT_PORT: int = 1813
    LOGIN_BACKEND: str = "mavis"
    USER_BACKEND: str = "mavis"
    PAP_BACKEND: str = "mavis"

    DEFAULT_MAVIS_SETTINGS: list[dict[str, str]] = [
        {"key": "LDAP_SERVER_TYPE", "value": "freeipa"},
        {"key": "LDAP_HOSTS", "value": "ldaps://ipa.example.com:636"},
        {"key": "LDAP_BASE", "value": "dc=example,dc=com"},
        {
            "key": "LDAP_USER",
            "value": "uid=app_tacacs,cn=users,cn=accounts,dc=example,dc=com",
        },
        {"key": "LDAP_PASSWD", "value": "change_this"},
        {"key": "REQUIRE_TACACS_GROUP_PREFIX", "value": "0"},
        {"key": "LDAP_FILTER", "value": "(&(objectClass=inetorgperson)(uid=%s))"},
        {"key": "TACACS_GROUP_PREFIX", "value": "tacacs_"},
    ]

    USERS_OPEN_REGISTRATION: bool = False

    # Audit logging
    AUDIT_LOG_RETENTION_DAYS: int = (
        90  # delete logs older than N days; 0 = keep forever
    )
    AUDIT_LOG_MAX_ROWS: int = 0  # keep only the N most recent rows; 0 = no limit
    # SIEM_*: seed the SiemConfig row on first primary start only; after that
    # SIEM Integration in the UI owns these settings (core/db._seed_siem_config).
    SIEM_WEBHOOK_URL: str | None = None  # Splunk HEC or Logstash HTTP input URL
    SIEM_WEBHOOK_TOKEN: str | None = None  # Splunk HEC token or other bearer token
    SIEM_FORWARD_TACACS_EVENTS: bool = False  # seed: ship auth/authz/acct logs
    SIEM_SYSLOG_HOST: str | None = None  # syslog target host
    SIEM_SYSLOG_PORT: int = 514
    SIEM_SYSLOG_PROTOCOL: str = "udp"  # "udp" or "tcp"

    # Google OAuth
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""

    # Keycloak OIDC
    KEYCLOAK_SERVER_URL: str = ""
    KEYCLOAK_REALM: str = ""
    KEYCLOAK_CLIENT_ID: str = ""
    KEYCLOAK_CLIENT_SECRET: str = ""
    KEYCLOAK_REDIRECT_URI: str = ""

    @computed_field  # type: ignore[prop-decorator]
    @property
    def KEYCLOAK_AUTH_URL(self) -> str:
        return f"{self.KEYCLOAK_SERVER_URL}/realms/{self.KEYCLOAK_REALM}/protocol/openid-connect/auth"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def KEYCLOAK_TOKEN_URL(self) -> str:
        return f"{self.KEYCLOAK_SERVER_URL}/realms/{self.KEYCLOAK_REALM}/protocol/openid-connect/token"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def KEYCLOAK_USERINFO_URL(self) -> str:
        return f"{self.KEYCLOAK_SERVER_URL}/realms/{self.KEYCLOAK_REALM}/protocol/openid-connect/userinfo"

    # Microsoft (personal accounts and Entra ID)
    # MICROSOFT_TENANT: "common" (work + personal), "organizations" (any Entra
    # tenant), "consumers" (personal only), or a tenant GUID/domain (one tenant).
    MICROSOFT_CLIENT_ID: str = ""
    MICROSOFT_CLIENT_SECRET: str = ""
    MICROSOFT_TENANT: str = "common"
    MICROSOFT_REDIRECT_URI: str = ""

    # Generic OpenID Connect (OIDC via .well-known/openid-configuration)
    OIDC_DISCOVERY_URL: str = ""
    OIDC_CLIENT_ID: str = ""
    OIDC_CLIENT_SECRET: str = ""
    OIDC_REDIRECT_URI: str = ""
    OIDC_SCOPES: str = "openid email profile"
    OIDC_DISPLAY_NAME: str = "OIDC"

    # LDAP / Active Directory (Web UI Authentication)
    LDAP_PROVIDER_TYPE: str = "freeipa"
    LDAP_HOSTS: str = ""
    LDAP_BASE_DN: str = ""
    LDAP_BIND_DN: str = ""
    LDAP_BIND_PASSWORD: str = ""
    LDAP_REQUIRED_GROUP: str = ""
    # Plain ldap:// without StartTLS sends passwords unencrypted and is refused
    # unless this (or the card's "Allow unencrypted connections") is on.
    LDAP_ALLOW_INSECURE: bool = False
    # Web UI sessions of directory accounts are never re-checked against the
    # directory, so keep them short: removal there takes effect when the token
    # expires (minutes; capped by ACCESS_TOKEN_EXPIRE_MINUTES).
    LDAP_ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    # Directory sign-ins in flight per uvicorn worker (each blocks a thread for
    # up to the connect timeout per server). Extra requests get 503 at once, so
    # an unreachable directory cannot starve the threadpool.
    LDAP_MAX_CONCURRENT_SIGNINS: int = 8

    # Addresses (comma-separated IPs or CIDRs) of the reverse proxies in front
    # of the app. get_client_ip() believes X-Forwarded-For only when the socket
    # peer is one of these, then walks it from the right past them; the first
    # address that is not one is the client. Keep this to the proxies
    # themselves: a client inside a listed range is treated as a proxy hop and
    # can name any address it likes. "auto" (the default) means loopback plus
    # the networks this container is attached to (its compose networks, where
    # nginx and Traefik live; never their gateway, which is the host), read
    # from /proc/net/route -- so a 10.x or 192.168.x compose network works
    # unconfigured and an office 172.x LAN is not trusted. It can be combined:
    # "auto,104.16.0.0/13" adds a CDN. Under host networking auto trusts only
    # loopback; list the proxy explicitly there and on Kubernetes.
    TRUSTED_PROXIES: str = "auto"

    # Sign-in throttling, from LOGIN_FAILED audit rows (shared by all workers;
    # a standby, which writes no audit rows, counts in a node-local file
    # instead, see crud/standby_login_failures.py). 0 turns a limit off.
    # Per user: LDAP sign-in only, counted per (username, client address), so a
    # stranger cannot lock the local emergency administrator, or a known
    # directory user, out by guessing at the name from elsewhere.
    LOGIN_THROTTLE_WINDOW_MINUTES: int = 15
    LOGIN_THROTTLE_MAX_FAILURES_PER_USER: int = 10
    LOGIN_THROTTLE_MAX_FAILURES_PER_IP: int = 50

    # High Availability
    NODE_ROLE: Literal["primary", "standby"] = "primary"
    NODE_NAME: str = "primary"
    SCHEDULER_ENABLED: bool = True
    SYNC_MODE: Literal["auto", "manual"] = "auto"
    PEER_BACKEND_URL: str = ""
    PEER_NODES: str = ""  # comma-separated peer backend URLs for stats collection
    INTERNAL_SYNC_TOKEN: str = ""
    STATS_INTERVAL_MINUTES: int = (
        30  # how often to collect today's AAA stats into DB (0 = disable)
    )

    # MCP (Model Context Protocol) server — read-only LLM access to config generation
    MCP_ENABLED: bool = True  # feature flag, on by default
    MCP_PATH: str = "/mcp"  # mount path on the main FastAPI app
    MCP_MAX_CONFIG_TEXT_BYTES: int = 1_048_576  # cap for validate_config_text
    MCP_VALIDATE_TIMEOUT_SECONDS: int = 10  # tac_plus-ng -P timeout
    MCP_DEFAULT_KEY_EXPIRY_DAYS: int = 90  # 0 disables expiry

    @computed_field  # type: ignore[prop-decorator]
    @property
    def peer_urls(self) -> list[str]:
        """Peer backend URLs from PEER_NODES (comma-separated) or PEER_BACKEND_URL fallback."""
        urls = [u.strip() for u in self.PEER_NODES.split(",") if u.strip()]
        if not urls and self.PEER_BACKEND_URL:
            urls = [self.PEER_BACKEND_URL]
        return urls

    # WebAuthn / Passkeys
    @computed_field  # type: ignore[prop-decorator]
    @property
    def WEBAUTHN_RP_ID(self) -> str:
        from urllib.parse import urlparse

        return urlparse(self.FRONTEND_HOST).hostname or "localhost"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def WEBAUTHN_RP_NAME(self) -> str:
        return self.PROJECT_NAME

    @computed_field  # type: ignore[prop-decorator]
    @property
    def WEBAUTHN_ORIGIN(self) -> str:
        return self.FRONTEND_HOST.rstrip("/")


settings = Settings()  # type: ignore
