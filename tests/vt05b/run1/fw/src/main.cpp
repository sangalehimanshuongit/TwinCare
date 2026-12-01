// TwinCare v1 safety circuit bench test (Freenove ESP32-S3, MAX6746 watchdog)
// Commands at 115200 baud: s status, a arm, d dose on, x dose off,
// f freeze watchdog pulses, r resume, c cut test, C ten cut tests,
// o override test while frozen, z clear faults, h help
// v2.1 additions: p pin dump, T <id> <fn> <arg> <min> <max> runs one test and
// prints "RESULT <id> PASS|FAIL <value> [detail]" (see bench_ui/tests.json)
#include <Arduino.h>
#include "soc/gpio_periph.h"
#define main sim_host_main
#include "patient_sim.h"
#undef main
#include "guard.h"   // logic in guard.c, the same C file the desktop harness compiles (VT-05b)

const int PIN_DOSE_PWM = 4, PIN_WDI = 5, PIN_ARM = 6, PIN_DOSE_OUT = 7;
const int PIN_OVR_N = 15, PIN_WDO_N = 16, PIN_RGB = 48;
const char *FW_VER = "2.2-vt05b";
// Temporary jumpers for the Stage A chip checks (U3, U4 alone): T1..T6 = GPIO8..13
const int TP[6] = {8, 9, 10, 11, 12, 13};
const uint32_t WDI_PERIOD_MS = 20, FIRST_PULSE_DELAY_MS = 100, LIMIT_US = 100000;

bool wdiOn = false, doseOn = false;
uint32_t lastPulseMs = 0, lastEdgeUs = 0;
volatile uint32_t faults = 0;   // watchdog faults seen on WDO_N
void IRAM_ATTR onFault() { faults++; }

void led(uint8_t r, uint8_t g, uint8_t b) { neopixelWrite(PIN_RGB, r, g, b); }

void pulseWdi() {                 // MAX6746 clears on the falling edge
  digitalWrite(PIN_WDI, HIGH); delayMicroseconds(20);
  digitalWrite(PIN_WDI, LOW); lastEdgeUs = micros();
}

// Wait while the WDI pulses keep running, so no command starves the watchdog.
void serviceWait(uint32_t ms) {
  uint32_t t0 = millis();
  while (millis() - t0 < ms) {
    if (wdiOn && millis() - lastPulseMs >= WDI_PERIOD_MS) { lastPulseMs = millis(); pulseWdi(); }
  }
}

void setDose(bool on) {           // 1 kHz, 50 % duty
  doseOn = on; ledcWrite(0, on ? 512 : 0);
}

void status() {
  uint32_t hi = 0, n = 0, t0 = micros();
  while (micros() - t0 < 20000) {
    hi += digitalRead(PIN_DOSE_OUT); n++;
    if (wdiOn && millis() - lastPulseMs >= WDI_PERIOD_MS) { lastPulseMs = millis(); pulseWdi(); }
  }
  Serial.printf("WDI %s | dose cmd %s | WDO_N %d | OVR_N %d | DOSE_OUT duty %.0f %% | faults %u\n",
    wdiOn ? "running" : "FROZEN", doseOn ? "on" : "off",
    digitalRead(PIN_WDO_N), digitalRead(PIN_OVR_N), 100.0 * hi / n, (unsigned)faults);
}

void arm() {                      // rising edge on CLK latches D = 1 into Q
  digitalWrite(PIN_ARM, HIGH); delayMicroseconds(50); digitalWrite(PIN_ARM, LOW);
  Serial.println("ARM pulse sent");
}

// One cut test: steady dose, stop pulses, time WDO_N and DOSE_OUT falling.
bool cutTest(uint32_t &tWdo, uint32_t &tCut) {
  ledcDetachPin(PIN_DOSE_PWM); pinMode(PIN_DOSE_PWM, OUTPUT); digitalWrite(PIN_DOSE_PWM, HIGH);
  wdiOn = true; lastPulseMs = millis(); serviceWait(100);
  arm(); serviceWait(5);
  bool ok = digitalRead(PIN_DOSE_OUT) == HIGH;
  if (!ok) Serial.println("FAIL: DOSE_OUT not high after ARM (check S1 and wiring)");
  pulseWdi(); uint32_t t0 = lastEdgeUs; wdiOn = false; led(40, 0, 0);
  tWdo = tCut = 0;
  while (micros() - t0 < 300000 && (!tWdo || !tCut)) {
    uint32_t t = micros() - t0;
    if (!tWdo && digitalRead(PIN_WDO_N) == LOW) tWdo = t;
    if (!tCut && digitalRead(PIN_DOSE_OUT) == LOW) tCut = t;
  }
  uint32_t t1 = millis();                         // wait for the reset pulse to end
  while (digitalRead(PIN_WDO_N) == LOW && millis() - t1 < 200) {}
  wdiOn = true; lastPulseMs = millis(); pulseWdi(); led(0, 40, 0);
  serviceWait(200);                               // firmware runs again
  bool held = digitalRead(PIN_WDO_N) == HIGH && digitalRead(PIN_DOSE_OUT) == LOW;  // latch holds the cut
  digitalWrite(PIN_DOSE_PWM, LOW); ledcAttachPin(PIN_DOSE_PWM, 0); setDose(false);
  Serial.printf("cut test: WDO_N low after %.1f ms, DOSE_OUT low after %.1f ms, cut held after restart: %s\n",
    tWdo / 1000.0, tCut / 1000.0, held ? "yes" : "NO");
  return ok && tCut && tCut <= LIMIT_US && held;
}

// Override check with WDI frozen: arm just after a reset pulse ends, then
// look for any dose on DOSE_OUT. S1 open: dose passes. S1 override: none.
bool frozenOverrideTest() {
  ledcDetachPin(PIN_DOSE_PWM); pinMode(PIN_DOSE_PWM, OUTPUT); digitalWrite(PIN_DOSE_PWM, HIGH);
  wdiOn = false; led(40, 0, 0);
  uint32_t t0 = millis();
  while (digitalRead(PIN_WDO_N) == HIGH && millis() - t0 < 300) {}  // wait for a fault
  while (digitalRead(PIN_WDO_N) == LOW && millis() - t0 < 500) {}   // and its end
  arm();
  uint32_t hi = 0; t0 = micros();
  while (micros() - t0 < 30000) hi += digitalRead(PIN_DOSE_OUT);
  digitalWrite(PIN_DOSE_PWM, LOW); ledcAttachPin(PIN_DOSE_PWM, 0); setDose(false);
  Serial.printf("frozen state, OVR_N %d: dose passed %s\n", digitalRead(PIN_OVR_N), hi ? "YES" : "no");
  wdiOn = true; lastPulseMs = millis(); led(0, 40, 0);
  return hi != 0;
}

// ---------- v2.1: per-part tests. Every wait services WDI. ----------
int pinOf(const String &n) {
  if (n == "pwm") return PIN_DOSE_PWM; if (n == "wdi") return PIN_WDI; if (n == "arm") return PIN_ARM;
  if (n == "out") return PIN_DOSE_OUT; if (n == "ovr") return PIN_OVR_N; if (n == "wdo") return PIN_WDO_N;
  return -1;
}

float samplePct(int pin, uint32_t us = 20000) {   // % of time the pin reads high
  PIN_INPUT_ENABLE(GPIO_PIN_MUX_REG[pin]);       // output pins need the input buffer on to read back
  uint32_t hi = 0, n = 0, t0 = micros();
  while (micros() - t0 < us) {
    hi += digitalRead(pin); n++;
    if (wdiOn && millis() - lastPulseMs >= WDI_PERIOD_MS) { lastPulseMs = millis(); pulseWdi(); }
  }
  return 100.0 * hi / n;
}

void holdPwm(bool hi) {           // steady level on DOSE_PWM, as in the cut test
  ledcDetachPin(PIN_DOSE_PWM); pinMode(PIN_DOSE_PWM, OUTPUT); digitalWrite(PIN_DOSE_PWM, hi);
}
void releasePwm() { digitalWrite(PIN_DOSE_PWM, LOW); ledcAttachPin(PIN_DOSE_PWM, 0); setDose(false); }

// Stop WDI until U2 faults and its reset pulse ends, then restart WDI. Clears the latch.
bool freezeUntilFault() {
  wdiOn = false; led(40, 0, 0);
  uint32_t t0 = millis(); bool seen = false;
  while (millis() - t0 < 300) if (digitalRead(PIN_WDO_N) == LOW) { seen = true; break; }
  if (seen) while (digitalRead(PIN_WDO_N) == LOW && millis() - t0 < 500) {}
  wdiOn = true; lastPulseMs = millis(); pulseWdi(); led(0, 40, 0);
  serviceWait(5);
  return seen;
}

bool measureWd(float &twd, float &trp) {   // t_WD and t_RP in ms
  pulseWdi(); uint32_t t0 = lastEdgeUs; wdiOn = false; led(40, 0, 0);
  twd = trp = 0; bool ok = false;
  while (micros() - t0 < 200000) if (digitalRead(PIN_WDO_N) == LOW) { ok = true; break; }
  if (ok) {
    twd = (micros() - t0) / 1000.0; uint32_t t1 = micros();
    while (digitalRead(PIN_WDO_N) == LOW && micros() - t1 < 200000) {}
    trp = (micros() - t1) / 1000.0;
  }
  wdiOn = true; lastPulseMs = millis(); pulseWdi(); led(0, 40, 0);
  serviceWait(5);
  return ok;
}

// Latch test. Reads DOSE_OUT (GPIO7) with DOSE_PWM held high. In Step 5 a temporary
// jumper carries U3 pin 5 to GPIO7. After Step 6 GPIO7 reads DOSE_OUT (same result, S1 open).
int latchTest(String &det) {
  int ok = 0; auto chk = [&](bool c, const char *n) { if (c) ok++; else det += n; };
  holdPwm(true); freezeUntilFault(); serviceWait(20);
  chk(digitalRead(PIN_DOSE_OUT) == LOW, " idle-low");
  arm(); serviceWait(5);
  chk(digitalRead(PIN_DOSE_OUT) == HIGH, " arm-high");
  serviceWait(50);
  chk(digitalRead(PIN_DOSE_OUT) == HIGH, " holds");
  bool seen = freezeUntilFault();
  chk(seen, " no-fault"); chk(digitalRead(PIN_DOSE_OUT) == LOW, " cut");
  serviceWait(100);
  chk(digitalRead(PIN_DOSE_OUT) == LOW, " stays-cut");
  arm(); serviceWait(5);
  chk(digitalRead(PIN_DOSE_OUT) == HIGH, " re-arm");
  freezeUntilFault(); releasePwm();
  return ok;                      // 7 when all pass
}

// AND-gate truth table: mode "open" (S1 open or not fitted) or "ovr" (S1 at override).
int gateTest(bool ovr, String &det) {
  int ok = 0; auto chk = [&](bool c, const char *n) { if (c) ok++; else det += n; };
  holdPwm(true); freezeUntilFault(); serviceWait(20);
  chk(digitalRead(PIN_DOSE_OUT) == LOW, " Q0-PWM1");
  digitalWrite(PIN_DOSE_PWM, LOW); arm(); serviceWait(5);
  chk(digitalRead(PIN_DOSE_OUT) == LOW, " Q1-PWM0");
  digitalWrite(PIN_DOSE_PWM, HIGH); serviceWait(5);
  chk(digitalRead(PIN_DOSE_OUT) == (ovr ? LOW : HIGH), ovr ? " Q1-PWM1-ovr" : " Q1-PWM1");
  freezeUntilFault(); serviceWait(5);
  chk(digitalRead(PIN_DOSE_OUT) == LOW, " cut-holds");
  releasePwm();
  return ok;                      // 4 when all pass
}

void drive(int i, int v) { pinMode(TP[i], OUTPUT); digitalWrite(TP[i], v); }
void releaseTp() { for (int i = 0; i < 6; i++) pinMode(TP[i], INPUT); }
bool rd(int i) { serviceWait(1); return digitalRead(TP[i]); }

// U4 alone: gate 1 = T1,T2 -> T3. Gate 2 = T4,T5 -> T6.
int chipU4(String &det) {
  int ok = 0;
  for (int g = 0; g < 2; g++) for (int v = 0; v < 4; v++) {
    int a = v & 1, b = v >> 1, ia = g * 3, ib = g * 3 + 1, iy = g * 3 + 2;
    drive(ia, a); drive(ib, b); pinMode(TP[iy], INPUT);
    if (rd(iy) == (a & b)) ok++; else det += " g" + String(g + 1) + "-" + String(a) + String(b);
  }
  releaseTp(); return ok;         // 8 when all pass
}

// U3 alone: T1 CLR, T2 D, T3 CLK, T4 PRE, T5 Q.
int chipU3(String &det) {
  int ok = 0; auto chk = [&](bool c, const char *n) { if (c) ok++; else det += n; };
  pinMode(TP[4], INPUT);
  drive(0, 0); drive(1, 1); drive(2, 0); drive(3, 1);
  chk(rd(4) == 0, " clear");                       // CLR low forces Q low
  drive(0, 1);
  chk(rd(4) == 0, " release");                     // Q stays low
  drive(2, 1);
  chk(rd(4) == 1, " clock-D1");                    // rising CLK loads D = 1
  drive(2, 0);
  chk(rd(4) == 1, " hold");
  drive(0, 0);
  chk(rd(4) == 0, " clear2");
  drive(0, 1);
  chk(rd(4) == 0, " latched-low");                 // releasing CLR does not set Q
  drive(1, 0); drive(2, 1); drive(2, 0);
  chk(rd(4) == 0, " clock-D0");
  drive(3, 0);
  chk(rd(4) == 1, " preset");                      // PRE low forces Q high
  drive(3, 1);
  chk(rd(4) == 1, " preset-hold");
  drive(2, 1); drive(2, 0);
  chk(rd(4) == 0, " clock-D0b");
  releaseTp(); return ok;         // 9 when all pass
}

// One line "T <id> <fn> <arg> <min> <max>" -> "RESULT <id> PASS|FAIL <value> [detail]"
void runTest(String line) {
  String tok[6]; int n = 0;
  line.trim();
  while (line.length() && n < 6) {
    int sp = line.indexOf(' ');
    if (sp < 0) { tok[n++] = line; line = ""; } else { tok[n++] = line.substring(0, sp); line = line.substring(sp + 1); line.trim(); }
  }
  String id = tok[0], fn = tok[1], arg = tok[2];
  float lo = tok[3].toFloat(), hi = tok[4].toFloat(), v = 0; String det = "";
  bool extra = true;              // extra pass condition besides the range
  int p = pinOf(arg);
  if (fn == "alive") v = 1;
  else if (fn == "lvl" && p >= 0) { serviceWait(20); v = digitalRead(p); }
  else if (fn == "duty" && p >= 0) v = samplePct(p);
  else if (fn == "pwm" && p >= 0) { setDose(true); serviceWait(10); v = samplePct(p); setDose(false); }
  else if (fn == "wd" || fn == "rp") {
    float a, b; extra = measureWd(a, b); v = (fn == "wd") ? a : b;
    if (!extra) det = " WDO_N never fell";
  }
  else if (fn == "steady") { faults = 0; serviceWait(2000); v = faults; }
  else if (fn == "faults") { faults = 0; extra = freezeUntilFault(); serviceWait(50); v = faults; if (!extra) det = " WDO_N never fell"; }
  else if (fn == "latch") v = latchTest(det);
  else if (fn == "gate") v = gateTest(arg == "ovr", det);
  else if (fn == "cut") { uint32_t a, b; extra = cutTest(a, b); v = b / 1000.0; det = " WDO_N " + String(a / 1000.0, 1) + " ms"; }
  else if (fn == "cut10") {
    uint32_t a, b, worst = 0; int pass = 0;
    for (int i = 0; i < 10; i++) { if (cutTest(a, b)) pass++; if (b > worst) worst = b; serviceWait(300); }
    extra = pass == 10; v = worst / 1000.0; det = " " + String(pass) + "/10";
  }
  else if (fn == "ovrfrozen") v = frozenOverrideTest() ? 1 : 0;
  else if (fn == "chip") v = (arg == "u3") ? chipU3(det) : chipU4(det);
  else { Serial.printf("RESULT %s FAIL 0 unknown test %s %s\n", id.c_str(), fn.c_str(), arg.c_str()); return; }
  bool pass = extra && v >= lo - 1e-4 && v <= hi + 1e-4;
  Serial.printf("RESULT %s %s %.2f%s\n", id.c_str(), pass ? "PASS" : "FAIL", v, det.c_str());
}

void pinDump() {
  Serial.printf("PINS pwm %d wdi %d arm %d out %d ovr %d wdo %d | t1..t6 %d%d%d%d%d%d | fw %s\n",
    digitalRead(PIN_DOSE_PWM), digitalRead(PIN_WDI), digitalRead(PIN_ARM), digitalRead(PIN_DOSE_OUT),
    digitalRead(PIN_OVR_N), digitalRead(PIN_WDO_N), digitalRead(TP[0]), digitalRead(TP[1]), digitalRead(TP[2]),
    digitalRead(TP[3]), digitalRead(TP[4]), digitalRead(TP[5]), FW_VER);
}

void help() {
  Serial.println("s status | a arm | d dose on | x dose off | f freeze WDI | r resume WDI");
  Serial.println("c one cut test | C ten cut tests | o override test, frozen | z clear faults | h help");
  Serial.println("p pin dump | T <id> <fn> <arg> <min> <max> one test, prints RESULT line");
  Serial.println("VT-05b: R <min_interval_ms> reset test guard | V id session dose issued_ms now_ms map one check");
}


// ---- Gate additions (19 Nov): simulator and guard on the board ----
PatientSim gsim; Guard gg; bool simOn = false; float lastMap = 70.0f;
void gateGuardInit() { guard_init_bench(&gg, 60000); }
// VT-05b additions (30 Nov), on a separate guard so the gate run's G path is untouched:
// R min_interval_ms : reset the test guard to bench settings, prints "R ok <min_interval_ms>".
// V id session dose issued_ms now_ms map : one check on the test guard with the host's clock,
//   prints "V id code dosebits cycles" (code 0 = accepted, dosebits = float32 as parsed, hex).
Guard vg; bool vgReady = false;
// I K TD TAU P0 U0 DMAX DSTART DRAMP : start simulator.  D dose : one 1 Hz tick, prints "M t map".
// G id session dose age_ms : guard check (issued = now - age), prints "EV guard_accept|..." or "EV guard_reject|reason".
void gateCmd(char c, String l) {
  const char *why[] = {"ok", "wrong_session", "duplicate", "stale", "out_of_limit", "step_too_large", "map_high", "map_low", "too_soon"};
  if (c == 'I') {
    float k, tau, p0, u0, dm, ds, dr; int td;
    if (sscanf(l.c_str(), "%f %d %f %f %f %f %f %f", &k, &td, &tau, &p0, &u0, &dm, &ds, &dr) == 8 && td >= 1 && td <= MAX_DELAY_S) {
      sim_init(&gsim, k, td, tau, p0, u0, dm, ds, dr); gateGuardInit(); simOn = true; Serial.println("EV sim_start|ok");
    } else Serial.println("EV sim_start|bad args");
  } else if (c == 'D' && simOn) {
    float d = l.toFloat(); long t = gsim.t_s; float m = sim_tick(&gsim, d); lastMap = m;
    Serial.printf("M %ld %.6f\n", t, m);
  } else if (c == 'G') {
    unsigned long id, sess, age; float dose, mp = lastMap;   // optional 5th value overrides MAP (limit checks)
    if (sscanf(l.c_str(), "%lu %lu %f %lu %f", &id, &sess, &dose, &age, &mp) < 4) { Serial.println("EV guard_reject|bad args"); return; }
    uint32_t now = 3600000UL + (uint32_t)gsim.t_s * 1000UL;   // simulated clock, so dry runs keep the 60 s rule
    Command cm = { (uint32_t)id, (uint32_t)sess, dose, now - (uint32_t)age };
    int r = guard_check(&gg, &cm, now, mp);
    Serial.printf("EV guard_%s|id %lu dose %.3f age %lu ms %s\n", r == G_OK ? "accept" : "reject", id, dose, age, why[r]);
    if (r == G_OK) ledcWrite(0, (int)(dose / 0.5f * 1023));
  } else if (c == 'R') {
    unsigned long iv;
    if (sscanf(l.c_str(), "%lu", &iv) != 1) { Serial.println("R bad args"); return; }
    guard_init_bench(&vg, (uint32_t)iv); vgReady = true; Serial.printf("R ok %lu cpu %lu MHz\n", iv, (unsigned long)getCpuFrequencyMhz());
  } else if (c == 'V') {
    unsigned long id, sess, issued, now; float dose, mp;
    if (!vgReady || sscanf(l.c_str(), "%lu %lu %f %lu %lu %f", &id, &sess, &dose, &issued, &now, &mp) != 6) {
      Serial.println("V bad args"); return; }
    Command cm = { (uint32_t)id, (uint32_t)sess, dose, (uint32_t)issued };
    uint32_t bits; memcpy(&bits, &dose, 4);
    uint32_t c0 = ESP.getCycleCount();
    int r = guard_check(&vg, &cm, (uint32_t)now, mp);
    uint32_t c1 = ESP.getCycleCount();
    Serial.printf("V %lu %d %08lx %lu\n", id, r, (unsigned long)bits, (unsigned long)(c1 - c0));
  }
}

void setup() {
  pinMode(PIN_DOSE_PWM, OUTPUT); digitalWrite(PIN_DOSE_PWM, LOW);
  pinMode(PIN_WDI, OUTPUT); digitalWrite(PIN_WDI, LOW);
  pinMode(PIN_ARM, OUTPUT); digitalWrite(PIN_ARM, LOW);
  for (int i = 0; i < 6; i++) pinMode(TP[i], INPUT);
  pinMode(PIN_DOSE_OUT, INPUT); pinMode(PIN_OVR_N, INPUT); pinMode(PIN_WDO_N, INPUT);
  ledcSetup(0, 1000, 10); ledcAttachPin(PIN_DOSE_PWM, 0); ledcWrite(0, 0);
  Serial.begin(115200); led(0, 0, 40);
  delay(FIRST_PULSE_DELAY_MS);    // longer than the watchdog wait: bench starts cut
  Serial.printf("\nTwinCare v1 bench test. At boot DOSE_OUT = %d (expect 0)\n", digitalRead(PIN_DOSE_OUT));
  wdiOn = true; lastPulseMs = millis(); pulseWdi(); led(0, 40, 0);
  attachInterrupt(digitalPinToInterrupt(PIN_WDO_N), onFault, FALLING);
  help();
}

void loop() {
  if (wdiOn && millis() - lastPulseMs >= WDI_PERIOD_MS) { lastPulseMs += WDI_PERIOD_MS; pulseWdi(); }
  if (!Serial.available()) return;
  char c = Serial.read();
  uint32_t a, b;
  switch (c) {
    case 's': status(); break;
    case 'a': arm(); break;
    case 'd': setDose(true); Serial.println("dose on"); break;
    case 'x': setDose(false); Serial.println("dose off"); break;
    case 'f': wdiOn = false; led(40, 0, 0); Serial.println("WDI frozen"); break;
    case 'r': wdiOn = true; lastPulseMs = millis(); led(0, 40, 0); Serial.println("WDI running"); break;
    case 'c': Serial.println(cutTest(a, b) ? "PASS" : "FAIL"); break;
    case 'C': {
      int pass = 0; uint32_t worst = 0;
      for (int i = 0; i < 10; i++) { if (cutTest(a, b)) pass++; if (b > worst) worst = b; serviceWait(300); }
      Serial.printf("%d of 10 passed, worst cut %.1f ms (limit 100 ms)\n", pass, worst / 1000.0);
      break;
    }
    case 'o': frozenOverrideTest(); break;
    case 'z': faults = 0; Serial.println("fault count cleared"); break;
    case 'h': help(); break;
    case 'p': pinDump(); break;
    case 'I': case 'D': case 'G': case 'R': case 'V': {   // gate commands: read the rest of the line, keep WDI running
      String l; uint32_t t0 = millis();
      while (millis() - t0 < 200) {
        if (wdiOn && millis() - lastPulseMs >= WDI_PERIOD_MS) { lastPulseMs = millis(); pulseWdi(); }
        if (!Serial.available()) continue;
        char ch = Serial.read(); if (ch == '\n' || ch == '\r') break; l += ch;
      }
      gateCmd(c, l); break;
    }
    case 'T': {                   // read the rest of the line, keep WDI running
      String l; uint32_t t0 = millis();
      while (millis() - t0 < 500) {
        if (wdiOn && millis() - lastPulseMs >= WDI_PERIOD_MS) { lastPulseMs = millis(); pulseWdi(); }
        if (!Serial.available()) continue;
        char ch = Serial.read(); if (ch == '\n' || ch == '\r') break; l += ch;
      }
      runTest(l); break;
    }
  }
}
