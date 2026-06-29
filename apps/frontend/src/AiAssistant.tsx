import { useState, type ReactNode } from "react";

import { apiBaseUrl } from "./config";

type JsonResult = {
  result: Record<string, unknown>;
};

type ClassificationRun = {
  total_transactions: number;
  unique_merchants: number;
  cached_merchants: number;
  ai_requests: number;
  classifications: {
    merchant: string;
    category: string;
    subcategory: string | null;
    confidence: string;
    cached: boolean;
  }[];
};

export function AiAssistant() {
  const today = new Date();
  const [year, setYear] = useState(String(today.getFullYear()));
  const [month, setMonth] = useState(String(today.getMonth() + 1));
  const [question, setQuestion] = useState("");
  const [status, setStatus] = useState("AI calls run only when requested.");
  const [classification, setClassification] =
    useState<ClassificationRun | null>(null);
  const [insights, setInsights] = useState<Record<string, unknown> | null>(
    null,
  );
  const [chatAnswer, setChatAnswer] = useState<Record<string, unknown> | null>(
    null,
  );
  const [recommendations, setRecommendations] = useState<Record<
    string,
    unknown
  > | null>(null);
  const [reportUrl, setReportUrl] = useState("");

  async function classifyTransactions() {
    setStatus("Classifying uncached merchants...");
    setClassification(null);
    const response = await postJson<ClassificationRun>(
      "/ai/classify-transactions",
      { batch_size: 20 },
    );
    setClassification(response);
    setStatus(
      `Classified ${response.unique_merchants} unique merchants with ${response.ai_requests} AI request(s).`,
    );
  }

  async function loadInsights() {
    setStatus("Generating monthly insights...");
    const response = await postJson<JsonResult>("/ai/insights/monthly", {
      year: Number(year),
      month: Number(month),
    });
    setInsights(response.result);
    setStatus("Monthly insights ready.");
  }

  async function askQuestion() {
    if (!question.trim()) {
      setStatus("Enter a question first.");
      return;
    }
    setStatus("Asking AI with aggregated financial data...");
    const response = await postJson<JsonResult>("/ai/chat", { question });
    setChatAnswer(response.result);
    setStatus("Answer ready.");
  }

  async function loadRecommendations() {
    setStatus("Generating AI recommendations...");
    const response = await postJson<JsonResult>("/ai/recommendations", {});
    setRecommendations(response.result);
    setStatus("Recommendations ready.");
  }

  async function generateReport() {
    setStatus("Generating executive HTML report...");
    const response = await fetch(`${apiBaseUrl}/ai/reports/monthly.html`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ year: Number(year), month: Number(month) }),
    });
    if (!response.ok) {
      throw new Error(`Report failed with status ${response.status}`);
    }
    if (reportUrl) {
      URL.revokeObjectURL(reportUrl);
    }
    const blob = await response.blob();
    setReportUrl(URL.createObjectURL(blob));
    setStatus("Executive report ready.");
  }

  async function runAction(action: () => Promise<void>) {
    try {
      await action();
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "AI request failed");
    }
  }

  return (
    <div className="tabContent aiWorkspace">
      <header className="sectionHeader">
        <div>
          <p className="eyebrow">AI Layer</p>
          <h1>AI Assistant</h1>
          <p className="summary">
            AI receives structured transactions or aggregate financial data
            only. PDFs stay in the local parser flow.
          </p>
        </div>
      </header>

      <section className="uploadPanel aiControls">
        <h2>Actions</h2>
        <div className="monthControls">
          <label className="formField">
            Year
            <input
              value={year}
              inputMode="numeric"
              onChange={(event) => setYear(event.target.value)}
            />
          </label>
          <label className="formField">
            Month
            <input
              value={month}
              inputMode="numeric"
              onChange={(event) => setMonth(event.target.value)}
            />
          </label>
        </div>
        <div className="actionRow">
          <button
            type="button"
            onClick={() => {
              void runAction(classifyTransactions);
            }}
          >
            Classify Merchants
          </button>
          <button
            type="button"
            onClick={() => {
              void runAction(loadInsights);
            }}
          >
            Monthly Insights
          </button>
          <button
            type="button"
            onClick={() => {
              void runAction(loadRecommendations);
            }}
          >
            Recommendations
          </button>
          <button
            type="button"
            onClick={() => {
              void runAction(generateReport);
            }}
          >
            HTML Report
          </button>
        </div>
        {reportUrl && (
          <a
            className="reportLink"
            href={reportUrl}
            rel="noreferrer"
            target="_blank"
          >
            Open executive report
          </a>
        )}
        <p className="uploadStatus">{status}</p>
      </section>

      <section className="uploadPanel">
        <h2>Financial Chat</h2>
        <label className="formField">
          Question
          <input
            value={question}
            placeholder="How much did I spend on restaurants?"
            onChange={(event) => setQuestion(event.target.value)}
          />
        </label>
        <button
          type="button"
          onClick={() => {
            void runAction(askQuestion);
          }}
        >
          Ask
        </button>
      </section>

      <section className="aiResults">
        {classification && (
          <ResultBlock title="Classification">
            <p>
              {classification.total_transactions} transactions,{" "}
              {classification.unique_merchants} unique merchants,{" "}
              {classification.cached_merchants} cached.
            </p>
            <ul>
              {classification.classifications.slice(0, 8).map((item) => (
                <li key={`${item.merchant}-${item.category}`}>
                  <strong>{item.merchant}</strong>: {item.category}
                  {item.subcategory ? ` / ${item.subcategory}` : ""} (
                  {item.confidence})
                </li>
              ))}
            </ul>
          </ResultBlock>
        )}
        {insights && <JsonBlock title="Monthly Insights" value={insights} />}
        {chatAnswer && <JsonBlock title="Chat Answer" value={chatAnswer} />}
        {recommendations && (
          <JsonBlock title="Recommendations" value={recommendations} />
        )}
      </section>
    </div>
  );
}

function ResultBlock({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <article className="resultPanel">
      <h2>{title}</h2>
      {children}
    </article>
  );
}

function JsonBlock({
  title,
  value,
}: {
  title: string;
  value: Record<string, unknown>;
}) {
  return (
    <ResultBlock title={title}>
      <pre>{JSON.stringify(value, null, 2)}</pre>
    </ResultBlock>
  );
}

async function postJson<T>(path: string, body: Record<string, unknown>) {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw new Error(`AI request failed with status ${response.status}`);
  }
  return (await response.json()) as T;
}
