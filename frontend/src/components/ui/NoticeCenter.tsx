import { useEffect, useState } from 'react';
import { CheckCircle2, CircleAlert, TriangleAlert } from 'lucide-react';
import { Link } from 'react-router';

import { noticeEvent, type Notice } from './notifications';

export function NoticeCenter() {
  const [notice, setNotice] = useState<Notice | null>(null);
  const [offline, setOffline] = useState(() => !navigator.onLine);
  useEffect(() => {
    const receive = (event: Event) => setNotice((event as CustomEvent<Notice>).detail);
    const connection = () => setOffline(!navigator.onLine);
    window.addEventListener(noticeEvent, receive);
    window.addEventListener('online', connection);
    window.addEventListener('offline', connection);
    return () => {
      window.removeEventListener(noticeEvent, receive);
      window.removeEventListener('online', connection);
      window.removeEventListener('offline', connection);
    };
  }, []);
  useEffect(() => {
    if (notice?.tone !== 'success' || notice.to) return;
    const timer = window.setTimeout(() => setNotice(null), 4500);
    return () => window.clearTimeout(timer);
  }, [notice]);
  const Icon =
    notice?.tone === 'success'
      ? CheckCircle2
      : notice?.tone === 'error'
        ? CircleAlert
        : TriangleAlert;

  return (
    <div className="arca-notices" aria-label="Notifications">
      {offline && (
        <p className="arca-notice" data-tone="warning" role="status">
          Offline. Reconnect to load or refresh library data.
        </p>
      )}
      {notice && (
        <div className="arca-notice" data-tone={notice.tone}>
          <span role={notice.tone === 'error' ? 'alert' : 'status'}>
            <Icon size={18} aria-hidden="true" /> {notice.message}
          </span>
          {notice.to && (
            <Link to={notice.to} onClick={() => setNotice(null)}>
              Open Workshop
            </Link>
          )}
          <button type="button" onClick={() => setNotice(null)} aria-label="Dismiss notification">
            ×
          </button>
        </div>
      )}
    </div>
  );
}
