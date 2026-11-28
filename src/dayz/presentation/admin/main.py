import asyncio
import logging
import os

import uvicorn
from dishka import AsyncContainer, make_async_container
from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.middleware.sessions import SessionMiddleware
from starlette_admin import I18nConfig
from starlette_admin.contrib.sqla import Admin
from starlette_admin.views import Link

from dayz import config
from dayz.config import AdminConfig, StorageConfig, BrokerConfig, DBConfig
from dayz.config.api import APIConfig
from dayz.config.auth import AuthConfig
from dayz.infrastructure.db.models.server import PVPServer, PVEServer
from dayz.infrastructure.di.broker import BrokerProvider
from dayz.infrastructure.di.db import DbProvider
from dayz.infrastructure.di.gateway import GatewaysProvider
from dayz.infrastructure.di.interactor import AdminInteractorProvider
from dayz.presentation.admin.auth import AdminAuthProvider
from dayz.presentation.admin.views.pve_servers import PVEServerAdminView
from dayz.presentation.admin.views.pvp_servers import PVPServerAdminView

logger = logging.getLogger(__name__)


def setup_admin_views(admin: Admin) -> None:
    pass
    admin.add_view(Link(label="API Docs", url="/docs", icon="fa-solid fa-code"))

    # Servers
    admin.add_view(
        PVPServerAdminView(
            label='PVP Сервера',
            identity='pvp_server',
            model=PVPServer,
            icon="fa-solid fa-server",
        ),
    )

    admin.add_view(
        PVEServerAdminView(
            label='PVE Сервера',
            identity='pve_server',
            model=PVEServer,
            icon="fa-solid fa-server",
        ),
    )


async def setup_admin_app(
        app: FastAPI,
        container: AsyncContainer
) -> None:
    basedir = os.path.abspath(os.path.dirname(__file__))
    templates_dir = os.path.join(basedir, "templates")

    admin = Admin(
        engine=await container.get(AsyncEngine),
        title='Manager deals admin',
        templates_dir=templates_dir,
        i18n_config=I18nConfig(default_locale="ru"),
        auth_provider=AdminAuthProvider(container=container),
        debug=config.api_config.debug,
        base_url='',
    )
    admin.mount_to(app)
    setup_admin_views(admin)


def init_api(
        api_config: APIConfig,
        auth_config: AuthConfig
) -> FastAPI:
    logger.debug("Initialize API")
    app = FastAPI(
        debug=api_config.debug,
        title="User service",
        version="1.0.0"
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=auth_config.secret_key,
        https_only=api_config.secure_cookies,
    )
    return app


async def run_api(
        app: FastAPI,
        api_config: APIConfig
) -> None:
    config = uvicorn.Config(
        app,
        host=api_config.host,
        port=api_config.port,
        reload=api_config.debug,
        forwarded_allow_ips=api_config.forwarded_allow_ips,
    )
    server = uvicorn.Server(config)
    logger.info("Running API")
    await server.serve()


async def main() -> None:
    logger.info("Initializing DI")

    container = make_async_container(
        DbProvider(),
        GatewaysProvider(),
        AdminInteractorProvider(),
        BrokerProvider(),
        context={
            AdminConfig: AdminConfig(),
            AuthConfig: AuthConfig(),
            BrokerConfig: BrokerConfig(),
            StorageConfig: StorageConfig(),
            DBConfig: DBConfig(),
        }

    )

    logger.info("Initializing admin")
    app = init_api(
        api_config=config.api_config,
        auth_config=config.auth_config
    )
    await setup_admin_app(
        app=app,
        container=container
    )

    if config.api_config.debug:
        logger.setLevel(logging.DEBUG)
        console_handler = logging.StreamHandler()
        logger.addHandler(console_handler)

    setup_dishka(container, app)
    await run_api(app, config.api_config)


if __name__ == '__main__':
    asyncio.run(main())
