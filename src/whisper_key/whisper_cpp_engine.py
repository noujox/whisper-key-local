import logging
import os
import threading
import time
from pathlib import Path
from typing import Optional, Callable

import numpy as np
from pywhispercpp.model import Model as WhisperCppModel


_MODEL_FILE_MAP = {
    "tiny": "ggml-tiny.bin",
    "tiny.en": "ggml-tiny.en.bin",
    "base": "ggml-base.bin",
    "base.en": "ggml-base.en.bin",
    "small": "ggml-small.bin",
    "small.en": "ggml-small.en.bin",
    "medium": "ggml-medium.bin",
    "medium.en": "ggml-medium.en.bin",
    "large": "ggml-large.bin",
    "large-v3": "ggml-large-v3.bin",
    "large-v3-turbo": "ggml-large-v3-turbo.bin",
}


class WhisperCppEngine:

    def __init__(self,
                 model_key: str = "base",
                 device: str = "cpu",
                 compute_type: str = "int8",
                 language: str = None,
                 beam_size: int = 5,
                 initial_prompt: str = "",
                 hotwords: list = None,
                 strip_trailing_period: bool = False,
                 vad_manager=None,
                 model_registry=None,
                 log_transcriptions: bool = False,
                 model_dir: str = None):

        self.model_key = model_key
        self.language = "" if language in (None, "", "auto") else language
        self.beam_size = beam_size
        self.initial_prompt = initial_prompt or None
        self.hotwords = ", ".join(hotwords) if hotwords else None
        self.strip_trailing_period = strip_trailing_period
        self.vad_manager = vad_manager
        self.registry = model_registry
        self.log_transcriptions = log_transcriptions
        self.logger = logging.getLogger(__name__)
        self._model_dir = model_dir or self._detect_model_dir()

        self._model: Optional[WhisperCppModel] = None
        self._lock = threading.Lock()
        self._loading_thread = None
        self._progress_callback = None

        self._load_model_async(self.model_key)

    @staticmethod
    def _detect_model_dir() -> Optional[str]:
        env = os.environ.get("WHISPER_CPP_MODEL_DIR", "")
        if env:
            p = Path(env)
            if p.is_dir():
                return str(p)
        candidates = [
            Path.home() / "tools" / "whisper.cpp",
            Path.home() / "tools" / "whisper.cpp" / "models",
            Path(__file__).resolve().parent.parent.parent.parent / "tools" / "whisper.cpp",
        ]
        for p in candidates:
            if p.is_dir():
                return str(p)
        return None

    def _resolve_model_dir(self, model_key: str = None) -> str:
        key = model_key or self.model_key
        filename = _MODEL_FILE_MAP.get(key, f"ggml-{key}.bin")

        if self._model_dir:
            candidate = os.path.join(self._model_dir, filename)
            if os.path.isfile(candidate):
                return candidate

        if self.registry:
            source = self.registry.get_source(key)
            if source and os.path.isfile(source):
                return source

        return filename

    def _build_transcribe_kwargs(self) -> dict:
        kwargs = {}
        if self.language:
            kwargs["language"] = self.language
        if self.beam_size > 0:
            kwargs["beam_search"] = {"beam_size": self.beam_size, "patience": -1.0}
        texts = []
        if self.initial_prompt:
            texts.append(self.initial_prompt)
        if self.hotwords:
            texts.append(self.hotwords)
        if texts:
            kwargs["initial_prompt"] = " ".join(texts)
        return kwargs

    def _load_model_async(self,
                          new_model_key: str,
                          progress_callback: Optional[Callable[[str], None]] = None):

        def _background_loader():
            try:
                if progress_callback:
                    progress_callback("Resolving model path...")

                model_path = self._resolve_model_dir(new_model_key)
                if not os.path.isfile(model_path):
                    self.logger.error("Model not found: %s", model_path)
                    if progress_callback:
                        progress_callback(f"Model not found: {model_path}")
                    return

                self.logger.info("Loading WhisperCpp model: %s [%s]", new_model_key, model_path)

                if progress_callback:
                    progress_callback("Loading model into GPU memory...")

                model_kwargs = dict(
                    n_threads=min(8, os.cpu_count() or 4),
                    print_progress=False,
                    print_realtime=False,
                )
                if self.language:
                    model_kwargs["language"] = self.language
                if self.beam_size > 0:
                    model_kwargs["beam_search"] = {"beam_size": self.beam_size, "patience": -1.0}

                new_model = WhisperCppModel(model_path, **model_kwargs)

                with self._lock:
                    old_model = self._model
                    self._model = new_model
                    self.model_key = new_model_key
                    if old_model is not None:
                        old_model = None

                self.logger.info("WhisperCpp model [%s] loaded successfully", new_model_key)

                if progress_callback:
                    progress_callback("Model ready!")

            except Exception as e:
                self.logger.error("Failed to load model: %s", e)
                if progress_callback:
                    progress_callback(f"Failed: {e}")

            finally:
                self._loading_thread = None
                self._progress_callback = None

        if self._loading_thread and self._loading_thread.is_alive():
            self.logger.warning("Model loading already in progress, ignoring new request")
            return

        self._progress_callback = progress_callback
        self._loading_thread = threading.Thread(target=_background_loader, daemon=True)
        self._loading_thread.start()

    def is_loading(self) -> bool:
        return self._loading_thread is not None and self._loading_thread.is_alive()

    def transcribe_audio(self, audio_data: np.ndarray) -> Optional[str]:
        if self._model is None:
            return None

        if audio_data is None or len(audio_data) == 0:
            self.logger.warning("No audio data to transcribe")
            return None

        try:
            speech_detected = True
            if self.vad_manager and self.vad_manager.is_available():
                speech_detected = self.vad_manager.check_audio_for_speech(audio_data)

            if not speech_detected:
                print("   X No speech detected, skipping transcription")
                return None

            start_time = time.time()

            if len(audio_data.shape) > 1:
                audio_data = audio_data.flatten()

            if audio_data.dtype == np.float32:
                audio_data = (audio_data * 32767).clip(-32768, 32767).astype(np.int16)
            elif audio_data.dtype != np.int16:
                audio_data = audio_data.astype(np.int16)

            with self._lock:
                segments = self._model.transcribe(audio_data, **self._build_transcribe_kwargs())

            transcribed_text = ""
            for segment in segments:
                transcribed_text += segment.text

            transcribed_text = transcribed_text.strip()

            if self.strip_trailing_period and transcribed_text.endswith('.'):
                transcribed_text = transcribed_text[:-1]

            elapsed = time.time() - start_time
            print(f"   OK Transcription completed in {elapsed:.1f}s")

            if self.log_transcriptions and transcribed_text:
                self.logger.info("Transcribed text: '%s'", transcribed_text)
            elif transcribed_text:
                self.logger.info("Transcribed %d chars", len(transcribed_text))

            if transcribed_text:
                print(f"   OK Transcribed: '{transcribed_text}'")
                return transcribed_text

            self.logger.info("Transcription was empty")
            return None

        except Exception as e:
            self.logger.error("Transcription failed: %s", e)
            return None

    def change_model(self, new_model_key: str, progress_callback=None):
        if new_model_key == self.model_key:
            if progress_callback:
                progress_callback("Model already loaded")
            return
        self._load_model_async(new_model_key, progress_callback)

    def close(self):
        with self._lock:
            if self._model is not None:
                old = self._model
                self._model = None
                old = None

    def __del__(self):
        self.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
