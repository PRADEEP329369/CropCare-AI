import { useEffect, useState } from "react";
import axios from "axios";
import { CheckCircle2, Save, Settings2, UserRound } from "lucide-react";

const API = "http://127.0.0.1:8000";
const DEFAULT_SETTINGS = {
  display_name: "CropCare AI",
  preferred_crop: "",
  location_preference: "",
  notifications_enabled: true,
  scan_notifications: true,
  care_reminders: true
};

export default function UserSettings() {
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    let active = true;
    axios
      .get(`${API}/api/settings`)
      .then((response) => {
        if (active) {
          setSettings({ ...DEFAULT_SETTINGS, ...response.data });
        }
      })
      .catch((requestError) => {
        if (active) {
          setError(
            requestError.response?.data?.detail ||
              "Unable to load settings. Check that the backend is running and migrated."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const updateText = (key, value) =>
    setSettings((current) => ({ ...current, [key]: value }));

  const saveSettings = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    setMessage("");
    try {
      const response = await axios.put(`${API}/api/settings`, settings);
      setSettings({ ...DEFAULT_SETTINGS, ...response.data });
      setMessage("Settings saved on this CropCare AI installation.");
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "Unable to save these settings."
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <section className="page-heading">
        <div className="eyebrow"><span /> APPLICATION PREFERENCES</div>
        <h1>Profile & <span>Settings</span></h1>
        <p>These preferences are saved locally for this application installation.</p>
      </section>

      <div className="settings-account-note" role="note">
        <UserRound size={20} aria-hidden="true" />
        <p>
          CropCare AI does not have user accounts or authentication. This
          profile is a local display preference, not a secure identity or login.
        </p>
      </div>

      {error && <div className="error-message" role="alert">{error}</div>}
      {message && (
        <div className="quality-message quality-good" role="status">
          <CheckCircle2 size={16} /> {message}
        </div>
      )}

      <section className="panel settings-panel">
        {loading ? (
          <p role="status">Loading saved settings…</p>
        ) : (
          <form onSubmit={saveSettings}>
            <section>
              <h2><UserRound size={18} /> Local profile</h2>
              <label>
                Display name
                <input
                  className="plant-input"
                  value={settings.display_name}
                  maxLength={80}
                  onChange={(event) => updateText("display_name", event.target.value)}
                  required
                />
              </label>
              <label>
                Preferred crop
                <input
                  className="plant-input"
                  value={settings.preferred_crop}
                  maxLength={100}
                  onChange={(event) => updateText("preferred_crop", event.target.value)}
                  placeholder="Optional"
                />
              </label>
              <label>
                Location preference
                <input
                  className="plant-input"
                  value={settings.location_preference}
                  maxLength={120}
                  onChange={(event) => updateText("location_preference", event.target.value)}
                  placeholder="Optional region name, not coordinates"
                />
              </label>
              <p className="settings-helper">
                Location preference is a text label only. Weather requests
                still require separate approximate coordinates and consent.
              </p>
            </section>

            <section>
              <h2><Settings2 size={18} /> Application settings</h2>
              <div className="settings-theme-note">
                Theme: CropCare green (the only theme currently supported).
              </div>
              <label className="settings-toggle">
                <input
                  type="checkbox"
                  checked={settings.notifications_enabled}
                  onChange={(event) =>
                    setSettings((current) => ({
                      ...current,
                      notifications_enabled: event.target.checked
                    }))
                  }
                />
                Enable notifications
              </label>
              <label className="settings-toggle">
                <input
                  type="checkbox"
                  checked={settings.scan_notifications}
                  disabled={!settings.notifications_enabled}
                  onChange={(event) =>
                    setSettings((current) => ({
                      ...current,
                      scan_notifications: event.target.checked
                    }))
                  }
                />
                Scan result notifications
              </label>
              <label className="settings-toggle">
                <input
                  type="checkbox"
                  checked={settings.care_reminders}
                  disabled={!settings.notifications_enabled}
                  onChange={(event) =>
                    setSettings((current) => ({
                      ...current,
                      care_reminders: event.target.checked
                    }))
                  }
                />
                Crop care task reminders
              </label>
            </section>

            <button className="primary-button" type="submit" disabled={saving}>
              <Save size={17} /> {saving ? "Saving…" : "Save settings"}
            </button>
          </form>
        )}
      </section>
    </>
  );
}
