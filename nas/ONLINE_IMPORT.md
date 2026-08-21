# 极空间 NAS 在线导入

本项目已经包含可直接导入的 `compose.yaml`。由于当前仓库是空仓库起步，完成第一版后会把 Compose、应用镜像构建文件和来源配置一起推送到 GitHub；NAS 不需要先在本地打包。

## 推荐导入方式

在极空间的 Docker/容器管理中：

1. 选择“项目 / Compose / 从 Git 仓库导入”。
2. 仓库地址填入：`https://github.com/yinghuo202-rgb/globalnews.git`。
3. Compose 文件选择 `compose.yaml`。
4. 项目目录设置为 NAS 上的 `/world-brief/compose`（或你希望的持久化目录）。
5. 在项目目录创建 `.env`，至少设置：

```dotenv
POSTGRES_PASSWORD=请换成随机长密码
NAS_DATA_ROOT=/world-brief/data
NAS_ARCHIVE_ROOT=/world-brief/archive
NAS_OBSIDIAN_ROOT=/world-brief/obsidian
WEB_PORT=8787
APP_SECRET=请换成随机长字符串
```

6. 首次只启动基础服务：`postgres redis web worker-fetch worker-process worker-analyze worker-publish beat`。
7. 访问 `http://NAS局域网地址:8787/health`，应返回 `ok`。
8. 需要动态网页时再启用 Compose profile：`optional`，不要让所有文章默认走 Chromium。

## 极空间同步边界

将 NAS 的以下两个目录分别建立双向同步：

```text
/world-brief/obsidian/Published ↔ 每台电脑 Vault/Published
/world-brief/obsidian/Research  ↔ 每台电脑 Vault/Research
```

不要同步 `.obsidian`、`workspace.json`、PostgreSQL、Redis 或 `archive`。Published 是系统生成内容；Research 是人工研究内容。原始证据归档保留在 NAS，不暴露为网页静态目录。

## 在线更新

项目导入后更新时，使用“拉取仓库 / 重新构建镜像 / 滚动重启”。数据库卷和 archive/obsidian 目录是独立持久化目录，不会随镜像更新丢失。
