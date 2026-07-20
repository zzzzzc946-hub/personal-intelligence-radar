const statusLabels: Record<string, string> = {
  pending: "等待中",
  running: "运行中",
  partial: "部分完成",
  partially_succeeded: "部分完成",
  success: "成功",
  succeeded: "成功",
  failure: "失败",
  failed: "失败",
  unavailable: "不可用",
  healthy: "健康",
  degraded: "降级",
};

export function StatusBadge({ status }: { status: string }) {
  const normalized = status.toLowerCase();
  return (
    <span className={`status-badge status-${normalized}`} data-status={normalized}>
      {statusLabels[normalized] ?? status}
    </span>
  );
}
