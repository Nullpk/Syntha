# Omni Voice System Architecture

## 1. Overview
The Nexus Omni Voice pipeline provides natural audio conversation, voice command input, and audible feedback without mock WebRTC answers or simulated audio data.

## 2. Speech-to-Text (STT)
- Accepts PCM audio chunks or recorded audio files (`.wav`, `.webm`).
- Pipeline engines:
  1. Local Whisper (`faster-whisper` / `whisper`) if installed on the host.
  2. `SpeechRecognition` library if configured.
  3. Cloud Whisper API via configured provider key.
  4. Returns explicit configuration guidance if no STT model is present.

## 3. Text-to-Speech (TTS)
- Native Windows SAPI speech synthesis via PowerShell (`System.Speech.Synthesis`) producing direct `.wav` audio.
- Cross-platform `pyttsx3` support for Linux and macOS.

## 4. Voice Activity Detection (VAD) & Streaming
- Evaluates real RMS audio energy on 16-bit PCM streaming buffers to identify when the user is speaking versus ambient background noise.
- Transparent transport reporting: if a full WebRTC media gateway is not running, the system informs the user and routes audio via WebSocket PCM streaming.
