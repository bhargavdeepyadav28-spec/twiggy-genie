"""Optional local transcription with faster-whisper. Audio never leaves this server."""
import io, os, threading

MODE = os.getenv("STT_MODE", "browser").lower()
_lock, _model = threading.Lock(), None

def transcribe(audio: bytes, language: str) -> str:
    global _model
    with _lock:
        if _model is None:
            from faster_whisper import WhisperModel
            _model = WhisperModel(os.getenv("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
        segments, _ = _model.transcribe(io.BytesIO(audio), language=language if language in ("en", "te", "hi") else None,
            vad_filter=True, initial_prompt="Food order: biryani, dosa, puri, idli, paneer, rupees, cart. Naku rendu dosalu kavali.")
        return " ".join(s.text.strip() for s in segments)
