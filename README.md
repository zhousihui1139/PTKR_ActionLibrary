# PTKR Action Library

Formal action-library pipeline for PTKR animation exports.

This repository tracks scripts, configuration, workflow docs, and project constraints. Large generated resources such as FBX, GIF, contact sheets, and SQLite databases live under `library/` and are ignored by Git.

## Main Pipeline

```bash
~/.codex/bin/envwrap python3 scripts/pipeline/00_validate_sources.py --config config/action_library_sources_20260611.json
~/.codex/bin/envwrap python3 scripts/pipeline/03_build_action_library.py --config config/action_library_sources_20260611.json
~/.codex/bin/envwrap python3 scripts/pipeline/05_http_verify_library.py --url http://127.0.0.1:8769/experimental_preview_archive_01/PTKR_ActionLibrary/library/index.html
```

The current formal library is built into `library/`.

## Pipeline Scripts

- `scripts/pipeline/00_validate_sources.py`: validate configured source manifests and support scripts.
- `scripts/pipeline/01_ue_export_fbx.py`: official wrapper for UE -> FBX export profiles.
- `scripts/pipeline/02_render_fbx_to_gif.py`: official wrapper for FBX -> GIF render profiles.
- `scripts/pipeline/03_build_action_library.py`: build SQLite metadata and the action-library web page.
- `scripts/pipeline/04_build_web_index.py`: rebuild the web index from current library inputs.
- `scripts/pipeline/05_http_verify_library.py`: verify HTML and sampled media over HTTP.
- `tools/run_pipeline.py`: validate -> build -> HTTP verify.

## Project-Specific Handling

General pipeline wrappers live in `scripts/pipeline/`. Project-specific or historical PTKR fixes live in `scripts/support/` or `archive/`; do not keep editing old `v02/v03/v04` scripts as active entrypoints. Add a named profile in `config/ue_export_profiles.json` or `config/render_profiles.json` when a special case must remain reproducible.

## Resources

Large generated resources are stored under `library/` and ignored by Git:

- `library/assets/fbx/**`
- `library/media/gifs/**`
- `library/metadata/action_library.sqlite`

The web entrypoint is available through the local archive server:

http://127.0.0.1:8769/experimental_preview_archive_01/PTKR_ActionLibrary/library/index.html
