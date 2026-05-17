"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { estimateWithImage } from "@/lib/api";

export function UploadForm() {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");

  const [deviceType, setDeviceType] = useState("AIR_CONDITIONER_INVERTER");
  const [hoursPerDay, setHoursPerDay] = useState("8");
  const [days, setDays] = useState("30");
  const [rate, setRate] = useState("1.5");
  const [file, setFile] = useState<File | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    if (!file) {
      setErr("请先选择图片。");
      return;
    }

    setLoading(true);
    try {
      const usageMode =
        deviceType === "REFRIGERATOR" ? "always_on" : deviceType === "WASHING_MACHINE" ? "cycles" : "hours";
      const fd = new FormData();
      fd.append("image", file, file.name);
      fd.append("device_type", deviceType);
      fd.append("custom_device_name", "");
      fd.append("hours_per_day", hoursPerDay);
      fd.append("days", days);
      fd.append("landlord_rate_yuan_per_kwh", rate);
      fd.append("usage_mode", usageMode);
      fd.append("roi_x", "0.10");
      fd.append("roi_y", "0.14");
      fd.append("roi_w", "0.80");
      fd.append("roi_h", "0.78");
      fd.append("image_source", "file");

      const data = await estimateWithImage(fd);
      router.push(`/result/${encodeURIComponent(data.request_id)}`);
    } catch (error) {
      setErr(error instanceof Error ? error.message : "提交失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="card" onSubmit={onSubmit}>
      <h3>上传识别</h3>
      <div className="grid grid-2">
        <div>
          <label className="label">设备类型</label>
          <select className="select" value={deviceType} onChange={(e) => setDeviceType(e.target.value)}>
            <option value="AIR_CONDITIONER_INVERTER">空调（变频）</option>
            <option value="REFRIGERATOR">冰箱</option>
            <option value="WASHING_MACHINE">洗衣机</option>
            <option value="ELECTRIC_WATER_HEATER">电热水器</option>
            <option value="COOKING_HEATING">厨房电热</option>
            <option value="HAIR_DRYER">吹风机</option>
            <option value="CUSTOM">自定义设备</option>
          </select>
        </div>
        <div>
          <label className="label">图片</label>
          <input className="input" type="file" accept="image/*" onChange={(e) => setFile(e.target.files?.[0] || null)} />
        </div>
        <div>
          <label className="label">hours_per_day</label>
          <input className="input" value={hoursPerDay} onChange={(e) => setHoursPerDay(e.target.value)} />
        </div>
        <div>
          <label className="label">days</label>
          <input className="input" value={days} onChange={(e) => setDays(e.target.value)} />
        </div>
        <div>
          <label className="label">rate</label>
          <input className="input" value={rate} onChange={(e) => setRate(e.target.value)} />
        </div>
      </div>
      <div className="actions" style={{ marginTop: 12 }}>
        <button className="btn btn-main" type="submit" disabled={loading}>
          {loading ? "提交中..." : "开始识别并计算"}
        </button>
      </div>
      {err ? <p className="err">{err}</p> : null}
    </form>
  );
}
