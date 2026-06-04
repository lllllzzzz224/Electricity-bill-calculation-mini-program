import { calculateBill } from "./engine/calculator";

const preciseResult = calculateBill({
  mode: "PRECISE",
  city: "GUANGDONG",
  month: 7,
  useTimeOfUse: true,
  timeDistribution: {
    peakPct: 0.35,
    flatPct: 0.35,
    valleyPct: 0.3
  },
  usage: {
    powerW: 1200,
    hoursPerDay: 8,
    days: 30,
    deviceType: "AIR_CONDITIONER_INVERTER"
  }
});

const simpleResult = calculateBill({
  mode: "SIMPLE",
  landlordRateYuanPerKWh: 1.5,
  usage: {
    powerW: 1200,
    hoursPerDay: 8,
    days: 30,
    deviceType: "AIR_CONDITIONER_INVERTER"
  }
});

console.log("=== 精计算示例 ===");
console.log(JSON.stringify(preciseResult, null, 2));
console.log("\n=== 简单计算示例 ===");
console.log(JSON.stringify(simpleResult, null, 2));

