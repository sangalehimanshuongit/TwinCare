/* Desktop harness for the board guard header (guard.h). Pressure held at 70 mmHg and
   minimum interval 0, so only rules 1 to 5 act. stdin "id,session,dose,issued_ms,now_ms". */
#include "guard.h"
int main(void) {
    Guard g = { .session = 42, .last_id = 0, .has_last = 0, .current = 0.05f,
                .min = 0.0f, .max = 0.5f, .max_step = 0.03f, .freshness_ms = 5000,
                .map_lo = 65.0f, .map_hi = 75.0f, .min_interval_ms = 0, .last_ok_ms = 0 };
    char line[128];
    while (fgets(line, sizeof line, stdin)) {
        Command c; unsigned long id, sess, issued, now; float dose;
        if (sscanf(line, "%lu,%lu,%f,%lu,%lu", &id, &sess, &dose, &issued, &now) != 5) continue;
        c.id = (uint32_t)id; c.session = (uint32_t)sess; c.dose = dose; c.issued_ms = (uint32_t)issued;
        printf("%d\n", (int)guard_check(&g, &c, (uint32_t)now, 70.0f));
    }
    return 0;
}
