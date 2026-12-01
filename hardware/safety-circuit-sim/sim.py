#!/usr/bin/env python3
"""TwinCare v1.1 safety circuit: behavioural simulation (time-stepped, 5 us).

Netlist from guide.tex Tables wireU2/U3/U4 and bb.tex. Timing from the
MAX6746 datasheet (19-2530): tWD = 5.06e6 * C_SWT, tRP = 5.06e6 * C_SRT (s, F),
table spread at 1500 pF = 5.692/7.590/9.487 ms = -25 % / +25 %.
Run: .venv/bin/python sim.py   (writes results.json, waves.png)
"""
import json, math, sys

VCC = 3.3
DT = 5                      # us per step
C1, C2 = 13.2e-9, 10e-9     # SWT, SRT capacitors
K = 5.06e6                  # datasheet constant
IC_TOL, CAP_TOL = 0.25, 0.10
LIMIT_MS = 100.0            # firmware LIMIT_US / DI-05b
T_BOOT = 350_000            # us, ESP32 ROM + bootloader, GPIOs hi-Z (pulls rule)
FIRST_PULSE = 100_000       # firmware FIRST_PULSE_DELAY_MS
WDI_PERIOD = 20_000
PD_GATE, PD_FF = 30e-3, 40e-3   # ms, 74HC at 3.3 V (typ, for the cut-time sum)


def timings():
    out = {}
    for name, c in (("tWD", C1), ("tRP", C2)):
        typ = K * c * 1e3
        out[name] = dict(typ=typ, ic_min=typ * (1 - IC_TOL), ic_max=typ * (1 + IC_TOL),
                         min=typ * (1 - IC_TOL) * (1 - CAP_TOL), max=typ * (1 + IC_TOL) * (1 + CAP_TOL))
    return out


def run(twd_ms, trp_ms, script, t_end_ms, q_init=1, pwm_stuck_high=False, trace=None):
    """script: list of (t_ms after power, cmd). cmds: a d x f r S1c S1o.
    Returns list of samples (t_us, wdi, wdo_n, q, pwm, ovr_n, dose_out) decimated in `trace`."""
    twd, trp = int(twd_ms * 1000), int(trp_ms * 1000)
    script = sorted(script)
    si = 0
    wdi_on = dose_on = False
    s1_closed = False
    next_pulse = T_BOOT + FIRST_PULSE
    wdi_hi_until = -1
    arm_hi_until = -1
    # U2 state: power-on reset
    in_reset, reset_end, wd_start = True, trp, 0
    q = q_init
    prev_wdi = prev_arm = 0
    rec = dict(t=[], wdi=[], wdo=[], q=[], pwm=[], ovr=[], out=[], arm=[])
    ev = dict(wdi_fall=[], wdo_fall=[], wdo_rise=[], out_last_high=None, arm=[])
    t = 0
    t_end = int(t_end_ms * 1000)
    while t < t_end:
        booted = t >= T_BOOT
        # ---- firmware ----
        while si < len(script) and t >= script[si][0] * 1000:
            c = script[si][1]; si += 1
            if c == 'a': arm_hi_until = t + 50; ev['arm'].append(t)
            elif c == 'd': dose_on = True
            elif c == 'x': dose_on = False
            elif c == 'f': wdi_on = False
            elif c == 'r': wdi_on = True; next_pulse = t + WDI_PERIOD
            elif c == 'S1c': s1_closed = True
            elif c == 'S1o': s1_closed = False
        if booted and t == T_BOOT + FIRST_PULSE and si == 0 or (booted and not wdi_on and t == T_BOOT + FIRST_PULSE):
            wdi_on = True
        if wdi_on and t >= next_pulse:
            wdi_hi_until = t + 20; next_pulse += WDI_PERIOD
        wdi = 1 if t < wdi_hi_until else 0            # R2 holds 0 while hi-Z
        arm = 1 if t < arm_hi_until else 0            # R6 holds 0 while hi-Z
        pwm = 1 if pwm_stuck_high else (1 if (dose_on and (t % 1000) < 500) else 0)  # R1 holds 0 while hi-Z
        # ---- U2 MAX6746 ----
        if prev_wdi == 1 and wdi == 0:
            ev['wdi_fall'].append(t)
            if not in_reset: wd_start = t
        if in_reset:
            if t >= reset_end:
                in_reset = False; wd_start = t; ev['wdo_rise'].append(t)
        elif t - wd_start >= twd:
            in_reset = True; reset_end = t + trp; ev['wdo_fall'].append(t)
        wdo_n = 0 if in_reset else 1
        # ---- U3 74HC74 half: PRE=1, D=1, CLR=WDO_N, CLK=ARM ----
        if wdo_n == 0: q = 0
        elif prev_arm == 0 and arm == 1: q = 1
        # ---- S1 / R3 ----
        ovr_n = 0 if s1_closed else 1
        # ---- U4 74HC08 ----
        y1 = q & pwm
        out = y1 & ovr_n
        if out: ev['out_last_high'] = t
        prev_wdi, prev_arm = wdi, arm
        for k, v in (('t', t), ('wdi', wdi), ('wdo', wdo_n), ('q', q), ('pwm', pwm), ('ovr', ovr_n), ('out', out), ('arm', arm)):
            rec[k].append(v)
        t += DT
    return rec, ev


def duty(rec, a_ms, b_ms, key='out'):
    a, b = int(a_ms * 1000 / DT), int(b_ms * 1000 / DT)
    seg = rec[key][a:b]
    return 100.0 * sum(seg) / len(seg)


def led_model():
    """Static levels. LED: Shockley fit, n*Vt = 52 mV, Vf = 2.0 V at 20 mA (amber), 1.8 V (red)."""
    nvt = 0.052
    def solve(vsrc, r, vf20):
        isat = 0.02 / math.exp(vf20 / nvt)
        lo, hi = 0.0, vsrc
        for _ in range(80):
            v = (lo + hi) / 2
            if isat * math.exp(v / nvt) > (vsrc - v) / r: hi = v
            else: lo = v
        return v, (vsrc - v) / r
    res = {}
    # D1: HC08 output (Ron 60..250 ohm at 3.3 V) + R4 330
    for tag, ron in (('typ', 60), ('worst', 250)):
        v, i = solve(VCC, 330 + ron, 2.0)
        res[f'D1_{tag}'] = dict(I_mA=i * 1e3, DOSE_OUT_V=VCC - i * ron)
    v, i = solve(VCC - 0.3, 1000, 1.8)   # D2 with U2 VOL 0.3 V
    res['D2_on'] = dict(I_mA=i * 1e3)
    res['OVR_N_open_V'] = VCC - 10e3 * 1.05e-6      # R3 * (HC 1 uA + ESP32 50 nA leakage)
    res['OVR_N_closed_V'] = 0.0
    res['R3_current_closed_mA'] = VCC / 10e3 * 1e3
    # Fault hypothesis H1: R3 pull-up feeds D1 via R4 (OVR_N / DOSE_OUT column slip), gate not on the net
    v, i = solve(VCC, 10e3 + 330, 2.0)
    res['H1_node_V'] = v + i * 330
    res['H1_I_mA'] = i * 1e3
    return res


def main():
    T = timings()
    R = dict(timings=T, scenarios=[])
    def add(name, expect, got, ok):
        R['scenarios'].append(dict(name=name, expected=expect, simulated=got, result='PASS' if ok else 'FAIL'))

    corners = dict(typ=(T['tWD']['typ'], T['tRP']['typ']), min=(T['tWD']['min'], T['tRP']['min']),
                   max=(T['tWD']['max'], T['tRP']['max']))
    B = (T_BOOT + FIRST_PULSE) / 1000    # 450 ms: first WDI pulse
    script = [(B + 150, 'd'), (B + 250, 'a'), (B + 450, 'S1c'), (B + 550, 'S1o'), (B + 650, 'x'),
              (B + 750, 'd'), (B + 850, 'f'), (B + 1150, 'r'), (B + 1650, 'a')]
    keep = None
    for cn, (twd, trp) in corners.items():
        # 1 power-up, worst case: latch wakes set, PWM stuck high
        rec, ev = run(twd, trp, [], B + 150, q_init=1, pwm_stuck_high=True)
        hi_us = sum(rec['out']) * DT
        add(f'1 power-up [{cn}] (Q wakes 1, PWM stuck high)', 'DOSE_OUT high 0 us',
            f'DOSE_OUT high {hi_us} us; {len(ev["wdo_fall"]) + 1} reset pulses before WDI starts', hi_us == 0)
        rec, ev = run(twd, trp, script, B + 1900, q_init=1)
        if cn == 'typ': keep = (rec, ev)
        d = duty(rec, B + 160, B + 240); add(f'2a dose on, not armed [{cn}]', 'duty 0 %', f'{d:.1f} %', d == 0)
        d = duty(rec, B + 260, B + 440); add(f'2b arm + dose on [{cn}]', 'duty 50 % at 1 kHz', f'{d:.1f} %', abs(d - 50) < 0.5)
        d = duty(rec, B + 460, B + 540); add(f'5 S1 closed (override) [{cn}]', 'duty 0 %, OVR_N 0 V', f'{d:.1f} %, OVR_N 0.00 V', d == 0)
        d = duty(rec, B + 560, B + 640); add(f'6 S1 reopened, no re-arm [{cn}]', 'duty 50 %, OVR_N 3.3 V', f'{d:.1f} %, OVR_N {led_model()["OVR_N_open_V"]:.2f} V', abs(d - 50) < 0.5)
        d = duty(rec, B + 660, B + 740); add(f'3 dose off [{cn}]', 'duty 0 %', f'{d:.1f} %', d == 0)
        # 4 WDI frozen at B+850
        tf = (B + 850) * 1000
        last_edge = max(e for e in ev['wdi_fall'] if e <= tf)
        wdo = min(e for e in ev['wdo_fall'] if e > tf)
        last_hi = max(i * DT for i, v in enumerate(rec['out']) if v and i * DT < (B + 1150) * 1000)
        t_wdo = (wdo - last_edge) / 1000
        t_cut = t_wdo + PD_FF + 2 * PD_GATE          # CLR->Q + two gates
        add(f'4a WDI frozen: cut time [{cn}]', f'<= {LIMIT_MS:.0f} ms from last WDI falling edge',
            f'WDO_N falls {t_wdo:.2f} ms, DOSE_OUT cut by {t_cut:.2f} ms (last high sample {((last_hi - last_edge) / 1000):.2f} ms)',
            t_cut <= LIMIT_MS and (last_hi - last_edge) / 1000 <= LIMIT_MS)
        d = duty(rec, B + 1150, B + 1650); w = duty(rec, B + 1150 + trp + 1, B + 1650, 'wdo')
        add(f'4b WDI resumed, not re-armed [{cn}]', 'duty 0 % for 500 ms, WDO_N back to 1', f'{d:.1f} %, WDO_N high {w:.0f} % of window after reset pulse', d == 0 and w == 100)
        d = duty(rec, B + 1660, B + 1890); add(f'4c re-armed [{cn}]', 'duty 50 %', f'{d:.1f} %', abs(d - 50) < 0.5)
        f = [e for e in ev['wdo_fall'] if B * 1000 + twd * 1000 < e < tf] + [e for e in ev['wdo_fall'] if e > (B + 1150 + twd) * 1000]
        add(f'7 no false trip while WDI runs every 20 ms [{cn}]', '0 faults', f'{len(f)} faults; margin {twd - 20:.1f} ms', len(f) == 0)
    # 8 design limit: ARM between reset pulses while WDI is frozen
    twd, trp = corners['max']
    rec, ev = run(twd, trp, [(B + 100, 'd'), (B + 150, 'f')], B + 600)
    fall = [e for e in ev['wdo_fall'] if e > (B + 150) * 1000][0]
    t_arm = (fall + trp * 1000) / 1000 + 0.1
    rec, ev = run(twd, trp, [(B + 100, 'd'), (B + 150, 'f'), (t_arm, 'a')], B + 600)
    his = [i * DT for i, v in enumerate(rec['out']) if v and i * DT > t_arm * 1000]
    win = (his[-1] - his[0]) / 1000 if his else 0
    add('8 ARM edge between reset pulses, WDI still frozen [max]', 'design intent: latch holds the cut until WDI is back',
        f'dose passes for {win:.1f} ms per ARM edge (bounded by tWD)', False)
    R['static'] = led_model()
    # gap tolerance
    R['wdi_gap'] = dict(period_ms=20, tWD_min=T['tWD']['min'], tolerates_gap_ms=T['tWD']['min'],
                        margin_over_40p4_ms=T['tWD']['min'] - 40.4, cut_margin_ms=LIMIT_MS - T['tWD']['max'],
                        C1_max_nF_for_100ms=LIMIT_MS / (K * 1e3 * 1e-9 * (1 + IC_TOL)))
    json.dump(R, open('results.json', 'w'), indent=1)
    for s in R['scenarios']: print(f"{s['result']:4} | {s['name']} | exp: {s['expected']} | sim: {s['simulated']}")
    print(json.dumps(R['timings'], indent=0)); print(json.dumps(R['static'], indent=0)); print(R['wdi_gap'])
    try:
        import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
        rec, ev = keep
        step = 20
        t = [x / 1000 for x in rec['t'][::step]]
        fig, ax = plt.subplots(6, 1, sharex=True, figsize=(11, 6.5))
        for a, (k, lab) in zip(ax, (('wdi', 'WDI'), ('wdo', 'WDO_N'), ('arm', 'ARM'), ('q', 'DOSE_EN (Q)'), ('ovr', 'OVR_N'), ('out', 'DOSE_OUT'))):
            n = len(rec[k]) // step
            y = [max(rec[k][i * step:(i + 1) * step]) for i in range(n)]
            a.step(t[:n], y, where='post', lw=0.7); a.set_ylabel(lab, rotation=0, ha='right', va='center'); a.set_yticks([0, 1]); a.set_ylim(-0.2, 1.3)
        ax[-1].set_xlabel('ms after power-on (typ corner: tWD 66.8 ms, tRP 50.6 ms)')
        fig.suptitle('TwinCare v1.1 safety circuit, behavioural simulation'); fig.tight_layout(); fig.savefig('waves.png', dpi=130)
    except Exception as e:
        print('plot skipped:', e)
    bad = [s for s in R['scenarios'] if s['result'] == 'FAIL' and not s['name'].startswith('8')]
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
