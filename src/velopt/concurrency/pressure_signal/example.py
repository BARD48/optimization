"""Two machines: one is busy and fine, the other is half idle and everybody waits."""

from __future__ import annotations

from velopt.concurrency.pressure_signal import WaitPressure, read_pressure


def watch(name: str, share: float, wait: float) -> None:
    now = 0.0
    pressure = WaitPressure(resources=("io",), read=lambda _: share, clock=lambda: now)
    for second in range(30):
        now = float(second)
        pressure.waited(0.001 if second < 10 else wait)
    reading = pressure.check()
    print(f"{name}: work waited for the disk {share:.0%} of the time,")
    print(f"    {reading.queue:.3f} s longer in the queue than before")
    print(f"    pressed: {reading.pressed}, react: {reading.react}")
    print(f"    asked again at once: react: {pressure.check().react}")


def main() -> None:
    watch("98 % busy", 0.02, 0.001)
    watch("30 % busy", 0.55, 0.9)
    here = {name: read_pressure(name) for name in ("cpu", "io", "memory")}
    print(f"what this system says: {here}")


if __name__ == "__main__":
    main()
