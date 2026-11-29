// OpenCylinder — knob retention test module (design-plan §3.4, decision S2), 2x scale.
// The knob snaps onto the cylinder body's front stub by itself and comes off only when the
// motor releases the latch (disassembly right). The latch sits in a ring groove, so the knob
// still turns freely. Three variants:
//
//   balls — 3 steel balls Ø 6, a spring-loaded locking sleeve, and a spring-loaded keeper disc
//           that holds the balls out while no stub is inserted (like a hydraulic quick coupling)
//   pins  — 2 square spring-loaded latch pins 6 x 6 with a chamfered tip and a flat holding face
//           (the latch-bolt principle of a door latch)
//   bayonet — 2 fixed lugs (M4 grub screws) carry the load in the ring groove; the stub has two
//           axial entry slots; 2 latch pins (as above, 90° offset) stop the knob from leaving at
//           the slot angle. Mount: lugs into the slots, push, turn. Remove: retract the latch
//           pins (motor), turn to the slot angle, pull — "only in one position", as in the U&Z
//           CX212x manual.
//
// balls and pins use the plain stub; bayonet uses stub_bayonet (the same stub with two slots).
//
//   openscad -o stub.stl            -D 'part="stub"'            retention.scad
//   openscad -o carrier_balls.stl   -D 'part="carrier_balls"'   retention.scad
//   openscad -o sleeve.stl          -D 'part="sleeve"'          retention.scad
//   openscad -o keeper.stl          -D 'part="keeper"'          retention.scad
//   openscad -o carrier_pins.stl    -D 'part="carrier_pins"'    retention.scad
//   openscad -o pin.stl             -D 'part="pin"'             retention.scad   (print 2)
//   openscad -o pin_cap.stl         -D 'part="pin_cap"'         retention.scad   (print 2)
//   openscad -o stub_bayonet.stl    -D 'part="stub_bayonet"'    retention.scad
//   openscad -o carrier_bayonet.stl -D 'part="carrier_bayonet"' retention.scad   (+ 2 pins, 2 pin caps)
//   previews: part = "balls" | "pins" | "bayonet" | "section_balls" | "section_pins" | "balls_ready"
//
// Coordinates: z is the stub axis, z = 0 the top of the stub's base flange (the "body front");
// the knob carrier is pushed DOWN onto the stub. Pulling the knob off = moving it up.

part = "section_balls";

$fn = 96;
eps = 0.01;

// --- stub (body side) -------------------------------------------------------------------------
stub_d   = 30;       // 2x Ø 15
stub_l   = 32;       // above the flange
tip_ch   = 3;        // radial depth of the lead-in chamfer at the tip (30° to the axis)
groove_d = 2.0;      // groove depth (floor at r = stub_d/2 - groove_d)
groove_w = 5;        // flat floor width
z_flank  = stub_l - 12;   // the 90° holding flank (pull side): stub material above it

// --- carrier (knob side) ----------------------------------------------------------------------
bore     = stub_d + 0.4;
wall     = 4;
c_or     = bore / 2 + wall;  // carrier outer radius (19.2)
floor_t  = 5;

// balls
ball_d   = 6;
lip_d    = 5.6;      // hole narrows at the bore so the ball cannot fall in
keeper_t = 10;       // keeper disc thickness (holds the balls out while no stub is in)
keeper_pocket = 8;   // pocket in the floor for the keeper spring when compressed
sleeve_cl  = 0.2;    // sleeve sliding clearance on the carrier (radial)
relief_r   = 21.6;   // sleeve relief radius (balls can move out)
cone_ang   = 30;     // sleeve cone, degrees to the axis (pushes the balls in when it snaps)
sleeve_or  = relief_r + 6;     // sleeve outer radius
flange_r   = c_or + 9;         // carrier top flange (sleeve springs press against it)
spring_r   = (c_or + sleeve_cl + sleeve_or) / 2;   // the 3 sleeve springs sit in its wall
sleeve_spring_d = 6.5;         // pocket Ø (springs outer Ø ≤ 6)

// pins
pin_w    = 6;        // square pin
pin_ch   = 2.6;      // chamfer of the pin tip on its lower (insertion) side
pin_prot = 2.0;      // how far the pin reaches into the bore
pin_n    = 2;

// bayonet
bay_lug_d  = 4;      // M4 grub screws as lugs (steel; protrusion adjustable)
bay_slot_w = bay_lug_d + 0.8;
bay_boss   = 7;      // boss outside the carrier wall: thread + M4 nut trap

// --- derived --------------------------------------------------------------------------------
R        = stub_d / 2;
r_floor  = R - groove_d;
z_tip    = stub_l;
r_bore   = bore / 2;
// ball: when locked its centre sits as far out as the sleeve allows, and it touches the corner
// of the holding flank (r = R, z = z_flank) under pull
ball_r   = ball_d / 2;
lip_off  = sqrt(ball_r * ball_r - (lip_d / 2) * (lip_d / 2));   // ball centre beyond the bore wall at the lip
bc_in    = r_bore + lip_off;                       // ball centre radius, resting on the lip
bc_lock  = min(c_or + sleeve_cl - ball_r, bc_in + 0.3);   // ... how far out the sleeve lets it go
z_ball   = z_flank - sqrt(ball_r * ball_r - pow(bc_lock - R, 2)) - 0.05;   // hole axis
bc_ready = r_bore + ball_r;                        // centre while the keeper holds it out
// pin: holding face just below the flank
z_pin    = z_flank - 0.3 - pin_w / 2;              // pin centre
pin_in_r = r_bore - pin_prot;                      // inner end radius of the pin

// bayonet lug: its upper side just below the holding flank, its tip short of the groove floor
bay_lug_z    = z_flank - bay_lug_d / 2 - 0.3;
bay_lug_in_r = r_floor + 0.4;

// carrier geometry (carrier coordinates = stub coordinates when seated)
c_floor  = z_tip + keeper_t;                       // inner floor of the ball carrier (keeper between tip and floor)
c_top    = c_floor + floor_t;
keeper_ready_top = z_ball + keeper_t / 2;          // keeper centred on the balls when no stub is in
keeper_travel = c_floor - keeper_ready_top;

// sleeve (ball variant): locking face over the ball when down; relief comes over it when pulled up
lock_z0  = z_ball - 1.5;                           // locking face starts here (z) ...
cone_h   = (relief_r - (c_or + sleeve_cl)) / tan(cone_ang);
relief_l = 4;
sl_bottom = lock_z0 - cone_h - relief_l;           // sleeve lower end at rest
sl_top    = z_ball + 6;
c_bottom = sl_bottom - 2;                          // open end of the carrier = 2 mm stop ring under the sleeve
sleeve_travel = (z_ball + sqrt(ball_r * ball_r - pow(c_or - bc_ready, 2)) + 0.5) - (lock_z0 - cone_h);

echo(str("BALLS: centre r ", bc_lock, " locked (bore ", r_bore, ", edge ", R, ") -> ",
         bc_lock - R, " mm outside the flank edge = ", round(atan((bc_lock - R) / (z_flank - z_ball))),
         "° push-out under pull; engagement ", R - (bc_lock - ball_r), " mm; sleeve release travel ",
         sleeve_travel, " mm; keeper travel ", keeper_travel, " mm"));
echo(str("PINS: engagement ", R - pin_in_r, " mm behind the flank (groove ", groove_d, " mm); retract ≥ ",
         pin_prot + 0.4, " mm to release"));

assert(bc_lock > R + 0.3, "ball centre must sit outside the flank edge, or it can never be released under load");
assert(bc_lock - ball_r < R - 1.0, "ball engagement < 1 mm: it would slip over the edge");
assert(bc_lock - ball_r > r_floor + 0.1, "ball would rest on the groove floor instead of the flank");
assert(bc_ready + ball_r <= relief_r - 0.2, "sleeve relief too shallow: the ball cannot get out");
assert(pin_in_r > r_floor + 0.1, "pin would rest on the groove floor");
assert(R - pin_in_r >= 1.0, "pin engagement < 1 mm");
assert(tip_ch > R - pin_in_r + 0.3 && tip_ch > R - (bc_lock - ball_r) + 0.3, "lead-in chamfer too small to push the latches out");
assert(c_bottom > 1, "carrier would sit on the stub's flange");
assert(bay_lug_in_r > r_floor + 0.2 && R - bay_lug_in_r >= 1, "bayonet lug: must reach ≥ 1 mm behind the flank, not touch the floor");
assert(bay_lug_z - bay_lug_d / 2 > z_flank - groove_w, "bayonet lug does not fit the groove floor width");
echo(str("BAYONET: lugs M4 reach ", R - bay_lug_in_r, " mm behind the flank; grub screw ≈ M4 × ",
         ceil(c_or + bay_boss - bay_lug_in_r), " mm"));
assert(spring_r - sleeve_spring_d / 2 > c_or + sleeve_cl + 0.6 && spring_r + sleeve_spring_d / 2 < sleeve_or - 0.6,
       "sleeve spring pockets break through the sleeve wall");
assert(spring_r + sleeve_spring_d / 2 < flange_r - 0.5, "sleeve springs would miss the carrier's top flange");
sleeve_spring_len = (c_top - 8) - (sl_top - 8);
pin_spring_len = (c_or + 2 + 13 - 1.5) - (c_or + 4);      // collar -> cap inner wall
echo(str("PIN SPRINGS: 2 × inner Ø ≥ 6, outer Ø ≤ 10, length at rest ", pin_spring_len, " mm, released ",
         pin_spring_len - pin_prot - 0.4, " mm"));
echo(str("KEEPER SPRING: inner Ø ≥ 3.5, outer Ø ≤ 11, length ready ", keeper_travel + keeper_pocket,
         " mm, compressed ", keeper_pocket, " mm"));
echo(str("SLEEVE SPRINGS: 3 × outer Ø ≤ ", sleeve_spring_d - 0.5, ", length at rest ", sleeve_spring_len,
         " mm, released ", sleeve_spring_len - sleeve_travel, " mm"));

// ------------------------------------------------------------------------------------------------
// stub: base flange (screwed to the board) + stub with lead-in chamfer and ring groove

module stub(slots = false) {
    difference() {
        union() {
            translate([-32, -32, -5]) cube([64, 64, 5]);
            rotate_extrude() polygon([
                [0, -eps], [R, -eps],
                [R, z_flank - groove_w - groove_d],            // 45° flank (base side)
                [r_floor, z_flank - groove_w],
                [r_floor, z_flank],                            // floor
                [R, z_flank],                                  // 90° holding flank
                [R, z_tip - tip_ch / tan(30)],                 // lead-in chamfer, 30° to the axis
                [R - tip_ch, z_tip], [0, z_tip]]);
        }
        for (x = [-25, 25], y = [-25, 25]) translate([x, y, -6]) cylinder(d = 4.5, h = 8, $fn = 24);
        translate([0, 0, -6]) cylinder(d = 8, h = 6);                          // lighter, saves filament
        if (slots) for (a = [0, 180]) rotate(a)                               // bayonet entry slots, tip -> groove
            translate([r_floor - 0.2, -bay_slot_w / 2, z_flank - eps]) cube([R - r_floor + 1, bay_slot_w, z_tip - z_flank + 1]);
    }
}

// ------------------------------------------------------------------------------------------------
// shared carrier body: tube with floor, a lever for the friction torque (hole at r = 40) and two
// holes in the top flange for a string loop (luggage scale: pull-off force, centred on the axis)

module carrier_body(extra_r = 0) {
    difference() {
        union() {
            translate([0, 0, c_bottom]) cylinder(r = c_or, h = c_top - c_bottom);
            translate([0, 0, c_top - 8]) hull() {                              // lever
                cylinder(r = c_or, h = 8);
                translate([40, 0, 0]) cylinder(d = 12, h = 8);
            }
            translate([0, 0, c_top - 8]) cylinder(r = flange_r, h = 8);        // top flange
        }
        for (a = [90, 270]) rotate(a) translate([c_or + 3, 0, c_top - 9]) cylinder(d = 4.5, h = 10, $fn = 24);   // string loop
        translate([0, 0, c_bottom - 1]) cylinder(d = bore, h = c_floor - c_bottom + 1);
        translate([40, 0, c_top - 9]) cylinder(d = 4.2, h = 10, $fn = 24);    // torque hole: F × 40 mm
    }
}

// --- ball variant ---------------------------------------------------------------------------------

module carrier_balls() {
    difference() {
        union() {
            carrier_body();
            translate([0, 0, c_bottom]) cylinder(r = relief_r + 1, h = 2);    // stop for the sleeve
        }
        for (i = [0 : 2]) rotate(i * 120) translate([0, 0, z_ball]) rotate([0, 90, 0]) {
            translate([0, 0, r_bore + 0.6]) cylinder(d = ball_d + 0.25, h = 10, $fn = 48);   // ball hole
            translate([0, 0, r_bore - 0.5]) cylinder(d1 = lip_d - 0.6, d2 = ball_d + 0.25, h = 1.1 + eps, $fn = 48);
        }
        translate([0, 0, c_floor - keeper_pocket]) cylinder(d = 12, h = keeper_pocket + 1);   // keeper spring
        translate([0, 0, c_floor - 1]) cylinder(d = 3.4, h = floor_t + 2, $fn = 24);          // keeper screw
        for (i = [0 : 2]) rotate(i * 120 + 60) translate([spring_r, 0, c_top - 9]) cylinder(d = 2.5, h = 10, $fn = 16);  // optional guide wires
    }
}

module keeper() {                         // disc + M3 screw through the floor (nut outside = stop)
    difference() {
        cylinder(d = bore - 0.5, h = keeper_t);
        translate([0, 0, -1]) cylinder(d = 3.2, h = keeper_t + 2, $fn = 24);
        translate([0, 0, -1]) rotate(30) cylinder(d = 6.4, h = 3.5, $fn = 6);  // nut for the M3 screw
        translate([0, 0, keeper_t - 1.5]) cylinder(d = 12, h = 2);             // spring seat
    }
}

// locking sleeve: modelled in rig position (rest = locked); slides up to release
module sleeve() {
    ri = c_or + sleeve_cl;
    difference() {
        union() {
            translate([0, 0, sl_bottom]) cylinder(r = sleeve_or, h = sl_top - sl_bottom);
            for (a = [0, 180]) rotate(a) translate([sleeve_or - 2, -5, sl_bottom]) difference() {   // pull lugs
                cube([9, 10, sl_top - sl_bottom]);
                translate([5, 5, sl_top - sl_bottom - 6]) cylinder(d = 4.2, h = 8, $fn = 24);
            }
        }
        translate([0, 0, sl_bottom - 1]) rotate_extrude() polygon([
            [0, 0], [relief_r, 0], [relief_r, relief_l + 1],              // relief
            [ri, relief_l + 1 + cone_h],                                   // cone
            [ri, sl_top - sl_bottom + 2], [0, sl_top - sl_bottom + 2]]);   // locking face
        // three spring pockets (springs push the sleeve DOWN, against the stop ring)
        for (i = [0 : 2]) rotate(i * 120 + 60) translate([spring_r, 0, sl_top - 8]) cylinder(d = sleeve_spring_d, h = 9);
    }
}

// --- pin variant ----------------------------------------------------------------------------------

module carrier_pins(offset = 0) {
    difference() {
        union() {
            carrier_body();
            for (i = [0 : pin_n - 1]) rotate(offset + i * 360 / pin_n)        // bosses for the pins
                translate([r_bore, -9, z_pin - 8]) cube([c_or + 2 - r_bore, 18, 16]);
        }
        translate([0, 0, c_bottom - 1]) cylinder(d = bore, h = c_floor - c_bottom + 1);
        for (i = [0 : pin_n - 1]) rotate(offset + i * 360 / pin_n) {
            translate([r_bore - 1, -(pin_w + 0.4) / 2, z_pin - (pin_w + 0.4) / 2]) cube([20, pin_w + 0.4, pin_w + 0.4]);
            for (s = [-1, 1]) translate([c_or + 2 - 8, s * 6.5, z_pin + s * 0]) rotate([0, 90, 0])
                cylinder(d = 2.8, h = 9, $fn = 20);                            // cap screws (self-tapping M3)
        }
    }
}

// --- bayonet variant: latch pins at 90° / 270°, lugs (M4 grub screws) at 0° / 180° ----------------

module carrier_bayonet() {
    difference() {
        union() {
            carrier_pins(90);
            for (a = [0, 180]) rotate(a)                                           // lug bosses
                translate([r_bore, -6, bay_lug_z - 6]) cube([c_or + bay_boss - r_bore, 12, 12]);
        }
        translate([0, 0, c_bottom - 1]) cylinder(d = bore, h = c_floor - c_bottom + 1);
        for (a = [0, 180]) rotate(a) translate([0, 0, bay_lug_z]) rotate([0, 90, 0]) {
            translate([0, 0, r_bore - 1]) cylinder(d = 3.3, h = 20, $fn = 24);     // M4 thread (or through the nut)
            translate([0, 0, c_or + bay_boss - 3.4]) rotate(30) cylinder(d = 7.6 / cos(30), h = 4, $fn = 6);   // M4 nut
        }
    }
}

module bayonet_assembly() {
    color("lightsteelblue") stub(slots = true);
    color("orange") carrier_bayonet();
    for (i = [0 : pin_n - 1]) rotate(90 + i * 360 / pin_n) {
        color("tomato") translate([0, 0, z_pin]) pin();
        color("khaki") pin_cap();
    }
    color("dimgray") for (a = [0, 180]) rotate(a) translate([bay_lug_in_r, 0, bay_lug_z]) rotate([0, 90, 0])
        cylinder(d = bay_lug_d, h = c_or + bay_boss - bay_lug_in_r - 0.5, $fn = 24);
}

// pin, modelled pointing +x (inwards = -x), rig position for the first pin
module pin() {
    stem_l = 16;
    difference() {
        union() {
            translate([pin_in_r, -pin_w / 2, -pin_w / 2]) cube([c_or + 2 + eps - pin_in_r, pin_w, pin_w]);   // body
            translate([c_or + 2, -4.5, -4.5]) cube([2, 9, 9]);                     // collar: rests on the boss = stop
            translate([c_or + 4 - eps, -2, -2]) cube([stem_l, 4, 4]);              // stem
        }
        // chamfered tip on the LOWER (insertion) side; the upper face stays flat (holding face)
        translate([pin_in_r, 0, -pin_w / 2]) rotate([0, 45, 0])
            translate([-pin_ch / sqrt(2) * 2, -pin_w, -pin_ch / sqrt(2) * 2]) cube([pin_ch * sqrt(2) * 2, 2 * pin_w, pin_ch * sqrt(2) * 2]);
        translate([c_or + 4 + stem_l - 3, -3, 0]) rotate([-90, 0, 0]) cylinder(d = 2.2, h = 6, $fn = 16);   // eye
    }
}

module pin_cap() {                        // holds the pin spring (collar -> cap); the stem goes through
    l = 13;
    difference() {
        translate([c_or + 2, -9, z_pin - 8]) cube([l, 18, 16]);
        translate([c_or + 2 - 1, -5.5, z_pin - 5.5]) cube([l - 1.5, 11, 11]);    // spring + collar cavity
        translate([c_or + 2 + l - 3, -2.4, z_pin - 2.4]) cube([5, 4.8, 4.8]);    // stem hole
        for (s = [-1, 1]) translate([c_or + 2 - 1, s * 6.5, z_pin]) rotate([0, 90, 0]) cylinder(d = 3.4, h = l + 2, $fn = 20);
    }
}

// ------------------------------------------------------------------------------------------------
// previews

module balls_assembly(ready = false, released = false) {
    if (!ready) color("lightsteelblue") stub();
    color("orange") carrier_balls();
    color("seagreen") translate([0, 0, ready ? keeper_ready_top - keeper_t : z_tip]) keeper();
    color("royalblue") translate([0, 0, released || ready ? sleeve_travel : 0]) sleeve();   // ready: the balls hold it back
    color("silver") for (i = [0 : 2]) rotate(i * 120) translate([ready || released ? bc_ready : bc_lock, 0, z_ball])
        sphere(d = ball_d, $fn = 32);
}

module pins_assembly() {
    color("lightsteelblue") stub();
    color("orange") carrier_pins();
    for (i = [0 : pin_n - 1]) rotate(i * 360 / pin_n) {
        color("tomato") translate([0, 0, z_pin]) pin();
        color("khaki") pin_cap();
    }
}

module cut() { difference() { children(); translate([-100, 0, -50]) cube([200, 100, 200]); } }

if (part == "stub") translate([0, 0, 5]) stub();
else if (part == "carrier_balls") translate([0, 0, c_top]) rotate([180, 0, 0]) carrier_balls();   // floor down
else if (part == "sleeve") translate([0, 0, -sl_bottom]) sleeve();
else if (part == "keeper") keeper();
else if (part == "carrier_pins") translate([0, 0, c_top]) rotate([180, 0, 0]) carrier_pins();
else if (part == "pin") translate([0, 0, 4.5]) rotate([90, 0, 0]) pin();                        // on its side: chamfer and faces print clean
else if (part == "pin_cap") translate([0, 0, -(z_pin - 8)]) pin_cap();
else if (part == "balls") balls_assembly();
else if (part == "balls_ready") cut() balls_assembly(ready = true);
else if (part == "section_balls") cut() balls_assembly();
else if (part == "pins") pins_assembly();
else if (part == "section_pins") cut() pins_assembly();
else if (part == "stub_bayonet") translate([0, 0, 5]) stub(slots = true);
else if (part == "carrier_bayonet") translate([0, 0, c_top]) rotate([180, 0, 0]) carrier_bayonet();
else if (part == "bayonet") bayonet_assembly();
