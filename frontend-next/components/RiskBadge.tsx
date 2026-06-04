export function RiskBadge({ level }: { level?: string | null }) {
  const val = String(level || "unknown").toLowerCase();
  const cls =
    val === "high"
      ? { bg: "#fde8e7", color: "#9f2222", label: "偏高" }
      : val === "medium"
        ? { bg: "#fff4df", color: "#b35a00", label: "需留意" }
        : val === "low"
          ? { bg: "#e8f6ec", color: "#1d6e3d", label: "正常" }
          : { bg: "#eef2f8", color: "#475467", label: "待确认" };

  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 8px",
        borderRadius: 999,
        background: cls.bg,
        color: cls.color,
        fontSize: 12,
        fontWeight: 600
      }}
    >
      {cls.label}
    </span>
  );
}
