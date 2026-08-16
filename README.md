# ums-client

UMS 模型列表/下載 API 純 client。

零第三方依賴（僅使用 Python 標準庫），無 Qt 依賴，供多個專案共用同一份 UMS API 呼叫邏輯，避免各專案各自重刻一份 `urllib` 呼叫。

---

## 這個套件負責什麼、不負責什麼

- ✅ **負責**：呼叫 UMS API 取得使用者可見的模型清單、依版本下載模型檔案（多 chunk 合併、自動解壓縮）。
- ❌ **不負責**：GUI、本機資料夾命名規則、模型部署到特定目錄結構（例如 AIVision_GUI 的 `Models/CCD{N}/` 綁定慣例）。下載目的地由呼叫端透過 `dest_dir` 參數完全決定，套件本身不對「下載完之後要放哪、怎麼組織」做任何假設。

---

## 安裝

尚未建立遠端 repo 前，先用本地路徑安裝做開發測試：

```bash
pip install -e D:\projects\innolux\ums-client
```

之後有遠端 repo 後可改用：

```bash
pip install git+https://github.com/<org>/ums-client.git@v0.1.0
```

---

## 快速開始

### 方式 1：從環境變數建立 client（推薦）

```bash
export UMS_BASE_URL="http://10.83.1.196/UmsApi"
export UMS_API_KEY="your_api_key"
```

```python
from pathlib import Path
from ums_client import UmsApiClient

client = UmsApiClient.from_env()

models = client.fetch_my_models()
for m in models:
    print(m.model_name, [v.version_number for v in m.versions])

# 挑一個模型的 Active 版本下載
model = models[0]
version = next((v for v in model.versions if v.status == "Active"), model.versions[0])

result = client.download_version(
    version.version_id,
    dest_dir=Path("./models") / model.model_name,
    progress_cb=lambda done, total: print(f"下載中 {done}/{total}"),
)
print("下載完成：", result)
```

### 方式 2：直接指定參數

```python
from ums_client import UmsApiClient

client = UmsApiClient(base_url="http://10.83.1.196/UmsApi", api_key="your_api_key")
models = client.fetch_my_models()
```

---

## API 參考

### `UmsApiClient(base_url, api_key, timeout=30)`

| 方法 | 說明 |
|------|------|
| `UmsApiClient.from_env(timeout=30)` | 從環境變數 `UMS_BASE_URL` / `UMS_API_KEY` 建立 client；缺任一個會丟出 `RuntimeError` |
| `fetch_my_models() -> list[ModelInfo]` | `GET /api/v1/users/me/models`，取得所有可見模型清單 |
| `get_chunk_urls(version_id) -> list[dict]` | `POST /api/v1/model-versions/{versionId}/download`，取得該版本的 chunk URL 清單 |
| `download_version(version_id, dest_dir, progress_cb=None) -> Path` | 下載指定版本所有 chunk 並合併；若為 zip 會自動解壓到 `dest_dir` 並刪除 zip（回傳 `dest_dir`），否則存成 `dest_dir/model.bin`（回傳該檔案路徑） |

### `ModelInfo`

| 欄位 | 型別 | 說明 |
|------|------|------|
| `model_id` | `int` | 模型唯一 ID |
| `model_name` | `str` | 模型名稱 |
| `description` | `str \| None` | 模型描述 |
| `project_id` | `int` | 所屬專案 ID |
| `project_name` | `str` | 所屬專案名稱 |
| `architecture_name` | `str` | 模型架構名稱（如 ResNet、YOLOv8） |
| `status` | `str` | 模型狀態：`Active` \| `Archived` |
| `created_at` | `str` | 建立時間（ISO 8601 UTC） |
| `versions` | `list[ModelVersionInfo]` | 該模型的版本清單（由新到舊） |

### `ModelVersionInfo`

| 欄位 | 型別 | 說明 |
|------|------|------|
| `version_id` | `int` | 版本唯一 ID |
| `version_number` | `int` | 版本號 |
| `status` | `str` | 版本狀態：`Active` \| `Archived` |
| `accuracy` | `float \| None` | 模型準確率（0～1） |
| `artifact_size` | `int \| None` | 模型檔案大小（Bytes） |
| `comment` | `str \| None` | 版本備註 |
| `created_at` | `str` | 版本建立時間（ISO 8601 UTC） |
| `download_url` | `str` | 下載此版本的 API 路徑（供參考，`download_version()` 已內部處理） |

> **版本過濾規則**（由 UMS 伺服器端保證）：只回傳 `Active` 或 `Archived` 的版本；`Pending`（上傳中）與 `Deleted` 版本不會出現。若模型沒有任何 `Active`/`Archived` 版本，該模型也不會出現在 `fetch_my_models()` 的結果中。

---

## 環境變數

| 變數 | 說明 |
|------|------|
| `UMS_BASE_URL` | UMS 平台 API 網址，例如 `http://10.83.1.196/UmsApi` |
| `UMS_API_KEY` | UMS 平台 API Key（在 UMS 平台的「系統設定 → API 金鑰」建立） |

---

## 常見問題

### Q1：`Archived` 狀態的版本還能下載嗎？

可以。`Archived` 版本仍可呼叫 download API，但系統會在一段時間後自動刪除，建議優先使用 `Active` 版本。

### Q2：API Key 從哪裡取得？

登入 UMS 平台 → 左下角**系統設定** → **API 金鑰** → 產生新的 API Key。

### Q3：chunk URL 有時效性嗎？

有。`get_chunk_urls()` 回傳的 URL 內含 token，有效期見伺服器回應的 `expiresAt`，請在取得後盡快下載——`download_version()` 已經是取得後立刻依序下載，不需要額外處理。

---

## 與 AIVision_GUI 的關係

這個套件是從 `AIVision_GUI/src/controllers/model_manager.py` 的 `UmsApiClient` 抽出來的（原本那份程式碼已經不依賴 Qt，只是跟該專案的 `ModelDownloadThread`/路徑設定耦合在同一個檔案裡）。

AIVision_GUI 目前**尚未**改為依賴這個套件，仍使用它自己原本的 `model_manager.py`；是否要回頭把 AIVision_GUI 也改成依賴此套件、消除重複程式碼，是後續獨立的任務。

---

## 版本規劃

版本號對應此套件自身的 API 介面穩定度。目前：`0.1.0`。
