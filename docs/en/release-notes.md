# Release Notes

<!-- The `latest-changes` workflow appends merged-PR entries directly beneath the
level-2 "Unreleased" heading below (its `latest_changes_header` setting). Keep
that heading here permanently, even when empty: with the heading gone the bot
matches the next occurrence of its header string and overwrites whatever
follows it. That has wiped published sections twice. Never write the heading
text, with its leading hashes, anywhere else in this file, including in this
comment: the bot matches the first occurrence, which put entries inside this
comment before 0.6.2. Move entries out of it into the version section as part
of cutting a release; do not delete the heading itself. -->

## Unreleased

## v0.7.4

This release adds generic OpenID Connect (OIDC) authentication support with `.well-known/openid-configuration` discovery, allowing sign-in with any standards-compliant OIDC identity provider (Authentik, Authelia, Okta, Auth0, Pocket ID, Zitadel, Dex, Keycloak, etc.). It includes one database migration; rebuild the images. See **Upgrading from 0.7.3**.

### Features

* ✨ **Generic OIDC authentication.** Added an `oidc` authentication provider with automatic `.well-known/openid-configuration` discovery and thread-safe 5-minute endpoint caching (while keeping the existing `keycloak` provider intact for backwards compatibility). Supports `userinfo_endpoint` with `id_token` claims fallback, configurable display name (`OIDC_DISPLAY_NAME`), `require_approval`, and a new configuration card in Admin → Authentication Providers plus a dynamic login button. PR [#483](https://github.com/thangphan205/tacacs-ng-ui/pull/483) closes [#482](https://github.com/thangphan205/tacacs-ng-ui/issues/482).

### Security

* 🔒 **OIDC token validation and auth hardening.** Enforces a valid `aud` claim on `id_token` per OIDC Core 2.0, honors `token_endpoint_auth_methods_supported` with HTTP Basic Auth (`client_secret_basic`) fallback when `client_secret_post` is not advertised, refuses linking to LDAP directory accounts, and uses case-insensitive email matching during OAuth/OIDC account linking.

### Upgrading from 0.7.3

* **Rebuild the images.** The backend runs Alembic migration `d4f1a8c29e53` on start to add the nullable `oidc_id` column and unique index (`ix_user_oidc_id`) on the `user` table.
* **Configuring Generic OIDC (optional).** Configure `OIDC_*` environment variables (or configure the provider in Admin → Authentication Providers) and register `https://<your app host>/api/v1/oauth/oidc/callback` as the redirect URI at your identity provider.

### Internal

* ⬆ Bump `es-toolkit` from 1.42.0 to 1.54.0 in `/frontend`. PR [#481](https://github.com/thangphan205/tacacs-ng-ui/pull/481).
* 🔖 Release 0.7.4.

## v0.7.3

This is a maintenance release: tac_plus-ng now writes its logs where the app reads them, and the backend starts with sentry-sdk 3.x. No database migration; rebuild the images. See **Upgrading from 0.7.2**.

### Fixes

* 🐛 **Log destinations follow `TACACS_LOG_DIRECTORY`.** tac_plus-ng wrote logs to the stored `*_logfile_destination` values while statistics, alerts, SIEM and the TACACS Logs page read under `TACACS_LOG_DIRECTORY`. With a custom directory, or a destination edited in the UI, the readers found nothing. The four destinations are now derived (`{TACACS_LOG_DIRECTORY}/%Y/%m/<type>-%Y-%m-%d.log`), shown read-only in NG Settings, and any other value is refused. `TACACS_LOG_DIRECTORY` must be an absolute path without whitespace, quotes, braces, `#`, `%` or `\`. Fixes [#465](https://github.com/thangphan205/tacacs-ng-ui/issues/465).
* 🐛 Join log paths so `TACACS_LOG_DIRECTORY` works without a trailing slash.
* 🐛 **Sentry 3.x.** `enable_tracing` and `send_default_pii` were removed in sentry-sdk 3, so startup failed when `SENTRY_DSN` was set. Tracing now uses `traces_sample_rate`, and `data_collection` keeps user info, request bodies and sensitive headers, cookies and query parameters out, with stack-frame variables scrubbed.

### Security

* 🔒 Override `semver` under `@hey-api/shared` to 7.8.6, and `js-yaml` and `cross-spawn` to patched versions, in the frontend.

### Upgrading from 0.7.2

* **Rebuild the images.** There is no database migration.
* **Log destinations are derived.** If your logs are not under the default directory, set `TACACS_LOG_DIRECTORY` in `.env`. Then check the TACACS Configs page for unapplied changes, Generate and Activate, so tac_plus-ng writes where the app reads.

### Internal

* ⬆ Dependency bumps: cryptography 51.0.1, httpx 0.29.0, webauthn 3.1.0, sentry-sdk 3.x, sqlmodel, pytest, filelock, coverage, email-validator, Traefik v3.8, Playwright 1.66.1, Biome 2.6.11 and other frontend packages.
* 🔧 Ignore major PostgreSQL bumps in dependabot.
* 🔖 Release 0.7.3.

## v0.7.2

This is a security release, with a redesigned Alert Events page. In 0.7.1 the audit log could be read without signing in, and users who are not superusers could read host keys, RADIUS secrets, MAVIS passwords and notification channel tokens through the API. It has one database migration, which cannot be undone; see **Upgrading from 0.7.1**.

### Security

* 🔒 **The audit log requires sign-in again.** `GET /api/v1/audit_logs/` and `/{id}` answered without a token. Users who are not superusers now see only their own entries, and get 403 for anyone else's. `limit` is capped at 200. A new test fails if any `/api/v1` operation is left without authentication by mistake.
* 🔒 **Secrets no longer reach users who are not superusers.** For them, the API now masks host TACACS+ keys and RADIUS secrets, secret MAVIS values (`LDAP_PASSWD` and similar), and the keys, password hashes and clear passwords in the generated config. This applies to config preview, active config, saved configs and Configuration Options. Search no longer matches inside those secret fields, so it can't be used to guess them. Superusers see everything as before.
* 🔒 **Only superusers can manage notification channels.** Creating, editing, deleting and testing a channel now needs a superuser. Changes to channels are audit-logged. Users who are not superusers still see the channels, with bot tokens, webhook URLs, SMTP passwords and other secret keys in `config_json` masked.
* 🔒 **Secrets typed into free text are kept out of the audit log.** Credentials inside Configuration Options, script bodies, notification channel settings and descriptions (`password login = clear "…"`, `key = "…"`, Telegram bot tokens) are now masked when the entry is written. A migration masks rows already stored. MCP output masks more password and key forms too (`password <any> = clear|crypt|…`, `radius.key`, unquoted passwords).
* 🔒 **OAuth sign-in is tied to the browser that started it.** Google, Keycloak and Microsoft sign-in now uses a random state, signed and bound to the provider. That state is also stored in an HttpOnly, SameSite=Lax cookie, and the callback must present both. A sign-in link started in one browser can no longer be finished in another.

### Features

* ✨ Redesign the Alert Events page and its detail view.

### Fixes

* 🐛 Keep the Actions column header on one line in tables with a fixed layout.

### Upgrading from 0.7.1

* **Rebuild the images.** The backend runs the migration on start.
* **Migration `c7e3a9d14f20` cannot be undone.** It overwrites credentials found in existing audit log rows with `[redacted]`. Downgrading does nothing, and the values can't be recovered. Take a database backup first if you need the old rows.
* **Accounts that are not superusers can do less.** They can no longer change notification channels, they see only their own audit entries, and they get secrets masked. Make an account a superuser if it needs any of these.
* **OAuth redirect URI must be on the app's own host.** The state cookie is set on the app's origin under `/api/v1/oauth`. If a Google, Keycloak or Microsoft redirect URI points at a different host than `FRONTEND_HOST` (an old setup with a separate API domain), sign-in now fails with "Invalid OAuth state". Set it to `https://<your app host>/api/v1/oauth/<provider>/callback`, both in the app and at the identity provider.
* **API clients:** asking for an audit log `limit` above 200 now returns 422.

### Internal

* 🔖 Release 0.7.2. PR [#447](https://github.com/thangphan205/tacacs-ng-ui/pull/447) by [@thangphan205](https://github.com/thangphan205).

## v0.7.1

This release moves the RADIUS settings to their own page and closes a config-injection gap: names and actions are written into the generated config as bare tokens, and a value such as a username containing `}` could add a second block. No database migration; rebuild the images. See **Upgrading from 0.7.0**.

### Security

* 🔒 **Names and actions can no longer add config.** Usernames, `member` lists, group names, host names and parents, ruleset names and every profile, ruleset and script `action` are now checked on entry (REST, MCP write keys and the Add / Edit forms): whitespace, braces, quotes, `#`, `\` and `= , ( ) !` are refused. On update the check applies only to a value that changes, so existing names such as `o'brien` or `DOMAIN\user` stay editable. Generate also drops anything that would change the config's structure, and fails closed: such hosts, groups and users are left out, a rule keeps its place as `ruleset_<id>`, and an unsafe action is written as `deny`. PR [#443](https://github.com/thangphan205/tacacs-ng-ui/pull/443) by [@thangphan205](https://github.com/thangphan205).

### Features

* ✨ Move RADIUS settings to their own page under AAA Config. PR [#444](https://github.com/thangphan205/tacacs-ng-ui/pull/444) by [@thangphan205](https://github.com/thangphan205).
  * RADIUS is now set up under **AAA Config → RADIUS** instead of **NG Settings → RADIUS**. The sidebar section formerly called **TACACS+ Config** is now **AAA Config**.
  * When RADIUS is on, the page shows the listen addresses and ports that go into the generated config and lists the hosts that have their own RADIUS secret.
  * Saving NG Settings no longer sends the RADIUS fields, so it cannot overwrite changes saved on the RADIUS page.
* 🎨 Redesign the Add/Edit Host modal with a structured layout and a live preview of the host's config.

### Docs

* 📝 Release notes: detail the RADIUS page move and host modal redesign. PR [#445](https://github.com/thangphan205/tacacs-ng-ui/pull/445) by [@thangphan205](https://github.com/thangphan205).
* 📝 README: RADIUS and 0.7.0. PR [#441](https://github.com/thangphan205/tacacs-ng-ui/pull/441) by [@thangphan205](https://github.com/thangphan205).
* 📝 Release notes: include #439 in 0.7.0. PR [#440](https://github.com/thangphan205/tacacs-ng-ui/pull/440) by [@thangphan205](https://github.com/thangphan205).

### Upgrading from 0.7.0

* **Rebuild the images.** There is no database migration and no new setting.
* **The RADIUS settings moved** to **AAA Config → RADIUS** in the sidebar. The stored values are unchanged.
* **Names with a quote, `#` or `\` keep working** and stay editable. A stored name or action with whitespace or braces, which only got in before this fix, is now left out of the generated config (an action becomes `deny`). Check the TACACS Configs page for unapplied changes, then Generate and Activate.

### Internal

* 🔖 Release 0.7.1. PR [#446](https://github.com/thangphan205/tacacs-ng-ui/pull/446) by [@thangphan205](https://github.com/thangphan205).

## v0.7.0

This release adds RADIUS for devices that can't use TACACS+, such as MikroTik RouterOS. The same tac_plus-ng answers RADIUS on UDP 1812/1813, with the same users, groups, profiles and rulesets, and RADIUS logins show up in the same Events, statistics, alerts and SIEM feed. RADIUS is **off by default**: until it is turned on, the generated config has no RADIUS in it at all. The release also closes a gap that RADIUS-only hosts would have opened: tac_plus-ng accepts cleartext TACACS+ from a host that has no key. It also stops a TACACS+ user's clear password or password type from adding config. It has one database migration, reversible; see **Upgrading from 0.6.9**.

### Security

* 🔒 **A host without a TACACS+ key can't be used to log in over TACACS+.** tac_plus-ng refuses unencrypted TACACS+ from a `host` with no `key`, but reads a request sent without the unencrypted flag as cleartext and checks the password in it. A RADIUS-only host (a RADIUS secret, no TACACS+ key, no parent) would therefore have let anyone at its address log in over TACACS+ without a shared secret, whether RADIUS was on or not. Such a host, and a host whose parent is not in the generated config, now gets an internal key derived from `SECRET_KEY` that no device knows. It never changes between Generate runs and is redacted in MCP output. PR [#436](https://github.com/thangphan205/tacacs-ng-ui/pull/436) by [@thangphan205](https://github.com/thangphan205).
* 🔒 **A TACACS+ user's password can no longer add config.** A `clear` password is written inside quotes (`password login = clear "…"`, and now the chap / ms-chap lines too), and a quote, backslash or line break in it ended the string, so the rest was read as config inside the `user { }` block. `password_type`, written without quotes on the same line, accepted any text from the REST API and MCP write tools. A clear password now refuses `"`, `\` and line breaks, `password_type` must be `clear`, `crypt` or `mavis`, and Generate leaves out a stored user that fails either check. `crypt` passwords are hashed before they are stored and are unaffected. PR [#439](https://github.com/thangphan205/tacacs-ng-ui/pull/439) by [@thangphan205](https://github.com/thangphan205), fixes [#437](https://github.com/thangphan205/tacacs-ng-ui/issues/437).

### Features

* ✨ **RADIUS from the same tac_plus-ng.** **NG Settings → RADIUS** turns it on and sets the authentication and accounting ports (UDP 1812 / 1813). PRs [#423](https://github.com/thangphan205/tacacs-ng-ui/pull/423), [#424](https://github.com/thangphan205/tacacs-ng-ui/pull/424) and [#425](https://github.com/thangphan205/tacacs-ng-ui/pull/425) by [@thangphan205](https://github.com/thangphan205). See [RADIUS](radius.md) and the [MikroTik example](config-examples/mikrotik.md).
  * **Per-host RADIUS Secret**, inherited through **Parent** like the TACACS+ key. A host can have a TACACS+ key, a RADIUS secret or both; the server answers RADIUS only for hosts with a RADIUS secret. While RADIUS is on, the Hosts list shows a **Protocols** column, and the TACACS Configs page warns when hosts have RADIUS secrets while RADIUS is off.
  * **Vendor attributes from a built-in dictionary**: the standard attributes plus MikroTik, Cisco, Microsoft, Fortinet, Palo Alto, Juniper, Aruba and Huawei. More vendors can be added as `radius.dictionary` text under **NG Settings → RADIUS**; it is checked against the dictionary grammar and by Generate.
  * **Add RADIUS Attribute** in a profile's menu writes the `if (aaa.protocol == radius)` script and the `set radius[…]` line. Profile script key and value fields suggest attribute names while RADIUS is on.
  * RADIUS lines go into the same authentication and accounting log files. **Events** gets a protocol column and filter (`protocol=` on `GET /tacacs_logs/events`), and SIEM syslog and webhook events carry `protocol` (`tacacs` / `radius`).
  * The MCP server redacts RADIUS secrets and its syntax reference says whether RADIUS is on. The default-credentials warning also covers RADIUS secrets still set to `change_this`.

### Fixes

* 🐛 **RADIUS CHAP and MS-CHAP logins.** Users with password type `clear` now also get `password chap` and `password ms-chap` lines, so CHAP and MS-CHAPv2 work. MikroTik RouterOS logs in with MS-CHAPv2, so its users need password type `clear`; `crypt` users can use PAP only. PR [#426](https://github.com/thangphan205/tacacs-ng-ui/pull/426) by [@thangphan205](https://github.com/thangphan205).

### Upgrading from 0.6.9

* **Rebuild the images.**
* **One migration**, `b5d2e7f41c86`, applied by `prestart.sh` on the primary (standbys receive it through replication). It adds `radius_enabled`, `radius_auth_port`, `radius_acct_port` and `radius_dictionary_extra` to `tacacsngsetting` and `radius_secret_key` to `host`. The non-null columns have server defaults (off, 1812, 1813). Reversible.
* **New optional settings:** `RADIUS_ENABLED`, `RADIUS_AUTH_PORT`, `RADIUS_ACCT_PORT`. They are read on first startup only, to seed **NG Settings → RADIUS**; after that the UI owns them.
* ⚠️ **`docker-compose.yml` now publishes `1812/udp` and `1813/udp`** on the backend. Nothing listens there until RADIUS is enabled. If you change the ports in the UI, change them in compose as well. With your own compose file or firewall, or on HA, open them on every node.
* **The generated config does not change** until RADIUS is enabled, except for the Security fix above: a host with no TACACS+ key of its own and no parent in the config now gets a `key` line. After upgrading, the TACACS Configs page shows unapplied changes for such hosts; Generate and Activate to apply them.
* **Check clear passwords.** A TACACS+ user whose stored `clear` password contains `"`, `\` or a line break, or whose password type is not `clear` / `crypt` / `mavis`, is now left out of the generated config (the backend logs `Leaving TACACS+ user … out of the config`). Such a config would not have passed the syntax check or would have contained injected lines. Set a new password for that user, then Generate.
* **SIEM consumers:** syslog messages have a new `protocol=` field after `type=`, and webhook events a `protocol` key. Parsers that read the key=value fields by name need no change.

### Internal

* 🔖 Release 0.7.0. PR [#438](https://github.com/thangphan205/tacacs-ng-ui/pull/438) by [@thangphan205](https://github.com/thangphan205).
* ⬆ Bump react-hook-form from 7.91.0 to 7.92.0 in /frontend. PR [#432](https://github.com/thangphan205/tacacs-ng-ui/pull/432) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @biomejs/biome from 2.5.15 to 2.6.8 in /frontend. PR [#434](https://github.com/thangphan205/tacacs-ng-ui/pull/434) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/router-plugin from 1.168.35 to 1.169.0 in /frontend. PR [#429](https://github.com/thangphan205/tacacs-ng-ui/pull/429) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump recharts from 3.10.1 to 3.11.0 in /frontend. PR [#433](https://github.com/thangphan205/tacacs-ng-ui/pull/433) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump emails from 1.1.2 to 1.1.3 in /backend. PR [#428](https://github.com/thangphan205/tacacs-ng-ui/pull/428) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump authlib from 1.9.1 to 1.9.9 in /backend. PR [#430](https://github.com/thangphan205/tacacs-ng-ui/pull/430) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump react-error-boundary from 6.1.3 to 6.1.6 in /frontend. PR [#435](https://github.com/thangphan205/tacacs-ng-ui/pull/435) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump scikit-learn from 1.9.0 to 1.9.1 in /backend. PR [#431](https://github.com/thangphan205/tacacs-ng-ui/pull/431) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Update psycopg[binary] requirement from <4.0.0,>=3.3.4 to >=3.3.9,<4.0.0 in /backend. PR [#427](https://github.com/thangphan205/tacacs-ng-ui/pull/427) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 🔖 Release 0.6.9. PR [#422](https://github.com/thangphan205/tacacs-ng-ui/pull/422) by [@thangphan205](https://github.com/thangphan205).

## v0.6.9

This release adds LDAP / Active Directory sign-in for the Web UI, shows when each TACACS+ user and each Web UI user last signed in, lets an administrator approve new users from an external identity provider, and redesigns the dashboard. It also fixes how the client address is found behind the reverse proxy: an `X-Forwarded-For` header written by the caller could set the address in audit rows and get past an API key's IP allow-list. It has three database migrations, all reversible; see **Upgrading from 0.6.8**.

### Security

* 🔒 **The client address can no longer be forged.** 0.6.8 took the leftmost `X-Forwarded-For` entry, which the caller writes, and uvicorn trusted the header from any peer. A client could therefore set the address stored in audit rows and the address an API key's **Allowed IPs** list was checked against, and so use a leaked MCP key from outside its allow-list. The backend now believes `X-Forwarded-For` only when the socket peer is a trusted proxy (`TRUSTED_PROXIES`, default `auto`: loopback plus the Docker networks the backend is attached to, never their gateway), and walks it from the right past trusted proxies. REST routes, the sign-in throttle and the MCP API-key check use the same rule. PR [#418](https://github.com/thangphan205/tacacs-ng-ui/pull/418) by [@thangphan205](https://github.com/thangphan205).
* 🔒 **Sign-ins are throttled.** Too many failed sign-ins within `LOGIN_THROTTLE_WINDOW_MINUTES` (15) give HTTP 429: 50 per client address on both login endpoints, and 10 per (username, client address) on the LDAP endpoint, so a directory lockout policy is not tripped from here. A local username is never throttled by name alone, so nobody can lock the local emergency administrator out from elsewhere. PR [#418](https://github.com/thangphan205/tacacs-ng-ui/pull/418) by [@thangphan205](https://github.com/thangphan205).

### Features

* ✨ **LDAP / Active Directory sign-in for the Web UI.** **Admin → Auth Providers → LDAP / AD** connects the dashboard to FreeIPA, Active Directory, OpenLDAP or a custom schema over LDAPS, StartTLS or (only when explicitly allowed) plain LDAP. No identity provider or internet access is needed. PR [#418](https://github.com/thangphan205/tacacs-ng-ui/pull/418) by [@thangphan205](https://github.com/thangphan205), refs [#404](https://github.com/thangphan205/tacacs-ng-ui/issues/404).
  * Provider presets for attributes and filters, several servers in priority order, an encrypted bind password, an optional **Required LDAP Group** (name or DN, nested AD groups included), a custom CA, **Prefill from MAVIS**, **Test Connection** and **Test User Login**.
  * The login page gets two tabs, **LDAP** and **Local Account**, each with its own endpoint (`/login/ldap/access-token`, `/login/access-token`). A local sign-in never contacts the directory, so the local administrator gets in when every LDAP server is down.
  * Failover to the next server happens only when a server cannot be reached; a wrong password or missing group ends the sign-in. Each failover is audited as `LDAP_FAILOVER`.
  * LDAP decides who can sign in, not what they can do: a first sign-in creates a regular account, promoted in **Users Management**. Accounts are keyed on the entry's permanent ID (`objectGUID` / `ipaUniqueID` / `entryUUID`), so a re-created username never inherits someone else's account. Existing local accounts are linked by email only when **Link existing local accounts by email** is on, and never a superuser's.
  * Directory accounts are directory-only: no local password, password reset, passkeys, API keys or Google / Keycloak / Microsoft sign-in, so removing someone from the directory or the group removes their access once their token expires (`LDAP_ACCESS_TOKEN_EXPIRE_MINUTES`, 480). **Reset LDAP link** in **Edit User** re-keys an account.
  * ⚠️ **Allow password login** off (under **Passkeys**) now turns off *local* passwords only: LDAP keeps working under its own **Enable** switch.
* ✨ **Last authenticated time for TACACS+ users.** The TACACS Users list shows each user's latest successful TACACS+ login on any node, from the statistics run plus today's live log files. PR [#419](https://github.com/thangphan205/tacacs-ng-ui/pull/419) by [@thangphan205](https://github.com/thangphan205).
* ✨ **Last login time for Web UI users.** **Users Management** shows each user's latest successful sign-in by any method. Sign-ins on a standby node are not recorded. PR [#420](https://github.com/thangphan205/tacacs-ng-ui/pull/420) by [@thangphan205](https://github.com/thangphan205).
* ✨ **Admin approval for new external users.** Google, Keycloak, Microsoft and LDAP each get a **Require admin approval for new users** switch, off by default. When on, an account created by a first sign-in starts inactive and the login page shows *Pending Administrator Approval* until a superuser activates it. PR [#421](https://github.com/thangphan205/tacacs-ng-ui/pull/421) by [@thangphan205](https://github.com/thangphan205).
* 🎨 **Redesigned dashboard.** Today's KPIs, today's AAA breakdown next to the TACACS+ inventory, one trend chart with Top 5 lists under a shared filter, and the last TACACS+ log events next to recent audit activity. By [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 Legacy time zone aliases such as `Asia/Saigon` resolve on every node: the backend now ships the `tzdata` package instead of relying on the image's zone files. By [@thangphan205](https://github.com/thangphan205).

### Upgrading from 0.6.8

* **Rebuild the images.** The backend gains `ldap3` and `tzdata`.
* **Three migrations**, applied by `prestart.sh` on the primary (standbys receive them through replication): `e4b9c2d71a38` adds `user.ldap_id`, `f7a1c3d92b40` adds `tacacsuser.last_authenticated_at`, `a8c4e1b93d20` adds `user.last_login_at`. All are nullable columns and reversible.
* **New optional settings:** `TRUSTED_PROXIES`, `LOGIN_THROTTLE_WINDOW_MINUTES`, `LOGIN_THROTTLE_MAX_FAILURES_PER_USER`, `LOGIN_THROTTLE_MAX_FAILURES_PER_IP`, and `LDAP_*` (`LDAP_HOSTS`, `LDAP_PROVIDER_TYPE`, `LDAP_BASE_DN`, `LDAP_BIND_DN`, `LDAP_BIND_PASSWORD`, `LDAP_REQUIRED_GROUP`, `LDAP_ALLOW_INSECURE`, `LDAP_ACCESS_TOKEN_EXPIRE_MINUTES`, `LDAP_MAX_CONCURRENT_SIGNINS`). The `LDAP_*` connection values only prefill the form until it is saved.
* ⚠️ **Check `TRUSTED_PROXIES` if you do not use the bundled compose stack.** `auto` covers the bundled nginx and Traefik on any Docker network. Under host networking, on Kubernetes, or behind an extra proxy or CDN, list the proxies yourself (for example `TRUSTED_PROXIES=auto,104.16.0.0/13`); otherwise every request appears to come from the proxy, so audit rows show its address, the per-address throttle counts all clients together and API-key IP allow-lists see the proxy. The backend logs `X-Forwarded-For ... not in TRUSTED_PROXIES` once an hour naming an untrusted proxy. List proxies only, never office LAN ranges.
* **Last Authenticated** starts empty. To fill it from log files still on disk, run `python scripts/tacacs_logs_authentication.py YYYY-MM-DD` for those days.
* LDAP is off until enabled, so the login page is unchanged until then. On HA, upgrade every node; a first LDAP sign-in must happen on the primary, since a standby never creates users.

### Internal

* 👷 Deploy `main` to the test server on push; the production deploy workflow is disabled. By [@thangphan205](https://github.com/thangphan205).
* ⬆ Bump coverage from 7.17.1 to 7.17.3 in /backend. PR [#417](https://github.com/thangphan205/tacacs-ng-ui/pull/417) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump dnspython from 2.9.0 to 2.9.2 in /backend. PR [#416](https://github.com/thangphan205/tacacs-ng-ui/pull/416) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @chakra-ui/react from 3.36.1 to 3.38.0 in /frontend. PR [#411](https://github.com/thangphan205/tacacs-ng-ui/pull/411) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @simplewebauthn/browser from 13.3.0 to 14.0.0 in /frontend. PR [#414](https://github.com/thangphan205/tacacs-ng-ui/pull/414) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-router from 1.170.32 to 1.170.46 in /frontend. PR [#415](https://github.com/thangphan205/tacacs-ng-ui/pull/415) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump pydantic-settings from 2.15.0 to 2.16.2 in /backend. PR [#412](https://github.com/thangphan205/tacacs-ng-ui/pull/412) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump playwright from v1.65.0-noble to v1.65.1-noble in /frontend. PR [#407](https://github.com/thangphan205/tacacs-ng-ui/pull/407) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-query from 5.105.3 to 5.107.1 in /frontend. PR [#413](https://github.com/thangphan205/tacacs-ng-ui/pull/413) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump pyjwt from 2.15.0 to 2.15.1 in /backend. PR [#409](https://github.com/thangphan205/tacacs-ng-ui/pull/409) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump vite from 8.3.5 to 8.3.8 in /frontend. PR [#408](https://github.com/thangphan205/tacacs-ng-ui/pull/408) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump opentelemetry-api from 1.45.1 to 1.45.2 in /backend. PR [#405](https://github.com/thangphan205/tacacs-ng-ui/pull/405) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump actions/add-to-project from 2.0.0 to 2.0.1. PR [#403](https://github.com/thangphan205/tacacs-ng-ui/pull/403) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 🔖 Release 0.6.8. PR [#402](https://github.com/thangphan205/tacacs-ng-ui/pull/402) by [@thangphan205](https://github.com/thangphan205).

## v0.6.8

This release fixes how log lines are read. Lines with an empty port, an empty or non-IP client, or no username were dropped from the Events tab, the SIEM fields, the authorization and accounting statistics and the alert evaluator: up to 83 % of some devices' lines. It has no database migration.

### Fixes

* 🐛 **Every tac_plus-ng log line is parsed.** tac_plus-ng often leaves the port or the client empty, or logs a client that is not an IP address (`localhost`, `console`, `Unknown host - non-tty`). Every parser required a non-empty port and an IP-shaped client, so it dropped those lines. Lines are now split by their TAB columns, in one parser shared by the Events tab, the SIEM shipper, the three statistics collectors, today's live numbers and the alert evaluator.
  * The Events tab and the SIEM show the client as logged, and `—` / `client_ip=-` when there is none. A line with no username is kept too: it shows `—` / `username=-` and counts in the per-device alert totals, but not in per-user statistics.
  * Statistics and alerts attribute a line to the client when it is an IP address, and otherwise to the NAS, as authentication statistics already did.
  * The authorization result and the accounting action are read from their own columns. A profile name such as `permit_all` can no longer decide the result, and a Juniper NETCONF `hello` mentioning `startup` is no longer counted as an accounting `start`.
  * Usernames are no longer limited to letters, digits, `.`, `_` and `-` (`user@domain`, `DOMAIN\user`).
  * Failed logins are counted the same way everywhere. Today's live numbers and the alert evaluator counted every `failed` or `denied` line, including `password change failed`, so password-policy rejections fed brute-force alerts, and today's count dropped once the day was collected. They now count login lines only, like the daily statistics. The Events tab still marks a failed password change as `failed`.

  ⚠️ API: `TacacsLogEvent.client_ip` and `TacacsLogEvent.username` can now be `null`. PR [#401](https://github.com/thangphan205/tacacs-ng-ui/pull/401) by [@thangphan205](https://github.com/thangphan205), closes [#400](https://github.com/thangphan205/tacacs-ng-ui/issues/400). Thanks to [@luccascruz](https://github.com/luccascruz) for the report and for testing on real logs.

### Upgrading from 0.6.7

No database migration and no new settings. Statistics already stored are not recomputed: to recount a past day whose log file is still on disk, run the three statistics scripts with its date, for example `python scripts/tacacs_logs_authorization.py YYYY-MM-DD`. On HA, upgrade every node: each one parses its own log files.

### Internal

* 🔖 Release 0.6.7. PR [#398](https://github.com/thangphan205/tacacs-ng-ui/pull/398) by [@thangphan205](https://github.com/thangphan205).

## v0.6.7

This release adds real-time SIEM forwarding configured in the UI, a remote syslog option in tac_plus-ng, clearer alert notifications and a new rule for logins at unusual hours. It keeps secrets out of the audit log, stores every timestamp with its time zone, and stops background jobs from running once per uvicorn worker. It has five database migrations, one of them irreversible; see **Upgrading from 0.6.6**.

### Security

* 🔒 **Secrets no longer reach the audit log.** Audit entries stored a snapshot of the changed object, and the Audit Logs page shows it to every superuser. For TACACS+ users, hosts, MAVIS entries and generated configs, that snapshot held the password hash, the host's shared secret, the LDAP bind password or the whole config. Every new entry is now redacted when written, whichever path creates it (REST, MCP, anything later). A redacted field shows `[redacted]`, or `[redacted: changed]` when an update changed it. Migration `d8a41f6b2c95` applies the same rules to rows already stored. The values were never sent to a SIEM. If access to the audit page or to database backups was wider than you trust, consider rotating host secrets and TACACS+ passwords. PR [#397](https://github.com/thangphan205/tacacs-ng-ui/pull/397) by [@thangphan205](https://github.com/thangphan205).

### Features

* ✨ **SIEM Integration page and real-time log shipping.** **Admin → SIEM Integration** (superusers only) configures forwarding: the sources (Authentication, Authorization, Accounting, Access, the app audit log), a Splunk HEC webhook and an RFC 5424 syslog receiver over UDP or TCP. It has **Send test event** and a status card, and is read-only on a standby. A new `siem_shipper` process on **every node** follows that node's log files and sends one event per line, usually within a second or two. Enabling forwarding starts at the end of the file; history is never replayed. Webhook delivery is at-least-once, with retry and backoff. Audit entries go to both sinks. The daily summary records sent before are gone. The `SIEM_*` env vars now only seed the settings once; after that the UI owns them. PR [#394](https://github.com/thangphan205/tacacs-ng-ui/pull/394) by [@thangphan205](https://github.com/thangphan205).
* ✨ **Remote syslog destination in tac_plus-ng.** **TACACS NG Settings → Remote Syslog Destination** (`IPv4[:port]`) makes tac_plus-ng send every event as UDP syslog (RFC 3164) from every node, in addition to the local log files. The syslog hostname is the node's `NODE_NAME`. Only an IPv4 address is accepted: tac_plus-ng silently ignores a hostname and misreads an IPv6 port. PR [#379](https://github.com/thangphan205/tacacs-ng-ui/pull/379) by [@thangphan205](https://github.com/thangphan205), closes [#373](https://github.com/thangphan205/tacacs-ng-ui/issues/373).
* ✨ **Clearer alert notifications.** Each channel gets a formatted message instead of a Python repr: the condition in words, top users, sources and devices (named from the Hosts table), whether a new username logged in successfully, config file names, actor IP, and times in the log time zone. Values are escaped per channel. Webhook `data` keeps every existing key and adds new ones. ⚠️ `changes[].at` is now ISO 8601 in the log time zone (`2026-11-07T21:00:25+07:00`) instead of `"… UTC"`; update webhook consumers that parse it. PR [#391](https://github.com/thangphan205/tacacs-ng-ui/pull/391) by [@thangphan205](https://github.com/thangphan205).
* ✨ **Login at Unusual Hour.** A new system rule flags a successful login whose hour, plus one hour either side, holds less than 2 % (the threshold) of that user's logins over the previous 30 days. Users with under 7 days of history are skipped. The rule is created **disabled**. Hourly login counts are collected on every statistics run whether or not it is on, so the baseline is ready when you switch it on. The On/Off badge in Alert Rules is now a switch that saves at once, for every rule. PR [#392](https://github.com/thangphan205/tacacs-ng-ui/pull/392) by [@thangphan205](https://github.com/thangphan205).
* ✨ **Alert details in Alert History.** Clicking a row opens what triggered the alert: usernames, source IPs, counts, config changes and the full delivery error. PR [#375](https://github.com/thangphan205/tacacs-ng-ui/pull/375) by [@thangphan205](https://github.com/thangphan205).
* ♻️ **One search and filter toolbar on every list page.** Filters use a shared select that is readable in dark mode, and rows-per-page sits next to the pagination everywhere. On **TACACS Logs → Files** the file type no longer overwrites the search text; `GET /tacacs_logs/files` takes `log_type`. PR [#393](https://github.com/thangphan205/tacacs-ng-ui/pull/393) by [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 **Timestamps are stored with their time zone.** Timestamp columns held the database server's local time, which the app read as UTC. Alert cooldowns and dedupe were off by the server's UTC offset (at UTC+7, a rule stayed silent 7 h longer than its cooldown), and the UI showed times in the wrong zone for admins elsewhere. Every column is now `timestamptz`, the API sends `…Z`, and the UI shows times in the viewer's zone with the zone named. Dashboard, AAA Statistics and Log Events take "today" from the log time zone. On HA, every node must run in the log time zone; the HA page and startup log now warn when one does not. PR [#395](https://github.com/thangphan205/tacacs-ng-ui/pull/395) by [@thangphan205](https://github.com/thangphan205).
* 🐛 **Background jobs run in one uvicorn worker, not four.** Each of the four workers ran its own alert, statistics, ML and audit-purge loops, so alerts fired up to four times and SIEM summaries were sent four times. A PostgreSQL advisory lock now elects one worker; another takes over if it dies. PR [#374](https://github.com/thangphan205/tacacs-ng-ui/pull/374) by [@thangphan205](https://github.com/thangphan205), part of [#372](https://github.com/thangphan205/tacacs-ng-ui/issues/372).
* 🐛 **Large log files open without freezing the tab.** The log viewer shows the last 1,000 lines (or matches) and renders big files as plain text. Log files can be downloaded from the dialog and from each row. Both routes refuse a stored path outside the log directory. PR [#376](https://github.com/thangphan205/tacacs-ng-ui/pull/376) by [@thangphan205](https://github.com/thangphan205), closes [#371](https://github.com/thangphan205/tacacs-ng-ui/issues/371).
* 🐛 **SIEM syslog reaches Graylog.** Messages over TCP ended with a NUL byte, which Graylog's default TCP input drops silently, and carried no timestamp or hostname. Syslog is now RFC 5424 with the node name, LF-terminated over one reused connection. PR [#377](https://github.com/thangphan205/tacacs-ng-ui/pull/377) by [@thangphan205](https://github.com/thangphan205), part of [#373](https://github.com/thangphan205/tacacs-ng-ui/issues/373).
* 🐛 SIEM audit events carry `entity_name` (and `renamed_from`), so a deleted object can still be identified. No other values are sent. PR [#396](https://github.com/thangphan205/tacacs-ng-ui/pull/396) by [@thangphan205](https://github.com/thangphan205).
* 🐛 The Actions column on Configuration Options stays visible when an option has long lines. PR [#390](https://github.com/thangphan205/tacacs-ng-ui/pull/390) by [@thangphan205](https://github.com/thangphan205).

### Docs

* 📝 List supported vendors and write the Cisco IOS-XE and Arista EOS guides, with a raw-script profile that limits read-only users to show commands. PR [#370](https://github.com/thangphan205/tacacs-ng-ui/pull/370) by [@thangphan205](https://github.com/thangphan205).

### Upgrading from 0.6.6

There are five database migrations. They run on the primary at start; standbys receive them through replication. Upgrade standbys together with the primary.

**Take a database backup first.** `d8a41f6b2c95` cannot be undone, and the backup will still hold the secrets it removes.

* `c4e9a2b7d815` adds `tacacsngsetting.remote_syslog_destination`, empty by default, so the generated config is unchanged.
* `b7d3f1a9c2e4` adds the `authenticationhourlystatistics` table. It fills from the next statistics run; to backfill a past day whose log file is still on disk, run `python scripts/tacacs_logs_authentication.py YYYY-MM-DD`.
* `a9c4e7f21d36` adds the `siemconfig` table. On the first primary start it is seeded once from the `SIEM_*` env vars; after that changes to those vars have no effect.
* `c3f8e2a91b47` converts every timestamp column to `timestamptz`, reading stored values in the database server's `TimeZone`. It assumes that setting has not changed since the rows were written. Each table is rewritten once; a large `auditlog` takes a moment.
* `d8a41f6b2c95` overwrites secrets already stored in `auditlog` with `[redacted]`. Its downgrade does nothing.

Also pull the new `docker-compose.yml`: the backend's `hostname` is now `${NODE_NAME:-primary}`, which tac_plus-ng uses as the syslog hostname. Every HA node's `TZ` must equal **TACACS NG Settings → Timezone**.

### Internal

* ⬆ Bump coverage from 7.15.4 to 7.17.1 in /backend. PR [#386](https://github.com/thangphan205/tacacs-ng-ui/pull/386) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @vitejs/plugin-react-swc from 4.3.1 to 4.3.3 in /frontend. PR [#385](https://github.com/thangphan205/tacacs-ng-ui/pull/385) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump playwright from v1.64.1-noble to v1.65.0-noble in /frontend. PR [#380](https://github.com/thangphan205/tacacs-ng-ui/pull/380) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump react-hook-form from 7.81.0 to 7.91.0 in /frontend. PR [#389](https://github.com/thangphan205/tacacs-ng-ui/pull/389) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-query-devtools from 5.102.4 to 5.105.3 in /frontend. PR [#388](https://github.com/thangphan205/tacacs-ng-ui/pull/388) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump shiki from 4.5.0 to 4.6.0 in /frontend. PR [#384](https://github.com/thangphan205/tacacs-ng-ui/pull/384) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump tenacity from 9.1.4 to 9.2.1 in /backend. PR [#387](https://github.com/thangphan205/tacacs-ng-ui/pull/387) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump react-dom and @types/react-dom in /frontend. PR [#382](https://github.com/thangphan205/tacacs-ng-ui/pull/382) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump mypy from 2.3.1 to 2.4.1 in /backend. PR [#383](https://github.com/thangphan205/tacacs-ng-ui/pull/383) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump python-multipart from 0.0.32 to 0.0.33 in /backend. PR [#381](https://github.com/thangphan205/tacacs-ng-ui/pull/381) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 🔖 Release 0.6.6. PR [#369](https://github.com/thangphan205/tacacs-ng-ui/pull/369) by [@thangphan205](https://github.com/thangphan205).

## v0.6.6

This release adds raw-script profiles, keeps alert history when no channel or a deleted channel is involved, and fixes AAA statistics days for installs outside UTC. It has four database migrations; see **Upgrading from 0.6.5**.

### Features

* ✨ **Raw-script profiles.** A profile can hold its own tac_plus-ng `script { }` body, so per-command authorization (nested `if`, `add`, regex on `cmd` or `device.name`) no longer needs the `profile` Configuration Option or placeholder Profile rows. Add/Edit Profile get a *Structured / Raw script* toggle and **Check with tac_plus-ng** (`POST /api/v1/profiles/check`). A profile is either structured or raw, never both. Text that would close the profile early, a pasted `profile`/`script {` wrapper, and `include` are refused. Generate refuses a profile defined both as a row and in the `profile` Configuration Option. `raw_script` is writable over MCP. PR [#366](https://github.com/thangphan205/tacacs-ng-ui/pull/366) by [@thangphan205](https://github.com/thangphan205), closes [#359](https://github.com/thangphan205/tacacs-ng-ui/issues/359).
* ✨ **Alert history records every firing and outlives its channel.** A rule that fires with no enabled notification channel is now recorded with status `no_channel` instead of leaving no trace, and deleting a channel keeps the events sent through it. Alert History gets a *No channel* filter, badge and count; `failed` no longer counts `no_channel` events. PR [#365](https://github.com/thangphan205/tacacs-ng-ui/pull/365) by [@thangphan205](https://github.com/thangphan205), closes [#357](https://github.com/thangphan205/tacacs-ng-ui/issues/357).
* ✨ **Searchable Parent Host field.** Add Host and Edit Host search by name, IPv4, IPv6 or description. Edit Host now shows the current parent, and the parent can be cleared. `GET /api/v1/hosts` takes `sort_by` and `sort_order` and defaults to name order, so the Hosts page is alphabetical. PR [#364](https://github.com/thangphan205/tacacs-ng-ui/pull/364) by [@thangphan205](https://github.com/thangphan205), closes [#360](https://github.com/thangphan205/tacacs-ng-ui/issues/360).
* ✨ **Refresh and auto-refresh on TACACS+ Logs.** Events and Files get a refresh button that keeps the current filters. Events also gets auto-refresh (off by default; 10, 30 or 60 s), which runs only while the date range includes today and pauses while the event drawer is open. PR [#363](https://github.com/thangphan205/tacacs-ng-ui/pull/363) by [@thangphan205](https://github.com/thangphan205), closes [#358](https://github.com/thangphan205/tacacs-ng-ui/issues/358).

### Fixes

* 🐛 **AAA statistics count days in the log timezone.** West of UTC, every daily chart showed the next day's numbers, and installs with a non-UTC `TZ` still counted "today" in UTC because `TACACS_TIMEZONE` defaulted to `UTC`. `log_date` is now a `date`, `TACACS_TIMEZONE` defaults to `TZ`, and every "today" (collectors, statistics, alert evaluator, UI) uses the log timezone. PR [#362](https://github.com/thangphan205/tacacs-ng-ui/pull/362) by [@thangphan205](https://github.com/thangphan205), closes [#356](https://github.com/thangphan205/tacacs-ng-ui/issues/356).
* 🐛 Open the Events date picker from either date field. PR [#368](https://github.com/thangphan205/tacacs-ng-ui/pull/368) by [@thangphan205](https://github.com/thangphan205), closes [#367](https://github.com/thangphan205/tacacs-ng-ui/issues/367).

### Docs

* docs: add TACACS+ integration guide for Ciena 6500. PR [#361](https://github.com/thangphan205/tacacs-ng-ui/pull/361) by [@luccascruz](https://github.com/luccascruz).

### Upgrading from 0.6.5

There are four database migrations. They run on the primary at start; standbys receive them through replication. Upgrade standbys together with the primary.

* `d5e1b7a3c946` changes `log_date` on the three statistics tables from timestamp to `date` and corrects the stored days. The correction assumes the PostgreSQL server `timezone` setting has not changed since the rows were written. If two rows for the same user, device and day result, the most recently updated one is kept.
* `e7f2c4a8b153` sets **TACACS NG Settings → Timezone** to the backend's `TZ` when `TZ` is a non-UTC zone and the setting still holds `UTC`. A `UTC` chosen on purpose is changed too; set it back in TACACS NG Settings. Later changes are never touched.
* `f3a8c1d5e927` makes `alertevent.channel_id` nullable with `ON DELETE SET NULL`. Existing rows are untouched. A downgrade deletes events with no channel.
* `b2d7e4f9a613` adds a nullable `profile.raw_script` column. A downgrade is refused while any profile uses a raw script.

### Internal

* 🔖 Release 0.6.5. PR [#355](https://github.com/thangphan205/tacacs-ng-ui/pull/355) by [@thangphan205](https://github.com/thangphan205).

## v0.6.5

This release fixes four bugs, two of them in high-availability deployments.

### Fixes

* 🐛 Run the activated config text on an HA standby. PR [#354](https://github.com/thangphan205/tacacs-ng-ui/pull/354) by [@thangphan205](https://github.com/thangphan205).
* 🐛 Never run scheduler, stats collection or cron on an HA standby. PR [#352](https://github.com/thangphan205/tacacs-ng-ui/pull/352) by [@thangphan205](https://github.com/thangphan205).
* 🐛 Limit AAA Statistics Today pie charts to top 5. PR [#351](https://github.com/thangphan205/tacacs-ng-ui/pull/351) by [@thangphan205](https://github.com/thangphan205).
* 🐛 Ignore activation header when diffing running config vs database. PR [#353](https://github.com/thangphan205/tacacs-ng-ui/pull/353) by [@thangphan205](https://github.com/thangphan205).

### Upgrading from 0.6.4

There is one database migration, `c3a9d7e5b102`, which adds a nullable `config_text` column to `tacacsconfig`. It runs on the primary at start; standbys receive it through replication.

Configs saved before this release have no stored text. Until one is re-generated or re-activated, a standby still regenerates it from the database, as before. Re-activate your current config once after upgrading so the standby runs exactly what you activated.

On a standby, the scheduler, peer stats collection and the nightly stats cron now stay off whatever the replicated `scheduler_enabled` value says. Existing standby `.env` files need no change.

### Internal

* 🔖 Release 0.6.4. PR [#350](https://github.com/thangphan205/tacacs-ng-ui/pull/350) by [@thangphan205](https://github.com/thangphan205).

## v0.6.4

This is a security release. Upgrade from any version since 0.4.0.

### Security

* 🔒 **Demo TACACS+ accounts no longer come back after a restart.** Since 0.4.0, every primary start re-applied the seed data by name: a deleted `user_admin` or `user_read_only` was re-created with the public password `change_this`, and a hardened one had its password type, group and description reset, so a change to `mavis` re-hashed `change_this`. The seeded profiles and ruleset had their privilege levels and `permit`/`deny` actions reset too. The next Generate + Activate then shipped a super-user with a known password to every device. The seed now runs once, on an empty database, and never modifies an existing row. A new `SEED_DEMO_DATA` setting (default `true`; `setup.sh` and the production deploy workflow set `false`) controls whether demo data is created at all. A new **Default demo credentials in use** warning on the TACACS Users, Hosts and TACACS Configs pages names every user or host in the generated config still on `change_this` (`GET /api/v1/tacacs_configs/default_credentials`). Reported by [@luccascruz](https://github.com/luccascruz). PR [#349](https://github.com/thangphan205/tacacs-ng-ui/pull/349).

### Upgrading from 0.6.3

There are no database migrations.

**Remove or change the demo credentials.** This release stops demo data from coming back but does not remove what is already there. After upgrading, check the new warning, or review `user_admin`, `user_read_only` and the `DEMO_HOSTS` host (`0.0.0.0/0`, key `change_this`). Change or delete them, then Generate + Activate.

`SEED_DEMO_DATA` is a new, optional setting. It only matters on a database that has never been initialized, so existing installs need no change. Leave it unset to keep the demo data on new test installs, or set it to `false`; `setup.sh` and the production deploy workflow now write `false`.

## v0.6.3

### Features

* ✨ **Profile and ruleset scripts keep the order you give them.** `tac_plus-ng` evaluates a script top to bottom and stops at the first `permit` or `deny`, and tries a ruleset's rules the same way. The generator read them with no fixed order, so an `UPDATE`, `VACUUM FULL` or restore could change which profile or privilege level a user got, and **Check** could not catch it. Profile scripts, ruleset scripts and rulesets now have a `position`. The Script Structure views and the Rulesets list show `#n` with ↑/↓ buttons, and new `POST /profilescripts/{id}/move`, `/rulesetscripts/{id}/move` and `/rulesets/{id}/move` endpoints reorder them (audit-logged). A create, edit, move or delete that would leave an `elif` or `else` without its `if` is refused with 400. MCP reads are ordered, and ruleset `position` is writable over MCP. PR [#341](https://github.com/thangphan205/tacacs-ng-ui/pull/341).

* ✨ **Exclude service accounts from AAA statistics.** Automation accounts, such as an inventory collector that logs into every device on a schedule, no longer take over top users, totals and trends. Superusers add usernames or `*` patterns (`svc_*`) under **AAA Statistics → Manage**. Excluded accounts are left out of the AAA Statistics page, the Dashboard and the statistics API, including past days. They still authenticate, and their events still reach the raw logs, the log viewer, alert rules, anomaly detection and SIEM forwarding. The statistics pages show which accounts are excluded, and **Include excluded** shows the full numbers. API clients pass `include_excluded=true`. PR [#342](https://github.com/thangphan205/tacacs-ng-ui/pull/342), closes [#340](https://github.com/thangphan205/tacacs-ng-ui/issues/340).

* ✨ **Filter the AAA trend charts from their legend.** Click a series, for example **Auth Fail**, to show only it, with the Y-axis rescaled to it. Click it again to show all. Shift-, Ctrl- or Cmd-click adds or removes one series, and **Show all** resets the chart. This works on the Dashboard trend, the Today and Historic Range charts, and each Node Comparison card. PR [#343](https://github.com/thangphan205/tacacs-ng-ui/pull/343).

### Fixes

* 🐛 **Scripts with no sets were left out of the generated config.** A profile or ruleset script with no sets, such as `if (device==X) { deny }`, was skipped without a warning, so traffic fell through to the next rule. It is now emitted. See *Upgrading* below. PR [#341](https://github.com/thangphan205/tacacs-ng-ui/pull/341).
* 🐛 An `else` profile script no longer renders as `else (key==value)`, which `tac_plus-ng` rejects. Ruleset scripts were fixed in 0.6.2. PR [#341](https://github.com/thangphan205/tacacs-ng-ui/pull/341).
* 🐛 `GET /rulesets/{id}` and `GET /rulesetscripts/{id}` return 404 instead of 500 for an unknown id. PR [#341](https://github.com/thangphan205/tacacs-ng-ui/pull/341).
* 🐛 Today's authorization and accounting totals are parsed the same way as the nightly statistics job. Before, the two could disagree. PR [#342](https://github.com/thangphan205/tacacs-ng-ui/pull/342).

### Docs

* 📝 The README leads with AI-assisted configuration over MCP. PR [#338](https://github.com/thangphan205/tacacs-ng-ui/pull/338).
* 📝 The user guide (English and Vietnamese) covers script and rule order ("Order matters: the first match wins") and excluding service accounts from statistics.

### Upgrading from 0.6.2

Two Alembic migrations run on startup (`prestart.sh`), and both only add to the schema. `a7c3e9f1d204` adds `position` to profile scripts, ruleset scripts and rulesets. It numbers them in the order the generator wrote them until now, so the first config you generate after upgrading keeps the current order. `b8d4f2a6c913` adds the `statsexcludeduser` table.

**Check scripts that have no sets before you regenerate.** 0.6.2 left them out of the config. 0.6.3 writes them, so a `deny` script with no sets now blocks, and **a `permit` script with no sets now grants access**. After upgrading, open **TACACS Configs**: any such script shows up as an unapplied change. Review it before you press **Generate** and **Activate**.

Today's authorization and accounting totals on the Dashboard and the AAA Statistics page may change slightly, because they now match the nightly job. Past days do not change.

## v0.6.2

### Features

* ✨ **Hosts can inherit from a parent host.** The **Parent Host** field was stored and shown in the UI but never reached the generated config. It is now emitted as `parent = <host>`, parents are written before their children, and a child with no key of its own inherits its parent's — so a shared key can live on one host (for example a template host with no address) instead of being repeated on every device. **Secret Key** is optional when a parent is set. The API and MCP reject a parent that does not exist, is the host itself, or forms a cycle, and refuse to delete or rename a host that other hosts use as their parent. PR [#336](https://github.com/thangphan205/tacacs-ng-ui/pull/336).

* ✨ **TACACS+ users get an email address and an account expiry date.** Both are optional. The Users list has an **Expires** column showing the days remaining (red once expired, orange within a week). A user whose expiry date has passed is left out of the generated config; the date is the last valid day and is compared against the UTC date. Expiry takes effect on the next **Generate + Activate**, and the TACACS Configs page flags the difference as an unapplied change. Both fields are readable and writable over MCP. PR [#336](https://github.com/thangphan205/tacacs-ng-ui/pull/336).

### Fixes

* 🐛 An `else` ruleset script no longer renders as `else (key==value)`, which `tac_plus-ng` rejects as a syntax error. PR [#336](https://github.com/thangphan205/tacacs-ng-ui/pull/336).

### Docs

* 📝 The user guide documents **Complex rules** — nested `if`, `&&` / `||` and other conditions the Rulesets UI does not model — as a `rule`-scope Configuration Option, optionally authored over MCP. The ruleset condition table and the Configuration Option field table now match what the generator really does. Requests for a nested-condition builder, AND/OR operators and a self-service password portal were declined: the web UI covers the basic case, and the rest goes through Configuration Options and the MCP server.

### Upgrading from 0.6.1

Two Alembic migrations run on startup (`prestart.sh`): `host.secret_key` becomes nullable, and `tacacsuser` gains `email` and `account_expires_at`. Both are additive.

**Check hosts that already have a Parent set.** The field used to be ignored, so existing rows may hold anything. A parent that is not part of the generated config is skipped with a warning in the backend log, and the host keeps its own key. A parent that does exist now takes effect, and `tac_plus-ng` will treat the child as inheriting from it. Review the **Parent Host** column before you regenerate and activate.

### Internal

* ⬆ Bump vite from 8.2.2 to 8.3.5 in /frontend. PR [#319](https://github.com/thangphan205/tacacs-ng-ui/pull/319) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump seroval from 1.6.3 to 1.7.5 in /frontend. PR [#325](https://github.com/thangphan205/tacacs-ng-ui/pull/325) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump authlib from 1.7.2 to 1.9.1 in /backend. PR [#326](https://github.com/thangphan205/tacacs-ng-ui/pull/326) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump filelock from 3.29.0 to 4.2.1 in /backend. PR [#324](https://github.com/thangphan205/tacacs-ng-ui/pull/324) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump certifi from 2024.8.30 to 2026.10.19 in /backend. PR [#320](https://github.com/thangphan205/tacacs-ng-ui/pull/320) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump pyasn1 from 0.6.4 to 0.6.5 in /backend. PR [#327](https://github.com/thangphan205/tacacs-ng-ui/pull/327) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Update fastapi[standard] requirement from <1.0.0,>=0.141.1 to >=0.162.0,<1.0.0 in /backend. PR [#312](https://github.com/thangphan205/tacacs-ng-ui/pull/312) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump Playwright image and @playwright/test to 1.64.1 in /frontend. PR [#316](https://github.com/thangphan205/tacacs-ng-ui/pull/316) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump opentelemetry-api from 1.44.0 to 1.45.1 in /backend. PR [#323](https://github.com/thangphan205/tacacs-ng-ui/pull/323) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump mcp from 2.1.1 to 2.2.0 in /backend. PR [#318](https://github.com/thangphan205/tacacs-ng-ui/pull/318) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump mako from 1.3.12 to 1.4.2 in /backend. PR [#329](https://github.com/thangphan205/tacacs-ng-ui/pull/329) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump joserfc from 1.6.8 to 1.7.6 in /backend. PR [#330](https://github.com/thangphan205/tacacs-ng-ui/pull/330) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump dnspython from 2.6.1 to 2.9.0 in /backend. PR [#328](https://github.com/thangphan205/tacacs-ng-ui/pull/328) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump pydantic from 2.13.4 to 2.14.2 in /backend. PR [#310](https://github.com/thangphan205/tacacs-ng-ui/pull/310) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump actions/upload-artifact from 4 to 6. PR [#306](https://github.com/thangphan205/tacacs-ng-ui/pull/306) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump actions/download-artifact from 4 to 7. PR [#305](https://github.com/thangphan205/tacacs-ng-ui/pull/305) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @biomejs/biome from 2.5.4 to 2.5.15 in /frontend. PR [#309](https://github.com/thangphan205/tacacs-ng-ui/pull/309) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump shiki from 4.4.3 to 4.5.0 in /frontend. PR [#311](https://github.com/thangphan205/tacacs-ng-ui/pull/311) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-query from 5.102.4 to 5.104.1 in /frontend. PR [#314](https://github.com/thangphan205/tacacs-ng-ui/pull/314) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump numpy from 2.5.2 to 2.5.3 in /backend. PR [#315](https://github.com/thangphan205/tacacs-ng-ui/pull/315) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump pydantic-settings from 2.14.2 to 2.15.0 in /backend. PR [#294](https://github.com/thangphan205/tacacs-ng-ui/pull/294) by [@dependabot[bot]](https://github.com/apps/dependabot).

## v0.6.1

### Features

* ✨ **Sign in with Microsoft — personal accounts and Entra ID.** A new `microsoft` authentication provider, alongside Google and Keycloak, with its own button on the login page and a **Microsoft Entra ID** tab under **Admin → Auth Providers**. One provider covers every case through its **Tenant** setting: `common` (work, school and personal accounts — the default), `organizations`, `consumers`, or a single tenant ID or domain. Credentials come from the admin form or from `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_TENANT` and `MICROSOFT_REDIRECT_URI`, field by field, exactly as for Google and Keycloak. Adds a nullable `user.microsoft_id` column (migration `7c4d9e2b1f30`, applied automatically at startup). See [Microsoft Entra ID setup](user-guide.md#microsoft-entra-id-setup).

  **Existing local accounts are linked by email only when that email can be trusted** — a single-tenant setup, or a personal Microsoft account. Entra's `email` claim is mutable and unverified in a multi-tenant app, so linking on it under `common` or `organizations` would let an admin of any tenant take over a local account (the "nOAuth" attack). In that case the sign-in is refused with HTTP 403 and a message saying why; new users are still created normally. To let existing users sign in with Microsoft, restrict the tenant to your own organization. The id_token's signature is not verified — it arrives directly from Microsoft's token endpoint over TLS in exchange for the client secret — but its audience must match the application's client ID.

* ✨ **Redirect URIs fill themselves in.** When neither the admin form nor the environment sets one, the backend derives the OAuth redirect URI for **Google, Keycloak and Microsoft** from `FRONTEND_HOST` (the application URL, itself built from `DOMAIN`): `<FRONTEND_HOST>/api/v1/oauth/<provider>/callback`. The admin form prefills the same value from the current site, with a hint to register that exact URI at the provider, and the Microsoft **Tenant** field prefills with `common`. A value already stored or set in `.env` still wins, so existing deployments behave exactly as before.

* ✨ **The UI shows which build is running.** The sidebar footer and the login page display `branch@commit` next to the version, so a test server can be matched to a commit at a glance. The value is baked in at build time from the `GIT_BRANCH` and `GIT_COMMIT` build args — the Docker build context has no `.git` — and local builds read git directly. Export them before building: `GIT_BRANCH=$(git branch --show-current) GIT_COMMIT=$(git rev-parse --short HEAD) docker compose -f docker-compose.yml build frontend`. Left unset, the label is simply omitted.

* 💄 **Admin forms and sidebar polish.** In each provider form the **Client Secret** now sits directly under the client ID — the two values you copy from the third party — ahead of the settings that belong to this application. The sidebar footer was redesigned: the profile card shows only name and email, and the version and build info moved to their own row with the full branch name visible (a tooltip in the collapsed sidebar).

### Docs

* 📝 The user guide (English and Vietnamese) gains a **Microsoft Entra ID setup** walkthrough and tenant table; the deployment guides list the new `MICROSOFT_*` variables and mark the three `*_REDIRECT_URI` variables as optional; both READMEs mention Microsoft sign-in.
* docs: add a TACACS+ integration guide for Huawei physical campus switches, with an updated Vietnamese example.

### Upgrading from 0.6.0

No breaking changes. Rebuild and bring the stack up as usual — prestart applies the migration:

```bash
git pull origin main
docker compose -f docker-compose.yml build backend frontend
docker compose -f docker-compose.yml up -d
```

Nothing needs to be re-registered at Google or Keycloak. To enable Microsoft, create an Entra app registration with the redirect URI shown in the admin form, then fill in the tenant, client ID and secret under **Admin → Auth Providers**.

### Internal

* ⬆ bump cryptography from 50.0.0 to 50.0.1 in /backend. PR [#293](https://github.com/thangphan205/tacacs-ng-ui/pull/293) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump @tanstack/router-plugin from 1.168.34 to 1.168.35 in /frontend. PR [#291](https://github.com/thangphan205/tacacs-ng-ui/pull/291) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump @tanstack/react-query-devtools from 5.101.4 to 5.102.4 in /frontend. PR [#295](https://github.com/thangphan205/tacacs-ng-ui/pull/295) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump ruff from 0.16.3 to 0.16.4 in /backend. PR [#297](https://github.com/thangphan205/tacacs-ng-ui/pull/297) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump @types/react-dom from 19.2.4 to 19.2.5 in /frontend. PR [#298](https://github.com/thangphan205/tacacs-ng-ui/pull/298) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump pydantic from 2.12.5 to 2.13.4 in /backend. PR [#299](https://github.com/thangphan205/tacacs-ng-ui/pull/299) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump mcp from 2.1.0 to 2.1.1 in /backend. PR [#300](https://github.com/thangphan205/tacacs-ng-ui/pull/300) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump pyjwt from 2.13.0 to 2.15.0 in /backend. PR [#302](https://github.com/thangphan205/tacacs-ng-ui/pull/302) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump virtualenv from 21.3.3 to 21.7.13 in /backend. PR [#304](https://github.com/thangphan205/tacacs-ng-ui/pull/304) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump urllib3 from 2.7.0 to 2.8.0 in /backend. PR [#303](https://github.com/thangphan205/tacacs-ng-ui/pull/303) by [@dependabot[bot]](https://github.com/apps/dependabot).

## v0.6.0

### ⚠️ Breaking Changes

* 💥 **One URL now serves the whole application.** The UI, the REST API, Swagger and the MCP endpoint all live under a single host. `dashboard.${DOMAIN}` and `api.${DOMAIN}` **no longer route** — Traefik publishes `${DOMAIN}` itself, and the frontend's nginx proxies `/api`, `/mcp`, `/docs` and `/redoc` through to the backend.

  | | Before | After |
  |---|---|---|
  | Dashboard | `https://dashboard.example.com` | `https://example.com` |
  | API | `https://api.example.com/api/v1` | `https://example.com/api/v1` |
  | Swagger | `https://api.example.com/docs` | `https://example.com/docs` |
  | MCP | `https://api.example.com/mcp/` | `https://example.com/mcp/` |

  `DOMAIN` changes meaning with it: it was a *base* domain that got prefixed, and is now the application's host. Two variables must be set explicitly — the deployment guide never mentioned them before, so a domain deploy silently ran with `FRONTEND_HOST=http://localhost:5173`, breaking CORS, passkeys, OAuth and email links:

  ```dotenv
  DOMAIN=tacacs.example.com
  FRONTEND_HOST=https://tacacs.example.com
  VITE_API_URL=                      # must be EMPTY — the bundle now calls its own origin
  TOOLS_DOMAIN=example.com           # new: keeps adminer./traefik. under an existing wildcard
  ```

  **`VITE_API_URL` is baked in at build time**, so `docker compose build frontend` is mandatory — a restart alone leaves the old API host compiled into the bundle. See [Upgrading to 0.6.0](deployment.md#upgrading-to-060) for the full checklist.

* 💥 **Existing passkeys break if the host changes.** `WEBAUTHN_RP_ID` is derived from `FRONTEND_HOST`'s hostname, and a credential registered under `dashboard.example.com` cannot be used under `example.com` — every enrolled passkey stops working and has to be re-registered. **To keep them working, set `DOMAIN` to your existing dashboard host** (`DOMAIN=dashboard.example.com`): the URL is then unchanged, and only the API and MCP move onto it. Password and OAuth logins are unaffected either way.

* 💥 **OAuth redirect URIs move.** `GOOGLE_REDIRECT_URI` and `KEYCLOAK_REDIRECT_URI` become `https://${DOMAIN}/api/v1/oauth/{google,keycloak}/callback`, and the same values must be re-registered in the Google Cloud Console and the Keycloak client — a stale redirect URI fails at the provider, not in this application.

* 💥 **MCP clients must be re-pointed** from `https://api.<domain>/mcp/` to `https://<domain>/mcp/`. Existing API keys stay valid; only the URL changes. `MCP_PATH` is now mirrored by hand in `frontend/nginx-backend-proxy.conf`, so changing it means changing both.

* 💥 **HA peer URLs** naming `api.<domain>` must be updated — either to the peer's single URL, or to `http://<ip>:8000`, which reaches the backend directly and skips the proxy hop. This applies to `PEER_BACKEND_URL`/`PEER_NODES` and to any `HaPeerNode` rows already in the database.

* 🔒 **uvicorn now runs with `--forwarded-allow-ips=*`.** Without it uvicorn ignores `X-Forwarded-Proto` from a non-loopback peer, so the backend would treat an https request as http and answer `POST /mcp` with an absolute `http://` redirect that Traefik turns into a 301 — and most HTTP clients drop the request body on a 301. The flag means `X-Forwarded-*` is trusted from anything that can reach port 8000; the production compose file does not publish that port, but if you publish it yourself, restrict it to the proxy or pin the flag to your compose network's CIDR.

### Security Fixes

* 🔒 **Login password hashing migrated from passlib + bcrypt to `pwdlib[argon2,bcrypt]`**, matching the upstream `full-stack-fastapi-template`. New passwords are hashed with **argon2id**; existing `$2b$` bcrypt hashes stay verifiable and are transparently rewritten to argon2 on the owner's next successful login. The rewrite is skipped on `NODE_ROLE=standby` (read-only replica) and is best-effort — a failed write leaves the old hash in place and never turns a valid login into an error. **No database migration is required**: `user.hashed_password` is an unbounded `VARCHAR`, and argon2 hashes (~97 chars) fit where bcrypt's 60 did.

  The `bcrypt==4.3.0` pin is lifted, so the deferred bcrypt 5.0 Dependabot PR can now be closed as already applied. passlib is retained **solely** for `sha512_crypt` in `crud/tacacs_users.py`, whose `$6$rounds=...$` output format is dictated by tac_plus-ng; its `[bcrypt]` extra is dropped, and `CryptContext(schemes=["sha512_crypt"])` never imports passlib's bcrypt backend, so bcrypt 5.x is safe alongside it. A regression test asserts that backend stays unloaded.

* 🔒 **Fixed an unauthenticated 500 on `/login/access-token`.** bcrypt 5.0 raises `ValueError` for secrets longer than 72 bytes instead of truncating them, and the OAuth2 password form field is length-unbounded — so once the pin was lifted, an over-long password submitted against any account still holding a bcrypt hash would have crashed the endpoint. `verify_password` now treats both that error and an unrecognised hash format as a failed login.

* 🔒 **The application URL is now rate limited at the traefik edge.** Nothing in the stack throttled requests: traefik defined only `https-redirect` and `admin-auth`, nginx set no `limit_req`, and the backend had no limiter. Since the single-URL refactor every request — SPA assets, `/api/v1`, `/docs` and `/mcp` — arrives through the one frontend router, so a single middleware there covers the whole surface. Defaults are 100 requests/second per source IP with a burst of 200, tunable via `RATE_LIMIT_AVERAGE`, `RATE_LIMIT_PERIOD` and `RATE_LIMIT_BURST` in `.env`. `sourceCriterion` is deliberately left at the request's remote address: traefik terminates the client connection itself, so that already is the real client IP — setting `ipstrategy.depth` would make it read `X-Forwarded-For`, which a client can forge to get a fresh bucket per request. Only set `depth` if a CDN or load balancer is ever put in front of traefik, and then to the exact number of hops.

* 🔒 **Adminer is now behind the traefik dashboard's basic auth.** Its router carried no middlewares, so a database login form was reachable from the public internet on `adminer.<TOOLS_DOMAIN>` — brute-forceable, and exposed to whatever the floating `adminer` tag happens to ship. The traefik dashboard beside it was already gated; adminer was the asymmetry. It reuses the existing `admin-auth` middleware rather than declaring a second one, since both stacks share a single docker provider and the name resolves across compose projects.

### Features

* ✨ **MCP server — LLM access to TACACS+ configuration.** A [Model Context Protocol](https://modelcontextprotocol.io) endpoint at `/mcp/` lets a client such as Claude Desktop, Claude Code, Google Antigravity, Gemini CLI, Cursor or Windsurf inspect TACACS+ entities, render config previews and diffs, and syntax-check config text with the real `tac_plus-ng -P` parser. **On by default** (`MCP_ENABLED=true`; set to `false` to disable). Fifteen tools plus a tac_plus-ng syntax reference resource, an entity schema resource, and an authoring prompt. Secrets (`Host.secret_key`, `TacacsUser.password`, MAVIS credentials) are masked in every response unless explicitly requested by a superuser key holding `mcp:secrets`, which is audit-logged. See [docs/en/mcp-server.md](mcp-server.md).

* ✨ **MCP clients can edit entities — but never deploy them.** A key issued at the **Read-write** access level can create, update and delete TACACS+ users, groups, hosts, profiles, rulesets, services, MAVIS entries and configuration options, via `create_entity`, `update_entity` and `delete_entity`. Writes additionally require the key to belong to a superuser and are refused on a standby node; each one is recorded in the audit log with user agent `mcp/api-key:<key name>`, so an MCP-made change is distinguishable from one made in the UI.

  **Deployment stays a human action.** No tool saves a config file, activates one, or reloads tac_plus-ng, and none will be added: `backend/tests/mcp/test_no_config_writes.py` walks the AST of every module in the package and fails the build if one gains a reference to the config-writing functions, a write-mode `open()`, or a subprocess import. An entity edited over MCP sits in the database until someone opens **TACACS Configs** and presses *Generate*, then *Activate* — every write response says exactly that in a `next_step` field, and the TACACS Configs page now diffs the generated config against the live one, so pending changes surface as a banner instead of going unnoticed. PR [#275](https://github.com/thangphan205/tacacs-ng-ui/pull/275).

* ✨ **API keys** — machine credentials for the MCP server, managed under **User Settings → API Keys** (superuser only). Expiring, revocable, and audit-logged. The plaintext key is shown exactly once at creation; only a 20-character prefix is displayed afterwards. Stored as an HMAC-SHA256 digest keyed on `SECRET_KEY` — deliberately not a password hash, since a random salt would make indexed lookup impossible and the blocking cost would land on every tool call.

  Each key carries one of two access levels — **Read-only** (`mcp:read`) or **Read-write** (`mcp:write`, which subsumes read) — plus an independent opt-in for unredacted secret output (`mcp:secrets`). Anything outside that set is rejected at key creation, so a typo cannot silently mint a key that grants nothing.

* ✨ **Multi-client MCP setup guide.** An in-app **MCP Setup Guide** dialog, and a copy-ready connection snippet shown alongside a newly created key, covering Claude Code, Claude Desktop, Google Antigravity, Gemini CLI/Code Assist, Cursor and Windsurf — including the `mcp-remote` npm bridge for clients without native remote support. Both spell out what a key can and cannot do.

* ✨ **API keys can be restricted to an allowed source-IP list.** An optional comma-separated allowlist of IPv4/IPv6 addresses or CIDR networks, enforced against the caller's resolved client IP (`X-Forwarded-For` / `X-Real-IP` / socket address) on every MCP request — a request from outside the allowlist gets the same generic 401 as an invalid or expired key, so an unauthenticated caller can't learn the key exists. It's the one field editable after creation: unlike scope, name, or expiry, the allowlist can be changed from the same API Keys table row without reissuing the key.

* ✨ **`setup.sh` — a one-command production bootstrap.** Deploying by hand meant editing a dozen `.env` values, generating four secrets, hashing the traefik password with every `$` doubled, and remembering `-p traefik-public` on one compose invocation but not the other — each of which fails silently when missed. `setup.sh` writes `.env` from `.env.example` with generated secrets, checks each hostname against the server's public IP before certificates are attempted, starts traefik under the right project name, builds, migrates, and waits for the backend health check. `--config-only`, `--reconfigure` and `--yes` cover the non-interactive cases; an existing `.env` is never overwritten without asking.

* ✨ **Sign-up is hidden in the UI when open registration is off.** The login page offered a *Sign up* link and `/signup` rendered its form regardless of `USERS_OPEN_REGISTRATION`, so a user could fill the whole form and only then be told by a 400 that the server does not accept registrations. The public auth-providers status endpoint — which already tells the pre-auth login page what to show — gained an `open_registration` key, and `/signup` redirects to `/login` when it comes back false. Both sides fail open: the link renders and the form stays if the status call does not answer. This is presentation only; `POST /users/signup` remains the thing that enforces the setting. The generated client is unchanged, since the response maps to `additionalProperties`.

### Fixes

* 🐛 **A pre-hashed password is no longer hashed a second time.** Creating or updating a TACACS+ user with `password_type = "crypt"` and an already-hashed `$6$…` value stored `sha512_crypt(sha512_crypt(pw))`. The account then accepted the *digest string* as its password and rejected the password the operator had chosen — silently, since nothing errored until someone tried to log in. An already-complete sha512-crypt value is now stored verbatim. This was never MCP-specific: pasting a digest into the UI password field did the same thing.

  The detection is deliberately stricter than passlib's `CryptContext.identify()`, which accepts a bare `$6$notahash` — a *malformed* digest is far likelier to be someone's unusual plaintext than a real hash, so it must still be hashed. It also subsumes the equality check the update path used to carry, which skipped re-hashing only when the new value exactly matched the stored hash, and so missed a freshly salted digest of the same password.

  Surfaced by driving the new MCP write tools from an LLM client: the `tacacs://syntax/reference` resource shows `password login = crypt "$6$rounds=656000$..."`, and nothing said the `password` field takes plaintext, so the client pre-hashed with `openssl passwd -6` — the reasonable reading of what it had been told. The syntax reference, the entity schema resource, and both write-tool docstrings now state that `password` is the plaintext password and the server hashes it. PR [#277](https://github.com/thangphan205/tacacs-ng-ui/pull/277).

* 🐛 **Local users now authenticate over PAP.** Generated `user { }` blocks only ever contained `password login = <type> "<value>"`, so a locally defined user had no PAP credential and tac_plus-ng fell through to `pap backend = mavis`. Anyone not also present in LDAP failed with `pap login failed (backend error) [No answer from LDAP backend.]` — which is every local-only account, including on deployments that never intended to use LDAP. The generator now emits `password pap = login` for every user whose password type is not `mavis`. Because `= login` is an alias for "reuse the login password" rather than a type, the one directive covers both `clear` and `crypt` users: PAP carries the password in cleartext, so a crypt hash verifies fine, and the secret is not duplicated a second time in the config file. `mavis` users are deliberately unchanged — they must keep falling through to the backend. Verified against the real `tac_plus-ng` parser. Reported by [@simoneng69](https://github.com/simoneng69) in issue [#260](https://github.com/thangphan205/tacacs-ng-ui/issues/260); PR [#264](https://github.com/thangphan205/tacacs-ng-ui/pull/264).

  > **Related, not fixed in this release.** The `login backend` / `user backend` / `pap backend` directives are still hardcoded to `mavis`, so the matching `login_backend`, `user_backend`, and `pap_backend` fields in TACACS NG Settings accept and store a value that is never emitted. `local` is not a valid tac_plus-ng backend keyword either — the grammar accepts `mavis` (optionally `prefetch`), and "local" means omitting the directive. Separately, the `mavis module = external { … }` block is emitted even when no MAVIS rows are configured, and first startup always seeds default MAVIS settings, so every deployment ships pointing all authentication at LDAP.

* 🐛 **`GET /tacacs_configs/active` returned a 500 when nothing had ever been activated.** A fresh install has no active config row, and the route fed that `None` straight into `TacacsConfigPublic.model_validate()`. It now answers 404, which is what "no configuration is active" should have been all along — and what the new pending-changes banner on the TACACS Configs page relies on to tell a fresh install apart from a drifted one.

* 🐛 **`generate_tacacs_ng_config()` no longer writes a stray file into the working directory.** Every call — including the read-only `GET /tacacs_configs/preview` — wrote `<cwd>/tacacs-ng.conf`, so four uvicorn workers raced on the same path, and the `OSError` fallback created a `NamedTemporaryFile(delete=False)` that was never cleaned up. The generator is now side-effect free and the stale committed artifact is removed.

* 🐛 **OAuth provider credentials are now read from the database.** *Admin → Authentication Providers* wrote client id, redirect URI and an encrypted secret to `authproviderconfig`, but the OAuth routes read only `settings.GOOGLE_*` / `settings.KEYCLOAK_*`. `GET /auth-providers/status` did consult the table, so configuring a provider entirely through the UI lit up the login button and then answered `503 Google OAuth is not configured` on every click — the one path a UI-only operator can take was the one that could not work. Credentials now resolve per field, table first and environment second, so a half-filled form falls back rather than blanking out a working env config. A row that exists but is switched off refuses instead of quietly reverting to stale environment values, and a stored secret that cannot be decrypted — the result of rotating `SECRET_KEY`, since Fernet is keyed on it — says so rather than failing later inside the token exchange.

* 🐛 **`config_sync_watcher` no longer lands in FATAL on primary nodes.** The watcher exits 0 within ~150 ms when `NODE_ROLE=primary` — its designed behaviour, and `exitcodes=0` already declared it expected. But supervisord classes an exit as expected only once the process has stayed up for `startsecs`, which defaults to 1 second, so every primary boot counted four failed starts and ended with `gave up: config_sync_watcher entered FATAL state, too many start retries`. Nothing was broken by it, but `supervisorctl status` reported a healthy node as FATAL. `startsecs=0` now matches what `env_setup`, the other short-lived program in that file, already does.

### Upgrades

* ⬆️ **bcrypt 4.3.0 → 5.0.0**, unblocked by the password-hashing migration above.

### Docs

* docs: restore release notes wiped by the newly-fixed latest-changes bot. PR [#263](https://github.com/thangphan205/tacacs-ng-ui/pull/263) by [@thangphan205](https://github.com/thangphan205).
* docs: restore release notes wiped by latest-changes, restore its anchor. PR [#278](https://github.com/thangphan205/tacacs-ng-ui/pull/278) by [@thangphan205](https://github.com/thangphan205).
* 📝 **The production deployment guide was rewritten around the single-URL layout.** Traefik now reads the project's `.env` instead of six hand-exported shell variables, so a restart no longer means reconstructing them — and the guide records that Compose interpolates `$` inside `.env`, so an `htpasswd` hash must have every `$` doubled or traefik silently receives a truncated hash that rejects every password without logging a reason. The traefik stack is pinned to `-p traefik-public`, because run from the repo root it would otherwise inherit the application's project name, at which point `--remove-orphans` on either stack deletes the other; troubleshooting steps cover re-projecting containers that were already started the wrong way. Five further defects are fixed: the manual `pull`/`exec alembic` upgrade sequence (which applies nothing, since it runs inside the old image) is replaced by the build-and-up sequence that prestart already handles, the step 5 verify block no longer curls a port only the dev override publishes or queries a nonexistent `alembic_version_view`, port `49/tcp` is listed as a prerequisite, and password hashing is documented with `openssl` rather than a Python one-liner.
* 📝 **Open registration is documented rather than prescribed.** `USERS_OPEN_REGISTRATION=True` stays the `.env.example` default for dev and lab use; a new *Disabling Open Registration* section describes turning it off, including that `up -d backend` is required rather than a restart, since the value arrives through the `environment:` block.
* 📝 **Demo links point at the live host.** Folding every URL onto one host retired `dashboard.tacacs.9ping.cloud`, which both READMEs still used for the demo dashboard, the TACACS+ server IP lookup and the ping command.

### Internal

* 🧪 **A guard test now enforces that MCP can never deploy a config.** `tests/mcp/test_no_config_writes.py` parses every module under `app/mcp_server/` and asserts none references `create_tacacs_config` / `update_tacacs_config` / `delete_tacacs_config`, opens a file for writing, or imports a way to shell out. It walks the AST rather than grepping, because those modules name the forbidden functions in their own docstrings precisely to say they are off limits.

* 🔇 The `AttributeError: module 'bcrypt' has no attribute '__about__'` warning that appeared in every test run is gone — passlib no longer touches bcrypt at all.
* fix: latest-changes workflow fails on every run — missing token secret. PR [#262](https://github.com/thangphan205/tacacs-ng-ui/pull/262) by [@thangphan205](https://github.com/thangphan205).
* ⬆ Migrate MCP server to mcp 2.0. PR [#290](https://github.com/thangphan205/tacacs-ng-ui/pull/290) by [@thangphan205](https://github.com/thangphan205).
* ⬆ bump shiki from 4.3.1 to 4.4.3 in /frontend. PR [#287](https://github.com/thangphan205/tacacs-ng-ui/pull/287) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ update fastapi[standard] requirement from <1.0.0,>=0.114.2 to >=0.141.1,<1.0.0 in /backend. PR [#286](https://github.com/thangphan205/tacacs-ng-ui/pull/286) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump react-dom and @types/react-dom in /frontend. PR [#288](https://github.com/thangphan205/tacacs-ng-ui/pull/288) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump react-error-boundary from 6.1.2 to 6.1.3 in /frontend. PR [#285](https://github.com/thangphan205/tacacs-ng-ui/pull/285) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump @tanstack/router-devtools from 1.167.0 to 1.167.1 in /frontend. PR [#280](https://github.com/thangphan205/tacacs-ng-ui/pull/280) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump pygments from 2.18.0 to 2.20.0 in /backend. PR [#282](https://github.com/thangphan205/tacacs-ng-ui/pull/282) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump coverage from 7.14.3 to 7.15.4 in /backend. PR [#281](https://github.com/thangphan205/tacacs-ng-ui/pull/281) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump emails from 1.1.1 to 1.1.2 in /backend. PR [#279](https://github.com/thangphan205/tacacs-ng-ui/pull/279) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump webauthn from 2.5.1 to 3.0.0 in /backend. PR [#268](https://github.com/thangphan205/tacacs-ng-ui/pull/268) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ update psycopg[binary] requirement from <4.0.0,>=3.1.13 to >=3.3.4,<4.0.0 in /backend. PR [#267](https://github.com/thangphan205/tacacs-ng-ui/pull/267) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump @playwright/test from 1.61.1 to 1.62.1 in /frontend. PR [#250](https://github.com/thangphan205/tacacs-ng-ui/pull/250) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump vite from 8.1.0 to 8.2.2 in /frontend. PR [#266](https://github.com/thangphan205/tacacs-ng-ui/pull/266) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump @tanstack/router-plugin from 1.139.1 to 1.168.34 in /frontend. PR [#269](https://github.com/thangphan205/tacacs-ng-ui/pull/269) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump recharts from 3.9.2 to 3.10.1 in /frontend. PR [#270](https://github.com/thangphan205/tacacs-ng-ui/pull/270) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ update sentry-sdk[fastapi] requirement from <3.0.0,>=1.40.6 to >=2.68.0,<3.0.0 in /backend. PR [#271](https://github.com/thangphan205/tacacs-ng-ui/pull/271) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump mypy from 1.11.2 to 2.3.1 in /backend. PR [#273](https://github.com/thangphan205/tacacs-ng-ui/pull/273) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ bump axios from 1.18.0 to 1.19.0 in /frontend. PR [#272](https://github.com/thangphan205/tacacs-ng-ui/pull/272) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ update pwdlib[argon2,bcrypt] requirement from <0.4.0,>=0.3.0 to >=0.3.1,<0.4.0 in /backend. PR [#274](https://github.com/thangphan205/tacacs-ng-ui/pull/274) by [@dependabot[bot]](https://github.com/apps/dependabot).

## v0.5.3

### Features

* ✨ **Per-source-IP alert thresholds with structured webhook payloads** — the `client_ip` condition field previously only worked with the `new_value` operator. Selecting it with `gt`/`lt`/`eq` was already offered in the alert rule form, but no backend handler existed for that combination, so the rule silently never fired. Auth failures are now grouped by source IP within the rule's time window and the rule triggers when a single IP crosses the threshold. Webhook channels additionally receive the alert data as a structured `data` object (`ip`, `fail_count`, `triggered_ips`) alongside the existing `subject` and `body`, so downstream automation such as a firewall block script can read `data.ip` without parsing free text. Other channel types (Telegram, Slack, Discord, Teams, Google Chat, Email) are unchanged. PR by [@diorgesl](https://github.com/diorgesl).

> **Known limitations in this release.** The per-IP branch runs only in the authentication check, so a `client_ip` rule with Log Type `authz` never reaches it, and with Log Type `all` a non-triggering IP check falls through to the authorization and config checks — which ignore `condition_field` — and can fire with a payload that carries no `ip`. Only `gt` behaves as documented: because the per-IP tally contains just the IPs that already failed, `lt` matches on a single failed login and reports the highest-count IP as the offender. A rule saved with an empty threshold evaluates it as `0`, so pairing that with `gt` alerts on every auth failure. `triggered_ips` is uncapped, so a wide scan writes a large payload snapshot per notification channel. Use `client_ip` with Log Type `auth`, operator `gt`, and an explicit threshold until these are addressed.

### Dependencies

* ⬆️ **h11 0.14.0 → 0.16.0** — security fix for [CVE-2025-43859](https://github.com/advisories/GHSA-vqfr-h8mv-ghfj) (critical, CVSS 9.1): leniency in parsing line terminators in chunked-coding message bodies permits malformed requests and enables request smuggling when paired with a proxy that parses differently. Transitive via `httpcore` ← `httpx`. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **alembic 1.18.4 → 1.19.1**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **numpy 2.5.0 → 2.5.2**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **ruff 0.15.21 → 0.16.3**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **pre-commit 4.6.1 → 4.6.2**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@tanstack/react-query 5.101.2 → 5.101.4** and **@tanstack/react-query-devtools 5.101.2 → 5.101.4**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@types/node 26.1.1 → 26.2.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@emnapi/runtime 1.11.2 → 1.11.3**. PR by [@thangphan205](https://github.com/thangphan205).

> **Deferred bumps.** Two Dependabot PRs are intentionally left open. **bcrypt 4.3.0 → 5.0.0** breaks authentication outright — bcrypt 5.0 makes `hashpw()` raise `ValueError` for secrets longer than 72 bytes instead of silently truncating them, and passlib 1.7.4's bcrypt backend probes for a historical OpenBSD wrap-around bug at load time by hashing a 255-byte secret (`detect_wrap_bug`, `passlib/handlers/bcrypt.py:377`). That probe calls `verify` directly rather than passlib's own `safe_verify` wrapper, so the `ValueError` escapes, the backend fails to initialise, and every hash and verify raises. (The `AttributeError: module 'bcrypt' has no attribute '__about__'` seen in the test logs is unrelated and harmless — `__about__` went away in bcrypt 4.1, passlib catches the error, and the value only feeds a debug log.) `backend/pyproject.toml` pins `bcrypt==4.3.0` for this reason; passlib has been unmaintained since 2020 and 1.7.4 is its final release, so lifting the pin requires migrating off passlib rather than bumping. **@playwright/test 1.61.1 → 1.62.1** fails with `browserType.launch: Executable doesn't exist` because `frontend/Dockerfile.playwright` pins the browser image to `mcr.microsoft.com/playwright:v1.61.1-noble`; the npm package and the Docker image have to move together.

## v0.5.2

### Fixes

* 🐛 **Stale generated API client** — regenerated `frontend/src/client/` to include the HA config and peer-management routes (`HaConfig` CRUD, `HaPeerNode` CRUD) added in v0.5.0. The missing types were failing the `generate-client` CI check on every Dependabot PR. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **`latest-changes` workflow pointed at a missing file** — `latest_changes_file` still referenced `./release-notes.md`, which moved to `docs/en/release-notes.md` in the June docs reorganisation, and the configured header did not exist in the file. Every merge produced a failed run, so release notes were never appended automatically. Points at the real path and header now; the empty `## Unreleased` section above is kept permanently as its insertion point. Note that the workflow additionally needs the `LATEST_CHANGES` repository secret, which is not set. PR by [@thangphan205](https://github.com/thangphan205).

### Documentation

* 📖 **README (EN + VI)** — added High Availability to the key features list and a roadmap entry covering the v0.5.0 multi-node HA work and the v0.5.1 hardening. The Vietnamese roadmap also gains the v0.4.0 UX entry it was missing. PR by [@thangphan205](https://github.com/thangphan205).

### Internal

* 🔧 **Removed `backend/requirements.txt`** — the file was not consumed by anything: the backend image installs with `uv sync --frozen` from `pyproject.toml` and `uv.lock`, and no CI job, script, or doc referenced it. Dependabot had been maintaining it since November 2025, so bumps merged into it never reached the running image and two of its entries (lxml, chardet) were not installed at all. `pyproject.toml` and `uv.lock` are now the single source of truth. PR by [@thangphan205](https://github.com/thangphan205).

### Tests

* ✅ **Reset-password toast race** — the "Expired or invalid reset link" test asserted on the "Invalid token" toast immediately after clicking Reset Password, but the toast only mounts once the POST settles, so a slow response in CI missed the 5s assertion window. The test then passed on retry, which CI rejects because Playwright runs with `--fail-on-flaky-tests`. Both this test and the success-flow test now await the `/api/v1/reset-password/` response before asserting. PR by [@thangphan205](https://github.com/thangphan205).
* ✅ **Flaky Playwright fixes** — user-settings tests now wait for tab visibility before asserting `aria-selected`, and use `expect(locator).toHaveClass()` instead of a synchronous `page.evaluate(classList.contains)` so assertions retry; appearance tests always set Light Mode explicitly instead of branching on initial state. PR by [@thangphan205](https://github.com/thangphan205).
* ✅ **Correct input assertions** — login, sign-up, and reset-password tests use `toHaveValue("")` instead of `toHaveText("")` on inputs; the old assertion passed regardless of the actual input value. PR by [@thangphan205](https://github.com/thangphan205).
* ✅ **MailCatcher polling timeout raised to 15s** — reduces flakes waiting on email delivery in CI. The "Weak new password validation" test was removed after timing out consistently even at the higher timeout; the same client-side validation is covered by the passing reset-password flow test. PR by [@thangphan205](https://github.com/thangphan205).

### Dependencies

* ⬆️ **cryptography 48.0.1 → 50.0.0** (major) — security patch. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **pytest 7.4.4 → 9.1.1** (major). PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **pre-commit 3.8.0 → 4.6.1** (major). PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **coverage 7.6.1 → 7.14.3** (major). PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **sqlmodel 0.0.24 → 0.0.39**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **scikit-learn 1.8.0 → 1.9.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **joserfc 1.6.5 → 1.6.8**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **ruff 0.6.7 → 0.15.21**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **shiki 3.19.0 → 4.3.1** (major). PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **axios 1.16.0 → 1.18.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@chakra-ui/react 3.36.0 → 3.36.1**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@chakra-ui/charts 3.34.0 → 3.36.1**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **recharts 3.8.1 → 3.9.2**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@tanstack/react-router 1.170.4 → 1.170.16**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@tanstack/react-query-devtools** — version bump. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **react-hook-form 7.80.0 → 7.81.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **react-icons 5.6.0 → 5.7.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **postcss 8.5.15 → 8.5.26**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **js-yaml 4.2.0 → 4.3.1**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@biomejs/biome 2.5.0 → 2.5.4**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@types/node 26.0.0 → 26.1.1**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@emnapi/runtime 1.11.1 → 1.11.2**, **@emnapi/core 1.11.1 → 1.11.3**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **playwright v1.59.1-noble → v1.61.1-noble** (Docker test image). PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **actions/setup-node 6 → 7** (major, CI). PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **actions/setup-python 6 → 7** (major, CI). PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **actions/labeler 6 → 7** (major, CI). PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **tiangolo/latest-changes 0.6.0 → 0.7.2** (CI). PR by [@thangphan205](https://github.com/thangphan205).

> **Note — `backend/requirements.txt` bumps are not shipped.** Six merged Dependabot PRs in this window touched only `backend/requirements.txt`: sentry-sdk 2.62.0 → 2.64.0, sqlalchemy 2.0.45 → 2.0.51, websockets 15.0.1 → 16.1.1, lxml 6.1.0 → 6.1.1, chardet 5.2.0 → 7.4.3, and urllib3 2.5.0 → 2.7.0. That file is not consumed by anything — the backend image installs with `uv sync --frozen` from `pyproject.toml` and `uv.lock` (`backend/Dockerfile`). The versions actually installed are sentry-sdk 2.57.0, sqlalchemy 2.0.35, websockets 13.1, urllib3 2.7.0; lxml and chardet are not installed at all. Deliberately excluded from the list above so it reflects what ships.

## v0.5.1

### Features

* ✨ **Add first HA peer without env vars** — when HA is unconfigured (no peers in the DB and no `PEER_BACKEND_URL`), the empty state now renders the peers table so a superuser can add the first peer straight from the dashboard. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Filesystem-persisted last sync timestamp** — the last sync time is written to the filesystem so standby nodes with a read-only replica database can still report it. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Flexible `VITE_API_URL`** — relaxed frontend API URL configuration for IP-based and reverse-proxied deployments. PR by [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 **Dashboard blanked by unexpected log summary shape** — `data?.authentication.success` only guarded against a null `data`; if `data.authentication` was undefined (seen during primary-node peer aggregation) the whole dashboard crashed with `Cannot read properties of undefined (reading 'success')`. All six nested accesses across the authentication, authorization, and accounting cards in `TodayLogSummary` are now optional-chained. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **Config activation left stale `active` flag in DB** — `model_dump(exclude_unset=True)` dropped the `active` flag when it was omitted from the payload, so activating via the default path never wrote it. The flag is now written explicitly from `should_activate` when `active` is `None`, and the activation dialog sends `active=true`. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **HaConfig seed race across uvicorn workers** — four workers start concurrently, all read `None` for `HaConfig` id=1 and all attempt the INSERT, so three hit a `UniqueViolation`. The seed now catches `IntegrityError` and rolls back; the row written by the winning worker is enough. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **DB write on standby in `_get_or_create_ha_state`** — the standby database is read-only, so `session.add` + commit failed when no `HaState` row existed. It now returns an unsaved instance, letting `ha-info` read `last_received_at` without writing. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **Standby failover peer seeding and dashboard display** — `HaPeerNode` seeding is now an upsert, so after promotion the `PEER_BACKEND_URL` of the promoted node adds the old primary even when the replicated DB already holds peer rows. On a standby, `ha-info` returns `peers=[]` instead of the primary's list (which pointed at the standby itself and showed a self-ping as Online) and exposes `PEER_BACKEND_URL` so the UI can display the primary node. The HA dashboard on a standby shows a "Last Sync Received" card and a "Primary Node" URL box in place of "Peers Online" and the peer table, and `haConfigured` is true for `node_role=standby` so the dashboard is never empty. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **HA setup script hardening** — `setup-ha.sh` passes `--build` on the primary so first run never uses a stale image, binds the replication password as a psql variable (`:'repl_pass'`) instead of interpolating it into `CREATE ROLE`, validates `PEER_IP` as IPv4 before writing `pg_hba.conf`, and reloads config via `pg_reload_conf()` instead of `docker compose kill -s HUP` (SIGHUP to PID 1 may never reach postgres). `setup-standby.sh` detects the Compose project name from `compose config` instead of assuming `STACK_NAME`, escapes the replication password before it lands in `primary_conninfo`, and replaces `sleep 10` with a 30-iteration retry loop that warns instead of silently reporting NULL lag. PR by [@thangphan205](https://github.com/thangphan205).

### Documentation

* 📖 **Upgrade guide (EN + VI)** — replaced the four-command "Updating" section in the deployment guide with a full procedure: backup, release-notes check, build, restart (prestart runs migrations automatically — the old manual `alembic` step was wrong), verification via logs and `alembic`, and rollback. The HA upgrade section gains a pre-upgrade checklist, corrected build commands (separate `build` and `up` rather than `up --build`), a replication lag check before restarting Zone B, and its own verify and rollback steps. PR by [@thangphan205](https://github.com/thangphan205).
* 📖 **Unified `setup-ha.sh`** — the high-availability deployment docs now use a single setup script in place of the manual step-by-step scripts, and add an HA troubleshooting section. `PEER_BACKEND_URL` is documented as required on both primary and standby, with the failover procedure updated in EN and VI. PR by [@thangphan205](https://github.com/thangphan205).

### Tests

* ✅ **Standby HA sync coverage** — added tests for the standby fixes: `ha-info` on a standby with no `HaState` row returns 200 with `peers=[]` and `last_sync_at=None` and performs no DB write; `last_sync_at` populates from `HaState.last_received_at`; `peer_backend_url` comes from the env var; `_get_or_create_ha_state` returns an unsaved instance without committing; and `_seed_ha_config` upserts the env URL when peers already exist without duplicating an existing one. PR by [@thangphan205](https://github.com/thangphan205).

### Refactors

* 🔧 **Verbose standby setup output** — removed the quiet flags from `docker compose pull` and `docker compose build` in `setup-standby.sh` so image pull and build progress is visible. PR by [@thangphan205](https://github.com/thangphan205).

## v0.5.0

### Features

* ✨ **Multi-Node HA (Model C)** — support for one primary + N standby nodes. Config sync fans out to all enabled peers simultaneously. Add, remove, enable, or disable peer nodes via the High Availability UI without restarting any service.
* ✨ **DB-Driven HA Configuration** — all HA settings except `NODE_ROLE` and `INTERNAL_SYNC_TOKEN` are now stored in the database and editable live via the HA UI: node name, sync mode, scheduler toggle, stats collection interval.
* ✨ **Per-Peer Sync State Tracking** — `HaNodeState` table records last push timestamp and availability per peer. Push results shown per-peer in the UI and API response.
* ✨ **Promote-to-Primary DB Integration** — promoting a standby via the UI now writes `scheduler_enabled=true` directly to the database immediately after `pg_promote()`. No longer requires `SCHEDULER_ENABLED=true` in `.env` after promotion.
* ✨ **Simplified Remote Deployment** — deploying to an IP-based server now requires changing only `.env` (4 values: `DOMAIN`, `FRONTEND_HOST`, `VITE_API_URL`, `SECRET_KEY`). No edits to docker-compose files needed.

### Documentation

* 📖 **High Availability guide (EN + VI)** — added Model C section covering multi-node setup, peer management API, updated failover procedure, and updated env var reference table distinguishing env-only vs DB-seeded settings.
* 📖 **`.env.example`** — full inline documentation for every environment variable with examples, generation commands, and a quick-start block for IP-based deployments.
* 📖 **README (EN + VI)** — updated remote deployment section (single `.env` change), added Model C to HA comparison table.

### Migrations

* 🗄️ **`haconfig` table** — singleton (id=1) storing DB-driven HA settings: `node_name`, `sync_mode`, `scheduler_enabled`, `stats_interval_minutes`. Seeded from env vars on first primary startup.
* 🗄️ **`hapeernode` table** — one row per standby peer (`name`, `url`, `enabled`). Seeded from `PEER_NODES` / `PEER_BACKEND_URL` env vars on first primary startup.
* 🗄️ **`hanodestate` table** — per-peer sync tracking (`last_push_at`, `last_available`). Cascades on peer deletion.

## v0.4.1

### Dependencies

* ⬆️ **pyjwt 2.10.1 → 2.13.0** — security patch. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **cryptography 48.0.0 → 48.0.1** — security patch. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **starlette 1.0.1 → 1.3.1**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **requests 2.32.5 → 2.34.2** — security patch. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **sentry-sdk 2.59.0 → 2.62.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **numpy 2.4.4 → 2.4.6**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **pydantic-core 2.46.4 → 2.47.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **js-yaml 4.1.1 → 4.2.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@biomejs/biome 2.4.15 → 2.5.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **esbuild** — patch bump. PR by [@thangphan205](https://github.com/thangphan205).

### Documentation

* 📖 **Juniper configuration guide** — added step-by-step TACACS+ configuration example for Juniper devices. PR by [@thangphan205](https://github.com/thangphan205).
* 📖 **Vietnamese configuration guides** — added Vietnamese translations for all vendor config guides. PR by [@thangphan205](https://github.com/thangphan205).

## v0.4.0

### Features

* ✨ **Pre-defined Multi-Vendor Templates & Idempotent Seeding** — seeded dedicated groups, crypt-hashed user accounts, authorization profiles, and ruleset mappings for Cisco, Juniper, Huawei, Palo Alto, Fortinet, Checkpoint, Arista, HP, Aruba, Dell, and NAS/Clearpass, allowing administrators to instantly deploy templates for all popular network vendors. Seeding is now fully idempotent and updates properties in place. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Secure Crypt Password Storage & Automated Migration** — transitioned default template credentials to secure crypt-hashed (SHA-512) passwords. Pre-existing user accounts using cleartext passwords are automatically migrated and crypt-hashed on system startup. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Full TACACS+ Service Compiler Blocks** — added generator support to automatically compile and format custom `service` blocks (e.g. `service = shell {}`) and global service configuration options in `tac_plus-ng.cfg`. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Read and Copy Compiler Error Panel UX** — replaced uppercase, non-wrapping badges with a standard wrapping Alert dialog featuring text selection and an inline "Copy" button to easily copy parser error messages. PR by [@thangphan205](https://github.com/thangphan205).

## v0.3.10

### Features

* ✨ **Unified visual configuration hierarchy for Profiles & Rulesets** — consolidated script blocks and key-value/variable assignments directly within expandable row details under Profiles and Rulesets tables, removing the need for separate flat tabs. Contextual add/edit forms now automatically resolve and prefill parent references. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Link reference to official scripting documentation** — added link reference directly in the fallback action helper text in Profiles and Rulesets visual editors. PR by [@thangphan205](https://github.com/thangphan205).

## v0.3.9

### Fixes

* 🐛 **Audit logs visible to all authenticated users** — normal users can now view all audit log entries (previously restricted to own activity only). PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **No logout on 403** — frontend no longer clears the session when a 403 Forbidden response is received; only 401 Unauthorized triggers logout. PR by [@thangphan205](https://github.com/thangphan205).

## v0.3.8

### Refactors

* 🔧 **Remove email update from user settings** — email is now immutable after account creation; the email field and associated backend route have been removed from the user self-update flow. PR by [@thangphan205](https://github.com/thangphan205).
* 🔧 **Remove account deletion** — self-service account deletion has been removed from user settings and the backend API. PR by [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 **Sidebar login alignment** — aligned user-menu dropdown and recover link to match E2E assertions. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **Email placeholder restored** — restored Email field placeholder text to keep Playwright E2E tests in sync. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **Stale generated client schema** — regenerated `schemas.gen.ts` to remove the `email` field from `UserUpdateMeSchema` left over after the email-update removal. PR by [@thangphan205](https://github.com/thangphan205).

### Dependencies

* ⬆️ **starlette 0.50.0 → 1.0.1** (major) — first stable Starlette release. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **tenacity 8.5.0 → 9.1.4** (major). PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **node 25 → 26** (Docker build image, major). PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **axios 1.15.2 → 1.16.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **react-dom 19.2.5 → 19.2.6**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **psycopg-binary 3.3.3 → 3.3.4**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **idna 3.11 → 3.15**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **pygments 2.19.2 → 2.20.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **markdown-it-py 4.0.0 → 4.2.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@tanstack/router-devtools 1.157.15 → 1.167.0**. PR by [@thangphan205](https://github.com/thangphan205).
* ⬆️ **@vitejs/plugin-react-swc 4.3.0 → 4.3.1**. PR by [@thangphan205](https://github.com/thangphan205).

## v0.3.7

### Features

* ✨ **Premium Split-Pane Login Layout** — Completely redesigned the login route into a modern 50/50 split-pane layout featuring a responsive off-white brand left column, pure white login form right column, clean inputs without inner icons, and perfect integration with TanStack router links via `<Link asChild>`. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **High-Fidelity Sidebar Redesign** — Redesigned the main dashboard sidebar with elegant interactive aesthetics: a glowing teal active nav pill structure featuring a sliding left accent indicator bar, translate hover transitions (`translateX(2px)`), high letter-spacing uppercase section titles with dot dividers, and a brand header with smooth logo rotation-scaling and teal-to-cyan gradient text. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Integrated Profile Action Card** — Restructured the sidebar footer to nest user credentials inside a dedicated layout card complete with automated circular avatar initials, user credentials, and aligned menu settings/logout controls. PR by [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 **Sidebar User Info Cache Glitch** — Replaced the synchronous, non-reactive static cache lookups with subscriptions to the custom `useAuth()` hook in both `Sidebar` and `SidebarItems`. This guarantees user name, email avatar, and superuser admin options resolve and render immediately on cold start or page hard refreshes. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **Field Label Width & Constraints** — Upgraded the wrapper `Field` label width to `w="full"` and altered `PasswordInput` constraints from `alignSelf="start"` to `w="full"` so fields stretch properly to align the "Forgot your password?" recovery trigger perfectly to the far right. PR by [@thangphan205](https://github.com/thangphan205).

## v0.3.6

### Features

* ✨ **Google Chat & Email (SMTP) notification channels** — alert notifications can now be dispatched to Google Chat spaces via webhook and to any SMTP-compatible email server. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Rich notification formatting** — all channels (Telegram, Slack, Discord, Teams, Google Chat) now use structured layouts with severity/type emojis, humanized labels, and channel-native formatting (Slack Block Kit, Discord embeds with severity colors, Teams Adaptive Cards). PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Telegram topic ID support** — notification channel config for Telegram now accepts an optional `topic_id` to send alerts into a specific forum thread. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Alert Statistics panel** — the Alert History page now shows a summary dashboard with total/sent/failed counts, last 24h activity, breakdown by severity, and a top rules table. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Config change alert detail** — config change alerts now include up to 5 recent change entries (action, entity ID, actor email, timestamp) in the notification body. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Manual AAA statistics trigger** — "Run Statistics Now" button on the AAA Statistics page lets superusers immediately re-run all three statistics scripts without waiting for the scheduled cron job. PR by [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 **4x duplicate config-change alerts** — `any_change` operator now excludes `ACTIVATE` (which has its own dedicated system rule), preventing double-firing when a config is activated. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **AAA statistics cron not running** — fixed broken `/etc/cron_env.sh` generation: replaced fragile `sed` pipeline with `python3 + shlex.quote` to correctly handle env vars containing quotes or special characters. PR by [@thangphan205](https://github.com/thangphan205).

## v0.3.5

### Features

* ✨ **Real-time Alert Rules engine** — define rules that fire within minutes based on live TACACS+ log file parsing (no daily cron dependency). Configurable condition field, operator, threshold, time window, cooldown, and severity. Rules evaluated every 5 minutes by a background loop. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Alert rule types** — supports auth failure spike (`fail_count gt/lt/eq`), new username (`username new_value`), new source IP (`client_ip new_value`), authorization deny spike (`deny_count gt/lt/eq`), and TACACS config changes (`config_action any_change / created / updated / deleted / activated`). PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **System alert rules** — six built-in rules seeded at startup and enabled by default (High Auth Failure Rate, New Username Detected, New Source IP Detected, High Authorization Deny Rate, TACACS Config Changed, TACACS Config Activated). System rules cannot be deleted. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Multi-channel notifications** — alert dispatch supports Telegram bot, Slack webhook, Discord webhook, Microsoft Teams webhook, and generic HTTP webhook with optional Bearer token auth. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Alert History page** — `/alert_events` shows every triggered alert with rule name, severity, channel, delivery status, and error detail. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **ML Anomaly Detection** — IsolationForest model trained daily on four per-user behavioral features: average daily auth failures, stddev of failures, unique source IP count, and authorization deny ratio. Results classified into normal / low / medium / high / critical risk and shown in a dedicated UI page. Manual retrain available via API. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **TACACS Config activation audit log** — activating a config now writes a distinct `ACTIVATE` action to the audit log (in addition to the standard `UPDATE`), enabling fine-grained alerting on activation events. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Plaintext password warning** — selecting `clear` as password type in the Add/Edit TACACS User dialog now shows an inline warning that the password will be stored in plaintext. PR by [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 **Alert duplicate fire** — fixed system alert rules being re-seeded on every restart when the `is_system` flag was not yet set on existing rows, causing multiple rules with the same name and duplicate alert events. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 **Default password type** — TACACS User add/edit form now defaults to `crypt` instead of an empty selection. PR by [@thangphan205](https://github.com/thangphan205).

## v0.3.4

### Features

* ✨ **Configurable page size selector** — all paginated tables now expose a rows-per-page dropdown, letting users choose how many records to display at once. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **LDAP configure guide** — MAVIS settings page now includes a step-by-step guide for connecting an LDAP directory. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Config comparison** — compare any two TACACS+ config snapshots side-by-side with a unified diff view. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Default passkey** — set a default passkey for new entries directly from the UI. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Release notification** — in-app notification banner for new releases. PR by [@thangphan205](https://github.com/thangphan205).

## v0.3.3

### Features

* ✨ **Global search on all management pages** — search box added to all 15 paginated tables (Hosts, TACACS Users, TACACS Groups, TACACS Services, Profiles, Rulesets, Configuration Options, TACACS Configs, Mavises, Profile Scripts, Profile Script Sets, Ruleset Scripts, Ruleset Script Sets, Audit Logs, Items). Debounced, server-side filtering. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Config diff viewer** — compare any two TACACS+ config snapshots side-by-side with a unified diff view. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ **Enhanced AAA statistics API** — improved log caching, richer backend metrics, and updated frontend charts for the dashboard. PR by [@thangphan205](https://github.com/thangphan205).
* 🎨 **Search box UX** — search inputs now show a search icon on the left and a one-click clear (×) button on the right when text is present. PR by [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 **Case-insensitive search** — all list endpoint searches now use `ILIKE` instead of `LIKE`; searching "admin" matches "Admin", "ADMIN", etc. Applies to all 16 searchable routes. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 Fix TACACS group CRUD naming, user DTO security, and form validation inconsistencies. PR by [@thangphan205](https://github.com/thangphan205).
* 🐛 Fix dashboard AAA Trend — end date capped at yesterday to avoid incomplete data for the current day. PR by [@thangphan205](https://github.com/thangphan205).
* 🎨 Reduce page heading size and top padding across all layout routes for a tighter, more consistent layout. PR by [@thangphan205](https://github.com/thangphan205).
* 🎨 Reduce table row spacing in TACACS Users and Groups tables. PR by [@thangphan205](https://github.com/thangphan205).
* 🎨 Keep Date Range inputs on one line in the dashboard FilterBar. PR by [@thangphan205](https://github.com/thangphan205).
* 🔧 Fix CI Docker build — restore `tacacs_config/etc/` directory in build context. PR by [@thangphan205](https://github.com/thangphan205).

## v0.3.2

### Improvements

* 🎨 Log Events viewer — **Default date to today**: the Events tab now loads today's events immediately on open instead of waiting for a manual date selection. PR by [@thangphan205](https://github.com/thangphan205).
* 🎨 Log Events viewer — **Clickable username drill-down**: each username in the table is rendered as a clickable badge; clicking it instantly applies a username filter and shows an active-filter chip with a clear button. PR by [@thangphan205](https://github.com/thangphan205).
* 🎨 Log Events viewer — **Command / Message column**: a new column shows the extracted command for authorization and accounting events (e.g. `show ip route`), or a truncated preview of the raw message for authentication events. The full command is shown on hover via `title`. PR by [@thangphan205](https://github.com/thangphan205).
* 🎨 Log Events viewer — **Port / TTY column**: the tty/port field (e.g. `vty14`, `ssh`) is now extracted and shown in the table, completing the context for each event. PR by [@thangphan205](https://github.com/thangphan205).
* 🎨 Log Events viewer — **Row click → Event Detail Drawer**: clicking any row opens a side-panel (Drawer) showing the full event info (timestamp, type, result, username, NAS IP, client IP, port), the extracted command in a formatted code block, the raw message, and a **Session Timeline** that groups and sorts all events from the same logical session (same user + NAS + client + port) so auditors can trace a full session sequence. PR by [@thangphan205](https://github.com/thangphan205).
* 🔧 Backend — Log parser updated to capture `port` (tty/port field) from log lines, extract human-readable `command` from authorization and accounting messages (stripping profile/result/service tokens and `<cr>` artifacts), and compute a deterministic `session_id` key for grouping. No DB schema changes required. PR by [@thangphan205](https://github.com/thangphan205).

## v0.3.1

### Improvements

* 🎨 Hosts page UX overhaul — new page title and subtitle, removed UUID ID column, added IPv6 Address column with purple badge, IP address cells rendered as color-coded badges, empty parent/description show `—` with muted color, empty state uses server icon with clearer copy ("No hosts configured").
* 🎨 Add Host dialog — removed placeholder default values (`demo`, `192.168.1.0/24`), human-readable field labels (IPv4 Address / CIDR, Secret Key, Parent Host), added IPv6 Address field, secret key masked as password input, descriptive placeholders, human-readable banner labels, submit button renamed to "Add Host", removed dead commented code.
* 🎨 Edit Host dialog — same label and placeholder improvements, dialog subtitle shows the host name being edited, fixed "Title is required" copy-paste error message, added IPv6 Address field, secret key masked as password input, self excluded from Parent Host dropdown, submit button renamed to "Update Host".

## v0.3.0

### Features

* ✨ Add structured TACACS Log Events viewer — paginated table with date picker, type filter (Authentication / Authorization / Accounting), result filter, and username search. Each event shows timestamp, type badge, result badge, username, NAS IP, and raw message. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ Add SIEM integration for TACACS+ log events — forward events in real-time via HTTP webhook (Splunk HEC format with bearer token auth) and/or UDP/TCP syslog. Configurable via env vars: `SIEM_FORWARD_TACACS_EVENTS`, `SIEM_WEBHOOK_URL`, `SIEM_WEBHOOK_TOKEN`, `SIEM_SYSLOG_HOST`, `SIEM_SYSLOG_PORT`, `SIEM_SYSLOG_PROTOCOL`. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ Add `GET /api/v1/tacacs_logs/events/summary` endpoint — returns today's (or any date's) authentication success/fail, authorization permit/deny, and accounting start/stop counts from live log files. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ Dashboard — Today's Log Summary section: three stat cards showing today's Authentication (✓/✗), Authorization (✓/✗), and Accounting (▶/■) counts from live log files, with direct link to TACACS Logs. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ Dashboard — Config Overview section: five clickable count cards (Hosts, TACACS Users, TACACS Groups, Profiles, Rulesets) that navigate to their respective management pages. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ Dashboard — Recent User Activity section: compact table showing the last 10 audit log entries (Time, User, Action badge, Entity, Description) with a "View all" link to the Audit Logs page. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ Dashboard — Top 5 & AAA Trend date filter: replaced fixed 7-day view with a filter bar offering **Last 7 Days**, **Last 30 Days**, and **Date Range** (custom start/end date inputs). All modes query the `/range/` DB endpoint for consistent data. Default is Last 7 Days. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ Dashboard trend chart — replaced AreaChart with LineChart for cleaner rendering of 6 overlapping series. PR by [@thangphan205](https://github.com/thangphan205).
* ✨ TACACS+ Config page UX overhaul — new subtitle "Generate → Preview → Activate. Each snapshot is versioned.", workflow `Alert` banner replacing inline `Code` block, removed UUID column, active config row highlighted in green, active/inactive status badges, timestamps show full date+time, clearer button labels (Generate Config / Preview Config / Active Config). PR by [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 Fix `process_today_authentication_statistics()` — removed `"login" in message` gate that undercounted events; switched to `"succeeded"` / `"failed"` / `"denied"` substring check consistent with the main log classifier. PR by [@thangphan205](https://github.com/thangphan205).

## v0.2.3

### Fixes

* 🐛 Fix double-hashing of TACACS user passwords when editing an existing user whose password type is `crypt` — editing a user would re-hash an already-hashed SHA-512 value.

### Dependencies

* ⬆ Bump `anyio` 4.11.0 → 4.13.0 in backend. PR [#118](https://github.com/thangphan205/tacacs-ng-ui/pull/118) by [@dependabot](https://github.com/dependabot).
* ⬆ Bump `lxml` 6.0.2 → 6.1.0 in backend. PR [#119](https://github.com/thangphan205/tacacs-ng-ui/pull/119) by [@dependabot](https://github.com/dependabot).
* ⬆ Bump `types-passlib` stub to 1.7.7.20260211 in backend. PR [#121](https://github.com/thangphan205/tacacs-ng-ui/pull/121) by [@dependabot](https://github.com/dependabot).
* ⬆ Bump `cachetools` 6.2.4 → 7.0.5 in backend. PR [#123](https://github.com/thangphan205/tacacs-ng-ui/pull/123) by [@dependabot](https://github.com/dependabot).
* ⬆ Bump `react-icons` 5.5.0 → 5.6.0 in frontend. PR [#122](https://github.com/thangphan205/tacacs-ng-ui/pull/122) by [@dependabot](https://github.com/dependabot).
* ⬆ Bump `@tanstack/react-query` 5.96.2 → 5.99.2 in frontend. PR [#124](https://github.com/thangphan205/tacacs-ng-ui/pull/124) by [@dependabot](https://github.com/dependabot).
* ⬆ Bump `@biomejs/biome` 2.3.11 → 2.4.12 in frontend. PR [#120](https://github.com/thangphan205/tacacs-ng-ui/pull/120) by [@dependabot](https://github.com/dependabot).
* ⬆ Bump `@vitejs/plugin-react-swc` 4.2.2 → 4.3.0 in frontend. PR [#112](https://github.com/thangphan205/tacacs-ng-ui/pull/112) by [@dependabot](https://github.com/dependabot).

## v0.2.2

### Features

* ✨ Add granular user authentication controls — selectively enable or disable password-based login on a per-user basis via the UI.
* ✨ Add Local Password tab in Auth Providers page to independently configure system-wide password login.
* ✨ Add Login Method column to the Users Management table with dynamic badge rendering (Password, Passkeys, Google, Keycloak).
* ✨ Rename Admin section to Users Management for clarity.
* ✨ Add Re-enable Password Login button on Auth Providers page — allows admin to restore password auth after it has been disabled.
* ✨ Auto-hash TACACS user passwords with SHA-512 when password type is set to `crypt`. PR [#126](https://github.com/thangphan205/tacacs-ng-ui/pull/126) by [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 Resolve real client IP in audit logs (respects `X-Forwarded-For` behind proxies) and allow normal users to view their own audit log entries.

## v0.2.1

### Features

* ✨ Add comprehensive audit logging — every API action (create/update/delete/login/logout/config-apply) is recorded with actor, IP, entity type, entity ID, old/new values, and timestamp. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@thangphan205](https://github.com/thangphan205).
* ✨ Add Audit Logs page — superuser-only table with search, date-range filter, export to CSV, and per-record detail modal. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@thangphan205](https://github.com/thangphan205).
* ✨ Add SIEM forwarding — audit log entries are asynchronously forwarded to a configurable webhook (e.g. Splunk HEC) with optional bearer token auth. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@thangphan205](https://github.com/thangphan205).
* ✨ Add nightly audit log auto-purge — configurable retention period (default 90 days) cleans old entries via a background task on startup. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@thangphan205](https://github.com/thangphan205).
* ✨ Add PCI DSS v4.0.1 password policy — all password fields (sign-up, reset, change) now require ≥12 characters with uppercase, lowercase, digit, and special character. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 Fix all GitHub Actions workflows using `master` branch trigger — changed to `main` so CI runs on merge. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@thangphan205](https://github.com/thangphan205).
* 🐛 Fix Playwright CI — add missing `.env` file creation, pin `@playwright/test` to match Docker image version, standardise artifact actions to v4. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@thangphan205](https://github.com/thangphan205).
* 🐛 Fix `generate-client` workflow missing required backend env vars. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@thangphan205](https://github.com/thangphan205).
* 🐛 Remove dead `issue-manager.yml` workflow hard-coded to upstream `fastapi` org. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@thangphan205](https://github.com/thangphan205).

### Internal

* ⬆ Upgrade Node.js to 24 LTS across all CI workflows. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@thangphan205](https://github.com/thangphan205).
* ✅ Add composite DB index on `(entity_type, action, created_at)` for fast audit log queries. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@thangphan205](https://github.com/thangphan205).

## v0.2.0

### Features

* ✨ Add Google OAuth sign-in (Authorization Code flow). PR [#113](https://github.com/thangphan205/tacacs-ng-ui/pull/113) by [@thangphan205](https://github.com/thangphan205).
* ✨ Add Keycloak OIDC sign-in. PR [#116](https://github.com/thangphan205/tacacs-ng-ui/pull/116) by [@thangphan205](https://github.com/thangphan205).
* ✨ Add Passkeys (WebAuthn) — register and sign in with device biometrics or PIN. PR [#116](https://github.com/thangphan205/tacacs-ng-ui/pull/116) by [@thangphan205](https://github.com/thangphan205).
* ✨ Add Admin Auth Providers page — tabbed UI to configure and enable/disable Google OAuth, Keycloak OIDC, and Passkeys with live status badges. PR [#116](https://github.com/thangphan205/tacacs-ng-ui/pull/116) by [@thangphan205](https://github.com/thangphan205).
* ✨ Add persistent passkey prompt banner on all pages when no passkey is registered, with inline registration dialog and option to disable password login. PR [#116](https://github.com/thangphan205/tacacs-ng-ui/pull/116) by [@thangphan205](https://github.com/thangphan205).
* ✨ Add per-user `password_login_disabled` flag — users can opt out of password auth after registering a passkey; admin can also disable it globally. PR [#116](https://github.com/thangphan205/tacacs-ng-ui/pull/116) by [@thangphan205](https://github.com/thangphan205).

### Fixes

* 🐛 Fix passkey registration 500 error caused by timezone-naive datetime comparison in challenge expiry check. PR [#116](https://github.com/thangphan205/tacacs-ng-ui/pull/116) by [@thangphan205](https://github.com/thangphan205).
* 🐛 Fix auth-providers page not rendering inside admin layout (missing `<Outlet />`). PR [#116](https://github.com/thangphan205/tacacs-ng-ui/pull/116) by [@thangphan205](https://github.com/thangphan205).
* 🐛 Fix negative UTC timezone offsets (e.g. `-0600`) being silently skipped in log parsing regex, causing empty statistics for users west of UTC. PR [#115](https://github.com/thangphan205/tacacs-ng-ui/pull/115) by [@AlexDeKalb](https://github.com/AlexDeKalb).
* 🐛 Fix sidebar overflow — version and logged-in email now always visible at the bottom; nav items scroll on short viewports. PR [#116](https://github.com/thangphan205/tacacs-ng-ui/pull/116) by [@thangphan205](https://github.com/thangphan205).

### Security

* 🔒 Remove `.env` from version control and add `.env.example`. PR [#112](https://github.com/thangphan205/tacacs-ng-ui/pull/112) by [@thangphan205](https://github.com/thangphan205).

## Latest Changes

### Fixes

* 🐛 Fix `parse_cors` function to be consistent for both empty string and empty list. PR [#1672](https://github.com/thangphan205/tacacs-ng-ui/pull/1672) by [@rolkotaki](https://github.com/rolkotaki).
* 🐛 Close sidebar drawer on user selection. PR [#1515](https://github.com/thangphan205/tacacs-ng-ui/pull/1515) by [@dtellz](https://github.com/dtellz).
* 🐛 Fix required password validation when editing user fields. PR [#1508](https://github.com/thangphan205/tacacs-ng-ui/pull/1508) by [@jpizquierdo](https://github.com/jpizquierdo).

### Refactors

* 🚚 Move backend tests outside the `app` directory. PR [#1862](https://github.com/thangphan205/tacacs-ng-ui/pull/1862) by [@YuriiMotov](https://github.com/YuriiMotov).
* ✨ Add ImportMetaEnv and ImportMeta interfaces for Vite environment variables. PR [#1860](https://github.com/thangphan205/tacacs-ng-ui/pull/1860) by [@alejsdev](https://github.com/alejsdev).
* 🔧 Update `tsconfig.json` and fix errors. PR [#1859](https://github.com/thangphan205/tacacs-ng-ui/pull/1859) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Remove disabled attribute from Save button in ChangePassword component. PR [#1844](https://github.com/thangphan205/tacacs-ng-ui/pull/1844) by [@alejsdev](https://github.com/alejsdev).
* 👷🏻‍♀️  Update CI for client generation. PR [#1573](https://github.com/thangphan205/tacacs-ng-ui/pull/1573) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Remove redundant field in inherited class. PR [#1520](https://github.com/thangphan205/tacacs-ng-ui/pull/1520) by [@tzway](https://github.com/tzway).
* 🎨 Add minor UI tweaks in Skeletons and other components. PR [#1507](https://github.com/thangphan205/tacacs-ng-ui/pull/1507) by [@alejsdev](https://github.com/alejsdev).
* 🎨 Add minor UI tweaks. PR [#1506](https://github.com/thangphan205/tacacs-ng-ui/pull/1506) by [@alejsdev](https://github.com/alejsdev).

### Upgrades

* ⬆ Bump @types/react from 19.1.12 to 19.1.13 in /frontend. PR [#1888](https://github.com/thangphan205/tacacs-ng-ui/pull/1888) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/router-plugin from 1.131.41 to 1.131.43 in /frontend. PR [#1887](https://github.com/thangphan205/tacacs-ng-ui/pull/1887) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump pydantic from 2.11.7 to 2.11.9 in /backend. PR [#1891](https://github.com/thangphan205/tacacs-ng-ui/pull/1891) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @chakra-ui/react from 3.26.0 to 3.27.0 in /frontend. PR [#1890](https://github.com/thangphan205/tacacs-ng-ui/pull/1890) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump axios from 1.12.0 to 1.12.2 in /frontend. PR [#1889](https://github.com/thangphan205/tacacs-ng-ui/pull/1889) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @types/node from 24.3.1 to 24.4.0 in /frontend. PR [#1886](https://github.com/thangphan205/tacacs-ng-ui/pull/1886) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/router-devtools from 1.131.41 to 1.131.42 in /frontend. PR [#1881](https://github.com/thangphan205/tacacs-ng-ui/pull/1881) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/router-plugin from 1.131.39 to 1.131.41 in /frontend. PR [#1879](https://github.com/thangphan205/tacacs-ng-ui/pull/1879) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-query-devtools from 5.87.3 to 5.87.4 in /frontend. PR [#1876](https://github.com/thangphan205/tacacs-ng-ui/pull/1876) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump axios from 1.11.0 to 1.12.0 in /frontend. PR [#1878](https://github.com/thangphan205/tacacs-ng-ui/pull/1878) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/router-devtools from 1.131.40 to 1.131.41 in /frontend. PR [#1877](https://github.com/thangphan205/tacacs-ng-ui/pull/1877) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-router from 1.131.40 to 1.131.41 in /frontend. PR [#1875](https://github.com/thangphan205/tacacs-ng-ui/pull/1875) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/router-devtools from 1.131.36 to 1.131.37 in /frontend. PR [#1871](https://github.com/thangphan205/tacacs-ng-ui/pull/1871) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/router-plugin from 1.131.36 to 1.131.37 in /frontend. PR [#1870](https://github.com/thangphan205/tacacs-ng-ui/pull/1870) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-query from 5.87.1 to 5.87.4 in /frontend. PR [#1868](https://github.com/thangphan205/tacacs-ng-ui/pull/1868) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @biomejs/biome from 2.2.3 to 2.2.4 in /frontend. PR [#1869](https://github.com/thangphan205/tacacs-ng-ui/pull/1869) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-router from 1.131.36 to 1.131.37 in /frontend. PR [#1872](https://github.com/thangphan205/tacacs-ng-ui/pull/1872) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆️ Upgrade Biome to the latest version. PR [#1861](https://github.com/thangphan205/tacacs-ng-ui/pull/1861) by [@alejsdev](https://github.com/alejsdev).
* ⬆️ Update TansTack Router dependencies. PR [#1853](https://github.com/thangphan205/tacacs-ng-ui/pull/1853) by [@alejsdev](https://github.com/alejsdev).
* ⬆️ Bump @tanstack/react-query from 5.28.14 to 5.87.1. PR [#1852](https://github.com/thangphan205/tacacs-ng-ui/pull/1852) by [@alejsdev](https://github.com/alejsdev).
* ⬆ Bump @chakra-ui/react from 3.8.0 to 3.26.0 in /frontend. PR [#1796](https://github.com/thangphan205/tacacs-ng-ui/pull/1796) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆️ Update @hey-api/openapi-ts dependency version and update dependabot config. PR [#1845](https://github.com/thangphan205/tacacs-ng-ui/pull/1845) by [@alejsdev](https://github.com/alejsdev).
* ⬆️ Update Playwright. PR [#1793](https://github.com/thangphan205/tacacs-ng-ui/pull/1793) by [@alejsdev](https://github.com/alejsdev).
* ⬆️ Upgrade React and related dependencies. PR [#1843](https://github.com/thangphan205/tacacs-ng-ui/pull/1843) by [@alejsdev](https://github.com/alejsdev).

### Docs

* ✏️ Fix small typo in `deployment.md`. PR [#1679](https://github.com/thangphan205/tacacs-ng-ui/pull/1679) by [@cassmtnr](https://github.com/cassmtnr).

### Internal

* ⬆ Bump vite from 7.1.7 to 7.1.9 in /frontend. PR [#1919](https://github.com/thangphan205/tacacs-ng-ui/pull/1919) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/router-plugin from 1.131.44 to 1.132.41 in /frontend. PR [#1920](https://github.com/thangphan205/tacacs-ng-ui/pull/1920) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-query-devtools from 5.87.4 to 5.90.2 in /frontend. PR [#1921](https://github.com/thangphan205/tacacs-ng-ui/pull/1921) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump pydantic from 2.11.9 to 2.11.10 in /backend. PR [#1922](https://github.com/thangphan205/tacacs-ng-ui/pull/1922) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump tiangolo/issue-manager from 0.5.1 to 0.6.0. PR [#1912](https://github.com/thangphan205/tacacs-ng-ui/pull/1912) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @types/react from 19.1.13 to 19.1.15 in /frontend. PR [#1906](https://github.com/thangphan205/tacacs-ng-ui/pull/1906) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump pydantic-settings from 2.10.1 to 2.11.0 in /backend. PR [#1907](https://github.com/thangphan205/tacacs-ng-ui/pull/1907) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-query from 5.90.1 to 5.90.2 in /frontend. PR [#1905](https://github.com/thangphan205/tacacs-ng-ui/pull/1905) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @types/node from 24.4.0 to 24.5.2 in /frontend. PR [#1903](https://github.com/thangphan205/tacacs-ng-ui/pull/1903) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump vite from 7.1.5 to 7.1.7 in /frontend. PR [#1893](https://github.com/thangphan205/tacacs-ng-ui/pull/1893) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-query from 5.87.4 to 5.90.1 in /frontend. PR [#1896](https://github.com/thangphan205/tacacs-ng-ui/pull/1896) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-router from 1.131.44 to 1.131.50 in /frontend. PR [#1894](https://github.com/thangphan205/tacacs-ng-ui/pull/1894) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 🔧 Update dependabot intervals for uv and npm dependencies to weekly. PR [#1880](https://github.com/thangphan205/tacacs-ng-ui/pull/1880) by [@alejsdev](https://github.com/alejsdev).
* ⬆ Bump pydantic from 2.9.2 to 2.11.7 in /backend. PR [#1864](https://github.com/thangphan205/tacacs-ng-ui/pull/1864) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 🔧 Update coverage configuration and simplify test script. PR [#1867](https://github.com/thangphan205/tacacs-ng-ui/pull/1867) by [@alejsdev](https://github.com/alejsdev).
* 🔧 Add T201 rule to ruff linting configuration to disallow print statements. PR [#1865](https://github.com/thangphan205/tacacs-ng-ui/pull/1865) by [@alejsdev](https://github.com/alejsdev).
* ⬆ Bump @tanstack/react-query-devtools from 5.87.1 to 5.87.3 in /frontend. PR [#1863](https://github.com/thangphan205/tacacs-ng-ui/pull/1863) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump vite from 6.3.4 to 7.1.5 in /frontend. PR [#1857](https://github.com/thangphan205/tacacs-ng-ui/pull/1857) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @types/node from 22.15.3 to 24.3.1 in /frontend. PR [#1854](https://github.com/thangphan205/tacacs-ng-ui/pull/1854) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @vitejs/plugin-react-swc from 3.9.0 to 4.0.1 in /frontend. PR [#1856](https://github.com/thangphan205/tacacs-ng-ui/pull/1856) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump axios from 1.9.0 to 1.11.0 in /frontend. PR [#1855](https://github.com/thangphan205/tacacs-ng-ui/pull/1855) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump alembic from 1.15.2 to 1.16.5 in /backend. PR [#1847](https://github.com/thangphan205/tacacs-ng-ui/pull/1847) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump email-validator from 2.2.0 to 2.3.0 in /backend. PR [#1850](https://github.com/thangphan205/tacacs-ng-ui/pull/1850) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump pydantic-settings from 2.9.1 to 2.10.1 in /backend. PR [#1851](https://github.com/thangphan205/tacacs-ng-ui/pull/1851) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump react-error-boundary from 5.0.0 to 6.0.0 in /frontend. PR [#1849](https://github.com/thangphan205/tacacs-ng-ui/pull/1849) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-query-devtools from 5.74.9 to 5.87.1 in /frontend. PR [#1848](https://github.com/thangphan205/tacacs-ng-ui/pull/1848) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump dotenv from 16.4.5 to 17.2.2 in /frontend. PR [#1846](https://github.com/thangphan205/tacacs-ng-ui/pull/1846) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump node from 20 to 24 in /frontend. PR [#1621](https://github.com/thangphan205/tacacs-ng-ui/pull/1621) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump actions/labeler from 5 to 6. PR [#1839](https://github.com/thangphan205/tacacs-ng-ui/pull/1839) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump actions/setup-python from 5 to 6. PR [#1835](https://github.com/thangphan205/tacacs-ng-ui/pull/1835) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump actions/setup-node from 4 to 5. PR [#1836](https://github.com/thangphan205/tacacs-ng-ui/pull/1836) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 👷 Detect and label merge conflicts on PRs automatically. PR [#1838](https://github.com/thangphan205/tacacs-ng-ui/pull/1838) by [@svlandeg](https://github.com/svlandeg).
* 🔧 Add frontend linter pre-commit hook. PR [#1791](https://github.com/thangphan205/tacacs-ng-ui/pull/1791) by [@alexrockhill](https://github.com/alexrockhill).
* ⬆ Bump form-data from 4.0.2 to 4.0.4 in /frontend. PR [#1725](https://github.com/thangphan205/tacacs-ng-ui/pull/1725) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump actions/checkout from 4 to 5. PR [#1768](https://github.com/thangphan205/tacacs-ng-ui/pull/1768) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump actions/download-artifact from 4 to 5. PR [#1754](https://github.com/thangphan205/tacacs-ng-ui/pull/1754) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump tiangolo/latest-changes from 0.3.2 to 0.4.0. PR [#1744](https://github.com/thangphan205/tacacs-ng-ui/pull/1744) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump bcrypt from 4.0.1 to 4.3.0 in /backend. PR [#1601](https://github.com/thangphan205/tacacs-ng-ui/pull/1601) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump react-error-boundary from 4.0.13 to 5.0.0 in /frontend. PR [#1602](https://github.com/thangphan205/tacacs-ng-ui/pull/1602) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump vite from 6.3.3 to 6.3.4 in /frontend. PR [#1608](https://github.com/thangphan205/tacacs-ng-ui/pull/1608) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @playwright/test from 1.45.2 to 1.52.0 in /frontend. PR [#1586](https://github.com/thangphan205/tacacs-ng-ui/pull/1586) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump pydantic-settings from 2.5.2 to 2.9.1 in /backend. PR [#1589](https://github.com/thangphan205/tacacs-ng-ui/pull/1589) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump next-themes from 0.4.4 to 0.4.6 in /frontend. PR [#1598](https://github.com/thangphan205/tacacs-ng-ui/pull/1598) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @types/node from 20.10.5 to 22.15.3 in /frontend. PR [#1599](https://github.com/thangphan205/tacacs-ng-ui/pull/1599) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @tanstack/react-query-devtools from 5.28.14 to 5.74.9 in /frontend. PR [#1597](https://github.com/thangphan205/tacacs-ng-ui/pull/1597) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump sqlmodel from 0.0.22 to 0.0.24 in /backend. PR [#1596](https://github.com/thangphan205/tacacs-ng-ui/pull/1596) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump python-multipart from 0.0.10 to 0.0.20 in /backend. PR [#1595](https://github.com/thangphan205/tacacs-ng-ui/pull/1595) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump alembic from 1.13.2 to 1.15.2 in /backend. PR [#1594](https://github.com/thangphan205/tacacs-ng-ui/pull/1594) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump postgres from 12 to 17. PR [#1580](https://github.com/thangphan205/tacacs-ng-ui/pull/1580) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump axios from 1.8.2 to 1.9.0 in /frontend. PR [#1592](https://github.com/thangphan205/tacacs-ng-ui/pull/1592) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump react-icons from 5.4.0 to 5.5.0 in /frontend. PR [#1581](https://github.com/thangphan205/tacacs-ng-ui/pull/1581) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump jinja2 from 3.1.4 to 3.1.6 in /backend. PR [#1591](https://github.com/thangphan205/tacacs-ng-ui/pull/1591) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump pyjwt from 2.9.0 to 2.10.1 in /backend. PR [#1588](https://github.com/thangphan205/tacacs-ng-ui/pull/1588) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump httpx from 0.27.2 to 0.28.1 in /backend. PR [#1587](https://github.com/thangphan205/tacacs-ng-ui/pull/1587) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump form-data from 4.0.0 to 4.0.2 in /frontend. PR [#1578](https://github.com/thangphan205/tacacs-ng-ui/pull/1578) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump @biomejs/biome from 1.6.1 to 1.9.4 in /frontend. PR [#1582](https://github.com/thangphan205/tacacs-ng-ui/pull/1582) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆️ Update Dependabot configuration to target the backend directory for Python uv updates. PR [#1577](https://github.com/thangphan205/tacacs-ng-ui/pull/1577) by [@alejsdev](https://github.com/alejsdev).
* 🔧 Update Dependabot config. PR [#1576](https://github.com/thangphan205/tacacs-ng-ui/pull/1576) by [@alejsdev](https://github.com/alejsdev).
* Bump @babel/runtime from 7.23.9 to 7.27.0 in /frontend. PR [#1570](https://github.com/thangphan205/tacacs-ng-ui/pull/1570) by [@dependabot[bot]](https://github.com/apps/dependabot).
* Bump esbuild, @vitejs/plugin-react-swc and vite in /frontend. PR [#1571](https://github.com/thangphan205/tacacs-ng-ui/pull/1571) by [@dependabot[bot]](https://github.com/apps/dependabot).
* Bump axios from 1.7.4 to 1.8.2 in /frontend. PR [#1568](https://github.com/thangphan205/tacacs-ng-ui/pull/1568) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump astral-sh/setup-uv from 5 to 6. PR [#1566](https://github.com/thangphan205/tacacs-ng-ui/pull/1566) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 🔧  Add npm and docker package ecosystems to Dependabot configuration. PR [#1535](https://github.com/thangphan205/tacacs-ng-ui/pull/1535) by [@alejsdev](https://github.com/alejsdev).

## 0.8.0

### Features

* 🛂 Migrate to Chakra UI v3 . PR [#1496](https://github.com/thangphan205/tacacs-ng-ui/pull/1496) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add private, local only, API for usage in E2E tests. PR [#1429](https://github.com/thangphan205/tacacs-ng-ui/pull/1429) by [@patrick91](https://github.com/patrick91).
* ✨ Migrate to latest openapi-ts. PR [#1430](https://github.com/thangphan205/tacacs-ng-ui/pull/1430) by [@patrick91](https://github.com/patrick91).

### Fixes

* 🧑‍🔧 Replace correct value for 'htmlFor'. PR [#1456](https://github.com/thangphan205/tacacs-ng-ui/pull/1456) by [@wesenbergg](https://github.com/wesenbergg).

### Refactors

* ♻️ Redirect the user to `login` if we get 401/403. PR [#1501](https://github.com/thangphan205/tacacs-ng-ui/pull/1501) by [@alejsdev](https://github.com/alejsdev).
* 🐛 Refactor reset password test to create normal user instead of using super user. PR [#1499](https://github.com/thangphan205/tacacs-ng-ui/pull/1499) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Replace email types from `str` to `EmailStr` in `config.py`. PR [#1492](https://github.com/thangphan205/tacacs-ng-ui/pull/1492) by [@jpizquierdo](https://github.com/jpizquierdo).
* 🔧 Remove unused context from router creation. PR [#1498](https://github.com/thangphan205/tacacs-ng-ui/pull/1498) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Remove redundant item deletion code leveraging cascade delete. PR [#1481](https://github.com/thangphan205/tacacs-ng-ui/pull/1481) by [@nauanbek](https://github.com/nauanbek).
* ✏️ Fix a couple of spelling mistakes. PR [#1485](https://github.com/thangphan205/tacacs-ng-ui/pull/1485) by [@rjmunro](https://github.com/rjmunro).
* 🎨 Move `prefix` and `tags` to routers. PR [#1439](https://github.com/thangphan205/tacacs-ng-ui/pull/1439) by [@patrick91](https://github.com/patrick91).
* ♻️ Remove modify id script in favor of openapi-ts config. PR [#1434](https://github.com/thangphan205/tacacs-ng-ui/pull/1434) by [@patrick91](https://github.com/patrick91).
* 👷 Improve Playwright CI speed: sharding (parallel runs), run in Docker to use cache, use env vars. PR [#1405](https://github.com/thangphan205/tacacs-ng-ui/pull/1405) by [@tiangolo](https://github.com/tiangolo).
* ♻️ Add PaginationFooter component. PR [#1381](https://github.com/thangphan205/tacacs-ng-ui/pull/1381) by [@saltie2193](https://github.com/saltie2193).
* ♻️ Refactored code to use encryption algorithm name from settings for consistency. PR [#1160](https://github.com/thangphan205/tacacs-ng-ui/pull/1160) by [@sameeramin](https://github.com/sameeramin).
* 🔊 Enable logging for email utils by default. PR [#1374](https://github.com/thangphan205/tacacs-ng-ui/pull/1374) by [@ihmily](https://github.com/ihmily).
* 🔧 Add `ENV PYTHONUNBUFFERED=1` to log output directly to Docker. PR [#1378](https://github.com/thangphan205/tacacs-ng-ui/pull/1378) by [@tiangolo](https://github.com/tiangolo).
* 💡 Remove unnecessary comment. PR [#1260](https://github.com/thangphan205/tacacs-ng-ui/pull/1260) by [@sebhani](https://github.com/sebhani).

### Upgrades

* ⬆️ Update Dockerfile to use uv version 0.5.11. PR [#1454](https://github.com/thangphan205/tacacs-ng-ui/pull/1454) by [@alejsdev](https://github.com/alejsdev).

### Docs

* 📝 Removing deprecated manual client SDK step. PR [#1494](https://github.com/thangphan205/tacacs-ng-ui/pull/1494) by [@chandy](https://github.com/chandy).
* 📝 Update Frontend README.md. PR [#1462](https://github.com/thangphan205/tacacs-ng-ui/pull/1462) by [@getmarkus](https://github.com/getmarkus).
* 📝 Update `frontend/README.md` to also remove Playwright when removing Frontend. PR [#1452](https://github.com/thangphan205/tacacs-ng-ui/pull/1452) by [@youben11](https://github.com/youben11).
* 📝 Update `deployment.md`, instructions to install GitHub Runner in non-root VMs. PR [#1412](https://github.com/thangphan205/tacacs-ng-ui/pull/1412) by [@tiangolo](https://github.com/tiangolo).
* 📝 Add MailCatcher to `development.md`. PR [#1387](https://github.com/thangphan205/tacacs-ng-ui/pull/1387) by [@tobiase](https://github.com/tobiase).

### Internal

* 🔧 Configure path alias for cleaner imports. PR [#1497](https://github.com/thangphan205/tacacs-ng-ui/pull/1497) by [@alejsdev](https://github.com/alejsdev).
* Bump vite from 5.0.13 to 5.4.14 in /frontend. PR [#1469](https://github.com/thangphan205/tacacs-ng-ui/pull/1469) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump astral-sh/setup-uv from 4 to 5. PR [#1453](https://github.com/thangphan205/tacacs-ng-ui/pull/1453) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump astral-sh/setup-uv from 3 to 4. PR [#1433](https://github.com/thangphan205/tacacs-ng-ui/pull/1433) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump tiangolo/latest-changes from 0.3.1 to 0.3.2. PR [#1418](https://github.com/thangphan205/tacacs-ng-ui/pull/1418) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 👷 Update issue manager workflow. PR [#1398](https://github.com/thangphan205/tacacs-ng-ui/pull/1398) by [@alejsdev](https://github.com/alejsdev).
* 👷 Fix smokeshow, checkout files on CI. PR [#1395](https://github.com/thangphan205/tacacs-ng-ui/pull/1395) by [@tiangolo](https://github.com/tiangolo).
* 👷 Update `labeler.yml`. PR [#1388](https://github.com/thangphan205/tacacs-ng-ui/pull/1388) by [@tiangolo](https://github.com/tiangolo).
* 🔧 Add .auth playwright folder to `.gitignore`. PR [#1383](https://github.com/thangphan205/tacacs-ng-ui/pull/1383) by [@justin-p](https://github.com/justin-p).
* ⬆️ Bump rollup from 4.6.1 to 4.22.5 in /frontend. PR [#1379](https://github.com/thangphan205/tacacs-ng-ui/pull/1379) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump astral-sh/setup-uv from 2 to 3. PR [#1364](https://github.com/thangphan205/tacacs-ng-ui/pull/1364) by [@dependabot[bot]](https://github.com/apps/dependabot).
*  👷 Update pre-commit end-of-file-fixer hook to exclude email-templates. PR [#1296](https://github.com/thangphan205/tacacs-ng-ui/pull/1296) by [@goabonga](https://github.com/goabonga).
* ⬆ Bump tiangolo/issue-manager from 0.5.0 to 0.5.1. PR [#1332](https://github.com/thangphan205/tacacs-ng-ui/pull/1332) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 🔧 Run task by the same Python environment used to run Copier. PR [#1157](https://github.com/thangphan205/tacacs-ng-ui/pull/1157) by [@waketzheng](https://github.com/waketzheng).
* 👷 Tweak generate client to error out if there are errors. PR [#1377](https://github.com/thangphan205/tacacs-ng-ui/pull/1377) by [@tiangolo](https://github.com/tiangolo).
* 👷 Generate and commit client only on same repo PRs, on forks, show the error. PR [#1376](https://github.com/thangphan205/tacacs-ng-ui/pull/1376) by [@tiangolo](https://github.com/tiangolo).

## 0.7.1

### Highlights

* Migrate from Poetry to [`uv`](https://github.com/astral-sh/uv).
* Simplifications and improvements for Docker Compose files, Traefik Dockerfiles.
* Make the API use its own domain `api.example.com` and the frontend use `dashboard.example.com`. This would make it easier to deploy them separately if you needed that.
* The backend and frontend on Docker Compose now listen on the same port as the local development servers, this way you can stop the Docker Compose services and run the local development servers without changing the frontend configuration.

### Features

* 🩺 Add DB healthcheck. PR [#1342](https://github.com/thangphan205/tacacs-ng-ui/pull/1342) by [@tiangolo](https://github.com/tiangolo).

### Refactors

* ♻️ Update settings to use top level `.env` file. PR [#1359](https://github.com/thangphan205/tacacs-ng-ui/pull/1359) by [@tiangolo](https://github.com/tiangolo).
* ⬆️ Migrate from Poetry to uv. PR [#1356](https://github.com/thangphan205/tacacs-ng-ui/pull/1356) by [@tiangolo](https://github.com/tiangolo).
* 🔥 Remove logic for development dependencies and Jupyter, it was never documented, and I no longer use that trick. PR [#1355](https://github.com/thangphan205/tacacs-ng-ui/pull/1355) by [@tiangolo](https://github.com/tiangolo).
* ♻️ Use Docker Compose `watch`. PR [#1354](https://github.com/thangphan205/tacacs-ng-ui/pull/1354) by [@tiangolo](https://github.com/tiangolo).
* 🔧 Use plain base official Python Docker image. PR [#1351](https://github.com/thangphan205/tacacs-ng-ui/pull/1351) by [@tiangolo](https://github.com/tiangolo).
* 🚚 Move location of scripts to simplify file structure. PR [#1352](https://github.com/thangphan205/tacacs-ng-ui/pull/1352) by [@tiangolo](https://github.com/tiangolo).
* ♻️ Refactor prestart (migrations), move that to its own container. PR [#1350](https://github.com/thangphan205/tacacs-ng-ui/pull/1350) by [@tiangolo](https://github.com/tiangolo).
* ♻️ Include `FRONTEND_HOST` in CORS origins by default. PR [#1348](https://github.com/thangphan205/tacacs-ng-ui/pull/1348) by [@tiangolo](https://github.com/tiangolo).
* ♻️ Simplify domains with `api.example.com` for API and `dashboard.example.com` for frontend, improve local development with `localhost`. PR [#1344](https://github.com/thangphan205/tacacs-ng-ui/pull/1344) by [@tiangolo](https://github.com/tiangolo).
* 🔥 Simplify Traefik, remove www-redirects that add complexity. PR [#1343](https://github.com/thangphan205/tacacs-ng-ui/pull/1343) by [@tiangolo](https://github.com/tiangolo).
* 🔥 Enable support for Arm Docker images in Mac, remove old patch. PR [#1341](https://github.com/thangphan205/tacacs-ng-ui/pull/1341) by [@tiangolo](https://github.com/tiangolo).
* ♻️ Remove duplicate information in the ItemCreate model. PR [#1287](https://github.com/thangphan205/tacacs-ng-ui/pull/1287) by [@jjaakko](https://github.com/jjaakko).

### Upgrades

* ⬆️ Upgrade FastAPI. PR [#1349](https://github.com/thangphan205/tacacs-ng-ui/pull/1349) by [@tiangolo](https://github.com/tiangolo).

### Docs

* 💡 Add comments to Dockerfile with uv references. PR [#1357](https://github.com/thangphan205/tacacs-ng-ui/pull/1357) by [@tiangolo](https://github.com/tiangolo).
* 📝 Add Email Templates to `backend/README.md`. PR [#1311](https://github.com/thangphan205/tacacs-ng-ui/pull/1311) by [@alejsdev](https://github.com/alejsdev).

### Internal

* 👷 Do not sync labels as it overrides manually added labels. PR [#1307](https://github.com/thangphan205/tacacs-ng-ui/pull/1307) by [@tiangolo](https://github.com/tiangolo).
* 👷 Use uv cache on GitHub Actions. PR [#1366](https://github.com/thangphan205/tacacs-ng-ui/pull/1366) by [@tiangolo](https://github.com/tiangolo).
* 👷 Update GitHub Actions format. PR [#1363](https://github.com/thangphan205/tacacs-ng-ui/pull/1363) by [@tiangolo](https://github.com/tiangolo).
* 👷 Use `uv` for Python env to generate client. PR [#1362](https://github.com/thangphan205/tacacs-ng-ui/pull/1362) by [@tiangolo](https://github.com/tiangolo).
* 👷 Run tests from Python environment (with `uv`), not from Docker container. PR [#1361](https://github.com/thangphan205/tacacs-ng-ui/pull/1361) by [@tiangolo](https://github.com/tiangolo).
* 🔨 Update `generate-client.sh` script, make it fail on errors, fix generation. PR [#1360](https://github.com/thangphan205/tacacs-ng-ui/pull/1360) by [@tiangolo](https://github.com/tiangolo).
* 👷 Add GitHub Actions workflow to lint backend apart from tests. PR [#1358](https://github.com/thangphan205/tacacs-ng-ui/pull/1358) by [@tiangolo](https://github.com/tiangolo).
* 👷 Improve playwright CI job. PR [#1335](https://github.com/thangphan205/tacacs-ng-ui/pull/1335) by [@patrick91](https://github.com/patrick91).
* 👷 Update `issue-manager.yml`. PR [#1329](https://github.com/thangphan205/tacacs-ng-ui/pull/1329) by [@tiangolo](https://github.com/tiangolo).
* 💚 Set `include-hidden-files` to `True` when using the `upload-artifact` GH action. PR [#1327](https://github.com/thangphan205/tacacs-ng-ui/pull/1327) by [@svlandeg](https://github.com/svlandeg).
* 👷🏻 Auto-generate frontend client . PR [#1320](https://github.com/thangphan205/tacacs-ng-ui/pull/1320) by [@alejsdev](https://github.com/alejsdev).
* 🐛 Fix in `.github/labeler.yml`. PR [#1322](https://github.com/thangphan205/tacacs-ng-ui/pull/1322) by [@alejsdev](https://github.com/alejsdev).
* 👷 Update `.github/labeler.yml`. PR [#1321](https://github.com/thangphan205/tacacs-ng-ui/pull/1321) by [@alejsdev](https://github.com/alejsdev).
* 👷 Update `latest-changes` GitHub Action. PR [#1315](https://github.com/thangphan205/tacacs-ng-ui/pull/1315) by [@tiangolo](https://github.com/tiangolo).
* 👷 Update configs for labeler. PR [#1308](https://github.com/thangphan205/tacacs-ng-ui/pull/1308) by [@tiangolo](https://github.com/tiangolo).
* 👷 Update GitHub Action labeler to add only one label. PR [#1304](https://github.com/thangphan205/tacacs-ng-ui/pull/1304) by [@tiangolo](https://github.com/tiangolo).
* ⬆️ Bump axios from 1.6.2 to 1.7.4 in /frontend. PR [#1301](https://github.com/thangphan205/tacacs-ng-ui/pull/1301) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 👷 Update GitHub Action labeler dependencies. PR [#1302](https://github.com/thangphan205/tacacs-ng-ui/pull/1302) by [@tiangolo](https://github.com/tiangolo).
* 👷 Update GitHub Action labeler permissions. PR [#1300](https://github.com/thangphan205/tacacs-ng-ui/pull/1300) by [@tiangolo](https://github.com/tiangolo).
* 👷 Add GitHub Action label-checker. PR [#1299](https://github.com/thangphan205/tacacs-ng-ui/pull/1299) by [@tiangolo](https://github.com/tiangolo).
* 👷 Add GitHub Action labeler. PR [#1298](https://github.com/thangphan205/tacacs-ng-ui/pull/1298) by [@tiangolo](https://github.com/tiangolo).
* 👷 Add GitHub Action add-to-project. PR [#1297](https://github.com/thangphan205/tacacs-ng-ui/pull/1297) by [@tiangolo](https://github.com/tiangolo).
* 👷 Update issue-manager. PR [#1288](https://github.com/thangphan205/tacacs-ng-ui/pull/1288) by [@tiangolo](https://github.com/tiangolo).

## 0.7.0

Lots of new things! 🎁

* E2E tests with Playwright.
* Mailcatcher configuration, to develop and test email handling.
* Pagination.
* UUIDs for database keys.
* New user sign up.
* Support for deploying to multiple environments (staging, prod).
* Many refactors and improvements.
* Several dependency upgrades.

### Features

* ✨ Add User Settings e2e tests. PR [#1271](https://github.com/thangphan205/tacacs-ng-ui/pull/1271) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add Reset Password e2e tests. PR [#1270](https://github.com/thangphan205/tacacs-ng-ui/pull/1270) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add Sign Up e2e tests. PR [#1268](https://github.com/thangphan205/tacacs-ng-ui/pull/1268) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add Sign Up and make `OPEN_USER_REGISTRATION=True` by default. PR [#1265](https://github.com/thangphan205/tacacs-ng-ui/pull/1265) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add Login e2e tests. PR [#1264](https://github.com/thangphan205/tacacs-ng-ui/pull/1264) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add initial setup for frontend / end-to-end tests with Playwright. PR [#1261](https://github.com/thangphan205/tacacs-ng-ui/pull/1261) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add mailcatcher configuration. PR [#1244](https://github.com/thangphan205/tacacs-ng-ui/pull/1244) by [@patrick91](https://github.com/patrick91).
* ✨ Introduce pagination in items. PR [#1239](https://github.com/thangphan205/tacacs-ng-ui/pull/1239) by [@patrick91](https://github.com/patrick91).
* 🗃️ Add max_length validation for database models and input data. PR [#1233](https://github.com/thangphan205/tacacs-ng-ui/pull/1233) by [@estebanx64](https://github.com/estebanx64).
* ✨ Add TanStack React Query devtools in dev build. PR [#1217](https://github.com/thangphan205/tacacs-ng-ui/pull/1217) by [@tomerb](https://github.com/tomerb).
* ✨ Add support for deploying multiple environments (staging, production) to the same server. PR [#1128](https://github.com/thangphan205/tacacs-ng-ui/pull/1128) by [@tiangolo](https://github.com/tiangolo).
* 👷 Update CI GitHub Actions to allow running in private repos. PR [#1125](https://github.com/thangphan205/tacacs-ng-ui/pull/1125) by [@tiangolo](https://github.com/tiangolo).

### Fixes

* 🐛 Fix welcome page to show logged-in user. PR [#1218](https://github.com/thangphan205/tacacs-ng-ui/pull/1218) by [@tomerb](https://github.com/tomerb).
* 🐛 Fix local Traefik proxy network config to fix Gateway Timeouts. PR [#1184](https://github.com/thangphan205/tacacs-ng-ui/pull/1184) by [@JoelGotsch](https://github.com/JoelGotsch).
* ♻️ Fix tests when first superuser password is changed in .env. PR [#1165](https://github.com/thangphan205/tacacs-ng-ui/pull/1165) by [@billzhong](https://github.com/billzhong).
* 🐛 Fix bug when resetting password. PR [#1171](https://github.com/thangphan205/tacacs-ng-ui/pull/1171) by [@alejsdev](https://github.com/alejsdev).
* 🐛 Fix 403 when the frontend has a directory without an index.html. PR [#1094](https://github.com/thangphan205/tacacs-ng-ui/pull/1094) by [@tiangolo](https://github.com/tiangolo).

### Refactors

* 🚨 Fix Docker build warning. PR [#1283](https://github.com/thangphan205/tacacs-ng-ui/pull/1283) by [@erip](https://github.com/erip).
* ♻️ Regenerate client to use UUID instead of id integers and update frontend. PR [#1281](https://github.com/thangphan205/tacacs-ng-ui/pull/1281) by [@rehanabdul](https://github.com/rehanabdul).
* ♻️ Tweaks in frontend. PR [#1273](https://github.com/thangphan205/tacacs-ng-ui/pull/1273) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Add random password util and refactor tests. PR [#1277](https://github.com/thangphan205/tacacs-ng-ui/pull/1277) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Refactor models to use cascade delete relationships . PR [#1276](https://github.com/thangphan205/tacacs-ng-ui/pull/1276) by [@alejsdev](https://github.com/alejsdev).
* 🔥 Remove `USERS_OPEN_REGISTRATION` config, make registration enabled by default. PR [#1274](https://github.com/thangphan205/tacacs-ng-ui/pull/1274) by [@alejsdev](https://github.com/alejsdev).
* 🔧 Reuse database url from config in alembic setup. PR [#1229](https://github.com/thangphan205/tacacs-ng-ui/pull/1229) by [@patrick91](https://github.com/patrick91).
* 🔧 Update Playwright config and tests to use env variables. PR [#1266](https://github.com/thangphan205/tacacs-ng-ui/pull/1266) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Edit refactor db models to use UUID's instead of integer ID's. PR [#1259](https://github.com/thangphan205/tacacs-ng-ui/pull/1259) by [@estebanx64](https://github.com/estebanx64).
* ♻️ Update form inputs width. PR [#1263](https://github.com/thangphan205/tacacs-ng-ui/pull/1263) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Replace deprecated utcnow() with now(timezone.utc) in utils module. PR [#1247](https://github.com/thangphan205/tacacs-ng-ui/pull/1247) by [@jalvarezz13](https://github.com/jalvarezz13).
* 🎨 Format frontend. PR [#1262](https://github.com/thangphan205/tacacs-ng-ui/pull/1262) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Abstraction of specific AddModal component out of the Navbar. PR [#1246](https://github.com/thangphan205/tacacs-ng-ui/pull/1246) by [@ajbloureiro](https://github.com/ajbloureiro).
* ♻️ Update `login.tsx` to prevent error if username or password are empty. PR [#1257](https://github.com/thangphan205/tacacs-ng-ui/pull/1257) by [@jmondaud](https://github.com/jmondaud).
* ♻️ Refactor recover password. PR [#1242](https://github.com/thangphan205/tacacs-ng-ui/pull/1242) by [@alejsdev](https://github.com/alejsdev).
* 🎨 Format and lint . PR [#1243](https://github.com/thangphan205/tacacs-ng-ui/pull/1243) by [@alejsdev](https://github.com/alejsdev).
* 🎨 Run biome after OpenAPI client generation. PR [#1226](https://github.com/thangphan205/tacacs-ng-ui/pull/1226) by [@tomerb](https://github.com/tomerb).
* ♻️ Update DeleteConfirmation component to use new service. PR [#1224](https://github.com/thangphan205/tacacs-ng-ui/pull/1224) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Update client services. PR [#1223](https://github.com/thangphan205/tacacs-ng-ui/pull/1223) by [@alejsdev](https://github.com/alejsdev).
* ⚒️ Add minor frontend tweaks. PR [#1210](https://github.com/thangphan205/tacacs-ng-ui/pull/1210) by [@alejsdev](https://github.com/alejsdev).
* 🚚 Move assets to public folder. PR [#1206](https://github.com/thangphan205/tacacs-ng-ui/pull/1206) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Refactor redirect labels to simplify removing the frontend. PR [#1208](https://github.com/thangphan205/tacacs-ng-ui/pull/1208) by [@tiangolo](https://github.com/tiangolo).
* 🔒️ Refactor migrate from python-jose to PyJWT. PR [#1203](https://github.com/thangphan205/tacacs-ng-ui/pull/1203) by [@estebanx64](https://github.com/estebanx64).
* 🔥 Remove duplicated code. PR [#1185](https://github.com/thangphan205/tacacs-ng-ui/pull/1185) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Add delete_user_me endpoint and corresponding test cases. PR [#1179](https://github.com/thangphan205/tacacs-ng-ui/pull/1179) by [@alejsdev](https://github.com/alejsdev).
* ✅ Update test to add verification database records. PR [#1178](https://github.com/thangphan205/tacacs-ng-ui/pull/1178) by [@estebanx64](https://github.com/estebanx64).
* 🚸 Use `useSuspenseQuery` to fetch members and show skeleton. PR [#1174](https://github.com/thangphan205/tacacs-ng-ui/pull/1174) by [@patrick91](https://github.com/patrick91).
* 🎨 Format Utils. PR [#1173](https://github.com/thangphan205/tacacs-ng-ui/pull/1173) by [@alejsdev](https://github.com/alejsdev).
* ✨ Use suspense for items page. PR [#1167](https://github.com/thangphan205/tacacs-ng-ui/pull/1167) by [@patrick91](https://github.com/patrick91).
* 🚸 Mark login field as required. PR [#1166](https://github.com/thangphan205/tacacs-ng-ui/pull/1166) by [@patrick91](https://github.com/patrick91).
* 🚸 Improve login. PR [#1163](https://github.com/thangphan205/tacacs-ng-ui/pull/1163) by [@patrick91](https://github.com/patrick91).
* 🥅 Handle AxiosErrors in Login page. PR [#1162](https://github.com/thangphan205/tacacs-ng-ui/pull/1162) by [@patrick91](https://github.com/patrick91).
* 🎨 Format frontend. PR [#1161](https://github.com/thangphan205/tacacs-ng-ui/pull/1161) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Regenerate frontend client. PR [#1156](https://github.com/thangphan205/tacacs-ng-ui/pull/1156) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Refactor rename ModelsOut to ModelsPublic. PR [#1154](https://github.com/thangphan205/tacacs-ng-ui/pull/1154) by [@estebanx64](https://github.com/estebanx64).
* ♻️ Migrate frontend client generation from `openapi-typescript-codegen` to `@hey-api/openapi-ts`. PR [#1151](https://github.com/thangphan205/tacacs-ng-ui/pull/1151) by [@alejsdev](https://github.com/alejsdev).
* 🔥 Remove unused exports and update dependencies. PR [#1146](https://github.com/thangphan205/tacacs-ng-ui/pull/1146) by [@alejsdev](https://github.com/alejsdev).
* 🔧 Update sentry dns initialization following the environment settings. PR [#1145](https://github.com/thangphan205/tacacs-ng-ui/pull/1145) by [@estebanx64](https://github.com/estebanx64).
* ♻️ Refactor and tweaks, rename `UserCreateOpen` to `UserRegister` and others. PR [#1143](https://github.com/thangphan205/tacacs-ng-ui/pull/1143) by [@alejsdev](https://github.com/alejsdev).
* 🎨 Format imports. PR [#1140](https://github.com/thangphan205/tacacs-ng-ui/pull/1140) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Refactor and remove `React.FC`. PR [#1139](https://github.com/thangphan205/tacacs-ng-ui/pull/1139) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Add email pattern and refactor in frontend. PR [#1138](https://github.com/thangphan205/tacacs-ng-ui/pull/1138) by [@alejsdev](https://github.com/alejsdev).
* 🥅 Set up Sentry for FastAPI applications. PR [#1136](https://github.com/thangphan205/tacacs-ng-ui/pull/1136) by [@estebanx64](https://github.com/estebanx64).
* 🔥 Remove deprecated Docker Compose version key. PR [#1129](https://github.com/thangphan205/tacacs-ng-ui/pull/1129) by [@tiangolo](https://github.com/tiangolo).
* 🎨 Format with Biome . PR [#1097](https://github.com/thangphan205/tacacs-ng-ui/pull/1097) by [@alejsdev](https://github.com/alejsdev).
* 🎨 Update quote style in biome formatter. PR [#1095](https://github.com/thangphan205/tacacs-ng-ui/pull/1095) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Replace ESLint and Prettier with Biome to format and lint frontend. PR [#719](https://github.com/thangphan205/tacacs-ng-ui/pull/719) by [@santigandolfo](https://github.com/santigandolfo).
* 🎨 Replace buttons styling for variants for consistency. PR [#722](https://github.com/thangphan205/tacacs-ng-ui/pull/722) by [@alejsdev](https://github.com/alejsdev).
* 🛠️ Improve `modify-openapi-operationids.js`. PR [#720](https://github.com/thangphan205/tacacs-ng-ui/pull/720) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Replace pytest-mock with unittest.mock and remove pytest-cov. PR [#717](https://github.com/thangphan205/tacacs-ng-ui/pull/717) by [@estebanx64](https://github.com/estebanx64).
* 🛠️ Minor changes in frontend. PR [#715](https://github.com/thangphan205/tacacs-ng-ui/pull/715) by [@alejsdev](https://github.com/alejsdev).
* ♻ Update Docker image to prevent errors in M1 Macs. PR [#710](https://github.com/thangphan205/tacacs-ng-ui/pull/710) by [@dudil](https://github.com/dudil).
* ✏ Fix typo in variable names in `backend/app/api/routes/items.py` and `backend/app/api/routes/users.py`. PR [#711](https://github.com/thangphan205/tacacs-ng-ui/pull/711) by [@disrupted](https://github.com/disrupted).

### Upgrades

* ⬆️ Update SQLModel to version `>=0.0.21`. PR [#1275](https://github.com/thangphan205/tacacs-ng-ui/pull/1275) by [@alejsdev](https://github.com/alejsdev).
* ⬆️ Upgrade Traefik. PR [#1241](https://github.com/thangphan205/tacacs-ng-ui/pull/1241) by [@tiangolo](https://github.com/tiangolo).
* ⬆️ Bump requests from 2.31.0 to 2.32.0 in /backend. PR [#1211](https://github.com/thangphan205/tacacs-ng-ui/pull/1211) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆️ Bump jinja2 from 3.1.3 to 3.1.4 in /backend. PR [#1196](https://github.com/thangphan205/tacacs-ng-ui/pull/1196) by [@dependabot[bot]](https://github.com/apps/dependabot).
* Bump gunicorn from 21.2.0 to 22.0.0 in /backend. PR [#1176](https://github.com/thangphan205/tacacs-ng-ui/pull/1176) by [@dependabot[bot]](https://github.com/apps/dependabot).
* Bump idna from 3.6 to 3.7 in /backend. PR [#1168](https://github.com/thangphan205/tacacs-ng-ui/pull/1168) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 🆙 Update React Query to TanStack Query. PR [#1153](https://github.com/thangphan205/tacacs-ng-ui/pull/1153) by [@patrick91](https://github.com/patrick91).
* Bump vite from 5.0.12 to 5.0.13 in /frontend. PR [#1149](https://github.com/thangphan205/tacacs-ng-ui/pull/1149) by [@dependabot[bot]](https://github.com/apps/dependabot).
* Bump follow-redirects from 1.15.5 to 1.15.6 in /frontend. PR [#734](https://github.com/thangphan205/tacacs-ng-ui/pull/734) by [@dependabot[bot]](https://github.com/apps/dependabot).

### Docs

* 📝 Update links from tiangolo repo to fastapi org repo. PR [#1285](https://github.com/thangphan205/tacacs-ng-ui/pull/1285) by [@tiangolo](https://github.com/tiangolo).
* 📝 Add End-to-End Testing with Playwright to frontend `README.md`. PR [#1279](https://github.com/thangphan205/tacacs-ng-ui/pull/1279) by [@alejsdev](https://github.com/alejsdev).
* 📝 Update release-notes.md. PR [#1220](https://github.com/thangphan205/tacacs-ng-ui/pull/1220) by [@alejsdev](https://github.com/alejsdev).
* ✏️ Update `README.md`. PR [#1205](https://github.com/thangphan205/tacacs-ng-ui/pull/1205) by [@Craz1k0ek](https://github.com/Craz1k0ek).
* ✏️ Fix Adminer URL in `deployment.md`. PR [#1194](https://github.com/thangphan205/tacacs-ng-ui/pull/1194) by [@PhilippWu](https://github.com/PhilippWu).
* 📝 Add `Enabling Open User Registration` to backend docs. PR [#1191](https://github.com/thangphan205/tacacs-ng-ui/pull/1191) by [@alejsdev](https://github.com/alejsdev).
* 📝 Update release-notes.md. PR [#1164](https://github.com/thangphan205/tacacs-ng-ui/pull/1164) by [@alejsdev](https://github.com/alejsdev).
* 📝 Update `README.md`. PR [#716](https://github.com/thangphan205/tacacs-ng-ui/pull/716) by [@alejsdev](https://github.com/alejsdev).
* 📝 Update instructions to clone for a private repo, including updates. PR [#1127](https://github.com/thangphan205/tacacs-ng-ui/pull/1127) by [@tiangolo](https://github.com/tiangolo).
* 📝 Add docs about CI keys, LATEST_CHANGES and SMOKESHOW_AUTH_KEY. PR [#1126](https://github.com/thangphan205/tacacs-ng-ui/pull/1126) by [@tiangolo](https://github.com/tiangolo).
* ✏️ Fix file path in `backend/README.md` when not wanting to use migrations. PR [#1116](https://github.com/thangphan205/tacacs-ng-ui/pull/1116) by [@leonlowitzki](https://github.com/leonlowitzki).
* 📝 Add documentation for pre-commit and code linting. PR [#718](https://github.com/thangphan205/tacacs-ng-ui/pull/718) by [@estebanx64](https://github.com/estebanx64).
* 📝 Fix localhost URLs in `development.md`. PR [#1099](https://github.com/thangphan205/tacacs-ng-ui/pull/1099) by [@efonte](https://github.com/efonte).
* ✏ Update header titles for consistency. PR [#708](https://github.com/thangphan205/tacacs-ng-ui/pull/708) by [@codesmith-emmy](https://github.com/codesmith-emmy).
* 📝 Update `README.md`, dark mode screenshot position. PR [#706](https://github.com/thangphan205/tacacs-ng-ui/pull/706) by [@alejsdev](https://github.com/alejsdev).

### Internal

* 🔧 Update deploy workflows to exclude the main repository. PR [#1284](https://github.com/thangphan205/tacacs-ng-ui/pull/1284) by [@alejsdev](https://github.com/alejsdev).
* 👷 Update issue-manager.yml GitHub Action permissions. PR [#1278](https://github.com/thangphan205/tacacs-ng-ui/pull/1278) by [@tiangolo](https://github.com/tiangolo).
* ⬆️ Bump setuptools from 69.1.1 to 70.0.0 in /backend. PR [#1255](https://github.com/thangphan205/tacacs-ng-ui/pull/1255) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆️ Bump certifi from 2024.2.2 to 2024.7.4 in /backend. PR [#1250](https://github.com/thangphan205/tacacs-ng-ui/pull/1250) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆️ Bump urllib3 from 2.2.1 to 2.2.2 in /backend. PR [#1235](https://github.com/thangphan205/tacacs-ng-ui/pull/1235) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 🔧 Ignore `src/routeTree.gen.ts` in biome. PR [#1175](https://github.com/thangphan205/tacacs-ng-ui/pull/1175) by [@patrick91](https://github.com/patrick91).
* 👷 Update Smokeshow download artifact GitHub Action. PR [#1198](https://github.com/thangphan205/tacacs-ng-ui/pull/1198) by [@tiangolo](https://github.com/tiangolo).
* 🔧 Update Node.js version in `.nvmrc`. PR [#1192](https://github.com/thangphan205/tacacs-ng-ui/pull/1192) by [@alejsdev](https://github.com/alejsdev).
* 🔥 Remove ESLint and Prettier from pre-commit config. PR [#1096](https://github.com/thangphan205/tacacs-ng-ui/pull/1096) by [@alejsdev](https://github.com/alejsdev).
* 🔧 Update mypy config to ignore .venv directories. PR [#1155](https://github.com/thangphan205/tacacs-ng-ui/pull/1155) by [@tiangolo](https://github.com/tiangolo).
* 🚨 Enable `ARG001` to prevent unused arguments. PR [#1152](https://github.com/thangphan205/tacacs-ng-ui/pull/1152) by [@patrick91](https://github.com/patrick91).
* 🔥 Remove isort configuration, since we use Ruff now. PR [#1144](https://github.com/thangphan205/tacacs-ng-ui/pull/1144) by [@patrick91](https://github.com/patrick91).
* 🔧 Update pre-commit config to exclude generated client folder. PR [#1150](https://github.com/thangphan205/tacacs-ng-ui/pull/1150) by [@alejsdev](https://github.com/alejsdev).
* 🔧 Change `.nvmrc` format. PR [#1148](https://github.com/thangphan205/tacacs-ng-ui/pull/1148) by [@patrick91](https://github.com/patrick91).
* 🎨 Ignore alembic from ruff lint and format. PR [#1131](https://github.com/thangphan205/tacacs-ng-ui/pull/1131) by [@estebanx64](https://github.com/estebanx64).
* 🔧 Add GitHub templates for discussions and issues, and security policy. PR [#1105](https://github.com/thangphan205/tacacs-ng-ui/pull/1105) by [@alejsdev](https://github.com/alejsdev).
* ⬆ Bump dawidd6/action-download-artifact from 3.1.2 to 3.1.4. PR [#1103](https://github.com/thangphan205/tacacs-ng-ui/pull/1103) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 🔧 Add Biome to pre-commit config. PR [#1098](https://github.com/thangphan205/tacacs-ng-ui/pull/1098) by [@alejsdev](https://github.com/alejsdev).
* 🔥 Delete leftover celery file. PR [#727](https://github.com/thangphan205/tacacs-ng-ui/pull/727) by [@dr-neptune](https://github.com/dr-neptune).
* ⚙️ Update pre-commit config with Prettier and ESLint. PR [#714](https://github.com/thangphan205/tacacs-ng-ui/pull/714) by [@alejsdev](https://github.com/alejsdev).

## 0.6.0

Latest FastAPI, Pydantic, SQLModel 🚀

Brand new frontend with React, TS, Vite, Chakra UI, TanStack Query/Router, generated client/SDK 🎨

CI/CD - GitHub Actions 🤖

Test cov > 90% ✅

### Features

* ✨ Adopt SQLModel, create models, start using it. PR [#559](https://github.com/thangphan205/tacacs-ng-ui/pull/559) by [@tiangolo](https://github.com/tiangolo).
* ✨ Upgrade items router with new SQLModel models, simplified logic, and new FastAPI Annotated dependencies. PR [#560](https://github.com/thangphan205/tacacs-ng-ui/pull/560) by [@tiangolo](https://github.com/tiangolo).
* ✨ Migrate from pgAdmin to Adminer. PR [#692](https://github.com/thangphan205/tacacs-ng-ui/pull/692) by [@tiangolo](https://github.com/tiangolo).
* ✨ Add support for setting `POSTGRES_PORT`. PR [#333](https://github.com/thangphan205/tacacs-ng-ui/pull/333) by [@uepoch](https://github.com/uepoch).
* ⬆ Upgrade Flower version and command. PR [#447](https://github.com/thangphan205/tacacs-ng-ui/pull/447) by [@maurob](https://github.com/maurob).
* 🎨 Improve styles. PR [#673](https://github.com/thangphan205/tacacs-ng-ui/pull/673) by [@alejsdev](https://github.com/alejsdev).
* 🎨 Update theme. PR [#666](https://github.com/thangphan205/tacacs-ng-ui/pull/666) by [@alejsdev](https://github.com/alejsdev).
* 👷 Add continuous deployment and refactors needed for it. PR [#667](https://github.com/thangphan205/tacacs-ng-ui/pull/667) by [@tiangolo](https://github.com/tiangolo).
* ✨ Create endpoint to show password recovery email content and update email template. PR [#664](https://github.com/thangphan205/tacacs-ng-ui/pull/664) by [@alejsdev](https://github.com/alejsdev).
* 🎨 Format with Prettier. PR [#646](https://github.com/thangphan205/tacacs-ng-ui/pull/646) by [@alejsdev](https://github.com/alejsdev).
* ✅ Add tests to raise coverage to at least 90% and fix recover password logic. PR [#632](https://github.com/thangphan205/tacacs-ng-ui/pull/632) by [@estebanx64](https://github.com/estebanx64).
* ⚙️ Add Prettier and ESLint config with pre-commit. PR [#640](https://github.com/thangphan205/tacacs-ng-ui/pull/640) by [@alejsdev](https://github.com/alejsdev).
* 👷 Add coverage with Smokeshow to CI and badge. PR [#638](https://github.com/thangphan205/tacacs-ng-ui/pull/638) by [@estebanx64](https://github.com/estebanx64).
* ✨ Migrate to TanStack Query (React Query) and TanStack Router. PR [#637](https://github.com/thangphan205/tacacs-ng-ui/pull/637) by [@alejsdev](https://github.com/alejsdev).
* ✅ Add setup and teardown database for tests. PR [#626](https://github.com/thangphan205/tacacs-ng-ui/pull/626) by [@estebanx64](https://github.com/estebanx64).
* ✨ Update new-frontend client. PR [#625](https://github.com/thangphan205/tacacs-ng-ui/pull/625) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add password reset functionality. PR [#624](https://github.com/thangphan205/tacacs-ng-ui/pull/624) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add private/public routing. PR [#621](https://github.com/thangphan205/tacacs-ng-ui/pull/621) by [@alejsdev](https://github.com/alejsdev).
* 🔧 Add VS Code debug configs. PR [#620](https://github.com/thangphan205/tacacs-ng-ui/pull/620) by [@tiangolo](https://github.com/tiangolo).
* ✨ Add `Not Found` page. PR [#595](https://github.com/thangphan205/tacacs-ng-ui/pull/595) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add new pages, components, panels, modals, and theme; refactor and improvements in existing components. PR [#593](https://github.com/thangphan205/tacacs-ng-ui/pull/593) by [@alejsdev](https://github.com/alejsdev).
* ✨ Support delete own account and other tweaks. PR [#614](https://github.com/thangphan205/tacacs-ng-ui/pull/614) by [@alejsdev](https://github.com/alejsdev).
* ✨ Restructure folders, allow editing of users/items, and implement other refactors and improvements. PR [#603](https://github.com/thangphan205/tacacs-ng-ui/pull/603) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add Copier, migrate from Cookiecutter, in a way that supports using the project as is, forking or cloning it. PR [#612](https://github.com/thangphan205/tacacs-ng-ui/pull/612) by [@tiangolo](https://github.com/tiangolo).
* ➕ Replace black, isort, flake8, autoflake with ruff and upgrade mypy. PR [#610](https://github.com/thangphan205/tacacs-ng-ui/pull/610) by [@tiangolo](https://github.com/tiangolo).
* ♻ Refactor items and services endpoints to return count and data, and add CI tests. PR [#599](https://github.com/thangphan205/tacacs-ng-ui/pull/599) by [@estebanx64](https://github.com/estebanx64).
* ✨ Add support for updating items and upgrade SQLModel to 0.0.16 (which supports model object updates). PR [#601](https://github.com/thangphan205/tacacs-ng-ui/pull/601) by [@tiangolo](https://github.com/tiangolo).
* ✨ Add dark mode to new-frontend and conditional sidebar items. PR [#600](https://github.com/thangphan205/tacacs-ng-ui/pull/600) by [@alejsdev](https://github.com/alejsdev).
* ✨ Migrate to RouterProvider and other refactors . PR [#598](https://github.com/thangphan205/tacacs-ng-ui/pull/598) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add delete_user; refactor delete_item. PR [#594](https://github.com/thangphan205/tacacs-ng-ui/pull/594) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add state store to new frontend. PR [#592](https://github.com/thangphan205/tacacs-ng-ui/pull/592) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add form validation to Admin, Items and Login. PR [#616](https://github.com/thangphan205/tacacs-ng-ui/pull/616) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add Sidebar to new frontend. PR [#587](https://github.com/thangphan205/tacacs-ng-ui/pull/587) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add Login to new frontend. PR [#585](https://github.com/thangphan205/tacacs-ng-ui/pull/585) by [@alejsdev](https://github.com/alejsdev).
* ✨ Include schemas in generated frontend client. PR [#584](https://github.com/thangphan205/tacacs-ng-ui/pull/584) by [@alejsdev](https://github.com/alejsdev).
* ✨ Regenerate frontend client with recent changes. PR [#575](https://github.com/thangphan205/tacacs-ng-ui/pull/575) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Refactor API in `utils.py`. PR [#573](https://github.com/thangphan205/tacacs-ng-ui/pull/573) by [@alejsdev](https://github.com/alejsdev).
* ✨ Update code for login API. PR [#571](https://github.com/thangphan205/tacacs-ng-ui/pull/571) by [@tiangolo](https://github.com/tiangolo).
* ✨ Add client in frontend and client generation. PR [#569](https://github.com/thangphan205/tacacs-ng-ui/pull/569) by [@alejsdev](https://github.com/alejsdev).
* 🐳 Set up Docker config for new-frontend. PR [#564](https://github.com/thangphan205/tacacs-ng-ui/pull/564) by [@alejsdev](https://github.com/alejsdev).
* ✨ Set up new frontend with Vite, TypeScript and React. PR [#563](https://github.com/thangphan205/tacacs-ng-ui/pull/563) by [@alejsdev](https://github.com/alejsdev).
* 📌 Add NodeJS version management and instructions. PR [#551](https://github.com/thangphan205/tacacs-ng-ui/pull/551) by [@alejsdev](https://github.com/alejsdev).
* Add consistent errors for env vars not set. PR [#200](https://github.com/thangphan205/tacacs-ng-ui/pull/200).
* Upgrade Traefik to version 2, keeping in sync with DockerSwarm.rocks. PR [#199](https://github.com/thangphan205/tacacs-ng-ui/pull/199).
* Run tests with `TestClient`. PR [#160](https://github.com/thangphan205/tacacs-ng-ui/pull/160).

### Fixes

* 🐛 Fix copier to handle string vars with spaces in quotes. PR [#631](https://github.com/thangphan205/tacacs-ng-ui/pull/631) by [@estebanx64](https://github.com/estebanx64).
* 🐛 Fix allowing a user to update the email to the same email they already have. PR [#696](https://github.com/thangphan205/tacacs-ng-ui/pull/696) by [@alejsdev](https://github.com/alejsdev).
* 🐛 Set up Sentry only when used. PR [#671](https://github.com/thangphan205/tacacs-ng-ui/pull/671) by [@tiangolo](https://github.com/tiangolo).
* 🔥 Remove unnecessary validation. PR [#662](https://github.com/thangphan205/tacacs-ng-ui/pull/662) by [@alejsdev](https://github.com/alejsdev).
* 🐛 Fix bug when editing own user. PR [#651](https://github.com/thangphan205/tacacs-ng-ui/pull/651) by [@alejsdev](https://github.com/alejsdev).
* 🐛  Add `onClose` to `SidebarItems`. PR [#589](https://github.com/thangphan205/tacacs-ng-ui/pull/589) by [@alejsdev](https://github.com/alejsdev).
* 🐛 Fix positional argument bug in `init_db.py`. PR [#562](https://github.com/thangphan205/tacacs-ng-ui/pull/562) by [@alejsdev](https://github.com/alejsdev).
* 📌 Fix flower Docker image, pin version. PR [#396](https://github.com/thangphan205/tacacs-ng-ui/pull/396) by [@sanggusti](https://github.com/sanggusti).
* 🐛 Fix Celery worker command. PR [#443](https://github.com/thangphan205/tacacs-ng-ui/pull/443) by [@bechtold](https://github.com/bechtold).
* 🐛 Fix Poetry installation in Dockerfile and upgrade Python version and packages to fix Docker build. PR [#480](https://github.com/thangphan205/tacacs-ng-ui/pull/480) by [@little7Li](https://github.com/little7Li).

### Refactors

* 🔧 Add missing dotenv variables. PR [#554](https://github.com/thangphan205/tacacs-ng-ui/pull/554) by [@tiangolo](https://github.com/tiangolo).
* ⏪ Revert "⚙️ Add Prettier and ESLint config with pre-commit". PR [#644](https://github.com/thangphan205/tacacs-ng-ui/pull/644) by [@alejsdev](https://github.com/alejsdev).
* 🙈 Add .prettierignore and include client folder. PR [#648](https://github.com/thangphan205/tacacs-ng-ui/pull/648) by [@alejsdev](https://github.com/alejsdev).
* 🏷️ Add mypy to the GitHub Action for tests and fixed types in the whole project. PR [#655](https://github.com/thangphan205/tacacs-ng-ui/pull/655) by [@estebanx64](https://github.com/estebanx64).
* 🔒️ Ensure the default values of "changethis" are not deployed. PR [#698](https://github.com/thangphan205/tacacs-ng-ui/pull/698) by [@tiangolo](https://github.com/tiangolo).
* ◀ Revert "📸 Rename Dashboard to Home and update screenshots". PR [#697](https://github.com/thangphan205/tacacs-ng-ui/pull/697) by [@alejsdev](https://github.com/alejsdev).
* 📸 Rename Dashboard to Home and update screenshots. PR [#693](https://github.com/thangphan205/tacacs-ng-ui/pull/693) by [@alejsdev](https://github.com/alejsdev).
* 🐛 Fixed items count when retrieving data for all items by user. PR [#695](https://github.com/thangphan205/tacacs-ng-ui/pull/695) by [@estebanx64](https://github.com/estebanx64).
* 🔥 Remove Celery and Flower, they are currently not used nor recommended. PR [#694](https://github.com/thangphan205/tacacs-ng-ui/pull/694) by [@tiangolo](https://github.com/tiangolo).
* ✅ Add test for deleting user without privileges. PR [#690](https://github.com/thangphan205/tacacs-ng-ui/pull/690) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Refactor user update. PR [#689](https://github.com/thangphan205/tacacs-ng-ui/pull/689) by [@alejsdev](https://github.com/alejsdev).
* 📌 Add Poetry lock to git. PR [#685](https://github.com/thangphan205/tacacs-ng-ui/pull/685) by [@tiangolo](https://github.com/tiangolo).
* 🎨 Adjust color and spacing. PR [#684](https://github.com/thangphan205/tacacs-ng-ui/pull/684) by [@alejsdev](https://github.com/alejsdev).
* 👷 Avoid creating unnecessary *.pyc files with PYTHONDONTWRITEBYTECODE=1. PR [#677](https://github.com/thangphan205/tacacs-ng-ui/pull/677) by [@estebanx64](https://github.com/estebanx64).
* 🔧 Add `SMTP_SSL` option for older SMTP servers. PR [#365](https://github.com/thangphan205/tacacs-ng-ui/pull/365) by [@Metrea](https://github.com/Metrea).
* ♻️ Refactor logic to allow running pytest tests locally. PR [#683](https://github.com/thangphan205/tacacs-ng-ui/pull/683) by [@tiangolo](https://github.com/tiangolo).
* ♻ Update error messages. PR [#417](https://github.com/thangphan205/tacacs-ng-ui/pull/417) by [@qu3vipon](https://github.com/qu3vipon).
* 🔧 Add a default Flower password. PR [#682](https://github.com/thangphan205/tacacs-ng-ui/pull/682) by [@tiangolo](https://github.com/tiangolo).
* 🔧 Update VS Code debug config. PR [#676](https://github.com/thangphan205/tacacs-ng-ui/pull/676) by [@tiangolo](https://github.com/tiangolo).
* ♻️ Refactor code structure for tests. PR [#674](https://github.com/thangphan205/tacacs-ng-ui/pull/674) by [@tiangolo](https://github.com/tiangolo).
* 🔧 Set TanStack Router devtools only in dev mode. PR [#668](https://github.com/thangphan205/tacacs-ng-ui/pull/668) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Refactor email logic to allow re-using util functions for testing and development. PR [#663](https://github.com/thangphan205/tacacs-ng-ui/pull/663) by [@tiangolo](https://github.com/tiangolo).
* 💬 Improve Delete Account description and confirmation. PR [#661](https://github.com/thangphan205/tacacs-ng-ui/pull/661) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Refactor email templates. PR [#659](https://github.com/thangphan205/tacacs-ng-ui/pull/659) by [@alejsdev](https://github.com/alejsdev).
* 📝 Update deployment files and docs. PR [#660](https://github.com/thangphan205/tacacs-ng-ui/pull/660) by [@tiangolo](https://github.com/tiangolo).
* 🔥 Remove unused schemas. PR [#656](https://github.com/thangphan205/tacacs-ng-ui/pull/656) by [@alejsdev](https://github.com/alejsdev).
* 🔥 Remove old frontend. PR [#649](https://github.com/thangphan205/tacacs-ng-ui/pull/649) by [@tiangolo](https://github.com/tiangolo).
* ♻ Move project source files to top level from src, update Sentry dependency. PR [#630](https://github.com/thangphan205/tacacs-ng-ui/pull/630) by [@estebanx64](https://github.com/estebanx64).
* ♻ Refactor Python folder tree. PR [#629](https://github.com/thangphan205/tacacs-ng-ui/pull/629) by [@estebanx64](https://github.com/estebanx64).
* ♻️ Refactor old CRUD utils and tests. PR [#622](https://github.com/thangphan205/tacacs-ng-ui/pull/622) by [@alejsdev](https://github.com/alejsdev).
* 🔧 Update .env to allow local debug for the backend. PR [#618](https://github.com/thangphan205/tacacs-ng-ui/pull/618) by [@tiangolo](https://github.com/tiangolo).
* ♻️ Refactor and update CORS, remove trailing slash from new Pydantic v2. PR [#617](https://github.com/thangphan205/tacacs-ng-ui/pull/617) by [@tiangolo](https://github.com/tiangolo).
* 🎨 Format files with pre-commit and Ruff. PR [#611](https://github.com/thangphan205/tacacs-ng-ui/pull/611) by [@tiangolo](https://github.com/tiangolo).
* 🚚 Refactor and simplify backend file structure. PR [#609](https://github.com/thangphan205/tacacs-ng-ui/pull/609) by [@tiangolo](https://github.com/tiangolo).
* 🔥 Clean up old files no longer relevant. PR [#608](https://github.com/thangphan205/tacacs-ng-ui/pull/608) by [@tiangolo](https://github.com/tiangolo).
* ♻ Re-structure Docker Compose files, discard Docker Swarm specific logic. PR [#607](https://github.com/thangphan205/tacacs-ng-ui/pull/607) by [@tiangolo](https://github.com/tiangolo).
* ♻️ Refactor update endpoints and regenerate client for new-frontend. PR [#602](https://github.com/thangphan205/tacacs-ng-ui/pull/602) by [@alejsdev](https://github.com/alejsdev).
* ✨ Add Layout to App. PR [#588](https://github.com/thangphan205/tacacs-ng-ui/pull/588) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Re-enable user update path operations for frontend client generation. PR [#574](https://github.com/thangphan205/tacacs-ng-ui/pull/574) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Remove type ignores and add `response_model`. PR [#572](https://github.com/thangphan205/tacacs-ng-ui/pull/572) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Refactor Users API and dependencies. PR [#561](https://github.com/thangphan205/tacacs-ng-ui/pull/561) by [@alejsdev](https://github.com/alejsdev).
* ♻️ Refactor frontend Docker build setup, use plain NodeJS, use custom Nginx config, fix build for old Vue. PR [#555](https://github.com/thangphan205/tacacs-ng-ui/pull/555) by [@tiangolo](https://github.com/tiangolo).
* ♻️ Refactor project generation, discard cookiecutter, use plain git/clone/fork. PR [#553](https://github.com/thangphan205/tacacs-ng-ui/pull/553) by [@tiangolo](https://github.com/tiangolo).
* Refactor backend:
    * Simplify configs for tools and format to better support editor integration.
    * Add mypy configurations and plugins.
    * Add types to all the codebase.
    * Update types for SQLAlchemy models with plugin.
    * Update and refactor CRUD utils.
    * Refactor DB sessions to use dependencies with `yield`.
    * Refactor dependencies, security, CRUD, models, schemas, etc. To simplify code and improve autocompletion.
    * Change from PyJWT to Python-JOSE as it supports additional use cases.
    * Fix JWT tokens using user email/ID as the subject in `sub`.
    * PR [#158](https://github.com/thangphan205/tacacs-ng-ui/pull/158).
* Simplify `docker-compose.*.yml` files, refactor deployment to reduce config files. PR [#153](https://github.com/thangphan205/tacacs-ng-ui/pull/153).
* Simplify env var files, merge to a single `.env` file. PR [#151](https://github.com/thangphan205/tacacs-ng-ui/pull/151).

### Upgrades

* 📌 Upgrade Poetry lock dependencies. PR [#702](https://github.com/thangphan205/tacacs-ng-ui/pull/702) by [@tiangolo](https://github.com/tiangolo).
* ⬆️ Upgrade Python version and dependencies. PR [#558](https://github.com/thangphan205/tacacs-ng-ui/pull/558) by [@tiangolo](https://github.com/tiangolo).
* ⬆ Bump tiangolo/issue-manager from 0.2.0 to 0.5.0. PR [#591](https://github.com/thangphan205/tacacs-ng-ui/pull/591) by [@dependabot[bot]](https://github.com/apps/dependabot).
* Bump follow-redirects from 1.15.3 to 1.15.5 in /frontend. PR [#654](https://github.com/thangphan205/tacacs-ng-ui/pull/654) by [@dependabot[bot]](https://github.com/apps/dependabot).
* Bump vite from 5.0.4 to 5.0.12 in /frontend. PR [#653](https://github.com/thangphan205/tacacs-ng-ui/pull/653) by [@dependabot[bot]](https://github.com/apps/dependabot).
* Bump fastapi from 0.104.1 to 0.109.1 in /backend. PR [#687](https://github.com/thangphan205/tacacs-ng-ui/pull/687) by [@dependabot[bot]](https://github.com/apps/dependabot).
* Bump python-multipart from 0.0.6 to 0.0.7 in /backend. PR [#686](https://github.com/thangphan205/tacacs-ng-ui/pull/686) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Add `uvicorn[standard]` to include `watchgod` and `uvloop`. PR [#438](https://github.com/thangphan205/tacacs-ng-ui/pull/438) by [@alonme](https://github.com/alonme).
* ⬆ Upgrade code to support pydantic V2. PR [#615](https://github.com/thangphan205/tacacs-ng-ui/pull/615) by [@estebanx64](https://github.com/estebanx64).

### Docs

* 🦇 Add dark mode to `README.md`. PR [#703](https://github.com/thangphan205/tacacs-ng-ui/pull/703) by [@alejsdev](https://github.com/alejsdev).
* 🍱 Update GitHub image. PR [#701](https://github.com/thangphan205/tacacs-ng-ui/pull/701) by [@tiangolo](https://github.com/tiangolo).
* 🍱 Add GitHub image. PR [#700](https://github.com/thangphan205/tacacs-ng-ui/pull/700) by [@tiangolo](https://github.com/tiangolo).
* 🚚 Rename project to Full Stack FastAPI Template. PR [#699](https://github.com/thangphan205/tacacs-ng-ui/pull/699) by [@tiangolo](https://github.com/tiangolo).
* 📝 Update `README.md`. PR [#691](https://github.com/thangphan205/tacacs-ng-ui/pull/691) by [@alejsdev](https://github.com/alejsdev).
* ✏ Fix typo in `development.md`. PR [#309](https://github.com/thangphan205/tacacs-ng-ui/pull/309) by [@graue70](https://github.com/graue70).
* 📝 Add docs for wildcard domains. PR [#681](https://github.com/thangphan205/tacacs-ng-ui/pull/681) by [@tiangolo](https://github.com/tiangolo).
* 📝 Add the required GitHub Actions secrets to docs. PR [#679](https://github.com/thangphan205/tacacs-ng-ui/pull/679) by [@tiangolo](https://github.com/tiangolo).
* 📝 Update `README.md` and `deployment.md`. PR [#678](https://github.com/thangphan205/tacacs-ng-ui/pull/678) by [@alejsdev](https://github.com/alejsdev).
* 📝 Update frontend `README.md`. PR [#675](https://github.com/thangphan205/tacacs-ng-ui/pull/675) by [@alejsdev](https://github.com/alejsdev).
* 📝 Update deployment docs to use a different directory for traefik-public. PR [#670](https://github.com/thangphan205/tacacs-ng-ui/pull/670) by [@tiangolo](https://github.com/tiangolo).
* 📸 Add new screenshots . PR [#657](https://github.com/thangphan205/tacacs-ng-ui/pull/657) by [@alejsdev](https://github.com/alejsdev).
* 📝 Refactor README into separate README.md files for backend, frontend, deployment, development. PR [#639](https://github.com/thangphan205/tacacs-ng-ui/pull/639) by [@tiangolo](https://github.com/tiangolo).
* 📝 Update README. PR [#628](https://github.com/thangphan205/tacacs-ng-ui/pull/628) by [@tiangolo](https://github.com/tiangolo).
* 👷 Update GitHub Action latest-changes and move release notes to independent file. PR [#619](https://github.com/thangphan205/tacacs-ng-ui/pull/619) by [@tiangolo](https://github.com/tiangolo).
* 📝 Update internal README and referred files. PR [#613](https://github.com/thangphan205/tacacs-ng-ui/pull/613) by [@tiangolo](https://github.com/tiangolo).
* 📝 Update README with in construction notice. PR [#552](https://github.com/thangphan205/tacacs-ng-ui/pull/552) by [@tiangolo](https://github.com/tiangolo).
* Add docs about reporting test coverage in HTML. PR [#161](https://github.com/thangphan205/tacacs-ng-ui/pull/161).
* Add docs about removing the frontend, for an API-only app. PR [#156](https://github.com/thangphan205/tacacs-ng-ui/pull/156).

### Internal

* 👷 Add Lint to GitHub Actions outside of tests. PR [#688](https://github.com/thangphan205/tacacs-ng-ui/pull/688) by [@tiangolo](https://github.com/tiangolo).
* ⬆ Bump dawidd6/action-download-artifact from 2.28.0 to 3.1.2. PR [#643](https://github.com/thangphan205/tacacs-ng-ui/pull/643) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump actions/upload-artifact from 3 to 4. PR [#642](https://github.com/thangphan205/tacacs-ng-ui/pull/642) by [@dependabot[bot]](https://github.com/apps/dependabot).
* ⬆ Bump actions/setup-python from 4 to 5. PR [#641](https://github.com/thangphan205/tacacs-ng-ui/pull/641) by [@dependabot[bot]](https://github.com/apps/dependabot).
* 👷 Tweak test GitHub Action names. PR [#672](https://github.com/thangphan205/tacacs-ng-ui/pull/672) by [@tiangolo](https://github.com/tiangolo).
* 🔧 Add `.gitattributes` file to ensure LF endings for `.sh` files. PR [#658](https://github.com/thangphan205/tacacs-ng-ui/pull/658) by [@estebanx64](https://github.com/estebanx64).
* 🚚 Move new-frontend to frontend. PR [#652](https://github.com/thangphan205/tacacs-ng-ui/pull/652) by [@alejsdev](https://github.com/alejsdev).
* 🔧 Add script for ESLint. PR [#650](https://github.com/thangphan205/tacacs-ng-ui/pull/650) by [@alejsdev](https://github.com/alejsdev).
* ⚙️ Add Prettier config. PR [#647](https://github.com/thangphan205/tacacs-ng-ui/pull/647) by [@alejsdev](https://github.com/alejsdev).
* 🔧 Update pre-commit config. PR [#645](https://github.com/thangphan205/tacacs-ng-ui/pull/645) by [@alejsdev](https://github.com/alejsdev).
* 👷 Add dependabot. PR [#547](https://github.com/thangphan205/tacacs-ng-ui/pull/547) by [@tiangolo](https://github.com/tiangolo).
* 👷 Fix latest-changes GitHub Action token, strike 2. PR [#546](https://github.com/thangphan205/tacacs-ng-ui/pull/546) by [@tiangolo](https://github.com/tiangolo).
* 👷 Fix latest-changes GitHub Action token config. PR [#545](https://github.com/thangphan205/tacacs-ng-ui/pull/545) by [@tiangolo](https://github.com/tiangolo).
* 👷 Add latest-changes GitHub Action. PR [#544](https://github.com/thangphan205/tacacs-ng-ui/pull/544) by [@tiangolo](https://github.com/tiangolo).
* Update issue-manager. PR [#211](https://github.com/thangphan205/tacacs-ng-ui/pull/211).
* Add [GitHub Sponsors](https://github.com/sponsors/tiangolo) button. PR [#201](https://github.com/thangphan205/tacacs-ng-ui/pull/201).
* Simplify scripts and development, update docs and configs. PR [#155](https://github.com/thangphan205/tacacs-ng-ui/pull/155).

## 0.5.0

* Make the Traefik public network a fixed default of `traefik-public` as done in DockerSwarm.rocks, to simplify development and iteration of the project generator. PR [#150](https://github.com/thangphan205/tacacs-ng-ui/pull/150).
* Update to PostgreSQL 12. PR [#148](https://github.com/thangphan205/tacacs-ng-ui/pull/148). by [@RCheese](https://github.com/RCheese).
* Use Poetry for package management. Initial PR [#144](https://github.com/thangphan205/tacacs-ng-ui/pull/144) by [@RCheese](https://github.com/RCheese).
* Fix Windows line endings for shell scripts after project generation with Cookiecutter hooks. PR [#149](https://github.com/thangphan205/tacacs-ng-ui/pull/149).
* Upgrade Vue CLI to version 4. PR [#120](https://github.com/thangphan205/tacacs-ng-ui/pull/120) by [@br3ndonland](https://github.com/br3ndonland).
* Remove duplicate `login` tag. PR [#135](https://github.com/thangphan205/tacacs-ng-ui/pull/135) by [@Nonameentered](https://github.com/Nonameentered).
* Fix showing email in dashboard when there's no user's full name. PR [#129](https://github.com/thangphan205/tacacs-ng-ui/pull/129) by [@rlonka](https://github.com/rlonka).
* Format code with Black and Flake8. PR [#121](https://github.com/thangphan205/tacacs-ng-ui/pull/121) by [@br3ndonland](https://github.com/br3ndonland).
* Simplify SQLAlchemy Base class. PR [#117](https://github.com/thangphan205/tacacs-ng-ui/pull/117) by [@airibarne](https://github.com/airibarne).
* Update CRUD utils for users, handling password hashing. PR [#106](https://github.com/thangphan205/tacacs-ng-ui/pull/106) by [@mocsar](https://github.com/mocsar).
* Use `.` instead of `source` for interoperability. PR [#98](https://github.com/thangphan205/tacacs-ng-ui/pull/98) by [@gucharbon](https://github.com/gucharbon).
* Use Pydantic's `BaseSettings` for settings/configs and env vars. PR [#87](https://github.com/thangphan205/tacacs-ng-ui/pull/87) by [@StephenBrown2](https://github.com/StephenBrown2).
* Remove `package-lock.json` to let everyone lock their own versions (depending on OS, etc).
* Simplify Traefik service labels PR [#139](https://github.com/thangphan205/tacacs-ng-ui/pull/139).
* Add email validation. PR [#40](https://github.com/thangphan205/tacacs-ng-ui/pull/40) by [@kedod](https://github.com/kedod).
* Fix typo in README. PR [#83](https://github.com/thangphan205/tacacs-ng-ui/pull/83) by [@ashears](https://github.com/ashears).
* Fix typo in README. PR [#80](https://github.com/thangphan205/tacacs-ng-ui/pull/80) by [@abjoker](https://github.com/abjoker).
* Fix function name `read_item` and response code. PR [#74](https://github.com/thangphan205/tacacs-ng-ui/pull/74) by [@jcaguirre89](https://github.com/jcaguirre89).
* Fix typo in comment. PR [#70](https://github.com/thangphan205/tacacs-ng-ui/pull/70) by [@daniel-butler](https://github.com/daniel-butler).
* Fix Flower Docker configuration. PR [#37](https://github.com/thangphan205/tacacs-ng-ui/pull/37) by [@dmontagu](https://github.com/dmontagu).
* Add new CRUD utils based on DB and Pydantic models. Initial PR [#23](https://github.com/thangphan205/tacacs-ng-ui/pull/23) by [@ebreton](https://github.com/ebreton).
* Add normal user testing Pytest fixture. PR [#20](https://github.com/thangphan205/tacacs-ng-ui/pull/20) by [@ebreton](https://github.com/ebreton).

## 0.4.0

* Fix security on resetting a password. Receive token as body, not query. PR [#34](https://github.com/thangphan205/tacacs-ng-ui/pull/34).

* Fix security on resetting a password. Receive it as body, not query. PR [#33](https://github.com/thangphan205/tacacs-ng-ui/pull/33) by [@dmontagu](https://github.com/dmontagu).

* Fix SQLAlchemy class lookup on initialization. PR [#29](https://github.com/thangphan205/tacacs-ng-ui/pull/29) by [@ebreton](https://github.com/ebreton).

* Fix SQLAlchemy operation errors on database restart. PR [#32](https://github.com/thangphan205/tacacs-ng-ui/pull/32) by [@ebreton](https://github.com/ebreton).

* Fix locations of scripts in generated README. PR [#19](https://github.com/thangphan205/tacacs-ng-ui/pull/19) by [@ebreton](https://github.com/ebreton).

* Forward arguments from script to `pytest` inside container. PR [#17](https://github.com/thangphan205/tacacs-ng-ui/pull/17) by [@ebreton](https://github.com/ebreton).

* Update development scripts.

* Read Alembic configs from env vars. PR <a href="https://github.com/thangphan205/tacacs-ng-ui/pull/9" target="_blank">#9</a> by <a href="https://github.com/ebreton" target="_blank">@ebreton</a>.

* Create DB Item objects from all Pydantic model's fields.

* Update Jupyter Lab installation and util script/environment variable for local development.

## 0.3.0

* PR <a href="https://github.com/thangphan205/tacacs-ng-ui/pull/14" target="_blank">#14</a>:
    * Update CRUD utils to use types better.
    * Simplify Pydantic model names, from `UserInCreate` to `UserCreate`, etc.
    * Upgrade packages.
    * Add new generic "Items" models, crud utils, endpoints, and tests. To facilitate re-using them to create new functionality. As they are simple and generic (not like Users), it's easier to copy-paste and adapt them to each use case.
    * Update endpoints/*path operations* to simplify code and use new utilities, prefix and tags in `include_router`.
    * Update testing utils.
    * Update linting rules, relax vulture to reduce false positives.
    * Update migrations to include new Items.
    * Update project README.md with tips about how to start with backend.

* Upgrade Python to 3.7 as Celery is now compatible too. PR <a href="https://github.com/thangphan205/tacacs-ng-ui/pull/10" target="_blank">#10</a> by <a href="https://github.com/ebreton" target="_blank">@ebreton</a>.

## 0.2.2

* Fix frontend hijacking /docs in development. Using latest https://github.com/tiangolo/node-frontend with custom Nginx configs in frontend. <a href="https://github.com/thangphan205/tacacs-ng-ui/pull/6" target="_blank">PR #6</a>.

## 0.2.1

* Fix documentation for *path operation* to get user by ID. <a href="https://github.com/thangphan205/tacacs-ng-ui/pull/4" target="_blank">PR #4</a> by <a href="https://github.com/mpclarkson" target="_blank">@mpclarkson</a> in FastAPI.

* Set `/start-reload.sh` as a command override for development by default.

* Update generated README.

## 0.2.0

**<a href="https://github.com/thangphan205/tacacs-ng-ui/pull/2" target="_blank">PR #2</a>**:

* Simplify and update backend `Dockerfile`s.
* Refactor and simplify backend code, improve naming, imports, modules and "namespaces".
* Improve and simplify Vuex integration with TypeScript accessors.
* Standardize frontend components layout, buttons order, etc.
* Add local development scripts (to develop this project generator itself).
* Add logs to startup modules to detect errors early.
* Improve FastAPI dependency utilities, to simplify and reduce code (to require a superuser).

## 0.1.2

* Fix path operation to update self-user, set parameters as body payload.

## 0.1.1

Several bug fixes since initial publication, including:

* Order of path operations for users.
* Frontend sending login data in the correct format.
* Add https://localhost variants to CORS.
