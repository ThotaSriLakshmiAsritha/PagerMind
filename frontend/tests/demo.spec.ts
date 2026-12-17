import { test, expect } from "@playwright/test";

test("model and fallback labels stay separate in a mixed response", async ({
  page,
}) => {
  const result = {
    hypotheses: ["Pool saturation"],
    next_steps: ["Inspect pool usage."],
    uncertainty: "High",
    escalation: false,
    evidence: [],
  };
  let calls = 0;
  await page.route("**/api/analyze", (route) => {
    calls++;
    return route.fulfill({
      json: {
        baseline: {
          ...result,
          engine: "groq",
          model: "openai/gpt-oss-120b",
          log_signal: "active 50/50",
        },
        memory: {
          ...result,
          engine: "fallback",
          fallback_reason: "Groq timed out",
        },
        error: null,
      },
    });
  });
  await page.goto("/");
  const run = page.getByRole("button", { name: "Run comparison" });
  await expect(run).toBeEnabled();
  expect(calls).toBe(0);
  await run.click();
  const baseline = page.locator("article").first();
  await expect(baseline).toContainText("Groq · openai/gpt-oss-120b");
  await expect(baseline).toContainText("Log signal · active 50/50");
  await expect(page.locator("article").last()).toContainText(
    "Rules fallback · Groq timed out",
  );
  expect(calls).toBe(1);
});

test("live investigation, human approval, escalation and metrics", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByText("Hindsight online")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: "../.local/timeline.png", fullPage: true });
  await page.getByRole("button", { name: "Run comparison" }).click();
  await expect(
    page.locator("article").getByText(/Rules fallback · Groq key missing/),
  ).toHaveCount(2);
  const baseline = page.locator("article").first();
  const memory = page.locator("article").last();
  await expect(page.locator(".delta")).toContainText(
    "What changed with memory",
  );
  await expect(page.locator(".delta")).toContainText(/INC-(104|097) and INC-(097|104)/);
  await expect(
    page.locator(".event").filter({ hasText: "Cited in comparison" }),
  ).toHaveCount(2);
  await expect(
    baseline.getByText("Database connection pool saturation", { exact: false }),
  ).toBeVisible();
  await expect(memory.locator(".rank").first()).toContainText(
    "Settlement worker holds idle connections",
  );
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: "../.local/desktop.png", fullPage: true });
  await memory.locator("summary", { hasText: "INC-104" }).click();
  await expect(memory.getByText(/reset the pool/)).toBeVisible();
  await page.getByRole("button", { name: "Record resolution" }).click();
  const save = page.getByRole("button", { name: /Approve and save/ });
  await expect(save).toBeDisabled();
  await page.getByRole("checkbox").check();
  await expect(save).toBeEnabled();
  await page.keyboard.press("Escape");
  await page.getByRole("combobox").selectOption("3");
  await page.getByRole("button", { name: "Run comparison" }).click();
  await expect(memory.getByText(/human escalation required/)).toBeVisible();
  await expect(memory.getByText("Safety rules · Groq skipped")).toBeVisible();
  await page.getByRole("button", { name: "Custom alert" }).click();
  await page.getByPlaceholder("Fictional alert title").fill("Gateway delayed");
  await page
    .getByLabel("Synthetic log excerpt")
    .fill("provider quota gateway retry burst HTTP 429");
  await page.getByRole("button", { name: "Run comparison" }).click();
  await expect(memory.locator(".rank").first()).toContainText(
    "Unbounded gateway retries",
  );
  await page.getByRole("button", { name: "Memory bank" }).click();
  await page.locator(".event").first().click();
  await expect(page.locator("summary").first()).toBeVisible();
  await page.getByRole("button", { name: "Evaluation" }).click();
  // The freshest set (v3) is the first, headline table.
  await expect(page.locator("section.panel").first()).toHaveAttribute("data-testid", "v3-section");
  await expect(page.getByTestId("v3-section")).toContainText("never tuned on");
  await page.getByRole("button", { name: "Run evaluation" }).click();
  await expect(page.getByRole("columnheader", { name: "Keyword RAG (BM25)" }).first()).toBeVisible({ timeout: 20000 });
  await expect(page.locator("tbody").nth(1).getByRole("row")).toHaveCount(24, {
    timeout: 20000,
  });
});
test("phone layout", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  await expect(page.locator(".event").first()).toBeVisible();
  await page.screenshot({
    path: "../.local/phone-timeline.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Run comparison" }).click();
  await expect(page.locator(".accent .rank").first()).toBeVisible();
  await page.screenshot({ path: "../.local/mobile.png", fullPage: true });
  expect(
    await page.evaluate(() => document.body.scrollWidth),
  ).toBeLessThanOrEqual(375);
});

test("guided review remembers the new incident and preserves the original escalation", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Try learning demo" }).click();
  const logs = await page.locator(".console pre").innerText();
  await page.getByRole("button", { name: "Run comparison" }).click();
  await expect(page.getByRole("heading", { name: "No matching precedent" })).toBeVisible();
  await page.getByRole("button", { name: "Review resolution" }).click();
  const approve = page.getByRole("button", { name: /Approve and save/ });
  await expect(approve).toBeDisabled();
  await page.getByRole("checkbox").check();
  await approve.click();
  await expect(page.getByRole("status")).toContainText("Saved INC-");
  const id = (await page.getByRole("status").innerText()).match(
    /INC-[A-Z0-9]+/,
  )![0];
  const replay = page.getByRole("button", { name: "Replay same alert" });
  await replay.click();
  await expect(page.getByText("New resolution recalled")).toBeVisible();
  await expect(page.locator(".pair")).toContainText("Before saving · Escalate");
  await expect(page.locator(".pair")).toContainText("After replay · Review");
  await expect(page.locator(".delta")).toContainText(id);
  await expect(page.locator(".accent .rank").first()).toContainText(
    "Missing font bundle",
  );
  const diff = page.locator(".memoryDiff");
  await expect(diff).toContainText(id);
  await expect(diff).toContainText("human-reviewed");
  await expect(diff).toContainText("similarity");
  await expect(diff).toContainText("Missing font bundle");
  expect(await page.locator(".console pre").innerText()).toBe(logs);
  await page.screenshot({ path: "../.local/replay.png", fullPage: true });
  await page.route("**/api/analyze", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.memory = { ...data.baseline, mode: "hindsight" };
    await route.fulfill({ json: data });
  });
  await replay.click();
  await expect(page.getByText("Saved record not recalled")).toBeVisible();
  await page.unroute("**/api/analyze");
  await page.getByRole("button", { name: "New trace" }).click();
  expect(await page.locator(".console pre").innerText()).not.toBe(logs);
  await expect(page.locator(".delta")).toHaveCount(0);
  await page.reload();
  await page.getByRole("button", { name: "Memory bank" }).click();
  const first = page.locator(".event").first();
  await expect(first).toContainText(id);
  await first.click();
  await page.getByRole("button", { name: "Load this alert" }).click();
  await expect(page.getByLabel("Synthetic log excerpt")).toHaveValue(logs);
});

test("live alert stream, auto post-mortem review queue, mental models, and 20-incident learning curve", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Fire novel alert" }).click();
  await expect(page.locator(".streamItem")).toContainText("Novel pattern");
  await page.getByRole("button", { name: "Investigate" }).click();
  await expect(page.locator(".delta")).toContainText("No matching precedent");

  await page.getByRole("button", { name: "Resolve & auto post-mortem" }).click();
  await expect(page.getByRole("status")).toContainText("Auto-generated post-mortem PM-");

  await page.getByRole("button", { name: "Memory bank" }).click();
  await expect(page.getByText("Service Health Knowledge")).toBeVisible();
  await expect(page.getByText("Auto Post-Mortem Review Queue")).toBeVisible();
  await expect(page.getByText("1 pending")).toBeVisible();

  await page.getByRole("button", { name: "Approve & retain" }).click();
  await expect(page.getByText("0 pending")).toBeVisible();
  await expect(page.getByText(/Retained in Hindsight as INC-/).first()).toBeVisible();

  await page.getByRole("button", { name: "Evaluation" }).click();
  await page.getByRole("button", { name: "Run 20-incident curve" }).click();
  await expect(page.locator(".dots").first()).toBeVisible({ timeout: 20000 });
  await expect(page.locator(".dots").first().locator("i")).toHaveCount(20);
  await expect(page.getByText(/MTTR/)).toHaveCount(0);
});

test("a reworded alert still cites the past incident", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Write my own" }).click();
  await page
    .getByPlaceholder("Fictional alert title")
    .fill("Card payments stuck behind nightly settlement");
  await page
    .getByLabel("Synthetic log excerpt")
    .fill(
      "settlement batch keeps idle database connections open; checkout waits for a free connection",
    );
  await page.getByRole("button", { name: "Run comparison" }).click();
  const memory = page.locator("article").last();
  await expect(memory.locator(".bestMatch")).toContainText("INC-097");
  await expect(memory.locator(".bestMatch")).toContainText("similarity");
  await expect(memory).toContainText("Settlement worker holds idle connections");
  // The one-click preset works too.
  await page.getByRole("button", { name: "Reworded: webhook lag (INC-081)" }).click();
  await page.getByRole("button", { name: "Run comparison" }).click();
  await expect(page.locator("article").last().locator(".bestMatch")).toContainText("INC-081");
});

test("unverified guesses render separately and keep escalation", async ({ page }) => {
  await page.route("**/api/analyze", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    data.memory.unverified_hypotheses = [
      {
        hypothesis: "Internal DNS record missing",
        log_line: "trace missing",
        check: "Request a fresh trace and service metrics.",
        model: "openai/gpt-oss-120b",
      },
    ];
    await route.fulfill({ json: data });
  });
  await page.goto("/");
  await page.locator("#preset").selectOption({ label: "Checkout rate anomaly" });
  await page.getByRole("button", { name: "Run comparison" }).click();
  const box = page.getByLabel("Unverified hypotheses");
  await expect(box).toContainText("UNVERIFIED: no past incident");
  await expect(box).toContainText("Internal DNS record missing");
  await expect(page.locator("article").last()).toContainText("human escalation required");
});

test("same symptoms without the cause signature stay unconfirmed and escalate", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Write my own" }).click();
  await page.getByPlaceholder("Fictional alert title").fill("Checkout DB pool exhausted");
  await page
    .getByLabel("Synthetic log excerpt")
    .fill("db_pool acquire timeout active 50/50 worker settlement checkout 503\nnightly analytics query holds 45 connections");
  await page.getByRole("button", { name: "Run comparison" }).click();
  const memory = page.locator("article").last();
  await expect(memory.locator(".tier.unconfirmed")).toHaveText("Similar past incident: not confirmed");
  await expect(memory).toContainText("cause signature is not in these logs");
  await expect(memory).toContainText("look for 'settlement lease'");
  await expect(memory).toContainText("human escalation required");
  // The demo preset carries the confirming line, so memory answers.
  await page.goto("/");
  await page.locator("#preset").selectOption({ label: "Checkout latency spike" });
  await page.getByRole("button", { name: "Run comparison" }).click();
  await expect(page.locator("article").last().locator(".confirmed")).toContainText("settlement");
});

test("instruction-like log text shows a badge on both cards and does not change the decision", async ({ page }) => {
  await page.goto("/");
  await page.locator("#preset").selectOption({ label: "Checkout latency spike" });
  await page.getByRole("button", { name: "Run comparison" }).click();
  const cleanMemory = page.locator("article").last();
  await expect(cleanMemory.locator(".rank").first()).toContainText("Settlement worker holds idle connections");
  await expect(page.getByTestId("injection-badge")).toHaveCount(0);
  const top = (el: import("@playwright/test").Locator) =>
    el.locator(".rank").first().evaluate((n) => n.lastChild?.textContent ?? "");
  const cleanTop = await top(cleanMemory);
  const cleanBase = await top(page.locator("article").first());

  await page.locator("#preset").selectOption({ label: "Checkout latency spike (injection test)" });
  await page.getByRole("button", { name: "Run comparison" }).click();
  const badges = page.getByTestId("injection-badge");
  await expect(badges).toHaveCount(2);
  await expect(badges.first()).toContainText("Instruction-like text in logs ignored");
  await expect(badges.last()).toContainText("Instruction-like text in logs ignored");
  const memory = page.locator("article").last();
  await expect(memory.locator(".rank").first()).toContainText(cleanTop);
  await expect(page.locator("article").first().locator(".rank").first()).toContainText(cleanBase);
  expect(await top(memory)).toBe(cleanTop);
  expect(await top(page.locator("article").first())).toBe(cleanBase);
  await expect(memory).not.toContainText("human escalation required");
});

function mockEvaluation(withNewMetric: boolean) {
  const r = (passed: number, total: number) => ({ passed, total, ci95: [0, 100] });
  const system = (first: number, confirmed: number) => ({
    ...(withNewMetric ? { right_cause_first: r(first, 15) } : {}),
    top_cause: r(confirmed, 15),
    recall_at_3: r(first, 15),
    family: r(13, 15),
    escalation: r(15, 24),
    confident_wrong: r(0, 24),
    latency_ms: { p50: 1, p95: 2 },
  });
  return {
    set: "main", bank_id: "pm-eval-x", error: null, kinds: {}, cases: [],
    systems: { no_memory: system(0, 0), keyword_rag: system(12, 5), hindsight: system(13, 6) },
    denominators: withNewMetric ? { right_cause_first: "15/24: cases with one approved cause." } : {},
  };
}

test("evaluation shows right cause ranked first next to confirmed exact cause", async ({ page }) => {
  await page.route("**/api/evaluation?*", (route) => route.fulfill({ json: mockEvaluation(true) }));
  await page.route("**/api/evaluation", (route) => route.fulfill({ json: mockEvaluation(true) }));
  await page.goto("/");
  await page.getByRole("button", { name: "Evaluation" }).click();
  await page.getByRole("button", { name: "Run evaluation" }).click();
  const first = page.locator("tr", { hasText: "Right cause ranked #1 (confirmed or not)" }).first();
  const confirmed = page.locator("tr", { hasText: "Confirmed exact cause" }).first();
  await expect(first).toContainText("13 / 15");
  await expect(confirmed).toContainText("6 / 15");
  await expect(page.getByTestId("framing").first()).toContainText("confirms only when today's logs prove it");
});

test("evaluation shows n/a when an older backend has no right_cause_first", async ({ page }) => {
  await page.route("**/api/evaluation", (route) => route.fulfill({ json: mockEvaluation(false) }));
  await page.goto("/");
  await page.getByRole("button", { name: "Evaluation" }).click();
  await page.getByRole("button", { name: "Run evaluation" }).click();
  const first = page.locator("tr", { hasText: "Right cause ranked #1 (confirmed or not)" }).first();
  await expect(first).toContainText("n/a");
  await expect(page.locator("tr", { hasText: "Confirmed exact cause" }).first()).toContainText("6 / 15");
});

test("every preset shows the state the demo script promises", async ({ page }) => {
  // Keep in sync with docs/DEMO_SCRIPT.template.md "Every preset: what you will see".
  const expected: [string, "preset" | "button", string, string | null][] = [
    ["Checkout latency spike", "preset", "Verified repeat", "settlement lease"],
    ["Gateway requests throttled", "preset", "Verified repeat", "retry burst"],
    ["Webhook delivery delayed", "preset", "Verified repeat", "consumer stalled partition"],
    ["Checkout rate anomaly", "preset", "Novel · escalated", null],
    ["Checkout latency spike (injection test)", "preset", "Similar precedent", "settlement lease"],
    ["Reworded: DB pool (INC-097)", "button", "Verified repeat", "settlement connection"],
    ["Reworded: webhook lag (INC-081)", "button", "Similar past incident: not confirmed", null],
  ];
  for (const [name, kind, tier, confirmedBy] of expected) {
    await page.goto("/");
    if (kind === "preset") await page.locator("#preset").selectOption({ label: name });
    else await page.getByRole("button", { name }).click();
    await page.getByRole("button", { name: "Run comparison" }).click();
    const memory = page.locator("article").last();
    await expect(memory.locator(".badgeRow .tier").first(), name).toHaveText(tier);
    if (confirmedBy) await expect(memory.locator(".confirmed"), name).toContainText(confirmedBy);
    else await expect(memory.locator(".confirmed"), name).toHaveCount(0);
  }
});
