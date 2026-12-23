import base64
import hashlib
import hmac
import json
import logging
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlmodel import Session

from app.api.deps import SessionDep, get_client_ip
from app.core.config import settings
from app.core.security import create_access_token, decrypt_secret
from app.crud import audit_logs as audit_logs_crud
from app.crud import auth_providers as auth_providers_crud
from app.crud.users import (
    get_or_create_google_user,
    get_or_create_keycloak_user,
    get_or_create_microsoft_user,
    get_or_create_oidc_user,
    record_last_login,
)
from app.models import AuditLogCreate, User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/oauth", tags=["oauth"])

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"
GOOGLE_SCOPES = "openid email profile"


# --- Credential resolution -------------------------------------------------
#
# A provider can be configured in two places: the AuthProviderConfig table,
# written by Admin -> Authentication Providers, and the environment. The table
# wins field by field, so a half-filled UI form still falls back to whatever the
# environment supplies rather than blanking it out.
#
# GET /auth-providers/status already reads the table, so without this the login
# page would offer a Google button that only ever leads to a 503.


@dataclass(frozen=True)
class _Creds:
    client_id: str
    client_secret: str
    redirect_uri: str
    auth_url: str
    token_url: str
    userinfo_url: str
    require_approval: bool = False


def _stored(session: Session, provider: str) -> tuple[dict[str, str], str | None]:
    """Config dict and decrypted secret for a provider row. Empty when absent.

    Raises 503 when the row exists but is switched off, so a disabled provider
    refuses rather than silently falling back to stale environment values.
    """
    row = auth_providers_crud.get_provider_config(session=session, provider=provider)
    if row is None:
        return {}, None
    if not row.enabled:
        raise HTTPException(
            status_code=503, detail=f"{provider.title()} sign-in is disabled"
        )

    try:
        config = json.loads(row.config_json or "{}")
    except json.JSONDecodeError:
        logger.warning("Ignoring malformed config_json for provider %s", provider)
        config = {}

    secret: str | None = None
    if row.encrypted_secret:
        try:
            secret = decrypt_secret(row.encrypted_secret)
        except Exception:
            # Fernet is keyed on SECRET_KEY: rotating it makes every stored
            # secret undecryptable, and the fix is to re-enter it in the UI.
            logger.exception("Cannot decrypt stored secret for provider %s", provider)
            raise HTTPException(
                status_code=503,
                detail=(
                    f"Stored {provider} client secret cannot be decrypted. "
                    "Re-enter it under Admin -> Authentication Providers."
                ),
            ) from None
    return config, secret


def _refuse_ldap_account(user: User) -> None:
    """A directory account signs in through LDAP only (#404).

    Single sign-on with the same email would outlive the account's removal
    from the directory or from the Required LDAP Group.
    """
    if user.ldap_id:
        raise HTTPException(
            status_code=403,
            detail="This account signs in with LDAP. Use the LDAP tab.",
        )


def _handle_inactive_oauth_user(
    *,
    request: Request,
    session: Session,
    user: User,
    provider_label: str,
    require_approval: bool,
) -> RedirectResponse:
    reason = "inactive (pending approval)" if require_approval else "inactive"
    audit_logs_crud.create_audit_log(
        session=session,
        audit_log_in=AuditLogCreate(
            action="LOGIN_FAILED",
            entity_type="User",
            entity_id=str(user.id),
            description=f"{provider_label} login refused: {user.email} is {reason}",
            user_agent=request.headers.get("user-agent"),
        ),
        user_id=user.id,
        user_email=user.email,
        ip_address=get_client_ip(request),
    )
    if require_approval:
        return RedirectResponse(
            url=f"{settings.FRONTEND_HOST}/oauth-callback?error=pending_approval"
        )
    raise HTTPException(status_code=400, detail="Inactive user")


def _default_redirect_uri(provider: str) -> str:
    """Callback URL derived from the app's own URL (FRONTEND_HOST, i.e. DOMAIN).

    Used when neither the UI nor the environment sets one.
    """
    return f"{settings.FRONTEND_HOST.rstrip('/')}{settings.API_V1_STR}/oauth/{provider}/callback"


def _google_creds(session: Session) -> _Creds:
    config, secret = _stored(session, "google")
    client_id = config.get("client_id") or settings.GOOGLE_CLIENT_ID
    if not client_id:
        raise HTTPException(status_code=503, detail="Google OAuth is not configured")
    return _Creds(
        client_id=client_id,
        client_secret=secret or settings.GOOGLE_CLIENT_SECRET,
        redirect_uri=config.get("redirect_uri")
        or settings.GOOGLE_REDIRECT_URI
        or _default_redirect_uri("google"),
        auth_url=GOOGLE_AUTH_URL,
        token_url=GOOGLE_TOKEN_URL,
        userinfo_url=GOOGLE_USERINFO_URL,
        require_approval=auth_providers_crud.provider_requires_approval(config),
    )


def _keycloak_creds(session: Session) -> _Creds:
    config, secret = _stored(session, "keycloak")
    client_id = config.get("client_id") or settings.KEYCLOAK_CLIENT_ID
    if not client_id:
        raise HTTPException(status_code=503, detail="Keycloak is not configured")

    server_url = (config.get("server_url") or settings.KEYCLOAK_SERVER_URL).rstrip("/")
    realm = config.get("realm") or settings.KEYCLOAK_REALM
    base = f"{server_url}/realms/{realm}/protocol/openid-connect"
    return _Creds(
        client_id=client_id,
        client_secret=secret or settings.KEYCLOAK_CLIENT_SECRET,
        redirect_uri=config.get("redirect_uri")
        or settings.KEYCLOAK_REDIRECT_URI
        or _default_redirect_uri("keycloak"),
        auth_url=f"{base}/auth",
        token_url=f"{base}/token",
        userinfo_url=f"{base}/userinfo",
        require_approval=auth_providers_crud.provider_requires_approval(config),
    )


# Tenant ID Microsoft issues for every personal (MSA) account.
_MSA_TENANT_ID = "9188040d-6c67-4c5b-b112-36a304b66dad"
_MICROSOFT_MULTI_TENANT = {"common", "organizations", "consumers"}
MICROSOFT_SCOPES = "openid email profile"


def _microsoft_creds(session: Session) -> tuple[_Creds, str]:
    """Credentials plus the tenant segment ("common", a GUID, ...)."""
    config, secret = _stored(session, "microsoft")
    client_id = config.get("client_id") or settings.MICROSOFT_CLIENT_ID
    if not client_id:
        raise HTTPException(status_code=503, detail="Microsoft is not configured")

    tenant = (config.get("tenant") or settings.MICROSOFT_TENANT or "common").strip()
    base = f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0"
    creds = _Creds(
        client_id=client_id,
        client_secret=secret or settings.MICROSOFT_CLIENT_SECRET,
        redirect_uri=config.get("redirect_uri")
        or settings.MICROSOFT_REDIRECT_URI
        or _default_redirect_uri("microsoft"),
        auth_url=f"{base}/authorize",
        token_url=f"{base}/token",
        userinfo_url="",  # identity comes from the id_token, not a userinfo call
        require_approval=auth_providers_crud.provider_requires_approval(config),
    )
    return creds, tenant


def _id_token_claims(
    id_token: str, *, provider_name: str = "Microsoft"
) -> dict[str, object]:
    """Decode the id_token payload without checking its signature.

    Safe here because the token was received straight from the IdP's token
    endpoint over TLS in exchange for our client credentials (OIDC Core 3.1.3.7).
    Never reuse this for a token that arrived any other way.
    """
    try:
        payload = id_token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload))
    except (IndexError, ValueError):
        raise HTTPException(
            status_code=400, detail=f"Invalid {provider_name} id_token"
        ) from None
    if not isinstance(claims, dict):
        raise HTTPException(status_code=400, detail=f"Invalid {provider_name} id_token")
    return claims


# --- Generic OIDC (.well-known/openid-configuration) ------------------------

_WELL_KNOWN_SUFFIX = "/.well-known/openid-configuration"
_OIDC_DISCOVERY_TTL_SECONDS = 300
_OIDC_HTTP_TIMEOUT_SECONDS = 10.0
_oidc_discovery_cache: dict[str, tuple[float, dict[str, str]]] = {}
_oidc_discovery_lock = threading.Lock()


def clear_oidc_discovery_cache() -> None:
    with _oidc_discovery_lock:
        _oidc_discovery_cache.clear()


def normalize_oidc_discovery_url(raw_url: str) -> str:
    """Normalize an issuer URL or full discovery URL to its .well-known URL."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("OIDC Issuer / Discovery URL is required")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(
            "OIDC Issuer / Discovery URL must start with https:// or http://"
        )
    if parsed.query or parsed.fragment:
        raise ValueError(
            "OIDC Issuer / Discovery URL must not include query parameters or fragments"
        )
    trimmed = cleaned.rstrip("/")
    if trimmed.endswith(_WELL_KNOWN_SUFFIX):
        return trimmed
    return f"{trimmed}{_WELL_KNOWN_SUFFIX}"


def _validate_oidc_endpoint(url: object, field_name: str) -> str:
    if not isinstance(url, str) or not url.strip():
        raise HTTPException(
            status_code=502,
            detail=f"OIDC discovery document is missing {field_name}",
        )
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(
            status_code=502,
            detail=f"OIDC discovery document returned an invalid {field_name}",
        )
    return url.strip()


def _fetch_oidc_discovery(discovery_url: str) -> dict[str, str]:
    now = time.time()
    with _oidc_discovery_lock:
        cached = _oidc_discovery_cache.get(discovery_url)
        if cached and cached[0] > now:
            return cached[1]

    try:
        with httpx.Client(
            timeout=_OIDC_HTTP_TIMEOUT_SECONDS, follow_redirects=True
        ) as client:
            resp = client.get(discovery_url)
    except httpx.HTTPError as exc:
        logger.warning("Failed to fetch OIDC discovery %s: %s", discovery_url, exc)
        raise HTTPException(
            status_code=502,
            detail="Could not reach OIDC discovery endpoint",
        ) from None

    if resp.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"OIDC discovery endpoint returned HTTP {resp.status_code}",
        )

    try:
        doc = resp.json()
    except ValueError:
        raise HTTPException(
            status_code=502,
            detail="OIDC discovery endpoint did not return valid JSON",
        ) from None

    if not isinstance(doc, dict):
        raise HTTPException(
            status_code=502,
            detail="OIDC discovery endpoint did not return a JSON object",
        )

    auth_endpoint = _validate_oidc_endpoint(
        doc.get("authorization_endpoint"), "authorization_endpoint"
    )
    token_endpoint = _validate_oidc_endpoint(
        doc.get("token_endpoint"), "token_endpoint"
    )
    raw_userinfo = doc.get("userinfo_endpoint")
    userinfo_endpoint = (
        _validate_oidc_endpoint(raw_userinfo, "userinfo_endpoint")
        if raw_userinfo
        else ""
    )

    raw_auth_methods = doc.get("token_endpoint_auth_methods_supported")
    use_basic_auth = (
        isinstance(raw_auth_methods, list)
        and "client_secret_basic" in raw_auth_methods
        and "client_secret_post" not in raw_auth_methods
    )

    endpoints = {
        "authorization_endpoint": auth_endpoint,
        "token_endpoint": token_endpoint,
        "userinfo_endpoint": userinfo_endpoint,
        "token_auth_method": (
            "client_secret_basic" if use_basic_auth else "client_secret_post"
        ),
    }
    with _oidc_discovery_lock:
        _oidc_discovery_cache[discovery_url] = (
            now + _OIDC_DISCOVERY_TTL_SECONDS,
            endpoints,
        )
    return endpoints


def _oidc_creds(session: Session) -> tuple[_Creds, str, str, str]:
    """Return (_Creds, scopes, display_name, token_auth_method) for OIDC."""
    config, secret = _stored(session, "oidc")
    client_id = (config.get("client_id") or settings.OIDC_CLIENT_ID).strip()
    raw_discovery = (config.get("discovery_url") or settings.OIDC_DISCOVERY_URL).strip()
    if not client_id or not raw_discovery:
        raise HTTPException(status_code=503, detail="OIDC is not configured")

    try:
        discovery_url = normalize_oidc_discovery_url(raw_discovery)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None

    endpoints = _fetch_oidc_discovery(discovery_url)

    raw_scopes = (
        config.get("scopes") or settings.OIDC_SCOPES or "openid email profile"
    ).strip()
    scope_parts = raw_scopes.split()
    if "openid" not in scope_parts:
        scope_parts.insert(0, "openid")
    scopes = " ".join(scope_parts)

    display_name = (
        config.get("display_name") or settings.OIDC_DISPLAY_NAME or "OIDC"
    ).strip() or "OIDC"

    creds = _Creds(
        client_id=client_id,
        client_secret=(secret if secret is not None else settings.OIDC_CLIENT_SECRET),
        redirect_uri=(
            (config.get("redirect_uri") or settings.OIDC_REDIRECT_URI).strip()
            or _default_redirect_uri("oidc")
        ),
        auth_url=endpoints["authorization_endpoint"],
        token_url=endpoints["token_endpoint"],
        userinfo_url=endpoints["userinfo_endpoint"],
        require_approval=auth_providers_crud.provider_requires_approval(config),
    )
    return creds, scopes, display_name, endpoints["token_auth_method"]


OAUTH_STATE_COOKIE = "oauth_state"
_OAUTH_STATE_TTL_SECONDS = 600
_OAUTH_COOKIE_PATH = f"{settings.API_V1_STR}/oauth"
_consumed_states: dict[str, float] = {}
_consumed_states_lock = threading.Lock()


def _is_https_request(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return (
        request.url.scheme == "https"
        or proto == "https"
        or settings.FRONTEND_HOST.lower().startswith("https://")
    )


def _make_state(provider: str) -> str:
    """Mint a cryptographically random, provider-bound, signed OAuth state."""
    ts = str(int(time.time()))
    nonce = secrets.token_urlsafe(16)
    payload = f"{provider}.{ts}.{nonce}"
    sig = hmac.new(
        settings.SECRET_KEY.encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}.{sig}"


def _set_state_cookie(response: Response, request: Request, state: str) -> None:
    response.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=state,
        max_age=_OAUTH_STATE_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
        path=_OAUTH_COOKIE_PATH,
    )


def _clear_state_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(
        key=OAUTH_STATE_COOKIE,
        path=_OAUTH_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
    )


def _consume_nonce(nonce: str, now: float) -> bool:
    """Record a state nonce as used; returns False if it was already consumed."""
    with _consumed_states_lock:
        expired = [k for k, exp in _consumed_states.items() if exp <= now]
        for k in expired:
            del _consumed_states[k]
        if nonce in _consumed_states:
            return False
        _consumed_states[nonce] = now + _OAUTH_STATE_TTL_SECONDS
        return True


def _verify_state(
    state: str,
    *,
    expected_provider: str,
    cookie_state: str | None,
) -> bool:
    if not state or not cookie_state:
        return False
    if not hmac.compare_digest(cookie_state, state):
        return False
    parts = state.split(".")
    if len(parts) != 4:
        return False
    provider, ts_raw, nonce, sig = parts
    if provider != expected_provider or not nonce:
        return False
    try:
        ts = int(ts_raw)
    except ValueError:
        return False
    now = time.time()
    if abs(now - ts) > _OAUTH_STATE_TTL_SECONDS:
        return False
    payload = f"{provider}.{ts_raw}.{nonce}"
    expected = hmac.new(
        settings.SECRET_KEY.encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return False
    return _consume_nonce(nonce, now)


@router.get("/google/authorize")
def google_authorize(
    request: Request, response: Response, session: SessionDep
) -> dict[str, str]:
    creds = _google_creds(session)
    state = _make_state("google")
    _set_state_cookie(response, request, state)

    params = {
        "client_id": creds.client_id,
        "redirect_uri": creds.redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "state": state,
        "access_type": "online",
    }
    return {"url": creds.auth_url + "?" + urlencode(params)}


@router.get("/google/callback")
def google_callback(
    request: Request,
    session: SessionDep,
    code: str,
    state: str,
) -> RedirectResponse:
    if not _verify_state(
        state,
        expected_provider="google",
        cookie_state=request.cookies.get(OAUTH_STATE_COOKIE),
    ):
        raise HTTPException(status_code=400, detail="Invalid OAuth state")

    creds = _google_creds(session)

    # Exchange code for tokens
    with httpx.Client() as client:
        token_resp = client.post(
            creds.token_url,
            data={
                "code": code,
                "client_id": creds.client_id,
                "client_secret": creds.client_secret,
                "redirect_uri": creds.redirect_uri,
                "grant_type": "authorization_code",
            },
        )

    if token_resp.status_code != 200:
        raise HTTPException(
            status_code=400, detail="Failed to exchange code with Google"
        )

    access_token = token_resp.json().get("access_token")

    # Fetch user info
    with httpx.Client() as client:
        userinfo_resp = client.get(
            creds.userinfo_url,
            headers={"Authorization": f"Bearer {access_token}"},
        )

    if userinfo_resp.status_code != 200:
        raise HTTPException(status_code=400, detail="Failed to fetch Google user info")

    userinfo = userinfo_resp.json()
    google_id: str = userinfo["sub"]
    email: str = userinfo["email"]
    full_name: str | None = userinfo.get("name")

    user = get_or_create_google_user(
        session=session,
        email=email,
        full_name=full_name,
        google_id=google_id,
        require_approval=creds.require_approval,
    )

    _refuse_ldap_account(user)
    if not user.is_active:
        return _handle_inactive_oauth_user(
            request=request,
            session=session,
            user=user,
            provider_label="Google OAuth",
            require_approval=creds.require_approval,
        )

    audit_logs_crud.create_audit_log(
        session=session,
        audit_log_in=AuditLogCreate(
            action="LOGIN_SUCCESS",
            entity_type="User",
            entity_id=str(user.id),
            description="Google OAuth login",
            user_agent=request.headers.get("user-agent"),
        ),
        user_id=user.id,
        user_email=user.email,
        ip_address=get_client_ip(request),
    )
    record_last_login(session=session, user_id=user.id)
    jwt = create_access_token(
        subject=str(user.id),
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    redirect_url = f"{settings.FRONTEND_HOST}/oauth-callback?token={jwt}"
    resp = RedirectResponse(url=redirect_url)
    _clear_state_cookie(resp, request)
    return resp


@router.get("/keycloak/authorize")
def keycloak_authorize(
    request: Request, response: Response, session: SessionDep
) -> dict[str, str]:
    creds = _keycloak_creds(session)
    state = _make_state("keycloak")
    _set_state_cookie(response, request, state)

    params = {
        "client_id": creds.client_id,
        "redirect_uri": creds.redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
    }
    return {"url": creds.auth_url + "?" + urlencode(params)}


@router.get("/keycloak/callback")
def keycloak_callback(
    request: Request,
    session: SessionDep,
    code: str,
    state: str,
) -> RedirectResponse:
    if not _verify_state(
        state,
        expected_provider="keycloak",
        cookie_state=request.cookies.get(OAUTH_STATE_COOKIE),
    ):
        raise HTTPException(status_code=400, detail="Invalid OAuth state")

    creds = _keycloak_creds(session)

    with httpx.Client() as client:
        token_resp = client.post(
            creds.token_url,
            data={
                "code": code,
                "client_id": creds.client_id,
                "client_secret": creds.client_secret,
                "redirect_uri": creds.redirect_uri,
                "grant_type": "authorization_code",
            },
        )

    if token_resp.status_code != 200:
        raise HTTPException(
            status_code=400, detail="Failed to exchange code with Keycloak"
        )

    access_token = token_resp.json().get("access_token")

    with httpx.Client() as client:
        userinfo_resp = client.get(
            creds.userinfo_url,
            headers={"Authorization": f"Bearer {access_token}"},
        )

    if userinfo_resp.status_code != 200:
        raise HTTPException(
            status_code=400, detail="Failed to fetch Keycloak user info"
        )

    userinfo = userinfo_resp.json()
    keycloak_id: str = userinfo["sub"]
    email: str = userinfo["email"]
    full_name: str | None = userinfo.get("name")

    user = get_or_create_keycloak_user(
        session=session,
        email=email,
        full_name=full_name,
        keycloak_id=keycloak_id,
        require_approval=creds.require_approval,
    )

    _refuse_ldap_account(user)
    if not user.is_active:
        return _handle_inactive_oauth_user(
            request=request,
            session=session,
            user=user,
            provider_label="Keycloak OIDC",
            require_approval=creds.require_approval,
        )

    audit_logs_crud.create_audit_log(
        session=session,
        audit_log_in=AuditLogCreate(
            action="LOGIN_SUCCESS",
            entity_type="User",
            entity_id=str(user.id),
            description="Keycloak OIDC login",
            user_agent=request.headers.get("user-agent"),
        ),
        user_id=user.id,
        user_email=user.email,
        ip_address=get_client_ip(request),
    )
    record_last_login(session=session, user_id=user.id)
    jwt = create_access_token(
        subject=str(user.id),
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    redirect_url = f"{settings.FRONTEND_HOST}/oauth-callback?token={jwt}"
    resp = RedirectResponse(url=redirect_url)
    _clear_state_cookie(resp, request)
    return resp


@router.get("/microsoft/authorize")
def microsoft_authorize(
    request: Request, response: Response, session: SessionDep
) -> dict[str, str]:
    creds, _ = _microsoft_creds(session)
    state = _make_state("microsoft")
    _set_state_cookie(response, request, state)

    params = {
        "client_id": creds.client_id,
        "redirect_uri": creds.redirect_uri,
        "response_type": "code",
        "response_mode": "query",
        "scope": MICROSOFT_SCOPES,
        "state": state,
    }
    return {"url": creds.auth_url + "?" + urlencode(params)}


@router.get("/microsoft/callback")
def microsoft_callback(
    request: Request,
    session: SessionDep,
    state: str,
    code: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
) -> RedirectResponse:
    if not _verify_state(
        state,
        expected_provider="microsoft",
        cookie_state=request.cookies.get(OAUTH_STATE_COOKIE),
    ):
        raise HTTPException(status_code=400, detail="Invalid OAuth state")
    if error or not code:
        # e.g. the user declined consent, or the tenant admin blocked the app
        raise HTTPException(
            status_code=400,
            detail=f"Microsoft sign-in failed: {error_description or error}",
        )

    creds, tenant = _microsoft_creds(session)

    with httpx.Client() as client:
        token_resp = client.post(
            creds.token_url,
            data={
                "code": code,
                "client_id": creds.client_id,
                "client_secret": creds.client_secret,
                "redirect_uri": creds.redirect_uri,
                "grant_type": "authorization_code",
                "scope": MICROSOFT_SCOPES,
            },
        )

    if token_resp.status_code != 200:
        raise HTTPException(
            status_code=400, detail="Failed to exchange code with Microsoft"
        )

    id_token = token_resp.json().get("id_token")
    if not id_token:
        raise HTTPException(status_code=400, detail="Microsoft returned no id_token")

    claims = _id_token_claims(id_token)
    if claims.get("aud") != creds.client_id:
        raise HTTPException(status_code=400, detail="Invalid Microsoft id_token")

    microsoft_id = claims.get("sub")
    # `email` is absent for many Entra users; preferred_username is the UPN
    email = claims.get("email") or claims.get("preferred_username")
    if (
        not isinstance(microsoft_id, str)
        or not isinstance(email, str)
        or "@" not in email
    ):
        raise HTTPException(
            status_code=400, detail="Microsoft account has no usable email address"
        )
    name = claims.get("name")
    full_name = name if isinstance(name, str) else None

    # Link an existing local account by email only when that email is trustworthy:
    # a single tenant the admin owns, or a personal account (verified by Microsoft).
    allow_email_link = (
        tenant.lower() not in _MICROSOFT_MULTI_TENANT
        or claims.get("tid") == _MSA_TENANT_ID
    )
    user = get_or_create_microsoft_user(
        session=session,
        email=email.lower(),
        full_name=full_name,
        microsoft_id=microsoft_id,
        allow_email_link=allow_email_link,
        require_approval=creds.require_approval,
    )
    if user is None:
        raise HTTPException(
            status_code=403,
            detail=(
                "An account with this email already exists. Sign in with your "
                "existing method, or restrict the Microsoft tenant to a single "
                "tenant to allow linking."
            ),
        )

    _refuse_ldap_account(user)
    if not user.is_active:
        return _handle_inactive_oauth_user(
            request=request,
            session=session,
            user=user,
            provider_label="Microsoft Entra ID",
            require_approval=creds.require_approval,
        )

    audit_logs_crud.create_audit_log(
        session=session,
        audit_log_in=AuditLogCreate(
            action="LOGIN_SUCCESS",
            entity_type="User",
            entity_id=str(user.id),
            description="Microsoft Entra ID login",
            user_agent=request.headers.get("user-agent"),
        ),
        user_id=user.id,
        user_email=user.email,
        ip_address=get_client_ip(request),
    )
    record_last_login(session=session, user_id=user.id)
    jwt = create_access_token(
        subject=str(user.id),
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    redirect_url = f"{settings.FRONTEND_HOST}/oauth-callback?token={jwt}"
    resp = RedirectResponse(url=redirect_url)
    _clear_state_cookie(resp, request)
    return resp


@router.get("/oidc/authorize")
def oidc_authorize(
    request: Request, response: Response, session: SessionDep
) -> dict[str, str]:
    creds, scopes, _, _ = _oidc_creds(session)
    state = _make_state("oidc")
    _set_state_cookie(response, request, state)

    params = {
        "client_id": creds.client_id,
        "redirect_uri": creds.redirect_uri,
        "response_type": "code",
        "scope": scopes,
        "state": state,
    }
    return {"url": creds.auth_url + "?" + urlencode(params)}


@router.get("/oidc/callback")
def oidc_callback(
    request: Request,
    session: SessionDep,
    state: str,
    code: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
) -> RedirectResponse:
    if not _verify_state(
        state,
        expected_provider="oidc",
        cookie_state=request.cookies.get(OAUTH_STATE_COOKIE),
    ):
        raise HTTPException(status_code=400, detail="Invalid OAuth state")
    if error or not code:
        raise HTTPException(
            status_code=400,
            detail=f"OIDC sign-in failed: {error_description or error}",
        )

    creds, _scopes, display_name, token_auth_method = _oidc_creds(session)

    token_form: dict[str, str] = {
        "code": code,
        "client_id": creds.client_id,
        "redirect_uri": creds.redirect_uri,
        "grant_type": "authorization_code",
    }
    token_auth: tuple[str, str] | None = None
    if creds.client_secret:
        if token_auth_method == "client_secret_basic":
            token_auth = (creds.client_id, creds.client_secret)
        else:
            token_form["client_secret"] = creds.client_secret

    try:
        with httpx.Client(timeout=_OIDC_HTTP_TIMEOUT_SECONDS) as client:
            if token_auth is not None:
                token_resp = client.post(
                    creds.token_url, data=token_form, auth=token_auth
                )
            else:
                token_resp = client.post(creds.token_url, data=token_form)
    except httpx.HTTPError:
        raise HTTPException(
            status_code=502, detail="Could not reach OIDC token endpoint"
        ) from None

    if token_resp.status_code != 200:
        raise HTTPException(
            status_code=400, detail="Failed to exchange code with OIDC provider"
        )

    try:
        token_payload = token_resp.json()
    except ValueError:
        raise HTTPException(
            status_code=400, detail="OIDC token endpoint returned invalid JSON"
        ) from None

    id_claims: dict[str, object] = {}
    id_token = token_payload.get("id_token")
    if isinstance(id_token, str) and id_token:
        id_claims = _id_token_claims(id_token, provider_name="OIDC")
        aud = id_claims.get("aud")
        valid_aud = (isinstance(aud, str) and aud == creds.client_id) or (
            isinstance(aud, list) and creds.client_id in aud
        )
        if not valid_aud:
            raise HTTPException(status_code=400, detail="Invalid OIDC id_token")

    userinfo_claims: dict[str, Any] = {}
    access_token = token_payload.get("access_token")
    if creds.userinfo_url and isinstance(access_token, str) and access_token:
        try:
            with httpx.Client(timeout=_OIDC_HTTP_TIMEOUT_SECONDS) as client:
                userinfo_resp = client.get(
                    creds.userinfo_url,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
        except httpx.HTTPError:
            if not id_claims:
                raise HTTPException(
                    status_code=502,
                    detail="Could not reach OIDC userinfo endpoint",
                ) from None
            userinfo_resp = None

        if userinfo_resp is not None and userinfo_resp.status_code == 200:
            try:
                parsed_userinfo = userinfo_resp.json()
            except ValueError:
                parsed_userinfo = None
            if isinstance(parsed_userinfo, dict):
                userinfo_claims = parsed_userinfo
        elif not id_claims:
            raise HTTPException(
                status_code=400, detail="Failed to fetch OIDC user info"
            )

    if not userinfo_claims and not id_claims:
        raise HTTPException(
            status_code=400, detail="OIDC provider returned no user claims"
        )

    # OIDC Core 5.3.2: userinfo sub must match id_token sub when both are present.
    if (
        id_claims.get("sub")
        and userinfo_claims.get("sub")
        and id_claims.get("sub") != userinfo_claims.get("sub")
    ):
        raise HTTPException(status_code=400, detail="OIDC userinfo subject mismatch")

    claims: dict[str, object] = {**id_claims, **userinfo_claims}

    oidc_id = claims.get("sub")
    if not isinstance(oidc_id, str) or not oidc_id.strip():
        raise HTTPException(
            status_code=400, detail="OIDC account is missing subject identifier"
        )

    email = claims.get("email")
    if not isinstance(email, str) or "@" not in email:
        pref = claims.get("preferred_username")
        email = pref if isinstance(pref, str) and "@" in pref else None
    if not isinstance(email, str) or "@" not in email:
        raise HTTPException(
            status_code=400, detail="OIDC account has no usable email address"
        )

    raw_name = claims.get("name")
    if isinstance(raw_name, str) and raw_name.strip():
        full_name: str | None = raw_name.strip()
    else:
        parts = [
            p.strip()
            for p in (claims.get("given_name"), claims.get("family_name"))
            if isinstance(p, str) and p.strip()
        ]
        full_name = " ".join(parts) if parts else None

    user = get_or_create_oidc_user(
        session=session,
        email=email.strip().lower(),
        full_name=full_name,
        oidc_id=oidc_id,
        require_approval=creds.require_approval,
    )

    _refuse_ldap_account(user)
    provider_label = (
        "OIDC" if display_name.upper() == "OIDC" else f"{display_name} OIDC"
    )
    if not user.is_active:
        return _handle_inactive_oauth_user(
            request=request,
            session=session,
            user=user,
            provider_label=provider_label,
            require_approval=creds.require_approval,
        )

    audit_logs_crud.create_audit_log(
        session=session,
        audit_log_in=AuditLogCreate(
            action="LOGIN_SUCCESS",
            entity_type="User",
            entity_id=str(user.id),
            description=f"{provider_label} login",
            user_agent=request.headers.get("user-agent"),
        ),
        user_id=user.id,
        user_email=user.email,
        ip_address=get_client_ip(request),
    )
    record_last_login(session=session, user_id=user.id)
    jwt = create_access_token(
        subject=str(user.id),
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    redirect_url = f"{settings.FRONTEND_HOST}/oauth-callback?token={jwt}"
    resp = RedirectResponse(url=redirect_url)
    _clear_state_cookie(resp, request)
    return resp
