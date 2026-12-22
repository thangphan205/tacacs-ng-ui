"""MCP resources and prompts.

The syntax reference is the highest-leverage item here: without it a model
reliably emits tac_plus (v4) syntax or invents directives that tac_plus-ng does
not accept. It documents exactly the grammar this application emits.
"""

from mcp.server.mcpserver import MCPServer
from sqlmodel import Session

from app.core.db import engine
from app.mcp_server import service

SYNTAX_REFERENCE = """\
# tac_plus-ng configuration syntax

This is the grammar tacacs-ng-ui generates. It is **tac_plus-ng** (Marc Huber's
event-driven-servers), *not* the older tac_plus v4 — directives differ.

## File skeleton

```
#!/usr/local/sbin/tac_plus-ng
id = spawnd {
    listen = {
        address = 0.0.0.0
        port = 49
    }
    spawn = {
        instances min = 1
        instances max = 10
    }
    background = no
}
id = tac_plus-ng {
    ... everything below goes here ...
}
```

Note `background` takes `yes`/`no`, not `true`/`false`.

## Logging

Declare a log target, then bind it to a stream. Both halves are required.

```
    log accesslog { destination = /var/log/tacacs/%Y/%m/access-%Y-%m-%d.log }
    log authenticationlog { destination = /var/log/tacacs/%Y/%m/authentication-%Y-%m-%d.log }
    log authorizationlog { destination = /var/log/tacacs/%Y/%m/authorization-%Y-%m-%d.log }
    log accountinglog { destination = /var/log/tacacs/%Y/%m/accounting-%Y-%m-%d.log }

    access log = accesslog
    authentication log = authenticationlog
    authorization log = authorizationlog
    accounting log = accountinglog
```

`%Y`, `%m`, `%d` are strftime expansions applied at write time.

## MAVIS backend (LDAP)

```
    mavis module = external {
        setenv LDAP_SERVER_TYPE="freeipa"
        setenv LDAP_HOSTS="ldaps://ipa.example.com:636"
        setenv LDAP_BASE="dc=example,dc=com"
        setenv LDAP_USER="uid=app_tacacs,cn=users,cn=accounts,dc=example,dc=com"
        setenv LDAP_PASSWD="..."
        setenv LDAP_FILTER="(&(objectClass=inetorgperson)(uid=%s))"
        setenv TACACS_GROUP_PREFIX="tacacs_"
        setenv REQUIRE_TACACS_GROUP_PREFIX="0"
        exec = /usr/local/lib/mavis/mavis_tacplus-ng_ldap.pl
    }

    login backend = mavis
    user backend = mavis
    pap backend = mavis
```

## Hosts (NAS clients)

```
    host = CORE_SWITCHES {
        address = 10.0.0.0/24
        key = "shared-secret"
    }
```

`address` accepts a single address or CIDR. `key` must be quoted.

## Groups

```
    group = tacacs_super_user
```

Bare declaration — group membership is asserted from the user side, or supplied
by MAVIS via the group prefix.

## Users

```
    user alice {
        password login = crypt "$6$rounds=656000$..."
        password pap = login
        member = tacacs_super_user
    }
```

`password login` accepts `clear`, `des`, `crypt`, `mavis`, `permit`, `deny`.

> The `$6$...` digest above is **generated output**, not input. When you create
> or update a user through `create_entity` / `update_entity`, put the user's
> **plaintext** password in the `password` field — the server applies
> sha512-crypt itself. Never pre-hash it (no `openssl passwd -6`, no crypt
> library): a digest you supply is stored verbatim, so the account would end up
> accepting that digest string as its password rather than the password you
> meant to set.

`password pap = login` reuses the login password for PAP. Without it a locally
defined user has no PAP credential, so tac_plus-ng falls through to
`pap backend = mavis` and PAP fails for anyone not present in LDAP. PAP carries
the password in cleartext, so both `clear` and `crypt` login passwords verify.

With `mavis` there is no quoted argument:

```
    user bob {
        password login = mavis
        member = tacacs_read_only
    }
```

Note there is **no** `=` between `user` and the name — `user alice {`, not
`user = alice {`. Hosts and groups do use `=`.

## Profiles (authorization results)

```
    profile tacacs_super_user_profile {
        script {
            if (service==shell) {
                set priv-lvl=15
                permit
            }
            if (service==junos-exec) {
                set local-user-name=tacacs_super_user
                permit
            }
            deny
        }
    }
```

Conditions compare an attribute to a literal with `==`. `set k=v` assigns an
AV pair. The trailing `deny` is the fall-through. Common `service` values seen
in the field: `shell`, `junos-exec`, `h3c_shell`, `PaloAlto`, `fortigate`,
`nas_admin`.

Nested `if`, `add k=v` (an optional attribute, unlike `set`) and regex tests
(`cmd =~ /^show(\\s|$)/`) need a profile's `raw_script` instead of structured
scripts: the text is the `script { }` body and is emitted verbatim.

## Rulesets (which profile applies)

All rules live inside a single `ruleset { }` block.

```
    ruleset {
        rule default_ruleset {
            enabled=yes
            script {
                if (group==tacacs_super_user) {
                    profile=tacacs_super_user_profile
                    permit
                }
                if (group==tacacs_read_only) {
                    profile=tacacs_read_only_profile
                    permit
                }
                deny
            }
        }
    }
```

Inside a rule script, assignments are bare `k=v` (e.g. `profile=...`), *not*
`set k=v` — that difference from profile scripts is a common mistake.

## RADIUS (same daemon, off by default)

tac_plus-ng also serves RADIUS. The generator emits it only while
`TacacsNgSetting.radius_enabled` is true (the line at the end of this resource
says whether it is on this server); while off, nothing below appears.

```
id = spawnd {
    listen = { address = 0.0.0.0 port = 49 }
    listen = { address = 0.0.0.0 port = 1812 protocol = UDP }
    listen = { address = 0.0.0.0 port = 1813 protocol = UDP flag = accounting }
    ...
}
id = tac_plus-ng {
    ...
    radius.access log = authenticationlog
    radius.accounting log = accountinglog
    radius.dictionary MikroTik 14988 {
        attribute MikroTik-Group 3 string
    }
    host = MIKROTIK {
        address = 192.0.2.1
        radius.key = "radius-secret"
    }
}
```

A host answers RADIUS only with a `radius.key` (own or from `parent`); `key` is
the TACACS+ key and either may be absent. The built-in dictionary covers the RFC
attributes and Cisco, Juniper, Fortinet, PaloAlto, Aruba, Huawei, MikroTik and
Microsoft; more come from `radius_dictionary_extra`.

Users, groups, profiles and rulesets are shared with TACACS+. A profile tells the
protocols apart with `aaa.protocol` and returns RADIUS attributes with
`set radius[Vendor:Attribute] = value`:

```
    profile network_admin {
        script {
            if (aaa.protocol == radius) {
                set radius[MikroTik:MikroTik-Group] = full
                permit
            }
            if (service == shell) {
                set priv-lvl = 15
                permit
            }
            deny
        }
    }
```

As structured scripts: a ProfileScript with condition `if`, key `aaa.protocol`,
value `radius`, action `permit`, and a ProfileScriptSet with key
`radius[MikroTik:MikroTik-Group]`, value `full`. In a RADIUS request `service`
is the Service-Type (e.g. `Administrative-User`), so TACACS+ `service == shell`
tests never match it. Without a RADIUS branch a `permit` fall-through accepts
the login with no attributes. A `crypt` user can use PAP only; CHAP and MS-CHAP
need password type `clear`, for which the generator adds
`password chap = clear "..."` and `password ms-chap = clear "..."`
(`password ms-chap = login` parses but never matches). MikroTik RouterOS logs
in with MS-CHAPv2, so its users need `clear`.

## Ordering

Within `id = tac_plus-ng { }` the generator emits, in order: logs, (RADIUS log
routing and dictionaries), MAVIS, backends, hosts, groups, users, profiles,
ruleset.

Inside a `script { }`, tac_plus-ng tests the blocks top to bottom and stops at
the first `permit` or `deny` it reaches; the rules of a `ruleset` are tried the
same way. So order is policy: a broad test such as `if (service==shell)` placed
above a narrower one hides it. Profile scripts, ruleset scripts and rulesets
each carry a `position` (0-based) and are emitted in that order. An `elif` or
`else` continues the `if` directly above it, and `else` takes no test.

## Validating

Syntax is checked with `tac_plus-ng -P <file>`. Use the `validate_config_text`
tool rather than guessing, and iterate until `status == "success"`.
"""

ENTITY_SCHEMA = """\
# Entity → config mapping

Every table below has a `generate_config` flag unless noted; rows with it unset
exist in the UI but are **not** emitted into the config.

| Entity | Fields that reach the config | Notes |
|---|---|---|
| `TacacsNgSetting` | `ipv4_address`, `ipv4_port`, `instances_min`, `instances_max`, `background`, `remote_syslog_destination` (IPv4[:port]; when set, every log also goes there as UDP syslog), `radius_enabled`, `radius_auth_port`, `radius_acct_port`, `radius_dictionary_extra` (only `radius.dictionary` blocks) | Singleton. The four `*_logfile_destination` are not settable: the config always writes logs to `{TACACS_LOG_DIRECTORY}/%Y/%m/<type>-%Y-%m-%d.log` (environment), where the statistics read them. `ipv6_*`, `login_backend`, `user_backend`, `pap_backend` and `timezone` are stored but **not** emitted — the backends are hardcoded to `mavis`. |
| `Mavis` | `mavis_key`, `mavis_value` → `setenv K="V"` | All rows, unfiltered. A `MAVIS_OVERRIDE_<key>` environment variable takes precedence over the stored value (used for per-zone LDAP servers in HA). |
| `Host` | `name`, `ipv4_address`, `secret_key`, `radius_secret_key`, `parent` | A host needs `secret_key` (TACACS+), `radius_secret_key` (RADIUS, emitted as `radius.key` only while RADIUS is enabled) or a `parent`. Keys can't contain quotes, backslashes or line breaks. `parent` emits `parent = <host>` and parents are written before children; a child with no key of its own inherits its parent's. `ipv6_address`, the four banner fields and `description` are stored but **not** emitted. |
| `TacacsGroup` | `group_name` | Emits a bare `group = <name>`. |
| `TacacsUser` | `username`, `password_type`, `password`, `member`, `account_expires_at` | `email` is stored but not emitted. A user whose `account_expires_at` (YYYY-MM-DD, last valid day) is in the past is omitted from the config. **`password` is the plaintext password — write it, never a digest.** With `password_type == "crypt"` the server applies sha512-crypt on save; pre-hashing it yourself makes the digest string itself the password. `password_type == "mavis"` emits `password login = mavis` with no argument and no `password pap`. Every other type is a local user and also emits `password pap = login`; `clear` additionally emits `password chap` / `password ms-chap` with the same cleartext (RADIUS CHAP / MS-CHAP). |
| `Profile` | `name`, `action` (the fall-through verb), `raw_script` | Profiles with zero scripts and no `raw_script` are skipped entirely. `raw_script` is the `script { }` body only (no `profile`/`script` wrappers, balanced braces, no `include`); when set it is emitted verbatim instead of the structured scripts and `action` is not emitted. A profile is one or the other: scripts can't be added to a raw profile, and `raw_script` can't be set on a profile that has scripts. |
| `ProfileScript` | `condition`, `key`, `value`, `action`, `position` | Emitted in `position` order within the profile. A script with zero sets still emits its test and action. An `else` emits no test. |
| `ProfileScriptSet` | `key`, `value` → `set k=v` | |
| `Ruleset` | `name`, `action`, `position` | Rules are emitted in `position` order — the first matching rule wins, so `position` is settable on create and update. `enabled` is stored but the generator always emits `enabled=yes`. |
| `RulesetScript` | `condition`, `key`, `value`, `action`, `position` | Emitted in `position` order within the ruleset. A script with zero sets still emits its test and action. An `else` emits no test. |
| `RulesetScriptSet` | `key`, `value` → bare `k=v` | |
| `ConfigurationOption` | `config_option` (raw text) | Escape hatch. `name` is unique and must be one of `host`, `group`, `user`, `profile`, `rule`; the text is passed through verbatim into that section. Treated as non-secret by redaction. |
| `TacacsService` | — | Has a `generate_config` flag but **no generator references it**. Currently inert. |

There are no ACL, realm, net or device-group entities in this application.

Secrets (`Host.secret_key`, `Host.radius_secret_key`, `TacacsUser.password`,
MAVIS credential values) are
masked in every tool response unless explicitly requested by a superuser key
holding the `mcp:secrets` scope.
"""

AUTHOR_PROMPT = """\
You are authoring a tac_plus-ng configuration for this TACACS+ deployment.

Follow this workflow and do not skip steps:

1. Read the `tacacs://syntax/reference` resource. Do not write config from
   memory — this deployment uses tac_plus-ng, whose grammar differs from
   tac_plus v4.
2. Use `list_entities` and `describe_entity` to see what already exists. Reuse
   existing group and profile names rather than inventing parallel ones.
3. Draft the config.
4. Call `validate_config_text` and iterate until `status == "success"`. Report
   the line and message on each failure rather than guessing.
5. Call `diff_generated_vs_active` if the question is what would change.

Constraints you must respect:

- You cannot deploy. There is no tool that saves a config file, activates one or
  reloads tac_plus-ng, and there will not be one. Never state or imply that a
  change is live.
- With an `mcp:write` key you may create, update and delete entities via
  `create_entity`, `update_entity` and `delete_entity`. Those write database rows
  and nothing else: the change reaches the daemon only after a person opens the
  TACACS Configs page in the web UI and presses Generate, then Activate. Say this
  every time you make a change.
- Prefer editing entities over handing back raw config text: the generator builds
  the file from entities, so hand-written text that is not backed by rows will be
  overwritten on the next generate. For a profile the structured scripts can't
  express (nested `if`, `add`, regex), set that profile's `raw_script` rather
  than a `profile` ConfigurationOption.
- `delete_entity` needs `confirm=true` and cascades to child scripts. Show the
  caller what `describe_entity` returns before you call it.
- Config text you receive has secrets masked as `***REDACTED***` whenever
  `secrets_redacted` is greater than zero. Never present such text as
  deployable, and never invent replacement values for masked secrets.
"""


def register(server: MCPServer) -> None:
    @server.resource(
        "tacacs://syntax/reference",
        name="tac_plus-ng syntax reference",
        description="The tac_plus-ng grammar this application generates.",
        mime_type="text/markdown",
    )
    def syntax_reference() -> str:
        with Session(engine) as session:
            on = service.radius_enabled(session=session)
        state = (
            "RADIUS is **enabled** on this server."
            if on
            else "RADIUS is **disabled** on this server: the generated config has no "
            "RADIUS until an administrator enables it under TACACS NG Settings."
        )
        return f"{SYNTAX_REFERENCE}\n## This server\n\n{state}\n"

    @server.resource(
        "tacacs://schema/entities",
        name="TACACS+ entity schema",
        description="Which database fields reach the generated config, and which do not.",
        mime_type="text/markdown",
    )
    def entity_schema() -> str:
        return ENTITY_SCHEMA

    @server.resource(
        "tacacs://config/active",
        name="Active tac_plus-ng config",
        description="The live config file, with secrets redacted.",
        mime_type="text/plain",
    )
    def active_config() -> str:
        with Session(engine) as session:
            return service.read_active_config_text(session=session)

    @server.prompt(
        name="author_tacacs_config",
        description="Workflow for drafting and validating a tac_plus-ng config.",
    )
    def author_tacacs_config() -> str:
        return AUTHOR_PROMPT
