"""UMS API client — 取得雲端模型清單並下載模型版本（零第三方依賴，無 Qt 依賴）"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path


# ─── DTOs ────────────────────────────────────────────────────────────────────

@dataclass
class ModelVersionInfo:
    version_id: int
    version_number: int
    status: str
    accuracy: float | None
    artifact_size: int | None
    comment: str | None
    created_at: str
    download_url: str


@dataclass
class ModelInfo:
    model_id: int
    model_name: str
    description: str | None
    project_id: int
    project_name: str
    architecture_name: str
    status: str
    created_at: str
    versions: list[ModelVersionInfo] = field(default_factory=list)


# ─── API 用戶端 ───────────────────────────────────────────────────────────────

class UmsApiClient:
    """對 UMS 平台進行 HTTP 呼叫（僅使用標準函式庫）。"""

    def __init__(self, base_url: str, api_key: str, timeout: int = 30):
        self._base = base_url.rstrip('/')
        self._key = api_key
        self._timeout = timeout

    @classmethod
    def from_env(cls, timeout: int = 30) -> 'UmsApiClient':
        """從環境變數 UMS_BASE_URL / UMS_API_KEY 建立 client。"""
        base_url = os.environ.get('UMS_BASE_URL')
        api_key = os.environ.get('UMS_API_KEY')
        missing = [
            name for name, value in (('UMS_BASE_URL', base_url), ('UMS_API_KEY', api_key))
            if not value
        ]
        if missing:
            raise RuntimeError(
                f'缺少環境變數：{", ".join(missing)}。'
                '請設定 UMS_BASE_URL（UMS 平台網址）與 UMS_API_KEY（UMS 平台 API Key）。'
            )
        return cls(base_url, api_key, timeout=timeout)

    # ── 內部輔助 ──────────────────────────────────────────────────────────────

    def _headers(self) -> dict[str, str]:
        return {'X-API-Key': self._key, 'Accept': 'application/json'}

    def _get_json(self, path: str) -> dict:
        url = f'{self._base}{path}'
        req = urllib.request.Request(url, headers=self._headers())
        with urllib.request.urlopen(req, timeout=self._timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))

    def _post_json(self, path: str) -> dict:
        url = f'{self._base}{path}'
        req = urllib.request.Request(
            url, data=b'', method='POST',
            headers={**self._headers(), 'Content-Length': '0'},
        )
        with urllib.request.urlopen(req, timeout=self._timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))

    def _get_bytes(self, url: str) -> bytes:
        """下載單一 chunk；url 可為絕對路徑或相對路徑。"""
        if not url.startswith('http'):
            url = f'{self._base}{url}'
        # chunk 下載靠 URL 內的 token，Accept 改為 octet-stream 以符合回應格式
        headers = {'X-API-Key': self._key, 'Accept': 'application/octet-stream'}
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=self._timeout) as resp:
            return resp.read()

    # ── 公開方法 ──────────────────────────────────────────────────────────────

    def fetch_my_models(self) -> list[ModelInfo]:
        """GET /api/v1/users/me/models — 取得所有可見模型清單。"""
        body = self._get_json('/api/v1/users/me/models')
        if not body.get('success'):
            raise RuntimeError(body.get('message', '取得模型清單失敗'))

        result: list[ModelInfo] = []
        for m in body.get('data') or []:
            versions = [
                ModelVersionInfo(
                    version_id=v['versionId'],
                    version_number=v['versionNumber'],
                    status=v['status'],
                    accuracy=v.get('accuracy'),
                    artifact_size=v.get('artifactSize'),
                    comment=v.get('comment'),
                    created_at=v['createdAt'],
                    download_url=v['downloadUrl'],
                )
                for v in m.get('versions', [])
            ]
            result.append(ModelInfo(
                model_id=m['modelId'],
                model_name=m['modelName'],
                description=m.get('description'),
                project_id=m['projectId'],
                project_name=m['projectName'],
                architecture_name=m['architectureName'],
                status=m['status'],
                created_at=m['createdAt'],
                versions=versions,
            ))
        return result

    def get_chunk_urls(self, version_id: int) -> list[dict]:
        """POST /api/v1/model-versions/{versionId}/download — 取得 chunk URL 清單。"""
        body = self._post_json(f'/api/v1/model-versions/{version_id}/download')
        if not body.get('success'):
            raise RuntimeError(body.get('message', '取得 chunk URL 失敗'))
        data = body.get('data')
        if not isinstance(data, dict):
            raise RuntimeError(f'取得 chunk URL 失敗：回應格式錯誤 data={data!r}')
        chunks: list[dict] = data.get('chunks') or []
        if not chunks:
            raise RuntimeError('伺服器未回傳任何 chunk URL')
        return sorted(chunks, key=lambda c: c.get('chunkIndex', 0))

    def download_version(
        self,
        version_id: int,
        dest_dir: Path,
        progress_cb=None,
    ) -> Path:
        """
        下載指定版本的所有 chunk 並合併。
        先存成 model.zip，若能解壓縮則展開至 dest_dir 並刪除 zip；
        否則改名為 model.bin。
        回傳最終的主要檔案路徑（zip 解壓後為資料夾，否則為單檔）。

        Args:
            version_id:   要下載的版本 ID。
            dest_dir:     本機目標資料夾（會自動建立）。
            progress_cb:  可選的進度回呼 ``(chunks_done: int, chunks_total: int)``。
        """
        chunks = self.get_chunk_urls(version_id)
        total = len(chunks)
        dest_dir.mkdir(parents=True, exist_ok=True)
        zip_file = dest_dir / 'model.zip'

        with zip_file.open('wb') as fh:
            for idx, chunk in enumerate(chunks):
                data = self._get_bytes(chunk['url'])
                fh.write(data)
                if progress_cb:
                    progress_cb(idx + 1, total)

        # 嘗試解壓縮
        if zipfile.is_zipfile(zip_file):
            with zipfile.ZipFile(zip_file, 'r') as zf:
                zf.extractall(dest_dir)
            zip_file.unlink()
            return dest_dir
        else:
            # 不是 zip，改名為 model.bin
            bin_file = dest_dir / 'model.bin'
            zip_file.rename(bin_file)
            return bin_file


# ─── 便利函式 ─────────────────────────────────────────────────────────────────

def fetch_models(base_url: str, api_key: str) -> list[ModelInfo]:
    """同步取得模型清單。"""
    return UmsApiClient(base_url, api_key).fetch_my_models()
