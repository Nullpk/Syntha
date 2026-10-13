# Multimodal Screen Intelligence Architecture

## 1. Overview
The Nexus perception pipeline allows the AI operating system to see, understand, and interact with applications visible on the user's desktop with full privacy controls.

## 2. Architecture & Frame Lifecycle
```text
┌────────────────┐     Capture     ┌─────────────────┐
│ Rust / xcap    │ ───────────────►│ Base64 PNG      │
│ Background     │                 │ Encoding        │
└────────────────┘                 └────────┬────────┘
                                            │ POST /vision/frame (auth token)
                                            ▼
                                   ┌─────────────────┐
                                   │ Python VLM      │
                                   │ Context Engine  │
                                   └────────┬────────┘
                                            │ Rolling Buffer (10 frames)
                                            │ Perceptual Hash Change Detection
                                            ▼
                                   ┌─────────────────┐
                                   │ Active Vision   │
                                   │ Model / Tool    │
                                   └─────────────────┘
```

## 3. Privacy & User Control
- **Explicit Toggle:** Screen capture is off by default. The user must explicitly enable "Screen Vision" in the desktop UI (`toggle_vision`).
- **Visual Indicator:** The desktop status bar displays an active indicator when vision capture is engaged.
- **Change Detection:** Frames are hashed with SHA-256; unchanged frames avoid redundant inference.
- **No Unsolicited Uploads:** Frame analysis is performed only upon specific user queries or agent verification steps.
