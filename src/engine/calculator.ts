import { CITY_TARIFFS } from "../config/cities";
import { DEVICE_PROFILES } from "../config/devices";
import {
  BillEstimate,
  BillingInput,
  BillingResult,
  CityTariffProfile,
  EstimatedEnergy,
  TierRule,
  TimeDistribution
} from "../types";

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

function clamp01(value: number): number {
  return Math.max(0, Math.min(1, value));
}

function normalizeTimeDistribution(input?: TimeDistribution): TimeDistribution {
  if (!input) {
    return {
      peakPct: 7 / 24,
      flatPct: 9 / 24,
      valleyPct: 8 / 24
    };
  }
  const peak = clamp01(input.peakPct);
  const flat = clamp01(input.flatPct);
  const valley = clamp01(input.valleyPct);
  const sum = peak + flat + valley;
  if (sum <= 0) {
    return { peakPct: 7 / 24, flatPct: 9 / 24, valleyPct: 8 / 24 };
  }
  return {
    peakPct: peak / sum,
    flatPct: flat / sum,
    valleyPct: valley / sum
  };
}

function getTiersForMonth(profile: CityTariffProfile, month: number): TierRule[] {
  if (!profile.seasonalTierOverrides) {
    return profile.defaultMonthlyTiers;
  }
  for (const rule of profile.seasonalTierOverrides) {
    if (rule.months.includes(month)) {
      return rule.tiers;
    }
  }
  return profile.defaultMonthlyTiers;
}

function splitTierKWh(totalKWh: number, tiers: TierRule[]): Array<{ kWh: number; adder: number }> {
  const result: Array<{ kWh: number; adder: number }> = [];
  let consumed = 0;
  let remaining = Math.max(0, totalKWh);

  for (const tier of tiers) {
    if (remaining <= 0) {
      break;
    }
    const tierUpper = tier.upToKWh;
    let tierCapacity: number;

    if (tierUpper === null) {
      tierCapacity = remaining;
    } else {
      tierCapacity = Math.max(0, tierUpper - consumed);
    }

    const inTier = Math.min(remaining, tierCapacity);
    result.push({ kWh: inTier, adder: tier.adderYuanPerKWh });
    remaining -= inTier;
    consumed += inTier;
  }

  return result;
}

function estimateEnergy(powerW: number, hoursPerDay: number, days: number, loadFactorMin: number, loadFactorDefault: number, loadFactorMax: number): EstimatedEnergy {
  const base = (powerW / 1000) * hoursPerDay * days;
  return {
    minKWh: round2(base * loadFactorMin),
    defaultKWh: round2(base * loadFactorDefault),
    maxKWh: round2(base * loadFactorMax)
  };
}

function calcTierFlatBill(totalKWh: number, baseRate: number, tiers: TierRule[]): number {
  const pieces = splitTierKWh(totalKWh, tiers);
  let bill = 0;
  for (const piece of pieces) {
    bill += piece.kWh * (baseRate + piece.adder);
  }
  return round2(bill);
}

function calcTierTouBill(totalKWh: number, baseRate: number, tiers: TierRule[], peakRate: number, flatRate: number, valleyRate: number, dist: TimeDistribution): number {
  const baseBill =
    totalKWh *
    (peakRate * dist.peakPct + flatRate * dist.flatPct + valleyRate * dist.valleyPct);

  const pieces = splitTierKWh(totalKWh, tiers);
  let adders = 0;
  for (const piece of pieces) {
    adders += piece.kWh * piece.adder;
  }

  return round2(baseBill + adders);
}

function calcPreciseBillForKWh(totalKWh: number, profile: CityTariffProfile, month: number, useTimeOfUse: boolean, distribution?: TimeDistribution): number {
  const tiers = getTiersForMonth(profile, month);
  if (!useTimeOfUse || !profile.timeOfUse) {
    return calcTierFlatBill(totalKWh, profile.baseRateYuanPerKWh, tiers);
  }

  const dist = normalizeTimeDistribution(distribution);
  const peakRate = profile.baseRateYuanPerKWh * profile.timeOfUse.peakMultiplier;
  const flatRate = profile.baseRateYuanPerKWh * profile.timeOfUse.flatMultiplier;
  const valleyRate = profile.baseRateYuanPerKWh * profile.timeOfUse.valleyMultiplier;
  return calcTierTouBill(totalKWh, profile.baseRateYuanPerKWh, tiers, peakRate, flatRate, valleyRate, dist);
}

export function calculateBill(input: BillingInput): BillingResult {
  const device = DEVICE_PROFILES[input.usage.deviceType];
  const energy = estimateEnergy(
    input.usage.powerW,
    input.usage.hoursPerDay,
    input.usage.days,
    device.loadFactorMin,
    device.loadFactorDefault,
    device.loadFactorMax
  );

  if (input.mode === "SIMPLE") {
    const minRate = input.landlordRateYuanPerKWh ?? input.fallbackRateRange?.min ?? 0.5;
    const maxRate = input.landlordRateYuanPerKWh ?? input.fallbackRateRange?.max ?? 0.65;
    const defaultRate = input.landlordRateYuanPerKWh ?? (minRate + maxRate) / 2;

    const bill: BillEstimate = {
      minYuan: round2(energy.minKWh * minRate),
      defaultYuan: round2(energy.defaultKWh * defaultRate),
      maxYuan: round2(energy.maxKWh * maxRate)
    };

    const assumptions = input.landlordRateYuanPerKWh
      ? [`按房东一口价 ${input.landlordRateYuanPerKWh.toFixed(2)} 元/度计算`]
      : [`按全国常见区间电价 ${minRate.toFixed(2)}-${maxRate.toFixed(2)} 元/度估算`];

    assumptions.push(`设备类型: ${device.label}，后台负载系数区间 ${device.loadFactorMin}-${device.loadFactorMax}`);

    return {
      mode: "SIMPLE",
      summary: "简单计算完成",
      energy,
      bill,
      assumptions
    };
  }

  const profile = CITY_TARIFFS[input.city];
  const bill: BillEstimate = {
    minYuan: calcPreciseBillForKWh(energy.minKWh, profile, input.month, input.useTimeOfUse, input.timeDistribution),
    defaultYuan: calcPreciseBillForKWh(energy.defaultKWh, profile, input.month, input.useTimeOfUse, input.timeDistribution),
    maxYuan: calcPreciseBillForKWh(energy.maxKWh, profile, input.month, input.useTimeOfUse, input.timeDistribution)
  };

  const assumptions = [
    `城市规则: ${profile.name}`,
    `设备类型: ${device.label}，后台负载系数区间 ${device.loadFactorMin}-${device.loadFactorMax}`,
    `计费策略: ${input.useTimeOfUse ? "峰谷+阶梯(先分时后阶梯)" : "阶梯"}`
  ];

  if (input.useTimeOfUse) {
    assumptions.push("峰/平/谷时段占比由用户填写或按默认 7/24, 9/24, 8/24 估算");
  }

  return {
    mode: "PRECISE",
    summary: "精计算完成",
    energy,
    bill,
    assumptions
  };
}

