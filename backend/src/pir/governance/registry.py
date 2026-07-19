from decimal import Decimal

from pir.governance.schemas import CapabilityDescriptor, ProviderSelection


class NoAvailableCapability(LookupError):
    def __init__(self, platform: str, capability: str) -> None:
        self.platform = platform
        self.capability = capability
        super().__init__(f"no available provider for {platform}:{capability}")


class IncomparableCapabilityCosts(ValueError):
    def __init__(self, platform: str, capability: str, units: tuple[str, ...]) -> None:
        self.platform = platform
        self.capability = capability
        self.units = units
        super().__init__(
            f"cannot compare provider costs for {platform}:{capability} across units {units}"
        )


class ProviderRegistry:
    def __init__(self) -> None:
        self._descriptors: dict[tuple[str, str | None, str, str], CapabilityDescriptor] = {}

    def register(self, descriptor: CapabilityDescriptor) -> None:
        key = (
            descriptor.provider,
            descriptor.tool_id,
            descriptor.platform,
            descriptor.capability,
        )
        self._descriptors[key] = descriptor

    def disable(self, provider: str, reason: str) -> None:
        for key, descriptor in list(self._descriptors.items()):
            if descriptor.provider == provider:
                self._descriptors[key] = CapabilityDescriptor.model_validate(
                    {
                        **descriptor.model_dump(),
                        "enabled": False,
                        "disabled_reason": reason,
                    }
                )

    def list_capabilities(self) -> list[CapabilityDescriptor]:
        return sorted(
            self._descriptors.values(),
            key=lambda descriptor: (
                descriptor.provider,
                descriptor.tool_id or "",
                descriptor.platform,
                descriptor.capability,
            ),
        )

    def select(
        self,
        platform: str,
        capability: str,
        *,
        allow_paid: bool,
    ) -> ProviderSelection:
        candidates = [
            descriptor
            for descriptor in self._descriptors.values()
            if self._is_eligible(
                descriptor,
                platform=platform,
                capability=capability,
                allow_paid=allow_paid,
            )
        ]
        if not candidates:
            raise NoAvailableCapability(platform, capability)

        best_health_rank = min(self._health_rank(descriptor) for descriptor in candidates)
        best_health = [
            descriptor
            for descriptor in candidates
            if self._health_rank(descriptor) == best_health_rank
        ]
        free_candidates = [
            descriptor
            for descriptor in best_health
            if descriptor.estimated_cost_amount == Decimal("0")
        ]
        if free_candidates:
            descriptor = min(free_candidates, key=self._sort_key)
            return ProviderSelection.model_validate(descriptor.model_dump())

        units = tuple(
            sorted(
                {
                    descriptor.estimated_cost_unit
                    for descriptor in best_health
                    if descriptor.estimated_cost_unit is not None
                }
            )
        )
        if len(units) > 1:
            raise IncomparableCapabilityCosts(platform, capability, units)

        descriptor = min(best_health, key=self._sort_key)
        return ProviderSelection.model_validate(descriptor.model_dump())

    @staticmethod
    def _is_eligible(
        descriptor: CapabilityDescriptor,
        *,
        platform: str,
        capability: str,
        allow_paid: bool,
    ) -> bool:
        if descriptor.platform != platform or descriptor.capability != capability:
            return False
        if not descriptor.enabled or descriptor.health_status == "unavailable":
            return False
        if descriptor.requires_credentials and not descriptor.credentials_available:
            return False
        if descriptor.estimated_cost_amount is None:
            return False
        return allow_paid or descriptor.estimated_cost_amount == Decimal("0")

    @staticmethod
    def _health_rank(descriptor: CapabilityDescriptor) -> int:
        health_rank = {"healthy": 0, "degraded": 1}
        return health_rank[descriptor.health_status]

    @classmethod
    def _sort_key(
        cls,
        descriptor: CapabilityDescriptor,
    ) -> tuple[int, Decimal, str, str]:
        if descriptor.estimated_cost_amount is None:
            raise ValueError("selectable capabilities require a known estimated cost")
        return (
            cls._health_rank(descriptor),
            descriptor.estimated_cost_amount,
            descriptor.provider,
            descriptor.tool_id or "",
        )
