import type { EstimateData, LedgerItem } from "@/types/api";

export const LOW_CONFIDENCE_THRESHOLD = 0.75;

const DEVICE_LABELS: Record<string, string> = {
  AIR_CONDITIONER: "空调",
  AIR_CONDITIONER_INVERTER: "空调",
  REFRIGERATOR: "冰箱",
  WASHING_MACHINE: "洗衣机",
  ELECTRIC_WATER_HEATER: "电热水器",
  COOKING_HEATING: "厨房/加热电器",
  HAIR_DRYER: "吹风机",
  CUSTOM: "自定义电器",
  GENERIC_POWER: "通用电器"
};

export function deviceTypeLabel(deviceType?: string | null): string {
  if (!deviceType) return "未知设备";
  return DEVICE_LABELS[deviceType] || "电器设备";
}

export function displayDeviceName(name?: string | null, deviceType?: string | null): string {
  const trimmed = (name || "").trim();
  if (!trimmed) return deviceTypeLabel(deviceType);
  if (DEVICE_LABELS[trimmed]) return DEVICE_LABELS[trimmed];
  return trimmed;
}

export function algorithmLabel(algorithmPath?: string | null, deviceType?: string | null): string {
  const path = algorithmPath || "";
  if (path === "algorithm1") return "空调算法一（季节耗电量）";
  if (path === "algorithm2") return "空调算法二（动态估算）";
  if (path === "fridge_daily_kwh_24h") return "冰箱 24 小时耗电算法";
  if (path === "washing_kwh_per_cycle") return "洗衣机按次耗电算法";
  if (path === "water_heater_rated_power_band") return "电热水器功率估算算法";
  if (path.startsWith("generic_power_")) return `${deviceTypeLabel(deviceType)}功率估算算法`;
  if (path === "manual" || path === "manual_input" || path === "manual_recomputed") return "手动输入估算";
  if (path === "none") return "无可用算法";
  return `${deviceTypeLabel(deviceType)}估算算法`;
}

export function acTypeLabel(data: Pick<EstimateData, "algorithm_path" | "device_type" | "detected_device_type">): string | null {
  const device = data.detected_device_type || data.device_type || "";
  if (!device.includes("AIR_CONDITIONER")) return null;
  if (data.algorithm_path === "algorithm1") return "变频空调";
  if (data.algorithm_path === "algorithm2") return "定频空调";
  return "空调";
}

export function isLowConfidence(confidence?: number | null): boolean {
  return typeof confidence === "number" && Number.isFinite(confidence) && confidence < LOW_CONFIDENCE_THRESHOLD;
}

export function confidenceHint(confidence?: number | null): string {
  if (!isLowConfidence(confidence)) return "";
  return "识别置信度偏低，建议补拍清晰铭牌后再确认结果。";
}

export function formatYuan(value?: number | null): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "-";
  return `¥ ${value.toFixed(2)}`;
}

export function formatKwh(value?: number | null): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "-";
  return `${value.toFixed(2)} kWh`;
}

export function estimateDeviceLabel(data: EstimateData): string {
  return deviceTypeLabel(data.detected_device_type || data.device_type);
}

export function ledgerDeviceLabel(item: LedgerItem): string {
  return displayDeviceName(item.name, item.device_type);
}
