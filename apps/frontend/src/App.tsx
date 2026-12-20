import { useEffect, useState } from "react";

import type { HealthStatus } from "@bank-analyzer/shared";
import { AiAssistant } from "./AiAssistant";
import { apiBaseUrl } from "./config";
import { Dashboard } from "./Dashboard";
import { StatementUploads } from "./StatementUploads";
import { TransactionReview } from "./TransactionReview";

const initialHealth: HealthStatus = {
  service: "bank-statement-analyzer",
  status: "unknown",
};

type Tab = "upload" | "review" | "dashboard" | "ai";

type Category = {
  id: string;
  name: string;
  kind: string;
  parent_id: string | null;
};

export function App() {
  const [activeTab, setActiveTab] = useState<Tab>("upload");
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
              <StatementUploads />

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
