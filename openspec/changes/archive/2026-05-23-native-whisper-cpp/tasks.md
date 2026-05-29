# Tasks: Native whisper.cpp Python Bindings

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | 120–150 |
| 400-line budget risk | Low |
| Chained PRs recommended | No |
| Suggested split | Single PR |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending |

Decision needed before apply: Yes
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

## Phase 1: Config & Dependencies

- [x] 1.1 Remove `cpp_binary` from `src/whisper_key/config.defaults.yaml`, keep `cpp_model_dir`
- [x] 1.2 Add `pywhispercpp>=1.4.1` to `pyproject.toml` dependencies

## Phase 2: Core Engine Rewrite

- [x] 2.1 Rewrite `__init__` — drop `binary_path`/`model_dir` params, add `threading.Lock`, wrap `pywhispercpp.Model(path)` in async thread with progress callback
- [x] 2.2 Implement `transcribe_audio()` — convert np.ndarray to int16 inline, call `Model.transcribe()`, join segments, strip trailing period
- [x] 2.3 Implement `change_model()` — async load new model with lock, swap `self._model`, close old model
- [x] 2.4 Add `close()` (GPU release), `__del__`, and `__enter__`/`__exit__` context manager

## Phase 3: Factory Wiring

- [x] 3.1 Add `create_whisper_engine()` to `whisper_engine.py` — dispatches on `engine_type`, passes `model_dir` instead of `binary_path`

## Phase 4: Clean Up Old Code

- [x] 4.1 `_find_whisper_cli()` and `_write_wav()` excluded from new engine
- [x] 4.2 Only necessary imports (`logging`, `os`, `threading`, `time`, `numpy`, `pywhispercpp.model`)
- [x] 4.3 Model path resolution method named `_resolve_model_dir()`
- [x] 4.4 Logger messages use clean references — no "binary" terms

## Phase 5: Manual Verification

- [ ] 5.1 Test: first transcription after init <1s (was ~4s)
- [ ] 5.2 Test: subsequent transcriptions <1.5s for ~3s audio
- [ ] 5.3 Test: model persists across calls — no reload between transcriptions
- [ ] 5.4 Test: language, beam_size, initial_prompt, hotwords all apply correctly
- [ ] 5.5 Test: `close()` releases GPU memory, engine unusable after

> **Note**: Open questions from design — verify `pywhispercpp.Model.transcribe()` kwarg names (may need adapter dict) and confirm `Model.__init__` accepts full file path. Resolve during Phase 2.
