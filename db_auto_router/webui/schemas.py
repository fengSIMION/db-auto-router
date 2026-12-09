# -*- coding: utf-8 -*-
"""Pydantic models for the local DataPilot API."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


DbType = Literal["mysql", "dm", "postgres", "gaussdb", "oracle"]


class DatasourceInput(BaseModel):
    dir: str = "*"
    name: str = ""
    code: str = Field(min_length=1)
    type: DbType
    url: str = Field(min_length=1)
    user: str = Field(min_length=1)
    pwd: str = ""
    schema_: str = Field(default="", alias="schema")
    default: int = Field(default=0, ge=0, le=1)
    confirm: int = Field(default=1, ge=0, le=1)


class DatasourceUpdate(DatasourceInput):
    orig_dir: str
    orig_code: str


class DatasourceRef(BaseModel):
    dir: str
    code: str


class TestConnectionRequest(BaseModel):
    type: DbType
    url: str = Field(min_length=1)
    user: str = Field(min_length=1)
    pwd: str = ""
    code: str = ""
    ref_dir: str | None = None
    ref_code: str | None = None


class DriverInstallRequest(BaseModel):
    package: str = Field(min_length=1)


class BrowseRequest(DatasourceRef):
    table: str | None = None
    keyword: str = "%"


class QueryRequest(DatasourceRef):
    sql: str = Field(min_length=1)


class InitConfigRequest(BaseModel):
    confirm: bool = False


class WorkspaceOpenRequest(BaseModel):
    dir: str = Field(min_length=1)


class UiThemeRequest(BaseModel):
    dark: bool = False
