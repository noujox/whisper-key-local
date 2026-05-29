# Proposal: Native whisper.cpp Python Bindings

## Intent

Eliminate the ~2.5s model load overhead per transcription by keeping the model resident in GPU memory via `pywhispercpp` native Python bindings instead of spawning `whisper-cli.exe` as a subprocess.

## Scope

### In Scope
1. Rewrite `WhisperCppEngine` to use `pywhispercpp.Model` directly (no temp WAV, no subprocess)
2. Add `pywhispercpp` to `pyproject.toml` dependencies
3. Simplify config: remove `cpp_binary`, keep `cpp_model_dir`
4. Update factory in `whisper_engine.py` to drop `binary_path`
5. Create feature branch for this change

### Out of Scope
- Switching default `engine_type` (stays `whisper_cpp`)
- Adding test infrastructure (none exist in project)
- macOS/multi-platform pywhispercpp build (Windows Vulkan only)

## Capabilities

### New Capabilities
- `whisper-cpp-engine`: Native whisper.cpp engine using pywhispercpp bindings with GPU-resident model, numpy audio input, beam search, and hotword support

### Modified Capabilities
None — no existing specs in `openspec/specs/`.

## Approach

Replace subprocess-based `WhisperCppEngine` with a class that holds a `pywhispercpp.Model` instance. Model is loaded once in `__init__` (synchronous, wrapped in thread for progress callbacks), then `transcribe_audio()` passes `np.ndarray` audio directly. Model persists in GPU memory for the engine's lifetime. Vulkan backend via `GGML_VULKAN=1 pip install git+https://github.com/absadiki/pywhispercpp`.

## Affected Areas

| Area | Impact | Description |
|------|--------|-------------|
| `src/whisper_key/whisper_cpp_engine.py` | Rewrite | ~294 → ~150 loc, drop subprocess/WAV, use pywhispercpp.Model |
| `src/whisper_key/whisper_engine.py` | Minor | Remove `binary_path` param from factory |
| `pyproject.toml` | Modify | Add `pywhispercpp` dependency |
| `src/whisper_key/config.defaults.yaml` | Modify | Remove `cpp_binary`, keep `cpp_model_dir` |

## Risks

| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Vulkan source build fails (CMake/Vulkan SDK) | Medium | Fall back to CPU-only pre-built wheel; document prerequisites |
| pywhispercpp whisper.cpp version divergence | Low | Accepts direct model paths — models are compatible regardless |
| Async model loading without blocking UI | Medium | Wrap `Model.__init__` in background thread, report via callback |
| GPU memory leak on engine disposal | Low | Add explicit `.close()` or context manager in wrapper class |

## Rollback Plan

Revert the feature branch. The old `whisper_cpp_engine.py` is preserved in git history. The `cpp_binary` config key is already ignored if absent — no migration needed.

## Dependencies

- `pywhispercpp ≥ 1.4.1` (source install with `GGML_VULKAN=1`)
- Vulkan SDK, CMake, MSVC build tools (already present)

## Success Criteria

- [ ] First transcription after engine init: <1s (vs ~4s current)
- [ ] Subsequent transcriptions: <1.5s for ~3s audio
- [ ] Model persists across calls — no reload between transcriptions
- [ ] All existing config works: language, beam_size, initial_prompt, hotwords
