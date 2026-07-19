from decimal import Decimal

import pytest
from pydantic import ValidationError


def _registry_types() -> tuple[type[object], type[Exception], type[object]]:
    from pir.governance.registry import NoAvailableCapability, ProviderRegistry
    from pir.governance.schemas import CapabilityDescriptor

    return ProviderRegistry, NoAvailableCapability, CapabilityDescriptor


def test_selection_filters_and_sorts_by_health_then_cost() -> None:
    ProviderRegistry, _, CapabilityDescriptor = _registry_types()
    registry = ProviderRegistry()
    registry.register(
        CapabilityDescriptor(
            provider="trendradar",
            platform="public-web",
            capability="search",
            health_status="degraded",
            estimated_cost_amount=Decimal("0"),
            estimated_cost_unit="usd",
        )
    )
    registry.register(
        CapabilityDescriptor(
            provider="tikhub",
            platform="public-web",
            capability="search",
            health_status="healthy",
            estimated_cost_amount=Decimal("0.02000000"),
            estimated_cost_unit="usd",
            requires_credentials=True,
            credentials_available=True,
        )
    )
    registry.register(
        CapabilityDescriptor(
            provider="qveris",
            platform="public-web",
            capability="search",
            health_status="healthy",
            estimated_cost_amount=Decimal("0.01000000"),
            estimated_cost_unit="usd",
            enabled=False,
        )
    )

    paid_selection = registry.select("public-web", "search", allow_paid=True)
    free_selection = registry.select("public-web", "search", allow_paid=False)

    assert paid_selection.provider == "tikhub"
    assert paid_selection.estimated_cost_amount == Decimal("0.02000000")
    assert free_selection.provider == "trendradar"
    assert free_selection.health_status == "degraded"


def test_selection_filters_credentialless_and_unavailable_providers() -> None:
    ProviderRegistry, NoAvailableCapability, CapabilityDescriptor = _registry_types()
    registry = ProviderRegistry()
    registry.register(
        CapabilityDescriptor(
            provider="tikhub",
            platform="douyin",
            capability="search",
            health_status="healthy",
            estimated_cost_amount=Decimal("0.01000000"),
            estimated_cost_unit="usd",
            requires_credentials=True,
            credentials_available=False,
        )
    )
    registry.register(
        CapabilityDescriptor(
            provider="qveris",
            platform="douyin",
            capability="search",
            health_status="unavailable",
            estimated_cost_amount=Decimal("0"),
            estimated_cost_unit="credits",
        )
    )

    with pytest.raises(NoAvailableCapability) as exc_info:
        registry.select("douyin", "search", allow_paid=True)

    assert exc_info.value.platform == "douyin"
    assert exc_info.value.capability == "search"


def test_disable_uses_deterministic_provider_fallback() -> None:
    ProviderRegistry, _, CapabilityDescriptor = _registry_types()
    registry = ProviderRegistry()
    for provider in ("rss-a", "rss-b"):
        registry.register(
            CapabilityDescriptor(
                provider=provider,
                platform="rss",
                capability="poll",
                health_status="healthy",
                estimated_cost_amount=Decimal("0"),
                estimated_cost_unit="usd",
            )
        )

    assert registry.select("rss", "poll", allow_paid=False).provider == "rss-a"

    registry.disable("rss-a", "operator disabled")

    assert registry.select("rss", "poll", allow_paid=False).provider == "rss-b"
    disabled = {descriptor.provider: descriptor for descriptor in registry.list_capabilities()}[
        "rss-a"
    ]
    assert disabled.enabled is False
    assert disabled.disabled_reason == "operator disabled"


def test_capability_descriptor_rejects_float_costs() -> None:
    _, _, CapabilityDescriptor = _registry_types()

    with pytest.raises(ValidationError):
        CapabilityDescriptor(
            provider="tikhub",
            platform="douyin",
            capability="search",
            health_status="healthy",
            estimated_cost_amount=0.01,
            estimated_cost_unit="usd",
        )

    with pytest.raises(ValidationError):
        CapabilityDescriptor.model_validate_json(
            """
            {
              "provider": "tikhub",
              "platform": "douyin",
              "capability": "search",
              "health_status": "healthy",
              "estimated_cost_amount": 0.01,
              "estimated_cost_unit": "usd"
            }
            """
        )


def test_qveris_tools_keep_execution_identity_and_ignore_registration_order() -> None:
    ProviderRegistry, _, CapabilityDescriptor = _registry_types()
    descriptors = [
        CapabilityDescriptor(
            provider="qveris",
            tool_id="search-expensive",
            platform="public-web",
            capability="search",
            health_status="healthy",
            estimated_cost_amount=Decimal("2.00000000"),
            estimated_cost_unit="credits",
        ),
        CapabilityDescriptor(
            provider="qveris",
            tool_id="search-cheap",
            platform="public-web",
            capability="search",
            health_status="healthy",
            estimated_cost_amount=Decimal("1.00000000"),
            estimated_cost_unit="credits",
        ),
    ]
    forward = ProviderRegistry()
    reverse = ProviderRegistry()
    for descriptor in descriptors:
        forward.register(descriptor)
    for descriptor in reversed(descriptors):
        reverse.register(descriptor)

    assert forward.select("public-web", "search", allow_paid=True).tool_id == "search-cheap"
    assert reverse.select("public-web", "search", allow_paid=True).tool_id == "search-cheap"
    assert len(forward.list_capabilities()) == 2


def test_unknown_cost_is_not_admitted_even_when_paid_calls_are_allowed() -> None:
    ProviderRegistry, NoAvailableCapability, CapabilityDescriptor = _registry_types()
    registry = ProviderRegistry()
    registry.register(
        CapabilityDescriptor(
            provider="qveris",
            tool_id="unknown-price",
            platform="public-web",
            capability="search",
            health_status="healthy",
        )
    )

    with pytest.raises(NoAvailableCapability):
        registry.select("public-web", "search", allow_paid=True)


def test_nonzero_costs_with_different_units_are_not_compared() -> None:
    from pir.governance.registry import IncomparableCapabilityCosts

    ProviderRegistry, _, CapabilityDescriptor = _registry_types()
    registry = ProviderRegistry()
    registry.register(
        CapabilityDescriptor(
            provider="tikhub",
            platform="public-web",
            capability="search",
            health_status="healthy",
            estimated_cost_amount=Decimal("0.02000000"),
            estimated_cost_unit="usd",
        )
    )
    registry.register(
        CapabilityDescriptor(
            provider="qveris",
            tool_id="search",
            platform="public-web",
            capability="search",
            health_status="healthy",
            estimated_cost_amount=Decimal("1.00000000"),
            estimated_cost_unit="credits",
        )
    )

    with pytest.raises(IncomparableCapabilityCosts) as exc_info:
        registry.select("public-web", "search", allow_paid=True)

    assert exc_info.value.units == ("credits", "usd")


def test_disable_validates_reason_before_replacing_descriptor() -> None:
    ProviderRegistry, _, CapabilityDescriptor = _registry_types()
    registry = ProviderRegistry()
    registry.register(
        CapabilityDescriptor(
            provider="rss",
            platform="rss",
            capability="poll",
            health_status="healthy",
            estimated_cost_amount=Decimal("0"),
            estimated_cost_unit="usd",
        )
    )

    with pytest.raises(ValidationError):
        registry.disable("rss", "x" * 513)

    assert registry.select("rss", "poll", allow_paid=False).provider == "rss"


def test_provider_selection_requires_known_cost_amount_and_unit() -> None:
    from pir.governance.schemas import ProviderSelection

    with pytest.raises(ValidationError):
        ProviderSelection(
            provider="qveris",
            tool_id="search",
            platform="public-web",
            capability="search",
            health_status="healthy",
        )


def test_capability_descriptor_rejects_more_than_eight_decimal_places() -> None:
    _, _, CapabilityDescriptor = _registry_types()

    with pytest.raises(ValidationError):
        CapabilityDescriptor(
            provider="qveris",
            tool_id="search",
            platform="public-web",
            capability="search",
            health_status="healthy",
            estimated_cost_amount=Decimal("0.000000001"),
            estimated_cost_unit="credits",
        )


def test_capability_descriptor_enforces_numeric_precision_and_finite_costs() -> None:
    _, _, CapabilityDescriptor = _registry_types()
    valid = CapabilityDescriptor(
        provider="qveris",
        tool_id="search",
        platform="public-web",
        capability="search",
        health_status="healthy",
        estimated_cost_amount=Decimal("999999999999.99999999"),
        estimated_cost_unit="credits",
    )
    assert valid.estimated_cost_amount == Decimal("999999999999.99999999")

    for invalid_amount in (
        Decimal("1000000000000.00000000"),
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ):
        with pytest.raises(ValidationError):
            CapabilityDescriptor(
                provider="qveris",
                tool_id="search",
                platform="public-web",
                capability="search",
                health_status="healthy",
                estimated_cost_amount=invalid_amount,
                estimated_cost_unit="credits",
            )


def test_zero_costs_can_be_selected_across_units_with_deterministic_tie_break() -> None:
    ProviderRegistry, _, CapabilityDescriptor = _registry_types()
    registry = ProviderRegistry()
    for provider, unit in (("rss-b", "credits"), ("rss-a", "usd")):
        registry.register(
            CapabilityDescriptor(
                provider=provider,
                platform="public-web",
                capability="search",
                health_status="healthy",
                estimated_cost_amount=Decimal("0"),
                estimated_cost_unit=unit,
            )
        )

    selection = registry.select("public-web", "search", allow_paid=False)

    assert selection.provider == "rss-a"
    assert selection.estimated_cost_unit == "usd"
