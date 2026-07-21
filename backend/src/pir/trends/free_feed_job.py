import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from xml.etree import ElementTree

from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.core.contracts import ProviderEnvelope, ProviderResult
from pir.db.models import RawPayloadModel
from pir.intelligence.resolve import resolve_provider_result
from pir.operations.runner import JobExecutionError, JobExecutionResult
from pir.operations.scheduler import JobContext
from pir.trends.free_feed import FreeFeedFetchError, SafeFeedFetcher
from pir.trends.ingest import ingest_trend_result
from pir.trends.models import TrendSourceModel
from pir.trends.rss import RSSAdapter, _local_name

SessionFactory = Callable[[], Session]


class FreeFeedJobHandler:
    def __init__(
        self,
        session_factory: SessionFactory,
        fetcher: SafeFeedFetcher,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._session_factory = session_factory
        self._fetcher = fetcher
        self._clock = clock

    def __call__(self, context: JobContext) -> JobExecutionResult:
        sources = self._sources(context.workspace_id)
        results: list[dict[str, object]] = []
        successes = 0
        warnings = 0
        for source in sources:
            result = self._fetch_source(context, source)
            results.append(result)
            successes += int(result["status"] == "succeeded")
            warning_count = result.get("warning_count")
            warnings += int(isinstance(warning_count, int) and warning_count > 0)
        summary = {"sources": results, "source_count": len(sources), "cost": 0}
        if successes == 0:
            raise JobExecutionError(
                "all_sources_failed",
                "all enabled free feeds failed",
                summary=summary,
            )
        return JobExecutionResult(
            summary=summary,
            terminal_status=(
                "partially_succeeded" if successes != len(sources) or warnings else "succeeded"
            ),
        )

    def _sources(self, workspace_id: uuid.UUID) -> list[TrendSourceModel]:
        with self._session_factory() as session:
            return list(
                session.scalars(
                    select(TrendSourceModel)
                    .where(
                        TrendSourceModel.workspace_id == workspace_id,
                        TrendSourceModel.provider == "rss",
                        TrendSourceModel.source_kind == "feed",
                        TrendSourceModel.enabled.is_(True),
                    )
                    .order_by(TrendSourceModel.id)
                )
            )

    def _fetch_source(self, context: JobContext, source: TrendSourceModel) -> dict[str, object]:
        name = source.config_json.get("name", source.source_key)
        endpoint = source.config_json.get("endpoint")
        if not isinstance(endpoint, str):
            return {
                "source_id": str(source.id),
                "name": name,
                "status": "failed",
                "error_code": "invalid_source",
            }
        try:
            content = self._fetcher.fetch(endpoint)
            result = self._parse(source, context, content)
            with self._session_factory() as session:
                summary = ingest_trend_result(session, result)
                raw = session.scalar(
                    select(RawPayloadModel).where(
                        RawPayloadModel.storage_reference == result.envelope.raw_payload_reference
                    )
                )
                if raw is None:
                    raise ValueError("raw payload was not persisted")
                resolve_provider_result(session, context.workspace_id, result, raw.id)
            return {
                "source_id": str(source.id),
                "name": name,
                "status": "succeeded",
                "inserted_count": summary.inserted_count,
                "duplicate_count": summary.duplicate_count,
                "warning_count": summary.warning_count,
            }
        except (FreeFeedFetchError, ValueError, ElementTree.ParseError) as exc:
            return {
                "source_id": str(source.id),
                "name": name,
                "status": "failed",
                "error_code": getattr(exc, "error_code", "invalid_feed"),
            }

    def _parse(
        self, source: TrendSourceModel, context: JobContext, content: bytes
    ) -> ProviderResult:
        collected_at = self._clock()
        root = ElementTree.fromstring(content)
        candidates = []
        warnings: list[str] = []
        entries = [
            element for element in root.iter() if _local_name(element.tag) in {"item", "entry"}
        ][:50]
        for index, entry in enumerate(entries, start=1):
            try:
                candidates.append(
                    RSSAdapter._map_entry(entry, source.source_key, index, collected_at)
                )
            except ValueError as exc:
                warnings.append(f"item[{index - 1}]:{exc}")
        return ProviderResult(
            envelope=ProviderEnvelope(
                provider="rss",
                platform="rss",
                capability="feed-poll",
                schema_version="rss-atom-v1",
                collected_at=collected_at,
                parameters_summary={
                    "source_key": source.source_key,
                    "workspace_id": str(context.workspace_id),
                    "limit": 50,
                },
                raw_payload_reference=f"rss://{source.source_key}/job/{context.job_id}",
            ),
            candidates=candidates,
            warnings=warnings,
        )
