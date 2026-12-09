# -*- coding: utf-8 -*-
"""FastAPI application for the local DataPilot console."""
from __future__ import annotations

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from db_auto_router.configbackend import get_backend
from db_auto_router.webui.schemas import (
    BrowseRequest,
    DatasourceInput,
    DatasourceRef,
    DatasourceUpdate,
    DriverInstallRequest,
    InitConfigRequest,
    QueryRequest,
    TestConnectionRequest,
    UiThemeRequest,
    WorkspaceOpenRequest,
)
from db_auto_router.runtime_paths import resource_dir
from db_auto_router.webui.security import create_app, require_token
from db_auto_router.webui.service import ConsoleService

STATIC_DIR = resource_dir() / "db_auto_router" / "webui" / "static"


def build_app(backend=None, token: str = "") -> FastAPI:
    app = create_app(token)
    app.state.backend = backend or get_backend()[0]
    app.state.service = ConsoleService(app.state.backend)
    auth = Depends(require_token(app))

    @app.get("/api/health")
    def health(_=auth):
        return {"ok": True, "data": {"status": "running"}}

    @app.get("/api/datasources/health")
    def datasource_health(_=auth):
        return app.state.service.health_info()

    @app.get("/api/audit")
    def audit_logs(limit: int = 100, tool: str | None = None,
                   db_code: str | None = None, days: int | None = None,
                   project_name: str | None = None,
                   workspace_dir: str | None = None, _=auth):
        return app.state.service.audit_logs(
            limit, tool, db_code, days, project_name, workspace_dir
        )

    @app.get("/api/backend")
    def backend_info(_=auth):
        return app.state.service.backend_info()

    @app.get("/api/datasources")
    def datasources(_=auth):
        return app.state.service.list_datasources()

    @app.post("/api/datasources")
    def create_datasource(payload: DatasourceInput, _=auth):
        return app.state.service.create_datasource(payload)

    @app.post("/api/datasources/update")
    def update_datasource(payload: DatasourceUpdate, _=auth):
        return app.state.service.update_datasource(payload)

    @app.post("/api/datasources/delete")
    def delete_datasource(payload: DatasourceRef, _=auth):
        return app.state.service.delete_datasource(payload)

    @app.post("/api/datasources/test")
    def test_connection(payload: TestConnectionRequest, _=auth):
        return app.state.service.test_connection(payload)

    @app.post("/api/datasources/test-all")
    def test_all_connections(_=auth):
        return app.state.service.test_all_connections()

    @app.post("/api/drivers/install")
    def install_driver(payload: DriverInstallRequest, _=auth):
        return app.state.service.install_driver(payload)

    @app.post("/api/browse/tables")
    def browse_tables(payload: BrowseRequest, _=auth):
        return app.state.service.browse_tables(payload)

    @app.post("/api/browse/schema")
    def browse_schema(payload: BrowseRequest, _=auth):
        return app.state.service.browse_schema(payload)

    @app.post("/api/browse/ddl")
    def browse_ddl(payload: BrowseRequest, _=auth):
        return app.state.service.browse_ddl(payload)

    @app.post("/api/browse/indexes")
    def browse_indexes(payload: BrowseRequest, _=auth):
        return app.state.service.browse_indexes(payload)

    @app.post("/api/browse/preview")
    def browse_preview(payload: BrowseRequest, _=auth):
        return app.state.service.browse_preview(payload)

    @app.post("/api/browse/query")
    def browse_query(payload: QueryRequest, _=auth):
        return app.state.service.browse_query(payload)

    @app.post("/api/config/init")
    def init_config(payload: InitConfigRequest, _=auth):
        return app.state.service.init_config(payload)

    @app.post("/api/workspace/open")
    def open_workspace(payload: WorkspaceOpenRequest, _=auth):
        return app.state.service.open_workspace(payload.dir)

    @app.post("/api/ui/theme")
    def set_ui_theme(payload: UiThemeRequest, _=auth):
        return app.state.service.set_ui_theme(payload.dark)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    return app
