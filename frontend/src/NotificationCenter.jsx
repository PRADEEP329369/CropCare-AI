import { useEffect, useState } from "react";
import axios from "axios";
import { Bell, Check, Circle, RefreshCw, Trash2 } from "lucide-react";
import { parseScanTimestamp } from "./dashboardAnalytics.js";

const API = "http://127.0.0.1:8000";

function formatNotificationTime(value) {
  const parsed = new Date(value);
  if (Number.isFinite(parsed.getTime())) return parsed.toLocaleString();
  const legacyDate = parseScanTimestamp(value);
  return legacyDate ? legacyDate.toLocaleString() : value || "Time unavailable";
}

export default function NotificationCenter({ onUnreadCountChange }) {
  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [refreshIndex, setRefreshIndex] = useState(0);

  useEffect(() => {
    let active = true;
    axios
      .get(`${API}/api/notifications`)
      .then((response) => {
        if (!active) return;
        const items = Array.isArray(response.data.notifications)
          ? response.data.notifications
          : [];
        setNotifications(items);
        onUnreadCountChange(Number(response.data.unread_count) || 0);
      })
      .catch((requestError) => {
        if (active) {
          setError(
            requestError.response?.data?.detail ||
              "Unable to load notifications. Check that the backend is running and migrated."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [onUnreadCountChange, refreshIndex]);

  const updateReadState = async (item) => {
    setBusy(true);
    setError("");
    try {
      await axios.patch(
        `${API}/api/notifications/${item.source_type}/${item.source_id}`,
        { is_read: !item.is_read }
      );
      const updated = notifications.map((notification) =>
        notification.id === item.id
          ? { ...notification, is_read: !item.is_read }
          : notification
      );
      setNotifications(updated);
      onUnreadCountChange(updated.filter((notification) => !notification.is_read).length);
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "Unable to update this notification."
      );
    } finally {
      setBusy(false);
    }
  };

  const markAllRead = async () => {
    setBusy(true);
    setError("");
    try {
      await axios.post(`${API}/api/notifications/read-all`);
      setNotifications((current) =>
        current.map((notification) => ({ ...notification, is_read: true }))
      );
      onUnreadCountChange(0);
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "Unable to mark notifications as read."
      );
    } finally {
      setBusy(false);
    }
  };

  const clearAll = async () => {
    setBusy(true);
    setError("");
    try {
      await axios.delete(`${API}/api/notifications`);
      setNotifications([]);
      onUnreadCountChange(0);
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "Unable to clear notifications."
      );
    } finally {
      setBusy(false);
    }
  };

  const unreadCount = notifications.filter((item) => !item.is_read).length;

  return (
    <>
      <section className="page-heading">
        <div className="eyebrow"><span /> ACTIVITY CENTER</div>
        <h1>Notifications <span>({unreadCount} unread)</span></h1>
        <p>
          Notifications are based on saved scan results and care tasks due
          within the next seven days or already overdue.
        </p>
      </section>

      {error && <div className="error-message" role="alert">{error}</div>}

      <section className="panel notification-panel">
        <div className="notification-toolbar">
          <div>
            <h2><Bell size={19} /> Recent activity</h2>
            <p>{notifications.length} current notification{notifications.length === 1 ? "" : "s"}</p>
          </div>
          <div>
            <button
              className="outline-button"
              type="button"
              onClick={() => setRefreshIndex((index) => index + 1)}
              disabled={busy || loading}
            >
              <RefreshCw size={16} /> Refresh
            </button>
            <button
              className="outline-button"
              type="button"
              onClick={markAllRead}
              disabled={busy || unreadCount === 0}
            >
              <Check size={16} /> Mark all read
            </button>
            <button
              className="danger-button"
              type="button"
              onClick={clearAll}
              disabled={busy || notifications.length === 0}
            >
              <Trash2 size={16} /> Clear
            </button>
          </div>
        </div>

        {loading ? (
          <p role="status">Loading notifications…</p>
        ) : notifications.length ? (
          <div className="notification-list" aria-live="polite">
            {notifications.map((item) => (
              <article
                className={`notification-item ${item.is_read ? "is-read" : "is-unread"}`}
                key={item.id}
              >
                <span className="notification-indicator" aria-hidden="true">
                  {item.is_read ? <Check size={15} /> : <Circle size={10} fill="currentColor" />}
                </span>
                <div className="notification-copy">
                  <h3>{item.title}</h3>
                  <p>{item.message}</p>
                  <time>{formatNotificationTime(item.timestamp)}</time>
                </div>
                <button
                  type="button"
                  className="outline-button notification-read-button"
                  onClick={() => updateReadState(item)}
                  disabled={busy}
                >
                  Mark {item.is_read ? "unread" : "read"}
                </button>
              </article>
            ))}
          </div>
        ) : (
          <div className="notification-empty" role="status">
            <Bell size={28} aria-hidden="true" />
            <h3>No current notifications</h3>
            <p>
              New scan records and care tasks due soon will appear here.
            </p>
            <button
              className="outline-button"
              type="button"
              onClick={() => setRefreshIndex((index) => index + 1)}
              disabled={busy || loading}
            >
              <RefreshCw size={15} /> Refresh
            </button>
          </div>
        )}
      </section>
    </>
  );
}
