
import unittest

from src.school.cpu_benchmark import (
    cpu_task,
    run_cpu_mode,
    benchmark_cpu,
)


class TestCpuBenchmark(unittest.TestCase):

    def test_deterministic_task(self):
        self.assertEqual(
            cpu_task((2, 1000)),
            cpu_task((2, 1000)),
        )
        self.assertNotEqual(
            cpu_task((2, 1000)),
            cpu_task((3, 1000)),
        )

    def test_sequential_threads_same(self):
        tasks = [(i, 2000) for i in range(5)]
        self.assertEqual(
            run_cpu_mode(
                "sequential", tasks, 2
            )["checksum"],
            run_cpu_mode(
                "threads", tasks, 2
            )["checksum"],
        )

    def test_processes_same_as_sequential(self):
        tasks = [(i, 2000) for i in range(5)]
        self.assertEqual(
            run_cpu_mode(
                "sequential", tasks, 2
            )["checksum"],
            run_cpu_mode(
                "processes", tasks, 2
            )["checksum"],
        )

    def test_complete_comparison(self):
        result = benchmark_cpu(
            task_count=4,
            iterations=1000,
            workers=2,
            repeats=1,
        )

        self.assertEqual(
            [x["mode"] for x in result["results"]],
            ["sequential", "threads", "processes"],
        )

        self.assertEqual(
            len({
                item["runs"][0]["checksum"]
                for item in result["results"]
            }),
            1,
        )

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):
            benchmark_cpu(task_count=0)

        with self.assertRaises(ValueError):
            run_cpu_mode(
                "invalid", [(1, 100)], 2
            )

    def test_results_have_metrics(self):
        result = run_cpu_mode(
            "sequential",
            [(i, 1000) for i in range(3)],
            1,
        )

        self.assertGreater(result["wall_seconds"], 0)
        self.assertGreater(
            result["throughput_tasks_per_second"], 0
        )
        self.assertEqual(result["tasks_completed"], 3)


if __name__ == "__main__":
    unittest.main()
