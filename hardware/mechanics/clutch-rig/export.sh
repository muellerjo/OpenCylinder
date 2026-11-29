#!/bin/sh
# Export every printable part of the clutch rig to stl/ (needs openscad).
set -e
cd "$(dirname "$0")"
mkdir -p stl
for p in block motor_mount plate shims cam_hub slider sleeve rod_head crank collar rod_collar yoke handle rod_bush; do
  echo "$p"
  openscad -q -o "stl/$p.stl" -D "part=\"$p\"" clutch_rig.scad
done
for p in stub carrier_balls sleeve keeper carrier_pins pin pin_cap stub_bayonet carrier_bayonet; do
  echo "retention: $p"
  openscad -q -o "stl/retention-$p.stl" -D "part=\"$p\"" retention.scad
done
echo "done: stl/ (print block twice; plate holds all small parts; retention pin and pin_cap twice)"
