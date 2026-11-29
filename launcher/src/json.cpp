// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Monkey Business Software
#include "json.h"

#include <cstdlib>
#include <cstring>

static const JVal kNull;

const JVal& JVal::operator[](const char* key) const {
    if (type != Obj) return kNull;
    for (auto& kv : obj)
        if (kv.first == key) return kv.second;
    return kNull;
}
const JVal& JVal::operator[](size_t i) const { return (type == Arr && i < arr.size()) ? arr[i] : kNull; }
bool JVal::has(const char* key) const {
    if (type != Obj) return false;
    for (auto& kv : obj)
        if (kv.first == key) return true;
    return false;
}

namespace {
struct P {
    const char* p;
    const char* e;
    void ws() { while (p < e && (*p == ' ' || *p == '\n' || *p == '\r' || *p == '\t')) ++p; }
    bool lit(const char* s) {
        size_t n = std::strlen(s);
        if ((size_t)(e - p) >= n && std::strncmp(p, s, n) == 0) { p += n; return true; }
        return false;
    }
    static void utf8(std::string& o, unsigned cp) {
        if (cp < 0x80) o += (char)cp;
        else if (cp < 0x800) { o += (char)(0xC0 | (cp >> 6)); o += (char)(0x80 | (cp & 0x3F)); }
        else if (cp < 0x10000) { o += (char)(0xE0 | (cp >> 12)); o += (char)(0x80 | ((cp >> 6) & 0x3F)); o += (char)(0x80 | (cp & 0x3F)); }
        else { o += (char)(0xF0 | (cp >> 18)); o += (char)(0x80 | ((cp >> 12) & 0x3F)); o += (char)(0x80 | ((cp >> 6) & 0x3F)); o += (char)(0x80 | (cp & 0x3F)); }
    }
    bool str(std::string& o) {
        if (p >= e || *p != '"') return false;
        ++p;
        while (p < e && *p != '"') {
            if (*p == '\\') {
                if (++p >= e) return false;
                char c = *p++;
                switch (c) {
                    case 'n': o += '\n'; break; case 't': o += '\t'; break; case 'r': o += '\r'; break;
                    case 'b': o += '\b'; break; case 'f': o += '\f'; break;
                    case 'u': {
                        if (e - p < 4) return false;
                        unsigned cp = (unsigned)std::strtoul(std::string(p, 4).c_str(), nullptr, 16);
                        p += 4;
                        if (cp >= 0xD800 && cp < 0xDC00 && e - p >= 6 && p[0] == '\\' && p[1] == 'u') {
                            unsigned lo = (unsigned)std::strtoul(std::string(p + 2, 4).c_str(), nullptr, 16);
                            p += 6;
                            cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                        }
                        utf8(o, cp);
                        break;
                    }
                    default: o += c;
                }
            } else {
                o += *p++;
            }
        }
        if (p >= e) return false;
        ++p;
        return true;
    }
    bool val(JVal& v, int depth) {
        if (depth > 64) return false;
        ws();
        if (p >= e) return false;
        if (*p == '{') {
            v.type = JVal::Obj; ++p; ws();
            if (p < e && *p == '}') { ++p; return true; }
            for (;;) {
                ws();
                std::string k;
                if (!str(k)) return false;
                ws();
                if (p >= e || *p != ':') return false;
                ++p;
                JVal c;
                if (!val(c, depth + 1)) return false;
                v.obj.emplace_back(std::move(k), std::move(c));
                ws();
                if (p < e && *p == ',') { ++p; continue; }
                if (p < e && *p == '}') { ++p; return true; }
                return false;
            }
        }
        if (*p == '[') {
            v.type = JVal::Arr; ++p; ws();
            if (p < e && *p == ']') { ++p; return true; }
            for (;;) {
                JVal c;
                if (!val(c, depth + 1)) return false;
                v.arr.push_back(std::move(c));
                ws();
                if (p < e && *p == ',') { ++p; continue; }
                if (p < e && *p == ']') { ++p; return true; }
                return false;
            }
        }
        if (*p == '"') { v.type = JVal::Str; return str(v.str); }
        if (lit("true")) { v.type = JVal::Bool; v.b = true; return true; }
        if (lit("false")) { v.type = JVal::Bool; v.b = false; return true; }
        if (lit("null")) { v.type = JVal::Null; return true; }
        char* endp = nullptr;
        double d = std::strtod(p, &endp);
        if (endp == p) return false;
        v.type = JVal::Num; v.num = d; p = endp;
        return true;
    }
};
}  // namespace

bool json_parse(const std::string& text, JVal& out) {
    P ps{text.data(), text.data() + text.size()};
    JVal v;
    if (!ps.val(v, 0)) { out = JVal(); return false; }
    out = std::move(v);
    return true;
}
