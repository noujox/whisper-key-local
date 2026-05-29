# Design: Vulkan GPU Support for whisper.cpp Engine

## Technical Approach

Zero engine changes. A build script (`scripts/build-vulkan.ps1`) activates the VS Developer Command Prompt, sets `GGML_VULKAN=1` + `CMAKE_GENERATOR=Ninja`, and builds pywhispercpp from source. The resulting `.whl` is cached locally for repeatable installs. The `pyproject.toml` stays unchanged — CPU installs via PyPI wheel, GPU via the script.

```
CPU path:  pip install -e .           → PyPI wheel (CPU ggml)
GPU path:  scripts/build-vulkan.ps1   → source build (Vulkan ggml)
                                         ↓
                                    pywhispercpp built with GGML_VULKAN=1
                                         ↓
                                    project installed with pip install -e .
```

## Architecture Decisions

| Decision | Choice | Alternatives | Rationale |
|----------|--------|-------------|-----------|
| Build environment | Auto-script VS dev prompt via `vswhere` | Manual prompt, PEP 517 hooks | One command for all users. Embeds VS env activation + build + wheel caching in a single `.ps1` |
| Dependency declaration | Keep `pyproject.toml` CPU default (`pywhispercpp>=1.4.1`) | Remove from deps, extras `[vulkan]` | Zero friction for CPU users. Script re-installs over the PyPI wheel with `--force-reinstall` |
| Version pin | Pin to `absadiki/pywhispercpp@2c1f8b1` (latest tested) | Version tag, branch | Commits are immutable. Reproducible builds |
| Wheel distribution | Local cache only (`$LOCALAPPDATA\whisper-key\wheels\`) | Commit to repo, GH releases | Wheels are ~50MB+ — git bloat. Local cache suffices for single-user scenario |
| Rollback | `scripts/rollback-cpu.ps1` | Virtual env per mode | Simplest approach. `pip uninstall + pip install` restores CPU wheel |
| No engine changes | Confirmed — no API changes needed | — | pywhispercpp abstracts the ggml backend. GPU vs CPU is a build-time choice, invisible to Python |
| Shader generation | Standard ggml build handles it | Vendor pre-generated `ggml-vulkan-shaders.hpp` | The existing CMake ExternalProject path works. Vendor only if build fails |

## Build Flow

```
scripts/build-vulkan.ps1
 │
 ├── 1. vswhere → locate VS 2022 installation
 ├── 2. Import-VsDevShell.ps1 → activate MSVC env
 ├── 3. $env:CMAKE_GENERATOR = "Ninja"
 ├── 4. $env:GGML_VULKAN = "1"
 ├── 5. pip install pywhispercpp --no-cache-dir --force-reinstall -v
 │        │
 │        ├── CMake downloads ggml (ExternalProject)
 │        ├── ggml compiles WITH GGML_VULKAN=1
 │        ├── vulkan-shaders-gen.exe generates shaders
 │        └── output: pywhispercpp*.pyd linked against ggml-vulkan
 │
 ├── 6. Copy .whl → $LOCALAPPDATA\whisper-key\wheels\
 └── 7. pip install -e .  (project — skips pywhispercpp, already satisfied)
```

## File Changes

| File | Action | Description |
|------|--------|-------------|
| `scripts/build-vulkan.ps1` | Create | VS dev env → Ninja → GGML_VULKAN=1 → pip install → cache wheel |
| `scripts/rollback-cpu.ps1` | Create | pip uninstall pywhispercpp → pip install CPU wheel from PyPI |
| `README.md` | Modify | Add GPU prerequisites section (Vulkan SDK, VS 2022, Ninja, CMake) |
| `pyproject.toml` | None | Stays unchanged — CPU default via PyPI |

## Interfaces / Contracts

No new Python interfaces. The platform abstraction contract (`hardware_detection.py` → `platform/windows/gpu.py`) already detects GPU vendors — but only for NVIDIA (CUDA) and AMD (HIP). Vulkan detection is not added in this change because:
- Vulkan is a compile-time ggml backend switch, not a runtime one
- pywhispercpp doesn't expose a device selection API
- The engine's `device="cpu"` parameter is unused and ignored

## Testing Strategy

| Layer | What to Test | Approach |
|-------|-------------|----------|
| Build | Script exits 0 with Vulkan-enabled wheel | Manual smoke test: run `scripts/build-vulkan.ps1` |
| Runtime | Engine transcribes with GPU backend | Manual test: `python -c "from whisper_key.whisper_cpp_engine import WhisperCppEngine; e=WhisperCppEngine(); t=e.transcribe_audio(...)"` |
| Performance | Inference latency < CPU baseline | Compare before/after on same audio file (no formal bench) |

## Migration / Rollout

No migration required. Existing models (ggml format) work identically. Rollback: run `scripts/rollback-cpu.ps1` — uninstalls pywhispercpp, re-installs CPU wheel from PyPI.

## Open Questions

- [ ] Does pywhispercpp's CMake properly find Vulkan SDK when `GGML_VULKAN=1` is set? Needs first build attempt to verify
- [ ] Does the VS dev prompt activation via `vswhere` + `Import-VsDevShell.ps1` reliably set all required env vars? Test on clean PS session
- [ ] Can `pywhispercpp` be pointed at a pre-existing ggml source with pre-generated shaders to skip the ExternalProject download? Low priority — only if first build is too slow
