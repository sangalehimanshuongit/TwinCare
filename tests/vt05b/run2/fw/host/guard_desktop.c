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
            Command c; uint32_t now; float mp;
            if (!ready || !guard_parse_v(line + 1, &c, &now, &mp)) { puts("V bad args"); continue; }
            uint32_t bits; memcpy(&bits, &c.dose, 4);
            int r = guard_check(&g, &c, now, mp);
            printf("V %lu %d %08lx\n", (unsigned long)c.id, r, (unsigned long)bits);
        }
    }
    return 0;
}
