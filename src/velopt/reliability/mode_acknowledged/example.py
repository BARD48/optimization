"""Three processes, simulated with one clock. One is slow to follow, and one has died."""

from __future__ import annotations

from velopt.reliability.mode_acknowledged import ModeSwitch, NotAcknowledged


def main() -> None:
    now = 0.0
    switch = ModeSwitch(":memory:", default="read-write", lifetime=10, clock=lambda: now)
    quick, slow = switch.join("quick"), switch.join("slow")
    switch.join("dead")  # it never reports again
    slow_follows_at = 6.0

    def a_second_passes(_: float) -> None:
        nonlocal now
        now += 1
        for member in (quick, slow):
            wanted = member.beat()
            if wanted != member.serving and (member is quick or now >= slow_follows_at):
                member.serve(wanted)
                print(f"  {now:4.0f} s: {member.who.split('/')[0]} serves {wanted}")

    revision = switch.ask("read-only")
    try:
        switch.wait(revision, timeout=3, sleep=a_second_passes)
    except NotAcknowledged as error:
        names = [who.split("/")[0] for who in error.missing]
        print(f"{now:4.0f} s: still waiting for {', '.join(names)}")
    agreement = switch.wait(revision, timeout=20, sleep=a_second_passes)
    print(f"{now:4.0f} s: {len(agreement.confirmed)} processes are read-only, safe to go on")
    print("no sign of life from:", [who.split("/")[0] for who in agreement.silent])
    print("a new process starts with:", switch.join("new").serving)
    switch.close()


if __name__ == "__main__":
    main()
