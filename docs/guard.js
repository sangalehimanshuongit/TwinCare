// JavaScript copy of guard_check() from firmware/guard.c, for the page demo only.
// The board runs the C code. CI checks that this copy gives the same result as the
// compiled C on all 40,009 VT-05 commands (tools/check_guard_js.py).
// Math.fround gives the same 32-bit float maths as the C code.
(function (root) {
  const f = Math.fround;
  const NAMES = ["accepted", "wrong session", "duplicate", "out of date", "out of limit", "step too large"];
  function newGuard() {
    return { session: 42, last_id: 0, has_last: false, current: f(0.05), min: f(0.0), max: f(0.5), max_step: f(0.03), freshness_ms: 5000 };
  }
  // fixed = true: the 26 Nov check. fixed = false: the check before it.
  function check(g, c, now, fixed) {
    const dose = f(c.dose);
    let r = 0;
    if (c.session !== g.session) r = 1;
    else if (g.has_last && c.id <= g.last_id) r = 2;
    else if (now < c.issued_ms || now - c.issued_ms > g.freshness_ms) r = 3;
    else if (fixed ? !(dose >= g.min && dose <= g.max) : (dose < g.min || dose > g.max)) r = 4;
    else {
      let step = f(dose - g.current);
      if (step < 0) step = -step;
      if (step > f(g.max_step + f(1e-6))) r = 5;
    }
    if (r === 0) { g.current = dose; g.last_id = c.id; g.has_last = true; }
    return r;
  }
  root.TwinGuard = { newGuard, check, NAMES };
  if (typeof module !== "undefined") module.exports = root.TwinGuard;
})(typeof window !== "undefined" ? window : globalThis);
