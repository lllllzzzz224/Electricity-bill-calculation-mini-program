"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { getLedgerDevices } from "@/lib/api";
import { formatKwh, formatYuan, ledgerDeviceLabel } from "@/lib/display";
import type { LedgerItem, LedgerListResponse } from "@/types/api";

const HERO_IMAGE = "/wattson/01_hero/home_hero_banner.png";
const CARD_IMAGES = {
  meter: "/wattson/01_hero/take_meter_photo_card.png",
  ocr: "/wattson/01_hero/ocr_recognition_card.png",
  analysis: "/wattson/01_hero/anomaly_analysis_card.png",
  wattsonBanner: "/wattson/01_hero/wattson_capabilities_banner.png"
};

function latestStatusText(item: LedgerItem | undefined): string {
  if (!item) return "暂无识别记录";
  if (item.fallback_required || item.diagnosis_mode === "fallback" || item.diagnosis_mode === "needs_user_input") return "建议核对";
  if (item.diagnosis_mode === "needs_review" || item.needs_user_input || item.confidence == null || item.confidence < 0.75) return "建议复核";
  if (typeof item.monthly_yuan !== "number" || typeof item.monthly_kwh !== "number") return "待补充参数";
  return "未发现异常";
}

function ImageFallback({ text }: { text: string }) {
  return <div className="home-img-fallback">{text}</div>;
}

function ClickableImageCard({ href, src, alt, fallbackText }: { href: string; src: string; alt: string; fallbackText: string }) {
  const [failed, setFailed] = useState(false);
  return (
    <Link href={href} className="home-image-card" aria-label={alt}>
      {failed ? (
        <ImageFallback text={fallbackText} />
      ) : (
        <div className="home-image-card-media">
          <Image src={src} alt={alt} fill className="home-image-card-img" onError={() => setFailed(true)} sizes="(max-width: 460px) 33vw, 140px" />
        </div>
      )}
    </Link>
  );
}

export default function HomePage() {
  const [data, setData] = useState<LedgerListResponse | null>(null);
  const [err, setErr] = useState("");
  const [heroFailed, setHeroFailed] = useState(false);
  const [wattsonBannerFailed, setWattsonBannerFailed] = useState(false);

  useEffect(() => {
    getLedgerDevices()
      .then(setData)
      .catch((e) => setErr(e instanceof Error ? e.message : "首页加载失败"));
  }, []);

  const view = useMemo(() => {
    const devices = data?.devices || [];
    const summary = data?.summary;
    const top = [...devices].sort((a, b) => Number(b.monthly_yuan || 0) - Number(a.monthly_yuan || 0))[0];
    const latest = devices.length > 0 ? devices[devices.length - 1] : undefined;
    return {
      hasDevices: devices.length > 0,
      monthBill: formatYuan(summary?.total_monthly_yuan),
      suspiciousName: top ? ledgerDeviceLabel(top) : "暂无设备",
      suspiciousCost: top ? formatYuan(top.monthly_yuan) : "-",
      latestItem: latest,
      latestName: latest ? ledgerDeviceLabel(latest) : "暂无分析记录",
      latestStatus: latestStatusText(latest)
    };
  }, [data]);

  return (
    <div className="home-wrap">
      <section className="home-hero home-hero-image">
        {heroFailed ? (
          <ImageFallback text="电费侦探首页主视觉加载失败" />
        ) : (
          <Image
            src={HERO_IMAGE}
            alt="电费侦探首页主视觉"
            width={1200}
            height={700}
            className="home-hero-banner-img"
            onError={() => setHeroFailed(true)}
            priority
          />
        )}
      </section>

      <section className="home-entry-grid home-entry-grid-images">
        <ClickableImageCard href="/upload" src={CARD_IMAGES.meter} alt="拍照入口" fallbackText="拍电器 · 去拍摄" />
        <ClickableImageCard href="/upload" src={CARD_IMAGES.ocr} alt="OCR识别入口" fallbackText="OCR识别 · 去识别" />
        <ClickableImageCard href="/ask" src={CARD_IMAGES.analysis} alt="异常分析入口" fallbackText="异常分析 · 去分析" />
      </section>

      <section className="card wattson-card-image">
        <Link href="/ask" className="wattson-banner-link" aria-label="进入问侦探">
          {wattsonBannerFailed ? (
            <ImageFallback text="电费侦探 Wattson · 去问侦探" />
          ) : (
            <Image
              src={CARD_IMAGES.wattsonBanner}
              alt="电费侦探 Wattson 能力卡"
              width={1200}
              height={360}
              className="wattson-banner-img"
              onError={() => setWattsonBannerFailed(true)}
            />
          )}
        </Link>
      </section>

      <section className="card recent-card">
        <div className="recent-head">
          <h3>最近分析</h3>
          <Link href="/ledger">全部记录</Link>
        </div>
        {err ? <p className="err">{err}</p> : null}
        {view.hasDevices && view.latestItem ? (
          <div className="recent-item">
            <div className="recent-meta">
              <b>{view.latestName}</b>
              <p>状态：{view.latestStatus}</p>
              <p>{view.latestStatus === "未发现异常" ? "结果可继续保存到账本" : "建议补拍或补充参数后再核对"}</p>
            </div>
            <div className="recent-value">
              <strong>{formatYuan(view.latestItem.monthly_yuan)}</strong>
              <span>本月预估电费</span>
            </div>
          </div>
        ) : (
          <div className="recent-empty">
            <b>暂无分析记录</b>
            <p>先拍一个电器，Wattson 会帮你估算电费</p>
            <Link href="/upload" className="btn btn-lite">去拍摄</Link>
          </div>
        )}
      </section>

      <section className="card home-overview">
        <p>本月预估电费 <b>{view.monthBill}</b></p>
        <p>最可疑设备 <b>{view.suspiciousName}</b> · <b>{view.suspiciousCost}</b>/月</p>
        {view.latestItem ? <p>最近月耗电 <b>{formatKwh(view.latestItem.monthly_kwh)}</b></p> : null}
      </section>

      <section className="tips-strip">
        <div>💡 小贴士：夜间用电过高可能存在异常哦~</div>
        <Link href="/ask">去看看</Link>
      </section>
    </div>
  );
}
