import express, { Request, Response } from "express";
import fs from "fs";
import path from "path";
import multer from "multer";
import { calculateBill } from "../engine/calculator";
import { DeviceType } from "../types";
import { parsePowerFromText, runPaddleOcr } from "./ocr";

type StoredResult = {
  id: string;
  createdAt: string;
  powerW: number;
  ocrText: string;
  ocrMatch: string;
  ocrSource: string;
  input: {
    hoursPerDay: number;
    days: number;
    deviceType: DeviceType;
    landlordRateYuanPerKWh: number;
  };
  result: ReturnType<typeof calculateBill>;
};

const uploadDir = path.resolve(process.cwd(), "tmp_uploads");
const staticDir = path.resolve(process.cwd(), "prototype");
fs.mkdirSync(uploadDir, { recursive: true });

const upload = multer({ dest: uploadDir });
const app = express();
app.use(express.json());
app.use("/prototype", express.static(staticDir));

const cache = new Map<string, StoredResult>();

function toNumber(value: unknown, fallback: number): number {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}

function toDeviceType(value: unknown): DeviceType {
  const v = String(value ?? "CUSTOM") as DeviceType;
  const allowed: DeviceType[] = [
    "AIR_CONDITIONER_INVERTER",
    "REFRIGERATOR",
    "ELECTRIC_WATER_HEATER",
    "WASHING_MACHINE",
    "COOKING_HEATING",
    "HAIR_DRYER",
    "CUSTOM"
  ];
  return allowed.includes(v) ? v : "CUSTOM";
}

app.get("/api/health", (_req: Request, res: Response) => {
  res.json({ ok: true, service: "prototype-server" });
});

app.post("/api/prototype/upload", upload.single("image"), async (req: Request, res: Response) => {
  if (!req.file) {
    return res.status(400).json({ ok: false, message: "缺少上传图片字段 image" });
  }

  try {
    const hoursPerDay = toNumber(req.body.hoursPerDay, 8);
    const days = toNumber(req.body.days, 30);
    const landlordRateYuanPerKWh = toNumber(req.body.landlordRateYuanPerKWh, 1.5);
    const deviceType = toDeviceType(req.body.deviceType);

    const ocr = await runPaddleOcr(req.file.path);
    const parsedPower = parsePowerFromText(ocr.text);
    if (!parsedPower) {
      return res.status(422).json({
        ok: false,
        message: "OCR 已返回文本，但未解析出功率/日耗电量数值",
        ocrText: ocr.text
      });
    }

    const result = calculateBill({
      mode: "SIMPLE",
      landlordRateYuanPerKWh,
      usage: {
        powerW: parsedPower.powerW,
        hoursPerDay,
        days,
        deviceType
      }
    });

    const id = `${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
    const stored: StoredResult = {
      id,
      createdAt: new Date().toISOString(),
      powerW: parsedPower.powerW,
      ocrText: ocr.text,
      ocrMatch: parsedPower.rawMatch,
      ocrSource: parsedPower.source,
      input: { hoursPerDay, days, deviceType, landlordRateYuanPerKWh },
      result
    };
    cache.set(id, stored);

    console.log("[prototype] OCR success", {
      id,
      powerW: parsedPower.powerW,
      ocrSource: parsedPower.source,
      ocrMatch: parsedPower.rawMatch
    });

    return res.json({
      ok: true,
      id,
      powerW: parsedPower.powerW,
      ocrSource: parsedPower.source,
      resultSummary: result.summary
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "未知错误";
    console.error("[prototype] upload failed", message);
    return res.status(500).json({
      ok: false,
      message,
      hint: "请确认已安装 python 与 paddleocr，或设置环境变量 PADDLE_OCR_MOCK_TEXT 用于链路测试"
    });
  } finally {
    fs.unlink(req.file.path, () => undefined);
  }
});

app.get("/api/prototype/result/:id", (req: Request, res: Response) => {
  const id = Array.isArray(req.params.id) ? req.params.id[0] : req.params.id;
  const item = cache.get(id);
  if (!item) {
    return res.status(404).json({ ok: false, message: "结果不存在或已过期" });
  }
  return res.json({ ok: true, data: item });
});

app.get("/", (_req: Request, res: Response) => {
  res.redirect("/prototype/upload.html");
});

const port = Number(process.env.PORT ?? 8787);
app.listen(port, () => {
  console.log(`[prototype] server listening on http://localhost:${port}`);
});
