// The bench firmware's decision (lib/access_decision) against the shared
// conformance vectors (conformance/decisions-v1.json, generated header).
//   g++ -std=c++17 -Wall -Wextra -I../../lib/access_decision/src test_conformance.cpp ../../lib/access_decision/src/*.cpp -o t && ./t

#include <cstdio>
#include <cstring>
#include <vector>

#include "access_decision.h"
#include "clock.h"
#include "../../../conformance/decisions-v1.h"

using namespace opencylinder;

static std::vector<uint8_t> unhex(const char* s) {
  std::vector<uint8_t> out;
  for (; s[0] && s[1]; s += 2) {
    unsigned v = 0;
    std::sscanf(s, "%2x", &v);
    out.push_back(static_cast<uint8_t>(v));
  }
  return out;
}

static const char* id(Decision d) {
  switch (d) {
    case Decision::Open: return "open";
    case Decision::DenyUnknownFormat: return "unknown_format";
    case Decision::DenyMalformed: return "malformed";
    case Decision::DenyTimeUnknown: return "time_unknown";
    case Decision::DenyExpired: return "expired";
    case Decision::DenyBlacklisted: return "blacklisted";
    case Decision::DenyNotAtThisTime: return "not_at_this_time";
    case Decision::DenyNoRight: return "no_right";
  }
  return "?";
}

int main() {
  size_t failed = 0;
  for (size_t i = 0; i < OCV_VECTOR_COUNT; ++i) {
    const ocv_vector& v = ocv_vectors[i];
    const ocv_lock& l = ocv_locks[v.lock];
    std::vector<TimeProfile> prof;
    for (size_t k = 0; k < l.profile_count; ++k) {
      const ocv_profile& p = l.profiles[k];
      prof.push_back(TimeProfile{p.id, p.days, {{p.from1, p.to1}, {p.from2, p.to2}}});
    }
    TzRule tz;
    if (!parsePosixTz(l.tz_posix, tz)) { std::printf("FAIL tz\n"); return 1; }
    LockConfig cfg{l.door, l.zones, l.zone_count, l.blacklist, l.blacklist_count,
                   prof.data(), prof.size(), &tz};
    std::vector<uint8_t> f0 = unhex(v.file0_hex), f1 = unhex(v.file1_hex);
    CardHeader h;
    parseHeader(f0.data(), f0.size(), h);
    std::vector<AccessEntry> entries;
    // like the lock: file 1 is read with entry_count * 4 bytes; a short read is a failed read
    if (h.entryCount <= kMaxEntries && !parseEntries(f1.data(), f1.size(), h.entryCount, entries)) entries.clear();
    Result r = decide(h, entries, cfg, v.time_known != 0, v.now);
    if (std::strcmp(id(r.decision), v.expected) != 0 ||
        (r.decision == Decision::Open && (r.matched.type != v.match_type || r.matched.targetId != v.match_target))) {
      std::printf("FAIL %s: got %s, expected %s\n", v.name, id(r.decision), v.expected);
      ++failed;
    }
  }
  std::printf("firmware conformance: %zu of %zu vectors passed\n", OCV_VECTOR_COUNT - failed, OCV_VECTOR_COUNT);
  return failed ? 1 : 0;
}
