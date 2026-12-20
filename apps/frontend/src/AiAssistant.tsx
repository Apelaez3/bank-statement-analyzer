import { useEffect, useState, type ReactNode } from "react";

import { apiBaseUrl } from "./config";

type JsonResult = {
  result: Record<string, unknown>;
};

type ChatResult = JsonResult & { source?: "analytics" | "ai" };

type Category = {
  id: string;
  name: string;
  kind: "income" | "expense";
};

type MerchantSuggestion = {
  normalized_merchant: string;
  merchant: string;
  category: string;
  subcategory: string | null;
  kind: Category["kind"];
  transaction_ids: string[];
};

type ClassificationRun = {
  unique_merchants: number;
  cached_merchants: number;
  ai_requests: number;
  classifications: MerchantSuggestion[];
};

type StatusArea = "actions" | "chat" | "review";
type ReviewAction = "accept" | "reject";

export function AiAssistant() {
  const today = new Date();
  const [year, setYear] = useState(String(today.getFullYear()));
  const [month, setMonth] = useState(String(today.getMonth() + 1));
  const [question, setQuestion] = useState("");
  const [status, setStatus] = useState<Partial<Record<StatusArea, string>>>({});
  const [pending, setPending] = useState(false);
  const [classification, setClassification] =
    useState<ClassificationRun | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [categoryOverrides, setCategoryOverrides] = useState<
    Map<string, string>
  >(() => new Map());
  const [insights, setInsights] = useState<Record<string, unknown> | null>(
    null,
  );
  const [chatAnswer, setChatAnswer] = useState<ChatResult | null>(null);
  const [recommendations, setRecommendations] = useState<Record<
    string,
    unknown
  > | null>(null);
  const [reportUrl, setReportUrl] = useState("");

  useEffect(() => {
    return () => {
      if (reportUrl) URL.revokeObjectURL(reportUrl);
    };
  }, [reportUrl]);

  async function runAction(
    area: StatusArea,
    progress: string,
    action: () => Promise<string>,
  ) {
    setPending(true);
    setStatus((previous) => ({ ...previous, [area]: progress }));
    try {
      const message = await action();
      setStatus((previous) => ({ ...previous, [area]: message }));
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "AI request failed";
      setStatus((previous) => ({ ...previous, [area]: message }));
    } finally {
      setPending(false);
    }
  }

  async function classifyTransactions() {
    const [result, options] = await Promise.all([
      postJson<ClassificationRun>("/ai/classify-transactions", {}),
      apiRequest("/categories")
        .then(async (response) => (await response.json()) as Category[])
        .catch(() => []),
    ]);
    setCategories(options);
    setCategoryOverrides(new Map());
    setStatus((previous) => ({ ...previous, review: "" }));
    setClassification(result);
    if (result.unique_merchants === 0) return "No pending merchants to review.";
    return `${result.classifications.length} suggestions · ${result.cached_merchants} cached · ${result.ai_requests} AI requests`;
  }

  async function reviewSuggestion(
    item: MerchantSuggestion,
    action: ReviewAction,
  ) {
    const categoryId = categoryOverrides.get(item.normalized_merchant);
    const result = await postJson<{ updated_count: number }>(
      "/ai/classify-transactions/review",
      {
        normalized_merchant: item.normalized_merchant,
        transaction_ids: item.transaction_ids,
        action,
        ...(action === "accept" && categoryId
          ? { category_id: categoryId }
          : {}),
      },
    );
    setClassification(
      (current) =>
        current && {
          ...current,
          classifications: current.classifications.filter(
            (suggestion) =>
              suggestion.normalized_merchant !== item.normalized_merchant,
          ),
        },
    );
    if (result.updated_count === 0) return "No pending transactions changed.";
    const count = result.updated_count;
    return action === "accept"
      ? `${count} ${count === 1 ? "transaction categorized" : "transactions categorized"}.`
      : `Suggestion dismissed for ${count} ${count === 1 ? "transaction" : "transactions"}.`;
  }

  async function loadInsights() {
    const response = await postJson<JsonResult>("/ai/insights/monthly", {
      year: Number(year),
      month: Number(month),
    });
    setInsights(response.result);
    return "Monthly insights ready.";
  }

  async function askQuestion() {
    setChatAnswer(null);
    const response = await postJson<ChatResult>("/ai/chat", {
      question: question.trim(),
    });
    setChatAnswer(response);
    return "";
  }

  async function loadRecommendations() {
    const response = await postJson<JsonResult>("/ai/recommendations", {});
    setRecommendations(response.result);
    return "Recommendations ready.";
  }

  async function generateReport() {
    const response = await post("/ai/reports/monthly.html", {
      year: Number(year),
      month: Number(month),
    });
    setReportUrl(URL.createObjectURL(await response.blob()));
    return "Executive report ready.";
  }

  return (
    <div className="tabContent aiWorkspace">
      <header className="sectionHeader">
        <div>
          <h1>AI Assistant</h1>
          <p className="summary">
            The AI provider receives structured transaction data or financial
            summaries. Your PDFs stay local.
          </p>
        </div>
      </header>

      <section className="uploadPanel" aria-labelledby="financial-chat-heading">
        <h2 id="financial-chat-heading">Financial Chat</h2>
        <form
          className="aiChatForm"
          onSubmit={(event) => {
            event.preventDefault();
            if (pending || !question.trim()) return;
            void runAction("chat", "Checking your transactions…", askQuestion);
          }}
        >
          <label className="formField">
            Question
            <input
              value={question}
              placeholder="How much did I spend on restaurants in November?"
              onChange={(event) => setQuestion(event.target.value)}
            />
          </label>
          <button type="submit" disabled={pending || !question.trim()}>
            Ask
          </button>
        </form>
        <p className="uploadStatus" role="status" hidden={!status.chat}>
          {status.chat}
        </p>
        {chatAnswer && <ChatAnswer answer={chatAnswer} />}
      </section>

      <section
        className="uploadPanel aiControls"
        aria-labelledby="ai-actions-heading"
      >
        <h2 id="ai-actions-heading">Actions</h2>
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
            disabled={pending}
            onClick={() =>
              void runAction(
                "actions",
                "Finding suggestions for uncategorized merchants…",
                classifyTransactions,
              )
            }
          >
            Suggest Categories
          </button>
          <button
            type="button"
            disabled={pending}
            onClick={() =>
              void runAction(
                "actions",
                "Generating monthly insights…",
                loadInsights,
              )
            }
          >
            Monthly Insights
          </button>
          <button
            type="button"
            disabled={pending}
            onClick={() =>
              void runAction(
                "actions",
                "Generating recommendations…",
                loadRecommendations,
              )
            }
          >
            Recommendations
          </button>
          <button
            type="button"
            disabled={pending}
            onClick={() =>
              void runAction(
                "actions",
                "Generating executive HTML report…",
                generateReport,
              )
            }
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
        <p className="uploadStatus" role="status" hidden={!status.actions}>
          {status.actions}
        </p>
      </section>

      <div className="aiResults">
        {classification && (
          <ResultBlock title="Merchant Suggestions">
            {classification.classifications.length === 0 ? (
              <p>No suggestions to review.</p>
            ) : (
              <ul className="suggestionList">
                {classification.classifications.map((item) => {
                  const options = categories.filter(
                    (category) => category.kind === item.kind,
                  );
                  const override =
                    categoryOverrides.get(item.normalized_merchant) ?? "";
                  return (
                    <li key={item.normalized_merchant}>
                      <div>
                        <strong>{item.merchant}</strong>
                        <p>
                          {item.category}
                          {item.subcategory ? ` / ${item.subcategory}` : ""}
                          {" · "}
                          {item.transaction_ids.length}{" "}
                          {item.transaction_ids.length === 1
                            ? "transaction"
                            : "transactions"}
                        </p>
                      </div>
                      {options.length > 0 && (
                        <label className="formField">
                          Category for {item.merchant}
                          <select
                            value={override}
                            disabled={pending}
                            onChange={(event) => {
                              const categoryId = event.target.value;
                              setCategoryOverrides((current) =>
                                new Map(current).set(
                                  item.normalized_merchant,
                                  categoryId,
                                ),
                              );
                            }}
                          >
                            <option value="">Use suggested category</option>
                            {options.map((category) => (
                              <option key={category.id} value={category.id}>
                                {category.name}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}
                      <div className="actionRow">
                        <button
                          type="button"
                          aria-label={`Accept category for ${item.merchant}`}
                          disabled={pending}
                          onClick={() =>
                            void runAction(
                              "review",
                              "Saving your review…",
                              () => reviewSuggestion(item, "accept"),
                            )
                          }
                        >
                          Accept
                        </button>
                        <button
                          type="button"
                          className="secondaryButton"
                          aria-label={`Dismiss suggestion for ${item.merchant}`}
                          disabled={pending}
                          onClick={() =>
                            void runAction(
                              "review",
                              "Saving your review…",
                              () => reviewSuggestion(item, "reject"),
                            )
                          }
                        >
                          Dismiss
                        </button>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
            <p className="uploadStatus" role="status" hidden={!status.review}>
              {status.review}
            </p>
          </ResultBlock>
        )}
        {insights && <JsonBlock title="Monthly Insights" value={insights} />}
        {recommendations && (
          <JsonBlock title="Recommendations" value={recommendations} />
        )}
      </div>
    </div>
  );
}

function ChatAnswer({ answer }: { answer: ChatResult }) {
  const message = answer.result.answer ?? answer.result.response;
  const supporting = textItems(answer.result.supporting_data);
  const limitations = textItems(answer.result.limitations);
  return (
    <ResultBlock title="Answer">
      {answer.source && (
        <p className="panelNote">
          {answer.source === "analytics"
            ? "Calculated from your transactions"
            : "Generated by the AI provider"}
        </p>
      )}
      {typeof message === "string" ? (
        <p className="chatAnswer">{message}</p>
      ) : (
        <pre>{JSON.stringify(answer.result, null, 2)}</pre>
      )}
      {supporting.length > 0 && (
        <details>
          <summary>Supporting data</summary>
          <ul>
            {supporting.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </details>
      )}
      {limitations.length > 0 && (
        <ul aria-label="Limitations">
          {limitations.map((item, index) => (
            <li key={index}>{item}</li>
          ))}
        </ul>
      )}
    </ResultBlock>
  );
}

function textItems(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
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

async function apiRequest(path: string, init?: RequestInit) {
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, init);
  } catch {
    throw new Error(
      "Could not reach the local API. Check that the backend is running.",
    );
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      error?: { message?: unknown };
    } | null;
    const detail = body?.error?.message;
    throw new Error(
      typeof detail === "string" && detail
        ? detail
        : `Request failed (HTTP ${response.status}).`,
    );
  }
  return response;
}

function post(path: string, body: Record<string, unknown>) {
  return apiRequest(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

async function postJson<T>(path: string, body: Record<string, unknown>) {
  const response = await post(path, body);
  return (await response.json()) as T;
}
