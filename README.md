# GlobalNews 世界变化简报与证据知识库

这是一个“一个事实主库、两个内容出口”的第一版实现：

```text
采集源 → 原始证据归档 → 文章清洗/去重 → 事件化 → PostgreSQL/SQLite
                                                        ├─ FastAPI 网页
                                                        └─ Obsidian Published/Research
```

第一版可以直接在本机运行，不依赖 Docker：默认使用 `data/globalnews.db`，由本地 Codex 运行采集和处理。部署到极空间 NAS 时，同一代码通过 `.env` 切换为 PostgreSQL、Redis、Celery 和原始证据卷。

## 本机快速开始

```bash
cd globalnews
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
cp .env.example .env
python -m app.cli init-db
python -m app.cli run-local --limit 40
python -m app.cli export-obsidian
python -m uvicorn app.main:app --reload --port 8787
```

打开 <http://127.0.0.1:8787> 查看首版网页。生成的 Obsidian 内容位于 `obsidian/`。

## NAS 在线导入

请先阅读 [`nas/ONLINE_IMPORT.md`](nas/ONLINE_IMPORT.md)。最简路径是：在极空间容器管理中选择“从 Git 仓库导入”，填入本仓库地址，使用仓库中的 `compose.yaml`，创建 `.env` 后启动。

## 第一版默认来源

来源配置在 [`sources/sources.yaml`](sources/sources.yaml)，覆盖中国大陆、美国/国际、欧洲和亚洲。所有来源先进入同一套质量检查；抓取失败不会伪造文章，而是记录错误并保留任务状态。

## 数据边界

- `data/`、`archive/`：本机运行数据和原始证据，默认不提交 Git。
- `obsidian/Published/`：系统生成的只读投影。
- `obsidian/Research/`：人工研究内容，系统只读取白名单 YAML 字段。
- `.obsidian/` 不进入同步，也不作为事实源。

## 运行队列

NAS 的 `worker-*` 共享一个镜像，分别监听 `fetch`、`process`、`analyze`、`publish` 队列；`beat` 只允许启动一个实例。
