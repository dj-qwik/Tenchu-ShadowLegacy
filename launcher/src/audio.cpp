// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
#include "audio.h"

#include <SDL.h>
#include <windows.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mfreadwrite.h>
#include <mferror.h>

#include <atomic>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <sstream>
#include <thread>
#include <vector>

#include "json.h"

namespace fs = std::filesystem;

namespace audio {
namespace {

constexpr int kRate = 48000;                 // device: 48 kHz stereo float
constexpr float kLoopXfadeSec = 0.060f;      // crossfade at the loop seam (no click, no gap)
constexpr float kFadeInSec = 1.5f;
constexpr float kClickGain = 0.6f;          // clicks peak ~0.76 raw; keep them under the music

struct Clip { std::vector<float> s; };      // interleaved stereo at kRate

// Decode any Media Foundation-readable file to float, then convert to 48 kHz stereo with SDL.
bool decode(const fs::path& p, Clip& out) {
    IMFSourceReader* rd = nullptr;
    if (FAILED(MFCreateSourceReaderFromURL(p.wstring().c_str(), nullptr, &rd))) return false;
    rd->SetStreamSelection((DWORD)MF_SOURCE_READER_ALL_STREAMS, FALSE);
    rd->SetStreamSelection((DWORD)MF_SOURCE_READER_FIRST_AUDIO_STREAM, TRUE);
    IMFMediaType* want = nullptr;
    MFCreateMediaType(&want);
    want->SetGUID(MF_MT_MAJOR_TYPE, MFMediaType_Audio);
    want->SetGUID(MF_MT_SUBTYPE, MFAudioFormat_Float);
    HRESULT hr = rd->SetCurrentMediaType((DWORD)MF_SOURCE_READER_FIRST_AUDIO_STREAM, nullptr, want);
    want->Release();
    IMFMediaType* got = nullptr;
    if (FAILED(hr) || FAILED(rd->GetCurrentMediaType((DWORD)MF_SOURCE_READER_FIRST_AUDIO_STREAM, &got))) {
        rd->Release();
        return false;
    }
    UINT32 ch = 0, rate = 0;
    got->GetUINT32(MF_MT_AUDIO_NUM_CHANNELS, &ch);
    got->GetUINT32(MF_MT_AUDIO_SAMPLES_PER_SECOND, &rate);
    got->Release();
    std::vector<float> raw;
    for (;;) {
        DWORD flags = 0;
        IMFSample* smp = nullptr;
        if (FAILED(rd->ReadSample((DWORD)MF_SOURCE_READER_FIRST_AUDIO_STREAM, 0, nullptr, &flags, nullptr, &smp))) break;
        if (smp) {
            IMFMediaBuffer* buf = nullptr;
            if (SUCCEEDED(smp->ConvertToContiguousBuffer(&buf))) {
                BYTE* d = nullptr;
                DWORD n = 0;
                if (SUCCEEDED(buf->Lock(&d, nullptr, &n))) {
                    const float* f = reinterpret_cast<const float*>(d);
                    raw.insert(raw.end(), f, f + n / sizeof(float));
                    buf->Unlock();
                }
                buf->Release();
            }
            smp->Release();
        }
        if (flags & MF_SOURCE_READERF_ENDOFSTREAM) break;
    }
    rd->Release();
    if (raw.empty() || ch == 0 || rate == 0) return false;
    SDL_AudioStream* st = SDL_NewAudioStream(AUDIO_F32SYS, (Uint8)ch, (int)rate, AUDIO_F32SYS, 2, kRate);
    if (!st) return false;
    SDL_AudioStreamPut(st, raw.data(), (int)(raw.size() * sizeof(float)));
    SDL_AudioStreamFlush(st);
    out.s.resize((size_t)SDL_AudioStreamAvailable(st) / sizeof(float));
    SDL_AudioStreamGet(st, out.s.data(), (int)(out.s.size() * sizeof(float)));
    SDL_FreeAudioStream(st);
    out.s.resize(out.s.size() & ~(size_t)1);
    return !out.s.empty();
}

// Encoder padding / room tone at the ends would make an audible gap at the loop: trim
// near-silence from both ends of the music.
void trim_silence(Clip& c) {
    const float thr = 1.0e-3f;
    size_t a = 0, b = c.s.size() / 2;
    while (a < b && std::fabs(c.s[a * 2]) < thr && std::fabs(c.s[a * 2 + 1]) < thr) ++a;
    while (b > a && std::fabs(c.s[(b - 1) * 2]) < thr && std::fabs(c.s[(b - 1) * 2 + 1]) < thr) --b;
    c.s = std::vector<float>(c.s.begin() + (long)(a * 2), c.s.begin() + (long)(b * 2));
}

struct Voice { const Clip* clip = nullptr; size_t pos = 0; };

struct State {
    std::mutex m;
    SDL_AudioDeviceID dev = 0;
    std::thread loader;
    Clip music;
    std::vector<Clip> clicks;
    std::atomic<bool> music_ready{false}, clicks_ready{false};
    size_t mpos = 0;            // music frame position
    float mgain = 0.0f;         // current music fade gain
    float mtarget = 1.0f;       // fade target (0 after stop_music)
    float mstep_in = 1.0f / (kFadeInSec * kRate), mstep_out = 1.0f / (0.8f * kRate);
    std::atomic<float> vol{1.0f};
    Voice voices[4];
    unsigned next_click = 0;
} g;

void callback(void*, Uint8* stream, int len) {
    float* out = reinterpret_cast<float*>(stream);
    const int frames = len / (int)(2 * sizeof(float));
    std::lock_guard<std::mutex> lk(g.m);
    const float v = g.vol.load();
    const bool mus = g.music_ready.load() && g.music.s.size() > 4;
    const size_t N = mus ? g.music.s.size() / 2 : 0;
    const size_t X = mus ? std::min<size_t>((size_t)(kLoopXfadeSec * kRate), N / 4) : 0;
    for (int i = 0; i < frames; ++i) {
        float l = 0.0f, r = 0.0f;
        if (mus && (g.mgain > 0.0f || g.mtarget > 0.0f)) {
            const float* s = g.music.s.data();
            float ml = s[g.mpos * 2], mr = s[g.mpos * 2 + 1];
            if (X > 0 && g.mpos >= N - X) {   // equal-power crossfade of the tail into the head
                const size_t h = g.mpos - (N - X);
                const float t = (float)h / (float)X;
                const float fo = std::cos(t * 1.5707963f), fi = std::sin(t * 1.5707963f);
                ml = ml * fo + s[h * 2] * fi;
                mr = mr * fo + s[h * 2 + 1] * fi;
            }
            if (++g.mpos >= N) g.mpos = X;   // the head's first X frames were already mixed in
            if (g.mgain < g.mtarget) g.mgain = std::min(g.mtarget, g.mgain + g.mstep_in);
            else if (g.mgain > g.mtarget) g.mgain = std::max(g.mtarget, g.mgain - g.mstep_out);
            l += ml * g.mgain;
            r += mr * g.mgain;
        }
        for (Voice& vc : g.voices) {
            if (!vc.clip) continue;
            l += vc.clip->s[vc.pos * 2] * kClickGain;
            r += vc.clip->s[vc.pos * 2 + 1] * kClickGain;
            if (++vc.pos * 2 >= vc.clip->s.size()) vc.clip = nullptr;
        }
        out[i * 2] = std::max(-1.0f, std::min(1.0f, l * v));
        out[i * 2 + 1] = std::max(-1.0f, std::min(1.0f, r * v));
    }
}

void load(fs::path dir) {
    if (FAILED(CoInitializeEx(nullptr, COINIT_MULTITHREADED)) || FAILED(MFStartup(MF_VERSION, MFSTARTUP_LITE))) return;
    std::ifstream mf(dir / "manifest.json");
    std::stringstream ss;
    ss << mf.rdbuf();
    JVal m;
    if (mf && json_parse(ss.str(), m)) {
        std::vector<Clip> clicks;
        for (size_t i = 0; i < m["click"].size(); ++i) {
            Clip c;
            if (decode(dir / fs::u8path(m["click"][i].s()), c)) clicks.push_back(std::move(c));
        }
        if (m["click"].type == JVal::Str) {
            Clip c;
            if (decode(dir / fs::u8path(m["click"].s()), c)) clicks.push_back(std::move(c));
        }
        {
            std::lock_guard<std::mutex> lk(g.m);
            g.clicks = std::move(clicks);
        }
        g.clicks_ready = true;
        Clip music;
        if (m.has("music") && decode(dir / fs::u8path(m["music"].s()), music)) {
            trim_silence(music);
            std::lock_guard<std::mutex> lk(g.m);
            g.music = std::move(music);
            g.mpos = 0;
            g.mgain = 0.0f;
            g.music_ready = true;
        }
    }
    MFShutdown();
    CoUninitialize();
}

}  // namespace

void init(const std::string& root, int volume_pct) {
    set_volume(volume_pct);
    if (SDL_InitSubSystem(SDL_INIT_AUDIO) != 0) return;
    SDL_AudioSpec want{}, have{};
    want.freq = kRate;
    want.format = AUDIO_F32SYS;
    want.channels = 2;
    want.samples = 1024;
    want.callback = callback;
    g.dev = SDL_OpenAudioDevice(nullptr, 0, &want, &have, 0);
    if (!g.dev) return;
    SDL_PauseAudioDevice(g.dev, 0);
    fs::path dir = fs::u8path(root) / "launcher" / "audio";
    if (const char* e = std::getenv("SHADOW_LEGACY_AUDIO"); e && *e) dir = fs::u8path(e);
    g.loader = std::thread(load, dir);
}

std::string describe(const std::string& path, bool music) {
    if (FAILED(CoInitializeEx(nullptr, COINIT_MULTITHREADED)) || FAILED(MFStartup(MF_VERSION, MFSTARTUP_LITE)))
        return "media foundation unavailable";
    Clip c;
    const bool ok = decode(fs::u8path(path), c);
    MFShutdown();
    CoUninitialize();
    if (!ok) return "decode failed";
    const size_t n0 = c.s.size() / 2;
    if (music) trim_silence(c);
    const size_t n = c.s.size() / 2;
    float peak = 0.0f;
    double sum = 0.0;
    size_t onset = n, last = 0;
    for (size_t i = 0; i < n; ++i) {
        const float a = std::max(std::fabs(c.s[i * 2]), std::fabs(c.s[i * 2 + 1]));
        peak = std::max(peak, a);
        sum += (double)c.s[i * 2] * c.s[i * 2];
        if (a > 0.05f) { if (onset == n) onset = i; last = i; }
    }
    // Seam check for music: level just before the end vs just after the start.
    auto rms = [&](size_t a, size_t b) {
        double s = 0.0;
        for (size_t i = a; i < b && i < n; ++i) s += (double)c.s[i * 2] * c.s[i * 2];
        return std::sqrt(s / (double)std::max<size_t>(1, b - a));
    };
    char buf[320];
    snprintf(buf, sizeof buf,
             "decoded %.3f s, after trim %.3f s, peak %.3f, rms %.4f, first >0.05 at %.3f s, last >0.05 at %.3f s, "
             "rms first 100 ms %.4f, last 100 ms %.4f",
             n0 / (double)kRate, n / (double)kRate, peak, std::sqrt(sum / std::max<size_t>(1, n)),
             onset / (double)kRate, last / (double)kRate, rms(0, kRate / 10),
             rms(n > (size_t)kRate / 10 ? n - kRate / 10 : 0, n));
    return buf;
}

void set_volume(int volume_pct) {
    volume_pct = std::max(0, std::min(100, volume_pct));
    const float x = volume_pct / 100.0f;
    g.vol = x * x;   // perceptual-ish curve
}

void click() {
    if (!g.dev || !g.clicks_ready.load()) return;
    std::lock_guard<std::mutex> lk(g.m);
    if (g.clicks.empty()) return;
    const Clip* c = &g.clicks[g.next_click++ % g.clicks.size()];
    for (Voice& v : g.voices)
        if (!v.clip) { v.clip = c; v.pos = 0; return; }
    g.voices[0] = Voice{c, 0};
}

void stop_music(int fade_ms) {
    std::lock_guard<std::mutex> lk(g.m);
    g.mtarget = 0.0f;
    g.mstep_out = 1.0f / (std::max(1, fade_ms) / 1000.0f * kRate);
}

void shutdown() {
    if (g.loader.joinable()) g.loader.join();
    if (g.dev) SDL_CloseAudioDevice(g.dev);
    g.dev = 0;
}

}  // namespace audio
