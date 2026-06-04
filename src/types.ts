export type CityCode = "BEIJING" | "GUANGDONG" | "SHANGHAI" | "WUHAN" | "CHANGSHA";

export type DeviceType =
  | "AIR_CONDITIONER_INVERTER"
  | "REFRIGERATOR"
  | "ELECTRIC_WATER_HEATER"
  | "WASHING_MACHINE"
  | "COOKING_HEATING"
  | "HAIR_DRYER"
  | "CUSTOM";

export type BillingMode = "PRECISE" | "SIMPLE";

export interface DeviceProfile {
  type: DeviceType;
  label: string;
  loadFactorMin: number;
  loadFactorDefault: number;
  loadFactorMax: number;
}

export interface TierRule {
  upToKWh: number | null;
  adderYuanPerKWh: number;
}

export interface SeasonalTierRule {
  months: number[];
  tiers: TierRule[];
}

export interface TimeOfUseRule {
  optional: boolean;
  peakMultiplier: number;
  flatMultiplier: number;
  valleyMultiplier: number;
}

export interface CityTariffProfile {
  city: CityCode;
  name: string;
  baseRateYuanPerKWh: number;
  defaultMonthlyTiers: TierRule[];
  seasonalTierOverrides?: SeasonalTierRule[];
  timeOfUse?: TimeOfUseRule;
}

export interface UsageInput {
  powerW: number;
  hoursPerDay: number;
  days: number;
  deviceType: DeviceType;
}

export interface TimeDistribution {
  peakPct: number;
  flatPct: number;
  valleyPct: number;
}

export interface PreciseBillingInput {
  mode: "PRECISE";
  city: CityCode;
  usage: UsageInput;
  month: number;
  useTimeOfUse: boolean;
  timeDistribution?: TimeDistribution;
}

export interface SimpleBillingInput {
  mode: "SIMPLE";
  usage: UsageInput;
  landlordRateYuanPerKWh?: number;
  fallbackRateRange?: {
    min: number;
    max: number;
  };
}

export type BillingInput = PreciseBillingInput | SimpleBillingInput;

export interface EstimatedEnergy {
  minKWh: number;
  defaultKWh: number;
  maxKWh: number;
}

export interface BillEstimate {
  minYuan: number;
  defaultYuan: number;
  maxYuan: number;
}

export interface BillingResult {
  mode: BillingMode;
  summary: string;
  energy: EstimatedEnergy;
  bill: BillEstimate;
  assumptions: string[];
}

