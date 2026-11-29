/* libopencylinder — clock, POSIX TZ rules, time profiles. SPDX-License-Identifier: MIT */
#include "opencylinder/oc_time.h"

#include <stddef.h>

bool oc_time_update_allowed(uint32_t new_time, uint32_t high_water, uint32_t tolerance_s)
{
    return high_water <= tolerance_s || new_time >= high_water - tolerance_s;
}

oc_utc_datetime oc_to_utc(uint32_t t)
{
    /* Howard Hinnant's civil_from_days, valid for the whole uint32_t range. */
    const uint32_t days = t / 86400u;
    const uint32_t secs = t % 86400u;
    const int64_t z = (int64_t)days + 719468;
    const int64_t era = z / 146097;
    const uint32_t doe = (uint32_t)(z - era * 146097);
    const uint32_t yoe = (doe - doe / 1460u + doe / 36524u - doe / 146096u) / 365u;
    const uint32_t doy = doe - (365u * yoe + yoe / 4u - yoe / 100u);
    const uint32_t mp = (5u * doy + 2u) / 153u;
    const uint32_t d = doy - (153u * mp + 2u) / 5u + 1u;
    const uint32_t m = mp < 10u ? mp + 3u : mp - 9u;
    const int64_t y = (int64_t)yoe + era * 400 + (m <= 2u ? 1 : 0);
    oc_utc_datetime r;
    r.year = (uint16_t)y;
    r.month = (uint8_t)m;
    r.day = (uint8_t)d;
    r.hour = (uint8_t)(secs / 3600u);
    r.minute = (uint8_t)((secs / 60u) % 60u);
    r.second = (uint8_t)(secs % 60u);
    return r;
}

/* Days since 1970-01-01 for a civil date (Howard Hinnant's days_from_civil). */
static int64_t days_from_civil(int64_t y, uint32_t m, uint32_t d)
{
    int64_t era;
    uint32_t yoe, doy, doe;
    y -= m <= 2u;
    era = (y >= 0 ? y : y - 399) / 400;
    yoe = (uint32_t)(y - era * 400);
    doy = (153u * (m > 2u ? m - 3u : m + 9u) + 2u) / 5u + d - 1u;
    doe = yoe * 365u + yoe / 4u - yoe / 100u + doy;
    return era * 146097 + (int64_t)doe - 719468;
}

/* 0 = Sunday for a day count since 1970-01-01 (a Thursday). */
static uint32_t weekday_sun0(int64_t days)
{
    const int64_t w = (days + 4) % 7;
    return (uint32_t)(w < 0 ? w + 7 : w);
}

static const uint8_t k_days_in_month[12] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};

static bool is_leap(int64_t y) { return (y % 4 == 0 && y % 100 != 0) || y % 400 == 0; }

/* Local (wall clock) seconds since the epoch at which transition `t` fires in year y. */
static int64_t transition_local(int64_t y, const oc_tz_transition *t)
{
    const int64_t first = days_from_civil(y, t->month, 1u);
    const uint32_t wd_first = weekday_sun0(first);
    const uint32_t dim = k_days_in_month[t->month - 1u] + ((t->month == 2u && is_leap(y)) ? 1u : 0u);
    uint32_t day = 1u + (t->weekday + 7u - wd_first) % 7u + (uint32_t)(t->week - 1u) * 7u;
    while (day > dim) {
        day -= 7u;                  /* week 5 = last occurrence */
    }
    return (first + (int64_t)(day - 1u)) * 86400 + t->time;
}

/* ---- tiny parser helpers ---- */
static bool parse_name(const char **pp)
{
    const char *p = *pp;
    int n = 0;
    if (*p == '<') {                /* quoted form <+03> */
        ++p;
        while (*p && *p != '>') { ++p; ++n; }
        if (*p != '>') return false;
        *pp = p + 1;
        return n >= 1;
    }
    while ((*p >= 'A' && *p <= 'Z') || (*p >= 'a' && *p <= 'z')) { ++p; ++n; }
    *pp = p;
    return n >= 3;
}

static bool parse_uint(const char **pp, int32_t *v)
{
    const char *p = *pp;
    int32_t x = 0;
    if (*p < '0' || *p > '9') return false;
    while (*p >= '0' && *p <= '9') {
        if (x > 100000) return false;   /* no overflow on garbage */
        x = x * 10 + (*p++ - '0');
    }
    *v = x;
    *pp = p;
    return true;
}

/* [+-]hh[:mm[:ss]] -> seconds */
static bool parse_hms(const char **pp, int32_t *secs)
{
    const char *p = *pp;
    int sign = 1;
    int32_t h = 0, m = 0, s = 0;
    if (*p == '+' || *p == '-') sign = (*p++ == '-') ? -1 : 1;
    if (!parse_uint(&p, &h)) return false;
    if (*p == ':') { ++p; if (!parse_uint(&p, &m)) return false; }
    if (*p == ':') { ++p; if (!parse_uint(&p, &s)) return false; }
    if (h > 167 || m > 59 || s > 59) return false;
    *secs = sign * (h * 3600 + m * 60 + s);
    *pp = p;
    return true;
}

static bool parse_rule(const char **pp, oc_tz_transition *t)
{
    const char *p = *pp;
    int32_t m, w, d;
    if (*p++ != 'M') return false;  /* only the Mm.w.d form is supported */
    if (!parse_uint(&p, &m) || *p++ != '.' || !parse_uint(&p, &w) || *p++ != '.' || !parse_uint(&p, &d))
        return false;
    if (m < 1 || m > 12 || w < 1 || w > 5 || d < 0 || d > 6) return false;
    t->month = (uint8_t)m;
    t->week = (uint8_t)w;
    t->weekday = (uint8_t)d;
    t->time = 2 * 3600;
    if (*p == '/') {
        ++p;
        if (!parse_hms(&p, &t->time)) return false;
    }
    *pp = p;
    return true;
}

bool oc_parse_posix_tz(const char *s, oc_tz_rule *out)
{
    oc_tz_rule r = {0, 0, false, {0, 0, 0, 0}, {0, 0, 0, 0}};
    const char *p = s;
    int32_t off;
    if (s == NULL || out == NULL) return false;
    if (!parse_name(&p) || !parse_hms(&p, &off)) return false;
    r.std_offset = -off;            /* POSIX offsets are WEST of UTC */
    if (*p == '\0') {
        *out = r;
        return true;
    }
    if (!parse_name(&p)) return false;
    r.has_dst = true;
    r.dst_offset = r.std_offset + 3600;
    if (*p != ',' && *p != '\0') {
        if (!parse_hms(&p, &off)) return false;
        r.dst_offset = -off;
    }
    if (*p++ != ',' || !parse_rule(&p, &r.start) || *p++ != ',' || !parse_rule(&p, &r.end) || *p)
        return false;
    *out = r;
    return true;
}

oc_local_time oc_to_local(uint32_t unix_utc, const oc_tz_rule *tz)
{
    static const oc_tz_rule k_utc = {0, 0, false, {0, 0, 0, 0}, {0, 0, 0, 0}};
    const int64_t t = unix_utc;
    bool dst = false;
    int64_t local, days;
    uint32_t sod;
    oc_utc_datetime d;
    oc_local_time lt;
    if (tz == NULL) tz = &k_utc;
    if (tz->has_dst) {
        /* The year of the standard-time wall clock decides which rules apply. */
        const int64_t y = oc_to_utc((uint32_t)(t + tz->std_offset > 0 ? t + tz->std_offset : 0)).year;
        const int64_t start_utc = transition_local(y, &tz->start) - tz->std_offset;  /* start, in std time */
        const int64_t end_utc = transition_local(y, &tz->end) - tz->dst_offset;      /* end, in DST */
        dst = (start_utc < end_utc) ? (t >= start_utc && t < end_utc)                /* northern */
                                    : !(t >= end_utc && t < start_utc);              /* southern */
    }
    local = t + (dst ? tz->dst_offset : tz->std_offset);
    days = (local >= 0 ? local : local - 86399) / 86400;
    sod = (uint32_t)(local - days * 86400);
    d = oc_to_utc((uint32_t)(days * 86400));
    lt.year = d.year;
    lt.month = d.month;
    lt.day = d.day;
    lt.hour = (uint8_t)(sod / 3600u);
    lt.minute = (uint8_t)((sod / 60u) % 60u);
    lt.minute_of_day = (uint16_t)(sod / 60u);
    lt.weekday = (uint8_t)((weekday_sun0(days) + 6u) % 7u);   /* Monday = 0 */
    lt.dst = dst;
    return lt;
}

static bool in_interval(const oc_time_interval *iv, uint16_t minute, bool same_day)
{
    if (iv->from == iv->to) return false;                       /* unused */
    if (iv->from < iv->to) return same_day && minute >= iv->from && minute < iv->to;
    /* wraps past midnight: [from, 1440) on the start day, [0, to) on the next */
    return same_day ? minute >= iv->from : minute < iv->to;
}

bool oc_profile_active(const oc_time_profile *p, const oc_local_time *lt)
{
    const uint8_t today = (uint8_t)(1u << lt->weekday);
    const uint8_t yesterday = (uint8_t)(1u << ((lt->weekday + 6u) % 7u));
    size_t i;
    for (i = 0; i < 2; ++i) {
        const oc_time_interval *iv = &p->iv[i];
        if ((p->days & today) && in_interval(iv, lt->minute_of_day, true)) return true;
        if ((p->days & yesterday) && iv->from > iv->to && in_interval(iv, lt->minute_of_day, false)) return true;
    }
    return false;
}
