# Omni Voice System Architecture

## 1. Overview
The Nexus Omni Voice pipeline provides natural audio conversation, voice command input, and audible feedback without mock WebRTC answers or simulated audio data.

## 2. Speech-to-Text (STT)
- `POST /voice/transcribe` accepts recorded audio files (`.wav`, `.webm`, `.mp3`, `.m4a`) and defaults to **offline local Whisper** (`provider_id="local"`) so voice works with zero API keys.
- If a cloud provider (e.g., `provider_id="openai"`) is explicitly requested and configured, it tries cloud `whisper-1` and automatically falls back to local Whisper on failure.
- Local STT engine cascade (`OmniModeServer.transcribe_audio`, non-blocking via `asyncio.to_thread` with cached models):
  1. Local `faster-whisper` (`tiny`, CPU `int8`) if installed.
  2. Local `openai-whisper` (`base`) if installed.
  3. `SpeechRecognition` library if configured.
  4. Returns explicit configuration guidance if no STT model is present.

## 3. Text-to-Speech (TTS)
- Native Windows SAPI speech synthesis via PowerShell (`System.Speech.Synthesis`) producing direct `.wav` audio.
- Cross-platform `pyttsx3` support for Linux and macOS.

## 4. Voice Activity Detection (VAD) & Streaming
- Evaluates real RMS audio energy on 16-bit PCM streaming buffers to identify when the user is speaking versus ambient background noise.
- Transparent transport reporting: if a full WebRTC media gateway is not running, the system informs the user and routes audio via WebSocket PCM streaming.

## 5. Verification
Covered in `tests/test_voice_memory.py`:
- Transparent WebRTC status reporting (no mock SDP).
- RMS VAD silence vs. speech detection on 16-bit PCM chunks.
- Offline local Whisper transcription (`test_voice_local_whisper_offline_transcription`).
