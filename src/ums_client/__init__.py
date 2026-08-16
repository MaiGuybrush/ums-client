"""
ums_client - UMS 模型列表/下載 API 純 client

零第三方依賴、無 Qt 依賴，供多個專案共用同一份 UMS API 呼叫邏輯。

快速開始：
    from ums_client import UmsApiClient

    client = UmsApiClient.from_env()          # 讀 UMS_BASE_URL / UMS_API_KEY
    models = client.fetch_my_models()
    version = models[0].versions[0]
    client.download_version(version.version_id, dest_dir=Path("./models/foo"))

詳見 README.md。
"""

from .client import (
    UmsApiClient,
    ModelInfo,
    ModelVersionInfo,
    fetch_models,
)

__version__ = "0.1.0"

__all__ = [
    "UmsApiClient",
    "ModelInfo",
    "ModelVersionInfo",
    "fetch_models",
]
