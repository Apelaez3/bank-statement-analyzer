import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { App } from "./App";

afterEach(() => {
  vi.restoreAllMocks();
});

it("renders the application shell", () => {
  render(<App />);

  expect(
    screen.getByRole("heading", { name: "Bank Statement Analyzer" }),
  ).toBeInTheDocument();
  expect(
    screen.getByText(/Local-first financial analysis/i),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("heading", { name: "Upload statements" }),
  ).toBeInTheDocument();
  expect(screen.getByText(/Files are processed locally/i)).toBeInTheDocument();
});

it("imports every usable PDF in a batch and reports each file's result", async () => {
  const files = [
    {
      original_filename: "first.pdf",
      uploaded_file_id: "first",
      status: "accepted",
    },
    {
      original_filename: "unreadable.pdf",
      uploaded_file_id: "unreadable",
      status: "accepted",
    },
    {
      original_filename: "retry.pdf",
      uploaded_file_id: "retry",
      status: "duplicate",
    },
    {
      original_filename: "repeat.pdf",
      uploaded_file_id: "retry",
      status: "duplicate",
    },
  ];
  const fetchMock = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation((input) => {
      const url = new URL(input instanceof Request ? input.url : input);
      if (url.pathname === "/categories")
        return Promise.resolve(Response.json([]));
      if (url.pathname === "/uploads")
        return Promise.resolve(Response.json({ files }));
      if (url.pathname === "/uploads/unreadable/inspection") {
        return Promise.reject(new Error("Connection interrupted"));
      }
      if (url.pathname.endsWith("/inspection")) {
        return Promise.resolve(
          Response.json({ selectable_text: true, page_count: 1 }),
        );
      }
      if (url.pathname.endsWith("/preview")) {
        return Promise.resolve(
          Response.json({
            transaction_count: 3,
            review_count: 0,
            transactions: [],
          }),
        );
      }
      if (url.pathname.endsWith("/commit")) {
        return Promise.resolve(Response.json({ committed_count: 3 }));
      }
      return Promise.resolve(new Response(null, { status: 503 }));
    });

  render(<App />);
  fireEvent.change(screen.getByLabelText("PDF files"), {
    target: {
      files: files.map((file) => new File([], file.original_filename)),
    },
  });
  const uploadPanel = screen.getByRole("region", { name: "Upload statements" });
  fireEvent.click(within(uploadPanel).getByRole("button", { name: "Upload" }));

  expect(
    await screen.findByText(/Batch complete · 2 of 4/),
  ).toBeInTheDocument();
  expect(
    screen.getAllByText("3 transactions available in Review"),
  ).toHaveLength(2);
  expect(screen.getByText("Could not inspect this PDF")).toBeInTheDocument();
  expect(screen.getByText("Repeated file in this batch")).toBeInTheDocument();
  expect(
    fetchMock.mock.calls.filter(([url]) =>
      (url instanceof Request ? url.url : url.toString()).endsWith("/commit"),
    ),
  ).toEqual([
    [
      expect.stringContaining("/uploads/first/transactions/commit"),
      { method: "POST" },
    ],
    [
      expect.stringContaining("/uploads/retry/transactions/commit"),
      { method: "POST" },
    ],
  ]);

  fireEvent.click(
    screen.getByRole("button", { name: "View details for retry.pdf" }),
  );
  expect(
    screen.getByRole("heading", { name: "Processing Results · retry.pdf" }),
  ).toBeInTheDocument();
});

it("loads dashboard data from the local API", async () => {
  const fetchMock = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation((input) => {
      const url = input instanceof Request ? input.url : input.toString();
      if (url.includes("/analytics")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              opening_balance: null,
              closing_balance: null,
              total_income: "5000000.00",
              total_expenses: "350000.00",
              net_cash_flow: "4650000.00",
              savings_rate: "93.00",
              average_daily_spending: "11666.67",
              period_days: 30,
              transaction_count: 3,
              income_count: 1,
              expense_count: 2,
              largest_income: "5000000.00",
              largest_expense: "250000.00",
              largest_income_description: "NOMINA",
              largest_expense_description: "ARRENDAMIENTO",
              bank_fees: "25000.00",
              uncategorized_amount: "0.00",
              uncategorized_count: 0,
              average_confidence: "0.95",
              low_confidence_count: 0,
              spending_by_category: [
                {
                  category_id: "cat-food",
                  category_name: "Groceries",
                  total: "100000.00",
                  count: 1,
                  percentage: "28.57",
                },
              ],
              income_by_category: [
                {
                  category_id: "cat-salary",
                  category_name: "Salary",
                  total: "5000000.00",
                  count: 1,
                  percentage: "100.00",
                },
              ],
              daily_spending: [{ date: "2026-06-05", amount: "100000.00" }],
              daily_income: [{ date: "2026-06-01", amount: "5000000.00" }],
              top_merchants: [
                { name: "SUPERMERCADO", total: "100000.00", count: 1 },
              ],
              weekday_spending: { Friday: "100000.00" },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/recommendations")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                rule_id: "high_bank_fees",
                priority: "medium",
                title: "Bank fees are notable",
                explanation: "Fee-related categories are above the threshold.",
                supporting_calculation:
                  "bank_fees and bank_fees / total_expenses * 100",
                values: { bank_fees: "25000.00" },
                source_period: "2026-06-01 to 2026-06-30",
                suggested_action: "Review fee transactions.",
                disclaimer_category: "financial_observation",
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }

      return Promise.resolve(
        new Response(
          JSON.stringify({
            transactions: [
              {
                id: "txn-1",
                transaction_date: "2026-06-05",
                description: "SUPERMERCADO",
                debit_amount: "100000.00",
                credit_amount: null,
                amount: "-100000.00",
                running_balance: "900000.00",
                category_name: "Groceries",
                categorization_confidence: "0.95",
                status: "active",
              },
            ],
            total: 1,
            page: 1,
            page_size: 200,
            total_pages: 1,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });

  render(<App />);

  fireEvent.click(screen.getByRole("button", { name: "Dashboard" }));

  await waitFor(() => {
    expect(
      screen.getByRole("heading", { name: "Expense Categories" }),
    ).toBeInTheDocument();
  });

  expect(screen.getAllByText("Groceries").length).toBeGreaterThan(0);
  expect(screen.getAllByText("Salary").length).toBeGreaterThan(0);
  expect(screen.getAllByText(/SUPERMERCADO/).length).toBeGreaterThan(0);
  expect(screen.getByText("Bank fees are notable")).toBeInTheDocument();
  expect(fetchMock).toHaveBeenCalledWith(
    expect.stringContaining("/analytics?"),
  );
  expect(fetchMock).toHaveBeenCalledWith(
    expect.stringContaining("/transactions?"),
  );
  expect(fetchMock).toHaveBeenCalledWith(
    expect.stringContaining("/recommendations?"),
  );
});
