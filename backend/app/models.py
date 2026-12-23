import ipaddress
import re
import uuid
from datetime import date, datetime, timezone
from ipaddress import ip_network
from typing import Any, Literal

import sqlalchemy as sa
from pydantic import (
    EmailStr,
    TypeAdapter,
    ValidationInfo,
    field_validator,
    model_validator,
)
from sqlalchemy import UniqueConstraint
from sqlmodel import Column, Field, Relationship, SQLModel

from app.core.config_names import check_action, check_config_name, normalize_member
from app.core.log_paths import check_destination, log_destination, log_destinations
from app.core.radius_dictionary import normalize_radius_dictionary
from app.core.raw_script import check_profile_name, normalize_raw_script


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# Every timestamp column is `timestamptz`. With `timestamp without time zone`,
# psycopg turned an aware UTC value into the session's local wall time and
# dropped the offset, so a value read back and treated as UTC was off by the
# database server's UTC offset (alert cooldowns, API output). See also
# core/db.py, which pins each connection's TimeZone to UTC.
TZ_DATETIME = sa.DateTime(timezone=True)


# ``User.ldap_id`` of an account an administrator reset with "Reset LDAP link"
# (crud.users.mark_ldap_relink).
LDAP_RELINK_PREFIX = "relink:"


class TimestampModel(SQLModel):
    created_at: datetime = Field(
        sa_type=TZ_DATETIME, default_factory=_utc_now, nullable=False
    )
    updated_at: datetime = Field(
        sa_type=TZ_DATETIME,
        default_factory=_utc_now,
        sa_column_kwargs={"onupdate": _utc_now},
    )


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=40)
    password_login_disabled: bool = False


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=40)
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on update, all are optional
class UserUpdate(UserBase):
    email: EmailStr | None = Field(default=None, max_length=255)  # type: ignore
    password: str | None = Field(default=None, min_length=8, max_length=40)
    password_login_disabled: bool | None = Field(default=None)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    password_login_disabled: bool | None = Field(default=None)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=40)
    new_password: str = Field(min_length=8, max_length=40)


# Database model, database table inferred from class name
class User(UserBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    google_id: str | None = Field(default=None, index=True, unique=True)
    keycloak_id: str | None = Field(default=None, index=True, unique=True)
    microsoft_id: str | None = Field(default=None, index=True, unique=True)
    oidc_id: str | None = Field(default=None, index=True, unique=True)
    ldap_id: str | None = Field(default=None, index=True, unique=True)
    password_login_disabled: bool = Field(default=False)
    last_login_at: datetime | None = Field(sa_type=TZ_DATETIME, default=None)
    items: list["Item"] = Relationship(back_populates="owner", cascade_delete=True)
    webauthn_credentials: list["WebAuthnCredential"] = Relationship(
        back_populates="user",
        cascade_delete=True,
        sa_relationship_kwargs={"lazy": "selectin"},
    )

    @property
    def login_methods(self) -> list[str]:
        methods = []
        # A directory account has no usable local password (#404).
        if not self.password_login_disabled and not self.ldap_id:
            methods.append("Password")
        if self.google_id:
            methods.append("Google")
        if self.keycloak_id:
            methods.append("Keycloak")
        if self.microsoft_id:
            methods.append("Microsoft")
        if self.oidc_id:
            methods.append("OIDC")
        if self.ldap_id:
            methods.append("LDAP")
        if self.webauthn_credentials:
            methods.append("Passkeys")
        return methods

    @property
    def ldap_relink_pending(self) -> bool:
        """An admin reset the LDAP link; the next LDAP sign-in re-links it."""
        return bool(self.ldap_id and self.ldap_id.startswith(LDAP_RELINK_PREFIX))


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    password_login_disabled: bool
    last_login_at: datetime | None = None
    login_methods: list[str] = Field(default_factory=list)
    ldap_relink_pending: bool = False


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


# Shared properties
class ItemBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


# Properties to receive on item creation
class ItemCreate(ItemBase):
    pass


# Properties to receive on item update
class ItemUpdate(ItemBase):
    title: str | None = Field(default=None, min_length=1, max_length=255)  # type: ignore


# Database model, database table inferred from class name
class Item(ItemBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    owner: User | None = Relationship(back_populates="items")


# Properties to return via API, id is always required
class ItemPublic(ItemBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class ItemsPublic(SQLModel):
    data: list[ItemPublic]
    count: int


# Generic message
class Message(SQLModel):
    message: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=40)


# --- TACACS+ Configuration Tables ---


class TacacsNgSettingBase(SQLModel):
    ipv4_enabled: bool = Field(default=True)
    ipv4_address: str = Field(default="0.0.0.0")
    ipv4_port: int = Field(default=49)
    ipv6_enabled: bool = Field(default=False)
    ipv6_address: str = Field(default="::")
    ipv6_port: int = Field(default=49)
    instances_min: int = Field(default=1)
    instances_max: int = Field(default=10)
    background: str = Field(default="no")
    # Kept for compatibility, decided by TACACS_LOG_DIRECTORY (#465): the
    # generator and the API use app/core/log_paths, never these stored values.
    access_logfile_destination: str = Field(default=log_destination("access"))
    authentication_logfile_destination: str = Field(
        default=log_destination("authentication")
    )
    authorization_logfile_destination: str = Field(
        default=log_destination("authorization")
    )
    accounting_logfile_destination: str = Field(default=log_destination("accounting"))
    login_backend: str = Field(default="mavis")
    user_backend: str = Field(default="mavis")
    pap_backend: str = Field(default="mavis")
    timezone: str = Field(default="UTC")
    # Optional `IPv4[:port]` that tac_plus-ng sends every access,
    # authentication, authorization and accounting event to as UDP syslog, in
    # addition to the local files, from every node (#373). Empty = disabled.
    remote_syslog_destination: str = Field(default="", max_length=21)
    # RADIUS (served by the same tac_plus-ng). Off by default: with it off the
    # generated config is exactly what it was before RADIUS existed, and the
    # host RADIUS secrets and dictionary text below are kept but not emitted.
    radius_enabled: bool = Field(default=False)
    radius_auth_port: int = Field(default=1812, ge=1, le=65535)
    radius_acct_port: int = Field(default=1813, ge=1, le=65535)
    # Extra `radius.dictionary` blocks appended after the built-in dictionary.
    radius_dictionary_extra: str | None = Field(
        default=None, sa_column=Column(sa.Text, nullable=True)
    )


def check_remote_syslog_destination(value: str) -> str:
    """Normalise and validate a remote syslog destination; "" disables it.

    tac_plus-ng takes `IPv4[:port]` (default port 514). Verified against the
    binary: a hostname silently fails to create the log, and an IPv6 port is
    ambiguous (`2001:db8::1:514` is one address). `tac_plus-ng -P` accepts
    junk after the address, so this is the only real check; the value is
    written into the config verbatim.
    """
    value = value.strip()
    if not value:
        return ""
    host, sep, port = value.partition(":")
    try:
        ipaddress.IPv4Address(host)
    except ValueError:
        raise ValueError(
            "Remote syslog destination must be an IPv4 address, optionally with "
            "a port (e.g. 192.0.2.10:514). Hostnames and IPv6 are not supported."
        ) from None
    if sep:
        if not port.isdigit() or not 1 <= int(port) <= 65535:
            raise ValueError("Remote syslog port must be a number from 1 to 65535.")
        return f"{host}:{int(port)}"
    return host


def check_radius_ports(setting: "TacacsNgSettingBase") -> None:
    """RADIUS ports must differ from each other and from TACACS+.

    Run on the merged row: the settings PUT is partial, so a validator on
    `TacacsNgSettingUpdate` would compare a sent port with the defaults
    instead of the stored values.
    """
    ports = {setting.radius_auth_port, setting.radius_acct_port}
    if len(ports) != 2:
        raise ValueError("RADIUS authentication and accounting ports must differ.")
    if setting.ipv4_port in ports:
        raise ValueError("RADIUS ports must differ from the TACACS+ port.")


class TacacsNgSettingCreate(TacacsNgSettingBase):
    @field_validator(
        "access_logfile_destination",
        "authentication_logfile_destination",
        "authorization_logfile_destination",
        "accounting_logfile_destination",
    )
    @classmethod
    def _check_log_destination(cls, v: str, info: ValidationInfo) -> str:
        return check_destination(info.field_name, v)

    @field_validator("remote_syslog_destination")
    @classmethod
    def _check_remote_syslog(cls, v: str) -> str:
        return check_remote_syslog_destination(v)

    @field_validator("radius_dictionary_extra")
    @classmethod
    def _check_radius_dictionary(cls, v: str | None) -> str | None:
        return normalize_radius_dictionary(v)

    @model_validator(mode="after")
    def _check_radius(self) -> "TacacsNgSettingCreate":
        check_radius_ports(self)
        return self


# Validated on Create/Update only: Public and the table model also inherit
# Base, and a stored value must stay readable even if the rules tighten.
class TacacsNgSettingUpdate(TacacsNgSettingBase):
    @field_validator(
        "access_logfile_destination",
        "authentication_logfile_destination",
        "authorization_logfile_destination",
        "accounting_logfile_destination",
    )
    @classmethod
    def _check_log_destination(cls, v: str, info: ValidationInfo) -> str:
        return check_destination(info.field_name, v)

    @field_validator("remote_syslog_destination")
    @classmethod
    def _check_remote_syslog(cls, v: str) -> str:
        return check_remote_syslog_destination(v)

    @field_validator("radius_dictionary_extra")
    @classmethod
    def _check_radius_dictionary(cls, v: str | None) -> str | None:
        return normalize_radius_dictionary(v)


# Database model, database table inferred from class name
class TacacsNgSetting(TacacsNgSettingBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


# Properties to return via API, id is always required
class TacacsNgSettingPublic(TacacsNgSettingBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    # Report what the generated config writes to, not a stored value that
    # no longer decides anything (#465).
    @model_validator(mode="after")
    def _derived_log_destinations(self) -> "TacacsNgSettingPublic":
        for field, value in log_destinations().items():
            setattr(self, field, value)
        return self


class TacacsNgSettingsPublic(SQLModel):
    data: list[TacacsNgSettingPublic]
    count: int


class MavisBase(SQLModel):
    mavis_key: str = Field(index=True, unique=True, max_length=255)
    mavis_value: str = Field(max_length=255)


class MavisCreate(MavisBase):
    pass


class MavisUpdate(MavisBase):
    pass


# Database model, database table inferred from class name
class Mavis(MavisBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


# Properties to return via API, id is always required
class MavisPublic(MavisBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class MavisesPublic(SQLModel):
    data: list[MavisPublic]
    count: int


class MavisPreviewPublic(SQLModel):
    data: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class HostBase(SQLModel):
    name: str = Field(index=True, unique=True, max_length=255)
    ipv4_address: str | None = None
    ipv6_address: str | None = None
    secret_key: str | None = Field(default=None, max_length=255)
    # RADIUS shared secret. tac_plus-ng answers RADIUS only for a host with
    # one (own or inherited from `parent`), and only while RADIUS is enabled.
    radius_secret_key: str | None = Field(default=None, max_length=255)
    welcome_banner: str | None = None
    reject_banner: str | None = None
    motd_banner: str | None = None
    failed_authentication_banner: str | None = None
    parent: str | None = None
    generate_config: bool = Field(default=True)
    description: str | None = None


def _require_key_or_parent(host: "HostBase") -> "HostBase":
    # A host without a parent has nothing to inherit its key from. A
    # RADIUS-only device (e.g. MikroTik) has a RADIUS secret and no TACACS+ key.
    if not host.secret_key and not host.radius_secret_key and not host.parent:
        raise ValueError(
            "secret_key or radius_secret_key is required unless a parent host is set"
        )
    return host


# Keys are written into the config as `key = "<value>"`: a quote, backslash or
# line break would end the string and let the rest add arbitrary config.
_UNSAFE_KEY = re.compile(r'["\\\r\n]')


def check_host_key(value: str | None) -> str | None:
    if value and _UNSAFE_KEY.search(value):
        raise ValueError("Keys can't contain quotes, backslashes or line breaks.")
    return value


class HostCreate(HostBase):
    # Names are checked on Create only; crud.hosts.update_host checks a name
    # or parent that changes, so a stored row stays editable (#442).
    @field_validator("name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        return check_config_name(v, "Host name")

    @field_validator("parent")
    @classmethod
    def _check_parent(cls, v: str | None) -> str | None:
        return check_config_name(v, "Parent host") if v else v

    @field_validator("secret_key", "radius_secret_key")
    @classmethod
    def _check_key(cls, v: str | None) -> str | None:
        return check_host_key(v)

    @model_validator(mode="after")
    def _check_key_or_parent(self) -> "HostCreate":
        _require_key_or_parent(self)
        return self


class HostUpdate(HostBase):
    @field_validator("secret_key", "radius_secret_key")
    @classmethod
    def _check_key(cls, v: str | None) -> str | None:
        return check_host_key(v)

    @model_validator(mode="after")
    def _check_key_or_parent(self) -> "HostUpdate":
        _require_key_or_parent(self)
        return self


# Database model, database table inferred from class name
class Host(HostBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


# Properties to return via API, id is always required
class HostPublic(HostBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class HostsPublic(SQLModel):
    data: list[HostPublic]
    count: int


class TacacsGroupBase(SQLModel):
    group_name: str = Field(index=True, unique=True, max_length=255)
    generate_config: bool = Field(default=True)
    description: str | None = None


class TacacsGroupCreate(TacacsGroupBase):
    # crud.tacacs_groups.update_tacacs_group checks a changed name (#442).
    @field_validator("group_name")
    @classmethod
    def _check_group_name(cls, v: str) -> str:
        return check_config_name(v, "Group name")


class TacacsGroupUpdate(TacacsGroupBase):
    pass


# Database model, database table inferred from class name
class TacacsGroup(TacacsGroupBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


# Properties to return via API, id is always required
class TacacsGroupPublic(TacacsGroupBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class TacacsGroupsPublic(SQLModel):
    data: list[TacacsGroupPublic]
    count: int


# -- Tacacs User Table ---
class TacacsUserBase(SQLModel):
    username: str = Field(index=True, unique=True, max_length=255)
    password_type: str = Field(index=True, max_length=255)
    member: str = Field(index=True, max_length=255)
    generate_config: bool = Field(default=True)
    description: str | None = None
    password: str | None = None
    email: str | None = Field(default=None, max_length=255)
    # Last day the account may log in. Past this date the user is left out of the
    # generated config (takes effect on the next Generate + Activate).
    account_expires_at: date | None = None


_email_adapter: TypeAdapter[EmailStr] = TypeAdapter(EmailStr)


def _normalise_email(value: str | None) -> str | None:
    """Blank -> None; anything else must be a syntactically valid address.

    Applied on Create/Update only, not on Base: the table and Public models also
    inherit Base, and validating there would make a row with a malformed stored
    address unreadable.
    """
    if value is None or not value.strip():
        return None
    return str(_email_adapter.validate_python(value.strip()))


# tac_plus-ng password types the generator writes (`password login = <type>`).
# The type is written unquoted, so any other text could add config.
TACACS_PASSWORD_TYPES = frozenset({"clear", "crypt", "mavis"})


def check_password_type(value: str | None) -> str | None:
    if value is not None and value not in TACACS_PASSWORD_TYPES:
        raise ValueError(
            "password_type must be one of: "
            + ", ".join(sorted(TACACS_PASSWORD_TYPES))
            + "."
        )
    return value


def check_clear_password(password_type: str | None, password: str | None) -> None:
    """A `clear` password is written as `password login = clear "<value>"` (and
    the chap / ms-chap lines), so a quote, backslash or line break would end
    the string and let the rest add config inside the `user { }` block. A
    `crypt` password is hashed before it is stored and a `mavis` one is never
    written, so only `clear` is checked.

    Run on the merged row for an update: the PUT is partial, and switching an
    existing password to `clear` must be checked too.
    """
    if password_type == "clear" and password and _UNSAFE_KEY.search(password):
        raise ValueError(
            "A clear password can't contain quotes, backslashes or line breaks."
        )


class TacacsUserCreate(TacacsUserBase):
    password: str | None = Field(default=None, max_length=255)

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str | None) -> str | None:
        return _normalise_email(value)

    @field_validator("password_type")
    @classmethod
    def _check_password_type(cls, value: str) -> str:
        check_password_type(value)
        return value

    # crud.tacacs_users.update_tacacs_user checks changed values (#442).
    @field_validator("username")
    @classmethod
    def _check_username(cls, value: str) -> str:
        return check_config_name(value, "Username")

    @field_validator("member")
    @classmethod
    def _check_member(cls, value: str) -> str:
        return normalize_member(value)

    @model_validator(mode="after")
    def _check_clear_password(self) -> "TacacsUserCreate":
        check_clear_password(self.password_type, self.password)
        return self


class TacacsUserUpdate(SQLModel):
    username: str | None = Field(default=None, max_length=255)
    password_type: str | None = Field(default=None, max_length=255)
    member: str | None = Field(default=None, max_length=255)
    description: str | None = None
    generate_config: bool | None = Field(default=None)
    password: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    account_expires_at: date | None = None

    @field_validator("email")
    @classmethod
    def _check_email(cls, value: str | None) -> str | None:
        return _normalise_email(value)

    @field_validator("password_type")
    @classmethod
    def _check_password_type(cls, value: str | None) -> str | None:
        return check_password_type(value)


# Database model, database table inferred from class name
class TacacsUser(TacacsUserBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    password: str | None = Field(default=None, max_length=255)
    last_authenticated_at: datetime | None = Field(sa_type=TZ_DATETIME, default=None)


# Properties to return via API — password is explicitly excluded
class TacacsUserPublic(SQLModel):
    id: uuid.UUID
    username: str
    password_type: str
    member: str
    generate_config: bool = True
    description: str | None = None
    email: str | None = None
    account_expires_at: date | None = None
    last_authenticated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class TacacsUsersPublic(SQLModel):
    data: list[TacacsUserPublic]
    count: int


# -- TacacsService Table ---
class TacacsServiceBase(SQLModel):
    name: str = Field(index=True, unique=True, max_length=255)
    generate_config: bool = Field(default=True)
    description: str | None = None


class TacacsServiceCreate(TacacsServiceBase):
    pass


class TacacsServiceUpdate(TacacsServiceBase):
    pass


# Database model, database table inferred from class name
class TacacsService(TacacsServiceBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


# Properties to return via API, id is always required
class TacacsServicePublic(TacacsServiceBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class TacacsServicesPublic(SQLModel):
    data: list[TacacsServicePublic]
    count: int


# -- Begin Profile and Profile Script Tables --
# -- Profile Table ---
class ProfileBase(SQLModel):
    name: str = Field(index=True, unique=True, max_length=255)
    # Fallback action after the structured scripts; not emitted for a raw
    # script, which ends with its own permit/deny.
    action: str = Field(index=True, max_length=255)
    generate_config: bool = Field(default=True)
    description: str | None = None
    # Raw tac_plus-ng text for the profile's `script { }` body (#359). Set =
    # raw mode: emitted verbatim in place of Profile Scripts, which a raw
    # profile may not have.
    raw_script: str | None = Field(
        default=None, sa_column=Column(sa.Text, nullable=True)
    )


class ProfileCreate(ProfileBase):
    # Checked here for new text only, never on Base, so a stored row that an
    # older or newer check would reject stays readable.
    @model_validator(mode="after")
    def _check_raw_script(self) -> "ProfileCreate":
        check_profile_name(self.name)
        check_action(self.action, "Profile action")
        self.raw_script = normalize_raw_script(self.raw_script)
        return self


class ProfileUpdate(ProfileBase):
    # Only cleaned here. crud.profiles.update_profile checks the text when it
    # differs from what is stored, so a partial update (MCP update_entity
    # merges the stored row) can still rename or disable a profile whose
    # stored text a newer check would reject.
    @model_validator(mode="after")
    def _clean_raw_script(self) -> "ProfileUpdate":
        text = self.raw_script
        if text is not None:
            text = text.strip("\n").rstrip()
            self.raw_script = text if text.strip() else None
        return self


# Database model, database table inferred from class name
class Profile(ProfileBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    profile_scripts: list["ProfileScript"] = Relationship(
        back_populates="profile", cascade_delete=True
    )


# Properties to return via API, id is always required
class ProfilePreviewPublic(SQLModel):
    data: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ProfileRawCheck(SQLModel):
    """A raw script to syntax-check in the full config before saving it."""

    id: uuid.UUID | None = None  # the profile being edited; None for a new one
    name: str = Field(min_length=1, max_length=255)
    raw_script: str

    @field_validator("name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        return check_profile_name(v)


class ProfileRawCheckResult(SQLModel):
    status: str  # success / error
    message: str
    line: int  # line in the full candidate config, 0 when unknown
    script_line: int | None = None  # the same line within the raw script


class ProfilePublic(ProfileBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class ProfilesPublic(SQLModel):
    data: list[ProfilePublic]
    count: int


class ProfileNamePublic(SQLModel):
    """A profile name a ruleset can assign, from a row or the `profile` option."""

    name: str
    source: Literal["profile", "config_option"]
    description: str | None = None


class ProfileNamesPublic(SQLModel):
    data: list[ProfileNamePublic]
    count: int


# -- Profile Script  Table ---
class ProfileScriptBase(SQLModel):
    condition: str = Field(index=True, max_length=255)
    key: str = Field(index=True, max_length=255)
    value: str = Field(index=True, max_length=255)
    action: str = Field(index=True, max_length=255)
    description: str | None = None
    profile_id: uuid.UUID | None = None


class ProfileScriptCreate(ProfileScriptBase):
    # 0-based index among siblings. Omit on create to append at the end; on
    # update, omit to keep the current place.
    position: int | None = Field(default=None, ge=0)

    # crud.profilescripts.update_profilescript checks a changed action (#442).
    @field_validator("action")
    @classmethod
    def _check_action(cls, v: str) -> str:
        return check_action(v, "Script action")


class ProfileScriptUpdate(ProfileScriptBase):
    # 0-based index among siblings. Omit on create to append at the end; on
    # update, omit to keep the current place.
    position: int | None = Field(default=None, ge=0)


# Database model, database table inferred from class name
class ProfileScript(ProfileScriptBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # Evaluation order: tac_plus-ng stops at the first matching permit/deny.
    position: int = Field(
        default=0, nullable=False, sa_column_kwargs={"server_default": "0"}
    )
    profile_id: uuid.UUID = Field(
        foreign_key="profile.id", nullable=False, ondelete="CASCADE"
    )
    profile: Profile | None = Relationship(back_populates="profile_scripts")

    profile_script_sets: list["ProfileScriptSet"] = Relationship(
        back_populates="profile_script",
        cascade_delete=True,
    )


# Properties to return via API, id is always required
class ProfileScriptPublic(ProfileScriptBase):
    id: uuid.UUID
    position: int
    profile_id: uuid.UUID
    profile_name: str | None = None
    created_at: datetime
    updated_at: datetime


class ProfileScriptsPublic(SQLModel):
    data: list[ProfileScriptPublic]
    count: int


# -- Profile Script Set Table ---
class ProfileScriptSetBase(SQLModel):
    key: str = Field(index=True, max_length=255)
    value: str
    description: str | None = None
    profilescript_id: uuid.UUID


class ProfileScriptSetCreate(ProfileScriptSetBase):
    pass


class ProfileScriptSetUpdate(ProfileScriptSetBase):
    pass


# Database model, database table inferred from class name
class ProfileScriptSet(ProfileScriptSetBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    profilescript_id: uuid.UUID = Field(
        foreign_key="profilescript.id",
        nullable=False,
        ondelete="CASCADE",
    )
    profile_script: "ProfileScript" = Relationship(back_populates="profile_script_sets")


# Properties to return via API, id is always required
class ProfileScriptSetPublic(ProfileScriptSetBase):
    id: uuid.UUID
    profile_id: uuid.UUID | None = None
    profile_name: str | None = None
    profilescript_block: str | None = None
    created_at: datetime
    updated_at: datetime


class ProfileScriptSetsPublic(SQLModel):
    data: list[ProfileScriptSetPublic]
    count: int


# -- End Profile and Profile Script Tables --


# -- Begin Ruleset Table --
# -- Ruleset Table ---
class RulesetBase(SQLModel):
    name: str = Field(index=True, unique=True, max_length=255)
    enabled: str = Field(default="yes")
    action: str = Field(index=True, max_length=255)
    generate_config: bool = Field(default=True)
    description: str | None = None


class RulesetCreate(RulesetBase):
    # 0-based index among siblings. Omit on create to append at the end; on
    # update, omit to keep the current place.
    position: int | None = Field(default=None, ge=0)

    # crud.rulesets.update_ruleset checks changed values (#442).
    @field_validator("name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        return check_config_name(v, "Ruleset name")

    @field_validator("action")
    @classmethod
    def _check_action(cls, v: str) -> str:
        return check_action(v, "Ruleset action")


class RulesetUpdate(RulesetBase):
    # 0-based index among siblings. Omit on create to append at the end; on
    # update, omit to keep the current place.
    position: int | None = Field(default=None, ge=0)


# Database model, database table inferred from class name
class Ruleset(RulesetBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # Evaluation order: tac_plus-ng stops at the first matching permit/deny.
    position: int = Field(
        default=0, nullable=False, sa_column_kwargs={"server_default": "0"}
    )
    ruleset_scripts: list["RulesetScript"] = Relationship(
        back_populates="ruleset", cascade_delete=True
    )


# Properties to return via API, id is always required
class RulesetPreviewPublic(SQLModel):
    data: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class RulesetPublic(RulesetBase):
    id: uuid.UUID
    position: int
    created_at: datetime
    updated_at: datetime


class RulesetsPublic(SQLModel):
    data: list[RulesetPublic]
    count: int


# -- Ruleset Script  Table ---
class RulesetScriptBase(SQLModel):
    condition: str = Field(index=True, max_length=255)
    key: str = Field(index=True, max_length=255)
    value: str = Field(index=True, max_length=255)
    action: str = Field(index=True, max_length=255)
    description: str | None = None
    ruleset_id: uuid.UUID = Field(nullable=False)


class RulesetScriptCreate(RulesetScriptBase):
    # 0-based index among siblings. Omit on create to append at the end; on
    # update, omit to keep the current place.
    position: int | None = Field(default=None, ge=0)

    # crud.rulesetscripts.update_rulesetscript checks a changed action (#442).
    @field_validator("action")
    @classmethod
    def _check_action(cls, v: str) -> str:
        return check_action(v, "Script action")


class RulesetScriptUpdate(RulesetScriptBase):
    # 0-based index among siblings. Omit on create to append at the end; on
    # update, omit to keep the current place.
    position: int | None = Field(default=None, ge=0)


# Database model, database table inferred from class name
class RulesetScript(RulesetScriptBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # Evaluation order: tac_plus-ng stops at the first matching permit/deny.
    position: int = Field(
        default=0, nullable=False, sa_column_kwargs={"server_default": "0"}
    )
    ruleset_id: uuid.UUID = Field(
        foreign_key="ruleset.id", nullable=False, ondelete="CASCADE"
    )
    ruleset: Ruleset | None = Relationship(back_populates="ruleset_scripts")

    ruleset_script_sets: list["RulesetScriptSet"] = Relationship(
        back_populates="ruleset_script", cascade_delete=True
    )


# Properties to return via API, id is always required
class RulesetScriptPublic(RulesetScriptBase):
    id: uuid.UUID
    position: int
    ruleset_name: str | None = None
    created_at: datetime
    updated_at: datetime


class RulesetScriptsPublic(SQLModel):
    data: list[RulesetScriptPublic]
    count: int


# -- Ruleset Script Set  Table ---
class RulesetScriptSetBase(SQLModel):
    key: str = Field(index=True, max_length=255)
    value: str = Field(index=True, max_length=255)
    description: str | None = None
    rulesetscript_id: uuid.UUID


class RulesetScriptSetCreate(RulesetScriptSetBase):
    pass


class RulesetScriptSetUpdate(RulesetScriptSetBase):
    pass


# Database model, database table inferred from class name
class RulesetScriptSet(RulesetScriptSetBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    rulesetscript_id: uuid.UUID = Field(
        foreign_key="rulesetscript.id",
        nullable=False,
        ondelete="CASCADE",
    )
    ruleset_script: RulesetScript | None = Relationship(
        back_populates="ruleset_script_sets"
    )


# Properties to return via API, id is always required
class RulesetScriptSetPublic(RulesetScriptSetBase):
    id: uuid.UUID
    ruleset_id: uuid.UUID | None = None
    ruleset_name: str | None = None
    rulesetscript_block: str | None = None
    created_at: datetime
    updated_at: datetime


class RulesetScriptSetsPublic(SQLModel):
    data: list[RulesetScriptSetPublic]
    count: int


class PositionMove(SQLModel):
    """Target of a reorder: the 0-based index among siblings, clamped to bounds."""

    position: int = Field(ge=0)


# --- End of TACACS+ Configuration Tables ---


# -- Tacacs Config File Table ---
class TacacsConfigBase(SQLModel):
    filename: str = Field(index=True, unique=True, max_length=255)
    description: str | None = None


class TacacsConfigCreate(TacacsConfigBase):
    filename: str = Field(index=True, unique=True, max_length=30)


class TacacsConfigUpdate(TacacsConfigBase):
    filename: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None)
    data: str | None = Field(default=None)
    active: bool | None = Field(default=None)


# Database model, database table inferred from class name
class TacacsConfig(TacacsConfigBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    active: bool = Field(default=False)
    # The saved config text, replicated with the row so an HA standby can run
    # exactly what was activated instead of regenerating from the live DB.
    # NULL for configs saved before this column existed.
    config_text: str | None = Field(
        default=None, sa_column=Column(sa.Text, nullable=True)
    )


# Properties to return via API, id is always required
class TacacsConfigPreviewPublic(SQLModel):
    created_at: datetime
    data: str | None = None
    updated_at: datetime


class DefaultCredentialFinding(SQLModel):
    """A TACACS+ user or host that still uses the public demo secret."""

    kind: Literal["tacacs_user", "host"]
    id: uuid.UUID
    name: str


class DefaultCredentialsPublic(SQLModel):
    data: list[DefaultCredentialFinding]
    count: int


class TacacsConfigPublic(TacacsConfigBase):
    id: uuid.UUID
    active: bool
    created_at: datetime
    updated_at: datetime
    data: str | None = None


class TacacsConfigsPublic(SQLModel):
    data: list[TacacsConfigPublic]
    count: int


# -- Tacacs Log File Table ---
class TacacsLogBase(SQLModel):
    filename: str = Field(index=True, max_length=255)
    filepath: str = Field(index=True, max_length=1024)
    created_at: datetime = Field(sa_type=TZ_DATETIME, default_factory=_utc_now)


class TacacsLogCreate(TacacsLogBase):
    pass


class TacacsLogUpdate(TacacsLogBase):
    pass


# Database model, database table inferred from class name
class TacacsLog(TacacsLogBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    updated_at: datetime = Field(
        sa_type=TZ_DATETIME,
        default_factory=_utc_now,
        sa_column_kwargs={"onupdate": _utc_now},
    )


# Properties to return via API, id is always required
class TacacsLogPublic(TacacsLogBase):
    id: uuid.UUID
    updated_at: datetime
    data: str | None = None
    # Set by GET /tacacs_logs/{id}: `data` holds only the last `shown_lines` of
    # `total_lines` (matching lines when searching), so a large file cannot
    # freeze the browser (#371). The full file is at /{id}/download.
    total_lines: int | None = None
    shown_lines: int | None = None


class TacacsLogsPublic(SQLModel):
    data: list[TacacsLogPublic]
    count: int


class TacacsLogEvent(SQLModel):
    timestamp: str
    log_type: str  # "authentication" | "authorization" | "accounting"
    # None when the device sent no username (#400): such lines are shown, not dropped.
    username: str | None
    nas_ip: str
    # The client as the device reported it: an IP address, free text such as
    # "console" or "localhost", or None when the device sent none (#400).
    client_ip: str | None = None
    result: str  # "success" | "failed" | "permit" | "deny" | "start" | "stop"
    message: str
    command: str | None = (
        None  # extracted command/service from authorization/accounting messages
    )
    port: str | None = None  # tty/port (e.g. vty14, tty0)
    session_id: str | None = (
        None  # logical session grouping key (username+nas_ip+client_ip+port)
    )
    # "tacacs" | "radius": RADIUS lines share the authentication and
    # accounting files (core/tacacs_log_parse.log_protocol).
    protocol: str = "tacacs"


class TacacsLogEventsPublic(SQLModel):
    data: list[TacacsLogEvent]
    count: int


class TacacsLogTypeSummary(SQLModel):
    success: int = 0
    failed: int = 0
    permit: int = 0
    deny: int = 0
    start: int = 0
    stop: int = 0
    total: int = 0


class TacacsLogDailySummary(SQLModel):
    date: str
    authentication: TacacsLogTypeSummary
    authorization: TacacsLogTypeSummary
    accounting: TacacsLogTypeSummary
    excluded_users: list[str] = []


class TacacsLogLatestDate(SQLModel):
    date: str


# -- Tacacs Custom Section Table ---
class ConfigurationOptionBase(SQLModel):
    name: str = Field(index=True, unique=True, max_length=255)
    config_option: str
    description: str | None = None


class ConfigurationOptionCreate(ConfigurationOptionBase):
    pass


class ConfigurationOptionUpdate(ConfigurationOptionBase):
    pass


# Database model, database table inferred from class name
class ConfigurationOption(ConfigurationOptionBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


# Properties to return via API, id is always required


class ConfigurationOptionPublic(ConfigurationOptionBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class ConfigurationOptionsPublic(SQLModel):
    data: list[ConfigurationOptionPublic]
    count: int


# -- Authentication Statistics Table ---
class AuthenticationStatisticsBase(SQLModel):
    node_name: str = Field(default="primary", index=True, max_length=255)
    username: str = Field(index=True, max_length=255)
    nas_ip: str = Field(index=True, max_length=1024)
    user_source_ip: str = Field(index=True, max_length=1024)
    success_count: int = Field(default=0)
    fail_count: int = Field(default=0)
    # The calendar day of the log file the counts come from, in the log
    # timezone. A plain date: a timestamp here was shifted a day by the
    # PostgreSQL session timezone (#356).
    log_date: date


class AuthenticationStatisticsCreate(AuthenticationStatisticsBase):
    pass


class AuthenticationStatisticsUpdate(AuthenticationStatisticsBase):
    pass


# Database model, database table inferred from class name
class AuthenticationStatistics(
    AuthenticationStatisticsBase, TimestampModel, table=True
):
    __table_args__ = (
        UniqueConstraint(
            "username",
            "nas_ip",
            "user_source_ip",
            "log_date",
            "node_name",
            name="uq_authenticationstatistics_username_nas_ip_src_ip_log_date_nod",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


# Properties to return via API, id is always required
class AuthenticationStatisticPublic(AuthenticationStatisticsBase):
    id: uuid.UUID
    updated_at: datetime


class AuthenticationStatisticsPublic(SQLModel):
    data: list[AuthenticationStatisticPublic]
    count: int


# -- Authentication Hourly Statistics Table ---
class AuthenticationHourlyStatistics(TimestampModel, table=True):
    """
    Logins per user and hour of day, in the log timezone.

    The baseline for the "Login at Unusual Hour" alert rule: it needs to know
    at which hours a user normally logs in, which the per-day statistics
    cannot tell. Collected on every stats run whether or not the rule is on,
    so the baseline is ready the day an admin enables it.
    """

    __table_args__ = (
        UniqueConstraint(
            "username",
            "log_date",
            "hour",
            "node_name",
            name="uq_authenticationhourlystatistics_user_date_hour_node",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    node_name: str = Field(default="primary", index=True, max_length=255)
    username: str = Field(index=True, max_length=255)
    # Calendar day of the log file, in the log timezone (same as the other
    # statistics tables, #356).
    log_date: date = Field(index=True)
    hour: int  # 0-23, the hour tac_plus-ng stamped on the line
    success_count: int = Field(default=0)
    fail_count: int = Field(default=0)


# -- Authrorization Statistics Table ---
class AuthorizationStatisticsBase(SQLModel):
    node_name: str = Field(default="primary", index=True, max_length=255)
    username: str = Field(index=True, max_length=255)
    nas_ip: str = Field(index=True, max_length=1024)
    user_source_ip: str = Field(index=True, max_length=1024)
    permit_count: int = Field(default=0)
    deny_count: int = Field(default=0)
    # The calendar day of the log file the counts come from, in the log
    # timezone. A plain date: a timestamp here was shifted a day by the
    # PostgreSQL session timezone (#356).
    log_date: date


class AuthorizationStatisticsCreate(AuthorizationStatisticsBase):
    pass


class AuthorizationStatisticsUpdate(AuthorizationStatisticsBase):
    pass


# Database model, database table inferred from class name
class AuthorizationStatistics(AuthorizationStatisticsBase, TimestampModel, table=True):
    __table_args__ = (
        UniqueConstraint(
            "username",
            "nas_ip",
            "user_source_ip",
            "log_date",
            "node_name",
            name="uq_authorizationstatistics_username_nas_ip_src_ip_log_date_node",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


# Properties to return via API, id is always required
class AuthorizationStatisticPublic(AuthorizationStatisticsBase):
    id: uuid.UUID
    updated_at: datetime


class AuthorizationStatisticsPublic(SQLModel):
    data: list[AuthorizationStatisticPublic]
    count: int


# --- Accounting Statistics Table ---
class AccountingStatisticsBase(SQLModel):
    node_name: str = Field(default="primary", index=True, max_length=255)
    username: str = Field(index=True, max_length=255)
    nas_ip: str = Field(index=True, max_length=1024)
    user_source_ip: str = Field(index=True, max_length=1024)
    start_count: int = Field(default=0)
    stop_count: int = Field(default=0)
    # The calendar day of the log file the counts come from, in the log
    # timezone. A plain date: a timestamp here was shifted a day by the
    # PostgreSQL session timezone (#356).
    log_date: date


class AccountingStatisticsCreate(AccountingStatisticsBase):
    pass


class AccountingStatisticsUpdate(AccountingStatisticsBase):
    pass


# Database model, database table inferred from class name
class AccountingStatistics(AccountingStatisticsBase, TimestampModel, table=True):
    __table_args__ = (
        UniqueConstraint(
            "username",
            "nas_ip",
            "user_source_ip",
            "log_date",
            "node_name",
            name="uq_accountingstatistics_username_nas_ip_src_ip_log_date_node",
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


# Properties to return via API, id is always required
class AccountingStatisticPublic(AccountingStatisticsBase):
    id: uuid.UUID
    updated_at: datetime


class AccountingStatisticsPublic(SQLModel):
    data: list[AccountingStatisticPublic]
    count: int


# --- End of Accounting Statistics Table ---


# --- Statistics exclusions ---
# Usernames (service / automation accounts) left out of the AAA statistics and
# dashboards. Read-side only: nothing here reaches tac_plus-ng, the raw logs,
# the log viewer, alerting, anomaly scoring or SIEM forwarding.

# The log parsers only ever capture usernames matching [\w.-]+, so a pattern is
# that charset plus `*` as a wildcard.
_STATS_EXCLUSION_PATTERN_RE = re.compile(r"^[\w.*-]+$")


def _normalize_stats_exclusion_pattern(value: str) -> str:
    pattern = (value or "").strip().lower()
    if not pattern:
        raise ValueError("Pattern is required.")
    if not _STATS_EXCLUSION_PATTERN_RE.match(pattern):
        raise ValueError(
            "Pattern may only contain letters, digits, '_', '.', '-' and '*' "
            "as a wildcard."
        )
    if not pattern.strip("*"):
        raise ValueError("A pattern made only of '*' would exclude every user.")
    return pattern


class StatsExcludedUserBase(SQLModel):
    # Lower-cased username or glob ("svc_*"); matched case-insensitively.
    pattern: str = Field(max_length=255)
    note: str | None = Field(default=None, max_length=1024)


class StatsExcludedUserCreate(StatsExcludedUserBase):
    # Validated on the create payload only, as with ApiKeyCreate: a stored row
    # that a later build would reject must stay readable and deletable.
    @field_validator("pattern")
    @classmethod
    def _validate_pattern(cls, value: str) -> str:
        return _normalize_stats_exclusion_pattern(value)


class StatsExcludedUser(StatsExcludedUserBase, TimestampModel, table=True):
    pattern: str = Field(max_length=255, unique=True, index=True)
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class StatsExcludedUserPublic(StatsExcludedUserBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class StatsExcludedUsersPublic(SQLModel):
    data: list[StatsExcludedUserPublic]
    count: int


# --- End of Statistics exclusions ---


class AaaStatisticsTodayPublic(SQLModel):
    authentication_failed_count_by_user: list[dict] = []
    authentication_success_count_by_user: list[dict] = []
    authorization_deny_count_by_user: list[dict] = []
    authentication_success_count_by_user_source_ip: list[dict] = []
    last_7_days_authentication_success: list[dict] = []
    last_7_days_authentication_fail: list[dict] = []
    last_7_days_authorization_permit: list[dict] = []
    last_7_days_authorization_deny: list[dict] = []
    last_7_days_accounting_start: list[dict] = []
    last_7_days_accounting_stop: list[dict] = []
    today: str | None = None
    today_total_authentication_events: int = 0
    today_list_authentication_details: list[dict] = []
    today_unique_user_nas_client_combinations: int = 0
    today_successful_logins: int = 0
    today_failed_logins: int = 0
    today_unique_user_source_ip_count: int = 0
    today_unique_nas_ip_count: int = 0

    today_authentication_failed_count_by_user: list[dict] = []
    today_authentication_success_count_by_user: list[dict] = []
    today_authentication_success_count_by_user_source_ip: list[dict] = []
    today_authentication_success_count_by_nas_ip: list[dict] = []
    # Patterns that were applied to these numbers; empty when none are
    # configured or the caller asked for include_excluded=true.
    excluded_users: list[str] = []


class AaaStatisticsDateRangePublic(SQLModel):
    authentication_failed_count_by_user: list[dict] = []
    authentication_success_count_by_user: list[dict] = []
    authorization_deny_count_by_user: list[dict] = []
    authentication_success_count_by_user_source_ip: list[dict] = []
    authentication_success_count_by_nas_ip: list[dict] = []
    last_range_days_authentication_success: list[dict] = []
    last_range_days_authentication_fail: list[dict] = []
    last_range_days_authorization_permit: list[dict] = []
    last_range_days_authorization_deny: list[dict] = []
    last_range_days_accounting_start: list[dict] = []
    last_range_days_accounting_stop: list[dict] = []
    excluded_users: list[str] = []


# --- WebAuthn / Passkey Tables ---


class WebAuthnCredential(SQLModel, table=True):
    __tablename__ = "webauthncredential"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    credential_id: bytes = Field(
        sa_column=Column(sa.LargeBinary, unique=True, index=True, nullable=False)
    )
    public_key: bytes = Field(sa_column=Column(sa.LargeBinary, nullable=False))
    sign_count: int = Field(default=0, nullable=False)
    name: str | None = Field(default=None, max_length=100)
    created_at: datetime = Field(
        sa_type=TZ_DATETIME, default_factory=_utc_now, nullable=False
    )
    last_used_at: datetime | None = Field(sa_type=TZ_DATETIME, default=None)

    user: User | None = Relationship(back_populates="webauthn_credentials")


class WebAuthnChallenge(SQLModel, table=True):
    __tablename__ = "webauthchallenge"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    challenge: bytes = Field(sa_column=Column(sa.LargeBinary, nullable=False))
    user_id: uuid.UUID | None = Field(default=None, index=True)
    expires_at: datetime = Field(
        sa_column=Column(sa.DateTime(timezone=True), nullable=False)
    )
    created_at: datetime = Field(
        sa_type=TZ_DATETIME, default_factory=_utc_now, nullable=False
    )


# WebAuthn API schemas
class WebAuthnCredentialPublic(SQLModel):
    id: uuid.UUID
    credential_id: str  # base64url-encoded
    name: str | None
    created_at: datetime
    last_used_at: datetime | None


class WebAuthnCredentialsPublic(SQLModel):
    data: list[WebAuthnCredentialPublic]
    count: int


class PasskeyRegisterCompleteRequest(SQLModel):
    credential: dict  # type: ignore[type-arg]
    name: str | None = Field(default=None, max_length=100)


class PasskeyAuthenticateCompleteRequest(SQLModel):
    credential: dict  # type: ignore[type-arg]


# --- Auth Provider Config Table ---


class AuthProviderConfig(SQLModel, table=True):
    __tablename__ = "authproviderconfig"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    provider: str = Field(unique=True, index=True, max_length=32)
    enabled: bool = Field(default=False)
    config_json: str = Field(default="{}")
    encrypted_secret: str | None = Field(default=None)
    created_at: datetime = Field(
        sa_type=TZ_DATETIME, default_factory=_utc_now, nullable=False
    )
    updated_at: datetime = Field(
        sa_type=TZ_DATETIME,
        default_factory=_utc_now,
        sa_column_kwargs={"onupdate": _utc_now},
    )


class AuthProviderConfigPublic(SQLModel):
    provider: str
    enabled: bool
    config: dict  # type: ignore[type-arg]
    secret_is_set: bool


class AuthProviderConfigUpdate(SQLModel):
    enabled: bool | None = None
    config: dict | None = None  # type: ignore[type-arg]
    secret: str | None = None

    @field_validator("secret")
    @classmethod
    def _empty_secret_means_unchanged(cls, value: str | None) -> str | None:
        # The UI omits the secret to keep the stored one; an empty string is
        # the same intent. Storing it would silently replace a working bind
        # password / client secret with "" (the "secret required" guard and
        # the audit's "Secret changed" both read "" as not provided).
        return value or None


class LdapServerDiagResult(SQLModel):
    server: str
    priority: int = 1
    ok: bool
    latency_ms: float | None = None
    tls_active: bool = False
    bind_ok: bool = False
    error: str | None = None


class LdapTestConnectionRequest(SQLModel):
    config: dict | None = None  # type: ignore[type-arg]
    secret: str | None = None


class LdapTestConnectionResponse(SQLModel):
    ok: bool
    active_server: str | None = None
    failover_occurred: bool = False
    servers: list[LdapServerDiagResult] = Field(default_factory=list)
    message: str


class LdapTestAuthRequest(SQLModel):
    username: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=255)
    config: dict | None = None  # type: ignore[type-arg]
    secret: str | None = None


class LdapTestAuthResponse(SQLModel):
    ok: bool
    server_used: str | None = None
    failover_occurred: bool = False
    user_dn: str | None = None
    ldap_id: str | None = None
    email: str | None = None
    full_name: str | None = None
    group_check_passed: bool | None = None
    required_group: str | None = None
    message: str


# Audit Logging


class AuditLogBase(SQLModel):
    action: str = Field(index=True, max_length=50)
    entity_type: str = Field(index=True, max_length=100)
    entity_id: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=1024)
    user_agent: str | None = Field(default=None, max_length=512)
    old_values: str | None = Field(
        default=None, sa_column=Column(sa.Text, nullable=True)
    )
    new_values: str | None = Field(
        default=None, sa_column=Column(sa.Text, nullable=True)
    )


class AuditLogCreate(AuditLogBase):
    # Request-derived text is cut to the column, not rejected: every route
    # builds this *after* its change is committed, so a ValidationError here
    # (a browser extension's 600-character User-Agent) would answer 500 and
    # leave the change live with no audit row. ``action`` / ``entity_type``
    # are code constants and stay strict.
    @field_validator("entity_id", "description", "user_agent", mode="before")
    @classmethod
    def _truncate_to_column(cls, value: Any, info: ValidationInfo) -> Any:
        limit = _AUDIT_TEXT_LIMITS[info.field_name or ""]
        return value[:limit] if isinstance(value, str) else value


_AUDIT_TEXT_LIMITS = {"entity_id": 255, "description": 1024, "user_agent": 512}


class AuditLog(AuditLogBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID | None = Field(default=None, index=True)
    user_email: str = Field(max_length=255)
    ip_address: str | None = Field(default=None, max_length=45)


class AuditLogPublic(AuditLogBase):
    id: uuid.UUID
    user_id: uuid.UUID | None
    user_email: str
    ip_address: str | None
    created_at: datetime


class AuditLogsPublic(SQLModel):
    data: list[AuditLogPublic]
    count: int


# ---------------------------------------------------------------------------
# Alert Rules
# ---------------------------------------------------------------------------


class AlertRuleBase(SQLModel):
    name: str = Field(index=True, max_length=255)
    description: str | None = Field(default=None, max_length=1024)
    enabled: bool = Field(default=True)
    log_type: str = Field(max_length=50)  # auth/authz/accounting/all/config
    condition_field: str = Field(
        max_length=100
    )  # username/nas_ip/client_ip/result/command/config_action
    condition_operator: str = Field(
        max_length=50
    )  # gt/lt/eq/contains/new_value/any_change/created/updated/deleted/activated
    threshold: float | None = Field(default=None)
    time_window_minutes: int = Field(default=10)
    severity: str = Field(default="medium", max_length=20)  # low/medium/high/critical
    cooldown_minutes: int = Field(default=60)
    is_system: bool = Field(default=False)


class AlertRuleCreate(AlertRuleBase):
    pass


class AlertRuleUpdate(SQLModel):
    name: str | None = None
    description: str | None = None
    enabled: bool | None = None
    log_type: str | None = None
    condition_field: str | None = None
    condition_operator: str | None = None
    threshold: float | None = None
    time_window_minutes: int | None = None
    severity: str | None = None
    cooldown_minutes: int | None = None


class AlertRule(AlertRuleBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    last_fired_at: datetime | None = Field(sa_type=TZ_DATETIME, default=None)
    alert_events: list["AlertEvent"] = Relationship(
        back_populates="alert_rule", cascade_delete=True
    )


class AlertRulePublic(AlertRuleBase):
    id: uuid.UUID
    last_fired_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AlertRulesPublic(SQLModel):
    data: list[AlertRulePublic]
    count: int


# ---------------------------------------------------------------------------
# Notification Channels
# ---------------------------------------------------------------------------


class NotificationChannelBase(SQLModel):
    name: str = Field(index=True, max_length=255)
    channel_type: str = Field(max_length=50)  # telegram/slack/discord/teams/webhook
    config_json: str = Field(default="{}")  # JSON: bot_token+chat_id or webhook_url
    enabled: bool = Field(default=True)


class NotificationChannelCreate(NotificationChannelBase):
    pass


class NotificationChannelUpdate(SQLModel):
    name: str | None = None
    channel_type: str | None = None
    config_json: str | None = None
    enabled: bool | None = None


class NotificationChannel(NotificationChannelBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # The database sets alertevent.channel_id to NULL on delete; the ORM must
    # neither delete the events nor load them to do it itself.
    alert_events: list["AlertEvent"] = Relationship(
        back_populates="notification_channel", passive_deletes=True
    )


class NotificationChannelPublic(NotificationChannelBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class NotificationChannelsPublic(SQLModel):
    data: list[NotificationChannelPublic]
    count: int


# ---------------------------------------------------------------------------
# Alert Events
# ---------------------------------------------------------------------------


class AlertEventBase(SQLModel):
    triggered_at: datetime = Field(sa_type=TZ_DATETIME, default_factory=_utc_now)
    payload_snapshot: str | None = Field(
        default=None, sa_column=Column(sa.Text, nullable=True)
    )
    # sent / failed: one row per channel the alert was dispatched to.
    # no_channel: the rule fired while no channel was enabled; one row, no
    # channel, so the history and payload survive a rollout without channels.
    status: str = Field(default="sent", max_length=20)
    error_message: str | None = Field(default=None, max_length=1024)


class AlertEvent(AlertEventBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    rule_id: uuid.UUID = Field(
        foreign_key="alertrule.id", nullable=False, ondelete="CASCADE", index=True
    )
    # NULL for no_channel events, and for events whose channel was deleted:
    # SET NULL keeps the history when a channel is removed or replaced.
    channel_id: uuid.UUID | None = Field(
        default=None,
        foreign_key="notificationchannel.id",
        nullable=True,
        ondelete="SET NULL",
        index=True,
    )
    alert_rule: AlertRule | None = Relationship(back_populates="alert_events")
    notification_channel: NotificationChannel | None = Relationship(
        back_populates="alert_events"
    )


class AlertEventPublic(AlertEventBase):
    id: uuid.UUID
    rule_id: uuid.UUID
    channel_id: uuid.UUID | None
    rule_name: str | None = None
    channel_name: str | None = None
    rule_severity: str | None = None
    created_at: datetime


class AlertEventsPublic(SQLModel):
    data: list[AlertEventPublic]
    count: int


class AlertStatisticsSeverityItem(SQLModel):
    severity: str
    count: int


class AlertStatisticsRuleItem(SQLModel):
    rule_name: str
    count: int


class AlertStatistics(SQLModel):
    total: int
    sent: int
    failed: int
    no_channel: int = 0
    by_severity: list[AlertStatisticsSeverityItem]
    by_rule: list[AlertStatisticsRuleItem]
    last_24h: int
    last_7d: int


# ---------------------------------------------------------------------------
# Anomaly Detection Results
# ---------------------------------------------------------------------------


class AnomalyDetectionResultBase(SQLModel):
    subject_type: str = Field(max_length=20)  # "username" | "nas_ip"
    subject_value: str = Field(max_length=255, index=True)
    scored_at: datetime = Field(sa_type=TZ_DATETIME, default_factory=_utc_now)
    anomaly_score: float
    is_anomaly: bool = Field(default=False)
    risk_level: str = Field(
        default="normal", max_length=20
    )  # normal/low/medium/high/critical
    feature_snapshot: str | None = Field(
        default=None, sa_column=Column(sa.Text, nullable=True)
    )


class AnomalyDetectionResult(AnomalyDetectionResultBase, TimestampModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class AnomalyDetectionResultPublic(AnomalyDetectionResultBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class AnomalyDetectionResultsPublic(SQLModel):
    data: list[AnomalyDetectionResultPublic]
    count: int
    count: int


class HaState(SQLModel, table=True):
    """Singleton row (id=1) tracking confirmed HA sync timestamps."""

    id: int = Field(default=1, primary_key=True)
    last_push_at: datetime | None = Field(
        sa_type=TZ_DATETIME, default=None, nullable=True
    )
    last_received_at: datetime | None = Field(
        sa_type=TZ_DATETIME, default=None, nullable=True
    )


# --- Multi-Node HA Config ---


class HaConfigBase(SQLModel):
    node_name: str = Field(default="primary", max_length=100)
    sync_mode: str = Field(default="auto", max_length=10)
    scheduler_enabled: bool = Field(default=True)
    stats_interval_minutes: int = Field(default=30)


class HaConfig(HaConfigBase, TimestampModel, table=True):
    """Singleton row (id=1). Written only on primary; replicated to standbys."""

    id: int = Field(default=1, primary_key=True)


class HaConfigUpdate(SQLModel):
    node_name: str | None = None
    sync_mode: Literal["auto", "manual"] | None = None
    scheduler_enabled: bool | None = None
    stats_interval_minutes: int | None = None


class HaConfigPublic(HaConfigBase):
    id: int
    updated_at: datetime


class HaPeerNodeBase(SQLModel):
    name: str = Field(max_length=100)
    url: str = Field(max_length=500)
    enabled: bool = Field(default=True)


class HaPeerNode(HaPeerNodeBase, TimestampModel, table=True):
    """One row per standby peer. Written only on primary."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class HaPeerNodeCreate(HaPeerNodeBase):
    pass


class HaPeerNodeUpdate(SQLModel):
    name: str | None = None
    url: str | None = None
    enabled: bool | None = None


class HaPeerNodePublic(HaPeerNodeBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class HaPeerNodesPublic(SQLModel):
    data: list[HaPeerNodePublic]
    count: int


class HaNodeState(SQLModel, table=True):
    """Per-peer sync state written only by the primary after each push."""

    peer_id: uuid.UUID = Field(
        primary_key=True,
        foreign_key="hapeernode.id",
        ondelete="CASCADE",
    )
    last_push_at: datetime | None = Field(
        sa_type=TZ_DATETIME, default=None, nullable=True
    )
    last_available: bool | None = Field(default=None, nullable=True)


# --- SIEM forwarding config ---

SIEM_TACACS_LOG_TYPES: tuple[str, ...] = (
    "access",
    "authentication",
    "authorization",
    "accounting",
)

_SYSLOG_HOST_RE = re.compile(r"^[A-Za-z0-9._:-]{1,255}$")


class SiemConfigBase(SQLModel):
    enabled: bool = Field(default=False)
    webhook_url: str | None = Field(default=None, max_length=1000)
    webhook_verify_tls: bool = Field(default=True)
    syslog_host: str | None = Field(default=None, max_length=255)
    syslog_port: int = Field(default=514)
    syslog_protocol: str = Field(default="udp", max_length=3)
    ship_access: bool = Field(default=False)
    ship_authentication: bool = Field(default=False)
    ship_authorization: bool = Field(default=False)
    ship_accounting: bool = Field(default=False)
    ship_audit: bool = Field(default=False)


class SiemConfig(SiemConfigBase, TimestampModel, table=True):
    """Singleton row (id=1). Written only on primary; replicated to standbys,
    whose SIEM shipper reads it from the replica."""

    id: int = Field(default=1, primary_key=True)
    webhook_token_encrypted: str | None = Field(default=None)


class SiemConfigPublic(SiemConfigBase):
    webhook_token_is_set: bool
    updated_at: datetime


class SiemConfigUpdate(SQLModel):
    enabled: bool | None = None
    webhook_url: str | None = None
    # None keeps the stored token, "" clears it.
    webhook_token: str | None = None
    webhook_verify_tls: bool | None = None
    syslog_host: str | None = None
    syslog_port: int | None = None
    syslog_protocol: Literal["udp", "tcp"] | None = None
    ship_access: bool | None = None
    ship_authentication: bool | None = None
    ship_authorization: bool | None = None
    ship_accounting: bool | None = None
    ship_audit: bool | None = None

    @field_validator("webhook_url")
    @classmethod
    def _check_webhook_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            return ""
        if len(v) > 1000:
            raise ValueError("Webhook URL is too long (max 1000 characters).")
        if not re.match(r"^https?://[^\s/?#]+", v, re.IGNORECASE):
            raise ValueError("Webhook URL must start with http:// or https://.")
        return v

    @field_validator("syslog_host")
    @classmethod
    def _check_syslog_host(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if v and not _SYSLOG_HOST_RE.match(v):
            raise ValueError("Syslog host must be a hostname or IP address.")
        return v

    @field_validator("syslog_port")
    @classmethod
    def _check_syslog_port(cls, v: int | None) -> int | None:
        if v is not None and not 1 <= v <= 65535:
            raise ValueError("Syslog port must be between 1 and 65535.")
        return v


class SiemSinkTestResult(SQLModel):
    sink: str  # "webhook" | "syslog"
    ok: bool
    error: str | None = None


class SiemTestResult(SQLModel):
    results: list[SiemSinkTestResult]


class SiemStatus(SQLModel):
    """Shipper status on the node that answered the request."""

    node_name: str
    node_role: str = "primary"
    running: bool
    updated_at: datetime | None = None
    last_event_at: datetime | None = None
    events_sent: dict[str, int] = Field(default_factory=dict)
    last_error: str | None = None
    last_error_at: datetime | None = None


# --- API Keys (machine credentials, currently used by the MCP server) ---


def _normalize_allowed_ips(value: str | None) -> str | None:
    """Validate a comma-separated IP/CIDR list, normalizing to canonical form.

    Each entry must parse as an IP address or network (IPv4 or IPv6);
    ``ip_network(..., strict=False)`` also accepts bare addresses as /32 or
    /128 networks, so a single parse call covers both forms. Empty input (or
    input that reduces to no entries) normalizes to None, meaning "no
    restriction" — matches the pre-migration behavior of every existing key.
    """
    if not value:
        return None
    entries = []
    for raw_entry in value.split(","):
        entry = raw_entry.strip()
        if not entry:
            continue
        try:
            ip_network(entry, strict=False)
        except ValueError as e:
            raise ValueError(
                f"'{entry}' is not a valid IP address or CIDR network."
            ) from e
        entries.append(entry)
    return ",".join(entries) if entries else None


# The complete set of scope strings an API key may carry. `mcp:read` and
# `mcp:write` are the two access levels (write implies read); `mcp:secrets` is an
# independent opt-in for unredacted output. Enforced below so a typo fails at key
# creation instead of silently granting nothing.
ALLOWED_API_KEY_SCOPES: frozenset[str] = frozenset(
    {"mcp:read", "mcp:write", "mcp:secrets"}
)


def _normalize_scopes(value: str) -> str:
    entries: list[str] = []
    for raw in (value or "").split(","):
        entry = raw.strip()
        if not entry:
            continue
        if entry not in ALLOWED_API_KEY_SCOPES:
            raise ValueError(
                f"'{entry}' is not a valid scope. "
                f"Valid scopes: {', '.join(sorted(ALLOWED_API_KEY_SCOPES))}."
            )
        if entry not in entries:
            entries.append(entry)
    if not entries:
        raise ValueError("At least one scope is required.")
    return ",".join(entries)


class ApiKeyBase(SQLModel):
    name: str = Field(max_length=255)
    # Comma-separated scope list, e.g. "mcp:write,mcp:secrets".
    scopes: str = Field(default="mcp:read", max_length=512)
    # Comma-separated list of IPv4/IPv6 addresses or CIDR networks this key
    # may authenticate from. None/empty means "no restriction".
    allowed_ips: str | None = Field(default=None, max_length=1024)
    description: str | None = Field(default=None, max_length=1024)
    expires_at: datetime | None = Field(sa_type=TZ_DATETIME, default=None)

    @field_validator("allowed_ips")
    @classmethod
    def _validate_allowed_ips(cls, value: str | None) -> str | None:
        return _normalize_allowed_ips(value)


class ApiKeyCreate(ApiKeyBase):
    # Defaults to the calling superuser when omitted.
    user_id: uuid.UUID | None = Field(default=None)
    # Convenience: when expires_at is not given, it is derived from this.
    expires_in_days: int | None = Field(default=None)

    # Validated on the create payload rather than on ApiKeyBase: ApiKeyPublic
    # and the table model also inherit Base, and a stored row carrying a scope
    # string this build no longer recognises must still be readable and
    # revocable rather than blowing up response serialization.
    @field_validator("scopes")
    @classmethod
    def _validate_scopes(cls, value: str) -> str:
        return _normalize_scopes(value)


class ApiKeyAllowedIpsUpdate(SQLModel):
    """Restricted update payload: only the allowlist may be edited post-creation."""

    allowed_ips: str | None = Field(default=None, max_length=1024)

    @field_validator("allowed_ips")
    @classmethod
    def _validate_allowed_ips(cls, value: str | None) -> str | None:
        return _normalize_allowed_ips(value)


class ApiKey(ApiKeyBase, TimestampModel, table=True):
    # Table name is inferred from the class name: "apikey".
    #
    # The lifecycle timestamps below use `DateTime(timezone=True)` rather than
    # the project's usual naive columns. Writing an aware UTC value into a
    # `timestamp without time zone` column makes psycopg convert it to the
    # session's local zone and drop the offset, so an expiry read back as UTC
    # would land hours in the future — an expired key would keep authenticating.
    # Same approach as WebAuthnChallenge.expires_at.
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    # Display-only leading fragment of the plaintext key, e.g. "tngk_a1b2c3d4".
    key_prefix: str = Field(max_length=20, index=True)
    # Hex HMAC-SHA256 of the plaintext key; the plaintext is never stored.
    key_hash: str = Field(max_length=64, unique=True, index=True)
    expires_at: datetime | None = Field(
        default=None, sa_column=Column(sa.DateTime(timezone=True), nullable=True)
    )
    last_used_at: datetime | None = Field(
        default=None, sa_column=Column(sa.DateTime(timezone=True), nullable=True)
    )
    last_used_ip: str | None = Field(default=None, max_length=45)
    revoked_at: datetime | None = Field(
        default=None, sa_column=Column(sa.DateTime(timezone=True), nullable=True)
    )
    created_by_id: uuid.UUID | None = Field(default=None, index=True)


# Deliberately omits key_hash so no route can leak it.
class ApiKeyPublic(ApiKeyBase):
    id: uuid.UUID
    user_id: uuid.UUID
    key_prefix: str
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ApiKeysPublic(SQLModel):
    data: list[ApiKeyPublic]
    count: int


class ApiKeyCreated(ApiKeyPublic):
    """Returned only by the create endpoint — the one time the secret exists."""

    plaintext_key: str
