import io
import json
import zipfile
from unittest.mock import patch

import pytest

from ums_client import UmsApiClient, ModelInfo, ModelVersionInfo


class _FakeResponse:
    """可當 urlopen() context manager 回傳值的假回應物件。"""

    def __init__(self, body: bytes):
        self._buf = io.BytesIO(body)

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *exc) -> bool:
        return False


def _fake_response(body: bytes) -> _FakeResponse:
    return _FakeResponse(body)


MODELS_BODY = {
    "success": True,
    "data": [
        {
            "modelId": 42,
            "modelName": "瑕疵偵測 v2",
            "description": "測試模型",
            "projectId": 7,
            "projectName": "PCB 品管專案",
            "architectureId": 3,
            "architectureName": "YOLOv8",
            "status": "Active",
            "createdAt": "2026-03-01T08:00:00Z",
            "versions": [
                {
                    "versionId": 105,
                    "versionNumber": 3,
                    "status": "Active",
                    "accuracy": 0.9421,
                    "artifactSize": 52428800,
                    "comment": "測試版本",
                    "createdAt": "2026-05-10T14:30:00Z",
                    "downloadUrl": "/api/v1/model-versions/105/download",
                }
            ],
        }
    ],
    "message": "成功取得我的模型列表",
}


def test_fetch_my_models_parses_response_into_dataclasses():
    client = UmsApiClient(base_url="http://fake-ums", api_key="key")
    body = json.dumps(MODELS_BODY).encode("utf-8")

    with patch("urllib.request.urlopen", return_value=_fake_response(body)):
        models = client.fetch_my_models()

    assert len(models) == 1
    model = models[0]
    assert isinstance(model, ModelInfo)
    assert model.model_id == 42
    assert model.model_name == "瑕疵偵測 v2"
    assert len(model.versions) == 1

    version = model.versions[0]
    assert isinstance(version, ModelVersionInfo)
    assert version.version_id == 105
    assert version.accuracy == pytest.approx(0.9421)


def test_fetch_my_models_raises_on_failure_response():
    client = UmsApiClient(base_url="http://fake-ums", api_key="key")
    body = json.dumps({"success": False, "message": "API Key 無效"}).encode("utf-8")

    with patch("urllib.request.urlopen", return_value=_fake_response(body)):
        with pytest.raises(RuntimeError, match="API Key 無效"):
            client.fetch_my_models()


def _make_zip_bytes(filename: str, content: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(filename, content)
    return buf.getvalue()


def test_download_version_extracts_zip_and_removes_archive(tmp_path):
    client = UmsApiClient(base_url="http://fake-ums", api_key="key")
    chunk_body = {
        "success": True,
        "data": {
            "totalChunks": 1,
            "totalSize": 100,
            "expiresAt": "2026-05-14T16:00:00Z",
            "chunks": [{"chunkIndex": 0, "url": "/api/v1/downloads/model-chunks/1?token=abc"}],
        },
        "message": "ok",
    }
    zip_bytes = _make_zip_bytes("weights.pt", b"fake-weights")

    responses = [
        _fake_response(json.dumps(chunk_body).encode("utf-8")),  # get_chunk_urls
        _fake_response(zip_bytes),                                # chunk download
    ]

    with patch("urllib.request.urlopen", side_effect=responses):
        dest_dir = tmp_path / "model_out"
        result = client.download_version(105, dest_dir)

    assert result == dest_dir
    assert (dest_dir / "weights.pt").read_bytes() == b"fake-weights"
    assert not (dest_dir / "model.zip").exists()


def test_download_version_keeps_non_zip_as_bin(tmp_path):
    client = UmsApiClient(base_url="http://fake-ums", api_key="key")
    chunk_body = {
        "success": True,
        "data": {
            "totalChunks": 1,
            "totalSize": 4,
            "expiresAt": "2026-05-14T16:00:00Z",
            "chunks": [{"chunkIndex": 0, "url": "/api/v1/downloads/model-chunks/1?token=abc"}],
        },
        "message": "ok",
    }
    responses = [
        _fake_response(json.dumps(chunk_body).encode("utf-8")),
        _fake_response(b"\x00\x01\x02\x03"),
    ]

    with patch("urllib.request.urlopen", side_effect=responses):
        dest_dir = tmp_path / "model_out"
        result = client.download_version(105, dest_dir)

    assert result == dest_dir / "model.bin"
    assert result.read_bytes() == b"\x00\x01\x02\x03"


def test_from_env_raises_when_missing(monkeypatch):
    monkeypatch.delenv("UMS_BASE_URL", raising=False)
    monkeypatch.delenv("UMS_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="UMS_BASE_URL"):
        UmsApiClient.from_env()


def test_from_env_builds_client(monkeypatch):
    monkeypatch.setenv("UMS_BASE_URL", "http://fake-ums")
    monkeypatch.setenv("UMS_API_KEY", "key")

    client = UmsApiClient.from_env()

    assert client._base == "http://fake-ums"
    assert client._key == "key"
