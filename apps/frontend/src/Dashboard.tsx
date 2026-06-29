import { useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { apiBaseUrl } from "./config";

type CategoryBreakdown = {
  category_id: string | null;
  category_name: string;
  total: string;
  count: number;
  percentage: string;
};

type DailyPoint = {
  date: string;
  amount: string;
};

type MerchantSummary = {
  name: string;
  total: string;
  count: number;
};

type Analytics = {
  opening_balance: string | null;
  closing_balance: string | null;
  total_income: string;
  total_expenses: string;
  net_cash_flow: string;
  savings_rate: string;
  average_daily_spending: string;
  period_days: number;
  transaction_count: number;
  income_count: number;
  expense_count: number;
  largest_income: string;
  largest_expense: string;
  largest_income_description: string;
  largest_expense_description: string;
  bank_fees: string;
  uncategorized_amount: string;
  uncategorized_count: number;
  average_confidence: string;
  low_confidence_count: number;
  spending_by_category: CategoryBreakdown[];
  income_by_category: CategoryBreakdown[];
  daily_spending: DailyPoint[];
  daily_income: DailyPoint[];
  top_merchants: MerchantSummary[];
  weekday_spending: Record<string, string>;
};

type Transaction = {
  id: string;
  transaction_date: string | null;
  description: string;
  debit_amount: string | null;
  credit_amount: string | null;
  amount: string;
  running_balance: string | null;
  category_name: string | null;
  categorization_confidence: string | null;
  status: string;
};

type TransactionListResponse = {
  transactions: Transaction[];
  total: number;
  total_pages: number;
};

type Recommendation = {
  rule_id: string;
  priority: string;
  title: string;
  explanation: string;
  supporting_calculation: string;
  values: Record<string, string>;
  source_period: string;
  suggested_action: string;
  disclaimer_category: string;
};

type Filters = {
  dateFrom: string;
  dateTo: string;
};

type ChartItem = {
  label: string;
  value: number;
  detail?: string;
};

const weekdays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

function parseMoney(value: string | null | undefined) {
  if (!value) return 0;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function formatMoney(value: string | number | null | undefined) {
  const amount = typeof value === "number" ? value : parseMoney(value);
  return amount.toLocaleString("es-CO", {
    style: "currency",
    currency: "COP",
    maximumFractionDigits: 0,
  });
}

function formatPercent(value: string | number | null | undefined) {
  const amount = typeof value === "number" ? value : parseMoney(value);
  return `${amount.toFixed(1)}%`;
}

function buildParams(filters: Filters) {
  const params = new URLSearchParams();
  if (filters.dateFrom) params.set("date_from", filters.dateFrom);
  if (filters.dateTo) params.set("date_to", filters.dateTo);
  return params;
}

function isExpense(txn: Transaction) {
  return parseMoney(txn.debit_amount) > 0 || parseMoney(txn.amount) < 0;
}

function normalizeDescription(description: string) {
  return description
    .toLowerCase()
    .replace(/[0-9]+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

function BarList({ items, label }: { items: ChartItem[]; label: string }) {
  const max = Math.max(...items.map((item) => Math.abs(item.value)), 0);

  if (items.length === 0 || max <= 0) {
    return <p className="emptyState">No data for this chart yet.</p>;
  }

  return (
    <div className="barList" role="img" aria-label={label}>
      {items.map((item) => (
        <div className="barRow" key={item.label}>
          <div className="barLabel">
            <span>{item.label}</span>
            <strong>{formatMoney(item.value)}</strong>
          </div>
          <div className="barTrack" aria-hidden="true">
            <span
              style={{
                width: `${Math.max((Math.abs(item.value) / max) * 100, 3)}%`,
              }}
            />
          </div>
          {item.detail ? <small>{item.detail}</small> : null}
        </div>
      ))}
    </div>
  );
}

function ChartTable({ items }: { items: ChartItem[] }) {
  if (items.length === 0) return null;

  return (
    <table className="chartTable">
      <thead>
        <tr>
          <th>Label</th>
          <th>Value</th>
          <th>Detail</th>
        </tr>
      </thead>
      <tbody>
        {items.map((item) => (
          <tr key={item.label}>
            <td>{item.label}</td>
            <td>{formatMoney(item.value)}</td>
            <td>{item.detail ?? "-"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function DashboardPanel({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  const titleId = `${title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-title`;

  return (
    <section className="dashboardPanel" aria-labelledby={titleId}>
      <h3 id={titleId}>{title}</h3>
      {children}
    </section>
  );
}

export function Dashboard() {
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [filters, setFilters] = useState<Filters>({ dateFrom: "", dateTo: "" });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = buildParams(filters);

    try {
      const analyticsResp = await fetch(`${apiBaseUrl}/analytics?${params}`);
      if (!analyticsResp.ok) {
        throw new Error(`Analytics failed with status ${analyticsResp.status}`);
      }
      const analyticsData = (await analyticsResp.json()) as Analytics;

      const transactionParams = buildParams(filters);
      transactionParams.set("page_size", "200");
      transactionParams.set("sort_by", "transaction_date");
      transactionParams.set("sort_order", "desc");

      const allTransactions: Transaction[] = [];
      let page = 1;
      let totalPages = 1;
      do {
        transactionParams.set("page", String(page));
        const txnResp = await fetch(
          `${apiBaseUrl}/transactions?${transactionParams}`,
        );
        if (!txnResp.ok) {
          throw new Error(`Transactions failed with status ${txnResp.status}`);
        }
        const txnData = (await txnResp.json()) as TransactionListResponse;
        allTransactions.push(...txnData.transactions);
        totalPages = txnData.total_pages;
        page += 1;
      } while (page <= totalPages && page <= 10);

      const recommendationParams = buildParams(filters);
      const recommendationResp = await fetch(
        `${apiBaseUrl}/recommendations?${recommendationParams}`,
      );
      if (!recommendationResp.ok) {
        throw new Error(
          `Recommendations failed with status ${recommendationResp.status}`,
        );
      }
      const recommendationData =
        (await recommendationResp.json()) as Recommendation[];

      setAnalytics(analyticsData);
      setTransactions(allTransactions);
      setRecommendations(recommendationData);
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Dashboard failed to load",
      );
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    void fetchDashboard();
  }, [fetchDashboard]);

  const activeTransactions = useMemo(
    () =>
      transactions.filter(
        (txn) => txn.status === "active" || txn.status === "split",
      ),
    [transactions],
  );

  const derived = useMemo(() => {
    const expenses = activeTransactions.filter(isExpense);
    const largestTransactions = [...expenses]
      .sort(
        (a, b) =>
          Math.abs(parseMoney(b.amount)) - Math.abs(parseMoney(a.amount)),
      )
      .slice(0, 6);
    const cashWithdrawals = expenses.filter((txn) =>
      /(atm|cajero|retiro|withdrawal)/i.test(txn.description),
    );

    const recurringGroups = new Map<
      string,
      { label: string; count: number; total: number; dates: Set<string> }
    >();
    for (const txn of expenses) {
      const key = normalizeDescription(txn.description);
      if (!key) continue;
      const current =
        recurringGroups.get(key) ??
        ({
          label: txn.description,
          count: 0,
          total: 0,
          dates: new Set<string>(),
        } satisfies {
          label: string;
          count: number;
          total: number;
          dates: Set<string>;
        });
      current.count += 1;
      current.total += Math.abs(parseMoney(txn.amount));
      if (txn.transaction_date) current.dates.add(txn.transaction_date);
      recurringGroups.set(key, current);
    }

    const recurringPayments = [...recurringGroups.values()]
      .filter((group) => group.count >= 2 && group.dates.size >= 2)
      .sort((a, b) => b.total - a.total)
      .slice(0, 6);

    const balancePoints = [...activeTransactions]
      .filter((txn) => txn.running_balance && txn.transaction_date)
      .sort((a, b) =>
        String(a.transaction_date).localeCompare(String(b.transaction_date)),
      )
      .map((txn) => ({
        label: txn.transaction_date ?? "No date",
        value: parseMoney(txn.running_balance),
        detail: txn.description,
      }))
      .slice(-12);

    return {
      largestTransactions,
      cashWithdrawals,
      recurringPayments,
      balancePoints,
    };
  }, [activeTransactions]);

  if (loading && !analytics) {
    return (
      <section className="dashboard">
        <h2>Dashboard</h2>
        <p className="uploadStatus" role="status">
          Loading dashboard data...
        </p>
      </section>
    );
  }

  return (
    <section className="dashboard">
      <div className="dashboardHeader">
        <div>
          <h2>Dashboard</h2>
          <p>
            Local summaries use persisted transactions and ignore excluded rows.
          </p>
        </div>
        <div className="dashboardFilters" aria-label="Dashboard filters">
          <label>
            From
            <input
              type="date"
              value={filters.dateFrom}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  dateFrom: event.target.value,
                }))
              }
            />
          </label>
          <label>
            To
            <input
              type="date"
              value={filters.dateTo}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  dateTo: event.target.value,
                }))
              }
            />
          </label>
          <button type="button" onClick={() => void fetchDashboard()}>
            Refresh
          </button>
        </div>
      </div>

      {error ? <p className="reviewError">{error}</p> : null}

      {!analytics && !loading ? (
        <p className="emptyState">No dashboard data is available yet.</p>
      ) : null}

      {analytics ? (
        <>
          <div className="summaryCards" aria-label="Financial summary">
            <div>
              <span>Income</span>
              <strong>{formatMoney(analytics.total_income)}</strong>
            </div>
            <div>
              <span>Expenses</span>
              <strong>{formatMoney(analytics.total_expenses)}</strong>
            </div>
            <div>
              <span>Net cash flow</span>
              <strong>{formatMoney(analytics.net_cash_flow)}</strong>
            </div>
            <div>
              <span>Savings rate</span>
              <strong>{formatPercent(analytics.savings_rate)}</strong>
            </div>
            <div>
              <span>Transactions</span>
              <strong>{analytics.transaction_count}</strong>
            </div>
            <div>
              <span>Daily spending</span>
              <strong>{formatMoney(analytics.average_daily_spending)}</strong>
            </div>
          </div>

          {analytics.transaction_count === 0 ? (
            <p className="emptyState">
              No active transactions match these filters. Upload or review a
              statement to populate the dashboard.
            </p>
          ) : null}

          <div className="dashboardGrid">
            <DashboardPanel title="Expense Categories">
              <BarList
                label="Expense categories by amount"
                items={analytics.spending_by_category.map((category) => ({
                  label: category.category_name,
                  value: parseMoney(category.total),
                  detail: `${category.count} item(s), ${formatPercent(category.percentage)}`,
                }))}
              />
              <ChartTable
                items={analytics.spending_by_category.map((category) => ({
                  label: category.category_name,
                  value: parseMoney(category.total),
                  detail: `${category.count} item(s)`,
                }))}
              />
            </DashboardPanel>

            <DashboardPanel title="Income Categories">
              <BarList
                label="Income categories by amount"
                items={analytics.income_by_category.map((category) => ({
                  label: category.category_name,
                  value: parseMoney(category.total),
                  detail: `${category.count} item(s), ${formatPercent(category.percentage)}`,
                }))}
              />
              <ChartTable
                items={analytics.income_by_category.map((category) => ({
                  label: category.category_name,
                  value: parseMoney(category.total),
                  detail: `${category.count} item(s)`,
                }))}
              />
            </DashboardPanel>

            <DashboardPanel title="Spending Trend">
              <BarList
                label="Daily spending trend"
                items={analytics.daily_spending.map((point) => ({
                  label: point.date,
                  value: parseMoney(point.amount),
                }))}
              />
            </DashboardPanel>

            <DashboardPanel title="Income vs Expenses">
              <BarList
                label="Income compared with expenses"
                items={[
                  {
                    label: "Income",
                    value: parseMoney(analytics.total_income),
                  },
                  {
                    label: "Expenses",
                    value: parseMoney(analytics.total_expenses),
                  },
                ]}
              />
            </DashboardPanel>

            <DashboardPanel title="Balance Trend">
              <BarList
                label="Running balance trend"
                items={derived.balancePoints}
              />
              {derived.balancePoints.length === 0 ? (
                <dl className="compactFacts">
                  <div>
                    <dt>Opening</dt>
                    <dd>{formatMoney(analytics.opening_balance)}</dd>
                  </div>
                  <div>
                    <dt>Closing</dt>
                    <dd>{formatMoney(analytics.closing_balance)}</dd>
                  </div>
                </dl>
              ) : null}
            </DashboardPanel>

            <DashboardPanel title="Top Merchants">
              <BarList
                label="Top merchants by spending"
                items={analytics.top_merchants.map((merchant) => ({
                  label: merchant.name,
                  value: parseMoney(merchant.total),
                  detail: `${merchant.count} transaction(s)`,
                }))}
              />
            </DashboardPanel>

            <DashboardPanel title="Largest Transactions">
              {derived.largestTransactions.length === 0 ? (
                <p className="emptyState">No expense transactions found.</p>
              ) : (
                <ul className="transactionList">
                  {derived.largestTransactions.map((txn) => (
                    <li key={txn.id}>
                      <span>{txn.description}</span>
                      <strong>
                        {formatMoney(Math.abs(parseMoney(txn.amount)))}
                      </strong>
                    </li>
                  ))}
                </ul>
              )}
            </DashboardPanel>

            <DashboardPanel title="Recurring Payments">
              {derived.recurringPayments.length === 0 ? (
                <p className="emptyState">No repeated payments detected yet.</p>
              ) : (
                <ul className="transactionList">
                  {derived.recurringPayments.map((payment) => (
                    <li key={payment.label}>
                      <span>{payment.label}</span>
                      <strong>
                        {payment.count} times, {formatMoney(payment.total)}
                      </strong>
                    </li>
                  ))}
                </ul>
              )}
            </DashboardPanel>

            <DashboardPanel title="Bank Fees">
              <p className="bigMetric">{formatMoney(analytics.bank_fees)}</p>
              <p className="panelNote">Detected from fee-related categories.</p>
            </DashboardPanel>

            <DashboardPanel title="Cash Withdrawals">
              {derived.cashWithdrawals.length === 0 ? (
                <p className="emptyState">No cash withdrawals detected.</p>
              ) : (
                <ul className="transactionList">
                  {derived.cashWithdrawals.slice(0, 6).map((txn) => (
                    <li key={txn.id}>
                      <span>{txn.description}</span>
                      <strong>
                        {formatMoney(Math.abs(parseMoney(txn.amount)))}
                      </strong>
                    </li>
                  ))}
                </ul>
              )}
            </DashboardPanel>

            <DashboardPanel title="Weekday Heatmap">
              <div className="weekdayGrid">
                {weekdays.map((day) => {
                  const value = parseMoney(analytics.weekday_spending[day]);
                  const max = Math.max(
                    ...weekdays.map((name) =>
                      parseMoney(analytics.weekday_spending[name]),
                    ),
                    0,
                  );
                  const intensity = max > 0 ? value / max : 0;
                  return (
                    <div
                      key={day}
                      style={{ opacity: 0.35 + intensity * 0.65 }}
                      aria-label={`${day}: ${formatMoney(value)}`}
                    >
                      <span>{day.slice(0, 3)}</span>
                      <strong>{formatMoney(value)}</strong>
                    </div>
                  );
                })}
              </div>
            </DashboardPanel>

            <DashboardPanel title="Data Quality">
              <dl className="compactFacts">
                <div>
                  <dt>Uncategorized</dt>
                  <dd>
                    {analytics.uncategorized_count} /{" "}
                    {formatMoney(analytics.uncategorized_amount)}
                  </dd>
                </div>
                <div>
                  <dt>Low confidence</dt>
                  <dd>{analytics.low_confidence_count}</dd>
                </div>
                <div>
                  <dt>Average confidence</dt>
                  <dd>
                    {formatPercent(
                      parseMoney(analytics.average_confidence) * 100,
                    )}
                  </dd>
                </div>
              </dl>
            </DashboardPanel>

            <DashboardPanel title="Reconciliation">
              <p className="bigMetric">
                {analytics.opening_balance || analytics.closing_balance
                  ? "Balances available"
                  : "Preview required"}
              </p>
              <p className="panelNote">
                Upload processing shows the full reconciliation result before
                analytics are used for decisions.
              </p>
            </DashboardPanel>

            <DashboardPanel title="Recommendations">
              {recommendations.length === 0 ? (
                <p className="emptyState">
                  No recommendations for the current filters.
                </p>
              ) : (
                <ul className="recommendationList">
                  {recommendations.map((recommendation) => (
                    <li key={recommendation.rule_id}>
                      <div>
                        <span
                          className={`priorityBadge ${recommendation.priority}`}
                        >
                          {recommendation.priority}
                        </span>
                        <strong>{recommendation.title}</strong>
                      </div>
                      <p>{recommendation.explanation}</p>
                      <small>{recommendation.supporting_calculation}</small>
                      <p>{recommendation.suggested_action}</p>
                    </li>
                  ))}
                </ul>
              )}
            </DashboardPanel>
          </div>
        </>
      ) : null}
    </section>
  );
}
