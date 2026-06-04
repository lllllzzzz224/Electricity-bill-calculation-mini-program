export default function MePage() {
  return (
    <div>
      <section className="card">
        <h1 style={{ marginTop: 0 }}>我的</h1>
        <p className="muted">这里先保留为轻量占位，后续逐步接入配置与历史能力。</p>
      </section>

      <section className="card">
        <h3 style={{ marginTop: 0 }}>即将支持</h3>
        <div className="grid">
          <div className="card">电价设置</div>
          <div className="card">城市设置</div>
          <div className="card">房屋类型</div>
          <div className="card">历史记录</div>
          <div className="card">导出报告</div>
        </div>
      </section>
    </div>
  );
}
