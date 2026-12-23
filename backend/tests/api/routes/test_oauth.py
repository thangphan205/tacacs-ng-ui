from collections.abc import Generator
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app.core.config import settings
from app.crud import auth_providers as auth_providers_crud
from app.models import AuthProviderConfig


@pytest.fixture(autouse=True)
def clean_providers(db: Session) -> Generator[None, None, None]:
    """The table is a singleton per provider — leave it as we found it."""
    from app.api.routes.oauth import clear_oidc_discovery_cache

    clear_oidc_discovery_cache()
    yield
    clear_oidc_discovery_cache()
    db.execute(delete(AuthProviderConfig))
    db.commit()


def _authorize_params(client: TestClient) -> dict[str, list[str]]:
    r = client.get(f"{settings.API_V1_STR}/oauth/google/authorize")
    assert r.status_code == 200, r.text
    return parse_qs(urlparse(r.json()["url"]).query)


def test_google_authorize_unconfigured_returns_503(client: TestClient) -> None:
    r = client.get(f"{settings.API_V1_STR}/oauth/google/authorize")
    assert r.status_code == 503
    assert r.json()["detail"] == "Google OAuth is not configured"


def test_google_authorize_uses_db_config(client: TestClient, db: Session) -> None:
    """The admin UI writes to the DB, so the flow must read it back.

    Regression test: the routes used to read settings.GOOGLE_* only, so a
    provider configured entirely through the UI answered 503 while the login
    page — which does read the DB — still offered the button.
    """
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="google",
        enabled=True,
        config={
            "client_id": "db-client-id.apps.googleusercontent.com",
            "redirect_uri": "https://tacacs.example.com/api/v1/oauth/google/callback",
        },
        secret="db-client-secret",
    )

    params = _authorize_params(client)
    assert params["client_id"] == ["db-client-id.apps.googleusercontent.com"]
    assert params["redirect_uri"] == [
        "https://tacacs.example.com/api/v1/oauth/google/callback"
    ]


def test_google_authorize_disabled_provider_returns_503(
    client: TestClient, db: Session
) -> None:
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="google",
        enabled=False,
        config={"client_id": "db-client-id"},
        secret="db-client-secret",
    )

    r = client.get(f"{settings.API_V1_STR}/oauth/google/authorize")
    assert r.status_code == 503
    assert r.json()["detail"] == "Google sign-in is disabled"


def test_google_authorize_falls_back_to_env_per_field(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A half-filled form must not blank out what the environment supplies."""
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "env-client-id", raising=False)
    monkeypatch.setattr(
        settings,
        "GOOGLE_REDIRECT_URI",
        "https://env.example.com/api/v1/oauth/google/callback",
        raising=False,
    )
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="google",
        enabled=True,
        config={"client_id": "db-client-id"},  # no redirect_uri
    )

    params = _authorize_params(client)
    assert params["client_id"] == ["db-client-id"]
    assert params["redirect_uri"] == [
        "https://env.example.com/api/v1/oauth/google/callback"
    ]


def test_keycloak_authorize_builds_urls_from_db_config(
    client: TestClient, db: Session
) -> None:
    """server_url and realm are stored separately and must compose the endpoint."""
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="keycloak",
        enabled=True,
        config={
            "server_url": "https://kc.example.com/",  # trailing slash on purpose
            "realm": "tacacs",
            "client_id": "kc-client",
            "redirect_uri": "https://tacacs.example.com/api/v1/oauth/keycloak/callback",
        },
        secret="kc-secret",
    )

    r = client.get(f"{settings.API_V1_STR}/oauth/keycloak/authorize")
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert url.startswith(
        "https://kc.example.com/realms/tacacs/protocol/openid-connect/auth?"
    )


def test_provider_secret_is_never_exposed_by_admin_api(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="google",
        enabled=True,
        config={"client_id": "db-client-id"},
        secret="top-secret-value",
    )

    r = client.get(
        f"{settings.API_V1_STR}/admin/auth-providers/google",
        headers=superuser_token_headers,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["secret_is_set"] is True
    assert "top-secret-value" not in r.text
    assert "secret" not in body or body.get("secret") is None


def _fake_id_token(claims: dict[str, object]) -> str:
    import base64
    import json

    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"e30.{body}.sig"


def _configure_microsoft(db: Session, tenant: str) -> None:
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="microsoft",
        enabled=True,
        config={
            "client_id": "ms-client",
            "tenant": tenant,
            "redirect_uri": "https://tacacs.example.com/api/v1/oauth/microsoft/callback",
        },
        secret="ms-secret",
    )


def test_microsoft_authorize_unconfigured_returns_503(client: TestClient) -> None:
    r = client.get(f"{settings.API_V1_STR}/oauth/microsoft/authorize")
    assert r.status_code == 503
    assert r.json()["detail"] == "Microsoft is not configured"


def test_microsoft_authorize_uses_tenant(client: TestClient, db: Session) -> None:
    _configure_microsoft(db, "contoso.onmicrosoft.com")
    r = client.get(f"{settings.API_V1_STR}/oauth/microsoft/authorize")
    assert r.status_code == 200, r.text
    assert r.json()["url"].startswith(
        "https://login.microsoftonline.com/contoso.onmicrosoft.com/oauth2/v2.0/authorize?"
    )


def _microsoft_callback(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, claims: dict[str, object]
) -> Any:
    import httpx

    from app.api.routes import oauth

    def fake_post(_self: httpx.Client, url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(
            200,
            json={"id_token": _fake_id_token(claims)},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    state = oauth._make_state("microsoft")
    return client.get(
        f"{settings.API_V1_STR}/oauth/microsoft/callback",
        params={"code": "abc", "state": state},
        cookies={oauth.OAUTH_STATE_COOKIE: state},
        follow_redirects=False,
    )


def test_microsoft_callback_creates_user(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_microsoft(db, "contoso.onmicrosoft.com")
    r = _microsoft_callback(
        client,
        monkeypatch,
        {
            "aud": "ms-client",
            "sub": "sub-1",
            "preferred_username": "New.User@Contoso.com",
            "name": "New User",
        },
    )
    assert r.status_code == 307, r.text
    assert "/oauth-callback?token=" in r.headers["location"]


def test_microsoft_multitenant_refuses_email_link(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_microsoft(db, "organizations")
    r = _microsoft_callback(
        client,
        monkeypatch,
        {
            "aud": "ms-client",
            "sub": "sub-2",
            "tid": "11111111-1111-1111-1111-111111111111",
            "email": settings.FIRST_SUPERUSER,
        },
    )
    assert r.status_code == 403, r.text


def test_microsoft_callback_rejects_wrong_audience(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_microsoft(db, "contoso.onmicrosoft.com")
    r = _microsoft_callback(
        client, monkeypatch, {"aud": "other", "sub": "s", "email": "a@b.com"}
    )
    assert r.status_code == 400


def test_microsoft_redirect_uri_defaults_from_frontend_host(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "FRONTEND_HOST", "https://tacacs.example.com/")
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="microsoft",
        enabled=True,
        config={"client_id": "ms-client"},
        secret="ms-secret",
    )
    r = client.get(f"{settings.API_V1_STR}/oauth/microsoft/authorize")
    assert r.status_code == 200, r.text
    params = parse_qs(urlparse(r.json()["url"]).query)
    assert params["redirect_uri"] == [
        "https://tacacs.example.com/api/v1/oauth/microsoft/callback"
    ]


@pytest.mark.parametrize("provider", ["google", "keycloak"])
def test_google_keycloak_redirect_uri_defaults_from_frontend_host(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
) -> None:
    monkeypatch.setattr(settings, "FRONTEND_HOST", "https://tacacs.example.com")
    monkeypatch.setattr(settings, f"{provider.upper()}_REDIRECT_URI", "")
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider=provider,
        enabled=True,
        config={
            "client_id": "cid",
            "server_url": "https://kc.example.com",
            "realm": "r",
        },
        secret="s",
    )
    r = client.get(f"{settings.API_V1_STR}/oauth/{provider}/authorize")
    assert r.status_code == 200, r.text
    params = parse_qs(urlparse(r.json()["url"]).query)
    assert params["redirect_uri"] == [
        f"https://tacacs.example.com/api/v1/oauth/{provider}/callback"
    ]


def test_microsoft_callback_refuses_an_ldap_account(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Directory accounts sign in through LDAP only, not by email match."""
    from sqlmodel import select

    from app.core.security import get_password_hash
    from app.models import User

    db.add(
        User(
            email="sso-ldap@contoso.com",
            hashed_password=get_password_hash("x-password-1"),
            ldap_id="dir-sso",
        )
    )
    db.commit()
    try:
        _configure_microsoft(db, "contoso.onmicrosoft.com")
        r = _microsoft_callback(
            client,
            monkeypatch,
            {"aud": "ms-client", "sub": "sub-ldap", "email": "sso-ldap@contoso.com"},
        )
        assert r.status_code == 403, r.text
        user = db.exec(select(User).where(User.email == "sso-ldap@contoso.com")).one()
        assert user.microsoft_id is None
    finally:
        db.execute(delete(User).where(User.email == "sso-ldap@contoso.com"))  # type: ignore[arg-type]
        db.commit()


def test_microsoft_require_approval_creates_inactive_user_until_approved(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlmodel import select

    from app.models import User

    email = "pending-ms@contoso.com"
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="microsoft",
        enabled=True,
        config={
            "client_id": "ms-client",
            "tenant": "contoso.onmicrosoft.com",
            "redirect_uri": "https://tacacs.example.com/api/v1/oauth/microsoft/callback",
            "require_approval": "true",
        },
        secret="ms-secret",
    )
    try:
        r = _microsoft_callback(
            client,
            monkeypatch,
            {
                "aud": "ms-client",
                "sub": "sub-pending-ms",
                "email": email,
                "name": "Pending MS",
            },
        )
        assert r.status_code == 307, r.text
        assert r.headers["location"].endswith("/oauth-callback?error=pending_approval")

        user = db.exec(select(User).where(User.email == email)).one()
        assert user.is_active is False

        # Admin approves the user
        user.is_active = True
        db.add(user)
        db.commit()

        r2 = _microsoft_callback(
            client,
            monkeypatch,
            {
                "aud": "ms-client",
                "sub": "sub-pending-ms",
                "email": email,
                "name": "Pending MS",
            },
        )
        assert r2.status_code == 307, r2.text
        assert "/oauth-callback?token=" in r2.headers["location"]
    finally:
        db.execute(delete(User).where(User.email == email))  # type: ignore[arg-type]
        db.commit()


@pytest.mark.parametrize("provider", ["google", "keycloak"])
def test_google_keycloak_require_approval_creates_inactive_user_until_approved(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
) -> None:
    import httpx
    from sqlmodel import select

    from app.api.routes import oauth
    from app.models import User

    email = f"pending-{provider}@example.com"
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider=provider,
        enabled=True,
        config={
            "client_id": "cid",
            "server_url": "https://kc.example.com",
            "realm": "r",
            "redirect_uri": f"https://tacacs.example.com/api/v1/oauth/{provider}/callback",
            "require_approval": "true",
        },
        secret="sec",
    )

    def fake_post(_self: httpx.Client, url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(
            200, json={"access_token": "tok"}, request=httpx.Request("POST", url)
        )

    def fake_get(_self: httpx.Client, url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "sub": f"sub-pending-{provider}",
                "email": email,
                "name": "Pending User",
            },
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    monkeypatch.setattr(httpx.Client, "get", fake_get)

    try:
        state1 = oauth._make_state(provider)
        r = client.get(
            f"{settings.API_V1_STR}/oauth/{provider}/callback",
            params={"code": "abc", "state": state1},
            cookies={oauth.OAUTH_STATE_COOKIE: state1},
            follow_redirects=False,
        )
        assert r.status_code == 307, r.text
        assert r.headers["location"].endswith("/oauth-callback?error=pending_approval")

        user = db.exec(select(User).where(User.email == email)).one()
        assert user.is_active is False

        user.is_active = True
        db.add(user)
        db.commit()

        state2 = oauth._make_state(provider)
        r2 = client.get(
            f"{settings.API_V1_STR}/oauth/{provider}/callback",
            params={"code": "abc", "state": state2},
            cookies={oauth.OAUTH_STATE_COOKIE: state2},
            follow_redirects=False,
        )
        assert r2.status_code == 307, r2.text
        assert "/oauth-callback?token=" in r2.headers["location"]
    finally:
        db.execute(delete(User).where(User.email == email))  # type: ignore[arg-type]
        db.commit()


# --- Generic OIDC (.well-known/openid-configuration) ------------------------

_AUTHENTIK_DISCOVERY_DOC = {
    "issuer": "https://auth.example.com/application/o/tacacs-ng-ui/",
    "authorization_endpoint": "https://auth.example.com/application/o/authorize/",
    "token_endpoint": "https://auth.example.com/application/o/token/",
    "userinfo_endpoint": "https://auth.example.com/application/o/userinfo/",
}


def test_normalize_oidc_discovery_url() -> None:
    from app.api.routes.oauth import normalize_oidc_discovery_url

    expected = (
        "https://auth.example.com/application/o/tacacs-ng-ui"
        "/.well-known/openid-configuration"
    )
    assert (
        normalize_oidc_discovery_url(
            "https://auth.example.com/application/o/tacacs-ng-ui"
        )
        == expected
    )
    assert (
        normalize_oidc_discovery_url(
            "https://auth.example.com/application/o/tacacs-ng-ui/"
        )
        == expected
    )
    assert normalize_oidc_discovery_url(expected) == expected
    assert normalize_oidc_discovery_url(f"{expected}/") == expected

    for bad in ("", "ftp://auth.example.com", "not-a-url", f"{expected}?foo=1"):
        with pytest.raises(ValueError):
            normalize_oidc_discovery_url(bad)


def test_admin_rejects_invalid_oidc_discovery_url(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    r = client.put(
        f"{settings.API_V1_STR}/admin/auth-providers/oidc",
        headers=superuser_token_headers,
        json={
            "enabled": True,
            "config": {
                "client_id": "oidc-client",
                "discovery_url": "ftp://bad.example.com",
            },
        },
    )
    assert r.status_code == 422

    # Valid save & list round-trip
    r_ok = client.put(
        f"{settings.API_V1_STR}/admin/auth-providers/oidc",
        headers=superuser_token_headers,
        json={
            "enabled": True,
            "config": {
                "display_name": "Authentik",
                "client_id": "oidc-client",
                "discovery_url": "https://auth.example.com/application/o/tacacs-ng-ui/",
            },
            "secret": "oidc-secret-value",
        },
    )
    assert r_ok.status_code == 200, r_ok.text
    body = r_ok.json()
    assert body["provider"] == "oidc"
    assert body["enabled"] is True
    assert body["secret_is_set"] is True
    assert "oidc-secret-value" not in r_ok.text

    r_list = client.get(
        f"{settings.API_V1_STR}/admin/auth-providers/",
        headers=superuser_token_headers,
    )
    assert r_list.status_code == 200
    providers_in_list = {item["provider"] for item in r_list.json()}
    assert "oidc" in providers_in_list


def test_auth_providers_status_reports_oidc_and_display_name(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    r0 = client.get(f"{settings.API_V1_STR}/auth-providers/status")
    assert r0.status_code == 200
    assert r0.json()["oidc"] is False
    assert r0.json()["oidc_display_name"] == "OIDC"

    # Env fallback requires both OIDC_CLIENT_ID and OIDC_DISCOVERY_URL
    monkeypatch.setattr(settings, "OIDC_CLIENT_ID", "env-client", raising=False)
    monkeypatch.setattr(
        settings,
        "OIDC_DISCOVERY_URL",
        "https://auth.example.com/application/o/tacacs-ng-ui/",
        raising=False,
    )
    monkeypatch.setattr(settings, "OIDC_DISPLAY_NAME", "Pocket ID", raising=False)
    r_env = client.get(f"{settings.API_V1_STR}/auth-providers/status")
    assert r_env.json()["oidc"] is True
    assert r_env.json()["oidc_display_name"] == "Pocket ID"

    # DB row overrides env
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="oidc",
        enabled=True,
        config={
            "display_name": "Authentik",
            "discovery_url": "https://auth.example.com/application/o/tacacs-ng-ui/",
            "client_id": "db-client",
        },
        secret="db-secret",
    )
    r_db = client.get(f"{settings.API_V1_STR}/auth-providers/status")
    assert r_db.json()["oidc"] is True
    assert r_db.json()["oidc_display_name"] == "Authentik"


def test_oidc_authorize_unconfigured_returns_503(client: TestClient) -> None:
    r = client.get(f"{settings.API_V1_STR}/oauth/oidc/authorize")
    assert r.status_code == 503
    assert r.json()["detail"] == "OIDC is not configured"


def test_oidc_authorize_discovers_endpoints_and_caches(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx

    monkeypatch.setattr(settings, "FRONTEND_HOST", "https://tacacs.example.com")
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="oidc",
        enabled=True,
        config={
            "display_name": "Authentik",
            "discovery_url": "https://auth.example.com/application/o/tacacs-ng-ui/",
            "client_id": "authentik-client",
            "scopes": "email profile",  # 'openid' omitted — must be prepended
        },
        secret="authentik-secret",
    )

    calls: list[str] = []

    def fake_get(_self: httpx.Client, url: str, **_kwargs: Any) -> httpx.Response:
        calls.append(url)
        return httpx.Response(
            200,
            json=_AUTHENTIK_DISCOVERY_DOC,
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx.Client, "get", fake_get)

    r1 = client.get(f"{settings.API_V1_STR}/oauth/oidc/authorize")
    assert r1.status_code == 200, r1.text
    url = r1.json()["url"]
    assert url.startswith("https://auth.example.com/application/o/authorize/?")
    params = parse_qs(urlparse(url).query)
    assert params["client_id"] == ["authentik-client"]
    assert params["scope"] == ["openid email profile"]
    assert params["redirect_uri"] == [
        "https://tacacs.example.com/api/v1/oauth/oidc/callback"
    ]

    # Second authorize call uses cached discovery document
    r2 = client.get(f"{settings.API_V1_STR}/oauth/oidc/authorize")
    assert r2.status_code == 200
    assert calls == [
        "https://auth.example.com/application/o/tacacs-ng-ui/.well-known/openid-configuration"
    ]


def test_oidc_authorize_discovery_failure_returns_502(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx

    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="oidc",
        enabled=True,
        config={
            "discovery_url": "https://auth.example.com",
            "client_id": "oidc-client",
        },
    )

    def fake_get(_self: httpx.Client, url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(404, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.Client, "get", fake_get)

    r = client.get(f"{settings.API_V1_STR}/oauth/oidc/authorize")
    assert r.status_code == 502


def _configure_oidc(db: Session, *, require_approval: bool = False) -> None:
    auth_providers_crud.upsert_provider_config(
        session=db,
        provider="oidc",
        enabled=True,
        config={
            "display_name": "Authentik",
            "discovery_url": "https://auth.example.com/application/o/tacacs-ng-ui/",
            "client_id": "oidc-client",
            "redirect_uri": "https://tacacs.example.com/api/v1/oauth/oidc/callback",
            "require_approval": "true" if require_approval else "false",
        },
        secret="oidc-secret",
    )


def test_oidc_callback_creates_user_from_userinfo(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx
    from sqlmodel import select

    from app.api.routes import oauth
    from app.models import User

    email = "authentik-user@example.com"
    _configure_oidc(db)

    def fake_get(_self: httpx.Client, url: str, **_kwargs: Any) -> httpx.Response:
        if url.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json=_AUTHENTIK_DISCOVERY_DOC,
                request=httpx.Request("GET", url),
            )
        return httpx.Response(
            200,
            json={
                "sub": "authentik-sub-1",
                "email": "Authentik-User@Example.com",
                "name": "Authentik User",
            },
            request=httpx.Request("GET", url),
        )

    def fake_post(_self: httpx.Client, url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "access_token": "oidc-access-token",
                "id_token": _fake_id_token(
                    {"aud": "oidc-client", "sub": "authentik-sub-1"}
                ),
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    monkeypatch.setattr(httpx.Client, "post", fake_post)

    try:
        state = oauth._make_state("oidc")
        r = client.get(
            f"{settings.API_V1_STR}/oauth/oidc/callback",
            params={"code": "abc", "state": state},
            cookies={oauth.OAUTH_STATE_COOKIE: state},
            follow_redirects=False,
        )
        assert r.status_code == 307, r.text
        assert "/oauth-callback?token=" in r.headers["location"]

        user = db.exec(select(User).where(User.email == email)).one()
        assert user.oidc_id == "authentik-sub-1"
        assert user.full_name == "Authentik User"
        assert "OIDC" in user.login_methods
    finally:
        db.execute(delete(User).where(User.email == email))  # type: ignore[arg-type]
        db.commit()


def test_oidc_callback_falls_back_to_id_token_without_userinfo_endpoint(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx
    from sqlmodel import select

    from app.api.routes import oauth
    from app.models import User

    email = "idtoken-only@example.com"
    _configure_oidc(db)

    discovery_no_userinfo = {
        "authorization_endpoint": "https://idp.example.com/authorize",
        "token_endpoint": "https://idp.example.com/token",
        "token_endpoint_auth_methods_supported": ["client_secret_basic"],
    }

    def fake_get(_self: httpx.Client, url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(
            200, json=discovery_no_userinfo, request=httpx.Request("GET", url)
        )

    def fake_post(_self: httpx.Client, url: str, **kwargs: Any) -> httpx.Response:
        assert kwargs.get("auth") == ("oidc-client", "oidc-secret")
        assert "client_secret" not in kwargs.get("data", {})
        return httpx.Response(
            200,
            json={
                "id_token": _fake_id_token(
                    {
                        "aud": ["oidc-client", "other-aud"],
                        "sub": "sub-idtoken-1",
                        "email": email,
                        "given_name": "Ada",
                        "family_name": "Lovelace",
                    }
                )
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    monkeypatch.setattr(httpx.Client, "post", fake_post)

    try:
        state = oauth._make_state("oidc")
        r = client.get(
            f"{settings.API_V1_STR}/oauth/oidc/callback",
            params={"code": "abc", "state": state},
            cookies={oauth.OAUTH_STATE_COOKIE: state},
            follow_redirects=False,
        )
        assert r.status_code == 307, r.text
        user = db.exec(select(User).where(User.email == email)).one()
        assert user.oidc_id == "sub-idtoken-1"
        assert user.full_name == "Ada Lovelace"
    finally:
        db.execute(delete(User).where(User.email == email))  # type: ignore[arg-type]
        db.commit()


def test_oidc_callback_rejects_wrong_audience_and_sub_mismatch(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx

    from app.api.routes import oauth

    _configure_oidc(db)

    def fake_get(_self: httpx.Client, url: str, **_kwargs: Any) -> httpx.Response:
        if url.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json=_AUTHENTIK_DISCOVERY_DOC,
                request=httpx.Request("GET", url),
            )
        return httpx.Response(
            200,
            json={"sub": "different-sub", "email": "x@example.com"},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx.Client, "get", fake_get)

    # 1. Wrong audience in id_token
    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda _self, url, **_kw: httpx.Response(
            200,
            json={
                "access_token": "tok",
                "id_token": _fake_id_token({"aud": "wrong-client", "sub": "s1"}),
            },
            request=httpx.Request("POST", url),
        ),
    )
    state1 = oauth._make_state("oidc")
    r1 = client.get(
        f"{settings.API_V1_STR}/oauth/oidc/callback",
        params={"code": "abc", "state": state1},
        cookies={oauth.OAUTH_STATE_COOKIE: state1},
        follow_redirects=False,
    )
    assert r1.status_code == 400
    assert r1.json()["detail"] == "Invalid OIDC id_token"

    # 1b. Missing audience in id_token (OIDC Core requires aud)
    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda _self, url, **_kw: httpx.Response(
            200,
            json={
                "access_token": "tok",
                "id_token": _fake_id_token({"sub": "s1"}),
            },
            request=httpx.Request("POST", url),
        ),
    )
    state1b = oauth._make_state("oidc")
    r1b = client.get(
        f"{settings.API_V1_STR}/oauth/oidc/callback",
        params={"code": "abc", "state": state1b},
        cookies={oauth.OAUTH_STATE_COOKIE: state1b},
        follow_redirects=False,
    )
    assert r1b.status_code == 400
    assert r1b.json()["detail"] == "Invalid OIDC id_token"

    # 2. Sub mismatch between id_token and userinfo (OIDC Core 5.3.2)
    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda _self, url, **_kw: httpx.Response(
            200,
            json={
                "access_token": "tok",
                "id_token": _fake_id_token({"aud": "oidc-client", "sub": "sub-a"}),
            },
            request=httpx.Request("POST", url),
        ),
    )
    state2 = oauth._make_state("oidc")
    r2 = client.get(
        f"{settings.API_V1_STR}/oauth/oidc/callback",
        params={"code": "abc", "state": state2},
        cookies={oauth.OAUTH_STATE_COOKIE: state2},
        follow_redirects=False,
    )
    assert r2.status_code == 400
    assert r2.json()["detail"] == "OIDC userinfo subject mismatch"


def test_oidc_callback_handles_idp_error_and_ldap_refusal_and_approval(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx
    from sqlmodel import select

    from app.api.routes import oauth
    from app.core.security import get_password_hash
    from app.models import User

    _configure_oidc(db, require_approval=True)

    # 1. IdP error query param
    state_err = oauth._make_state("oidc")
    r_err = client.get(
        f"{settings.API_V1_STR}/oauth/oidc/callback",
        params={
            "state": state_err,
            "error": "access_denied",
            "error_description": "User cancelled",
        },
        cookies={oauth.OAUTH_STATE_COOKIE: state_err},
        follow_redirects=False,
    )
    assert r_err.status_code == 400
    assert "User cancelled" in r_err.json()["detail"]

    # 2. LDAP account refusal (including mixed-case stored email)
    ldap_email = "Oidc-Ldap@Example.com"
    pending_email = "oidc-pending@example.com"
    db.add(
        User(
            email=ldap_email,
            hashed_password=get_password_hash("x-password-1"),
            ldap_id="dir-oidc",
        )
    )
    db.commit()

    current_user_claims: dict[str, str] = {
        "sub": "sub-ldap-oidc",
        "email": "oidc-ldap@example.com",
    }

    def fake_get(_self: httpx.Client, url: str, **_kwargs: Any) -> httpx.Response:
        if url.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json=_AUTHENTIK_DISCOVERY_DOC,
                request=httpx.Request("GET", url),
            )
        return httpx.Response(
            200, json=current_user_claims, request=httpx.Request("GET", url)
        )

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda _self, url, **_kw: httpx.Response(
            200,
            json={"access_token": "tok"},
            request=httpx.Request("POST", url),
        ),
    )

    try:
        state_ldap = oauth._make_state("oidc")
        r_ldap = client.get(
            f"{settings.API_V1_STR}/oauth/oidc/callback",
            params={"code": "abc", "state": state_ldap},
            cookies={oauth.OAUTH_STATE_COOKIE: state_ldap},
            follow_redirects=False,
        )
        assert r_ldap.status_code == 403
        ldap_user = db.exec(select(User).where(User.email == ldap_email)).one()
        assert ldap_user.oidc_id is None

        # 3. Require approval flow
        current_user_claims = {
            "sub": "sub-pending-oidc",
            "email": pending_email,
            "name": "Pending OIDC",
        }
        state_p1 = oauth._make_state("oidc")
        r_p1 = client.get(
            f"{settings.API_V1_STR}/oauth/oidc/callback",
            params={"code": "abc", "state": state_p1},
            cookies={oauth.OAUTH_STATE_COOKIE: state_p1},
            follow_redirects=False,
        )
        assert r_p1.status_code == 307
        assert r_p1.headers["location"].endswith(
            "/oauth-callback?error=pending_approval"
        )

        pending_user = db.exec(select(User).where(User.email == pending_email)).one()
        assert pending_user.is_active is False

        pending_user.is_active = True
        db.add(pending_user)
        db.commit()

        state_p2 = oauth._make_state("oidc")
        r_p2 = client.get(
            f"{settings.API_V1_STR}/oauth/oidc/callback",
            params={"code": "abc", "state": state_p2},
            cookies={oauth.OAUTH_STATE_COOKIE: state_p2},
            follow_redirects=False,
        )
        assert r_p2.status_code == 307
        assert "/oauth-callback?token=" in r_p2.headers["location"]
    finally:
        db.execute(
            delete(User).where(User.email.in_([ldap_email, pending_email]))  # type: ignore[attr-defined]
        )
        db.commit()
