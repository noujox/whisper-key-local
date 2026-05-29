# Design: Native whisper.cpp Python Bindings

## Technical Approach

Replace subprocess-based `WhisperCppEngine` with `pywhispercpp.Model` held in GPU memory for the engine's lifetime. `transcribe_audio()` passes `np.ndarray` audio directly — no temp WAV I/O, no subprocess overhead.

Same approach as proposal. No existing specs for this change.

## Architecture Decisions

| Option | Tradeoffs | Decision |
|--------|-----------|----------|
| Model load strategy | Blocking init vs async complexity | Thread-wrapped (existing pattern) |
| Thread safety | Race on model swap vs lock overhead | `threading.Lock` on transcribe + change_model |
| GPU cleanup | Deterministic release vs GC timing | `close()` + `__del__` + context manager |
| Audio dtype | Convert vs pass-through | Float32 directly (pywhispercpp accepts float32/int16) |
| Config fields | Backward compat vs cleanup | Drop `binary_path`, keep `model_dir` |

### Thread-wrapped model loading
`pywhispercpp.Model.__init__` is synchronous and blocking. Wrapping in a thread with progress callbacks matches the existing `_load_model_async` pattern used across both engines. Same daemon thread, same callback signature.

### Lock on model swap
Current engine reloads the model per transcription — no race condition. With persistent GPU memory, a concurrent `transcribe_audio` + `change_model` accesses the same C++ pointer. A `threading.Lock` acquired in both methods is negligible overhead for safety.

### Close protocol
Python GC doesn't guarantee timely GPU VRAM release. `close()` wraps the C++ destructor explicitly; `__del__` is a fallback for exceptions or implicit scope exit. Context manager (`__enter__`/`__exit__`) for usage in controlled scopes.

### Drop binary_path
The `cpp_binary` config key becomes inert — existing user configs with it set are ignored. No migration needed. `_find_whisper_cli()` and `_find_model_dir()` are both replaced: only `_find_model_dir()` (renamed to `_resolve_model_dir()`) stays for GGML model file lookup.

## Data Flow

```
float32 np.ndarray (from audio pipeline)
  → VAD check (unchanged)
  → int16 conversion (reuse _write_wav logic inline)
  → pywhispercpp.Model.transcribe(audio, language, beam_size, initial_prompt)
  → segment iterator → join → strip trailing "."
  → return Optional[str]

Change model:
  change_model(new_key, callback)
    → Thread: resolve path → pywhispercpp.Model(path)
    → acquire lock → swap self._model → close old → release lock
```

## File Changes

| File | Action | Description |
|------|--------|-------------|
| `src/whisper_key/whisper_cpp_engine.py` | Rewrite | ~294→~120 loc. Remove subprocess/WAV. Use pywhispercpp.Model |
| `src/whisper_key/whisper_engine.py` | Modify | Factory: remove `binary_path` param |
| `pyproject.toml` | Modify | Add `pywhispercpp>=1.4.1` |
| `src/whisper_key/config.defaults.yaml` | Modify | Remove `cpp_binary` field |

## Interfaces / Contracts

Constructor signature: drops `binary_path` and `model_dir` param from factory call. `_find_whisper_cli` and `_find_model_dir` replaced by `_resolve_model_dir()` only.

```python
# Public API (unchanged)
def transcribe_audio(self, audio_data: np.ndarray) -> Optional[str]: ...
def change_model(self, new_key: str, progress_callback=None): ...
def is_loading(self) -> bool: ...

# New
def close(self): ...              # explicit GPU memory release
```

## Testing Strategy

No test infrastructure in project (confirmed by `openspec/config.yaml`). Manual verification against proposal success criteria: first transcription <1s, subsequent <1.5s for 3s audio, model persists across calls.

## Migration / Rollout

No migration required. `cpp_binary` config field becomes inert — existing value is ignored. Feature branch for safe revert.

## Open Questions

- [ ] Verify `pywhispercpp.Model.transcribe()` kwarg names — may need adapter dict if they differ from whisper-cli flags
- [ ] Confirm `Model.__init__` accepts full file path vs directory + filename
