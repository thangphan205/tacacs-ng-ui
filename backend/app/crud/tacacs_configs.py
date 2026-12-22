import logging
import os
import re
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import HTTPException
from sqlmodel import Session, select

from app.core.config_names import render_member, renderable_name
from app.core.host_keys import unused_tacacs_key
from app.core.log_paths import with_log_destinations
from app.core.radius_dictionary import (
    builtin_radius_dictionary,
    normalize_radius_dictionary,
)
from app.crud import hosts as hosts_crud
from app.crud import profiles, rulesets
from app.models import (
    ConfigurationOption,
    Host,
    Mavis,
    TacacsConfig,
    TacacsConfigCreate,
    TacacsConfigUpdate,
    TacacsGroup,
    TacacsNgSetting,
    TacacsUser,
    check_clear_password,
    check_remote_syslog_destination,
)

log = logging.getLogger(__name__)

# Change to default paths for tacacs config
SHARED_BASE_PATH = "/app/tacacs_config/"
CONFIG_PATH = os.path.join(SHARED_BASE_PATH, "etc")
CONFIG_FILE_PATH = os.path.join(SHARED_BASE_PATH, "etc/tac_plus-ng.cfg")


def generate_tacacs_mavis_setting(*, session: Session) -> Any:
    statement = select(Mavis)
    mavises_db = session.exec(statement).all()
    mavis_template = ""
    for mavis in mavises_db:
        # MAVIS_OVERRIDE_<KEY> env var takes precedence — allows per-zone LDAP server config
        value = os.environ.get(f"MAVIS_OVERRIDE_{mavis.mavis_key}", mavis.mavis_value)
        mavis_template += f"""setenv {mavis.mavis_key}="{value}"
        """

    mavises_template = f"""mavis module = external {{
        # Set environment variables for LDAP connection
        {mavis_template}
        exec = /usr/local/lib/mavis/mavis_tacplus-ng_ldap.pl
    }}"""
    return mavises_template


def render_running_config(*, filename: str, description: str | None, text: str) -> str:
    """The file tac_plus-ng runs: an activation header followed by the config text."""
    return (
        "#!/usr/local/sbin/tac_plus-ng\n"
        f"# Tacacs config from {filename}\n"
        f"# Description: {description}\n"
        f"{text}"
    )


def _restart_tacacs() -> None:
    try:
        result = subprocess.run(
            [
                "supervisorctl",
                "-c",
                "/etc/supervisor/conf.d/supervisord.conf",
                "restart",
                "tacacs",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            log.warning(
                "supervisorctl restart failed during HA sync: %s",
                result.stderr or result.stdout,
            )
        else:
            log.info("tac_plus-ng reloaded via HA sync.")
    except Exception as e:
        log.warning("Failed to reload tac_plus-ng during HA sync: %s", e)


def reload_active_config_from_db(*, session: Session) -> bool:
    """Write the activated config to tac_plus-ng.cfg and reload the daemon.

    Used by the HA standby auto-sync watcher and the manual sync endpoint.
    Runs the text stored with the active TacacsConfig row, so a standby serves
    exactly what the primary activated (including a rollback to an older
    config). Rows saved before the text was stored, and a database with no
    active row, fall back to regenerating from the current database state.

    Returns False without touching the daemon when the file already holds the
    wanted text, so the primary's fan-out and the watcher don't double-restart.
    """
    active = get_active_tacacs_config(session=session)
    if active is not None and active.config_text is not None:
        config_text = render_running_config(
            filename=active.filename + ".cfg",
            description=active.description,
            text=active.config_text,
        )
    else:
        log.warning(
            "No stored text for the active config; regenerating from the database."
        )
        config_text = generate_tacacs_ng_config(session=session)

    try:
        with open(CONFIG_FILE_PATH) as f:
            if f.read() == config_text:
                return False
    except OSError:
        pass  # missing or unreadable: write it

    try:
        os.makedirs(CONFIG_PATH, exist_ok=True)
        with open(CONFIG_FILE_PATH, "w") as f:
            f.write(config_text)
    except OSError as e:
        log.error("Failed to write config file during HA sync: %s", e)
        raise

    _restart_tacacs()
    return True


def _remote_log_block(destination: str | None, radius: bool = False) -> str:
    """Extra `log` lines sending every log to a remote syslog host (#373).

    Added next to the local files, never instead of them: statistics, alerts
    and the TACACS+ Logs page all read those files. tac_plus-ng needs one
    `<type> log = …` line per log; a comma-separated list is rejected.
    """
    if not destination:
        return ""
    try:
        destination = check_remote_syslog_destination(destination)
    except ValueError:
        # Only reachable if a bad value was written around the API; never
        # interpolate it into the config.
        log.error("Ignoring invalid remote_syslog_destination %r", destination)
        return ""
    radius_lines = (
        "    radius.access log = remotelog\n    radius.accounting log = remotelog\n"
        if radius
        else ""
    )
    return (
        f"\n    log remotelog {{ destination = {destination} }}\n"
        "    access log = remotelog\n"
        "    authentication log = remotelog\n"
        "    authorization log = remotelog\n"
        "    accounting log = remotelog\n"
        f"{radius_lines}"
    )


# RADIUS lines go into the same files as TACACS+ lines, in the TACACS+ column
# layout, so the log parser, statistics, alerts and SIEM read both alike:
# `nas, user, port, nac` then the message. tac_plus-ng's default RADIUS access
# format adds an empty accounting-type column and the request attributes; the
# request attributes are left out because the NAS (or whoever sends the
# request) writes them, and a message column containing `succeeded` must not
# be possible from outside. The reply attributes (`rargs`, e.g.
# `MikroTik:MikroTik-Group=full`) are what this server granted. Accounting
# lines carry the literal `radius` in the service column, which marks them.
RADIUS_ACCESS_FORMAT = (
    "${nas}${FS}${user}${FS}${port}${FS}${nac}${FS}${action} ${hint}${FS}${rargs, }"
)
RADIUS_ACCOUNTING_FORMAT = (
    "${nas}${FS}${user}${FS}${port}${FS}${nac}${FS}${accttype}${FS}radius${FS}${args, }"
)


def _radius_listen_block(setting: dict[str, Any]) -> str:
    if not setting.get("radius_enabled"):
        return ""
    return (
        "\n    listen = {{\n"
        "        address = {addr}\n"
        "        port = {auth}\n"
        "        protocol = UDP\n"
        "    }}\n"
        "    listen = {{\n"
        "        address = {addr}\n"
        "        port = {acct}\n"
        "        protocol = UDP\n"
        "        flag = accounting\n"
        "    }}"
    ).format(
        addr=setting["ipv4_address"],
        auth=int(setting["radius_auth_port"]),
        acct=int(setting["radius_acct_port"]),
    )


def _radius_log_format(setting: dict[str, Any], kind: str) -> str:
    """The `radius.<kind> format` line inside a shared log object, or ""."""
    if not setting.get("radius_enabled"):
        return ""
    fmt = RADIUS_ACCESS_FORMAT if kind == "access" else RADIUS_ACCOUNTING_FORMAT
    return f'\n        radius.{kind} format = "{fmt}"\n   '


def _radius_block(setting: dict[str, Any]) -> str:
    """RADIUS log routing and dictionaries, or "" while RADIUS is disabled."""
    if not setting.get("radius_enabled"):
        return ""
    block = (
        "\n    radius.access log = authenticationlog"
        "\n    radius.accounting log = accountinglog\n"
        + builtin_radius_dictionary().rstrip("\n")
    )
    extra = setting.get("radius_dictionary_extra")
    if extra:
        try:
            extra = normalize_radius_dictionary(extra)
        except ValueError:
            # Only reachable if a bad value was written around the API; never
            # interpolate it into the config.
            log.error("Ignoring invalid radius_dictionary_extra")
            extra = None
    if extra:
        block += "\n    # Custom RADIUS dictionary\n" + "\n".join(
            f"    {line}" if line else "" for line in extra.split("\n")
        )
    return block


_BARE_WORD = re.compile(r"[A-Za-z0-9_-]+\Z")


def _user_is_safe_to_render(user: TacacsUser) -> bool:
    """The username, group list and password type are written unquoted and a
    clear password inside quotes; none may be able to end its token."""
    if not renderable_name(user.username) or render_member(user.member) is None:
        return False
    if not _BARE_WORD.match(user.password_type or ""):
        return False
    try:
        check_clear_password(user.password_type, user.password)
    except ValueError:
        return False
    return True


def generate_tacacs_ng_config(
    *,
    session: Session,
    profile_override: tuple[uuid.UUID | None, str, str] | None = None,
) -> Any:
    """
    `profile_override` renders one profile's raw script from memory instead
    of the database (see profiles.profile_generator); for checks only.

    Generate TACACS+ configuration file content based on database settings.
    1. Fetch TacacsNgSetting, Mavis, Hosts, TacacsGroups, TacacsUsers, Profiles, and Rulesets from the database.
    2. Construct the TACACS+ configuration file content as a string.
    3. Write the configuration to a temporary file and return the file path.
    4. If writing to a temp file fails, return the configuration content as a string.
    5. Return the configuration content.
    6. Handle any exceptions that may occur during file operations.
    7. Ensure proper formatting of the configuration file according to TACACS+ syntax.
    8. Use the 'profiles' and 'rulesets' modules to generate their respective sections.
    9. Return the configuration content as a string.
    """

    statement = select(TacacsNgSetting).limit(1)
    tacacs_ng_basic = session.exec(statement).first()
    # Log destinations come from TACACS_LOG_DIRECTORY, the place every log
    # reader looks, never from the stored columns (#465).
    tacacs_ng_info = with_log_destinations(tacacs_ng_basic.model_dump())

    mavises_template = generate_tacacs_mavis_setting(session=session)

    config_file_template = """#!/usr/local/sbin/tac_plus-ng
id = spawnd {{
    listen = {{
        address = {addr}
        port = {port}
    }}{radius_listen}
    spawn = {{
        instances min = {inst_min}
        instances max = {inst_max}
    }}
    background = {bg}
}}
id = tac_plus-ng {{
    log accesslog {{ destination = {accesslog} }}
    log authenticationlog {{ destination = {authenticationlog}{radius_access_format} }}
    log authorizationlog {{ destination = {authorizationlog} }}
    log accountinglog {{ destination = {accountinglog}{radius_accounting_format} }}
    
    access log = accesslog
    authentication log = authenticationlog
    authorization log = authorizationlog
    accounting log = accountinglog{radius_block}
    {remote_log}
    {mavises_template}

    login backend = mavis
    user backend = mavis
    pap backend = mavis""".format(
        addr=tacacs_ng_info["ipv4_address"],
        port=tacacs_ng_info["ipv4_port"],
        inst_min=tacacs_ng_info["instances_min"],
        inst_max=tacacs_ng_info["instances_max"],
        bg=str(tacacs_ng_info["background"]).lower(),
        accesslog=tacacs_ng_info["access_logfile_destination"],
        authenticationlog=tacacs_ng_info["authentication_logfile_destination"],
        authorizationlog=tacacs_ng_info["authorization_logfile_destination"],
        accountinglog=tacacs_ng_info["accounting_logfile_destination"],
        remote_log=_remote_log_block(
            tacacs_ng_info.get("remote_syslog_destination"),
            radius=bool(tacacs_ng_info.get("radius_enabled")),
        ),
        radius_listen=_radius_listen_block(tacacs_ng_info),
        radius_access_format=_radius_log_format(tacacs_ng_info, "access"),
        radius_accounting_format=_radius_log_format(tacacs_ng_info, "accounting"),
        radius_block=_radius_block(tacacs_ng_info),
        mavises_template=mavises_template,
    )

    # Begin host
    hosts_template = ""
    statement_configuration_host = select(ConfigurationOption).where(
        ConfigurationOption.name == "host"
    )
    configuration_host_options = session.exec(statement_configuration_host).all()
    if configuration_host_options:
        for configuration_host_option in configuration_host_options:
            hosts_template += "\n   # Host Configuration Options"
            hosts_template += f"""   {configuration_host_option.config_option}\n"""
            hosts_template += "\n    # End of Host Configuration Options\n"
    statement = select(Host).where(Host.generate_config == True)
    host_basic = []
    for host in session.exec(statement).all():
        if renderable_name(host.name):
            host_basic.append(host)
        else:
            # Only reachable for a row stored before names were checked, or
            # written around the API (core/config_names.py). A dropped host
            # gets no TACACS+ or RADIUS answers, and its children no parent.
            log.error("Leaving host %r out of the config: unsafe name", host.name)

    radius_enabled = bool(tacacs_ng_info.get("radius_enabled"))
    rendered_host_names = {h.name for h in host_basic}
    for host in hosts_crud.order_hosts_parent_first(list(host_basic)):
        host_lines = []
        has_parent = host.parent in rendered_host_names
        if has_parent:
            host_lines.append(f"        parent = {host.parent}")
        elif host.parent:
            # `parent` was free text and ignored before it was emitted, so older
            # rows may name a host that no longer exists or is not rendered.
            log.warning(
                "Host %s: parent %r is not in the generated config; "
                "leaving out the parent line",
                host.name,
                host.parent,
            )
        if host.ipv4_address:
            host_lines.append(f"        address = {host.ipv4_address}")
        if host.secret_key:
            host_lines.append(f'        key = "{host.secret_key}"')
        elif not has_parent:
            # No key of its own and none to inherit (a RADIUS-only host, or a
            # parent that is not rendered): without a key tac_plus-ng would
            # take cleartext TACACS+ from this address (core/host_keys.py).
            host_lines.append(f'        key = "{unused_tacacs_key(host.id)}"')
        if host.radius_secret_key and radius_enabled:
            host_lines.append(f'        radius.key = "{host.radius_secret_key}"')
        hosts_template += "\n    host = {name} {{\n{body}\n    }}".format(
            name=host.name, body="\n".join(host_lines)
        )

    statement_configuration_group = select(ConfigurationOption).where(
        ConfigurationOption.name == "group"
    )
    configuration_group_options = session.exec(statement_configuration_group).all()
    tacacs_groups_template = ""
    if configuration_group_options:
        tacacs_groups_template += "\n    # Group Configuration Options\n"
        for configuration_group_option in configuration_group_options:
            tacacs_groups_template += (
                f"""    {configuration_group_option.config_option}\n"""
            )
        tacacs_groups_template += "    # End of Group Configuration Options\n"
    statement = select(TacacsGroup).where(TacacsGroup.generate_config == True)
    tacacs_group_basic = session.exec(statement).all()

    for tacacs_group in tacacs_group_basic:
        if not renderable_name(tacacs_group.group_name):
            # Users listing it are left out too: their member fails the same
            # check (core/config_names.py).
            log.error(
                "Leaving group %r out of the config: unsafe name",
                tacacs_group.group_name,
            )
            continue
        tacacs_group_info = tacacs_group.model_dump()
        tacacs_groups_template += """
    group = {group_name}""".format(group_name=tacacs_group_info["group_name"])

    # Begin user
    statement_configuration_user = select(ConfigurationOption).where(
        ConfigurationOption.name == "user"
    )
    configuration_user_options = session.exec(statement_configuration_user).all()
    tacacs_users_template = ""
    if configuration_user_options:
        tacacs_users_template += "\n    # User Configuration Options\n"
        for configuration_user_option in configuration_user_options:
            tacacs_users_template += (
                f"""    {configuration_user_option.config_option}\n"""
            )
        tacacs_users_template += "    # End of User Configuration Options\n"

    # Accounts past their expiry date are left out, so the device stops
    # authenticating them. The date is the last valid day.
    today = datetime.now(timezone.utc).date()
    statement = select(TacacsUser).where(TacacsUser.generate_config == True)
    tacacs_users_basic = [
        u
        for u in session.exec(statement).all()
        if u.account_expires_at is None or u.account_expires_at >= today
    ]

    for tacacs_user in tacacs_users_basic:
        tacacs_user_info = tacacs_user.model_dump()
        if not _user_is_safe_to_render(tacacs_user):
            # Only reachable for a row stored before the API checked these
            # (models.check_clear_password / check_password_type), or written
            # around the API: never interpolate it into the config.
            log.error(
                "Leaving TACACS+ user %r out of the config: its username, group "
                "list, password type or clear password would end its token",
                tacacs_user.username,
            )
            continue
        tacacs_user_info["member"] = render_member(tacacs_user.member)
        if tacacs_user_info["password_type"] == "mavis":
            tacacs_users_template += """
    user {username} {{
        password login = mavis
        member = {member}
    }}""".format(
                username=tacacs_user_info["username"],
                member=tacacs_user_info["member"],
            )
        else:
            # CHAP and MS-CHAP prove knowledge of the password without sending
            # it, so tac_plus-ng can check them only against a cleartext
            # password, given explicitly: `password ms-chap = login` is
            # accepted by the parser but never matches. RADIUS devices that
            # use MS-CHAPv2 for logins (MikroTik RouterOS) therefore need
            # users with password type `clear`; a hashed (`crypt`) password
            # serves PAP only.
            challenge_lines = ""
            if tacacs_user_info["password_type"] == "clear":
                challenge_lines = (
                    '\n        password chap = clear "{pw}"'
                    '\n        password ms-chap = clear "{pw}"'
                ).format(pw=tacacs_user_info["password"])
            tacacs_users_template += """
    user {username} {{
        password login = {mavis_type} "{mavis_password}"
        password pap = login{challenge_lines}
        member = {member}
    }}""".format(
                username=tacacs_user_info["username"],
                mavis_type=tacacs_user_info["password_type"],
                mavis_password=tacacs_user_info["password"],
                challenge_lines=challenge_lines,
                member=tacacs_user_info["member"],
            )

    # Begin profile
    tacacs_profiles_template = profiles.profile_generator(
        session=session, override=profile_override
    )
    # Begin ruleset
    tacacs_rulesets_template = rulesets.ruleset_generator(session=session)

    config_file_template += (
        hosts_template
        + tacacs_groups_template
        + tacacs_users_template
        + tacacs_profiles_template
        + tacacs_rulesets_template
        + "\n}\n"
    )

    return config_file_template


def _notify_peer_reload() -> None:
    """Fire-and-forget fan-out to all enabled peer nodes (auto-sync mode only)."""
    from datetime import datetime, timezone

    from app.core.config import settings  # local import avoids circular dep
    from app.core.db import engine
    from app.models import HaConfig, HaNodeState, HaPeerNode

    if settings.NODE_ROLE != "primary" or not settings.INTERNAL_SYNC_TOKEN:
        return

    with Session(engine) as session:
        cfg = session.get(HaConfig, 1)
        sync_mode = cfg.sync_mode if cfg else settings.SYNC_MODE
        if sync_mode != "auto":
            return
        from sqlmodel import select as _select

        peers = list(
            session.exec(_select(HaPeerNode).where(HaPeerNode.enabled == True)).all()
        )

    peer_urls = [p.url for p in peers] if peers else settings.peer_urls
    if not peer_urls:
        return

    now = datetime.now(timezone.utc)
    for peer_url in peer_urls:
        url = f"{peer_url.rstrip('/')}/api/v1/sync/internal/reload-config"
        ok = False
        try:
            with httpx.Client(timeout=10) as client:
                r = client.post(
                    url, headers={"X-Internal-Token": settings.INTERNAL_SYNC_TOKEN}
                )
            ok = r.status_code == 200
            if ok:
                log.info("Peer %s reloaded config successfully.", peer_url)
            else:
                log.warning(
                    "Peer %s reload returned HTTP %s: %s",
                    peer_url,
                    r.status_code,
                    r.text,
                )
        except Exception as e:
            log.warning("Failed to notify peer %s for config reload: %s", peer_url, e)

        # update per-peer sync state
        peer_obj = next((p for p in peers if p.url == peer_url), None)
        if peer_obj is not None:
            with Session(engine) as session:
                state = session.get(HaNodeState, peer_obj.id) or HaNodeState(
                    peer_id=peer_obj.id
                )
                state.last_push_at = now
                state.last_available = ok
                session.add(state)
                session.commit()


def get_tacacs_config_by_name(*, session: Session, name: str) -> TacacsConfig | None:
    statement = select(TacacsConfig).where(TacacsConfig.filename == name)
    session_tacacs_config = session.exec(statement).first()
    return session_tacacs_config


def get_tacacs_config_by_filename(filename: str) -> str | None:
    # Basic security check to prevent directory traversal
    if ".." in filename or "/" in filename:
        raise HTTPException(status_code=400, detail="Invalid filename.")

    file_path = os.path.join(CONFIG_PATH, filename + ".cfg")

    if not os.path.exists(file_path) or not os.path.isfile(file_path):
        raise HTTPException(
            status_code=404,
            detail=f"Configuration file '{filename}' not found.",
        )

    try:
        with open(file_path) as f:
            content = f.read()
        return content
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error reading config file '{filename}': {e}"
        )


def generate_preview_tacacs_config(*, session: Session) -> Any:
    tacacs_config = generate_tacacs_ng_config(session=session)
    return tacacs_config


def create_tacacs_config(
    *, session: Session, tacacs_config_create: TacacsConfigCreate
) -> TacacsConfig:
    tacacs_config = generate_tacacs_ng_config(session=session)

    # 1. Create a unique filename and save the content

    filepath = os.path.join(CONFIG_PATH, tacacs_config_create.filename + ".cfg")

    try:
        with open(filepath, "w") as f:
            f.write(tacacs_config)
    except Exception as e:
        log.exception(f"Exception log: {e}")
        return False

    # 2. Save the filename to the database
    db_obj = TacacsConfig.model_validate(tacacs_config_create)
    db_obj.config_text = tacacs_config
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj


def update_tacacs_config(
    *,
    session: Session,
    db_tacacs_config: TacacsConfig,
    tacacs_config_in: TacacsConfigUpdate,
) -> Any:
    filename = db_tacacs_config.filename + ".cfg"
    # Basic security check to prevent directory traversal
    if ".." in filename or "/" in filename:
        return f"Path traversal attack detected: {filename}"

    source_file_path = os.path.join(CONFIG_PATH, filename)

    # 1. If configuration data is provided, save it to the candidate config file on disk first
    if tacacs_config_in.data is not None:
        try:
            with open(source_file_path, "w", encoding="utf-8") as f:
                f.write(tacacs_config_in.data)
        except Exception as e:
            return f"Error writing source file: {e}"
        db_tacacs_config.config_text = tacacs_config_in.data

    # Determine if we should perform activation logic (default to True if active is not specified for backwards compatibility)
    should_activate = (
        tacacs_config_in.active if tacacs_config_in.active is not None else True
    )

    if should_activate:
        # Read the content from the specified source file
        try:
            if not os.path.exists(source_file_path) or not os.path.isfile(
                source_file_path
            ):
                return f"Source file not found:{source_file_path}"

            with open(source_file_path) as f:
                config_data = f.read()
        except Exception as e:
            return f"Error reading source file: {e}"
        # What the primary runs is what a standby must run, even for a config
        # saved before the text was stored.
        db_tacacs_config.config_text = config_data

        # 2. Save the new configuration to the main config file and create a backup
        try:
            # Write new content, overwriting the old file
            with open(CONFIG_FILE_PATH, "w") as f:
                f.write(
                    render_running_config(
                        filename=filename,
                        description=db_tacacs_config.description,
                        text=config_data,
                    )
                )

        except Exception as e:
            log.exception(f"Exception log: {e}")

        # 3. Trigger automatic reload
        try:
            # Reload tac_plus-ng using supervisorctl
            result = subprocess.run(
                [
                    "supervisorctl",
                    "-c",
                    "/etc/supervisor/conf.d/supervisord.conf",
                    "restart",
                    "tacacs",
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode != 0:
                log.warning(
                    f"Supervisorctl reload failed: {result.stderr or result.stdout}"
                )
            else:
                log.info("tac_plus-ng reloaded via supervisorctl.")
        except Exception as e:
            log.warning(f"Failed to reload tac_plus-ng via supervisorctl: {e}")

        # 4. Set all other configs to inactive
        statement = select(TacacsConfig).where(TacacsConfig.id != db_tacacs_config.id)
        other_configs = session.exec(statement).all()
        for config in other_configs:
            if config.active:
                config.active = False
                session.add(config)

    # 5. Update database object
    tacacs_config_data = tacacs_config_in.model_dump(exclude_unset=True)
    # Remove 'data' as it's not a database column
    tacacs_config_data.pop("data", None)

    # Synchronize database active flag with filesystem activation state
    if tacacs_config_in.active is None:
        if should_activate:
            tacacs_config_data["active"] = True
        else:
            tacacs_config_data["active"] = False
    else:
        tacacs_config_data["active"] = tacacs_config_in.active

    db_tacacs_config.sqlmodel_update(tacacs_config_data)
    session.add(db_tacacs_config)
    session.commit()
    session.refresh(db_tacacs_config)

    # Notify peers only once the new active row is committed and visible to them.
    if should_activate:
        _notify_peer_reload()

    return db_tacacs_config


def delete_tacacs_config(*, session: Session, db_tacacs_config: TacacsConfig) -> Any:
    filename = db_tacacs_config.filename + ".cfg"
    # Basic security check to prevent directory traversal
    if ".." in filename or "/" in filename:
        # This should ideally not happen if data is controlled, but as a safeguard.
        log.error(f"Attempted to delete a file with an invalid path: {filename}")
        return None

    file_path = os.path.join(CONFIG_PATH, filename)
    if os.path.exists(file_path) and os.path.isfile(file_path):
        try:
            os.remove(file_path)
        except OSError as e:
            log.error(f"Error removing file {file_path}: {e}")
            # Decide if you want to stop the DB deletion if file deletion fails.
            # For now, we'll proceed to delete the DB record.

    session.delete(db_tacacs_config)
    session.commit()
    return db_tacacs_config


def get_active_tacacs_config(*, session: Session) -> TacacsConfig | None:
    statement = select(TacacsConfig).where(TacacsConfig.active == True)
    active_tacacs_config = session.exec(statement).first()

    return active_tacacs_config


class ConfigCheckError(Exception):
    """Raised when the syntax checker itself cannot run (binary missing, timed out)."""


def _parse_syntax_output(
    *, returncode: int, raw_output: str, filename: str
) -> dict[str, Any]:
    """
    Turn `tac_plus-ng -P` output into {status, raw_output, line, message}.

    The parser is heuristic: tac_plus-ng reports problems as `file:?:line:message`,
    so we split on ':' and fall back progressively when fewer parts are present.
    """
    line = 0
    message = "Syntax check successful."

    if returncode == 0:
        status = "success"
        if raw_output:
            lines = [
                line_str.strip()
                for line_str in raw_output.splitlines()
                if line_str.strip()
            ]
            if lines:
                parts = lines[0].split(":")
                if len(parts) >= 4:
                    try:
                        line = int(parts[2].strip())
                        message = ":".join(parts[3:]).strip()
                    except ValueError:
                        message = lines[0]
                elif len(parts) >= 2:
                    message = ":".join(parts[1:]).strip()
                else:
                    message = lines[0]
    else:
        status = "error"
        if raw_output:
            lines = [
                line_str.strip()
                for line_str in raw_output.splitlines()
                if line_str.strip()
            ]
            if lines:
                # Find a line containing the filename to extract the exact error details
                matched_line = None
                for line_item in lines:
                    if filename in line_item and len(line_item.split(":")) >= 4:
                        matched_line = line_item
                        break
                if not matched_line:
                    matched_line = lines[0]

                parts = matched_line.split(":")
                if len(parts) >= 4:
                    try:
                        line = int(parts[2].strip())
                        message = ":".join(parts[3:]).strip()
                    except ValueError:
                        message = matched_line
                elif len(parts) >= 2:
                    message = ":".join(parts[1:]).strip()
                else:
                    message = matched_line
        else:
            message = "Unknown error during syntax check."

    return {
        "status": status,
        "raw_output": raw_output or message,
        "line": line,
        "message": message,
    }


def _run_syntax_check(
    *, config_file_path: str, filename: str, timeout: int = 10
) -> dict[str, Any]:
    """
    Run `tac_plus-ng -P <path>` and parse the result.

    Raises ConfigCheckError when the checker itself cannot run.
    """
    command = [
        "/usr/local/sbin/tac_plus-ng",
        "-P",
        config_file_path,
    ]

    try:
        result = subprocess.run(
            command, capture_output=True, text=True, check=False, timeout=timeout
        )
    except FileNotFoundError:
        raise ConfigCheckError(
            "`tac_plus-ng` command not found. Is it installed in the container and in the system's PATH?"
        )
    except subprocess.TimeoutExpired:
        raise ConfigCheckError("Syntax check command timed out.")

    log.debug("tac_plus-ng -P stderr: %s", result.stderr)
    return _parse_syntax_output(
        returncode=result.returncode,
        raw_output=result.stderr or result.stdout or "",
        filename=filename,
    )


def validate_config_text(*, text: str, timeout: int = 10) -> dict[str, Any]:
    """
    Syntax-check arbitrary config text without touching the shared config directory.

    Writes to a private temporary directory that is removed on exit.
    Raises ConfigCheckError when the checker itself cannot run.
    """
    with tempfile.TemporaryDirectory(prefix="tacacs-validate-") as tmpdir:
        # Keep the ".cfg" name so the filename-matching heuristic in
        # _parse_syntax_output can still locate the error line.
        filename = "candidate.cfg"
        config_file_path = os.path.join(tmpdir, filename)
        with open(config_file_path, "w", encoding="utf-8") as f:
            f.write(text)
        return _run_syntax_check(
            config_file_path=config_file_path, filename=filename, timeout=timeout
        )


def check_tacacs_config_by_id(*, session: Session, id: uuid.UUID) -> dict[str, Any]:
    """
    Check the syntax of a saved TACACS+ config file by running
    'tac_plus-ng -P configfile.cfg'. Both services share the same container,
    so the shared path is used directly.
    """
    config_obj = session.get(TacacsConfig, id)
    if not config_obj:
        raise HTTPException(status_code=404, detail=f"Config with id {id} not found.")

    filename = config_obj.filename + ".cfg"
    try:
        return _run_syntax_check(
            config_file_path=os.path.join(CONFIG_PATH, filename), filename=filename
        )
    except ConfigCheckError as e:
        raise HTTPException(status_code=500, detail=str(e))
