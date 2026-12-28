# type: ignore
"""Tests for the server extension.

Requires ``pytest-jupyter[server]`` in addition to the dependencies of the extension.
"""

from __future__ import annotations

import json

import optuna
import pytest
from tornado.httpclient import HTTPClientError


pytest_plugins = ["pytest_jupyter.jupyter_server"]

NAMESPACE = "jupyterlab-optuna"
# A client can choose an arbitrary matching pair, so this must not work as authentication.
XSRF_HEADERS = {"Cookie": "_xsrf=a", "X-XSRFToken": "a"}


@pytest.fixture
def jp_server_config():
    return {"ServerApp": {"jpserver_extensions": {"jupyterlab_optuna": True}}}


@pytest.fixture
def jp_base_url():
    # The default of pytest-jupyter contains a percent-encoded character, which the extension
    # does not support yet.
    return "/base/"


@pytest.fixture
def storage(tmp_path):
    return optuna.storages.RDBStorage(f"sqlite:///{tmp_path / 'test.db'}")


@pytest.fixture
def register(jp_fetch, storage, tmp_path):
    optuna.create_study(storage=storage, study_name="secret-study")
    artifact_path = tmp_path / "artifacts"
    artifact_path.mkdir()
    body = json.dumps({"storage_url": storage.url, "artifact_path": str(artifact_path)})

    async def register():
        await jp_fetch(NAMESPACE, "api", "register_dashboard_app", method="POST", body=body)

    return register


@pytest.fixture
def fetch_without_token(http_server_client, jp_base_url):
    async def fetch(path, **kwargs):
        return await http_server_client.fetch(
            f"{jp_base_url}{NAMESPACE}{path}", follow_redirects=False, **kwargs
        )

    return fetch


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("GET", "/api/studies", None),
        ("HEAD", "/api/studies", None),
        ("GET", "/dashboard", None),
        ("GET", "/artifacts/1/00000000-0000-0000-0000-000000000000", None),
        ("POST", "/api/studies", '{"study_name": "x", "directions": ["minimize"]}'),
        ("PUT", "/api/studies/1/note", '{"body": "x", "version": 1}'),
        ("PATCH", "/api/studies/1", "{}"),
        ("DELETE", "/api/studies/1", None),
    ],
)
async def test_reject_unauthenticated_requests(
    register, storage, fetch_without_token, method, path, body
):
    await register()
    with pytest.raises(HTTPClientError) as e:
        await fetch_without_token(path, method=method, body=body, headers=XSRF_HEADERS)
    assert e.value.code == 403
    assert [s.study_name for s in storage.get_all_studies()] == ["secret-study"]


async def test_reject_unknown_host(register, jp_fetch):
    await register()
    with pytest.raises(HTTPClientError) as e:
        await jp_fetch(NAMESPACE, "api", "studies", headers={"Host": "attacker.example"})
    assert e.value.code == 403


async def test_authenticated_requests(register, storage, jp_fetch):
    await register()
    res = await jp_fetch(NAMESPACE, "api", "studies")
    assert res.code == 200
    summaries = json.loads(res.body)["study_summaries"]
    assert [s["study_name"] for s in summaries] == ["secret-study"]

    body = json.dumps({"study_name": "new-study", "directions": ["minimize"]})
    res = await jp_fetch(NAMESPACE, "api", "studies", method="POST", body=body)
    assert res.code == 201
    study_id = json.loads(res.body)["study_summary"]["study_id"]

    body = json.dumps({"body": "note", "version": 1})
    res = await jp_fetch(
        NAMESPACE, "api", "studies", str(study_id), "note", method="PUT", body=body
    )
    assert res.code == 204

    res = await jp_fetch(NAMESPACE, "api", "studies", str(study_id), method="DELETE")
    assert res.code == 204
    assert [s.study_name for s in storage.get_all_studies()] == ["secret-study"]
