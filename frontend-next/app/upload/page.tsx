import { UploadForm } from "@/components/UploadForm";

export default function UploadPage() {
  return (
    <div>
      <section className="card">
        <div className="actions" style={{ justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <h1 style={{ margin: 0 }}>拍照识别</h1>
            <p className="muted" style={{ margin: "6px 0 0" }}>
              拍铭牌、上传图片或手动填写，完成后进入结果页。
            </p>
          </div>
          <div className="wattson-avatar">W</div>
        </div>
      </section>

      <section className="card">
        <b>Wattson 提示</b>
        <p className="muted">尽量正对铭牌拍摄，避免反光和遮挡，识别会更稳定。</p>
      </section>

      <UploadForm />
    </div>
  );
}
