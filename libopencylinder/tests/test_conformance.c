/* Runs every vector of conformance/decisions-v1.json (via the generated C header). */
#include <stdio.h>
#include <string.h>

#include "opencylinder/oc_decision.h"
#include "../../conformance/decisions-v1.h"

static size_t unhex(const char *s, uint8_t *out, size_t cap)
{
    size_t n = 0;
    while (s[0] && s[1] && n < cap) {
        unsigned v;
        if (sscanf(s, "%2x", &v) != 1) break;
        out[n++] = (uint8_t)v;
        s += 2;
    }
    return n;
}

int main(void)
{
    size_t i, failed = 0;
    for (i = 0; i < OCV_VECTOR_COUNT; ++i) {
        const ocv_vector *v = &ocv_vectors[i];
        const ocv_lock *l = &ocv_locks[v->lock];
        oc_time_profile prof[8];
        oc_tz_rule tz;
        oc_lock_config cfg;
        oc_card_header h;
        uint8_t f0[16], f1[512];
        size_t n0, n1, k;
        oc_result r;

        for (k = 0; k < l->profile_count; ++k) {
            prof[k].id = l->profiles[k].id;
            prof[k].days = l->profiles[k].days;
            prof[k].iv[0].from = l->profiles[k].from1;
            prof[k].iv[0].to = l->profiles[k].to1;
            prof[k].iv[1].from = l->profiles[k].from2;
            prof[k].iv[1].to = l->profiles[k].to2;
        }
        if (!oc_parse_posix_tz(l->tz_posix, &tz)) {
            printf("FAIL tz %s\n", l->tz_posix);
            return 1;
        }
        cfg.door_id = l->door;
        cfg.zones = l->zones;
        cfg.zone_count = l->zone_count;
        cfg.blacklist = l->blacklist;
        cfg.blacklist_count = l->blacklist_count;
        cfg.profiles = prof;
        cfg.profile_count = l->profile_count;
        cfg.tz = &tz;

        n0 = unhex(v->file0_hex, f0, sizeof f0);
        n1 = unhex(v->file1_hex, f1, sizeof f1);
        if (!oc_parse_header(f0, n0, &h)) {
            printf("FAIL %s: header\n", v->name);
            ++failed;
            continue;
        }
        r = oc_decide(&h, f1, n1, &cfg, v->time_known != 0, v->now);
        if (strcmp(oc_decision_id(r.decision), v->expected) != 0 ||
            (r.decision == OC_OPEN && (r.matched.type != v->match_type || r.matched.target_id != v->match_target))) {
            printf("FAIL %s: got %s (%u %u), expected %s (%u %u)\n", v->name, oc_decision_id(r.decision),
                   r.matched.type, r.matched.target_id, v->expected, v->match_type, v->match_target);
            ++failed;
        }
    }
    printf("conformance: %u of %u vectors passed\n", (unsigned)(OCV_VECTOR_COUNT - failed), (unsigned)OCV_VECTOR_COUNT);
    return failed ? 1 : 0;
}
