# Safety circuit timing model

`sim.py` is a computer model of the watchdog cut circuit, version 1.1. It steps through time every 5 µs (microseconds) and tracks each logic signal. It models the MAX6746 watchdog, the latch, the AND gate and the manual override switch. It checks that when the software's "still running" pulse stops, the dose signal is cut inside the limit. It does this at the typical, fastest and slowest part timings (the three timing corners). This matters because a real chip sits somewhere in that range, and the bench can only show one chip.

Result (17 Nov 2026): all 27 functional checks pass at all three corners. `RESULTS.md` lists one design limit and three errors in our documents. Raw numbers are in `results.json`, and waveforms (signals drawn over time) are in `waves.png`.

Run: `python3 sim.py` (needs numpy and matplotlib). The model does not cover breadboard parasitics (stray effects of wires and contacts), supply noise or ESD damage (damage from static electricity). The bench logs in `docs/data/` are the measured counterpart.
