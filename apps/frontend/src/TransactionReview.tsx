import { useCallback, useEffect, useState } from "react";

import { apiBaseUrl } from "./config";

type Transaction = {
  id: string;
  statement_id: string;
  account_id: string;
  category_id: string | null;
  category_name: string | null;
  transaction_date: string | null;
  posting_date: string | null;
  description: string;
  original_description: string | null;
  debit_amount: string | null;
  credit_amount: string | null;
  amount: string;
  running_balance: string | null;
  currency: string;
  reference: string | null;
  categorization_source: string | null;
  categorization_confidence: string | null;
  status: string;
  user_confirmed: boolean;
};

type TransactionListResponse = {
  transactions: Transaction[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
};

type Category = {
  id: string;
  name: string;
  kind: string;
  parent_id: string | null;
};

export function TransactionReview() {
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [sortBy, setSortBy] = useState("transaction_date");
  const [sortOrder, setSortOrder] = useState("desc");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editValues, setEditValues] = useState<Partial<Transaction>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());

  const fetchTransactions = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    params.set("page", String(page));
    params.set("page_size", "25");
    params.set("sort_by", sortBy);
    params.set("sort_order", sortOrder);
    if (search) params.set("search", search);
    if (statusFilter) params.set("status", statusFilter);
    if (categoryFilter) params.set("category_id", categoryFilter);

    try {
      const resp = await fetch(`${apiBaseUrl}/transactions?${params}`);
      if (!resp.ok) throw new Error(`Failed: ${resp.status}`);
      const data = (await resp.json()) as TransactionListResponse;
      setTransactions(data.transactions);
      setTotal(data.total);
      setTotalPages(data.total_pages);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load transactions");
    } finally {
      setLoading(false);
    }
  }, [page, search, statusFilter, categoryFilter, sortBy, sortOrder]);

  const fetchCategories = useCallback(async () => {
    try {
      const resp = await fetch(`${apiBaseUrl}/categories`);
      if (resp.ok) {
        setCategories((await resp.json()) as Category[]);
      }
    } catch {
      // Categories are optional for display
    }
  }, []);

  useEffect(() => {
    void fetchTransactions();
  }, [fetchTransactions]);

  useEffect(() => {
    void fetchCategories();
  }, [fetchCategories]);

  async function saveEdit(txnId: string) {
    const payload: Record<string, unknown> = {};
    if (editValues.description !== undefined)
      payload.description = editValues.description;
    if (editValues.amount !== undefined) payload.amount = editValues.amount;
    if (editValues.category_id !== undefined)
      payload.category_id = editValues.category_id || null;
    if (editValues.transaction_date !== undefined)
      payload.transaction_date = editValues.transaction_date;
    if (editValues.status !== undefined) payload.status = editValues.status;

    try {
      const resp = await fetch(`${apiBaseUrl}/transactions/${txnId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!resp.ok) throw new Error(`Save failed: ${resp.status}`);
      setEditingId(null);
      setEditValues({});
      void fetchTransactions();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed");
    }
  }

  async function bulkAction(action: "exclude" | "include" | "confirm") {
    if (selectedIds.size === 0) return;
    try {
      const resp = await fetch(`${apiBaseUrl}/transactions/bulk/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ transaction_ids: [...selectedIds] }),
      });
      if (!resp.ok) throw new Error(`Action failed: ${resp.status}`);
      setSelectedIds(new Set());
      void fetchTransactions();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    }
  }

  function toggleSelect(id: string) {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleSort(field: string) {
    if (sortBy === field) {
      setSortOrder((o) => (o === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(field);
      setSortOrder("desc");
    }
  }

  const formatAmount = (val: string | null) => {
    if (!val) return "—";
    const num = parseFloat(val);
    return num.toLocaleString("es-CO", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  };

  return (
    <section className="reviewPanel">
      <h2>Transaction Review</h2>

      {/* Filters */}
      <div className="reviewFilters">
        <input
          type="search"
          placeholder="Search descriptions..."
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
        />
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="excluded">Excluded</option>
          <option value="split">Split</option>
          <option value="duplicate">Duplicate</option>
        </select>
        <select
          value={categoryFilter}
          onChange={(e) => {
            setCategoryFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <span className="reviewCount">
          {total} transaction{total !== 1 ? "s" : ""}
        </span>
      </div>

      {/* Bulk actions */}
      {selectedIds.size > 0 && (
        <div className="bulkActions">
          <span>{selectedIds.size} selected</span>
          <button type="button" onClick={() => void bulkAction("exclude")}>
            Exclude
          </button>
          <button type="button" onClick={() => void bulkAction("include")}>
            Include
          </button>
          <button type="button" onClick={() => void bulkAction("confirm")}>
            Confirm
          </button>
        </div>
      )}

      {error && <p className="reviewError">{error}</p>}
      {loading && <p>Loading...</p>}

      {/* Transaction table */}
      <div className="tableWrapper">
        <table className="txnTable">
          <thead>
            <tr>
              <th>
                <input
                  type="checkbox"
                  checked={
                    transactions.length > 0 &&
                    transactions.every((t) => selectedIds.has(t.id))
                  }
                  onChange={(e) => {
                    if (e.target.checked) {
                      setSelectedIds(new Set(transactions.map((t) => t.id)));
                    } else {
                      setSelectedIds(new Set());
                    }
                  }}
                />
              </th>
              <th
                className="sortable"
                onClick={() => toggleSort("transaction_date")}
              >
                Date{" "}
                {sortBy === "transaction_date"
                  ? sortOrder === "asc"
                    ? "▲"
                    : "▼"
                  : ""}
              </th>
              <th
                className="sortable"
                onClick={() => toggleSort("description")}
              >
                Description{" "}
                {sortBy === "description"
                  ? sortOrder === "asc"
                    ? "▲"
                    : "▼"
                  : ""}
              </th>
              <th className="sortable" onClick={() => toggleSort("amount")}>
                Amount{" "}
                {sortBy === "amount" ? (sortOrder === "asc" ? "▲" : "▼") : ""}
              </th>
              <th>Category</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {transactions.map((txn) => (
              <tr
                key={txn.id}
                className={`${txn.status === "excluded" ? "excluded" : ""} ${txn.user_confirmed ? "confirmed" : ""}`}
              >
                <td>
                  <input
                    type="checkbox"
                    checked={selectedIds.has(txn.id)}
                    onChange={() => toggleSelect(txn.id)}
                  />
                </td>
                <td>
                  {editingId === txn.id ? (
                    <input
                      type="date"
                      value={
                        (editValues.transaction_date ?? txn.transaction_date) ||
                        ""
                      }
                      onChange={(e) =>
                        setEditValues((v) => ({
                          ...v,
                          transaction_date: e.target.value,
                        }))
                      }
                    />
                  ) : (
                    txn.transaction_date || "—"
                  )}
                </td>
                <td>
                  {editingId === txn.id ? (
                    <input
                      type="text"
                      value={editValues.description ?? txn.description}
                      onChange={(e) =>
                        setEditValues((v) => ({
                          ...v,
                          description: e.target.value,
                        }))
                      }
                    />
                  ) : (
                    <span title={txn.original_description || txn.description}>
                      {txn.description}
                    </span>
                  )}
                </td>
                <td className="amount">
                  {editingId === txn.id ? (
                    <input
                      type="text"
                      value={editValues.amount ?? txn.amount}
                      onChange={(e) =>
                        setEditValues((v) => ({
                          ...v,
                          amount: e.target.value,
                        }))
                      }
                    />
                  ) : (
                    <span
                      className={
                        parseFloat(txn.amount) < 0 ? "negative" : "positive"
                      }
                    >
                      {formatAmount(txn.amount)}
                    </span>
                  )}
                </td>
                <td>
                  {editingId === txn.id ? (
                    <select
                      value={editValues.category_id ?? txn.category_id ?? ""}
                      onChange={(e) =>
                        setEditValues((v) => ({
                          ...v,
                          category_id: e.target.value,
                        }))
                      }
                    >
                      <option value="">Uncategorized</option>
                      {categories.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <span
                      className={`categoryBadge ${txn.category_name ? "" : "uncategorized"}`}
                    >
                      {txn.category_name || "Uncategorized"}
                    </span>
                  )}
                </td>
                <td>
                  <span className={`statusBadge ${txn.status}`}>
                    {txn.status}
                  </span>
                  {txn.user_confirmed && (
                    <span className="confirmedBadge" title="User confirmed">
                      ✓
                    </span>
                  )}
                </td>
                <td>
                  {editingId === txn.id ? (
                    <div className="editActions">
                      <button
                        type="button"
                        onClick={() => void saveEdit(txn.id)}
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        className="cancelBtn"
                        onClick={() => {
                          setEditingId(null);
                          setEditValues({});
                        }}
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      className="editBtn"
                      onClick={() => {
                        setEditingId(txn.id);
                        setEditValues({});
                      }}
                    >
                      Edit
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {transactions.length === 0 && !loading && (
              <tr>
                <td colSpan={7} className="emptyState">
                  No transactions found. Upload and process a bank statement to
                  see transactions here.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="pagination">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
          >
            Previous
          </button>
          <span>
            Page {page} of {totalPages}
          </span>
          <button
            type="button"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </button>
        </div>
      )}
    </section>
  );
}
