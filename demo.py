from __future__ import annotations

import logging
import multiprocessing as mp
import time
from pathlib import Path

from logging_demo import (
    LoggingSettings,
    PercentProgressLogger,
    configure_logging,
    decorate_logs,
    init_logger,
    lazy,
    logtime,
    progress,
)


ROOT_DIR = Path(__file__).resolve().parent


def configure_demo_logging() -> None:
    settings = LoggingSettings.from_env("DEMO")
    configure_logging("demo", settings=settings, root_dir=ROOT_DIR)


def worker(index: int) -> None:
    configure_demo_logging()
    decorate_logs(f"Worker-{index}")
    logger = init_logger("demo.worker")
    logger.info("worker online")
    logger.info("worker multi-line message\nsecond line\nthird line")
    logger.info("lazy value: %s", lazy(lambda: {"worker": index, "ts": round(time.time(), 3)}))
    logger.warning_once("this warning should only appear once per process")
    logger.warning_once("this warning should only appear once per process")
    logger.info("worker rank-1 progress bar is intentionally suppressed")
    for _ in progress(
        range(4),
        desc="Worker capture",
        only_primary=True,
        process_rank=1,
        mininterval=0.05,
    ):
        time.sleep(0.02)
    with PercentProgressLogger(
        logger,
        "Worker background prefetch",
        total=4,
        step_percent=50,
    ) as tracker:
        for _ in range(4):
            time.sleep(0.01)
            tracker.update()


def main() -> None:
    configure_demo_logging()
    decorate_logs("DemoMain")
    logger = init_logger("demo.main")

    @logtime(logger, "simulated work")
    def simulated_work() -> None:
        time.sleep(0.05)

    logger.info("demo started")
    logger.info("multi-line message\nsecond line\nthird line")
    logger.debug_once("debug-once message")
    logger.debug_once("debug-once message")
    logger.info_once("info-once message")
    logger.info_once("info-once message")
    logger.info(
        "lazy payload: %s",
        lazy(
            lambda: {
                "items": list(range(3)),
                "effective_level": logging.getLevelName(logger.getEffectiveLevel()),
            }
        ),
    )
    simulated_work()

    logger.info("starting vLLM-style line progress bar")
    for _ in progress(
        range(5),
        desc="Loading checkpoint shards",
        only_primary=True,
        process_rank=0,
        mininterval=0.05,
    ):
        time.sleep(0.03)

    with PercentProgressLogger(
        logger,
        "Background checkpoint prefetch",
        total=10,
        step_percent=25,
    ) as tracker:
        for _ in range(10):
            time.sleep(0.01)
            tracker.update()

    process = mp.Process(target=worker, args=(1,))
    process.start()
    process.join()

    logger.info("demo finished with child exit code %s", process.exitcode)


if __name__ == "__main__":
    main()
