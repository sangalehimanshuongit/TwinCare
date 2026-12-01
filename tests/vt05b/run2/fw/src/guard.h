/*
 * TwinCare final dose check (guard): declarations. VT-05b, 30 Nov 2026.
 * The logic lives in guard.c, one C file compiled unchanged by the board build
 * (PlatformIO, xtensa gcc) and by the desktop harness (host/guard_desktop.c, cc).
 */
#ifndef TWINCARE_GUARD_H
#define TWINCARE_GUARD_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef enum { G_OK = 0, G_WRONG_SESSION, G_DUPLICATE, G_STALE, G_OUT_OF_LIMIT, G_STEP_TOO_LARGE, G_MAP_HIGH, G_MAP_LOW, G_TOO_SOON } GuardResult;

typedef struct { uint32_t id, session; float dose; uint32_t issued_ms; } Command;

typedef struct {
    uint32_t session, last_id;
    int has_last;
    float current, min, max, max_step;
    uint32_t freshness_ms;
    /* Clinical-state limits, 19 Nov. Source: team simulation lag_aware_sim.py (target band 65 to 75 mmHg,
       one decision per 60 s). NOT clinically validated. Clinician approval pending (DI-05). */
    float map_lo, map_hi; uint32_t min_interval_ms, last_ok_ms;
    uint32_t rejected[9];
} Guard;

/* Bench settings: session 42, start dose 0.05, limits 0 to 0.5 ug/kg/min, step 0.03, 5 s freshness,
   band 65 to 75 mmHg. The board's G command uses min_interval_ms 60000; VT-05 used 0. */
void guard_init_bench(Guard *g, uint32_t min_interval_ms);
GuardResult guard_check(Guard *g, const Command *c, uint32_t now_ms, float map);
/* Shared parse of the V test line (without the 'V'); normalises a -0.0 dose to +0.0. Returns 1 on success. */
int guard_parse_v(const char *s, Command *c, uint32_t *now_ms, float *map);

#ifdef __cplusplus
}
#endif
#endif
