# Copyright 2026 Antilogix Authors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import uvicorn
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from fastapi import FastAPI

from antilogix.config import ConfigLoader
from antilogix.container import ServiceContainer
from antilogix.http.app_factory import AppFactory
from antilogix.http.router import register_routes
from antilogix.services.metrics import MetricsService
from antilogix.http.middleware import AntilogixMetricsMiddleware
from antilogix.http.auth_middleware import AntilogixAuthMiddleware
from antilogix.http.dashboard import router as dashboard_router
from antilogix.core.lifecycle import LifecycleManager


class AntilogixApp:
    def __init__(self, config_file: str = "antilogix.yaml"):
        from pathlib import Path
        env_path = Path.cwd() / ".env"
        load_dotenv(dotenv_path=env_path)

        print(f"Initializing Antilogix (Env Path: {env_path})...")

        self.config_loader = ConfigLoader(config_file)
        self.settings = self.config_loader.load()
        self.container = ServiceContainer.get_instance()
        self.lifecycle = LifecycleManager.get_instance()

        self.container.register_provider_by_config(self.settings)
        self.container.register_memory_by_config(self.settings)

        self.metrics_service = MetricsService.get_instance()

        self.http_app = AppFactory.create_app(self.settings, lifespan=self.lifespan)

        from antilogix.auth.loader import build_auth
        self.auth_provider = build_auth(self.settings)
        if self.auth_provider is not None:
            auth_config = self.settings.get("auth") or {}
            self.http_app.add_middleware(
                AntilogixAuthMiddleware,
                provider=self.auth_provider,
                public_paths=auth_config.get("public_paths"),
            )

        self.http_app.add_middleware(AntilogixMetricsMiddleware)
        self.http_app.include_router(dashboard_router)
        register_routes(self.http_app, package_name="app.http")

        print(f"Antilogix Loaded. App: {self.config_loader.get('app_name')}")

    @asynccontextmanager
    async def lifespan(self, app: FastAPI):
        print("Initializing Databases...")
        self.lifecycle.start()

        await self.metrics_service.init_db()

        from antilogix.services.queue import QueueService
        self.queue_service = QueueService.get_instance()
        await self.queue_service.init_db()

        import asyncio
        from antilogix.worker import start_worker
        worker_task = asyncio.create_task(start_worker())

        print("Antilogix System Ready.")

        yield

        print("Antilogix is shutting down...")
        worker_task.cancel()
        self.lifecycle.shutdown()

    def boot(self):
        print("Antilogix is booting up components...")

        host = self.settings.get("server", {}).get("host", "127.0.0.1")
        port = self.settings.get("server", {}).get("port", 8000)

        print(f"Server starting at http://{host}:{port}")
        uvicorn.run(self.http_app, host=host, port=port)
