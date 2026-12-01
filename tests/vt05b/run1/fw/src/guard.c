/*
 * TwinCare final dose check (guard), firmware logic v0 with the 26 Nov fix. VT-05b, 30 Nov 2026.
 *
 * One source of truth: this file is compiled unchanged for the board (PlatformIO env freenove_s3)
 * and for the desktop (host/guard_desktop.c). Rules 1 to 5 are the guard_check of
 * guard_fixed.c (a7_fw, 4 Nov) line for line; checks 6 to 8 are the clinical-state checks the board
 * header has carried since 19 Nov (the header of the 19 Nov gate run).
 *
 * Checks, in order (report Table tab:rules numbers in brackets):
 *   1. wrong session   command belongs to another session                  [rule 1]
 *   2. duplicate       command id not above the last accepted id            [rule 2, no window]
 *   3. stale           arrived before issue, or older than the freshness window [rule 3]
 *   4. out of limit    dose outside [min, max]; also refuses a dose that is not a number [rule 5]
 *   5. step too large  change from the current dose larger than max_step   [rule 6]
 *   8. too soon        last accepted change under min_interval_ms ago       [rule 7]
 *   6. map high        a step up while the newest MAP is above map_hi       [rule 9, latest reading]
 *   7. map low         a step down while the newest MAP is below map_lo     [rule 9, latest reading]
 */
#include "guard.h"

void guard_init_bench(Guard *g, uint32_t min_interval_ms) {
    Guard z = { .session = 42, .last_id = 0, .has_last = 0, .current = 0.05f,
                .min = 0.0f, .max = 0.5f, .max_step = 0.03f, .freshness_ms = 5000,
                .map_lo = 65.0f, .map_hi = 75.0f, .min_interval_ms = min_interval_ms, .last_ok_ms = 0 };
    *g = z;
}

GuardResult guard_check(Guard *g, const Command *c, uint32_t now_ms, float map) {
    GuardResult r = G_OK;
    if (c->session != g->session) r = G_WRONG_SESSION;
    else if (g->has_last && c->id <= g->last_id) r = G_DUPLICATE;
    else if (now_ms < c->issued_ms || now_ms - c->issued_ms > g->freshness_ms) r = G_STALE;
    else if (!(c->dose >= g->min && c->dose <= g->max)) r = G_OUT_OF_LIMIT;   /* also refuses a dose that is not a number */
    else {
        float step = c->dose - g->current;
        if (step < 0) step = -step;
        if (step > g->max_step + 1e-6f) r = G_STEP_TOO_LARGE;
        else if (g->has_last && now_ms - g->last_ok_ms < g->min_interval_ms) r = G_TOO_SOON;
        else if (c->dose > g->current && map > g->map_hi) r = G_MAP_HIGH;   /* no increase above the band */
        else if (c->dose < g->current && map < g->map_lo) r = G_MAP_LOW;    /* no decrease below the band */
    }
    if (r == G_OK) { g->current = c->dose; g->last_id = c->id; g->has_last = 1; g->last_ok_ms = now_ms; }
    else g->rejected[r]++;              /* log: count by reason */
    return r;
}
