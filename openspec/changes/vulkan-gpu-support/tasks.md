# Tasks: Vulkan GPU Support

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | 80-120 |
| 400-line budget risk | Low |
| Chained PRs recommended | No |
| Suggested split | Single PR |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending |

Decision needed before apply: Yes
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

## Phase 1: Build Script

- [x] 1.1 Create `scripts/build-vulkan.ps1` — auto-activate VS dev prompt via `vswhere` + `vcvarsall.bat`
- [x] 1.2 Add build logic: `CMAKE_GENERATOR=Ninja`, `GGML_VULKAN=1`, pin `pywhispercpp==1.4.1`, pip install with `--force-reinstall`
- [x] 1.3 Add wheel caching: copy `.whl` to `scripts/wheels/`, skip rebuild if cached

## Phase 2: Rollback Script

- [x] 2.1 Create `scripts/rollback-vulkan.ps1` — `pip install pywhispercpp==1.4.1 --force-reinstall`, clear wheel cache

## Phase 3: Documentation

- [x] 3.1 Update `README.md` — add GPU prerequisites section (Vulkan SDK, VS 2022 Build Tools) and setup/rollback instructions

## Phase 4: Manual Verification

- [ ] 4.1 Run `scripts/build-vulkan.ps1` — confirm exit code 0, `.whl` produced, `GGML_VULKAN=1` in build log
- [ ] 4.2 Smoke test: `WhisperCppEngine().transcribe_audio(...)` — confirm `whisper_backend_init_gpu: 1` in logs, transcription works
- [ ] 4.3 Run `scripts/rollback-vulkan.ps1` — confirm CPU wheel restored, engine loads and transcribes without Vulkan
