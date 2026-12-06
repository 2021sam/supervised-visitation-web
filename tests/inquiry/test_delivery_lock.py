"""Verify inquiry locking across independent processes."""

import multiprocessing
import tempfile
import unittest

from pathlib import Path

from backend.inquiry.delivery_lock import delivery_lock


def worker(database, active, overlap, ready, start):
    ready.put(True)
    start.wait(10)

    with delivery_lock(database, 1):
        with active.get_lock():
            active.value += 1
            if active.value > 1:
                overlap.value = 1

        import time
        time.sleep(0.1)

        with active.get_lock():
            active.value -= 1


class DeliveryLockTests(unittest.TestCase):

    def test_cross_process_lock(self):
        ctx = multiprocessing.get_context("spawn")

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "inquiry.db"

            active = ctx.Value("i", 0)
            overlap = ctx.Value("i", 0)
            ready = ctx.Queue()
            start = ctx.Event()

            processes = [
                ctx.Process(
                    target=worker,
                    args=(database, active, overlap, ready, start),
                )
                for _ in range(5)
            ]

            try:
                for process in processes:
                    process.start()

                for _ in processes:
                    ready.get(timeout=15)

                start.set()

                for process in processes:
                    process.join(timeout=15)
                    self.assertEqual(process.exitcode, 0)

                self.assertEqual(overlap.value, 0)
                self.assertEqual(active.value, 0)

            finally:
                for process in processes:
                    if process.is_alive():
                        process.terminate()
                        process.join()


if __name__ == "__main__":
    unittest.main()
