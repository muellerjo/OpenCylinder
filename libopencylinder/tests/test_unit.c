/* Unit tests beyond the conformance vectors: parser robustness, clock rules, dates. */
#include <stdio.h>

#include "opencylinder/oc_decision.h"

static int failures = 0;
#define CHECK(c) do { if (!(c)) { printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); ++failures; } } while (0)

static void tz_parser(void)
{
    oc_tz_rule r;
    const char *bad[] = {"", "C", "CET", "CET-", "CET-1CEST", "CET-1CEST,M3.5.0", "CET-1CEST,M13.5.0,M10.5.0",
                         "CET-1CEST,M3.6.0,M10.5.0", "CET-1CEST,M3.5.7,M10.5.0", "CET-1CEST,J60,M10.5.0",
                         "CET-1CEST,M3.5.0,M10.5.0/3x", "<+03", "CET-99999999999", "CET-1:99", NULL};
    size_t i;
    for (i = 0; bad[i]; ++i) CHECK(!oc_parse_posix_tz(bad[i], &r));
    CHECK(!oc_parse_posix_tz(NULL, &r));
    CHECK(oc_parse_posix_tz("UTC0", &r) && r.std_offset == 0 && !r.has_dst);
    CHECK(oc_parse_posix_tz("<+03>-3", &r) && r.std_offset == 3 * 3600);
    CHECK(oc_parse_posix_tz("EST5EDT,M3.2.0,M11.1.0", &r) && r.std_offset == -5 * 3600 && r.dst_offset == -4 * 3600);
    CHECK(oc_parse_posix_tz("CET-1CEST,M3.5.0,M10.5.0/3", &r) && r.end.time == 3 * 3600 && r.start.time == 2 * 3600);
}

static void clock_rules(void)
{
    CHECK(oc_time_update_allowed(1000, 0, OC_ROLLBACK_TOLERANCE_S));                   /* first time */
    CHECK(oc_time_update_allowed(1800000000u - 300u, 1800000000u, OC_ROLLBACK_TOLERANCE_S));
    CHECK(!oc_time_update_allowed(1800000000u - 301u, 1800000000u, OC_ROLLBACK_TOLERANCE_S));
    CHECK(oc_time_update_allowed(1800000001u, 1800000000u, OC_ROLLBACK_TOLERANCE_S));
}

static void dates(void)
{
    oc_utc_datetime d = oc_to_utc(0);
    CHECK(d.year == 1970 && d.month == 1 && d.day == 1);
    d = oc_to_utc(951782400u);                            /* 2000-02-29 */
    CHECK(d.year == 2000 && d.month == 2 && d.day == 29);
    d = oc_to_utc(2147483648u);                           /* 2038-01-19 03:14:08, past signed 32 bit */
    CHECK(d.year == 2038 && d.month == 1 && d.day == 19 && d.hour == 3 && d.minute == 14 && d.second == 8);
    d = oc_to_utc(4294967295u);                           /* 2106-02-07 06:28:15 */
    CHECK(d.year == 2106 && d.month == 2 && d.day == 7 && d.hour == 6);
    {
        oc_local_time lt = oc_to_local(1795591200u, NULL); /* 2026-11-25 07:20 UTC, a Wednesday */
        CHECK(lt.weekday == 2 && lt.hour == 7 && lt.minute == 20 && !lt.dst);
    }
}

static void decision_edges(void)
{
    const uint8_t f0[16] = {1, 1, 0, 0, 0xE9, 0x03, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};   /* cred 1001, 1 entry */
    const uint8_t f1[4] = {OC_ENTRY_DOOR, 4, 0, 0};
    oc_lock_config lock = {4, NULL, 0, NULL, 0, NULL, 0, NULL};
    oc_card_header h;
    oc_result r;
    CHECK(!oc_parse_header(f0, 15, &h));
    CHECK(oc_parse_header(f0, 16, &h) && h.credential_id == 1001 && h.entry_count == 1);
    r = oc_decide(&h, f1, sizeof f1, &lock, false, 0);
    CHECK(r.decision == OC_OPEN && r.matched.target_id == 4);
    r = oc_decide(&h, NULL, 0, &lock, true, 0);
    CHECK(r.decision == OC_DENY_MALFORMED);
    h.entry_count = 0;
    r = oc_decide(&h, NULL, 0, &lock, true, 0);
    CHECK(r.decision == OC_DENY_NO_RIGHT);
}

int main(void)
{
    tz_parser();
    clock_rules();
    dates();
    decision_edges();
    printf("unit: %s\n", failures ? "FAILED" : "all passed");
    return failures ? 1 : 0;
}
