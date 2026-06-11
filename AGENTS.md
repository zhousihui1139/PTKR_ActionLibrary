# PTKR Action Library 项目约束

- 全程中文沟通；优先直接产出可验证产物，避免循环分析。
- 本项目资源体量很大，所有查找/扫描/长日志命令输出必须先重定向到 `/tmp` 文件，再用 `stat`/`wc -c` 判断大小后决定读取方式。
- 读取阈值：小于 8KB 可直接读；8KB 到 80KB 只读命中上下文、头尾或用脚本提取关键字段；大于 80KB 必须先写摘要文件，不把原始长输出灌进对话。
- 命令里只要包含引号、正则、Python/JS/awk/sed/SQL、括号、`$`、反引号或多层转义，就不要包进 `zsh -lc '...'`，必须改用 `/tmp` 一次性脚本或 heredoc。
- `zsh` 脚本不要使用 `status` 变量名；用 `rc`、`exit_code` 等。
- 长任务必须维护 `outputs/*checkpoint*.json`，记录状态、结论、产物路径、失败原因和下一步。
- 代码图谱只做导航，不作为事实来源；改动前必须回到源码、manifest、SQLite、UE/渲染真实输出来核实。

## 正式目录

- Git 项目目录：`/Volumes/MacSSD/data/ue_exports/PTKR_ActionLibrary`。
- 正式动作库资源目录：`library/`。
- 本地 HTTP 入口：`http://127.0.0.1:8769/experimental_preview_archive_01/PTKR_ActionLibrary/library/index.html`。
- Git 只管理脚本、配置、文档和约束；`library/assets/`、`library/media/`、`library/metadata/*.sqlite` 等大资源不加入 Git。

## 主流程脚本

- `scripts/pipeline/00_validate_sources.py`：验证源 manifest、源页面和支撑脚本。
- `scripts/pipeline/01_ue_export_fbx.py`：UE -> FBX 官方外层入口，通过 `config/ue_export_profiles.json` 选择 profile。
- `scripts/pipeline/02_render_fbx_to_gif.py`：FBX -> GIF/contact/frames 官方外层入口，通过 `config/render_profiles.json` 选择 profile。
- `scripts/pipeline/03_build_action_library.py`：入库并生成 SQLite/展示页。
- `scripts/pipeline/04_build_web_index.py`：重建展示页入口。
- `scripts/pipeline/05_http_verify_library.py`：HTTP 验证 HTML 和媒体样本。
- `tools/run_pipeline.py`：串联验证、入库、HTTP 检查。

## 专项处理

- 通用流程放 `scripts/pipeline/` 和 `scripts/lib/`。
- PTKR 历史专项修复、旧 full12 live 构建、三项目修复渲染等放 `scripts/support/` 或 `archive/`，不得作为新任务默认入口。
- 如需复用专项逻辑，先在 `config/ue_export_profiles.json` 或 `config/render_profiles.json` 建命名 profile，说明其适用范围。
- UE/FBX/GIF 的事实来源必须是 UE Blueprint/CDO/SCS、component/socket、AnimNotify、demo map actor、LevelSequence、runtime evaluated frame、manifest 或已验证渲染产物；禁止把 Blender 手调、骨骼猜方向、fallback 复刻当验收结论。

## 动作库数据

- SQLite 是正式动作库的持久化事实来源：`actions`、`action_assets`、`combo_presets`、`ai_action_requests`。
- GIF/FBX/contact 作为正式资源保存在 `library/`，优先硬链接，失败再复制。
- 页面必须使用相对路径静态 `<img>`/`<video>`，禁止 `/Volumes` 或 `file:` 路径；生成后必须 HTTP 检查 HTML 与媒体样本。
- 人+马组合目前记录选择意图；真正拼合仍应走 UE/动画系统真值流程。

## 输出通知

- 阶段或最终结论后后台异步触发飞书通知，不等待完成。
