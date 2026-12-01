// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
//
// Launcher audio: looping menu music and menu click sounds (launcher/audio/manifest.json).
// Files are decoded with Windows Media Foundation (MP3, WAV, ...) on a background thread and
// mixed through one SDL2 audio device. Missing files or devices simply mean silence.
#pragma once
#include <string>

namespace audio {
// Starts loading launcher/audio (or SHADOW_LEGACY_AUDIO) and opens the device. volume 0..100.
void init(const std::string& root, int volume_pct);
void set_volume(int volume_pct);
// Main-menu click (no-op until loaded).
void click();
// Fades the menu music out and keeps it stopped (a game is starting).
void stop_music(int fade_ms);
void shutdown();
// Test hook (ShadowLegacy.exe --audio-info <file> [music]): decode and report length/levels.
std::string describe(const std::string& path, bool music);
}  // namespace audio
