import { useEffect, useState } from "react";

import type {
  HealthStatus,
  UploadFileResult,
  UploadResponse,
} from "@bank-analyzer/shared";
import { AiAssistant } from "./AiAssistant";
import { apiBaseUrl } from "./config";
import { Dashboard } from "./Dashboard";
import { TransactionReview } from "./TransactionReview";

const initialHealth: HealthStatus = {
  service: "bank-statement-analyzer",
  status: "unknown",
};

type Tab = "upload" | "review" | "dashboard" | "ai";

type ParsedTransaction = {
  transaction_date: string | null;
  description: string;
  amount: string | null;
  debit: string | null;
  credit: string | null;
  confidence: number;
  requires_review: boolean;
};

type TransactionPreview = {
  uploaded_file_id: string;
  transaction_count: number;
  review_count: number;
  transactions: ParsedTransaction[];
};

type DocumentInspection = {
  uploaded_file_id: string;
  page_count: number;
  selectable_text: boolean;
  image_based: boolean;
  ocr_likely_required: boolean;
  ocr_available: boolean;
  extraction_confidence: number;
  probable_currency: string | null;
  probable_statement_period: string | null;
};

type Reconciliation = {
  uploaded_file_id: string;
  opening_balance: string | null;
  closing_balance: string | null;
  total_debits: string;
  total_credits: string;
  transaction_count: number;
  verified: boolean;
  issues: { check_name: string; severity: string; message: string }[];
};

type Category = {
  id: string;
  name: string;
  kind: string;
  parent_id: string | null;
};

export function App() {
  const [activeTab, setActiveTab] = useState<Tab>("upload");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploadResults, setUploadResults] = useState<UploadFileResult[]>([]);
  const [statusMessage, setStatusMessage] = useState("No files selected");
  const [isUploading, setIsUploading] = useState(false);
  const [preview, setPreview] = useState<TransactionPreview | null>(null);
  const [inspection, setInspection] = useState<DocumentInspection | null>(null);
  const [reconciliation, setReconciliation] = useState<Reconciliation | null>(
    null,
  );
  const [processingStatus, setProcessingStatus] = useState("");
  const [incomeDate, setIncomeDate] = useState("");
  const [incomeAmount, setIncomeAmount] = useState("");
  const [incomeDescription, setIncomeDescription] = useState("Salary");
  const [incomeStatus, setIncomeStatus] = useState("");
  const [expenseDate, setExpenseDate] = useState("");
  const [expenseAmount, setExpenseAmount] = useState("");
  const [expenseDescription, setExpenseDescription] = useState("");
  const [expenseCategoryId, setExpenseCategoryId] = useState("");
  const [expenseCategories, setExpenseCategories] = useState<Category[]>([]);
  const [expenseStatus, setExpenseStatus] = useState("");

  useEffect(() => {
    let cancelled = false;

    async function loadExpenseCategories() {
      try {
        const response = await fetch(`${apiBaseUrl}/categories?kind=expense`);
        if (!response.ok) {
          throw new Error(`Failed with status ${response.status}`);
        }
        const data = (await response.json()) as Category[];
        if (!cancelled) {
          setExpenseCategories(data);
        }
      } catch {
        if (!cancelled) {
          setExpenseCategories([]);
        }
      }
    }

    void loadExpenseCategories();

    return () => {
      cancelled = true;
    };
  }, []);

  async function addExpense() {
    if (!expenseDate || !expenseAmount || !expenseDescription) {
      setExpenseStatus("Please fill in date, amount, and description");
      return;
    }
    try {
      const response = await fetch(`${apiBaseUrl}/expenses`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          date: expenseDate,
          amount: parseFloat(expenseAmount),
          description: expenseDescription,
          category_id: expenseCategoryId || null,
        }),
      });
      if (!response.ok) {
        throw new Error(`Failed with status ${response.status}`);
      }
      const data = (await response.json()) as {
        amount: string;
        category_name: string | null;
      };
      const cat = data.category_name ? ` [${data.category_name}]` : "";
      setExpenseStatus(
        `Added expense: $${Math.abs(parseFloat(data.amount)).toLocaleString("es-CO")} on ${expenseDate}${cat}`,
      );
      setExpenseAmount("");
      setExpenseDescription("");
      setExpenseCategoryId("");
    } catch (error) {
      setExpenseStatus(
        error instanceof Error ? error.message : "Failed to add expense",
      );
    }
  }

  async function addIncome() {
    if (!incomeDate || !incomeAmount) {
      setIncomeStatus("Please fill in date and amount");
      return;
    }
    try {
      const response = await fetch(`${apiBaseUrl}/income`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          date: incomeDate,
          amount: parseFloat(incomeAmount),
          description: incomeDescription || "Salary",
        }),
      });
      if (!response.ok) {
        throw new Error(`Failed with status ${response.status}`);
      }
      const data = (await response.json()) as { amount: string };
      setIncomeStatus(
        `Added income: $${parseFloat(data.amount).toLocaleString("es-CO")} on ${incomeDate}`,
      );
      setIncomeAmount("");
    } catch (error) {
      setIncomeStatus(
        error instanceof Error ? error.message : "Failed to add income",
      );
    }
  }

  async function uploadFiles() {
    if (selectedFiles.length === 0) {
      setStatusMessage("Select one or more PDF files");
      return;
    }
    const formData = new FormData();
    for (const file of selectedFiles) {
      formData.append("files", file);
    }
    setIsUploading(true);
    setStatusMessage("Uploading");
    setUploadResults([]);
    setInspection(null);
    setPreview(null);
    setReconciliation(null);
    setProcessingStatus("");
    try {
      const response = await fetch(`${apiBaseUrl}/uploads`, {
        method: "POST",
        body: formData,
      });
      if (!response.ok) {
        throw new Error(`Upload failed with status ${response.status}`);
      }
      const payload = (await response.json()) as UploadResponse;
      setUploadResults(payload.files);
      setStatusMessage("Upload complete — processing...");

      const processable = payload.files.find(
        (file) =>
          (file.status === "accepted" || file.status === "duplicate") &&
          file.uploaded_file_id,
      );
      if (processable?.uploaded_file_id) {
        await processUpload(processable.uploaded_file_id);
      } else {
        setStatusMessage("Upload complete (no new files to process)");
      }
    } catch (error) {
      setStatusMessage(
        error instanceof Error ? error.message : "Upload failed",
      );
    } finally {
      setIsUploading(false);
    }
  }

  async function processUpload(fileId: string) {
    try {
      setProcessingStatus("Inspecting PDF...");
      const inspectionResp = await fetch(
        `${apiBaseUrl}/uploads/${fileId}/inspection`,
      );
      if (inspectionResp.ok) {
        const inspectionData =
          (await inspectionResp.json()) as DocumentInspection;
        setInspection(inspectionData);
        if (!inspectionData.selectable_text) {
          setStatusMessage(
            inspectionData.ocr_likely_required
              ? "Upload complete — this PDF needs OCR before transactions can be extracted"
              : "Upload complete — no selectable text found",
          );
          setProcessingStatus("");
          return;
        }
      } else {
        setProcessingStatus("Could not inspect this PDF");
        return;
      }

      setProcessingStatus("Extracting transactions...");
      const previewResp = await fetch(
        `${apiBaseUrl}/uploads/${fileId}/transactions/preview`,
      );
      if (previewResp.ok) {
        const previewData = (await previewResp.json()) as TransactionPreview;
        setPreview(previewData);
        setProcessingStatus(
          `Found ${previewData.transaction_count} transactions`,
        );
        if (previewData.transaction_count === 0) {
          setStatusMessage(
            "Upload complete — text was found, but no transaction rows matched the current parser",
          );
          setProcessingStatus("");
          return;
        }
      } else {
        setProcessingStatus("Could not extract transactions from this PDF");
        return;
      }

      // Step 2: Get reconciliation
      setProcessingStatus((s) => s + " — Reconciling...");
      const reconResp = await fetch(
        `${apiBaseUrl}/uploads/${fileId}/reconciliation`,
      );
      if (reconResp.ok) {
        const reconData = (await reconResp.json()) as Reconciliation;
        setReconciliation(reconData);
      }

      // Step 3: Commit transactions to database
      setProcessingStatus((s) => s + " — Saving...");
      const commitResp = await fetch(
        `${apiBaseUrl}/uploads/${fileId}/transactions/commit`,
        { method: "POST" },
      );
      if (commitResp.ok) {
        const commitData = (await commitResp.json()) as {
          committed_count: number;
        };
        setStatusMessage(
          `Processing complete — ${commitData.committed_count} transactions saved`,
        );
      } else {
        setStatusMessage("Processing complete — could not save transactions");
      }
      setProcessingStatus("");
    } catch {
      setProcessingStatus("Processing error occurred");
    }
  }

  return (
    <main className="appShell">
      <section className="workspace wide">
        <nav className="tabNav">
          <button
            type="button"
            className={`tabBtn ${activeTab === "upload" ? "active" : ""}`}
            onClick={() => setActiveTab("upload")}
          >
            Upload
          </button>
          <button
            type="button"
            className={`tabBtn ${activeTab === "review" ? "active" : ""}`}
            onClick={() => setActiveTab("review")}
          >
            Review Transactions
          </button>
          <button
            type="button"
            className={`tabBtn ${activeTab === "dashboard" ? "active" : ""}`}
            onClick={() => setActiveTab("dashboard")}
          >
            Dashboard
          </button>
          <button
            type="button"
            className={`tabBtn ${activeTab === "ai" ? "active" : ""}`}
            onClick={() => setActiveTab("ai")}
          >
            AI Assistant
          </button>
        </nav>

        {activeTab === "upload" && (
          <div className="tabContent">
            <div className="statusIcon" aria-hidden="true">
              <span>OK</span>
            </div>
            <div>
              <p className="eyebrow">Local-first financial analysis</p>
              <h1>Bank Statement Analyzer</h1>
              <p className="summary">
                Upload, review, reconcile, and analyze bank statement PDFs
                without sending statement contents to external services by
                default.
              </p>
              <section className="uploadPanel" aria-labelledby="upload-title">
                <div>
                  <h2 id="upload-title">Upload statements</h2>
                  <p className="privacyNotice">
                    Files are processed locally by this application. Use
                    synthetic statements for testing and avoid uploading files
                    you do not intend to analyze.
                  </p>
                </div>
                <label className="filePicker">
                  <span>PDF files</span>
                  <input
                    type="file"
                    accept="application/pdf,.pdf"
                    multiple
                    onChange={(event) => {
                      const files = Array.from(event.currentTarget.files ?? []);
                      setSelectedFiles(files);
                      setStatusMessage(
                        files.length === 0
                          ? "No files selected"
                          : `${files.length} file(s) selected`,
                      );
                    }}
                  />
                </label>
                <button
                  type="button"
                  onClick={() => {
                    void uploadFiles();
                  }}
                  disabled={isUploading || selectedFiles.length === 0}
                >
                  {isUploading ? "Uploading..." : "Upload"}
                </button>
                <p className="uploadStatus" role="status">
                  {statusMessage}
                </p>
                {uploadResults.length > 0 ? (
                  <ul className="uploadResults" aria-label="Upload results">
                    {uploadResults.map((result) => (
                      <li key={`${result.original_filename}-${result.status}`}>
                        <strong>{result.original_filename}</strong>
                        <span>{result.status}</span>
                        {result.error_message ? (
                          <em>{result.error_message}</em>
                        ) : null}
                        {result.uploaded_file_id ? (
                          <code>{result.uploaded_file_id}</code>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                ) : null}
                {processingStatus && (
                  <p className="uploadStatus">{processingStatus}</p>
                )}
              </section>

              {/* Manual Income Entry */}
              <section className="uploadPanel" aria-labelledby="income-title">
                <div>
                  <h2 id="income-title">Add Income</h2>
                  <p className="privacyNotice">
                    Manually record income (salary, freelance, etc.) to track
                    your full financial picture.
                  </p>
                </div>
                <div className="incomeForm">
                  <label className="formField">
                    <span>Date</span>
                    <input
                      type="date"
                      value={incomeDate}
                      onChange={(e) => setIncomeDate(e.target.value)}
                    />
                  </label>
                  <label className="formField">
                    <span>Amount (COP)</span>
                    <input
                      type="number"
                      min="0"
                      step="1"
                      placeholder="e.g. 3500000"
                      value={incomeAmount}
                      onChange={(e) => setIncomeAmount(e.target.value)}
                    />
                  </label>
                  <label className="formField">
                    <span>Description</span>
                    <input
                      type="text"
                      placeholder="Salary"
                      value={incomeDescription}
                      onChange={(e) => setIncomeDescription(e.target.value)}
                    />
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      void addIncome();
                    }}
                    disabled={!incomeDate || !incomeAmount}
                  >
                    Add Income
                  </button>
                  {incomeStatus && (
                    <p className="uploadStatus" role="status">
                      {incomeStatus}
                    </p>
                  )}
                </div>
              </section>

              {/* Manual Expense Entry */}
              <section className="uploadPanel" aria-labelledby="expense-title">
                <div>
                  <h2 id="expense-title">Add Expense</h2>
                  <p className="privacyNotice">
                    Manually record expenses that are not in your bank
                    statements (cash payments, transfers, etc.).
                  </p>
                </div>
                <div className="incomeForm">
                  <label className="formField">
                    <span>Date</span>
                    <input
                      type="date"
                      value={expenseDate}
                      onChange={(e) => setExpenseDate(e.target.value)}
                    />
                  </label>
                  <label className="formField">
                    <span>Amount (COP)</span>
                    <input
                      type="number"
                      min="0"
                      step="1"
                      placeholder="e.g. 50000"
                      value={expenseAmount}
                      onChange={(e) => setExpenseAmount(e.target.value)}
                    />
                  </label>
                  <label className="formField">
                    <span>Description</span>
                    <input
                      type="text"
                      placeholder="e.g. Lunch, Uber, Groceries"
                      value={expenseDescription}
                      onChange={(e) => setExpenseDescription(e.target.value)}
                    />
                  </label>
                  <label className="formField">
                    <span>Category</span>
                    <select
                      value={expenseCategoryId}
                      onChange={(e) => setExpenseCategoryId(e.target.value)}
                    >
                      <option value="">Auto categorize</option>
                      {expenseCategories.map((category) => (
                        <option key={category.id} value={category.id}>
                          {category.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      void addExpense();
                    }}
                    disabled={
                      !expenseDate || !expenseAmount || !expenseDescription
                    }
                  >
                    Add Expense
                  </button>
                  {expenseStatus && (
                    <p className="uploadStatus" role="status">
                      {expenseStatus}
                    </p>
                  )}
                </div>
              </section>

              {/* Processing Results */}
              {inspection && (
                <section className="processingResults">
                  <h2>Processing Results</h2>
                  <dl className="metadata">
                    <div>
                      <dt>Pages</dt>
                      <dd>{inspection.page_count}</dd>
                    </div>
                    <div>
                      <dt>Selectable Text</dt>
                      <dd>{inspection.selectable_text ? "Yes" : "No"}</dd>
                    </div>
                    <div>
                      <dt>OCR Needed</dt>
                      <dd>{inspection.ocr_likely_required ? "Yes" : "No"}</dd>
                    </div>
                    <div>
                      <dt>Transactions</dt>
                      <dd>{preview?.transaction_count ?? "—"}</dd>
                    </div>
                    <div>
                      <dt>Need Review</dt>
                      <dd>{preview?.review_count ?? "—"}</dd>
                    </div>
                    {reconciliation && (
                      <>
                        <div>
                          <dt>Reconciled</dt>
                          <dd>{reconciliation.verified ? "Yes ✓" : "No ✗"}</dd>
                        </div>
                        <div>
                          <dt>Total Debits</dt>
                          <dd>
                            {parseFloat(
                              reconciliation.total_debits,
                            ).toLocaleString("es-CO", {
                              minimumFractionDigits: 2,
                            })}
                          </dd>
                        </div>
                        <div>
                          <dt>Total Credits</dt>
                          <dd>
                            {parseFloat(
                              reconciliation.total_credits,
                            ).toLocaleString("es-CO", {
                              minimumFractionDigits: 2,
                            })}
                          </dd>
                        </div>
                      </>
                    )}
                  </dl>

                  {!inspection.selectable_text && (
                    <div className="issuesList">
                      <h3>Next step</h3>
                      <p>
                        This PDF appears to be scanned or image-based. Full OCR
                        is not implemented yet, so upload a selectable-text PDF
                        for transaction extraction.
                      </p>
                    </div>
                  )}

                  {reconciliation && reconciliation.issues.length > 0 && (
                    <div className="issuesList">
                      <h3>Issues</h3>
                      <ul>
                        {reconciliation.issues.map((issue, i) => (
                          <li key={i} className={`issue ${issue.severity}`}>
                            <strong>{issue.check_name}</strong>: {issue.message}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {preview && (
                    <>
                      <h3>Transactions Preview</h3>
                      <div className="tableWrapper">
                        <table className="txnTable">
                          <thead>
                            <tr>
                              <th>Date</th>
                              <th>Description</th>
                              <th>Debit</th>
                              <th>Credit</th>
                              <th>Confidence</th>
                            </tr>
                          </thead>
                          <tbody>
                            {preview.transactions.slice(0, 20).map((txn, i) => (
                              <tr
                                key={i}
                                className={
                                  txn.requires_review ? "needsReview" : ""
                                }
                              >
                                <td>{txn.transaction_date || "—"}</td>
                                <td>{txn.description}</td>
                                <td className="amount">
                                  {txn.debit
                                    ? parseFloat(txn.debit).toLocaleString(
                                        "es-CO",
                                        { minimumFractionDigits: 2 },
                                      )
                                    : "—"}
                                </td>
                                <td className="amount">
                                  {txn.credit
                                    ? parseFloat(txn.credit).toLocaleString(
                                        "es-CO",
                                        { minimumFractionDigits: 2 },
                                      )
                                    : "—"}
                                </td>
                                <td>{(txn.confidence * 100).toFixed(0)}%</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      {preview.transaction_count > 20 && (
                        <p className="moreNote">
                          Showing 20 of {preview.transaction_count}{" "}
                          transactions. Switch to the Review tab to see all.
                        </p>
                      )}
                    </>
                  )}
                </section>
              )}

              <dl className="metadata" aria-label="Application status">
                <div>
                  <dt>Backend</dt>
                  <dd>{apiBaseUrl}</dd>
                </div>
                <div>
                  <dt>Service</dt>
                  <dd>{initialHealth.service}</dd>
                </div>
                <div>
                  <dt>Status</dt>
                  <dd>{initialHealth.status}</dd>
                </div>
              </dl>
            </div>
          </div>
        )}

        {activeTab === "review" && <TransactionReview />}
        {activeTab === "dashboard" && <Dashboard />}
        {activeTab === "ai" && <AiAssistant />}
      </section>
    </main>
  );
}
