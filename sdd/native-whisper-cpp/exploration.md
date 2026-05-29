## Exploration: Native whisper.cpp Python Bindings

### Current State

`WhisperCppEngine` (`src/whisper_key/whisper_cpp_engine.py`) writes audio data to a temp WAV file, then spawns `whisper-cli.exe` as a subprocess for every transcription. The model is loaded from scratch each time (~2.5s), even though the binary was compiled with Vulkan for AMD GPU support. The engine is instantiated by `create_whisper_engine()` in `whisper_engine.py` when `engine_type == "whisper_cpp"`.

Key pain points:
- ~2.5s per transcription from model load, even for tiny/base models
- Temp WAV file I/O for every transcription
- Subprocess overhead (process spawn, stdout parsing)
- No model persistence in GPU memory between calls

### Affected Areas

- `src/whisper_key/whisper_cpp_engine.py` — **full rewrite**: replace subprocess + WAV with native bindings
- `src/whisper_key/whisper_engine.py` — minor: factory `create_whisper_engine()` still dispatches on `engine_type == "whisper_cpp"`, but no longer needs `binary_path`/`model_dir` params (they become `model_dir` only)
- `src/whisper_key/config.defaults.yaml` — **update**: `cpp_binary` and `cpp_model_dir` can be simplified — `cpp_model_dir` stays, `cpp_binary` becomes obsolete
- `pyproject.toml` — **add dependency**: `pywhispercpp` to dependencies
- `C:\Users\darko\tools\whisper.cpp\` — models directory, already has: `ggml-base.bin`, `ggml-large-v3-turbo.bin`, `ggml-medium.bin`

### Binding Research Results

Four Python binding options were investigated:

#### 1. pywhispercpp (abdeladim-s) ⭐ RECOMMENDED

| Property | Value |
|----------|-------|
| PyPI package | `pywhispercpp` |
| Latest version | **1.4.1** (Dec 30, 2025) |
| pip install | `pip install pywhispercpp` (CPU-only pre-built wheel on PyPI) |
| Vulkan install | `GGML_VULKAN=1 pip install git+https://github.com/absadiki/pywhispercpp` |
| Python compat | >= 3.8 |
| GitHub stars | ~337 |
| Maintenance | Active — last commit ~4 days ago |
| whisper.cpp submodule | Commit `9386f23` (recent, actively updated) |
| Binding tech | Pybind11 (C++ → Python) |
| GPU backends | Vulkan, CUDA, CoreML, OpenVINO |

**API fit analysis:**
- `Model(model_path, language="es", **params)` — constructor accepts direct ggml model path OR model name (auto-downloads). `params` maps to whisper.cpp params dict.
- `model.transcribe(np_array)` — passes numpy array directly. No WAV file needed.
- `model.transcribe("file.wav")` — also accepts file path string.
- Returns `List[Segment]` with `.text`, `.t0`, `.t1`.
- Model stays loaded in memory for lifetime of `Model` object. Context is freed in `__del__`.
- `language` param: set to `"es"` or `""`/`None`/`"auto"` for auto-detect.
- `initial_prompt` param: supported via whisper.cpp params — can be used for hotwords (comma-separated terms as prompt bias).
- `beam_search` param: `{"beam_size": 5}` works.
- **No explicit hotwords param** — but `initial_prompt` serves the same purpose in whisper.cpp.
- `n_threads` param: default `min(4, available_hardware_concurrency)`.
- Built-in VAD via `vad=True` + `vad_model_path`.
- `redirect_whispercpp_logs_to` for log control.

**Vulkan requirement**:
- Pre-built PyPI wheels are CPU-only.
- Vulkan requires source install: `GGML_VULKAN=1 pip install git+https://github.com/absadiki/pywhispercpp`
- Requires: Vulkan SDK, CMake, C++ build tools (same prerequisites the user already has for building whisper-cli.exe with Vulkan).

#### 2. whispercpp (aarnphm)

| Property | Value |
|----------|-------|
| PyPI package | `whispercpp` |
| Latest version | 0.0.17 (Mar 2023) |
| Status | **Abandoned** — no releases since 2023 |
| Stars | ~344 |
| API | `Whisper.from_pretrained("tiny.en")` only — no local model path support |
| Vulkan | Not documented |
| Verdict | **NOT suitable** — abandoned, no local model loading, no Vulkan |

#### 3. whisper-cpp-python (carloscdias)

| Property | Value |
|----------|-------|
| PyPI package | `whisper-cpp-python` |
| Latest version | 0.2.0 (May 2023) |
| Status | **Abandoned** — no releases since 2023 |
| API | `Whisper(model_path)` supports local path; model stays loaded |
| GPU | Only macOS wheels published; no Vulkan/CUDA documented |
| Verdict | **NOT suitable** — abandoned, no Windows GPU support |

#### 4. whispercpp.py (lightmare)

| Property | Value |
|----------|-------|
| Repo | `git.ecker.tech/lightmare/whispercpp.py` |
| Latest commit | Mar 2023 |
| whisper.cpp | v1.2.1 (extremely outdated) |
| Binding tech | Cython |
| Status | **Abandoned** |
| Verdict | **NOT suitable** — whisper.cpp version is 2+ years behind, no GPU support |

### Approaches

1. **pywhispercpp (RECOMMENDED)** — Replace `WhisperCppEngine` to use `pywhispercpp.Model` directly
   - Pros: Actively maintained; clean Pythonic API; numpy array input (no WAV); model stays in GPU memory; supports Vulkan; pip-installable; beam_search, language, initial_prompt all supported; VAD built-in
   - Cons: Vulkan requires source install (not a simple `pip install`); no dedicated hotwords param (use `initial_prompt`); whisper.cpp version pinned to submodule (but user can point to their own compiled whisper.dll via the binding build)
   - Effort: **Medium** — rewrite one file (~294 lines → ~150 lines); add dependency to pyproject.toml; update config defaults; test Vulkan path

2. **Direct ctypes/cffi bindings** — Write custom Python bindings using `ctypes` or `cffi` against the `whisper.dll` that already exists at `C:\Users\darko\tools\whisper.cpp\build\bin\`
   - Pros: No new pip dependencies; full control; can use the already-compiled Vulkan whisper.dll directly; no extra build step
   - Cons: Significant effort to write and maintain; fragile (struct layout changes across whisper.cpp versions); no Pythonic API; need to manage the C API's memory/mel/context manually; no community fixes
   - Effort: **High** — ~300-400 lines of ctypes wrappers + maintenance burden

3. **Keep subprocess, add model caching** — Keep current whisper-cli.exe approach but add a long-running whisper-server process that keeps the model loaded
   - Pros: Minimal code changes; no new dependencies; already works
   - Cons: Still has subprocess IPC overhead; whisper.cpp's `server` example may not map cleanly; adds complexity of managing a long-running child process; doesn't eliminate WAV file writing
   - Effort: **Medium-High** — server management + IPC protocol + error handling

### Recommendation

**Use pywhispercpp (approach 1).** It's the only actively maintained binding that meets all requirements:

1. **Model persistence**: `Model` object keeps the whisper.cpp context in memory across `transcribe()` calls
2. **Vulkan on Windows**: `GGML_VULKAN=1` build flag works with AMD RX 6600 (Vulkan is cross-vendor)
3. **Spanish**: `language="es"` parameter
4. **Beam search**: `beam_search={"beam_size": 5}` via params
5. **Hotwords**: Use `initial_prompt` with hotwords as a comma-separated string (equivalent to whisper.cpp `--prompt`)
6. **No WAV files**: `transcribe(numpy_array)` accepts audio data directly
7. **pip-installable**: `GGML_VULKAN=1 pip install git+https://github.com/absadiki/pywhispercpp` — source build is required for Vulkan, but the prerequisites (Vulkan SDK, CMake, MSVC) already exist on this system

**Architecture for the new WhisperCppEngine:**

```python
from pywhispercpp.model import Model

class WhisperCppEngine:
    def __init__(self, model_key, language, beam_size, initial_prompt, hotwords, model_dir, ...):
        model_path = resolve_ggml_path(model_key, model_dir)
        self._model = Model(
            model_path,
            language=language or "auto",
            n_threads=...,          # min(4, cpu_count) or configurable
            initial_prompt=build_prompt(initial_prompt, hotwords),
            beam_search={"beam_size": beam_size} if beam_size > 1 else None,
            # No need for wav temp files
        )

    def transcribe_audio(self, audio_data: np.ndarray) -> Optional[str]:
        segments = self._model.transcribe(audio_data)
        return " ".join(s.text for s in segments).strip()
```

For `change_model` (async), we'd need to create a new `Model` instance in a background thread and swap atomically.

**Installation doc update needed:** The Vulkan build step for pywhispercpp should be documented: requires Vulkan SDK, CMake, and Visual Studio Build Tools — which users already need for building whisper.cpp itself.

### Risks

- **Vulkan source build**: If the user's system doesn't have CMake or Vulkan SDK properly configured, the `GGML_VULKAN=1 pip install` will fail. **Mitigation**: Fall back to CPU-only via `pip install pywhispercpp` (pre-built wheel), or document the prerequisites clearly.
- **whisper.cpp version divergence**: pywhispercpp pins its own whisper.cpp submodule. If the user has a custom whisper.cpp build with specific patches, the binding's version may differ. **Mitigation**: pywhispercpp's `resolve_model_path` accepts direct model paths, so models are compatible regardless. The binding links its own compiled whisper.cpp, not the user's existing `whisper-cli.exe`.
- **Hotword fidelity**: whisper.cpp's hotword support works via `initial_prompt` (token bias), not a dedicated hotword mechanism like faster-whisper. **Mitigation**: Same behavior as the current `--prompt` CLI flag — the current implementation also uses prompt injection, so there's no regression.
- **Async model loading**: Current engine has `_load_model_async` with progress callbacks. pywhispercpp `Model.__init__` loads synchronously. Need to wrap in a thread.
- **`__del__` caveats**: pywhispercpp's `Model.__del__` calls `whisper_free`. If GC is delayed, the GPU memory stays allocated. Need explicit `__enter__`/`__exit__` or `.close()` in our wrapper.

### Ready for Proposal

Yes — exploration is complete. The orchestrator should present this analysis and proceed to `sdd-propose` for `change-name: native-whisper-cpp` with the recommendation to use `pywhispercpp` v1.4.1 with Vulkan backend.
