const escapeHtml = (value) =>
  String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");

const valueOrUnavailable = (value, fallback) =>
  typeof value === "string" && value.trim()
    ? escapeHtml(value)
    : escapeHtml(fallback);

function renderRecommendations(recommendations) {
  const entries = Array.isArray(recommendations)
    ? recommendations.filter(
        (recommendation) =>
          typeof recommendation?.content === "string" &&
          recommendation.content.trim()
      )
    : [];

  if (!entries.length) {
    return "<p>No verified treatment recommendations are available for this scan.</p>";
  }

  return `<ul>${entries
    .map((recommendation) => {
      const category = recommendation.category
        ? `<strong>${escapeHtml(recommendation.category.replace(/_/g, " "))}:</strong> `
        : "";
      const sources = Array.isArray(recommendation.sources)
        ? recommendation.sources
            .map((source) => {
              const citation = [
                source.title,
                source.organization,
                source.evidence
              ]
                .filter(Boolean)
                .map(escapeHtml)
                .join(" — ");
              return citation ? `<li>${citation}</li>` : "";
            })
            .filter(Boolean)
            .join("")
        : "";

      return `<li>${category}${escapeHtml(recommendation.content)}${
        sources ? `<ul class="citations">${sources}</ul>` : ""
      }</li>`;
    })
    .join("")}</ul>`;
}

export function buildScanReportHtml({
  result,
  preview = "",
  recommendations = []
}) {
  const information =
    typeof result.information === "string"
      ? { description: result.information }
      : result.information || {};
  const confidence = Number(result.confidence);
  const status = result.low_confidence
    ? "Uncertain prediction"
    : result.is_healthy
      ? "Healthy classification"
      : "Disease classification";
  const scanDateTime =
    result.scan_date_time || result.date_time || "Unavailable";
  const generatedAt = new Date().toLocaleString();
  const imageMarkup = preview
    ? `<img class="leaf-image" src="${escapeHtml(preview)}" alt="Uploaded plant image used for this scan" />`
    : `<p class="muted">No uploaded plant image is available for this report.</p>`;
  const description = information.description || information;
  const descriptionText =
    typeof description === "string" ? description : "";

  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>CropCare AI - Scan Report</title>
    <style>
      *{box-sizing:border-box}
      body{margin:0;padding:32px;background:#edf3ed;color:#20382c;font:15px/1.55 Arial,sans-serif}
      .sheet{max-width:820px;margin:auto;padding:40px;background:#fff;border:1px solid #dce7dc;border-radius:16px}
      header{display:flex;justify-content:space-between;align-items:flex-start;gap:20px;padding-bottom:20px;border-bottom:2px solid #dcebdd}
      h1{margin:0;color:#145b38;font-size:27px}
      h2{margin:28px 0 10px;color:#174d32;font-size:18px}
      p{margin:8px 0;color:#52695a;overflow-wrap:anywhere}
      .tag{margin-bottom:5px;color:#39764d;font-size:11px;letter-spacing:2px;font-weight:700}
      .meta{text-align:right;color:#718276;font-size:12px}
      .status{display:inline-block;margin-top:22px;padding:7px 12px;border-radius:20px;background:#e7f5e9;color:#17613b;font-weight:700}
      .grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:18px}
      .metric{min-width:0;padding:15px;background:#f1f7f0;border:1px solid #e1ebe0;border-radius:10px}
      .metric span{display:block;margin-bottom:5px;color:#67816d;font-size:12px}
      .metric strong{color:#174d32;font-size:18px;overflow-wrap:anywhere}
      .leaf-image{display:block;max-width:100%;max-height:360px;object-fit:contain;margin:22px auto 0;border-radius:10px}
      .section{padding-top:2px;break-inside:avoid}
      .muted,.note{color:#718276}
      .citations{margin-top:5px;font-size:12px;color:#718276}
      .note{margin-top:28px;padding-top:14px;border-top:1px solid #dcebdd;font-size:12px}
      @media(max-width:600px){body{padding:10px}.sheet{padding:22px 18px;border-radius:10px}header{flex-direction:column}.meta{text-align:left}.grid{grid-template-columns:1fr}}
      @media print{body{padding:0;background:#fff}.sheet{max-width:none;padding:16px;border:0;border-radius:0}.metric{break-inside:avoid}a{color:inherit;text-decoration:none}}
    </style>
  </head>
  <body>
    <main class="sheet">
      <header>
        <div><div class="tag">SMART PLANT HEALTH</div><h1>CropCare AI</h1></div>
        <div class="meta">Scan report<br />Scan date/time: ${escapeHtml(scanDateTime)}<br />Report generated: ${escapeHtml(generatedAt)}</div>
      </header>
      <div class="status">${escapeHtml(status)}</div>
      <div class="grid">
        <div class="metric"><span>Crop</span><strong>${valueOrUnavailable(result.crop, "Not identified")}</strong></div>
        <div class="metric"><span>Detected disease or condition</span><strong>${valueOrUnavailable(result.disease, "Not identified")}</strong></div>
        <div class="metric"><span>Prediction confidence</span><strong>${Number.isFinite(confidence) ? `${confidence.toFixed(2)}%` : "Unavailable"}</strong></div>
        <div class="metric"><span>Assessment</span><strong>${result.low_confidence ? "Review recommended" : "Model classification"}</strong></div>
      </div>

      <section class="section">
        <h2>Uploaded plant image</h2>
        ${imageMarkup}
      </section>

      <section class="section">
        <h2>Disease description</h2>
        <p>${valueOrUnavailable(descriptionText, "No disease description was returned for this scan.")}</p>
        ${
          information.symptoms
            ? `<p><strong>Reported symptoms:</strong> ${escapeHtml(information.symptoms)}</p>`
            : ""
        }
      </section>

      <section class="section">
        <h2>Treatment recommendations</h2>
        ${renderRecommendations(recommendations)}
        ${
          information.care
            ? `<p><strong>Care information from the disease catalog:</strong> ${escapeHtml(information.care)}</p>`
            : ""
        }
      </section>

      <section class="section">
        <h2>Prevention methods</h2>
        <p>${valueOrUnavailable(information.prevention, "No prevention information was returned for this scan.")}</p>
      </section>

      <section class="section">
        <h2>Plant health information</h2>
        <p><strong>Classification:</strong> ${escapeHtml(status)}</p>
        <p><strong>Model confidence:</strong> ${Number.isFinite(confidence) ? `${confidence.toFixed(2)}%` : "Unavailable"}</p>
        <p class="muted">Prediction confidence describes the model's certainty in its classification; it is not a direct measurement of plant health or disease severity.</p>
      </section>

      <p class="note">This AI-generated result is for educational guidance only and is not a confirmed agricultural diagnosis. Consult a qualified agricultural expert before making treatment decisions.</p>
    </main>
    <script>window.onload=()=>window.print();</script>
  </body>
</html>`;
}
