import { useEffect, useState } from "react";

import type { UploadFileResult, UploadResponse } from "@bank-analyzer/shared";

import { apiBaseUrl } from "./config";

type UploadHistoryEntry = {
  uploaded_file_id: string;
  original_filename: string;
  uploaded_at: string;
  statement_id: string | null;
  job_status: "queued" | "processing" | "completed" | "failed" | null;
  error_message: string | null;
  transaction_count: number | null;
  has_details: boolean;
};

const statusLabels = {
  queued: "Queued",
  processing: "Processing",
  completed: "Imported",
  failed: "Needs attention",
};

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

type UploadDetails = {
  inspection: DocumentInspection;
  preview: TransactionPreview;
  reconciliation: Reconciliation;
};

export function StatementUploads() {
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [receipts, setReceipts] = useState<UploadFileResult[]>([]);
  const [uploads, setUploads] = useState<UploadHistoryEntry[]>([]);
  const [status, setStatus] = useState("No files selected");
  const [historyError, setHistoryError] = useState("");
  const [detailsError, setDetailsError] = useState("");
  const [isUploading, setIsUploading] = useState(false);
  const [retrying, setRetrying] = useState<string | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [details, setDetails] = useState<UploadDetails | null>(null);
  const selectedUpload = uploads.find(
    (file) => file.uploaded_file_id === selectedId,
  );
  const { inspection, preview, reconciliation } = details ?? {};

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function loadHistory() {
      let delay = 10000;
      try {
        const response = await fetch(`${apiBaseUrl}/uploads`, {
          signal: controller.signal,
        });
        if (!response.ok) throw new Error("Could not load upload history");
        const history = (await response.json()) as UploadHistoryEntry[];
        if (controller.signal.aborted) return;
        setUploads(history);
        setHistoryError("");
        if (
          history.some(
            (file) =>
              file.job_status === "processing" || file.job_status === "queued",
          )
        ) {
          delay = 1000;
        }
      } catch {
        if (!controller.signal.aborted)
          setHistoryError("Could not load upload history");
      }
      if (!controller.signal.aborted)
        timer = setTimeout(() => void loadHistory(), delay);
    }
    void loadHistory();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [refresh]);

  useEffect(() => {
    if (!selectedId) return;
    const controller = new AbortController();
    async function loadDetails() {
      try {
        const response = await fetch(
          `${apiBaseUrl}/uploads/${selectedId}/details`,
          {
            signal: controller.signal,
          },
        );
        if (!response.ok) throw new Error("Could not load processing details");
        const result = (await response.json()) as UploadDetails;
        if (!controller.signal.aborted) setDetails(result);
      } catch {
        if (!controller.signal.aborted)
          setDetailsError("Could not load processing details");
      }
    }
    void loadDetails();
    return () => controller.abort();
  }, [selectedId]);

  async function uploadFiles() {
    const formData = new FormData();
    for (const file of selectedFiles) formData.append("files", file);
    setIsUploading(true);
    setReceipts([]);
    setStatus("Uploading…");
    try {
      const response = await fetch(`${apiBaseUrl}/uploads`, {
        method: "POST",
        body: formData,
      });
      if (!response.ok)
        throw new Error(`Upload failed with status ${response.status}`);
      const result = (await response.json()) as UploadResponse;
      setReceipts(result.files.filter((file) => file.status !== "accepted"));
      const accepted = result.files.filter(
        (file) => file.status === "accepted",
      ).length;
      setStatus(
        `${accepted} new PDFs queued. You can follow their progress in Upload history.`,
      );
      setRefresh((value) => value + 1);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Upload failed");
    } finally {
      setIsUploading(false);
    }
  }

  async function retryUpload(file: UploadHistoryEntry) {
    setRetrying(file.uploaded_file_id);
    if (selectedId === file.uploaded_file_id) {
      setSelectedId(null);
      setDetails(null);
      setDetailsError("");
    }
    try {
      const response = await fetch(
        `${apiBaseUrl}/uploads/${file.uploaded_file_id}/retry`,
        {
          method: "POST",
        },
      );
      if (!response.ok) throw new Error("Could not retry this PDF");
      setRefresh((value) => value + 1);
      setStatus(`Retry requested for ${file.original_filename}`);
    } catch {
      setStatus(`Could not retry ${file.original_filename}`);
    } finally {
      setRetrying(null);
    }
  }

  return (
    <>
      <section className="uploadPanel" aria-labelledby="upload-title">
        <div>
          <h2 id="upload-title">Upload statements</h2>
          <p className="privacyNotice">
            Files are processed locally by this application.
          </p>
        </div>
        <label className="filePicker">
          <span>PDF files</span>
          <input
            type="file"
            accept="application/pdf,.pdf"
            multiple
            disabled={isUploading}
            onChange={(event) => {
              const files = Array.from(event.currentTarget.files ?? []);
              setSelectedFiles(files);
              setStatus(
                files.length
                  ? `${files.length} file(s) selected`
                  : "No files selected",
              );
            }}
          />
        </label>
        <button
          type="button"
          onClick={() => void uploadFiles()}
          disabled={isUploading || selectedFiles.length === 0}
        >
          {isUploading ? "Uploading…" : "Upload"}
        </button>
        <p className="uploadStatus" role="status">
          {status}
        </p>
        {receipts.length > 0 && (
          <ul className="uploadResults" aria-label="Upload results">
            {receipts.map((receipt, index) => (
              <li key={index}>
                <strong>{receipt.original_filename}</strong>
                <span>
                  {receipt.status === "duplicate"
                    ? "Already uploaded"
                    : "Rejected"}
                </span>
                {receipt.error_message && <em>{receipt.error_message}</em>}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="uploadPanel" aria-labelledby="upload-history-title">
        <h2 id="upload-history-title">Upload history</h2>
        {historyError && <p role="alert">{historyError}</p>}
        <ul className="uploadResults" aria-label="Saved PDFs">
          {uploads.map((file) => (
            <li key={file.uploaded_file_id}>
              <strong>{file.original_filename}</strong>
              <span>
                {file.job_status ? statusLabels[file.job_status] : "Saved"}
              </span>
              <small>
                {file.uploaded_at.slice(0, 10)}
                {file.job_status === "completed" &&
                file.transaction_count !== null
                  ? ` · ${file.transaction_count} transactions`
                  : ""}
              </small>
              {file.error_message && <em>{file.error_message}</em>}
              {file.has_details && (
                <button
                  type="button"
                  aria-label={`View details for ${file.original_filename}`}
                  aria-pressed={selectedId === file.uploaded_file_id}
                  onClick={() => {
                    setDetails(null);
                    setDetailsError("");
                    setSelectedId(
                      selectedId === file.uploaded_file_id
                        ? null
                        : file.uploaded_file_id,
                    );
                  }}
                >
                  {selectedId === file.uploaded_file_id
                    ? "Hide details"
                    : "View details"}
                </button>
              )}
              {file.job_status === "failed" && (
                <button
                  type="button"
                  disabled={retrying !== null}
                  aria-label={`Retry ${file.original_filename}`}
                  onClick={() => void retryUpload(file)}
                >
                  Retry
                </button>
              )}
            </li>
          ))}
        </ul>
        {detailsError && <p role="alert">{detailsError}</p>}
      </section>
      {selectedUpload && inspection && (
        <section className="processingResults">
          <h2>Processing Results · {selectedUpload.original_filename}</h2>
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
                    {parseFloat(reconciliation.total_debits).toLocaleString(
                      "es-CO",
                      {
                        minimumFractionDigits: 2,
                      },
                    )}
                  </dd>
                </div>
                <div>
                  <dt>Total Credits</dt>
                  <dd>
                    {parseFloat(reconciliation.total_credits).toLocaleString(
                      "es-CO",
                      {
                        minimumFractionDigits: 2,
                      },
                    )}
                  </dd>
                </div>
              </>
            )}
          </dl>

          {!inspection.selectable_text && (
            <div className="issuesList">
              <h3>Next step</h3>
              <p>
                This PDF appears to be scanned or image-based. Full OCR is not
                implemented yet, so upload a selectable-text PDF for transaction
                extraction.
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
                        className={txn.requires_review ? "needsReview" : ""}
                      >
                        <td>{txn.transaction_date || "—"}</td>
                        <td>{txn.description}</td>
                        <td className="amount">
                          {txn.debit
                            ? parseFloat(txn.debit).toLocaleString("es-CO", {
                                minimumFractionDigits: 2,
                              })
                            : "—"}
                        </td>
                        <td className="amount">
                          {txn.credit
                            ? parseFloat(txn.credit).toLocaleString("es-CO", {
                                minimumFractionDigits: 2,
                              })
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
                  Showing 20 of {preview.transaction_count} transactions. Switch
                  to the Review tab to see all.
                </p>
              )}
            </>
          )}
        </section>
      )}
    </>
  );
}
