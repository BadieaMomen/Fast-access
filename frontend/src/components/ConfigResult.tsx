import { QRCodeSVG } from "qrcode.react";
import { useState, type ReactNode } from "react";
import { tunnelFileName } from "../format";

/**
 * Shows a freshly provisioned WireGuard config: QR code for the phone,
 * .conf download for desktop, and a one-time warning. The config holds the
 * client's private key; it exists only in this component's memory and is
 * gone once the dialog closes (the server never stored it).
 */
export function ConfigResult({ username, config, connectAction }: {
  username: string;
  config: string;
  connectAction?: ReactNode;
}) {
  const [copied, setCopied] = useState(false);
  const fileName = tunnelFileName(username);

  const download = () => {
    const url = URL.createObjectURL(new Blob([config], { type: "text/plain" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = fileName;
    a.click();
    URL.revokeObjectURL(url);
  };

  const copy = async () => {
    await navigator.clipboard.writeText(config);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="config-result">
      <div className="banner banner-warn">
        <strong>هذا الإعداد يظهر مرة واحدة فقط.</strong> يحتوي المفتاح الخاص للعميل، والسيرفر لا يحتفظ بنسخة
        منه. امسح الرمز أو حمّل الملف الآن؛ إذا أُغلقت النافذة يجب إنشاء عميل جديد.
      </div>

      <div className="config-grid">
        <div className="qr-box">
          {/* White quiet zone is required for phone cameras to read it. */}
          <QRCodeSVG value={config} size={248} level="M" marginSize={4} bgColor="#ffffff" fgColor="#000000" />
          <p className="muted small">تطبيق WireGuard ← ＋ ← Scan from QR code</p>
        </div>
        <div className="config-side">
          <pre className="config-text" dir="ltr">{config}</pre>
          <div className="row gap">
            <button className="btn btn-primary" onClick={download}>تحميل {fileName}</button>
            <button className="btn" onClick={copy}>{copied ? "تم النسخ ✓" : "نسخ النص"}</button>
          </div>
        </div>
      </div>

      {connectAction && (
        <div className="banner banner-info">
          <span>
            الـ peer <strong>لا يُضاف إلى wg0</strong> حتى يتم الاتصال. فعّله الآن ليعمل النفق مباشرة بعد مسح الرمز:
          </span>
          {connectAction}
        </div>
      )}
    </div>
  );
}
