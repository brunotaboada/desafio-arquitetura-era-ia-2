"""Traces da aplicação, exportados por OTLP/HTTP para o OpenTelemetry Collector.

Um span por etapa. Conteúdo (pergunta, mensagens, resposta) só em development (ADR 0006).
"""
import json
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import SpanKind, Status, StatusCode

from . import config


def setup() -> None:
    resource = Resource.create({"service.name": config.OTEL_SERVICE_NAME,
                                "deployment.environment.name": config.APP_ENV})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=f"{config.OTEL_EXPORTER_OTLP_ENDPOINT}/v1/traces")
    provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=1000))
    trace.set_tracer_provider(provider)


tracer = trace.get_tracer("assistant")


@contextmanager
def step(name: str, kind: SpanKind = SpanKind.INTERNAL):
    """Um span de etapa. De uma exceção só vai o tipo: a mensagem pode carregar dado."""
    with tracer.start_as_current_span(name, kind=kind, record_exception=False,
                                      set_status_on_exception=False) as span:
        try:
            yield span
        except Exception as error:
            span.set_attribute("error.type", type(error).__name__)
            span.set_status(Status(StatusCode.ERROR))
            raise


def capture(span, key: str, value) -> None:
    """Grava conteúdo no span, só onde o ambiente permite."""
    if config.CAPTURE_CONTENT:
        span.set_attribute(key, value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
