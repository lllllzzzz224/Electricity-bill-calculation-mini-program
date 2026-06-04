import { CityCode, CityTariffProfile } from "../types";

export const CITY_TARIFFS: Record<CityCode, CityTariffProfile> = {
  BEIJING: {
    city: "BEIJING",
    name: "北京",
    baseRateYuanPerKWh: 0.4883,
    defaultMonthlyTiers: [
      { upToKWh: 240, adderYuanPerKWh: 0 },
      { upToKWh: 400, adderYuanPerKWh: 0.05 },
      { upToKWh: null, adderYuanPerKWh: 0.3 }
    ]
  },
  GUANGDONG: {
    city: "GUANGDONG",
    name: "广东(不含深圳)",
    baseRateYuanPerKWh: 0.61,
    defaultMonthlyTiers: [
      { upToKWh: 200, adderYuanPerKWh: 0 },
      { upToKWh: 400, adderYuanPerKWh: 0.05 },
      { upToKWh: null, adderYuanPerKWh: 0.3 }
    ],
    seasonalTierOverrides: [
      {
        months: [5, 6, 7, 8, 9, 10],
        tiers: [
          { upToKWh: 260, adderYuanPerKWh: 0 },
          { upToKWh: 600, adderYuanPerKWh: 0.05 },
          { upToKWh: null, adderYuanPerKWh: 0.3 }
        ]
      }
    ],
    timeOfUse: {
      optional: true,
      peakMultiplier: 1.7,
      flatMultiplier: 1,
      valleyMultiplier: 0.38
    }
  },
  SHANGHAI: {
    city: "SHANGHAI",
    name: "上海",
    baseRateYuanPerKWh: 0.617,
    defaultMonthlyTiers: [
      { upToKWh: 260, adderYuanPerKWh: 0 },
      { upToKWh: 400, adderYuanPerKWh: 0.05 },
      { upToKWh: null, adderYuanPerKWh: 0.3 }
    ],
    timeOfUse: {
      optional: true,
      peakMultiplier: 1,
      flatMultiplier: 1,
      valleyMultiplier: 0.307 / 0.617
    }
  },
  WUHAN: {
    city: "WUHAN",
    name: "武汉",
    baseRateYuanPerKWh: 0.558,
    defaultMonthlyTiers: [
      { upToKWh: 180, adderYuanPerKWh: 0 },
      { upToKWh: 400, adderYuanPerKWh: 0.05 },
      { upToKWh: null, adderYuanPerKWh: 0.3 }
    ]
  },
  CHANGSHA: {
    city: "CHANGSHA",
    name: "长沙",
    baseRateYuanPerKWh: 0.588,
    defaultMonthlyTiers: [
      { upToKWh: 200, adderYuanPerKWh: 0 },
      { upToKWh: 350, adderYuanPerKWh: 0.05 },
      { upToKWh: null, adderYuanPerKWh: 0.3 }
    ],
    seasonalTierOverrides: [
      {
        months: [1, 2, 6, 7, 8, 12],
        tiers: [
          { upToKWh: 200, adderYuanPerKWh: 0 },
          { upToKWh: 450, adderYuanPerKWh: 0.05 },
          { upToKWh: null, adderYuanPerKWh: 0.3 }
        ]
      }
    ]
  }
};

