# PTKR Action Library Repo Map

> 只做导航，不作为事实来源。任何结论都要回到源码、manifest、SQLite、UE 导出或 HTTP 检查核实。

## 工作区

- Git 项目：`/Volumes/MacSSD/data/ue_exports/PTKR_ActionLibrary`
- 正式资源：`/Volumes/MacSSD/data/ue_exports/PTKR_ActionLibrary/library`
- 本地 HTTP：`http://127.0.0.1:8769/experimental_preview_archive_01/PTKR_ActionLibrary/library/index.html`
- 测试源管线：`/Volumes/MacSSD/data/ue_exports/PTKR_AssetExportTest/ue_asset_group_bake_pipeline`
- UE 工程：`/Volumes/MacSSD/data/ue_projects/PTKR_AssetExportTest/PTKR_AssetExportTest.uproject`
- UE 5.3 命令：`/Volumes/MacSSD/Applications/UE_5.3/Engine/Binaries/Mac/UnrealEditor-Cmd`

## 主流程

1. `scripts/pipeline/00_validate_sources.py`
2. `scripts/pipeline/01_ue_export_fbx.py`
3. `scripts/pipeline/02_render_fbx_to_gif.py`
4. `scripts/pipeline/03_build_action_library.py`
5. `scripts/pipeline/04_build_web_index.py`
6. `scripts/pipeline/05_http_verify_library.py`

## 配置

- Source config：`config/action_library_sources_20260611.json`
- UE export profiles：`config/ue_export_profiles.json`
- Render profiles：`config/render_profiles.json`

## 数据

- SQLite：`library/metadata/action_library.sqlite`
- GIF：`library/media/gifs/**`
- FBX：`library/assets/fbx/**`
- Build report：`library/metadata/build_report.json`

这些资源不加入 Git 管理，以 `.gitignore` 为准。

## 历史专项

- `scripts/support/build_full12_live_index_with_fixed_three_project.py`
- `scripts/support/build_ptkr_action_library.py`
- `scripts/support/render_three_project_fixed_uniform_cap.py`
- `archive/scripts_20260611_044613/**`

历史专项只通过明确 profile 或 support wrapper 复用，不作为新任务默认入口。
