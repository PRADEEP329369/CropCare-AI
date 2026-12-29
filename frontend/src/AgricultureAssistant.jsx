import { useState } from "react";
import axios from "axios";
import { Bot, LoaderCircle, Send, UserRound } from "lucide-react";

const API = "http://127.0.0.1:8000";

export default function AgricultureAssistant({ history, initialQuestion = "" }) {
  const [question, setQuestion] = useState(initialQuestion);
  const [scanId, setScanId] = useState("");
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const submitQuestion = async (event) => {
    event.preventDefault();
    const text = question.trim();
    if (!text || loading) return;

    setMessages((current) => [
      ...current,
      { id: `${Date.now()}-user`, role: "user", text }
    ]);
    setQuestion("");
    setError("");
    setLoading(true);
    try {
      const response = await axios.post(`${API}/api/agriculture-assistant`, {
        question: text,
        scan_id: scanId ? Number(scanId) : null
      });
      setMessages((current) => [
        ...current,
        {
          id: `${Date.now()}-assistant`,
          role: "assistant",
          text: response.data.answer,
          sources: response.data.sources || [],
          disclaimer: response.data.disclaimer
        }
      ]);
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          "The offline knowledge service could not answer right now."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <section className="page-heading">
        <div className="eyebrow"><span /> CROPCARE KNOWLEDGE</div>
        <h1>Agriculture <span>Assistant</span></h1>
        <p>Ask about recorded scans or the disease information currently in CropCare AI.</p>
      </section>

      <div className="assistant-mode-note" role="note">
        <strong>Limited offline knowledge mode</strong>
        <span>
          This is not an LLM or a general-purpose AI. Answers use the saved
          scan history and disease catalog only; no external AI service is
          configured.
        </span>
      </div>

      <section className="panel assistant-panel">
        <label className="assistant-scan-context">
          Optional scan context
          <select
            className="plant-input"
            value={scanId}
            onChange={(event) => setScanId(event.target.value)}
          >
            <option value="">Ask about the disease catalog</option>
            {(Array.isArray(history) ? history : []).map((scan) => (
              <option value={scan.id} key={scan.id}>
                Scan #{scan.id} — {scan.crop || "Unknown crop"} ·{" "}
                {scan.disease || "Unknown condition"}
              </option>
            ))}
          </select>
        </label>

        <div className="assistant-messages" aria-live="polite">
          {messages.length ? (
            messages.map((message) => (
              <article
                className={`assistant-message assistant-message-${message.role}`}
                key={message.id}
              >
                <span className="assistant-message-icon" aria-hidden="true">
                  {message.role === "user" ? <UserRound size={17} /> : <Bot size={17} />}
                </span>
                <div>
                  <strong>{message.role === "user" ? "You" : "CropCare offline catalog"}</strong>
                  <p>{message.text}</p>
                  {message.sources?.length > 0 && (
                    <small>Sources: {message.sources.join(", ")}</small>
                  )}
                  {message.disclaimer && <small>{message.disclaimer}</small>}
                </div>
              </article>
            ))
          ) : (
            <div className="assistant-empty">
              <Bot size={28} aria-hidden="true" />
              <p>
                Ask about a disease that appears in the catalog, or select a
                saved scan to see its recorded classification and available
                information.
              </p>
            </div>
          )}
          {loading && (
            <p className="assistant-loading" role="status">
              <LoaderCircle className="spin" size={17} /> Checking saved knowledge…
            </p>
          )}
        </div>

        {error && <p className="error-message" role="alert">{error}</p>}
        <form className="assistant-form" onSubmit={submitQuestion}>
          <label htmlFor="assistant-question">Your question</label>
          <div>
            <input
              id="assistant-question"
              className="plant-input"
              maxLength={1000}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="For example: What symptoms are listed for Early blight?"
              disabled={loading}
            />
            <button
              className="primary-button"
              type="submit"
              disabled={loading || !question.trim()}
              aria-label="Send question"
            >
              <Send size={17} /> Ask
            </button>
          </div>
        </form>
      </section>
    </>
  );
}
