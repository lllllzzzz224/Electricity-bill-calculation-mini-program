import { spawn } from "child_process";
import path from "path";

export interface OcrResult {
  engine: "paddleocr" | "mock";
  text: string;
  logs: string[];
}

export interface ParsedPower {
  powerW: number;
  source: "power_kw" | "power_w" | "daily_kwh";
  rawMatch: string;
}

function parsePaddleJson(stdoutText: string): { ok: boolean; lines?: string[]; error?: string } {
  try {
    return JSON.parse(stdoutText);
  } catch {
    return { ok: false, error: "无法解析 OCR JSON 输出" };
  }
}

export async function runPaddleOcr(imagePath: string): Promise<OcrResult> {
  const mockText = process.env.PADDLE_OCR_MOCK_TEXT;
  if (mockText && mockText.trim()) {
    return {
      engine: "mock",
      text: mockText.trim(),
      logs: ["PADDLE_OCR_MOCK_TEXT 命中，跳过真实 OCR"]
    };
  }

  const scriptPath = path.resolve(process.cwd(), "scripts", "paddle_ocr_runner.py");
  const output = await new Promise<{ code: number | null; stdout: string; stderr: string }>((resolve) => {
    const child = spawn("python", [scriptPath, imagePath], { stdio: ["ignore", "pipe", "pipe"] });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (buf) => {
      stdout += String(buf);
    });
    child.stderr.on("data", (buf) => {
      stderr += String(buf);
    });
    child.on("close", (code) => resolve({ code, stdout, stderr }));
  });

  const parsed = parsePaddleJson(output.stdout.trim());
  if (!parsed.ok || !parsed.lines) {
    const reason = parsed.error ?? output.stderr ?? "PaddleOCR 运行失败";
    throw new Error(reason);
  }

  return {
    engine: "paddleocr",
    text: parsed.lines.join("\n"),
    logs: [`python exit code: ${output.code ?? -1}`]
  };
}

export function parsePowerFromText(text: string): ParsedPower | null {
  const kwMatch = text.match(/(\d+(?:\.\d+)?)\s*(kW|KW|kw)/);
  if (kwMatch) {
    const powerW = Number(kwMatch[1]) * 1000;
    if (Number.isFinite(powerW) && powerW > 0) {
      return { powerW, source: "power_kw", rawMatch: kwMatch[0] };
    }
  }

  const wMatch = text.match(/(\d+(?:\.\d+)?)\s*(W|w)/);
  if (wMatch) {
    const powerW = Number(wMatch[1]);
    if (Number.isFinite(powerW) && powerW > 0) {
      return { powerW, source: "power_w", rawMatch: wMatch[0] };
    }
  }

  const kwhDailyMatch = text.match(/(\d+(?:\.\d+)?)\s*(kWh\/24h|kWh\/d|kwh\/24h|kwh\/d)/);
  if (kwhDailyMatch) {
    const kwhPerDay = Number(kwhDailyMatch[1]);
    const powerW = (kwhPerDay * 1000) / 24;
    if (Number.isFinite(powerW) && powerW > 0) {
      return { powerW, source: "daily_kwh", rawMatch: kwhDailyMatch[0] };
    }
  }

  return null;
}

