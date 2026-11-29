// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
// Minimal JSON reader for the launcher (reads tools/shadow.py output only).
#pragma once
#include <string>
#include <utility>
#include <vector>

struct JVal {
    enum Type { Null, Bool, Num, Str, Arr, Obj } type = Null;
    bool b = false;
    double num = 0;
    std::string str;
    std::vector<JVal> arr;
    std::vector<std::pair<std::string, JVal>> obj;

    const JVal& operator[](const char* key) const;
    const JVal& operator[](size_t i) const;
    bool has(const char* key) const;
    std::string s(const std::string& def = "") const { return type == Str ? str : def; }
    bool truthy() const { return type == Bool ? b : type == Num ? num != 0 : type == Str ? !str.empty() : false; }
    size_t size() const { return type == Arr ? arr.size() : type == Obj ? obj.size() : 0; }
};

// Parses text; on error returns false and leaves out as Null.
bool json_parse(const std::string& text, JVal& out);
