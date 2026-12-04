"""OpenTelemetry + Prometheus helpers."""

from __future__ import annotations

from fastapi import FastAPI, Response

from app.core.settings import get_settings

_REQUESTS = None
_AI_LATENCY = None
_DECISIONS = None
_JOB_FAILURES = None
_QUEUE_DEPTH = None


def setup_metrics(app: FastAPI) -> None:
    global _REQUESTS, _AI_LATENCY, _DECISIONS, _JOB_FAILURES, _QUEUE_DEPTH
    settings = get_settings()
    if not settings.metrics_enabled:
        return
    try:
        from prometheus_client import Counter, Gauge, Histogram, CONTENT_TYPE_LATEST, generate_latest
    except ImportError:
        return

    _REQUESTS = Counter("arr_http_requests_total", "HTTP requests", ["method", "path", "status"])
    _AI_LATENCY = Histogram("arr_ai_latency_seconds", "AI analysis latency")
    _DECISIONS = Counter("arr_decisions_total", "Decisions by outcome", ["outcome"])
    _JOB_FAILURES = Counter("arr_job_failures_total", "Worker job failures", ["job_type"])
    _QUEUE_DEPTH = Gauge("arr_queue_depth", "Redis stream depth approximation")

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def observe_decision(outcome: str) -> None:
    if _DECISIONS is not None:
        _DECISIONS.labels(outcome=outcome).inc()


def observe_ai_latency(seconds: float) -> None:
    if _AI_LATENCY is not None:
        _AI_LATENCY.observe(seconds)


def observe_job_failure(job_type: str) -> None:
    if _JOB_FAILURES is not None:
        _JOB_FAILURES.labels(job_type=job_type).inc()


def set_queue_depth(depth: float) -> None:
    if _QUEUE_DEPTH is not None:
        _QUEUE_DEPTH.set(depth)


def setup_tracing(app: FastAPI) -> None:
    settings = get_settings()
    if not settings.otel_enabled:
        return
    try:
        from opentelemetry import trace
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

        resource = Resource.create({"service.name": settings.otel_service_name})
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(provider)
        FastAPIInstrumentor.instrument_app(app)
    except ImportError:
        pass
