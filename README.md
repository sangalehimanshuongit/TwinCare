# TwinCare

**TwinCare is a test bench for bedside software that helps clinicians dose a drug that raises blood pressure.** That drug takes minutes to work, so the number on the monitor has not yet caught up with the last dose. TwinCare lets the software prove, on simulated patients, that it can see a drop coming before it goes near a real patient.

Every test, chart and photo is on the **[bench record](https://sangalehimanshuongit.github.io/TwinCare/)**.

## The patient

A patient in a cardiac intensive care unit may be in shock. Their circulation cannot hold blood pressure up without drugs. In 16 advanced North American cardiac units, 22 % of admissions met shock criteria. Between 31 and 39 % of those patients died in hospital. One study followed patients in cardiogenic shock (shock caused by the heart failing to pump enough blood). A mean pressure below 65 mmHg (millimetres of mercury) in the first 24 hours went with 57 % mortality. Without it, mortality was 28 %.

## The problem at the bedside

In many units, a critical care nurse keeps blood pressure in range by hand with a vasopressor (a drug that raises blood pressure). Its effect typically takes 3 to 5 minutes to show. So the monitor does not yet show the last dose. Raise the dose too soon and two changes act at once, which can overshoot. Wait too long and pressure stays low.

After cardiac surgery, nurses aiming for 65 to 75 mmHg changed the dose 13 times in 2 hours. Pressure stayed in that range 66 % of the time. It was below the range 12.5 % of the time and above it 20.6 %.

## What we are building

Software can warn early and suggest a dose. But it cannot be tried first on real patients. So we are building a bench to test it. The bench has three parts:

- a simulated patient, whose pressure responds to a dose after a realistic delay
- one small device that runs the software
- a screen where a clinician makes every decision

| Bedside step | The gap today | What TwinCare tests |
|---|---|---|
| Watch the pressure | The monitor shows now, not 10 minutes from now | A forecaster that warns at least 10 minutes before pressure falls below 65 mmHg |
| Change the dose | The screen does not show doses still taking effect | A digital twin (a running model of this patient) that tracks those doses and suggests one small change |
| Give the dose | An order can be out of date by the time it runs | A clinician's decision, a software check, and a hardware cut within 100 ms (milliseconds) if the software freezes |
| Hand over | The next clinician needs the full dose story | A handover summary, and a record of every event |
| Try new software | Real patients cannot be the first test | Repeatable runs on simulated patients for our sponsor's research lab |

**Where this could go:** Canada has about 3,170 intensive care beds. We expect hospitals and health authorities to be the buyers. Our venture plan starts with Alberta's adult cardiac units. Today TwinCare is a university capstone project, not a medical device.

## How we roll it out

<table>
<tr>
<td width="33%" valign="top"><h3>1. Laptop</h3><b>Done</b><br>Our patient code matches the reference model within 0.0002 mmHg.</td>
<td width="33%" valign="top"><h3>2. Development board</h3><b>27 Nov 2026</b><br>One simulated patient runs end to end for an hour on the ESP32-S3 board, a small ready-made computer board.</td>
<td width="33%" valign="top"><h3>3. Our own board</h3><b>Apr 2027</b><br>Three simulated patients run at once on our custom circuit boards.</td>
</tr>
</table>

## What keeps the dose safe

<table>
<tr>
<td width="33%" valign="top"><h3>Clinician approval</h3>Every proposed dose waits for a clinician to approve it.</td>
<td width="33%" valign="top"><h3>5,030 of 5,030</h3>Unsafe commands refused by our software dose guard in laptop tests. All 4,979 safe ones passed. The guard rechecks each dose just before it is sent.</td>
<td width="33%" valign="top"><h3>69.1 ms</h3>Worst-case designed time for a watchdog chip to cut the dose if the program freezes. The limit is 100 ms. On the bench, 360 of 360 forced freezes were cut, the slowest in 65.7 ms.</td>
</tr>
</table>

## Explore

<table>
<tr>
<td width="33%" valign="top"><h3><a href="hardware/README.md">Hardware</a></h3>Board choice, safety circuit and design log.</td>
<td width="33%" valign="top"><h3><a href="firmware/README.md">Firmware</a> and <a href="ml/README.md">ML</a></h3>Simulated patient, dose guard and small machine learning test models.</td>
<td width="33%" valign="top"><h3><a href="reference/lag_aware_sim.py">Reference model</a></h3>The Python model that the patient code is checked against.</td>
</tr>
</table>

---

ENGG 501 Team 11, University of Calgary. Our full project records stay private, because they hold survey responses and sponsor records.

<sub>**AI use.** Claude, by Anthropic PBC, was used to synthesize the team's notes and ideas into these pages, to help with formatting and to draft the prototype code in `firmware/` and `ml/`. The repository reflects the team's ideas and work, and the team takes full responsibility for it.</sub>
