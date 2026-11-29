// OpenCylinder — clutch test rig H3 (hardware/design-plan.md §3.2, §3.3, §3.6, §3.7).
// Variant D1 (b): the clutch sits in the cylinder body, next to the cam, and is
// engaged by PULLING a control rod that runs through the hollow knob shaft.
//
// 2x scale, flat on the bench, every part screwed onto a board (≥ 320 × 120 mm).
// Bought parts: aluminium tube 16 × 1 mm (knob shaft), M4 threaded rod (control rod),
// N20 gear motor with M3 or M4 lead screw, two small compression springs, M3 screws/nuts.
//
//   openscad clutch_rig.scad                                      (preview: assembly)
//   openscad -o block.stl  -D 'part="block"'  clutch_rig.scad     (print 2)
//   openscad -o slider.stl -D 'part="slider"' -D 'teeth=8' -D 'chamfer=30' clutch_rig.scad
//   parts: block, collar, cam_hub, slider, sleeve, rod_head, crank, handle, rod_bush,
//          rod_collar, yoke, motor_mount, shims, plate  (plate = all small parts on one bed)
//
// x = shaft axis, 0 = outer face of the front block ("body front"); the knob side
// is x < 0, the inside (cam, clutch) is x > 0. z = 0 is the board.
// All print orientations are chosen so no supports are needed.

part = "assembly";

$fn = 96;
eps = 0.01;

// --- what you bought (measure yours, then set) ------------------------------------------------
tube_od   = 16;      // aluminium tube 16 x 1 mm  = knob shaft (2x Ø 8)
tube_id   = 14;
rod_d     = 4;       // control rod: M4 threaded rod or Ø 4 mm steel rod (2x Ø 2.5 ≈ 5; 4 is fine)
n20_w     = 12;      // N20 gear motor cross-section 12 x 10 mm
n20_h     = 10;
n20_l     = 34;      // motor + gearbox length (varies with the gear ratio — measure)
screw_m   = 4;       // lead screw thread: 3 (M3, 0.5 mm per turn) or 4 (M4, 0.7 mm per turn)
screw_l   = 55;      // lead screw length from the gearbox face (55 is the common size; 45 works too)
// Both springs sit ON THE CONTROL ROD: small standard springs (inner Ø ≥ rod + 0.5, outer Ø ≤ 15).
// return spring: tube end -> cup floor of the dog ring (pushes the dog ring OPEN)
// engage spring: cup floor -> rod head (the pulled rod pushes the dog ring IN)
ret_l0    = 20;      // free length, mm
ret_sl    = 10;      // solid length (all coils touching) = wire Ø × (coils + 1)
k_ret     = 0.7;     // rate, N/mm (the softer one)
eng_l0    = 20;
eng_sl    = 10;
k_eng     = 1.2;     // the firmer one
spring_od = 15;      // largest outer Ø that fits (inside the cup)
pre_ret   = 3;       // return spring compression with the clutch OPEN, mm (adjust with shims)
pre_eng   = 1;       // engage spring compression at rest (yoke R), mm

// ISO metric coarse thread: pitch, nut across flats (+ print clearance), nut thickness
screw_pitch = screw_m == 4 ? 0.7 : 0.5;
nut_af      = (screw_m == 4 ? 7.0 : 5.5) + 0.5;
nut_t       = (screw_m == 4 ? 3.2 : 2.4) + 0.4;
assert(screw_m == 3 || screw_m == 4, "screw_m: 3 or 4");

// --- clutch geometry (the things this rig is for — print variants) -----------------------------
teeth      = 6;      // number of dogs (6–8)
chamfer    = 25;     // tip lead-in angle in degrees (20–30), relative to the axis
chamfer_f  = 0.4;    // fraction of the tooth height that is chamfered
tooth_h    = 2.0;    // engagement depth (2x ≥ 1 mm)
tooth_fill = 0.46;   // fraction of the pitch one tooth occupies (rest = backlash)
rod_travel = 6;      // yoke E (pulled) = -rod_travel. The plan's 1.5–2 mm (3–4 at 2x) leaves no spring
                     // pair that both holds the clutch open and engages it — see the force echo below
clearance  = 0.6;    // gap between tooth tips when disengaged

// --- layout -------------------------------------------------------------------------------------
H        = 70;       // shaft axis above the board (cam lever and crank swing clear)
blk_t    = 14;       // bearing block thickness (x)
blk_w    = 56;
xA       = 0;        // front block ("body front")
xB       = 40;       // rear block; the cam hub rides against its inner face
gap_bear = 0.5;

hub_d    = 44;
hub_l    = 14;
lever_r  = 50;       // cam lever: load hole at 45 mm
ring_ro  = hub_d / 2;

spline_core = 20;
spline_od   = 24;
spline_n    = 6;
spline_w    = 4;
fit         = 0.35;  // sliding clearance per side
ring_ri     = spline_od / 2 + 1.5;               // tooth ring (no spring pockets any more)

slider_l  = 16;
cup_id    = spring_od + 2;                       // the cup behind the dog ring holds the return spring
cup_od    = cup_id + 7;
cup_floor = 3;
rh_d      = 22;
rh_l      = 10;

ls_y      = 36;      // lead screw axis: beside the shaft, same height
crank_x   = -16;     // crank hub (x range crank_x .. crank_x + 12)
coll_x    = min(-52, crank_x + 3 + rod_travel - screw_l);   // rod collar groove at rest (yoke R): the screw ends before the crank
crank_r   = 60;
hold_r    = 40;      // crank: scale hook hole radius (torque = force × 40 mm)

// --- derived positions --------------------------------------------------------------------------
hub_x0    = xB + blk_t + gap_bear;               // cam hub outer face (lever side)
cam_face  = hub_x0 + hub_l;                      // base plane of the cam teeth
sl_open   = cam_face + 2 * tooth_h + clearance;  // slider tooth base plane, disengaged
sl_engd   = cam_face + tooth_h;                  // ... engaged
slider_travel = sl_open - sl_engd;
sleeve_x0 = cam_face + 0.5;
sleeve_x1 = sl_open + slider_l - 1;
tube_x0   = crank_x - 2;
tube_x1   = sleeve_x1;                           // tube ends inside the dog ring
ret_seat  = tube_x1 + 1.5;                       // the rod bush's flange at the tube end
ret_len   = ret_l0 - pre_ret;                    // return spring, clutch open
cup_depth = ret_seat + ret_len - (sl_open + slider_l);
cup_len   = cup_depth + cup_floor;
eng_rest  = eng_l0 - pre_eng;                    // engage spring at rest
rh_x      = sl_open + slider_l + cup_len + eng_rest;   // rod head face at rest
rod_x0    = coll_x - 8;
rod_x1    = rh_x + rh_l + rod_travel + 2;

echo(str("CUT: tube ", tube_x1 - tube_x0, " mm, rod ", rod_x1 - rod_x0, " mm"));
echo(str("slider travel ", slider_travel, " mm, rod travel ", rod_travel, " mm -> engage spring compresses ",
         rod_travel - slider_travel, " mm more when engaged (all of rod_travel if tip-to-tip)"));
echo(str("return spring length: open ", ret_len, " / engaged ", ret_len - slider_travel,
         " mm (free ", ret_l0, "); engage spring at rest ", eng_rest, " / tip-to-tip ", eng_rest - rod_travel,
         " mm (free ", eng_l0, ")"));
f_open_ret = k_ret * pre_ret;
f_open_eng = k_eng * pre_eng;
f_eng_ret  = k_ret * (pre_ret + slider_travel);
f_eng_eng  = k_eng * (pre_eng + rod_travel - slider_travel);
f_tip_eng  = k_eng * (pre_eng + rod_travel);
echo(str("FORCES at rest: return ", f_open_ret, " N vs engage ", f_open_eng, " N -> holds open with ",
         f_open_ret - f_open_eng, " N; engaged: engage ", f_eng_eng, " N vs return ", f_eng_ret,
         " N -> holds the teeth in with ", f_eng_eng - f_eng_ret, " N; tip-to-tip: ", f_tip_eng - f_open_ret, " N on the tips"));
echo(str("MOTOR: M", screw_m, " lead screw, ", screw_pitch, " mm per turn -> R to E = ", rod_travel / screw_pitch,
         " turns = ", round(rod_travel / screw_pitch / 1000 * 60 * 1000), " ms at 1000 rpm (no load)"));
echo(str("BOARD: block A at x=", xA, ", block B at x=", xB, ", motor mount from x=", coll_x - 80));

assert(rod_travel > slider_travel + 0.5, "rod travel must exceed the slider travel, or the clutch never engages");
assert(ret_len - slider_travel > ret_sl + 1, "return spring would go solid when engaged");
assert(eng_rest - rod_travel > eng_sl + 1, "engage spring would go solid when tip-to-tip");
assert(cup_depth > 4, "cup too shallow: the return spring is too short for this layout");
assert(f_open_ret > f_open_eng, "at rest the engage spring wins: the clutch would not stay open");
assert(f_eng_eng > f_eng_ret, "when engaged the return spring wins: the clutch would not stay in");
assert(ring_ro - ring_ri >= 4, "tooth ring too narrow");
assert(crank_x + 12 < xA - 1, "crank hits the front block");
assert(H > crank_r + 4 && H > lever_r + 4, "crank or cam lever hits the board");
assert(crank_r - 7 - 5.3 / 2 > hold_r + 4.2 / 2 + 1.5, "crank: scale hole and handle hole overlap");
motor_face = coll_x - rod_travel - 14;              // gearbox face (yoke at E stays clear of it)
screw_end  = motor_face + screw_l + 2;
assert(coll_x + 2 * rod_travel + 8 < screw_end - 1, "lead screw too short for position K");
assert(screw_end + 7 < crank_x - 1, "lead-screw end block reaches the crank's swing");

// ------------------------------------------------------------------------------------------------
// teeth: radial dogs with straight (axial) flanks and a chamfered tip
module dog_teeth() {
    pitch = 360 / teeth;
    c = tooth_h * chamfer_f;
    function hw(r) = pitch * tooth_fill / 2;                                 // half width, degrees
    function tw(r) = hw(r) - (c * tan(chamfer) / r) * 180 / PI;
    assert(tw(ring_ri) > 1, "chamfer too large for this tooth width");
    for (i = [0 : teeth - 1]) rotate([0, 0, i * pitch])
        hull() for (r = [ring_ri, ring_ro], p = [[-hw(r), -eps], [hw(r), -eps], [-hw(r), tooth_h - c],
                                                 [hw(r), tooth_h - c], [-tw(r), tooth_h], [tw(r), tooth_h]])
            translate([r * cos(p[0]), r * sin(p[0]), p[1]]) cube(0.02, center = true);
}

module spline2d(extra = 0) {
    circle(d = spline_core + 2 * extra);
    for (i = [0 : spline_n - 1]) rotate(i * 360 / spline_n)
        translate([0, -(spline_w / 2 + extra)]) square([spline_od / 2 + extra, spline_w + 2 * extra]);
}

module grub_m3(len, at_r) {   // radial M3 grub screw with a nut trap
    rotate([0, 90, 0]) cylinder(d = 3.3, h = len, $fn = 24);
    translate([at_r, 0, 0]) rotate([0, 90, 0]) rotate(30) cylinder(d = 6.4, h = 2.8, $fn = 6);
    translate([at_r, -3.2, 0]) cube([2.8, 6.4, 40]);    // slot to drop the nut in from above
}

// ------------------------------------------------------------------------------------------------
// parts, each modelled in its PRINT orientation (z up = print direction)

module teardrop(d, h) {                  // horizontal hole that prints without support (pointed top)
    cylinder(d = d, h = h);
    rotate(45) cube([d / 2, d / 2, h]);
}

module block() {                         // bearing block = one half of the "cylinder body"
    foot = 12;
    difference() {
        union() {
            translate([-blk_w / 2, 0, 0]) cube([blk_w, blk_t, 6]);                  // foot plate
            translate([-foot, 0, 0]) cube([2 * foot, blk_t, H + 16]);              // column
            hull() {
                translate([-blk_w / 2, 0, 0]) cube([blk_w, blk_t, 1]);
                translate([-foot, 0, 0]) cube([2 * foot, blk_t, 30]);
            }
        }
        translate([0, -eps, H]) rotate([-90, 0, 0]) teardrop(tube_od + 2 * fit, blk_t + 1);
        for (s = [-1, 1]) translate([s * (blk_w / 2 - 6), blk_t / 2, -1]) cylinder(d = 4.5, h = 10);
        // dials on both faces: ticks every 10°, long ones every 30°
        for (f = [0, 1]) for (a = [0 : 10 : 350]) translate([0, f * blk_t, H]) rotate([0, a, 0])
            translate([-0.4, -0.6, tube_od / 2 + 3]) cube([0.8, 1.2, a % 30 == 0 ? 6 : 3]);
    }
}

module collar() {                         // shaft collar (keeps the tube from sliding inwards)
    difference() {
        cylinder(d = 30, h = 8);
        translate([0, 0, -1]) cylinder(d = tube_od + 0.3, h = 10);
        translate([0, 0, 4]) grub_m3(16, 10);
    }
}

module cam_hub() {                        // printed teeth up: z = 0 is the lever face
    difference() {
        union() {
            cylinder(d = hub_d, h = hub_l);
            hull() {                                                       // cam lever
                cylinder(d = 20, h = 8);
                translate([lever_r - 6, 0, 0]) cylinder(d = 12, h = 8);
            }
            translate([0, 0, hub_l]) dog_teeth();
        }
        translate([0, 0, -1]) cylinder(d = tube_od + 2 * fit + 0.2, h = hub_l + 5);
        translate([45, 0, -1]) cylinder(d = 4.2, h = 10, $fn = 24);             // load / scale hole
        translate([lever_r - 3, -0.6, 7.4]) cube([6, 1.2, 1]);                  // pointer mark
    }
}

module slider() {                         // the dog ring, teeth up (towards the cam hub); cup below z = 0
    difference() {
        union() {
            cylinder(d = hub_d, h = slider_l);
            translate([0, 0, slider_l]) dog_teeth();
            translate([0, 0, -cup_len]) cylinder(d = cup_od, h = cup_len + eps);
        }
        translate([0, 0, -eps]) linear_extrude(slider_l + tooth_h + 2) spline2d(fit);
        translate([0, 0, -cup_depth]) cylinder(d = cup_id, h = cup_depth + 1);              // return spring + tube end
        translate([0, 0, -cup_len - 1]) cylinder(d = rod_d + 0.8, h = cup_floor + 2, $fn = 32);   // rod
    }
}

module slider_print() { translate([0, 0, cup_len]) slider(); }

module sleeve() {                         // spline sleeve, glued + pinned onto the tube
    l = sleeve_x1 - sleeve_x0;
    difference() {
        linear_extrude(l) spline2d(0);
        translate([0, 0, -1]) cylinder(d = tube_od + 0.2, h = l + 2);
        translate([0, 0, l - 5]) rotate(30) rotate([0, 90, 0]) cylinder(d = 3.3, h = 20, $fn = 24);
    }
}

module rod_head() {                       // clamps the rod; the engage spring presses against it
    difference() {
        cylinder(d = rh_d, h = rh_l);
        translate([0, 0, -1]) cylinder(d = rod_d + 0.3, h = rh_l + 2, $fn = 32);
        translate([0, 0, rh_l / 2]) grub_m3(30, 6);
    }
}

module crank() {                          // the "knob": hub clamps the tube, arm = pointer + lever
    difference() {
        union() {
            cylinder(d = 30, h = 12);
            hull() {
                cylinder(d = 20, h = 8);
                translate([crank_r - 7, 0, 0]) cylinder(d = 14, h = 8);
            }
        }
        translate([0, 0, -1]) cylinder(d = tube_od + 0.3, h = 14);
        translate([0, 0, 8]) rotate(90) grub_m3(20, 10);
        translate([hold_r, 0, -1]) cylinder(d = 4.2, h = 10, $fn = 24);        // scale hook: torque = F × 40 mm
        translate([crank_r - 7, 0, -1]) cylinder(d = 5.3, h = 10, $fn = 24);   // handle screw
        translate([crank_r - 3, -0.6, 7.4]) cube([6, 1.2, 1]);                 // pointer mark
    }
}

module handle() {
    difference() {
        cylinder(d = 12, h = 24);
        translate([0, 0, -1]) cylinder(d = 5.5, h = 26, $fn = 24);
    }
}

module rod_bush() {                       // centres the rod in the tube (one at each end)
    difference() {
        union() {
            cylinder(d = tube_id + 0.15, h = 10);
            cylinder(d = tube_od, h = 1.5);
        }
        translate([0, 0, -1]) cylinder(d = rod_d + 0.4, h = 12, $fn = 32);
    }
}

module rod_collar() {                     // on the rod's outer end; the yoke's fork sits in the groove
    difference() {
        cylinder(d = 18, h = 14);
        translate([0, 0, -1]) cylinder(d = rod_d + 0.3, h = 16, $fn = 32);
        translate([0, 0, 5.2]) difference() {                                  // groove 3.6 wide, root Ø 10
            cylinder(d = 20, h = 3.6);
            translate([0, 0, -1]) cylinder(d = 10, h = 6);
        }
        translate([0, 0, 11]) grub_m3(16, 5.5);
    }
}

// yoke: carriage on the lead screw (M3 / M4 nut), fork plate reaching over to the rod collar.
// Modelled lying on its side (fork plate on the bed); in the rig the plate is vertical.
module yoke() {
    c = 16;                               // carriage cube
    difference() {
        union() {
            translate([ls_y - c / 2, -c / 2, 0]) cube([c, c, 14]);                     // carriage
            translate([-12, -8, 0]) cube([ls_y + 4, 22, 3]);                          // fork plate
        }
        translate([ls_y, 0, -1]) cylinder(d = screw_m + 0.4, h = 20, $fn = 24);          // lead screw
        translate([ls_y, 0, 7]) rotate(30) cylinder(d = nut_af / cos(30), h = nut_t, $fn = 6);   // nut
        translate([ls_y - nut_af / 2, -c, 7]) cube([nut_af, c, nut_t]);               // nut slot
        translate([0, 0, -1]) hull() {                                                 // fork slot
            cylinder(d = 10.6, h = 5, $fn = 48);
            translate([0, -20, 0]) cylinder(d = 10.6, h = 5, $fn = 48);
        }
        translate([ls_y, c / 2 - 3, 7]) rotate([-90, 0, 0]) cylinder(d = 6.2, h = 4);  // magnet Ø 6 × 3 (Hall)
    }
}

// motor mount: N20 cradle, channel that keeps the yoke from turning, lead-screw end bearing,
// Hall-sensor slot and position marks E R C K. In rig coordinates (x = shaft axis direction).
module motor_mount() {
    x_end      = screw_end;
    x_start    = motor_face - n20_l - 6;
    wall_y     = 8.3 + 0.2;
    difference() {
        union() {
            translate([x_start, ls_y - 22, 0]) cube([x_end - x_start + 6, 44, 6]);             // base
            translate([x_start, ls_y - n20_w / 2 - 3, 0]) cube([n20_l + 6, n20_w + 6, H - n20_h / 2 + 2]);  // cradle
            translate([motor_face + 2, ls_y - wall_y - 4, 0]) cube([x_end - motor_face - 2, 4, H + 6]);       // channel walls
            translate([motor_face + 2, ls_y + wall_y, 0]) cube([x_end - motor_face - 2, 4, H + 6]);
            translate([x_end, ls_y - 10, 0]) cube([6, 20, H + 8]);                                          // end bearing
        }
        translate([x_start + 6 - eps, ls_y - n20_w / 2 - 0.2, H - n20_h / 2 - 0.2])
            cube([n20_l + 1, n20_w + 0.4, n20_h + 20]);                                                     // motor seat
        for (dx = [8, n20_l - 8]) translate([x_start + 6 + dx, ls_y - 20, H - n20_h / 2 - 4]) cube([3.5, 40, 2]);  // zip ties
        translate([x_end - 1, ls_y, H]) rotate([0, 90, 0]) cylinder(d = screw_m + 0.4, h = 10, $fn = 24);  // screw end
        translate([motor_face + 2 - eps, ls_y - wall_y, 6]) cube([x_end - motor_face - 2 + eps * 2, 2 * wall_y, H + 10]);  // channel
        for (s = [-1, 1]) translate([x_start + 6 + n20_l / 2 + s * 30, ls_y + s * 14, -1]) cylinder(d = 4.5, h = 10);
        translate([x_end - 12, ls_y - 14, -1]) cylinder(d = 4.5, h = 10);
        // Hall sensor slot (outer wall, at the height of the magnet), adjustable along x
        translate([coll_x - 12, ls_y + wall_y - 1, H + 1]) cube([2 * rod_travel + 24, 6, 5]);
        // position marks on the outer wall top: E R C K
        for (p = [[-rod_travel, "E"], [0, "R"], [rod_travel, "C"], [2 * rod_travel, "K"]])
            translate([coll_x + p[0], ls_y + wall_y + 4 - 0.8, H + 6 - 3]) {
                translate([-0.4, 0, 0]) cube([0.8, 1, 4]);
                translate([1.2, 0.2, 0]) rotate([90, 0, 180]) rotate([0, 0, 180])
                    linear_extrude(1) text(p[1], size = 3, halign = "left");
            }
    }
}

// ------------------------------------------------------------------------------------------------
// assembly (rig coordinates)

module along_x(x) { translate([x, 0, H]) rotate([0, 90, 0]) children(); }

module assembly(pos = 0, engaged = false) {
    sl = engaged ? sl_engd : sl_open;
    color("lightsteelblue") translate([xA, 0, 0]) rotate([0, 0, 90]) translate([0, -blk_t, 0]) mirror([0, 1, 0]) translate([0, -blk_t, 0]) block();
    color("lightsteelblue") translate([xB + blk_t, 0, 0]) rotate([0, 0, 90]) block();
    color("silver", 0.6) along_x(tube_x0) difference() { cylinder(d = tube_od, h = tube_x1 - tube_x0); translate([0, 0, -1]) cylinder(d = tube_id, h = 500); }
    color("dimgray") along_x(rod_x0 + pos) cylinder(d = rod_d, h = rod_x1 - rod_x0, $fn = 32);
    color("orange") along_x(xA + blk_t + 0.5) collar();
    color("tomato") along_x(hub_x0) cam_hub();
    color("gold") along_x(sleeve_x0) sleeve();
    color("royalblue") translate([sl + slider_l, 0, H]) rotate([0, -90, 0]) slider();
    color("seagreen") along_x(rh_x + pos) rod_head();
    color("orange") translate([crank_x + 12, 0, H]) rotate([0, -90, 0]) crank();
    color("gray") along_x(coll_x - 5.2 - 1.8 + pos) rod_collar();
    color("mediumpurple") translate([coll_x + pos + 1.5, 0, H]) rotate([0, -90, 0]) rotate([0, 0, 90]) yoke();
    color("khaki") motor_mount();
    color("darkslategray") translate([motor_face - n20_l, ls_y - n20_w / 2, H - n20_h / 2]) cube([n20_l, n20_w, n20_h]);
    color("black") translate([motor_face, ls_y, H]) rotate([0, 90, 0]) cylinder(d = 3, h = screw_l, $fn = 16);
    // springs on the rod (drawn as tubes)
    color("lightgray", 0.6) along_x(ret_seat) difference() {
        cylinder(d = spring_od - 2, h = (sl + slider_l + cup_depth) - ret_seat);
        translate([0, 0, -1]) cylinder(d = rod_d + 1, h = 100); }
    color("lightgray", 0.6) along_x(sl + slider_l + cup_len) difference() {
        cylinder(d = spring_od - 2, h = rh_x + pos - (sl + slider_l + cup_len));
        translate([0, 0, -1]) cylinder(d = rod_d + 1, h = 100); }
}

module shims() {                          // preload adjustment: 0.5, 1, 1.5, 2 mm washers on the rod
    for (i = [0 : 3]) translate([i * 20, 0, 0]) difference() {
        cylinder(d = spring_od, h = 0.5 * (i + 1));
        translate([0, 0, -1]) cylinder(d = rod_d + 0.8, h = 5, $fn = 32);
    }
}

module plate() {                          // all small parts on one 220 x 220 bed, in three rows
    translate([30, 30, 0]) slider_print();
    translate([90, 30, 0]) rod_head();
    translate([135, 30, 0]) collar();
    translate([170, 30, 0]) rod_collar();
    translate([197, 30, 0]) handle();
    translate([175, 60, 0]) rod_bush();
    translate([197, 60, 0]) rod_bush();
    translate([30, 95, 0]) cam_hub();
    translate([150, 95, 0]) yoke();
    translate([30, 155, 0]) crank();
    translate([130, 155, 0]) sleeve();
}

module section(pos, engaged) {           // cut along the axis to see the clutch
    difference() { assembly(pos, engaged); translate([-300, 0, -1]) cube([600, 200, 300]); }   // keep y < 0
}

if (part == "assembly") assembly(0, false);
else if (part == "section_open") section(0, false);
else if (part == "section_engaged") section(-rod_travel, true);
else if (part == "engaged") assembly(-rod_travel, true);
else if (part == "block") block();
else if (part == "collar") collar();
else if (part == "cam_hub") cam_hub();
else if (part == "slider") slider_print();
else if (part == "sleeve") sleeve();
else if (part == "rod_head") rod_head();
else if (part == "crank") crank();
else if (part == "handle") handle();
else if (part == "rod_bush") rod_bush();
else if (part == "rod_collar") rod_collar();
else if (part == "yoke") yoke();
else if (part == "motor_mount") motor_mount();
else if (part == "plate") plate();
else if (part == "shims") shims();
