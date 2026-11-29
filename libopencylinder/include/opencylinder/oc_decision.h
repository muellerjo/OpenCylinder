/*
 * libopencylinder — the lock's access decision on a user card.
 * spec/card-format.md, format version 1, "How a cylinder decides".
 *
 * Call it AFTER the card authenticated with this site's read key (key 1) and
 * files 0 and 1 were read in full communication mode. The decision itself
 * needs no crypto, no heap and no OS: card bytes + the lock's configuration in,
 * decision out.
 *
 * Conformance: conformance/decisions-v1.json — every implementation must
 * reproduce every vector (tests/test_conformance.c).
 *
 * SPDX-License-Identifier: MIT
 */
#ifndef OPENCYLINDER_OC_DECISION_H
#define OPENCYLINDER_OC_DECISION_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "oc_time.h"

#ifdef __cplusplus
extern "C" {
#endif

#define OC_FORMAT_VERSION_1 1u
#define OC_HEADER_SIZE      16u   /* file 0 */
#define OC_ENTRY_SIZE       4u    /* file 1, per entry */
#define OC_MAX_ENTRIES      64u   /* file 1 up to 256 bytes */
#define OC_ENTRY_DOOR       0x01u
#define OC_ENTRY_ZONE       0x02u /* any other type: entry ignored */

typedef struct {
    uint8_t format_version;
    uint8_t entry_count;
    uint32_t credential_id;
    uint32_t valid_until;         /* Unix UTC seconds, 0 = no expiry */
    uint32_t issued_at;           /* Unix UTC seconds */
} oc_card_header;

typedef struct {
    uint8_t type;                 /* OC_ENTRY_DOOR / OC_ENTRY_ZONE */
    uint16_t target_id;           /* door or zone ID */
    uint8_t time_profile;         /* 0 = always */
} oc_access_entry;

/* What one lock knows after commissioning (never stored on the card). */
typedef struct {
    uint16_t door_id;
    const uint16_t *zones;        size_t zone_count;
    const uint32_t *blacklist;    size_t blacklist_count;   /* credential IDs */
    const oc_time_profile *profiles; size_t profile_count;
    const oc_tz_rule *tz;         /* site time zone, NULL = UTC */
} oc_lock_config;

typedef enum {
    OC_OPEN = 0,
    OC_DENY_UNKNOWN_FORMAT,       /* format_version not supported: never guess */
    OC_DENY_MALFORMED,            /* entry_count > 64, or short data */
    OC_DENY_TIME_UNKNOWN,         /* card has an expiry, the lock has no time */
    OC_DENY_EXPIRED,
    OC_DENY_BLACKLISTED,
    OC_DENY_NOT_AT_THIS_TIME,     /* a matching entry, but its profile does not allow now */
    OC_DENY_NO_RIGHT              /* no entry for this door or its zones */
} oc_decision;

typedef struct {
    oc_decision decision;
    oc_access_entry matched;      /* OPEN: the entry that opened; NOT_AT_THIS_TIME: the last blocked one */
} oc_result;

/* File 0 (16 bytes, little-endian) -> header. False if `len` < 16. */
bool oc_parse_header(const uint8_t *file0, size_t len, oc_card_header *out);

/* Entry `index` of file 1. False if it lies outside `len`. */
bool oc_parse_entry(const uint8_t *file1, size_t len, uint8_t index, oc_access_entry *out);

/* The checks that need only the header (before reading the access list):
 * format version, entry count, time-unknown rule, expiry, blacklist — in this
 * order. OC_OPEN = the card may proceed to the access-list check. */
oc_decision oc_check_header(const oc_card_header *h, const oc_lock_config *lock,
                            bool time_known, uint32_t now);

/* The full decision on header + access list (file 1 as read from the card;
 * it must hold at least entry_count entries). */
oc_result oc_decide(const oc_card_header *h, const uint8_t *file1, size_t file1_len,
                    const oc_lock_config *lock, bool time_known, uint32_t now);

/* Stable identifiers ("open", "expired", ...) as used in the conformance vectors. */
const char *oc_decision_id(oc_decision d);
/* Human-readable reason. */
const char *oc_decision_text(oc_decision d);

#ifdef __cplusplus
}
#endif
#endif /* OPENCYLINDER_OC_DECISION_H */
