"""Two workers at the same moment, and a job whose worker dies."""

from __future__ import annotations

from velopt.database._postgres import Scratch, scratch, unavailable


def show(db: Scratch) -> None:
    import psycopg

    from velopt.database.skip_locked_queue import baseline, claim, create_queue, finish_job

    with db.connect() as one, db.connect() as two:
        create_queue(one)
        one.execute(
            "INSERT INTO job (payload, priority) VALUES ('report', 0), ('mail', 5), ('backup', 0)"
        )
        two.execute("SET lock_timeout = '100ms'")
        with one.transaction():  # worker one is in the middle of its claim
            print(f"worker one: {claim(one)[0].payload}")
            try:
                baseline.claim(two)
            except psycopg.errors.LockNotAvailable:
                print("worker two, for update:  waits for worker one")
            job = claim(two)[0]
            print(f"worker two, skip locked: {job.payload}")
        print(f"worker two is done: {finish_job(two, job)}")

        lost = claim(one, lease_seconds=0.05)[0]
        print(f"worker one takes {lost.payload} and dies")
        two.execute("SELECT pg_sleep(0.06)")
        again = claim(two)[0]
        print(f"worker two gets  {again.payload}, attempt {again.attempt}")
        print(f"worker one comes back and says it is done: {finish_job(one, lost)}")
        print(f"worker two says it is done: {finish_job(two, again)}")


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        show(db)


if __name__ == "__main__":
    main()
