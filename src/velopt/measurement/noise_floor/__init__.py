"""How large a difference must be before it means anything: compare a variant with itself first."""

from velopt.measurement.noise_floor.optimized import (
    NoiseFloor,
    NoiseVerdict,
    against_noise,
    noise_floor,
)

__all__ = ["NoiseFloor", "NoiseVerdict", "against_noise", "noise_floor"]
