"""Range for Physics.color_scale, the per-coffee browning-speed multiplier.

Anokye-Bempah et al. (2025, Sci. Rep. 15:24192) roasted washed Ugandan, washed
Indonesian and honey-processed Salvadoran arabica with several profiles: all reached
nearly the same color at first crack, ground L* = 29.7 ± 1.9 (blocks.FIRST_CRACK_L,
FIRST_CRACK_L_SD). The ± covers origins and profiles together, so it bounds the
per-coffee spread from above.

The range is the color_scale that moves the README reference roast's L* at first crack
to 29.7 ∓ 2 × 1.9 (the darker end is a faster-browning coffee). The scale is a
multiplier on k_ref, so it carries over to any roast whose k_ref is calibrated.

Usage: python validation/color_scale_range.py
"""

from dataclasses import replace

from scipy.optimize import brentq

from roastsim import Bean, Method, Physics, relu_roast
from roastsim import blocks
from roastsim.calibration import color_k_ref

PHYSICS = Physics(bed_efficiency=0.85)
ARGS = dict(gas_flow=0.6, ramp_rate=3.0, drop_temp=205.0)


def first_crack_L(physics):
    return relu_roast(Bean(), physics, Method(), **ARGS).outcomes.first_crack_L


def main():
    ref = relu_roast(Bean(), PHYSICS, Method(), **ARGS)
    calibrated = replace(PHYSICS, color_k_ref=color_k_ref(ref))
    print(f"reference roast: L* at first crack {first_crack_L(calibrated):.2f} (target {blocks.FIRST_CRACK_L})")
    out = []
    for target in (blocks.FIRST_CRACK_L + 2 * blocks.FIRST_CRACK_L_SD, blocks.FIRST_CRACK_L - 2 * blocks.FIRST_CRACK_L_SD):
        s = brentq(lambda s: first_crack_L(replace(calibrated, color_scale=s)) - target, 0.2, 5.0, xtol=1e-4)
        out.append(s)
        print(f"  L* at first crack {target:.1f} needs color_scale {s:.3f}")
    print(f"COLOR_SCALE_RANGE = ({out[0]:.2f}, {out[1]:.2f})")


if __name__ == "__main__":
    main()
