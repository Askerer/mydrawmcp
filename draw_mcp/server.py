"""
draw-mcp: 輕量 Python MCP Server (Streamable HTTP)
透過 Kroki 將文字描述轉換為圖表，適用於企業內部封閉環境。

支援的圖表類型:
  PlantUML, Mermaid, GraphViz, C4 (PlantUML), Ditaa, BlockDiag,
  SeqDiag, ActDiag, NwDiag, PacketDiag, RackDiag, BPMN, Bytefield,
  Erd, Excalidraw, Nomnoml, Structurizr, SvgBob, UMLet, Vega,
  Vega-Lite, WaveDrom, WireViz, D2, Pikchr, Dbml ...

啟動方式:
  python -m draw_mcp.server          # streamable-http (預設 0.0.0.0:8080)
  draw-mcp                           # 透過 entry point

Streamable HTTP 端點:
  POST http://<host>:<port>/mcp      # MCP 主要端點
"""

from __future__ import annotations

import base64
import os
import logging
from pathlib import Path
from typing import Optional

import httpx
from mcp.server.fastmcp import FastMCP, Image

# ---------------------------------------------------------------------------
# 設定
# ---------------------------------------------------------------------------
KROKI_BASE_URL = os.getenv("KROKI_BASE_URL", "http://localhost:8000")
DEFAULT_OUTPUT_FORMAT = os.getenv("KROKI_DEFAULT_FORMAT", "svg")
DEFAULT_OUTPUT_DIR = os.getenv("KROKI_OUTPUT_DIR", "./output")
DEFAULT_THEME = os.getenv("KROKI_THEME", "default")

# MCP Server 傳輸設定
MCP_HOST = os.getenv("MCP_HOST", "0.0.0.0")
MCP_PORT = int(os.getenv("MCP_PORT", "8080"))

# 所有 Kroki 支援的圖表類型
SUPPORTED_DIAGRAM_TYPES = [
    "actdiag", "blockdiag", "bpmn", "bytefield", "c4plantuml",
    "d2", "dbml", "ditaa", "erd", "excalidraw",
    "graphviz", "mermaid", "nomnoml", "nwdiag", "packetdiag",
    "pikchr", "plantuml", "rackdiag", "seqdiag", "structurizr",
    "svgbob", "symbolator", "umlet", "vega", "vegalite",
    "wavedrom", "wireviz",
]

# 不同輸出格式對應的 Content-Type
FORMAT_MIME_MAP = {
    "svg": "image/svg+xml",
    "png": "image/png",
    "jpeg": "image/jpeg",
    "pdf": "application/pdf",
}

logger = logging.getLogger("draw-mcp")

# ---------------------------------------------------------------------------
# MCP Server 實例
# ---------------------------------------------------------------------------
mcp = FastMCP(
    "draw-mcp",
    instructions=(
        "Kroki 圖表產生 MCP Server。"
        "可將 PlantUML / Mermaid / GraphViz 等文字描述轉換為 SVG / PNG 圖表。"
        "適用於企業內部封閉環境，所有請求僅對內部 Kroki 服務發出。"
    ),
    host=MCP_HOST,
    port=MCP_PORT,
    stateless_http=True,
    json_response=True,
)

# ---------------------------------------------------------------------------
# HTTP 客戶端 (共用連線池)
# ---------------------------------------------------------------------------
_http_client: Optional[httpx.AsyncClient] = None


async def _get_client() -> httpx.AsyncClient:
    """取得或建立 HTTP 非同步客戶端 (連線池復用)。"""
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(
            base_url=KROKI_BASE_URL,
            timeout=httpx.Timeout(60.0),
            limits=httpx.Limits(max_connections=20),
        )
    return _http_client


# ---------------------------------------------------------------------------
# 核心工具: 渲染圖表
# ---------------------------------------------------------------------------
@mcp.tool()
async def render_diagram(
    diagram_source: str,
    diagram_type: str = "plantuml",
    output_format: str = DEFAULT_OUTPUT_FORMAT,
) -> str:
    """
    將文字描述渲染為圖表。

    Args:
        diagram_source: 圖表的文字描述原始碼
            (例如 PlantUML: '@startuml\\nAlice -> Bob: Hello\\n@enduml',
             GraphViz: 'digraph G { A -> B }',
             Mermaid: 'graph TD; A-->B;')
        diagram_type: 圖表類型，支援的值:
            plantuml, mermaid, graphviz, c4plantuml, ditaa,
            blockdiag, seqdiag, actdiag, nwdiag, packetdiag, rackdiag,
            bpmn, bytefield, erd, excalidraw, nomnoml, structurizr,
            svgbob, umlet, vega, vegalite, wavedrom, wireviz, d2, pikchr, dbml
        output_format: 輸出格式 (svg, png, jpeg, pdf)

    Returns:
        SVG 格式直接回傳文字；PNG/JPEG 回傳 base64 編碼的圖片;
        同時會儲存檔案到 output 目錄。
    """
    diagram_type = diagram_type.lower().strip()
    output_format = output_format.lower().strip()

    # 驗證圖表類型
    if diagram_type not in SUPPORTED_DIAGRAM_TYPES:
        return (
            f"❌ 不支援的圖表類型: '{diagram_type}'\n"
            f"支援的類型: {', '.join(SUPPORTED_DIAGRAM_TYPES)}"
        )

    # 驗證輸出格式
    if output_format not in FORMAT_MIME_MAP:
        return (
            f"❌ 不支援的輸出格式: '{output_format}'\n"
            f"支援的格式: {', '.join(FORMAT_MIME_MAP.keys())}"
        )

    client = await _get_client()

    try:
        response = await client.post(
            f"/{diagram_type}/{output_format}",
            json={"diagram_source": diagram_source},
            headers={"Content-Type": "application/json", "Accept": FORMAT_MIME_MAP[output_format]},
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        error_body = exc.response.text[:500]
        return (
            f"❌ Kroki 回傳錯誤 (HTTP {exc.response.status_code}):\n{error_body}\n\n"
            f"請檢查圖表語法是否正確。"
        )
    except httpx.ConnectError:
        return (
            f"❌ 無法連線到 Kroki 服務 ({KROKI_BASE_URL})。\n"
            f"請確認 Kroki 容器是否正在執行 (docker-compose up -d)。"
        )
    except Exception as exc:
        return f"❌ 發生未預期的錯誤: {exc}"

    # 儲存到檔案
    output_dir = Path(DEFAULT_OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)

    import hashlib
    import datetime

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    short_hash = hashlib.md5(diagram_source.encode()).hexdigest()[:6]
    filename = f"{diagram_type}_{ts}_{short_hash}.{output_format}"
    filepath = output_dir / filename

    filepath.write_bytes(response.content)
    abs_path = str(filepath.resolve())

    # 回傳結果
    if output_format == "svg":
        svg_text = response.text
        return (
            f"✅ 圖表已成功產生！\n"
            f"📁 檔案路徑: {abs_path}\n"
            f"📐 類型: {diagram_type} | 格式: {output_format}\n\n"
            f"```svg\n{svg_text}\n```"
        )
    else:
        b64 = base64.b64encode(response.content).decode("utf-8")
        return (
            f"✅ 圖表已成功產生！\n"
            f"📁 檔案路徑: {abs_path}\n"
            f"📐 類型: {diagram_type} | 格式: {output_format}\n"
            f"📊 大小: {len(response.content):,} bytes\n\n"
            f"Base64 圖片資料:\n{b64[:200]}..."
        )


# ---------------------------------------------------------------------------
# 工具: 渲染圖表並回傳圖片 (Image 物件)
# ---------------------------------------------------------------------------
@mcp.tool()
async def render_diagram_as_image(
    diagram_source: str,
    diagram_type: str = "plantuml",
) -> Image:
    """
    將文字描述渲染為 PNG 圖片，直接以圖片形式回傳。

    Args:
        diagram_source: 圖表的文字描述原始碼
        diagram_type: 圖表類型 (plantuml, mermaid, graphviz 等)

    Returns:
        PNG 格式的圖片物件
    """
    diagram_type = diagram_type.lower().strip()

    if diagram_type not in SUPPORTED_DIAGRAM_TYPES:
        raise ValueError(
            f"不支援的圖表類型: '{diagram_type}'. "
            f"支援: {', '.join(SUPPORTED_DIAGRAM_TYPES)}"
        )

    client = await _get_client()

    response = await client.post(
        f"/{diagram_type}/png",
        json={"diagram_source": diagram_source},
        headers={"Content-Type": "application/json", "Accept": "image/png"},
    )
    response.raise_for_status()

    # 同時儲存到檔案
    output_dir = Path(DEFAULT_OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)

    import hashlib
    import datetime

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    short_hash = hashlib.md5(diagram_source.encode()).hexdigest()[:6]
    filename = f"{diagram_type}_{ts}_{short_hash}.png"
    filepath = output_dir / filename
    filepath.write_bytes(response.content)

    return Image(data=response.content, format="png")


# ---------------------------------------------------------------------------
# 工具: 列出支援的圖表類型
# ---------------------------------------------------------------------------
@mcp.tool()
async def list_diagram_types() -> str:
    """
    列出所有支援的圖表類型及其簡述。

    Returns:
        所有支援的圖表類型清單
    """
    descriptions = {
        "actdiag": "Activity Diagram (使用 blockdiag 語法描述活動流程)",
        "blockdiag": "Block Diagram (方塊圖)",
        "bpmn": "Business Process Model and Notation (商業流程建模)",
        "bytefield": "Byte Field Diagram (位元欄位圖)",
        "c4plantuml": "C4 架構圖 (使用 PlantUML 語法)",
        "d2": "D2 Declarative Diagram (聲明式圖表語言)",
        "dbml": "Database Markup Language (資料庫結構圖)",
        "ditaa": "DIagrams Through Ascii Art (ASCII 藝術圖表)",
        "erd": "Entity Relationship Diagram (實體關係圖)",
        "excalidraw": "Excalidraw (手繪風格圖)",
        "graphviz": "GraphViz DOT (通用有向圖和無向圖)",
        "mermaid": "Mermaid (流程圖、序列圖、甘特圖等)",
        "nomnoml": "Nomnoml (簡潔的 UML 圖)",
        "nwdiag": "Network Diagram (網路拓撲圖)",
        "packetdiag": "Packet Diagram (封包結構圖)",
        "pikchr": "Pikchr (輕量圖表腳本語言)",
        "plantuml": "PlantUML (UML 圖、序列圖、類別圖、狀態圖等)",
        "rackdiag": "Rack Diagram (機架圖)",
        "seqdiag": "Sequence Diagram (序列圖，使用 blockdiag 語法)",
        "structurizr": "Structurizr DSL (C4 模型架構圖)",
        "svgbob": "SvgBob (將 ASCII 藝術轉換為 SVG)",
        "symbolator": "Symbolator (VHDL/Verilog 符號圖)",
        "umlet": "UMLet (UML 繪圖工具格式)",
        "vega": "Vega (視覺化語法)",
        "vegalite": "Vega-Lite (簡化的 Vega 語法)",
        "wavedrom": "WaveDrom (數位時序圖)",
        "wireviz": "WireViz (線纜和連接器佈線圖)",
    }

    lines = ["# 支援的圖表類型\n"]
    lines.append(f"共 {len(SUPPORTED_DIAGRAM_TYPES)} 種圖表類型：\n")
    for dtype in SUPPORTED_DIAGRAM_TYPES:
        desc = descriptions.get(dtype, "")
        lines.append(f"- **{dtype}**: {desc}")

    lines.append(f"\n📡 Kroki 服務位址: {KROKI_BASE_URL}")
    lines.append(f"📁 輸出目錄: {os.path.abspath(DEFAULT_OUTPUT_DIR)}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 工具: 取得圖表範例
# ---------------------------------------------------------------------------
@mcp.tool()
async def get_diagram_example(diagram_type: str = "plantuml") -> str:
    """
    取得指定圖表類型的範例程式碼，幫助使用者快速上手。

    Args:
        diagram_type: 圖表類型 (plantuml, mermaid, graphviz 等)

    Returns:
        該圖表類型的範例程式碼
    """
    diagram_type = diagram_type.lower().strip()

    examples = {
        "plantuml": (
            "@startuml\n"
            "actor 使用者\n"
            "participant 系統 as S\n"
            "database 資料庫 as DB\n\n"
            "使用者 -> S: 登入請求\n"
            "activate S\n"
            "S -> DB: 驗證帳號\n"
            "activate DB\n"
            "DB --> S: 驗證結果\n"
            "deactivate DB\n"
            "S --> 使用者: 登入成功\n"
            "deactivate S\n"
            "@enduml"
        ),
        "mermaid": (
            "graph TD\n"
            "    A[開始] --> B{是否通過驗證?}\n"
            "    B -->|是| C[進入系統]\n"
            "    B -->|否| D[顯示錯誤]\n"
            "    D --> A\n"
            "    C --> E[結束]"
        ),
        "graphviz": (
            "digraph G {\n"
            '    rankdir=LR;\n'
            '    node [shape=box, style=filled, fillcolor="#E8F4FD"];\n\n'
            '    Client -> "Load Balancer";\n'
            '    "Load Balancer" -> "Web Server 1";\n'
            '    "Load Balancer" -> "Web Server 2";\n'
            '    "Web Server 1" -> Database;\n'
            '    "Web Server 2" -> Database;\n'
            '    Database -> Cache;\n'
            "}"
        ),
        "c4plantuml": (
            "@startuml\n"
            "!include https://raw.githubusercontent.com/plantuml-stdlib/C4-PlantUML/master/C4_Container.puml\n\n"
            "Person(user, \"使用者\", \"系統使用者\")\n"
            "System_Boundary(sys, \"系統邊界\") {\n"
            "    Container(web, \"Web App\", \"React\", \"前端應用程式\")\n"
            "    Container(api, \"API Server\", \"Python/FastAPI\", \"後端 API\")\n"
            "    ContainerDb(db, \"資料庫\", \"PostgreSQL\", \"儲存資料\")\n"
            "}\n\n"
            "Rel(user, web, \"使用\", \"HTTPS\")\n"
            "Rel(web, api, \"呼叫\", \"REST/JSON\")\n"
            "Rel(api, db, \"讀寫\", \"SQL\")\n"
            "@enduml"
        ),
        "erd": (
            "[users] {bgcolor: \"#d0e0d0\"}\n"
            "  *id {label: \"bigint, not null\"}\n"
            "  username {label: \"varchar(50), not null\"}\n"
            "  email {label: \"varchar(100)\"}\n"
            "  created_at {label: \"timestamp\"}\n\n"
            "[orders] {bgcolor: \"#e0d0d0\"}\n"
            "  *id {label: \"bigint, not null\"}\n"
            "  +user_id {label: \"bigint, not null\"}\n"
            "  total {label: \"decimal(10,2)\"}\n"
            "  status {label: \"varchar(20)\"}\n\n"
            "users 1--* orders"
        ),
        "d2": (
            "direction: right\n\n"
            "使用者 -> Web Server: HTTP 請求\n"
            "Web Server -> API: REST\n"
            "API -> Database: SQL\n"
            "Database -> Cache: 快取\n\n"
            "Web Server.shape: rectangle\n"
            "Database.shape: cylinder"
        ),
        "ditaa": (
            "+--------+   +-------+   +-------+\n"
            "|        |   |       |   |       |\n"
            "| Client +-->| Proxy +-->| Server|\n"
            "|        |   |       |   |       |\n"
            "+--------+   +-------+   +-------+"
        ),
        "blockdiag": (
            "blockdiag {\n"
            "    A -> B -> C -> D;\n"
            "    A -> E -> F -> D;\n"
            "}"
        ),
        "seqdiag": (
            "seqdiag {\n"
            "    browser -> web_server [label = \"GET /index\"];\n"
            "    web_server -> database [label = \"SELECT\"];\n"
            "    database -> web_server [label = \"result\"];\n"
            "    web_server -> browser [label = \"HTML\"];\n"
            "}"
        ),
        "nwdiag": (
            "nwdiag {\n"
            "    network dmz {\n"
            '        address = "210.x.x.x/24";\n'
            "        web01 [address = \"210.x.x.1\"];\n"
            "        web02 [address = \"210.x.x.2\"];\n"
            "    }\n"
            "    network internal {\n"
            '        address = "172.x.x.x/24";\n'
            "        web01 [address = \"172.x.x.1\"];\n"
            "        db01;\n"
            "    }\n"
            "}"
        ),
        "svgbob": (
            "       .---.        .---.\n"
            "      | A  +------->| B |\n"
            "       '---'        '---'\n"
            "         |            |\n"
            "         v            v\n"
            "       .---.        .---.\n"
            "      | C  |<-------+ D |\n"
            "       '---'        '---'"
        ),
        "nomnoml": (
            "[使用者] -> [前端 UI]\n"
            "[前端 UI] -> [API Gateway]\n"
            "[API Gateway] -> [微服務 A]\n"
            "[API Gateway] -> [微服務 B]\n"
            "[微服務 A] -> [資料庫]\n"
            "[微服務 B] -> [訊息佇列]"
        ),
        "bpmn": (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL"\n'
            '  xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI"\n'
            '  xmlns:dc="http://www.omg.org/spec/DD/20100524/DC"\n'
            '  xmlns:di="http://www.omg.org/spec/DD/20100524/DI"\n'
            '  targetNamespace="http://example.com">\n'
            '  <process id="Process_1" isExecutable="false">\n'
            '    <startEvent id="start" name="開始"/>\n'
            '    <task id="task1" name="處理請求"/>\n'
            '    <endEvent id="end" name="結束"/>\n'
            '    <sequenceFlow id="f1" sourceRef="start" targetRef="task1"/>\n'
            '    <sequenceFlow id="f2" sourceRef="task1" targetRef="end"/>\n'
            "  </process>\n"
            '  <bpmndi:BPMNDiagram id="BPMNDiagram_1">\n'
            '    <bpmndi:BPMNPlane id="BPMNPlane_1" bpmnElement="Process_1">\n'
            '      <bpmndi:BPMNShape id="start_di" bpmnElement="start">\n'
            '        <dc:Bounds x="180" y="160" width="36" height="36"/>\n'
            "      </bpmndi:BPMNShape>\n"
            '      <bpmndi:BPMNShape id="task1_di" bpmnElement="task1">\n'
            '        <dc:Bounds x="270" y="138" width="100" height="80"/>\n'
            "      </bpmndi:BPMNShape>\n"
            '      <bpmndi:BPMNShape id="end_di" bpmnElement="end">\n'
            '        <dc:Bounds x="430" y="160" width="36" height="36"/>\n'
            "      </bpmndi:BPMNShape>\n"
            '      <bpmndi:BPMNEdge id="f1_di" bpmnElement="f1">\n'
            '        <di:waypoint x="216" y="178"/>\n'
            '        <di:waypoint x="270" y="178"/>\n'
            "      </bpmndi:BPMNEdge>\n"
            '      <bpmndi:BPMNEdge id="f2_di" bpmnElement="f1">\n'
            '        <di:waypoint x="370" y="178"/>\n'
            '        <di:waypoint x="430" y="178"/>\n'
            "      </bpmndi:BPMNEdge>\n"
            "    </bpmndi:BPMNPlane>\n"
            "  </bpmndi:BPMNDiagram>\n"
            "</definitions>"
        ),
        "wavedrom": (
            '{ "signal": [\n'
            '  { "name": "clk",  "wave": "p........." },\n'
            '  { "name": "data", "wave": "x.345x...." },\n'
            '  { "name": "req",  "wave": "0.1...0..." },\n'
            '  { "name": "ack",  "wave": "1....0...." }\n'
            "]}"
        ),
    }

    if diagram_type not in SUPPORTED_DIAGRAM_TYPES:
        return (
            f"❌ 不支援的圖表類型: '{diagram_type}'\n"
            f"支援的類型: {', '.join(SUPPORTED_DIAGRAM_TYPES)}"
        )

    example = examples.get(diagram_type)
    if example is None:
        return (
            f"⚠️ 目前尚無 '{diagram_type}' 的範例程式碼。\n"
            f"請參考 Kroki 官方文件: https://kroki.io/examples.html"
        )

    return (
        f"# {diagram_type} 範例\n\n"
        f"```{diagram_type}\n{example}\n```\n\n"
        f"💡 使用方式: 將以上內容作為 `diagram_source` 參數，"
        f"呼叫 `render_diagram` 或 `render_diagram_as_image` 工具即可產生圖表。"
    )


# ---------------------------------------------------------------------------
# 工具: 檢查 Kroki 服務健康狀態
# ---------------------------------------------------------------------------
@mcp.tool()
async def check_kroki_health() -> str:
    """
    檢查 Kroki 服務是否正常運作。

    Returns:
        Kroki 服務的健康狀態報告
    """
    client = await _get_client()

    try:
        # 嘗試渲染一個最簡單的圖表來測試
        response = await client.post(
            "/graphviz/svg",
            json={"diagram_source": "digraph G { OK }"},
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()

        return (
            f"✅ Kroki 服務正常運作！\n"
            f"📡 服務位址: {KROKI_BASE_URL}\n"
            f"🔗 HTTP 狀態: {response.status_code}\n"
            f"📏 回應大小: {len(response.content):,} bytes"
        )
    except httpx.ConnectError:
        return (
            f"❌ 無法連線到 Kroki 服務!\n"
            f"📡 服務位址: {KROKI_BASE_URL}\n\n"
            f"請執行以下指令啟動 Kroki:\n"
            f"```bash\n"
            f"docker-compose up -d\n"
            f"```"
        )
    except Exception as exc:
        return f"❌ Kroki 服務異常: {exc}"


# ---------------------------------------------------------------------------
# 工具: 批次渲染多張圖表
# ---------------------------------------------------------------------------
@mcp.tool()
async def render_batch(
    diagrams: list[dict],
    output_format: str = DEFAULT_OUTPUT_FORMAT,
) -> str:
    """
    批次渲染多張圖表。

    Args:
        diagrams: 圖表清單，每個元素為 dict，包含:
            - diagram_source (str): 圖表原始碼
            - diagram_type (str): 圖表類型 (預設 plantuml)
            - name (str, optional): 圖表名稱
        output_format: 輸出格式 (svg, png, jpeg, pdf)

    Returns:
        所有圖表的渲染結果摘要

    Example:
        render_batch([
            {"diagram_source": "digraph G { A -> B }", "diagram_type": "graphviz", "name": "流程圖"},
            {"diagram_source": "graph TD; A-->B;", "diagram_type": "mermaid", "name": "流程圖2"}
        ])
    """
    results = []
    output_dir = Path(DEFAULT_OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)

    client = await _get_client()

    for i, diagram in enumerate(diagrams):
        source = diagram.get("diagram_source", "")
        dtype = diagram.get("diagram_type", "plantuml").lower().strip()
        name = diagram.get("name", f"diagram_{i + 1}")

        if dtype not in SUPPORTED_DIAGRAM_TYPES:
            results.append(f"❌ [{name}] 不支援的類型: {dtype}")
            continue

        if not source.strip():
            results.append(f"❌ [{name}] 圖表原始碼為空")
            continue

        try:
            response = await client.post(
                f"/{dtype}/{output_format}",
                json={"diagram_source": source},
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()

            import hashlib
            import datetime

            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            short_hash = hashlib.md5(source.encode()).hexdigest()[:6]
            filename = f"{dtype}_{name}_{ts}_{short_hash}.{output_format}"
            # 清理檔名中的特殊字元
            filename = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename)
            filepath = output_dir / filename
            filepath.write_bytes(response.content)

            results.append(
                f"✅ [{name}] {dtype}/{output_format} — "
                f"{len(response.content):,} bytes → {filepath.resolve()}"
            )
        except Exception as exc:
            results.append(f"❌ [{name}] 渲染失敗: {exc}")

    header = f"# 批次渲染結果\n\n共 {len(diagrams)} 張圖表:\n\n"
    return header + "\n".join(results)


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------
def main():
    """MCP Server 入口點 (Streamable HTTP)。"""
    print(f"🎨 draw-mcp 啟動中...")
    print(f"📡 MCP 端點: http://{MCP_HOST}:{MCP_PORT}/mcp")
    print(f"🔗 Kroki 服務: {KROKI_BASE_URL}")
    print(f"📁 輸出目錄: {os.path.abspath(DEFAULT_OUTPUT_DIR)}")
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
