# Whisper Cpp Engine Specification

## Purpose

Native whisper.cpp transcription via pywhispercpp with GPU-resident model, numpy audio input, beam search, and hotword support.

## Requirements

### Requirement: Model Persistence

The engine MUST load the whisper model once at initialization and MUST keep it resident in GPU memory across all transcription calls.

- GIVEN a valid model path with Vulkan backend
- WHEN the engine initializes
- THEN the model loads into GPU memory
- AND subsequent transcriptions reuse the model without reloading

### Requirement: Numpy Audio Input

transcribe_audio MUST accept audio data as a float32 numpy ndarray directly, without writing temporary files.

- GIVEN an initialized engine
- WHEN transcribe_audio receives a numpy array
- THEN transcription proceeds without any disk I/O for audio data

### Requirement: Config Key Mapping

The engine MUST read model_key, language, beam_size, initial_prompt, and hotwords from config. The engine MUST NOT read the legacy cpp_binary key.

- GIVEN a config with model_key, language, beam_size, initial_prompt, hotwords
- WHEN the engine initializes
- THEN all values are applied to the pywhispercpp Model parameters

- GIVEN a config containing legacy cpp_binary
- WHEN the engine initializes
- THEN cpp_binary is silently ignored with no error

### Requirement: Async Model Change

change_model SHOULD load models asynchronously and SHOULD invoke a progress callback during loading.

- GIVEN an initialized engine and a new model path
- WHEN change_model is called with a progress callback
- THEN the callback receives progress updates
- AND the engine switches to the new model

### Requirement: Resource Cleanup

The engine MUST provide close() and SHOULD support the context manager protocol to release GPU memory.

- GIVEN an engine with a loaded model
- WHEN close() is called
- THEN GPU memory is released
- AND the engine cannot be used for further transcription

- GIVEN an engine used as a context manager
- WHEN the context exits
- THEN close() is called automatically and GPU memory is released
