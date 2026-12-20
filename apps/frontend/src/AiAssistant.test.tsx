import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { AiAssistant } from "./AiAssistant";

afterEach(() => {
  vi.restoreAllMocks();
});

it("renders the calculated answer and its supporting data", async () => {
  const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    Response.json({
      source: "analytics",
      result: {
        answer: "Gastaste $54.000 en restaurantes.",
        supporting_data: ["Periodo: noviembre de 2026"],
        limitations: ["Registro al cierre de noviembre"],
      },
    }),
  );
  render(<AiAssistant />);

  const question = "¿Cuánto gasté en restaurantes en noviembre?";
  fireEvent.change(screen.getByLabelText("Question"), {
    target: { value: question },
  });
  fireEvent.click(screen.getByRole("button", { name: "Ask" }));

  expect(screen.getByRole("button", { name: "Ask" })).toBeDisabled();
  expect(
    await screen.findByText("Gastaste $54.000 en restaurantes."),
  ).toBeVisible();
  expect(screen.getByText("Calculated from your transactions")).toBeVisible();
  fireEvent.click(screen.getByText("Supporting data"));
  expect(screen.getByText("Periodo: noviembre de 2026")).toBeVisible();
  expect(screen.getByText("Registro al cierre de noviembre")).toBeVisible();
  expect(fetchMock).toHaveBeenCalledWith(
    expect.stringContaining("/ai/chat"),
    expect.objectContaining({ body: JSON.stringify({ question }) }),
  );
});

it("shows the API's provider error next to the failed request", async () => {
  const message = "Ollama is unavailable. Check that it is running.";
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    Response.json({ error: { message } }, { status: 503 }),
  );
  render(<AiAssistant />);

  const chat = screen.getByRole("region", { name: "Financial Chat" });
  fireEvent.change(within(chat).getByLabelText("Question"), {
    target: { value: "Explica mis tendencias" },
  });
  fireEvent.click(within(chat).getByRole("button", { name: "Ask" }));

  expect(await within(chat).findByText(message)).toBeVisible();
  expect(within(chat).getByRole("button", { name: "Ask" })).toBeEnabled();
});

it("lets the user correct or dismiss suggestions", async () => {
  const suggestions = [
    {
      normalized_merchant: "panes",
      merchant: "Panes",
      category: "Groceries",
      kind: "expense",
      transaction_ids: ["t1", "t2"],
    },
    {
      normalized_merchant: "otro",
      merchant: "Otro",
      category: "Other Expenses",
      kind: "expense",
      transaction_ids: ["t3"],
    },
  ];
  const fetchMock = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation((input) => {
      const url = new URL(input instanceof Request ? input.url : input);
      if (url.pathname === "/categories") {
        return Promise.resolve(
          Response.json([
            { id: "food", name: "Dining", kind: "expense" },
            { id: "salary", name: "Salary", kind: "income" },
          ]),
        );
      }
      if (url.pathname === "/ai/classify-transactions") {
        return Promise.resolve(
          Response.json({
            total_transactions: 3,
            unique_merchants: 2,
            cached_merchants: 0,
            ai_requests: 1,
            classifications: suggestions,
          }),
        );
      }
      return Promise.resolve(Response.json({ updated_count: 2 }));
    });
  render(<AiAssistant />);

  fireEvent.click(screen.getByRole("button", { name: "Suggest Categories" }));
  const category = await screen.findByLabelText("Category for Panes");
  expect(within(category).queryByText("Salary")).toBeNull();
  expect(fetchMock).toHaveBeenCalledWith(
    expect.stringContaining("/ai/classify-transactions"),
    expect.objectContaining({ body: "{}" }),
  );
  fireEvent.change(category, { target: { value: "food" } });
  fireEvent.click(
    screen.getByRole("button", { name: "Accept category for Panes" }),
  );

  expect(await screen.findByText("2 transactions categorized.")).toBeVisible();
  expect(fetchMock).toHaveBeenCalledWith(
    expect.stringContaining("/ai/classify-transactions/review"),
    expect.objectContaining({
      body: JSON.stringify({
        normalized_merchant: "panes",
        transaction_ids: ["t1", "t2"],
        action: "accept",
        category_id: "food",
      }),
    }),
  );

  fireEvent.click(
    screen.getByRole("button", { name: "Dismiss suggestion for Otro" }),
  );
  expect(await screen.findByText("No suggestions to review.")).toBeVisible();
  expect(fetchMock).toHaveBeenCalledWith(
    expect.stringContaining("/ai/classify-transactions/review"),
    expect.objectContaining({
      body: JSON.stringify({
        normalized_merchant: "otro",
        transaction_ids: ["t3"],
        action: "reject",
      }),
    }),
  );
});
