# 第三方组件声明（Third-Party Notices）

本目录随 DataPilot 分发以下第三方二进制组件，仅用于 `dump_database` 工具：运行时作为**独立子进程**调用，不与本项目代码链接或合并。各组件版权归其原作者所有，按各自许可证条款分发。

## MySQL Client（`packaging/vendor/mysql-client/`）

| 文件 | 组件 | 版本 | 许可证 | 官方来源 |
|---|---|---|---|---|
| `mysqldump.exe` | MySQL 客户端工具 mysqldump | 5.7.44 (10.13 Distrib, Win64) | **GPL-2.0**（全文见同目录 `LICENSE`） | https://dev.mysql.com/downloads/mysql/5.7.html |

分发义务说明：GPLv2 要求随二进制提供许可证全文（已附 `LICENSE`），并提供对应源码的获取方式——MySQL 5.7.44 源码可从上述官方下载页的 "Source Code" 项获取。本组件以独立可执行文件形式分发，属于聚合（mere aggregation），不构成本项目代码的衍生作品。

## PostgreSQL Client（`packaging/vendor/pg-client/`）

主程序与依赖库随 PostgreSQL 16.4 Windows x64 官方二进制（EDB 构建）分发，来源：
https://www.enterprisedb.com/download-postgresql-binaries
源码获取：https://www.postgresql.org/ftp/source/（16.4）

| 文件 | 组件 | 许可证 | 官方来源 |
|---|---|---|---|
| `pg_dump.exe` | PostgreSQL pg_dump | **PostgreSQL License**（全文见同目录 `LICENSE`） | https://www.postgresql.org/ |
| `libpq.dll` | PostgreSQL 客户端库 | PostgreSQL License | https://www.postgresql.org/ |
| `libssl-3-x64.dll`、`libcrypto-3-x64.dll` | OpenSSL 3.x | **Apache License 2.0** | https://www.openssl.org/source/ |
| `libiconv-2.dll` | GNU libiconv | **LGPL-2.1-or-later** | https://www.gnu.org/software/libiconv/ |
| `libintl-9.dll` | GNU gettext 运行时 | **LGPL-2.1-or-later** | https://www.gnu.org/software/gettext/ |
| `liblz4.dll` | LZ4 | **BSD-2-Clause** | https://github.com/lz4/lz4 |
| `libzstd.dll` | Zstandard | **BSD-3-Clause**（另有 GPL-2.0 双许可，此处按 BSD 分发） | https://github.com/facebook/zstd |
| `zlib1.dll` | zlib | **zlib License** | https://zlib.net/ |
| `libwinpthread-1.dll` | mingw-w64 winpthreads 运行时 | **MIT 风格 / 公共领域** | https://mingw-w64.org/ |

依赖库分发说明：

- 上述库均以**独立动态库（DLL）**形式原样分发，未静态链接进本项目，满足 LGPL 允许替换库的要求。
- 各许可证全文可通过对应官方链接获取；如需随分发包附带全文副本，可从上述链接下载后放入本目录。

## 汇总

本项目代码不包含上述组件的任何源代码，仅调用其命令行功能。分发本仓库或其构建产物时，请保留本文件及各组件目录下的 `LICENSE` / `README.txt`。
