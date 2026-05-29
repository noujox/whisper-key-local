# Proposal: Vulkan GPU Support for whisper.cpp Engine

## Intent

CPU-only whisper.cpp inference is ~3-5x slower than GPU. Vulkan SDK, MSVC, and a working standalone whisper.cpp Vulkan build already exist. This change builds pywhispercpp from source with `GGML_VULKAN=1`, reusing existing toolchain, to enable GPU-accelerated transcription without engine API changes.

## Scope

### In Scope
- Build pywhispercpp from source with Vulkan support (Ninja + VS dev prompt)
- Update `pyproject.toml` install strategy for Vulkan-aware pip install
- Optionally vendor pre-built wheel for repeatable installs

### Out of Scope
- Engine API changes (`whisper_cpp_engine.py` stays as-is)
- CUDA/ROCm/other GPU backends
- Model format migration (still ggml)

## Capabilities

### New Capabilities
None.

### Modified Capabilities
None — existing `whisper-cpp-engine` spec already describes GPU-resident models. This change fulfills that requirement without spec-level changes.

## Approach

1. **Primary**: From VS Developer Command Prompt, run `set CMAKE_GENERATOR=Ninja && GGML_VULKAN=1 pip install pywhispercpp --no-cache --force-reinstall -v`
2. **Fallback**: If env var pollution breaks the build, clone pywhispercpp, patch `setup.py` to pass `-GNinja` for MSVC (line ~89), install from local checkout
3. **Wheel option**: After first successful build, produce `.whl` for repeatable offline installs

Reuse pre-existing assets: `ggml-vulkan.dll`, `ggml-vulkan-shaders.hpp`, `vulkan-shaders-gen.exe` from `C:\Users\darko\tools\whisper.cpp\build\`.

## Affected Areas

| Area | Impact | Description |
|------|--------|-------------|
| `pyproject.toml` | Modified | Dependency install strategy updated for Vulkan build |
| `src/whisper_key/whisper_cpp_engine.py` | None | No code changes needed |
| `openspec/specs/whisper-cpp-engine/spec.md` | None | Already references GPU behavior |

## Risks

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| MSVC detection fails outside VS dev prompt | Med | Document prerequisite; configure env first |
| setup.py dumps all env vars into CMake args | Med | Patch setup.py to filter env; use explicit `-D` flags |
| First build takes 5-15 min | Low | One-time cost; cache wheels for subsequent installs |
| MAX_PATH on deep pip temp dirs | Low | Use Ninja (flat build tree) instead of MSBuild |

## Rollback Plan

Revert `pyproject.toml` changes. Run `pip uninstall pywhispercpp -y && pip install pywhispercpp>=1.4.1` to restore CPU-only wheel from PyPI.

## Dependencies

- Vulkan SDK 1.3.296 (installed)
- MSVC 19.44 + VS 2022 Build Tools (installed)
- CMake + Ninja (available via VS dev prompt)
- Pre-existing whisper.cpp Vulkan build at `C:\Users\darko\tools\whisper.cpp\build\`

## Success Criteria

- [ ] `pip install pywhispercpp` completes with `GGML_VULKAN=1` (exit code 0)
- [ ] `whisper_cpp_engine.py` loads a model and transcribes audio using GPU backend
- [ ] Inference latency is measurably lower than CPU baseline
