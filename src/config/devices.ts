import { DeviceProfile, DeviceType } from "../types";

export const DEVICE_PROFILES: Record<DeviceType, DeviceProfile> = {
  AIR_CONDITIONER_INVERTER: {
    type: "AIR_CONDITIONER_INVERTER",
    label: "空调(变频)",
    loadFactorMin: 0.35,
    loadFactorDefault: 0.55,
    loadFactorMax: 0.75
  },
  REFRIGERATOR: {
    type: "REFRIGERATOR",
    label: "冰箱",
    loadFactorMin: 0.2,
    loadFactorDefault: 0.3,
    loadFactorMax: 0.45
  },
  ELECTRIC_WATER_HEATER: {
    type: "ELECTRIC_WATER_HEATER",
    label: "电热水器",
    loadFactorMin: 0.85,
    loadFactorDefault: 0.95,
    loadFactorMax: 1
  },
  WASHING_MACHINE: {
    type: "WASHING_MACHINE",
    label: "洗衣机",
    loadFactorMin: 0.15,
    loadFactorDefault: 0.25,
    loadFactorMax: 0.35
  },
  COOKING_HEATING: {
    type: "COOKING_HEATING",
    label: "电磁炉/电饭煲/电暖器",
    loadFactorMin: 0.7,
    loadFactorDefault: 0.85,
    loadFactorMax: 1
  },
  HAIR_DRYER: {
    type: "HAIR_DRYER",
    label: "吹风机",
    loadFactorMin: 0.9,
    loadFactorDefault: 0.95,
    loadFactorMax: 1
  },
  CUSTOM: {
    type: "CUSTOM",
    label: "自定义设备",
    loadFactorMin: 0.4,
    loadFactorDefault: 0.7,
    loadFactorMax: 1
  }
};

