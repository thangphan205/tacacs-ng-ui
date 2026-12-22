import asyncio
import logging
import subprocess
import sys
from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, asynccontextmanager

import sentry_sdk
from fastapi import FastAPI
from fastapi.routing import APIRoute
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select
from starlette.middleware.cors import CORSMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.api.main import api_router
from app.core.config import settings
from app.core.db import engine
from app.core.leader import run_as_leader
from app.core.node_timezone import node_timezone, same_zone
from app.core.proxy import RawPeerMiddleware
from app.crud.alert_evaluator import evaluate_all_rules
from app.crud.audit_logs import purge_old_audit_logs
from app.crud.ml_anomaly_scorer import run_daily_anomaly_scoring
from app.models import HaConfig, HaPeerNode, TacacsNgSetting
from scripts._log_stats_base import local_today

logger = logging.getLogger(__name__)

_PURGE_INTERVAL_SECONDS = 24 * 60 * 60  # 24 hours
_ALERT_EVAL_INTERVAL_SECONDS = 5 * 60  # 5 minutes
_ML_SCORING_INTERVAL_SECONDS = 24 * 60 * 60  # 24 hours


def _seed_ha_config(session: Session) -> None:
    """Seed HaConfig and HaPeerNode from env vars on first primary startup."""
    if settings.NODE_ROLE == "standby":
        return  # replica DB is read-only; replication delivers the config
    if not session.get(HaConfig, 1):
        try:
            session.add(
                HaConfig(
                    id=1,
                    node_name=settings.NODE_NAME,
                    sync_mode=settings.SYNC_MODE,
                    scheduler_enabled=settings.SCHEDULER_ENABLED,
                    stats_interval_minutes=settings.STATS_INTERVAL_MINUTES,
                )
            )
            session.commit()
        except IntegrityError:
            session.rollback()  # another worker seeded first; ignore
    # Upsert env-configured peer URLs — needed on first primary boot AND after
    # promotion from standby (replicated DB may already have peers but not the
    # old-primary URL that was only set in the standby's PEER_BACKEND_URL env).
    if settings.peer_urls:
        existing_urls = {p.url for p in session.exec(select(HaPeerNode)).all()}
        for url in settings.peer_urls:
            if url not in existing_urls:
                session.add(HaPeerNode(name=url, url=url))
        session.commit()


async def _audit_purge_loop() -> None:
    while True:
        await asyncio.sleep(_PURGE_INTERVAL_SECONDS)
        try:
            with Session(engine) as session:
                deleted = purge_old_audit_logs(session=session)
            if deleted:
                logger.info("Audit log purge: removed %d rows", deleted)
        except Exception:
            logger.exception("Audit log purge failed")


async def _alert_evaluation_loop() -> None:
    while True:
        await asyncio.sleep(_ALERT_EVAL_INTERVAL_SECONDS)
        try:
            with Session(engine) as session:
                evaluate_all_rules(session=session)
        except Exception:
            logger.exception("Alert evaluation failed")


async def _ml_scoring_loop() -> None:
    await asyncio.sleep(60)  # brief startup delay
    while True:
        try:
            with Session(engine) as session:
                run_daily_anomaly_scoring(session=session)
        except Exception:
            logger.exception("ML anomaly scoring failed")
        await asyncio.sleep(_ML_SCORING_INTERVAL_SECONDS)


async def _stats_collection_loop() -> None:
    await asyncio.sleep(30)  # brief startup delay
    while True:
        with Session(engine) as s:
            cfg = s.get(HaConfig, 1)
        interval = (
            cfg.stats_interval_minutes if cfg else settings.STATS_INTERVAL_MINUTES
        ) * 60
        if interval <= 0:
            await asyncio.sleep(60)
            continue
        today_str = local_today().isoformat()
        scripts = [
            "/app/scripts/tacacs_logs_authentication.py",
            "/app/scripts/tacacs_logs_authorization.py",
            "/app/scripts/tacacs_logs_accounting.py",
        ]
        for script in scripts:
            try:
                proc = subprocess.run(
                    [sys.executable, script, today_str],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                if proc.returncode != 0:
                    logger.warning(
                        "Stats script %s exited %s: %s",
                        script,
                        proc.returncode,
                        proc.stderr[-500:],
                    )
            except subprocess.TimeoutExpired:
                logger.warning("Stats script %s timed out", script)
            except Exception:
                logger.exception("Stats script %s failed", script)

        # collect from peer nodes
        try:
            from app.api.routes.aaa_statistics import _collect_from_peers

            _collect_from_peers(today_str)
        except Exception:
            logger.exception("Peer stats collection failed")

        await asyncio.sleep(interval)


def _warn_on_timezone_mismatch(session: Session) -> None:
    """HA nodes must all run in the log time zone; say so if this one does not."""
    try:
        setting = session.exec(select(TacacsNgSetting)).first()
    except Exception:
        session.rollback()
        return  # not migrated yet
    log_tz = setting.timezone if setting and setting.timezone else None
    node_tz = node_timezone()
    if log_tz and not same_zone(node_tz, log_tz):
        logger.warning(
            "Node %s runs in time zone %s, but the log time zone (TACACS NG "
            "Settings) is %s. tac_plus-ng names log files in the node's zone, "
            "so this node's statistics, alerts and log days will be wrong. Set "
            "TZ=%s in this node's .env and recreate the containers.",
            settings.NODE_NAME,
            node_tz,
            log_tz,
            log_tz,
        )


def _scheduler_enabled(cfg: HaConfig | None) -> bool:
    """Whether this node should run the background write loops.

    A standby's ``HaConfig`` row is the primary's (streaming replication), so its
    ``scheduler_enabled`` says nothing about this node. A standby's database is
    read-only, so it never runs the loops, whatever the replicated row says.
    """
    if settings.NODE_ROLE != "primary":
        return False
    return cfg.scheduler_enabled if cfg else settings.SCHEDULER_ENABLED


def _start_background_loops(stats_interval: int) -> list[asyncio.Task[None]]:
    """Start the background write loops. Called only by the elected leader.

    Never start a write loop from ``lifespan`` directly: every uvicorn worker
    runs the lifespan, so the loop would run once per worker.
    """
    tasks = [
        asyncio.create_task(_audit_purge_loop()),
        asyncio.create_task(_alert_evaluation_loop()),
        asyncio.create_task(_ml_scoring_loop()),
    ]
    if stats_interval > 0:
        tasks.append(asyncio.create_task(_stats_collection_loop()))
    return tasks


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    with Session(engine) as session:
        _seed_ha_config(session)
        _warn_on_timezone_mismatch(session)

    cfg: HaConfig | None
    with Session(engine) as session:
        cfg = session.get(HaConfig, 1)
    scheduler_on = _scheduler_enabled(cfg)
    if not scheduler_on and settings.NODE_ROLE == "standby":
        logger.info("Scheduler disabled: this node is a standby (read-only replica).")
    stats_interval = (
        cfg.stats_interval_minutes if cfg else settings.STATS_INTERVAL_MINUTES
    )

    async with AsyncExitStack() as stack:
        if settings.MCP_ENABLED:
            from app.mcp_server.server import mcp_lifespan

            await stack.enter_async_context(mcp_lifespan())

        tasks: list[asyncio.Task[None]] = []
        if scheduler_on:
            # One leader among the uvicorn workers runs the loops (#372).
            tasks = [
                asyncio.create_task(
                    run_as_leader(lambda: _start_background_loops(stats_interval))
                )
            ]
        try:
            yield
        finally:
            for t in tasks:
                t.cancel()
            # Let the leader release its lock so a follower takes over promptly.
            await asyncio.gather(*tasks, return_exceptions=True)


def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}"


if settings.SENTRY_DSN and settings.ENVIRONMENT != "local":
    # sentry-sdk 3.x removed enable_tracing and send_default_pii. data_collection
    # defaults gather more than send_default_pii=False did (user identity, request
    # bodies, more headers), so restore the restrictive behaviour explicitly.
    _SENSITIVE_TERMS = ["forwarded", "-ip", "remote-", "via", "-user"]
    sentry_sdk.init(
        dsn=str(settings.SENTRY_DSN),
        traces_sample_rate=1.0,
        data_collection={
            "user_info": False,
            "http_bodies": [],
            "graphql": {"document": False, "variables": False},
            "gen_ai": {"inputs": False, "outputs": False},
            "mcp": {"inputs": False, "outputs": False},
            "database_query_data": False,
            "queues": False,
            "http_headers": {
                "request": {"mode": "denylist", "terms": _SENSITIVE_TERMS}
            },
            "cookies": {"mode": "denylist", "terms": _SENSITIVE_TERMS},
            "url_query_params": {"mode": "denylist", "terms": _SENSITIVE_TERMS},
            # 3.x no longer scrubs locals by default; this app handles passwords
            # and TACACS+ keys, so keep denylist scrubbing on.
            "stack_frame_variables": {"mode": "denylist"},
        },
    )

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    generate_unique_id_function=custom_generate_unique_id,
    lifespan=lifespan,
)

# Set all CORS enabled origins
if settings.all_cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.all_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Proxy headers (X-Forwarded-Proto for the request scheme) are handled here, not
# by uvicorn (--no-proxy-headers in supervisord.conf), so that RawPeerMiddleware,
# added last and therefore outermost, can record the socket peer first.
# get_client_ip() uses that peer to decide whether X-Forwarded-For is believable.
app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")
app.add_middleware(RawPeerMiddleware)

app.include_router(api_router, prefix=settings.API_V1_STR)

if settings.MCP_ENABLED:
    # Mounted on `app`, not on api_router: a Mount is not an APIRoute, so it is
    # invisible to custom_generate_unique_id and to OpenAPI generation — the
    # generated TypeScript client stays unaffected by the MCP surface.
    # The canonical URL carries a trailing slash: <host>/mcp/
    from app.mcp_server.auth import ApiKeyAuthMiddleware
    from app.mcp_server.server import MCPMountApp

    app.mount(settings.MCP_PATH, ApiKeyAuthMiddleware(MCPMountApp()))
