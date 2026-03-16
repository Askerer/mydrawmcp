# 🎨 draw-mcp — Kroki 圖表 MCP Server

> 適用於**企業內部封閉環境**的輕量 Python MCP Server  
> 透過自建 Kroki 服務，將文字描述轉換為各式圖表  
> 使用 **Streamable HTTP** 傳輸格式，支援多客戶端同時連線

---

## 📋 功能總覽

| 工具 | 說明 |
|------|------|
| `render_diagram` | 將文字描述渲染為 SVG/PNG/JPEG/PDF 圖表 |
| `render_diagram_as_image` | 渲染並直接回傳 PNG 圖片物件 |
| `list_diagram_types` | 列出所有 27 種支援的圖表類型 |
| `get_diagram_example` | 取得指定類型的範例程式碼 |
| `check_kroki_health` | 檢查 Kroki 服務健康狀態 |
| `render_batch` | 批次渲染多張圖表 |

### 支援的圖表類型 (27 種)

PlantUML・Mermaid・GraphViz・C4 (PlantUML)・D2・DBML・Ditaa・ERD・Excalidraw・
BlockDiag・SeqDiag・ActDiag・NwDiag・PacketDiag・RackDiag・
BPMN・Bytefield・Nomnoml・Structurizr・SvgBob・Symbolator・
UMLet・Vega・Vega-Lite・WaveDrom・WireViz・Pikchr

---

## 🏗️ 架構圖

```
┌──────────────────┐                   ┌──────────────────┐     HTTP     ┌──────────────────┐
│   AI 客戶端       │  Streamable HTTP  │  draw-mcp        │ ──────────► │  Kroki (Docker)  │
│  (Claude/Cursor/  │ ──────────────►  │  (Python MCP)     │             │  :8000           │
│   VS Code/N8N)   │  POST /mcp        │  :8080            │             ├──────────────────┤
└──────────────────┘                   └──────────────────┘             │ ├─ Mermaid       │
                                                                        │ ├─ BPMN          │
                                                                        │ └─ Excalidraw    │
                                                                        └──────────────────┘
```

### Streamable HTTP 優勢

- ✅ **多客戶端同時連線** — 不像 stdio 只能一對一
- ✅ **無狀態 (Stateless)** — 適合容器化部署與水平擴展
- ✅ **標準 HTTP** — 防火牆友好，容易通過企業內部網路
- ✅ **JSON 回應** — 結構化輸出，方便整合
- ✅ **獨立服務** — MCP Server 作為 HTTP 服務獨立執行

---

## 🚀 快速開始

### 前置需求

- Python >= 3.10
- Docker & Docker Compose (用於運行 Kroki)

### 1. 啟動 Kroki 服務

```bash
# 在專案根目錄
docker-compose up -d

# 確認服務啟動
curl http://localhost:8000/graphviz/svg --data-raw 'digraph G {Hello->World}'
```

### 2. 安裝 MCP Server

```bash
# 建立虛擬環境並安裝
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 3. 啟動 MCP Server

```bash
# 啟動 (預設監聽 0.0.0.0:8080)
source .venv/bin/activate
draw-mcp

# 或指定 port
MCP_PORT=9090 draw-mcp

# 或直接執行模組
python -m draw_mcp.server
```

啟動後你會看到:
```
🎨 draw-mcp 啟動中...
📡 MCP 端點: http://0.0.0.0:8080/mcp
🔗 Kroki 服務: http://localhost:8000
📁 輸出目錄: /path/to/output
```

### 4. 測試 MCP Server

```bash
# 使用 MCP Inspector 測試
npx @modelcontextprotocol/inspector

# 在 Inspector 中選擇 "Streamable HTTP"，輸入:
# URL: http://localhost:8080/mcp
```

### 5. 設定 AI 客戶端

Streamable HTTP 模式下，設定超簡單！只需要指定 URL：

```json
{
  "mcpServers": {
    "draw-mcp": {
      "url": "http://localhost:8080/mcp"
    }
  }
}
```

> 💡 **與 stdio 模式的差異**: 不需要 `command` 和 `args`，因為 draw-mcp 是獨立的 HTTP 服務。  
> 多個 AI 客戶端可以同時連線到同一個 draw-mcp！

---

## ⚙️ 環境變數設定

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `KROKI_BASE_URL` | `http://localhost:8000` | Kroki 服務位址 |
| `KROKI_DEFAULT_FORMAT` | `svg` | 預設輸出格式 |
| `KROKI_OUTPUT_DIR` | `./output` | 圖表檔案儲存目錄 |
| `KROKI_THEME` | `default` | 預設主題 |
| `MCP_HOST` | `0.0.0.0` | MCP Server 監聽位址 |
| `MCP_PORT` | `8080` | MCP Server 監聽埠號 |

---

## 📖 使用範例

### 範例 1: PlantUML 序列圖

> 對 AI 說:「請幫我畫一個使用者登入的序列圖」

AI 會呼叫 `render_diagram` 工具:

```
diagram_type: "plantuml"
diagram_source: |
  @startuml
  actor 使用者
  participant 系統 as S
  database 資料庫 as DB

  使用者 -> S: 登入請求
  S -> DB: 驗證帳號
  DB --> S: 驗證結果
  S --> 使用者: 登入成功
  @enduml
```

### 範例 2: Mermaid 流程圖

> 對 AI 說:「用 Mermaid 畫一個 CI/CD 流程」

### 範例 3: GraphViz 架構圖

> 對 AI 說:「畫一個微服務架構圖，包含 API Gateway, 3 個微服務和資料庫」

### 範例 4: 批次產生多張圖

> 對 AI 說:「幫我同時產生系統架構圖和資料庫 ER 圖」

---

## 🏢 企業內部部署指南

### 離線安裝 (Air-gapped)

1. **預先下載 Docker 映像檔**:
```bash
# 在有網路的機器上
docker pull yuzutech/kroki:latest
docker pull yuzutech/kroki-mermaid:latest
docker pull yuzutech/kroki-bpmn:latest
docker pull yuzutech/kroki-excalidraw:latest

# 匯出映像檔
docker save yuzutech/kroki:latest -o kroki.tar
docker save yuzutech/kroki-mermaid:latest -o kroki-mermaid.tar
docker save yuzutech/kroki-bpmn:latest -o kroki-bpmn.tar
docker save yuzutech/kroki-excalidraw:latest -o kroki-excalidraw.tar
```

2. **在封閉環境中載入映像檔**:
```bash
docker load -i kroki.tar
docker load -i kroki-mermaid.tar
docker load -i kroki-bpmn.tar
docker load -i kroki-excalidraw.tar
```

3. **預先下載 Python 套件**:
```bash
# 在有網路的機器上
pip download -d ./packages -r <(pip freeze)
```

4. **在封閉環境中安裝**:
```bash
pip install --no-index --find-links=./packages -e .
```

### 內部網路設定

如果 Kroki 部署在內部伺服器上:

```bash
export KROKI_BASE_URL=http://internal-kroki-server.company.local:8000
export MCP_HOST=0.0.0.0
export MCP_PORT=8080
draw-mcp
```

AI 客戶端只需設定:
```json
{
  "mcpServers": {
    "draw-mcp": {
      "url": "http://internal-mcp-server.company.local:8080/mcp"
    }
  }
}
```

---

## 📁 專案結構

```
drawMcp/
├── docker-compose.yml      # Kroki 自建服務設定
├── pyproject.toml           # Python 專案設定
├── .env.example             # 環境變數範例
├── .gitignore
├── mcp_config_example.json  # MCP 客戶端設定範例
├── README.md
├── draw_mcp/
│   ├── __init__.py
│   └── server.py            # MCP Server 主程式 (Streamable HTTP)
└── output/                  # 產生的圖表輸出目錄
```

---

## 🔧 開發

```bash
# 建立虛擬環境
python3 -m venv .venv
source .venv/bin/activate

# 安裝開發依賴
pip install -e .

# 啟動 MCP Server
draw-mcp

# 使用 MCP Inspector 測試 (選擇 Streamable HTTP，URL: http://localhost:8080/mcp)
npx @modelcontextprotocol/inspector
```

---

## 📜 License

MIT
