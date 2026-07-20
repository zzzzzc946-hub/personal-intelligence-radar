export function formatDecimal(amount: string | null | undefined, unit: string | null | undefined) {
  if (amount == null) return "未知";
  return `${amount}${unit ? ` ${unit}` : ""}`;
}
