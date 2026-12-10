# db-auto-router

**AI 智能数据工作台 · AI 数据分析 MCP Server**

让 AI 按当前工作空间自动连上正确的数据库，直接查询和分析数据：五种方言、二十三个工具，查询只读、写入必经确认、全程可审计。配套 DataPilot 桌面控制台，用来管理数据源和浏览业务表。

<div align="center">

![Python](https://img.shields.io/badge/Python-%E2%89%A53.10-3776AB?logo=python&logoColor=white)
![MCP SDK](https://img.shields.io/badge/MCP%20SDK-2.x-5A3E85)
![Platform](https://img.shields.io/badge/平台-Windows%20%2F%20macOS%20%2F%20Linux-lightgrey)
![Tools](https://img.shields.io/badge/MCP%20%E5%B7%A5%E5%85%B7-23-2F6FDB)
![Dialects](https://img.shields.io/badge/%E6%96%B9%E8%A8%80-5-1E6B3A)
![Version](https://img.shields.io/badge/version-5.0.0-8A6100)

</div>

## 目录

- [功能特性](#功能特性)
- [工作原理](#工作原理)
- [设计原则](#设计原则)
- [环境要求](#环境要求)
- [双模式单文件 EXE（推荐分发）](#双模式单文件-exe推荐分发)
- [Mac 版（DataPilot.app）](#mac-版datapilotapp)
- [快速开始](#快速开始)
- [数据源配置](#数据源配置)
- [工具一览](#工具一览)
- [安全设计](#安全设计)
- [目录结构](#目录结构)
- [常见问题](#常见问题)
- [深入配置](#深入配置)

---

## 功能特性

- **按工作空间自动路由**——在哪个目录开会话，就连哪个库；`dir_path='*'` 一行配置即可兜底所有工作空间
- **五种方言**——MySQL / 达梦(DM) / PostgreSQL / GaussDB(华为高斯) / Oracle，驱动全部懒加载，用哪个装哪个
- **二十三个工具**——查询 / 写入 / 事务 / 表结构内省 / CSV 导入导出 / 整库导出 / 执行计划诊断 / 慢查询 / 索引卫生 / 审计追溯 / 后台任务 / 查询取消
- **写操作服务端拦截**——`execute` / `import_csv` / `dump_database` 执行前弹出原生确认窗并附影响行数预估，**模型无法绕过**
- **只读通道三层防线**——正则、AST、数据库只读状态逐层校验，任一层不可用时如实降级并标注，不假装安全
- **全量审计**——每条 SQL 按天落 JSON 日志，事后可查"到底执行了什么"
- **低门槛起步**——SQLite 配置库无需额外数据库服务；首次运行 BAT 自动检查并可安装 Python 依赖
- **可视化配置**——自带数据源管理 GUI（列宽自适应、同项目同色、测试连接、保存前预检），也提供命令行等价入口
- **业务表浏览**——双击数据源即可查看建表语句、表结构、索引、数据预览，并可直接执行 SQL 查询；MySQL 与达梦显示数据库中原生的建表语句
- **Windows 与 Mac 安装包**——Windows 为单文件 `DataPilot.exe`，Mac 为 `DataPilot.app`；安装包内置可用平台的全部数据库驱动，使用方无需安装 Python
- **连接健康看板**——展示最近测试时间、延迟、服务器版本、最后错误和连接池占用，支持一键测试全部连接

## 工作原理

```
        AI 客户端（Claude Code / Claude Desktop / Cursor / Continue …）
                          │  MCP over stdio
                          ▼
              db_mcp_router.py（启动入口）
                          │
                          ▼
        ┌──────────────── db_auto_router ────────────────┐
        │  workspace.py    解析当前工作空间（roots 优先，cwd 兜底）│
        │  datasources.py  按 dir_path 选数据源（'*' 兜底）        │
        │  连接池 + 方言适配  五种驱动懒加载，跨库语法翻译          │
        │  SQL 守卫        只读三层防线 / 返回体量硬顶             │
        │  审计            logs/audit-YYYYMMDD.jsonl             │
        └──────────────────────────────────────────────────┘
                          │
                          ▼
     MySQL / 达梦 / PostgreSQL / GaussDB / Oracle
```

配置存放在 SQLite 文件或独立 MySQL 配置库中（`.env` 一键切换）。外部工具修改配置后，MCP 通过文件 mtime 或配置版本号在秒级自动感知，无需重启。

> 仓库自带 [`.env`](.env)，包含全部配置项与逐项说明。克隆后按需修改即可（MySQL 模式需将 `MCP_CONFIG_PASSWORD` 改为你的配置库密码）。

## 设计原则

- **失败方向全是拒**——任何校验层出错、超时或不可用时，默认拒绝执行并说明原因，不放行
- **不假装安全**——哪一层降级了、为什么降级，在返回值里如实标注（如 `read_only_enforced` 的语义是"数据库级兜底有没有兜上"，不是"有没有保护"）
- **不默默改参数**——超出硬顶时夹回上限并在 `warning` 中说明，既不静默照做也不静默改小
- **确认不可绕过**——写操作的确认在服务端强制，模型无法跳过；免确认只对显式标记的开发库生效，且审计照旧记录

## 环境要求

| 项 | 要求 | 说明 |
|---|---|---|
| Python | **≥ 3.10** | mcp SDK 2.x 的要求；实测 3.12 正常 |
| mcp SDK | **>= 2, < 3** | `pip install mcp`；2.x 起 `FastMCP` 已改名 `MCPServer`，本仓库按 2.x 编写，**请勿降级 1.x** |
| python-dotenv | >= 1.0 | 必装，加载 `.env` |
| sqlglot | **>= 30, < 31** | 必装，提供只读通道第二层 SQL AST 校验 |
| 数据库驱动 | 按需安装 | 查什么装什么，见下表；**未安装的驱动不影响启动** |
| tkinter | 可选 | Python 自带；缺失时写确认自动降级为终端确认，功能不受影响 |
| 操作系统 | Windows / macOS / Linux | 路径均相对本文件夹解析，无写死路径 |
| MCP 客户端 | 任一支持 MCP 的客户端 | Claude Code / Claude Desktop / Cursor / Continue… |

```bash
# 必装（推荐直接使用依赖清单）
pip install -r requirements.txt

# 按需：业务数据库驱动
pip install mysql-connector-python    # 查 MySQL
pip install dmPython                   # 查达梦
pip install psycopg2-binary            # 查 PostgreSQL / GaussDB
pip install oracledb                   # 查 Oracle
```

> 驱动全部懒加载：缺失时报错信息会带上对应的 pip 安装命令（macOS 上的达梦除外，会提示该平台暂不支持）。

## 双模式单文件 EXE（推荐分发）

### 构建

**推荐使用缓存版**：仍只生成一个 `DataPilot.exe`，第一次双击自动解压到本机缓存，后续直接复用。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_cached_exe.ps1
```

也可以双击 `packaging\build_cached_exe.bat`。

传统的标准单文件版仍保留，适合每次启动都解压到临时目录的场景：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_exe.ps1
```

脚本分工：

- `build_cached_exe.bat` / `build_cached_exe.ps1`：构建“单文件 + 持久缓存”版
- `build_exe.bat` / `build_exe.ps1`：构建标准 PyInstaller 单文件版
- `data-pilot.spec`：PyInstaller 打包配置，支持 `onefile` 和 `onedir` 两种布局
- `cache_launcher.cs`：缓存启动器，负责首次解压、内容哈希校验、并发锁、单实例和子进程启动
- `native_webview_host.cs`：C# 原生 WebView2 窗口宿主，不再经过 pythonnet/pywebview 窗口桥
- `build_cached_package.py`：编译 WebView2 宿主，将目录版和 SDK 压缩/嵌入缓存启动器
- `build/`：PyInstaller 构建中间文件，每次构建会重新生成，不需要分发

缓存版生成文件：

```text
packaging/dist/SQLite-v5.0.0-cached/DataPilot.exe
packaging/dist/MySQL-v5.0.0-cached/DataPilot.exe
```

每次构建都会读取 `db_auto_router/config.py` 中的 `MCP_SERVER_INFO.version`，同一版本重复构建会追加 `-2`、`-3`，不会覆盖旧版本。

构建脚本会：

- 检查并自动安装 PyInstaller（如未安装）
- 检查 MySQL、达梦、PostgreSQL/GaussDB、Oracle 四种驱动是否已安装
- 检查内置 `mysqldump.exe` 和 `pg_dump.exe` 是否存在且可运行
- 只打包程序代码、Web UI 静态资源、图标、脱敏构建模式和内置 MySQL/PostgreSQL 客户端工具
- **明确排除 `data/`、`logs/`、`.env`**，不会把本地配置库、密码或审计日志打进 EXE
- 构建完成后检查包内容，发现禁止打包的文件即失败

修改源码后重新运行 `packaging\build_cached_exe.bat` 即可重新生成缓存版 EXE。

### 运行与分发

| 方式 | 命令 | 用途 |
|---|---|---|
| 桌面客户端 | 双击 `DataPilot.exe` | 打开 DataPilot 数据源管理窗口 |
| MCP 服务 | `DataPilot.exe --mcp` | 通过 stdio 启动 MCP Server |

分发时只需复制目标模式版本目录中的 `DataPilot.exe`，例如 `packaging\dist\SQLite-v5.0.0-cached\DataPilot.exe`。目标电脑无需安装 Python、MCP SDK、数据库驱动、MySQL Client 或 PostgreSQL Client；GUI 需要 WebView2 Runtime（Windows 10/11 通常已自带，缺失时需安装 Microsoft Edge WebView2 Runtime）。

缓存版行为：

- 第一次启动将内嵌程序解压到 `%LOCALAPPDATA%\DataPilot\cache\<内容哈希>\`
- 后续启动校验缓存完整后直接运行，不再重复解压
- GUI 使用 C# 原生 WinForms + WebView2 窗口，不再经过 pythonnet/pywebview 窗口桥
- 双击后先立即显示原生窗口和加载页，Python 本地服务在后台就绪后自动打开 DataPilot 页面
- 更新 EXE 后内容哈希变化，自动解压并使用新缓存；旧版本遗留的缓存目录会在新缓存就绪后自动清理
- `datasources.db`、`.env`、`logs/`、`datasource-health.json`、`ui-theme.json` 仍写在**原 EXE 所在目录**，不会写进缓存
- 删除 `%LOCALAPPDATA%\DataPilot\cache\` 可强制下次重新解压

> 标准单文件版每次启动都会由 PyInstaller 解压运行库到临时目录；缓存版只解压一次。当前构建已排除 NumPy、Pillow、pytest、setuptools 和未使用的 MySQL C 扩展，并启用字节码优化，以减少缓存体积。

### 整库导出

EXE 内置：

- `mysqldump 10.13 Distrib 5.7.44 for Win64`
- `pg_dump PostgreSQL 16.4 for Win64`

`dump_database` 支持：

| 数据源 | 调用工具 | 客户是否需安装客户端 |
|---|---|---|
| MySQL | 内置 `mysqldump` | 否 |
| PostgreSQL | 内置 `pg_dump` | 否 |
| GaussDB | 内置 `pg_dump`（兼容 PG 协议） | 否 |
| 达梦 / Oracle | 暂不支持 | — |

如果目标数据库版本较新或有特殊兼容要求，可用匹配版本替换 `packaging/vendor/mysql-client/mysqldump.exe` 或 `packaging/vendor/pg-client/pg_dump.exe` 后重新打包。源码模式和 Mac 版不内置客户端，使用系统 `PATH` 中的 `mysqldump` / `pg_dump`。

### 首次运行

EXE 启动时先检查是否已有 DataPilot 窗口：

- 已有实例是**同一个** EXE：直接恢复并聚焦已有窗口，当前进程退出
- 已有实例来自**另一个路径或旧版本**的 DataPilot.exe：弹窗询问「是否关闭它并启动新版本」，选「是」会结束旧进程后继续启动，选「否」只唤醒旧窗口
- 已有实例被唤醒时，当前进程不会创建数据库、不会弹出 MySQL 配置窗口、不会修改桌面快捷方式
- 只有没有实例时，才执行下面的首次运行初始化

**SQLite 版：**

- EXE 同目录没有 `datasources.db` 时创建空库
- EXE 同目录已有 `datasources.db` 时直接复用现有数据库，不重建、不清空
- 在桌面创建或更新 `DataPilot.lnk`
- 直接打开 DataPilot 主界面，不生成 `.env`

**MySQL 版：**

- 首次双击且 EXE 同目录没有 `.env` 时弹出 MySQL 配置库连接窗口
- 填写地址、端口、用户名、密码，配置库名固定为 `mcp`
- 测试连接通过后保存，在 EXE 同目录生成最小 `.env`：

```dotenv
MCP_CONFIG_HOST="127.0.0.1"
MCP_CONFIG_PORT=3306
MCP_CONFIG_USER="root"
MCP_CONFIG_PASSWORD="..."
```

- 不写入 `MCP_CONFIG_MODE` 和 `MCP_CONFIG_DATABASE`，分别由 EXE 内嵌模式和源码默认值决定
- 已存在 `.env` 时不会覆盖

SQLite 版的审计日志目录 `logs/` 位于 EXE 同目录，在产生审计记录时创建。所有可写文件都不会写入 PyInstaller 临时解压目录，请将 EXE 放在可写目录中。

### MCP 客户端配置

```json
{
  "mcpServers": {
    "db-auto-router": {
      "type": "stdio",
      "command": "D:/tools/DataPilot.exe",
      "args": ["--mcp"]
    }
  }
}
```

EXE 模式不需要配置 `PYTHONPATH`。SQLite 版与 MCP 共用 EXE 同目录的 `datasources.db`；MySQL 版与 MCP 共用 EXE 同目录的最小 `.env`。修改数据源后 MCP 通常会自动感知，也可调用 `refresh_datasources`。

MySQL 版如果尚未双击完成配置，直接执行 `DataPilot.exe --mcp` 会向 stderr 输出明确错误并退出，不会弹窗口或污染 MCP stdout。

### 源码模式

保留原有源码启动方式：

```powershell
# 桌面客户端
python tools/datapilot_app.py

# MCP 服务
python tools/datapilot_app.py --mcp
```

也可以继续使用 `start_datasource_manager.bat` 和 `python db_mcp_router.py`。

## Mac 版（DataPilot.app）

Mac 版与 Windows 版是同一套程序，界面和数据源配置方式一致，区别只在打包方式和少量平台差异。

### 获取与构建

- **用 GitHub Actions 构建（不需要自己的 Mac）**：在仓库的 Actions 页选择 `build-mac`，点击 Run workflow；完成后下载 `DataPilot-mac`。下载到的是压缩包，里面还有一个 `DataPilot-mac-<架构>.zip`，解压后得到 `DataPilot.app`
- **在 Mac 上本地构建**：安装 Python 3.12 后，在仓库目录执行

  ```bash
  bash packaging/build_mac_app.sh
  ```

  产物为 `packaging/dist/DataPilot-mac-<架构>.zip`

构建脚本 `packaging/build_mac_app.sh` 负责安装依赖、生成图标、打包、临时签名、MCP 启动自检和压缩，本地与 GitHub Actions 共用；打包配置为 `packaging/data-pilot-mac.spec`，工作流为 `.github/workflows/build-mac.yml`。

### 安装与首次打开

1. 把压缩包传到 Mac 上解压，将 `DataPilot.app` 拖入「应用程序」文件夹。不要在 Windows 上解压后再拷贝，否则应用包结构会被破坏
2. 第一次使用请**右键 → 打开**。应用没有苹果签名，直接双击会被系统拦截，放行一次后即可正常双击

### 与 Windows 版的差异

| 项目 | Windows 版 | Mac 版 |
|---|---|---|
| 窗口 | WebView2 原生窗口 | 系统 WebKit 原生窗口 |
| 数据位置 | EXE 所在目录 | `~/Library/Application Support/DataPilot/` |
| 达梦 | 支持 | 暂不支持（达梦未提供 macOS 驱动），选择达梦时会明确提示 |
| 整库导出 | 内置 `mysqldump` / `pg_dump` | 使用本机已安装的客户端（如 `brew install mysql-client`、`brew install libpq`） |
| 密码存储 | DPAPI 加密 | 明文存储 |

数据目录在首次启动时自动创建，包含 `datasources.db`、`.env`、`logs/`、`ui-theme.json`、`datasource-health.json`，不会写进 `DataPilot.app`。升级时用新的 `DataPilot.app` 覆盖旧的，数据不受影响；卸载时删除 `DataPilot.app`，如需清理数据再手动删除上述目录。可用环境变量 `DATAPILOT_APP_BASE_DIR` 指定其他数据目录。

> 从 Windows 迁移到 Mac 时，`datasources.db` 中的密码是 DPAPI 加密的，Mac 无法解密，需要在 Mac 版中重新录入。

### MCP 客户端配置

```json
{
  "mcpServers": {
    "db-auto-router": {
      "type": "stdio",
      "command": "/Applications/DataPilot.app/Contents/MacOS/DataPilot",
      "args": ["--mcp"]
    }
  }
}
```

`command` 是 `DataPilot.app` 内可执行文件的完整路径（右键应用 → 显示包内容 → `Contents/MacOS/DataPilot`），应用放在其他位置时请相应修改。界面与 MCP 共用同一数据目录，配置一次即可。

## 快速开始

### 1. 配置数据源

双击 `start_datasource_manager.bat`（或 `python tools/webui_app.py`），在 DataPilot 桌面控制台中添加数据源：选择 `db_type`、填写 `conn_url`、用户名、密码，点击「测试连接」，保存。

- BAT 会先检查 Python ≥ 3.10、MCP SDK、dotenv、sqlglot、FastAPI/uvicorn/pywebview，以及配置库中已有数据源对应的驱动；发现缺失项时列出清单并询问是否用当前 Python 自动安装，未经确认不会修改环境
- 自动安装仅处理 Python 包，不安装数据库服务、达梦客户端、MySQL Client 或 `mysqldump`
- DataPilot 使用本机 Edge WebView2 显示桌面窗口；本地 API 只监听 `127.0.0.1`，不暴露局域网
- 如需回退旧版 Tk GUI，可运行 `python tools/webui_app.py --legacy`
- 首次运行自动创建 `data/datasources.db` 空配置库
- **首次双击后，桌面会自动出现「DataPilot.lnk」**——此后点击它启动更快；`.bat` 保留在文件夹内作为保底。更换机器拷贝文件夹后，首次双击即按新路径自动重建。若桌面快捷方式已指向打包版 `DataPilot.exe`，源码版启动时不会覆盖它
- 数据源列表按工作空间分组，组内按创建时间倒序排列，最新创建的在最前面
- 双击列表中的工作空间单元格，可直接在文件管理器中打开该目录
- `dir_path` 填 `*` = 任意工作空间都能使用该数据源（只有一个项目时用这个即可）
- **「复制」按钮**克隆一条数据源给另一个工作空间使用：工作空间路径自动追加 `_copy` 后缀，修改「地址」即可指向另一个库（源行为 `*` 兜底时后缀加在数据库名称上，并取消默认标记）
- 也可以用 DB Browser (SQLite) 直接编辑，或 `python tools/manage_datasources.py add` 通过命令行添加
- `conn_url` 格式随方言而变，填错将无法连接——**务必阅读下方《conn_url 填写格式》**

### 2. 将文件夹放到固定位置

置于**不频繁移动、不含中文和空格**的目录，并记住其绝对路径。

### 3. 配置客户端

查询 Python 绝对路径：

```bash
# Mac / Linux
which python3
# Windows CMD
where python
```

写入客户端的 MCP 配置（Claude Code 为 `.claude.json`，Claude Desktop 为 `claude_desktop_config.json`）：

```json
{
  "mcpServers": {
    "db-auto-router": {
      "type": "stdio",
      "command": "替换为上一步查到的 python 绝对路径",
      "args": ["本文件夹绝对路径/db_mcp_router.py"],
      "env": {
        "PYTHONIOENCODING": "utf-8",
        "PYTHONPATH": "本文件夹绝对路径",
        "PYTHONUNBUFFERED": "1"
      }
    }
  }
}
```

> Windows 路径在 JSON 中需使用双反斜杠 `\\` 或正斜杠 `/`，例如 `"D:/mcp/db-auto-router/db_mcp_router.py"`。

### 4. 重启客户端并验证

重启 AI 客户端后，让其调用 `list_datasources` 工具——能看到已配置的数据源即表示成功。

## 数据源配置

### 配置存储模式（`.env` 的 `MCP_CONFIG_MODE` 切换）

| 模式 | 配置存放 | 适合谁 | 额外要求 |
|------|---------|--------|---------|
| `sqlite`（默认） | `data/datasources.db` 文件 | **拿到文件夹即可使用** | 无（Python 自带，零安装） |
| `mysql` | 独立 MySQL 服务的 `mcp` 配置库 | 已有全套环境的老用户 | 本地 MySQL 服务 |

修改 `.env` 后重启会话即生效。从 mysql 模式迁移到 sqlite 模式：
`python tools/migrate_datasources.py --dry-run` 先预览，去掉 `--dry-run` 执行（自动备份原文件、全量搬运、逐条核对）。

### conn_url 填写格式（五种方言不同，填错连不上）

`conn_url` 被原样交给对应驱动，各方言要求不同：

| db_type | conn_url 格式 | 示例 | 数据库 / schema 来源 |
|---|---|---|---|
| `mysql` | `主机:端口` | `10.0.0.1:3306` | **`db_code` 字段** |
| `dm` | `主机:端口`（dmPython DSN） | `10.0.0.1:5236` | DM 用户的默认 schema |
| `postgres` | libpq 连接串，**必须带 dbname** | `host=10.0.0.1 port=5432 dbname=mydb` | `conn_url` 中的 `dbname` |
| `gaussdb` | 同 PostgreSQL（兼容 PG 协议） | `host=10.0.0.1 port=15432 dbname=mydb` | `conn_url` 中的 `dbname` |
| `oracle` | Easy Connect / TNS 别名 / 完整描述符 | `10.0.0.1:1521/orcl` | `conn_url` 中的服务名 |

**几个容易踩的点：**

- **MySQL 的库名取自 `db_code`，而非 `conn_url`**。`10.0.0.1:3306/mydb` 中斜杠后的部分会被忽略——要连哪个库就改 `db_code`
- **DM 的 schema 由用户账号决定**，`db_code` 仅作为标签；更换 schema 请改 `db_user`，或在 SQL 中写 `schema名.表名`
- **PostgreSQL / GaussDB 的 `conn_url` 必须带 `dbname`**，否则连接的是驱动默认库；这两种方言的库名**只**认 `conn_url`
- **Oracle 三种写法均支持**：`主机:端口/服务名`（最常用）、`tnsnames.ora` 中配好的别名、或 `(DESCRIPTION=(ADDRESS=...))` 完整描述符
- libpq 连接串也可使用 URI 形式：`postgresql://10.0.0.1:5432/mydb`（用户名与密码仍单独填写，不要写进 URI）

### 工作空间匹配规则

- `dir_path = '*'`（或空串）：**任意工作空间兜底数据源**，当前工作空间没有精确配置时自动启用
- `dir_path = 'D:\myproject'`：仅在该工作空间下打开会话时生效（正反斜杠均可）

多个项目连接不同库时按工作空间区分；只有一个项目时，使用 `'*'` 即可。

### 跨库查询语法（`db.table`）的实际行为

工具支持 `db_code.table_name` 写法，但**能否真正跨库取决于方言**：

| 方言 | 行为 |
|---|---|
| `mysql` | 完整支持。识别到限定库名后会**切换连接的默认库**再执行 |
| `oracle` / `dm` | 可用。解释为同一实例内的 `schema.table`，无需切换连接 |
| `postgres` / `gaussdb` | **不支持跨数据库**（PG 单连接内无法引用其它数据库，需 postgres_fdw / dblink） |

> 对 PG / GaussDB：要查另一个库请**再注册一条数据源**，用 `db_code` 参数指定。
> 另外，`information_schema`、`pg_catalog` 这类系统 schema 作为前缀时不会触发切库（MySQL）。

### 三个扩展列（用 DB Browser / GUI 维护）

| 列 | 默认 | 作用 |
|---|---|---|
| `db_schema` | 空 | 表结构查询按哪个 schema 过滤。留空时按方言取默认：mysql→`db_code`，dm→登录用户视图，pg/gaussdb→`current_schema()`，oracle→`USER`。SQL 中显式书写的 `schema.表名` 优先级最高 |
| `write_confirm` | `1` | `0` = 该数据源（开发库）写操作免确认，审计日志照旧记录；`1` = 需人工审核。与全局开关是"与"的关系，只能放宽不能收紧 |
| `created_at` | 空 | 创建时间（`YYYY-MM-DD HH:MM:SS`）。新增数据源时自动写入，编辑时保持不变；控制台按工作空间分组、组内创建时间倒序即基于此列。该列由程序自动补齐，无需手工维护 |

## 工具一览

共 **23 个工具**：

| 工具 | 用途 | 写操作需确认 |
|---|---|---|
| `query` | 只读查询（自动 LIMIT 截断、大结果自动摘要） | — |
| `execute` | 任意 SQL，支持多语句批量（全部成功才提交） | ✅ |
| `list_datasources` | 列出当前工作空间可用的数据源 | — |
| `refresh_datasources` | 强制刷新当前工作空间的数据源配置缓存 | — |
| `search_tables` | 按表名 / 注释模糊搜索表 | — |
| `get_schema_info` | 查表结构：字段、索引、约束 | — |
| `begin_transaction` | 开事务（可设 `idle_timeout` 放宽本事务空闲阈值） | — |
| `commit_transaction` | 提交事务 | — |
| `rollback_transaction` | 回滚事务 | — |
| `list_transactions` | 列活跃事务（含剩余空闲时间、是否即将过期） | — |
| `extend_transaction` | 事务续期：重置空闲计时、提升阈值（只升不降） | — |
| `export_csv` | 查询结果导 CSV（utf-8-sig，Excel 直接打开） | — |
| `import_csv` | CSV 导入表（按表头映射列名，分批插入，失败整批回滚） | ✅ |
| `dump_database` | 整库导出为 .sql（MySQL / PostgreSQL / GaussDB，EXE 使用内置客户端） | ✅ |
| `query_audit_log` | 查询审计日志（按工具名 / 数据源 / 天数过滤） | — |
| `explain_query` | 执行计划 + 自动诊断（全表扫描 / 索引未用 / filesort / 统计信息过期） | — |
| `slow_queries` | 慢查询与正在执行的语句（覆盖程度随方言而异） | — |
| `db_health` | 索引卫生检查（冗余 / 未用索引，只读诊断，绝不自动删） | — |
| `get_job_status` | 查询后台 Job 状态、进度和结果 | — |
| `list_jobs` | 列出当前进程的后台 Job | — |
| `cancel_job` | 取消正在运行或排队的后台 Job | — |
| `list_active_queries` | 列出正在执行的只读查询 | — |
| `cancel_query` | 取消指定 `query_id` 的只读查询 | — |

### 后台任务与查询取消

`export_csv`、`import_csv`、`dump_database` 支持 `background=true`：

1. 调用后立即返回 `job_id`
2. 用 `get_job_status` 查询进度、状态和结果
3. 用 `list_jobs` 查看全部后台任务
4. 用 `cancel_job` 取消任务

只读查询可传入自定义 `query_id`，然后通过 `list_active_queries` 查看、用 `cancel_query` 取消。MySQL、PostgreSQL、GaussDB 使用服务端取消；达梦暂不支持，Oracle 需要相应系统权限。

事务默认空闲 600 秒自动回滚放锁（`MCP_TXN_IDLE_TIMEOUT` 可调）；后台每 5 秒检查一次，事务被访问时也会校验是否已过期。超时事务由后台清理线程回滚并释放连接；过期的 `txn_id` 无法通过继续执行语句续活，只能重新开启事务。

## 安全设计

### 写操作确认（服务端强制，模型无法绕过）

`execute` / `import_csv` / `dump_database` 在真正接触数据库之前，服务端先弹出原生中文确认窗（「✓ 接受执行 / ✗ 拒绝」，Enter / Esc 快捷键，关闭窗口视为拒绝），tkinter 不可用时降级为 MCP 终端确认。弹窗附**影响行数预估**——在专用连接上试执行一遍、读取 rowcount、立即回滚，不提交（自增值可能被消耗、触发器会真实触发一次；介意可设 `MCP_WRITE_ESTIMATE=off`）。

### 审计日志

每条 SQL 操作按天落一行 JSON 到 `logs/audit-YYYYMMDD.jsonl`：项目名称、工作空间、工具名、数据源、完整 SQL（截断至 4000 字符）、状态、耗时、影响行数。`MCP_AUDIT_LOG_DIR=off` 可关闭。DataPilot 桌面界面右上角提供“审计日志”入口，可按项目、工作空间、工具、数据源、天数和条数筛选查看；MCP 客户端也可调用 `query_audit_log`。

### 只读守卫（三层，失败方向全是拒）

`query` / `export_csv` / `explain_query` 三个只读通道共用三层，全部通过才执行：

1. **正则快速拒**——前缀白名单 + 注释 / 字符串脱敏 + CTE 写检测 + 加锁子句拦截，`EXPLAIN ANALYZE DELETE ...` 这类剥壳后重新过门
2. **AST 解析验**——sqlglot 语法树判语句形态（第二意见，不靠枚举关键字），外加高危函数集（`pg_read_file` / `dblink` / `nextval` / `BENCHMARK` 这类"形态是 SELECT 但函数有副作用"的语句，正则和 AST 都容易漏的一类）
3. **数据库只读兜底**——查询时让数据库自身进入只读状态（MySQL / PG / GaussDB / Oracle / 达梦各有各的开法），服务端字符串判错了数据库也不让改

任何一层不可用时**如实降级并说明，不假装安全**：AST 判不了的语句（如达梦特有语法）放行并标注、库不认只读语法就跳过并在返回值 `note` 标注、sqlglot 未装则整个第二层关闭（必装依赖，启动时 warning 一次）。返回值统一带 `read_only_enforced`——其语义是"数据库级兜底有没有兜上"，**不是"有没有保护"**，前两层仍在工作。

完整契约与三条豁免路径（事务内 / EXPLAIN / 超时直连）见 [docs/configuration.md](docs/configuration.md#只读通道三层防线)。

### 返回体量硬顶（服务端强制）

`query` 的 `max_rows` 不超过 50000 行、`timeout` 不超过 600 秒，`export_csv` 的 `max_rows` 只能将 `MCP_EXPORT_MAX_ROWS` 往下调。这三个参数由模型自行决定传值，不设顶时传个 `max_rows=10000000` 会把上千万行整份塞进上下文、拖垮会话。超顶时**夹回硬顶并在返回值 `warning` 中说明**，不默默照做、也不静默改小。三个值均可用环境变量调整（见 [docs/configuration.md](docs/configuration.md)）。

### 连接健康看板

DataPilot 会记录每个数据源最近一次连接测试结果：

- 连接状态：正常 / 异常 / 未测试
- 连接延迟
- 服务器版本
- 最后测试时间
- 最后错误信息
- 当前连接池占用

点击「测试全部连接」可批量刷新状态。健康信息保存在 EXE 或源码根目录的 `datasource-health.json` 中，不包含密码。

### 密码存储

Windows 下，DataPilot 使用 DPAPI 加密保存数据源密码：

- SQLite 配置库和 MySQL 配置库写入的都是 `dpapi:` 加密串
- 只有当前 Windows 用户才能解密
- GUI、MCP、CLI 和迁移工具读取时自动解密
- 历史明文密码仍可读取，下次保存时自动升级为加密存储
- 非 Windows 环境（包括 Mac 版）不使用 DPAPI，密码以明文保存

> 加密可以降低配置库泄露风险，但配置文件本身仍不要外传；更换 Windows 用户或机器后，DPAPI 密文可能无法解密。

## 目录结构

```
db-auto-router/
├── db_mcp_router.py             # MCP 启动入口（.claude.json 引用此文件）
├── .env                         # 全部配置（模式切换 / 连接 / 各项开关与阈值），克隆后按需修改
├── requirements.txt             # 依赖清单
├── start_datasource_manager.bat # 双击启动 DataPilot Web UI 桌面控制台
├── .github/workflows/build-mac.yml  # Mac 版 GitHub Actions 构建工作流
├── db_auto_router/              # MCP 核心包（server / tools / 连接池 / SQL 守卫 / 事务 / 导出导入…）
├── tools/                       # 数据源维护工具（GUI / 命令行 / 模式迁移）
├── packaging/                   # 打包脚本与产物（与源码分离）
│   ├── build_exe.bat            # 标准单文件版一键打包入口
│   ├── build_exe.ps1            # 标准单文件版 PowerShell 打包脚本
│   ├── build_cached_exe.bat     # 缓存版一键打包入口
│   ├── build_cached_exe.ps1     # 缓存版 PowerShell 打包脚本
│   ├── build_cached_package.py  # 目录版压缩 + C# 缓存启动器构建
│   ├── cache_launcher.cs        # 单文件持久缓存启动器
│   ├── native_webview_host.cs   # C# 原生 WebView2 窗口宿主
│   ├── data-pilot.spec          # Windows PyInstaller 配置（onefile / onedir）
│   ├── data-pilot-mac.spec      # Mac PyInstaller 配置（DataPilot.app）
│   ├── build_mac_app.sh         # Mac 一键构建脚本（本地与 GitHub Actions 共用）
│   ├── profiles/                # 脱敏构建模式（sqlite / mysql）
│   ├── vendor/mysql-client/     # 内置 mysqldump 与许可证
│   ├── vendor/pg-client/        # 内置 pg_dump、依赖 DLL 与许可证
│   ├── vendor/THIRD-PARTY-NOTICES.md  # 内置客户端与 DLL 的第三方许可证声明
│   ├── build/                   # PyInstaller 中间文件（每次构建重新生成）
│   └── dist/
│       ├── SQLite-v5.0.0-cached/
│       │   └── DataPilot.exe    # SQLite 缓存版
│       └── MySQL-v5.0.0-cached/
│           └── DataPilot.exe    # MySQL 缓存版
├── docs/                        # configuration.md、mysql_config.sql、sqlite_template.sql
├── data/
│   └── datasources.db           # SQLite 配置库（sqlite 模式的数据源存储，首次运行自动创建）
└── logs/                        # 审计日志（每条 SQL 一行 JSON）
```

## 常见问题

- **`dump_database` 报错找不到命令？** EXE 已内置 `mysqldump` 和 `pg_dump`，通常不会出现；如果手动替换过 vendor 文件或使用源码模式，请确认对应客户端可运行且在 PATH 中
- **查询报"驱动缺失"？** 按报错中的 pip 命令安装对应驱动即可，装完无需重启
- **EXE 里点「安装驱动」提示“EXE 版已内置全部数据库驱动”？** 打包版已内置驱动，出现该提示说明当前 EXE 打包不完整，请换用最新版 `DataPilot.exe`
- **启动时提示“检测到另一个版本的 DataPilot 正在运行”？** 说明旧版本或其他目录下的 DataPilot 还开着。选「是」会关闭它并启动新版本，选「否」只唤醒已有窗口
- **数据预览提示“无法解码的字段”？** 该表的某些字段存有与数据库字符集不一致的内容。按提示在 SQL 查询中排除这些字段，即可查看其余数据
- **Mac 上双击 DataPilot.app 没反应或被拦截？** 第一次请右键 → 打开。仍打不开时，确认压缩包是在 Mac 上解压的，而不是在 Windows 上解压后再拷贝
- **PG / GaussDB 上查别的库报"关系不存在"？** PG 单连接不能跨库，再注册一条数据源并用 `db_code` 参数指定
- **改了配置不生效？** 外部工具改完最迟 2 秒后自动生效（`MCP_CONFIG_PROBE_TTL`）；`refresh_datasources` 可强制立即全量重读
- **换电脑？** 整个文件夹拷过去（无写死路径），新电脑装 Python + 依赖，`.claude.json` 中改 `db_mcp_router.py` 的绝对路径，双击 bat 核对数据源

## 深入配置

完整环境变量参考（连接池 / 重试 / 摘要 / 事务 / 导出批量 / 审计 / 确认通道……）、配置变更生效机制、影响行数预估的边界、慢查询工具的前置条件，见 **[docs/configuration.md](docs/configuration.md)**。
