import Link from "next/link";
import { UploadForm } from "@/components/UploadForm";

export default function UploadPage() {
  return (
    <div>
      <h1>上传页面</h1>
      <p className="muted">该页面只调用 FastAPI 接口，不直连任何 LLM API。</p>
      <div className="actions" style={{ marginBottom: 12 }}>
        <Link href="/" className="btn btn-lite">返回首页</Link>
        <Link href="/ledger" className="btn btn-lite">查看账本</Link>
      </div>
      <UploadForm />
    </div>
  );
}
