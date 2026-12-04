"""Worker entrypoint: outbox relay + Redis stream consumer."""

from __future__ import annotations

import argparse
import logging
import threading

from app.core.settings import get_settings
from app.domains.ai.provider import FakeVisionProvider, OpenClipProvider, VisionProvider
from app.scoring import load_model
from app.worker.circuit import build_circuit_breaker
from app.worker.consumer import consume_loop
from app.worker.outbox_relay import relay_loop

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def build_vision_provider() -> VisionProvider:
    settings = get_settings()
    if settings.use_fake_vision:
        logger.info("Using FakeVisionProvider")
        return FakeVisionProvider()
    logger.info("Using OpenClipProvider")
    try:
        load_model()
    except Exception as exc:
        logger.warning("CLIP preload failed (will retry on demand): %s", exc)
    return OpenClipProvider()


def main() -> None:
    parser = argparse.ArgumentParser(description="ARR analysis worker")
    parser.add_argument(
        "--mode",
        choices=("both", "relay", "consumer"),
        default="both",
        help="Run outbox relay, stream consumer, or both (default)",
    )
    parser.add_argument("--relay-interval", type=float, default=1.0)
    parser.add_argument("--consumer-interval", type=float, default=0.5)
    args = parser.parse_args()

    provider = build_vision_provider()
    breaker = build_circuit_breaker()

    threads: list[threading.Thread] = []

    if args.mode in ("both", "relay"):
        t = threading.Thread(
            target=relay_loop,
            kwargs={"poll_interval": args.relay_interval},
            name="outbox-relay",
            daemon=True,
        )
        t.start()
        threads.append(t)

    if args.mode in ("both", "consumer"):
        if args.mode == "consumer":
            consume_loop(provider, breaker, poll_interval=args.consumer_interval)
        else:
            t = threading.Thread(
                target=consume_loop,
                kwargs={
                    "provider": provider,
                    "breaker": breaker,
                    "poll_interval": args.consumer_interval,
                },
                name="stream-consumer",
                daemon=True,
            )
            t.start()
            threads.append(t)
            for t in threads:
                t.join()
    elif args.mode == "relay":
        relay_loop(poll_interval=args.relay_interval)


if __name__ == "__main__":
    main()