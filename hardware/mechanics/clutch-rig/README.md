# Clutch test rig (H3)

A **2× scale**, 3D-printed model of the clutch in the cylinder body
(design option **D1 (b)**, [`design-plan.md`](../../design-plan.md) §3.2–3.7),
driven by a real N20 motor with a lead screw. It answers the biggest open
mechanical question — **can the clutch sit in the body, engaged by pulling a
rod through the knob shaft?** — and pins down travel, springs, tooth shape and
motor energy before anything is shrunk to the 17 mm cylinder.

![The rig: crank (= knob), two bearing blocks (= cylinder body), cam hub with lever (red), dog ring (blue), rod head (green), motor with lead screw and yoke (purple)](rig-assembly.png)

*Status: designed and checked in OpenSCAD (all parts closed solids, no
supports needed), including the [knob retention](#knob-retention--the-second-module)
in two variants; **not printed yet**.*

## How it works

```
 motor ─ lead screw ─ yoke ═╗                     cam hub   dog ring + cup
                            ║ fork in the groove     │ teeth ◁▷ teeth │ ┌───────┐
 rod collar ═══ control rod (M4, through the tube) ═╪════════════════╪═╪═══════╪═[engage spring]═ rod head
 crank ═══ knob shaft (Al tube 16 × 1) ═ block A ═ block B ═[cam]═[dog ring]│tube end│
                                                                          │[return │
                                                                          │ spring]│
                                                                          └─floor──┘
```

Both springs are small standard springs **on the control rod**: the return
spring sits inside the cup behind the dog ring (tube end → cup floor), the
engage spring outside it (cup floor → rod head).

- **At rest (yoke R)** the return spring pushes the cup — and with it the dog
  ring — away from the cam hub: turning the crank turns nothing.
- **Valid card (yoke E):** the motor pulls the rod 6 mm towards the knob. The
  rod head compresses the engage spring, which pushes the dog ring into the
  cam hub's teeth. If the teeth meet tip to tip, the spring waits — the first
  degrees of turning the crank snap them in.
- **C and K** (battery cover / knob release in the real lock) only push the
  rod away; the clutch stays open. Their marks are on the motor mount.

## What to buy

| Part | Spec | Note |
|---|---|---|
| Aluminium tube | 16 × 1 mm, **110 mm** | knob shaft (hardware store) |
| Threaded rod | **M4, ≈ 220 mm** (or a Ø 4 mm steel rod) | control rod; exact length: the `CUT:` line in the OpenSCAD console; set `rod_d` if yours differs |
| N20 gear motor with lead screw | **M4 × 55** or **M3 × 55** screw (45 mm fits too; **34 mm is too short**), **fast: ≈ 1000 rpm at 3 V** — see [Motor](#motor) | about 2–9 € ("GA12-N20 M4*55"); set `screw_m`, `screw_l` and measure `n20_l` |
| Compression springs | on the M4 rod: **inner Ø ≥ 5, outer Ø ≤ 15, free length ≈ 20 mm** | a standard assortment, see [Springs](#springs) |
| M3 grub screws + nuts | 6 each | crank, collar, rod head, rod collar, sleeve |
| M4 (or M3) nut | 1 | in the yoke, matching the lead screw (often included) |
| Wood screws Ø 4 | about 10 | onto a board ≥ 320 × 120 mm |
| Magnet Ø 6 × 3 mm + Hall sensor (optional) | e.g. DRV5032 / A3144 | position feedback, later |

### Springs

Both sit on the control rod, so any assortment of small compression springs
works: **inner Ø ≥ 5 mm** (a little play, so they don't catch in the thread),
**outer Ø ≤ 15 mm, free length 15–25 mm**, wire 0.6–1.2 mm. Have a few rates to combine — a **softer return spring**
(≈ 0.5–0.8 N/mm) and a **firmer engage spring** (≈ 1–1.5 N/mm).

Measure each one (2 minutes): free length and solid length with a calliper;
the rate on a kitchen scale (press 5 mm, grams ÷ 5 ÷ 102 = N/mm). Enter the
values (`ret_l0`, `ret_sl`, `k_ret`, `eng_l0`, `eng_sl`, `k_eng`) — OpenSCAD
then sizes the cup, prints the forces and **refuses** pairs where the clutch
would not stay open or would not stay in. Fine-tune the preload with the
printed shims (washers on the rod).

## Motor

The lead screw is the gear: an M3 thread moves the nut **0.5 mm per turn**, an
M4 thread **0.7 mm**, and both hold it without current (self-locking) whatever
the gearbox. M4 is a little faster for the same motor. So the motor
needs **speed, not torque** — the springs need about 10 N, which is about
0.03 kg·cm at the screw; every N20 has many times that.

| No-load speed | Rig, M3 (6 mm) | Rig, M4 (6 mm) | Real lock, M3 (≈ 3 mm) |
|---|---|---|---|
| 60 rpm | 12 s | 8.6 s | 6 s |
| 300 rpm | 2.4 s | 1.7 s | 1.2 s |
| 1000 rpm | 0.72 s | 0.51 s | 0.36 s |

The common slow variants (30–100 rpm) are far too slow. Buy a **fast one, ≈
1000 rpm at the voltage you will run it on** (3 V like the lock's CR2, or 6 V),
and if you like a 300 rpm one to compare current and energy. Under load the
speed drops; the rig measures by how much.

Typical sources (examples, not endorsements): "N20 Getriebemotor M3 × 55
Gewindestange" at German electronics shops (e.g. Funduino, with a choice of
speed), eBay / AliExpress ("GA12-N20 M3*55", pick the rpm), or Bambu Lab's
"N20 M3 threaded shaft" (M3 × 45, 1000 rpm, 3–7 V). Check that the variant's
**voltage and rpm** are what you chose; the nut is usually included.

> [!NOTE]
> The plan's target for the real lock — engaged in **< 300 ms** — needs more
> than 1200 rpm under load with an M3 thread. The real lock will need a fast
> motor, a coarser lead (multi-start screw) or a shorter travel. The rig
> measures what is realistic.

### Driver, current and position

| Part | Recommendation |
|---|---|
| H-bridge | **DRV8833 module** (2 channels, MOSFET, 2.7–10.8 V) — or a Pololu **DRV8838/DRV8837** board (the real lock's chip family, also runs at 2.0 V for the cold-battery test). An HG7881 (L9110S) works for a first try, but drops 0.5–1 V and needs ≥ 2.5 V. |
| Current | INA219 module on the I²C bus — energy per engage |
| Position | Hall sensor (A3144 / KY-003 / DRV5032) in the motor mount's slot + Ø 6 × 3 mm magnet in the yoke |

Wiring to the bench lock (XIAO ESP32-C3): IN1 → D2 (GPIO4), IN2 → D7 (GPIO20)
— not D6, it outputs boot messages and would twitch the motor. If the motor
moves at power-up, add 10 kΩ pull-downs on both inputs.

## Print

```bash
cd hardware/mechanics/clutch-rig
./export.sh            # writes stl/*.stl (needs openscad)
```

| Part | Count | Orientation |
|---|---|---|
| `block` | 2 | standing on its foot |
| `motor_mount` | 1 | as exported |
| `plate` | 1 bed | cam hub, dog ring, rod head, crank, collars, handle, rod bushes, sleeve, yoke |
| `shims` | 1 set | spring preload, 0.5–2 mm |

PLA or PETG, 0.2 mm layers, 4 walls, 30 % infill; no supports. Print **several
dog rings and cam hubs** with different teeth:

```bash
openscad -o slider-8t-30.stl  -D 'part="slider"'  -D 'teeth=8' -D 'chamfer=30' clutch_rig.scad
openscad -o cam_hub-8t-30.stl -D 'part="cam_hub"' -D 'teeth=8' -D 'chamfer=30' clutch_rig.scad
```

## Assemble

1. Screw both blocks onto the board, front faces **40 mm apart** (a 26 mm gap
   between them), bores in line; the motor mount beside them (positions: the
   `BOARD:` line in the OpenSCAD console).
2. Glue the **spline sleeve** onto the tube so that it starts 0.5 mm after the
   cam hub — it must not touch the hub, which turns freely on the tube — plus
   an M3 grub screw.
3. Push the tube through block A, the collar, block B and the cam hub; the cam
   hub rests against block B. Press a **rod bush** into each tube end.
4. Push the rod through the tube. On its inner end: the **return spring**, the
   **dog ring** (teeth towards the cam hub, cup outwards — the spring ends up
   inside the cup, against the tube end), the **engage spring**, then clamp
   the **rod head**. On the outer end: the **rod collar**.
5. Clamp the **crank** on the outer tube end (against block A) and the collar
   against block A's inner face — the tube must turn freely but not slide.
6. Motor into its cradle (two zip ties), **yoke** onto the lead screw, fork
   into the collar's groove. With the motor off, turn the lead screw by hand
   until the yoke sits on mark **R**.

## Measure — the questions for D1

| # | Test | How | Pass |
|---|---|---|---|
| 1 | **Freewheel** | yoke R; hook a luggage scale into the crank hole (40 mm from the axis): force to turn; cam lever held | turns with < 0.5 N; the cam does not move |
| 2 | **Engage time + energy** | yoke R → E with a lab supply at 3.0 V and at 2.0 V (cold CR2); stopwatch / phone slow-motion; current with a multimeter | < 300 ms; note mA × ms |
| 3 | **Holds without power** | engaged, motor off; turn the crank with 2 N at the hole | cam follows; nothing slips |
| 4 | **Tip to tip** | turn the cam lever until the teeth meet tip to tip, then engage | the teeth snap in within ≤ ½ tooth of crank rotation |
| 5 | **Release under torque** | engaged, hold 1 N on the crank, yoke E → R | the dog ring comes out (or note the torque where it sticks) |
| 6 | **No ratcheting** | engaged, cam lever fixed, force on the crank up to the printed part's limit | teeth do not ride over each other |
| 7 | **Pulled-off knob** *(D1 b's reason to exist)* | remove crank and rod collar; grip the rod / tube stub with pliers and try to turn the cam | nothing reaches the cam unless the rod is pulled — and a broken rod stub can't be pulled |
| 8 | **Teeth variants** | repeat 2, 4, 5 with 6 / 8 teeth and 20° / 30° chamfer | pick the best for the 1× design |

Write the results into an issue or a file `results-<date>.md` next to this
README. They decide D1, the motor and the springs for the real lock (H5).

## Knob retention — the second module

The knob must **snap onto the cylinder by itself** and come off **only when
the motor releases it** (disassembly right; design plan §3.4, decision S2). The
latch sits in a ring groove, so the knob still turns. The rig builds **three**
latch principles ([`retention.scad`](retention.scad)); the U&Z CX212x manual
(knob mounted by "pushing in while turning", removed by "turning while
pulling, in one position only") points to the bayonet:

![Balls (top left), pins (top right), bayonet (bottom left), the bayonet stub with its entry slots (bottom right)](retention-variants.png)

| | Balls (quick coupling) | Pins (latch bolt) | Bayonet |
|---|---|---|---|
| Latch | 3 steel balls Ø 6, held in the groove by a spring-loaded **locking sleeve** | 2 square pins 6 × 6, chamfered below, **flat holding face** above, spring-loaded | 2 **fixed lugs** (M4 grub screws) in the groove + 2 spring-loaded latch pins, 90° offset; the stub has 2 axial **entry slots** |
| Mounting | a spring-loaded **keeper** holds the balls out until the stub pushes it away; the balls drop in, the sleeve snaps over them | the stub's chamfer pushes the pins back; they snap in | lugs into the slots, push (the latch pins snap in), turn |
| Holding | balls 1.4 mm outside the groove edge: pull pushes them out at ≈ 27°, the sleeve takes that | flat face on the 90° flank | the steel lugs carry the load; at the slot angle the latch pins hold |
| Release | pull the sleeve up 8.6 mm (later: motor, position K) | pull both pins out 2.4 mm | retract the latch pins, turn to the slot angle, pull — **one position only** |
| Turning | balls **roll** | pins **slide** | lugs and pins slide |

The stub (body side) has a 30° lead-in chamfer at the tip and a ring groove
with a **90° holding flank** on the pull side and a 45° flank on the other;
the bayonet stub is the same with two entry slots.

### Extra parts

| Part | Count | Spec |
|---|---|---|
| Steel balls | 3 | Ø 6 mm (bicycle bearing balls) |
| M3 × 35 screw + nut | 1 | the keeper's stop (head on top of the carrier) |
| Keeper spring | 1 | inner Ø ≥ 3.5, outer Ø ≤ 11, free length ≈ 30 mm |
| Sleeve springs | 3 | outer Ø ≤ 6, free length ≈ 26 mm |
| Pin springs | 2 | inner Ø ≥ 6, outer Ø ≤ 10, free length ≈ 12 mm |
| M3 self-tapping screws | 4 per pin variant | the pin caps |
| M4 grub screws ≈ 12–13 mm + M4 nuts | 2 + 2 | bayonet lugs (protrusion adjustable) |

The OpenSCAD console prints every spring's length at rest and compressed.

### Print

```bash
for p in stub carrier_balls sleeve keeper carrier_pins pin pin_cap stub_bayonet carrier_bayonet; do
  openscad -o "stl/$p.stl" -D "part=\"$p\"" retention.scad      # pin and pin_cap: 2 per pin/bayonet carrier
done
```

### Measure

| # | Test | How |
|---|---|---|
| R1 | **Snap-on force** | push the carrier onto the stub on a kitchen scale |
| R2 | **Pull-off force, locked** | string loop through the two top holes, luggage scale; pull until something gives (stop at a sensible limit) |
| R3 | **Turning friction** | locked; luggage scale in the lever hole (40 mm): force to turn |
| R4 | **Release force, no load** | luggage scale on the sleeve lugs / pin eyes |
| R5 | **Release under load** | hang a weight on the carrier (e.g. 2 kg), then release — does it still come off? what force? |
| R6 | **Wear** | 500 turns by hand, repeat R2 and R3 |

Balls, pins or bayonet — and the force the motor needs for position K —
follow from these numbers. For the bayonet also note how easily the lugs find
the slots when mounting, and whether the knob can leave at the slot angle with
the latch pins released but no pull.

## Files

| File | |
|---|---|
| [`clutch_rig.scad`](clutch_rig.scad) | the parametric model, all parts, assembly and section views (`part="section_open"`, `"section_engaged"`) |
| [`retention.scad`](retention.scad) | the knob-retention module: stub (plain / with bayonet slots), ball, pin and bayonet variants |
| [`export.sh`](export.sh) | exports every printable part of both modules to `stl/` |
| `rig-assembly.png`, `rig-teeth.png`, `retention-variants.png` | renders |
