/* VT-05b desktop build of the same guard.c the board compiles. Reads the exact lines sent to the board:
   "R min_interval_ms" resets the guard; "V id session dose issued_ms now_ms map" checks one command.
   Prints the same reply format as the board: "R ok <iv>" and "V id code dosebits" (no cycle count). */
#include <stdio.h>
#include <string.h>
#include "../src/guard.h"
int main(void) {
    Guard g; int ready = 0; char line[160];
    while (fgets(line, sizeof line, stdin)) {
        if (line[0] == 'R') {
            unsigned long iv;
            if (sscanf(line + 1, "%lu", &iv) != 1) { puts("R bad args"); continue; }
            guard_init_bench(&g, (uint32_t)iv); ready = 1; printf("R ok %lu\n", iv);
        } else if (line[0] == 'V') {
            unsigned long id, sess, issued, now; float dose, mp;
            if (!ready || sscanf(line + 1, "%lu %lu %f %lu %lu %f", &id, &sess, &dose, &issued, &now, &mp) != 6) { puts("V bad args"); continue; }
            Command c = { (uint32_t)id, (uint32_t)sess, dose, (uint32_t)issued };
            uint32_t bits; memcpy(&bits, &dose, 4);
            int r = guard_check(&g, &c, (uint32_t)now, mp);
            printf("V %lu %d %08lx\n", id, r, (unsigned long)bits);
        }
    }
    return 0;
}
