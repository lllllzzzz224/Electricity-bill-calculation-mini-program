"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { estimateWithImage } from "@/lib/api";

const ROI = { x: 0.1, y: 0.14, w: 0.8, h: 0.78 };

type CaptureMeta = {
  width: number;
  height: number;
  mime: string;
  size: number;
};

function resolveUsageMode(deviceType: string) {
  if (deviceType === "REFRIGERATOR") return "always_on";
  if (deviceType === "WASHING_MACHINE") return "cycles";
  return "hours";
}

function canvasToBlob(canvas: HTMLCanvasElement, type = "image/jpeg", quality = 0.92): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) reject(new Error("拍照失败，未生成图片。"));
      else resolve(blob);
    }, type, quality);
  });
}

export function UploadForm() {
  const router = useRouter();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const previewUrlRef = useRef("");

  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [cameraStatus, setCameraStatus] = useState("可选择相册图片，也可以打开摄像头拍摄铭牌。");
  const [cameraOpen, setCameraOpen] = useState(false);
  const [captureBusy, setCaptureBusy] = useState(false);
  const [capturedBlob, setCapturedBlob] = useState<Blob | null>(null);
  const [captureMeta, setCaptureMeta] = useState<CaptureMeta | null>(null);
  const [capturedPreviewUrl, setCapturedPreviewUrl] = useState("");
  const [captureConfirmed, setCaptureConfirmed] = useState(false);

  const [deviceType, setDeviceType] = useState("AIR_CONDITIONER_INVERTER");
  const [customDeviceName, setCustomDeviceName] = useState("");
  const [hoursPerDay, setHoursPerDay] = useState("8");
  const [days, setDays] = useState("30");
  const [rate, setRate] = useState("1.5");
  const [cycles, setCycles] = useState("");
  const [file, setFile] = useState<File | null>(null);

  const usageMode = resolveUsageMode(deviceType);
  const hasCapturedPhoto = !!capturedBlob;

  function stopCamera() {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCameraOpen(false);
  }

  function clearCapturedPhoto() {
    setCapturedBlob(null);
    setCaptureMeta(null);
    setCaptureConfirmed(false);
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = "";
    }
    setCapturedPreviewUrl("");
  }

  useEffect(() => {
    return () => {
      stopCamera();
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
    };
  }, []);

  async function openCamera() {
    setErr("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setErr("当前浏览器不支持摄像头，请改用相册上传。");
      return;
    }

    try {
      stopCamera();
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" } },
        audio: false
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCameraOpen(true);
      setCaptureConfirmed(false);
      setCameraStatus("请将铭牌放入蓝色框内，尽量保持清晰、少反光。");
    } catch (error) {
      setErr(error instanceof Error ? error.message : "摄像头打开失败，请改用相册上传。");
      stopCamera();
    }
  }

  async function captureFromCamera() {
    setErr("");
    const video = videoRef.current;
    const canvas = canvasRef.current;

    if (!streamRef.current || !video || !canvas || !video.videoWidth || !video.videoHeight) {
      setErr("摄像头尚未准备好，请稍后重试。");
      return;
    }

    setCaptureBusy(true);
    try {
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("无法创建拍照画布。");
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

      const blob = await canvasToBlob(canvas, "image/jpeg", 0.92);
      const nextUrl = URL.createObjectURL(blob);
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = nextUrl;

      setCapturedBlob(blob);
      setCaptureMeta({
        width: canvas.width,
        height: canvas.height,
        mime: "image/jpeg",
        size: blob.size
      });
      setCapturedPreviewUrl(nextUrl);
      setCaptureConfirmed(false);
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      setCameraStatus(`拍照已完成，请确认铭牌是否完整清晰。图片大小约 ${Math.round(blob.size / 1024)}KB。`);
    } catch (error) {
      setErr(error instanceof Error ? error.message : "拍照失败，请重试。");
    } finally {
      setCaptureBusy(false);
    }
  }

  async function retakePhoto() {
    clearCapturedPhoto();
    setCameraStatus("请重新拍照。");
    if (!streamRef.current) {
      await openCamera();
    }
  }

  function confirmCapturedPhoto() {
    if (!capturedBlob) {
      setErr("请先拍照。");
      return;
    }
    setErr("");
    setCaptureConfirmed(true);
    stopCamera();
    setCameraStatus("照片已确认，可补充设备信息后开始识别并计算。");
  }

  function onFileChange(nextFile: File | null) {
    setFile(nextFile);
    clearCapturedPhoto();
    if (nextFile) {
      stopCamera();
      setCameraStatus(`已选择相册图片：${nextFile.name}。`);
    } else {
      setCameraStatus("可选择相册图片，也可以打开摄像头拍摄铭牌。");
    }
  }

  function validateForm(): string {
    const hours = Number(hoursPerDay);
    const dayCount = Number(days);
    const rateValue = Number(rate);
    const cyclesValue = cycles.trim() ? Number(cycles.trim()) : null;

    if (deviceType === "CUSTOM" && !customDeviceName.trim()) return "请填写自定义设备名称。";
    if (!Number.isFinite(hours) || hours <= 0 || hours > 24) return "hours_per_day 需要在 0 到 24 之间。";
    if (!Number.isFinite(dayCount) || dayCount < 1 || dayCount > 31) return "days 需要在 1 到 31 之间。";
    if (!Number.isFinite(rateValue) || rateValue <= 0 || rateValue > 10) return "电价需要在 0 到 10 之间。";
    if (usageMode === "cycles" && cycles.trim() && (!Number.isInteger(cyclesValue) || Number(cyclesValue) <= 0)) {
      return "cycles 必须是正整数。";
    }
    return "";
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErr("");

    if (captureBusy) {
      setErr("拍照处理中，请稍后再提交。");
      return;
    }

    if (capturedBlob && !captureConfirmed) {
      setErr("请先确认使用当前拍照结果。");
      return;
    }

    const imagePayload = capturedBlob || file;
    if (!imagePayload) {
      setErr("请先选择图片或拍照。");
      return;
    }

    const validationError = validateForm();
    if (validationError) {
      setErr(validationError);
      return;
    }

    setLoading(true);
    try {
      const fd = new FormData();
      if (capturedBlob) {
        fd.append("image", capturedBlob, "camera-capture.jpg");
        fd.append("image_source", "camera");
        if (captureMeta) {
          fd.append("capture_width", String(captureMeta.width));
          fd.append("capture_height", String(captureMeta.height));
          fd.append("capture_mime", captureMeta.mime);
          fd.append("capture_size_bytes", String(captureMeta.size));
        }
      } else if (file) {
        fd.append("image", file, file.name);
        fd.append("image_source", "file");
      }

      fd.append("device_type", deviceType);
      fd.append("custom_device_name", customDeviceName.trim());
      fd.append("hours_per_day", hoursPerDay);
      fd.append("days", days);
      fd.append("landlord_rate_yuan_per_kwh", rate);
      fd.append("usage_mode", usageMode);
      if (deviceType === "WASHING_MACHINE" && cycles.trim()) {
        fd.append("cycles", cycles.trim());
      }
      fd.append("roi_x", String(ROI.x));
      fd.append("roi_y", String(ROI.y));
      fd.append("roi_w", String(ROI.w));
      fd.append("roi_h", String(ROI.h));

      const data = await estimateWithImage(fd);
      stopCamera();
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

      <div className="card camera-card">
        <h4>拍照上传</h4>
        <div className="camera-preview-wrap">
          <video
            ref={videoRef}
            className={hasCapturedPhoto ? "camera-preview hidden" : "camera-preview"}
            autoPlay
            playsInline
            muted
          />
          {cameraOpen && !hasCapturedPhoto ? <div className="roi-guide" aria-hidden="true" /> : null}
          {capturedPreviewUrl ? <img className="camera-preview" src={capturedPreviewUrl} alt="拍照预览" /> : null}
        </div>
        <canvas ref={canvasRef} hidden />
        <p className="muted">{cameraStatus}</p>
        <div className="actions">
          <button className="btn btn-lite" type="button" onClick={openCamera} disabled={loading}>
            打开摄像头
          </button>
          <button
            className="btn btn-lite"
            type="button"
            onClick={captureFromCamera}
            disabled={loading || captureBusy || !cameraOpen}
          >
            {captureBusy ? "拍照中..." : "拍照"}
          </button>
          <button
            className="btn btn-lite"
            type="button"
            onClick={confirmCapturedPhoto}
            disabled={loading || !capturedBlob || captureConfirmed}
          >
            {captureConfirmed ? "已确认照片" : "确认使用照片"}
          </button>
          <button className="btn btn-lite" type="button" onClick={retakePhoto} disabled={loading || !capturedBlob}>
            重新拍照
          </button>
        </div>
      </div>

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
          <label className="label">相册图片</label>
          <input
            ref={fileInputRef}
            className="input"
            type="file"
            accept="image/*"
            capture="environment"
            onChange={(e) => onFileChange(e.target.files?.[0] || null)}
          />
        </div>

        {deviceType === "CUSTOM" ? (
          <div>
            <label className="label">custom_device_name</label>
            <input
              className="input"
              value={customDeviceName}
              onChange={(e) => setCustomDeviceName(e.target.value)}
              placeholder="例如：台式电脑"
            />
          </div>
        ) : null}

        {usageMode !== "cycles" ? (
          <div>
            <label className="label">hours_per_day</label>
            <input
              className="input"
              value={hoursPerDay}
              onChange={(e) => setHoursPerDay(e.target.value)}
              inputMode="decimal"
            />
            {usageMode === "always_on" ? (
              <p className="muted">冰箱按 always_on 提交，后端不依赖每日小时数计算。</p>
            ) : null}
          </div>
        ) : (
          <div>
            <label className="label">cycles</label>
            <input
              className="input"
              value={cycles}
              onChange={(e) => setCycles(e.target.value)}
              inputMode="numeric"
              placeholder="可留空，让结果页触发补充输入"
            />
          </div>
        )}

        <div>
          <label className="label">days</label>
          <input className="input" value={days} onChange={(e) => setDays(e.target.value)} inputMode="numeric" />
        </div>

        <div>
          <label className="label">rate</label>
          <input className="input" value={rate} onChange={(e) => setRate(e.target.value)} inputMode="decimal" />
        </div>
      </div>

      <div className="actions" style={{ marginTop: 12 }}>
        <button className="btn btn-main" type="submit" disabled={loading || captureBusy}>
          {loading ? "提交中..." : "开始识别并计算"}
        </button>
      </div>
      {err ? <p className="err">{err}</p> : null}
    </form>
  );
}
