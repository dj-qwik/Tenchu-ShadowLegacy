// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
#include "runner.h"

#include <windows.h>

#include <cstdlib>
#include <filesystem>

namespace fs = std::filesystem;

static std::wstring widen(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
    std::wstring w(n, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), w.data(), n);
    return w;
}

Env locate_env(const char* argv0) {
    Env env;
    wchar_t buf[MAX_PATH * 2];
    DWORD n = GetModuleFileNameW(nullptr, buf, (DWORD)(sizeof(buf) / sizeof(buf[0])));
    fs::path dir = n ? fs::path(std::wstring(buf, n)).parent_path() : fs::path(argv0).parent_path();
    // Developer layout: <root>/local/b/launcher/<exe>. Walk up until tools/shadow.py appears.
    for (fs::path p = dir; !p.empty(); p = p.parent_path()) {
        if (fs::exists(p / "tools" / "shadow.py")) {
            auto s = p.u8string();
            env.root.assign(s.begin(), s.end());
            break;
        }
        if (p == p.root_path()) break;
    }
    if (const char* r = std::getenv("SHADOW_LEGACY_ROOT"); r && *r) env.root = r;
    const char* candidates[] = {"C:\\msys64\\mingw64\\bin\\python3.exe", "C:\\msys64\\ucrt64\\bin\\python3.exe"};
    for (const char* c : candidates)
        if (fs::exists(c)) { env.python = c; break; }
    if (const char* py = std::getenv("SHADOW_LEGACY_PYTHON"); py && *py) env.python = py;
    if (env.root.empty()) env.error = "Could not find tools/shadow.py above the launcher executable.";
    else if (env.python.empty()) env.error = "Python 3 not found (expected MSYS2 at C:\\msys64; see BUILD.md).";
    env.ok = env.error.empty();
    // Child processes write UTF-8.
    SetEnvironmentVariableW(L"PYTHONUTF8", L"1");
    SetEnvironmentVariableW(L"PYTHONIOENCODING", L"utf-8");
    return env;
}

static std::wstring command_line(const Env& env, const std::string& args) {
    std::string cmd = "\"" + env.python + "\" -I \"" + env.root + "\\tools\\shadow.py\" " + args;
    return widen(cmd);
}

static bool spawn(const Env& env, const std::string& args, HANDLE& proc, HANDLE& rd) {
    SECURITY_ATTRIBUTES sa{sizeof(sa), nullptr, TRUE};
    HANDLE wr = nullptr;
    if (!CreatePipe(&rd, &wr, &sa, 0)) return false;
    SetHandleInformation(rd, HANDLE_FLAG_INHERIT, 0);
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdOutput = wr;
    si.hStdError = wr;
    si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    PROCESS_INFORMATION pi{};
    std::wstring cl = command_line(env, args);
    std::wstring cwd = widen(env.root);
    BOOL ok = CreateProcessW(nullptr, cl.data(), nullptr, nullptr, TRUE, CREATE_NO_WINDOW, nullptr,
                             cwd.c_str(), &si, &pi);
    CloseHandle(wr);
    if (!ok) { CloseHandle(rd); rd = nullptr; return false; }
    CloseHandle(pi.hThread);
    proc = pi.hProcess;
    return true;
}

bool run_capture(const Env& env, const std::string& args, std::string& out, int& exit_code) {
    HANDLE proc = nullptr, rd = nullptr;
    out.clear();
    exit_code = -1;
    if (!env.ok || !spawn(env, args, proc, rd)) return false;
    char buf[8192];
    DWORD got = 0;
    while (ReadFile(rd, buf, sizeof(buf), &got, nullptr) && got) out.append(buf, got);
    WaitForSingleObject(proc, INFINITE);
    DWORD code = 0;
    GetExitCodeProcess(proc, &code);
    exit_code = (int)code;
    CloseHandle(proc);
    CloseHandle(rd);
    return true;
}

Task::~Task() {
    cancel();
    if (th_.joinable()) th_.join();
}

bool Task::start(const Env& env, const std::string& title, const std::string& args) {
    if (running_) return false;
    if (th_.joinable()) th_.join();
    {
        std::lock_guard<std::mutex> lk(mu_);
        lines_.clear();
        stage_ = "starting";
        title_ = title;
        result_.clear();
    }
    percent_ = 0;
    exit_code_ = 0;
    finished_ = false;
    HANDLE proc = nullptr, rd = nullptr;
    if (!spawn(env, args, proc, rd)) {
        std::lock_guard<std::mutex> lk(mu_);
        lines_.push_back("Could not start: " + args);
        finished_ = true;
        exit_code_ = -1;
        return false;
    }
    proc_ = proc;
    pipe_ = rd;
    running_ = true;
    th_ = std::thread([this] { reader(); });
    return true;
}

void Task::cancel() {
    if (running_ && proc_) TerminateProcess((HANDLE)proc_, 1);
}

void Task::reader() {
    std::string pending;
    char buf[4096];
    DWORD got = 0;
    auto take = [&](std::string line) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::lock_guard<std::mutex> lk(mu_);
        if (line.rfind("@@progress ", 0) == 0) {
            size_t sp = line.find(' ', 11);
            stage_ = line.substr(11, sp == std::string::npos ? std::string::npos : sp - 11);
            if (sp != std::string::npos) percent_ = std::atoi(line.c_str() + sp + 1);
            return;
        }
        if (line.rfind("@@result ", 0) == 0) { result_ = line.substr(9); return; }
        lines_.push_back(std::move(line));
        if (lines_.size() > 4000) lines_.erase(lines_.begin(), lines_.begin() + 1000);
    };
    while (ReadFile((HANDLE)pipe_, buf, sizeof(buf), &got, nullptr) && got) {
        pending.append(buf, got);
        size_t pos;
        while ((pos = pending.find('\n')) != std::string::npos) {
            take(pending.substr(0, pos));
            pending.erase(0, pos + 1);
        }
    }
    if (!pending.empty()) take(pending);
    WaitForSingleObject((HANDLE)proc_, INFINITE);
    DWORD code = 0;
    GetExitCodeProcess((HANDLE)proc_, &code);
    exit_code_ = (int)code;
    CloseHandle((HANDLE)proc_);
    CloseHandle((HANDLE)pipe_);
    proc_ = pipe_ = nullptr;
    running_ = false;
    finished_ = true;
}

void Task::clear() {
    if (running_) return;
    std::lock_guard<std::mutex> lk(mu_);
    lines_.clear();
    title_.clear();
    stage_.clear();
}

std::vector<std::string> Task::lines(size_t max_lines) const {
    std::lock_guard<std::mutex> lk(mu_);
    size_t start = lines_.size() > max_lines ? lines_.size() - max_lines : 0;
    return std::vector<std::string>(lines_.begin() + (long)start, lines_.end());
}
std::string Task::stage() const { std::lock_guard<std::mutex> lk(mu_); return stage_; }
std::string Task::title() const { std::lock_guard<std::mutex> lk(mu_); return title_; }
std::string Task::result_json() const { std::lock_guard<std::mutex> lk(mu_); return result_; }
