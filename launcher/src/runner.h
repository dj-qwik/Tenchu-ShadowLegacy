// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Runs tools/shadow.py as a child process and collects its streamed output.
#pragma once
#include <atomic>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

struct Env {
    std::string root;    // repository / install root (contains tools/shadow.py)
    std::string python;  // python interpreter
    bool ok = false;
    std::string error;
};
Env locate_env(const char* argv0);

// Runs a shadow.py command to completion and returns its stdout (blocking).
bool run_capture(const Env& env, const std::string& args, std::string& out, int& exit_code);

class Task {
public:
    ~Task();
    bool start(const Env& env, const std::string& title, const std::string& args);
    void cancel();
    bool running() const { return running_; }
    bool finished() const { return finished_; }
    void acknowledge() { finished_ = false; }
    void clear();  // forget the last task's log (no-op while running)

    // Snapshot accessors (thread-safe).
    std::vector<std::string> lines(size_t max_lines) const;
    std::string stage() const;
    int percent() const { return percent_; }
    std::string title() const;
    std::string result_json() const;
    int exit_code() const { return exit_code_; }

private:
    void reader();
    mutable std::mutex mu_;
    std::vector<std::string> lines_;
    std::string stage_, title_, result_;
    std::atomic<int> percent_{0};
    std::atomic<bool> running_{false}, finished_{false};
    std::atomic<int> exit_code_{0};
    std::thread th_;
    void* proc_ = nullptr;  // HANDLE
    void* pipe_ = nullptr;  // HANDLE (read end)
};
