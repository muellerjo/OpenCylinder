/*
 * libopencylinder — lock clock, site time zone, time profiles.
 * spec/time-profiles.md, docs/lifecycle-and-security.md §2.5.
 *
 * Times are unsigned 32-bit Unix UTC seconds (valid until 2106), never time_t,
 * which is a signed 32-bit type on some embedded C libraries.
 *
 * SPDX-License-Identifier: MIT
 */
#ifndef OPENCYLINDER_OC_TIME_H
#define OPENCYLINDER_OC_TIME_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Rollback rule: a new time is accepted only if it is not more than
 * `tolerance_s` earlier than the high-water mark (the latest time ever
 * accepted). Otherwise an old admin card could turn the clock back and revive
 * expired cards. */
#define OC_ROLLBACK_TOLERANCE_S (5u * 60u)
bool oc_time_update_allowed(uint32_t new_time, uint32_t high_water, uint32_t tolerance_s);

/* Civil UTC date and time from Unix seconds (Y2038-safe, no time_t). */
typedef struct {
    uint16_t year;
    uint8_t month, day, hour, minute, second;
} oc_utc_datetime;
oc_utc_datetime oc_to_utc(uint32_t unix_utc);

/* Site time zone: a POSIX TZ rule subset,
 *   STD offset [DST [offset] ,Mm.w.d[/time] ,Mm.w.d[/time]]
 * e.g. "CET-1CEST,M3.5.0,M10.5.0/3", "UTC0", "AEST-10AEDT,M10.1.0,M4.1.0/3". */
typedef struct {
    uint8_t month, week, weekday;   /* Mm.w.d: week 1..5 (5 = last), weekday 0 = Sunday */
    int32_t time;                   /* local seconds after midnight (default 02:00) */
} oc_tz_transition;

typedef struct {
    int32_t std_offset;             /* seconds EAST of UTC (CET = +3600) */
    int32_t dst_offset;             /* seconds east of UTC during daylight saving */
    bool has_dst;
    oc_tz_transition start, end;
} oc_tz_rule;

/* Parses `s` into `out`. Returns false (and leaves `out` untouched) on any error. */
bool oc_parse_posix_tz(const char *s, oc_tz_rule *out);

typedef struct {
    uint16_t year;
    uint8_t month, day, hour, minute;
    uint8_t weekday;                /* 0 = Monday ... 6 = Sunday */
    uint16_t minute_of_day;         /* 0..1439 */
    bool dst;
} oc_local_time;

/* Local wall time at the site. `tz` NULL = UTC. */
oc_local_time oc_to_local(uint32_t unix_utc, const oc_tz_rule *tz);

/* Time profile: up to two intervals on the selected weekdays, local time.
 * An interval with from > to wraps past midnight and belongs to the day it
 * starts on (Mon 22:00-06:00 covers Mon 22:00 to Tue 06:00). */
typedef struct {
    uint16_t from;                  /* minute of day 0..1439, inclusive */
    uint16_t to;                    /* minute of day 1..1440, exclusive; from == to: unused */
} oc_time_interval;

#define OC_MON (1u << 0)
#define OC_TUE (1u << 1)
#define OC_WED (1u << 2)
#define OC_THU (1u << 3)
#define OC_FRI (1u << 4)
#define OC_SAT (1u << 5)
#define OC_SUN (1u << 6)

typedef struct {
    uint8_t id;                     /* 1..255 (0 = "always" is implicit) */
    uint8_t days;                   /* OC_MON | ... */
    oc_time_interval iv[2];
} oc_time_profile;

bool oc_profile_active(const oc_time_profile *p, const oc_local_time *lt);

#ifdef __cplusplus
}
#endif
#endif /* OPENCYLINDER_OC_TIME_H */
