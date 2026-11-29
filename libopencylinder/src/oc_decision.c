/* libopencylinder — the lock's access decision. SPDX-License-Identifier: MIT */
#include "opencylinder/oc_decision.h"

static uint16_t le16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }

static uint32_t le32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static bool has_zone(const oc_lock_config *l, uint16_t z)
{
    size_t i;
    for (i = 0; i < l->zone_count; ++i)
        if (l->zones[i] == z) return true;
    return false;
}

static bool blacklisted(const oc_lock_config *l, uint32_t cred)
{
    size_t i;
    for (i = 0; i < l->blacklist_count; ++i)
        if (l->blacklist[i] == cred) return true;
    return false;
}

/* Profile 0 = always. Any other profile needs a known time AND a definition;
 * an unknown profile or an unknown time fails closed. */
static bool profile_allows(uint8_t id, bool time_known, uint32_t now, const oc_lock_config *l)
{
    size_t i;
    if (id == 0) return true;
    if (!time_known || l->profiles == NULL) return false;
    for (i = 0; i < l->profile_count; ++i) {
        if (l->profiles[i].id == id) {
            const oc_local_time lt = oc_to_local(now, l->tz);
            return oc_profile_active(&l->profiles[i], &lt);
        }
    }
    return false;
}

bool oc_parse_header(const uint8_t *d, size_t len, oc_card_header *h)
{
    if (d == NULL || h == NULL || len < OC_HEADER_SIZE) return false;
    h->format_version = d[0];
    h->entry_count = d[1];
    /* d[2..3] reserved */
    h->credential_id = le32(d + 4);
    h->valid_until = le32(d + 8);
    h->issued_at = le32(d + 12);
    return true;
}

bool oc_parse_entry(const uint8_t *file1, size_t len, uint8_t index, oc_access_entry *out)
{
    const size_t off = (size_t)index * OC_ENTRY_SIZE;
    if (file1 == NULL || out == NULL || len < off + OC_ENTRY_SIZE) return false;
    out->type = file1[off];
    out->target_id = le16(file1 + off + 1);
    out->time_profile = file1[off + 3];
    return true;
}

oc_decision oc_check_header(const oc_card_header *h, const oc_lock_config *lock, bool time_known, uint32_t now)
{
    if (h->format_version != OC_FORMAT_VERSION_1) return OC_DENY_UNKNOWN_FORMAT;
    if (h->entry_count > OC_MAX_ENTRIES) return OC_DENY_MALFORMED;
    if (h->valid_until != 0 && !time_known) return OC_DENY_TIME_UNKNOWN;
    if (h->valid_until != 0 && now > h->valid_until) return OC_DENY_EXPIRED;
    if (blacklisted(lock, h->credential_id)) return OC_DENY_BLACKLISTED;
    return OC_OPEN;
}

oc_result oc_decide(const oc_card_header *h, const uint8_t *file1, size_t file1_len,
                    const oc_lock_config *lock, bool time_known, uint32_t now)
{
    oc_result r;
    bool blocked = false;
    uint8_t i;
    r.decision = oc_check_header(h, lock, time_known, now);
    r.matched.type = 0;
    r.matched.target_id = 0;
    r.matched.time_profile = 0;
    if (r.decision != OC_OPEN) return r;
    if (file1_len < (size_t)h->entry_count * OC_ENTRY_SIZE || (h->entry_count && file1 == NULL)) {
        r.decision = OC_DENY_MALFORMED;           /* the whole access list must be there */
        return r;
    }
    for (i = 0; i < h->entry_count; ++i) {
        oc_access_entry e = {0, 0, 0};
        bool target;
        if (!oc_parse_entry(file1, file1_len, i, &e)) {   /* cannot happen after the length check */
            r.decision = OC_DENY_MALFORMED;
            return r;
        }
        target = (e.type == OC_ENTRY_DOOR && e.target_id == lock->door_id) ||
                 (e.type == OC_ENTRY_ZONE && has_zone(lock, e.target_id));
        if (!target) continue;
        r.matched = e;
        if (profile_allows(e.time_profile, time_known, now, lock)) {
            r.decision = OC_OPEN;
            return r;
        }
        blocked = true;
    }
    r.decision = blocked ? OC_DENY_NOT_AT_THIS_TIME : OC_DENY_NO_RIGHT;
    if (!blocked) {
        r.matched.type = 0;
        r.matched.target_id = 0;
        r.matched.time_profile = 0;
    }
    return r;
}

const char *oc_decision_id(oc_decision d)
{
    switch (d) {
    case OC_OPEN:                  return "open";
    case OC_DENY_UNKNOWN_FORMAT:   return "unknown_format";
    case OC_DENY_MALFORMED:        return "malformed";
    case OC_DENY_TIME_UNKNOWN:     return "time_unknown";
    case OC_DENY_EXPIRED:          return "expired";
    case OC_DENY_BLACKLISTED:      return "blacklisted";
    case OC_DENY_NOT_AT_THIS_TIME: return "not_at_this_time";
    case OC_DENY_NO_RIGHT:         return "no_right";
    }
    return "?";
}

const char *oc_decision_text(oc_decision d)
{
    switch (d) {
    case OC_OPEN:                  return "open";
    case OC_DENY_UNKNOWN_FORMAT:   return "unknown card format version";
    case OC_DENY_MALFORMED:        return "malformed card record";
    case OC_DENY_TIME_UNKNOWN:     return "time unknown and card has an expiry";
    case OC_DENY_EXPIRED:          return "card expired";
    case OC_DENY_BLACKLISTED:      return "credential blacklisted";
    case OC_DENY_NOT_AT_THIS_TIME: return "right exists, but not at this time";
    case OC_DENY_NO_RIGHT:         return "no matching door/zone entry";
    }
    return "?";
}
