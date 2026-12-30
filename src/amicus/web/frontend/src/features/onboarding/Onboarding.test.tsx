import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { OnboardingStatus } from "../api";
import { Onboarding, type OnboardingProps, SetupPrompt, resumeAt } from "./Onboarding";

const none: OnboardingStatus = { plan: false, people: false, providers: false, model_key: false };

const props = (over: Partial<OnboardingProps> = {}): OnboardingProps => ({
  status: none,
  skipped: [],
  onSkip: vi.fn(),
  onClose: vi.fn(),
  plans: [],
  planActions: { edit: vi.fn(), confirm: vi.fn(), discard: vi.fn() },
  onUploadSbc: vi.fn(async () => true),
  people: ["Me"],
  actions: {} as OnboardingProps["actions"],
  providers: [],
  onAddProvider: vi.fn(async () => {}),
  onRemoveProvider: vi.fn(async () => {}),
  modelKey: { hint: "a1f9", model: "openai/gpt-6-luna", provider: "OpenRouter" },
  onSaveKey: vi.fn(async () => {}),
  onRemoveKey: vi.fn(async () => {}),
  ...over,
});

afterEach(cleanup);

const heading = () => document.getElementById("setup-step")?.textContent;

describe("resumeAt", () => {
  it("passes over done and skipped steps, and returns to skipped ones when nothing else is left", () => {
    expect(resumeAt({ ...none, model_key: true }, ["people"])).toBe("plan");
    expect(resumeAt({ ...none, plan: true, providers: true }, ["people", "model_key"])).toBe(
      "people",
    );
  });
});

describe("Onboarding", () => {
  it("asks for the key before the coverage it is needed to read, and moves on after a skip", () => {
    const p = props({ status: { ...none, people: true } });
    render(<Onboarding {...p} />);
    expect(heading()).toBe("2. Add your OpenRouter key");
    fireEvent.click(screen.getByRole("button", { name: "Skip for now" }));
    expect(p.onSkip).toHaveBeenCalledWith("model_key");
    expect(heading()).toBe("3. Upload your plan coverage");
  });

  it("keeps showing a read under way, after a reload or a visit to another step", async () => {
    let finish = (_: boolean) => {};
    const sbcReading = new Promise<boolean>((r) => {
      finish = r;
    });
    render(
      <Onboarding {...props({ status: { ...none, people: true, model_key: true }, sbcReading })} />,
    );
    expect(heading()).toBe("3. Upload your plan coverage");
    expect(await screen.findByRole("button", { name: "Reading your SBC…" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /Step 4/ }));
    fireEvent.click(screen.getByRole("button", { name: /Step 3/ }));
    expect(await screen.findByRole("button", { name: "Reading your SBC…" })).toBeDisabled();
    finish(true);
    expect(await screen.findByRole("button", { name: "Upload your SBC" })).toBeEnabled();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("says so when an upload brings no plan", async () => {
    const p = props({
      status: { ...none, people: true, model_key: true },
      onUploadSbc: vi.fn(async () => false),
    });
    const { container } = render(<Onboarding {...p} />);
    const input = container.querySelector<HTMLInputElement>('input[type="file"]');
    fireEvent.change(input as HTMLInputElement, {
      target: { files: [new File(["%PDF"], "sbc.pdf", { type: "application/pdf" })] },
    });
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("couldn't find a plan"),
    );
  });

  it("asks for the key before an upload when a real model has none", () => {
    render(
      <Onboarding
        {...props({
          status: { ...none, people: true },
          skipped: ["model_key"],
          modelKey: { hint: null, model: "openai/gpt-6-luna", provider: "OpenRouter" },
        })}
      />,
    );
    expect(screen.getByRole("button", { name: "Upload your SBC" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Add your key first" }));
    expect(heading()).toBe("2. Add your OpenRouter key");
  });

  it("adds a provider with its kind", async () => {
    const p = props({ status: { ...none, plan: true, people: true, model_key: true } });
    render(<Onboarding {...p} />);
    fireEvent.change(screen.getByLabelText("Provider name"), {
      target: { value: " Cedar Hollow Pharmacy " },
    });
    fireEvent.change(screen.getByLabelText("Kind"), { target: { value: "pharmacy" } });
    fireEvent.click(screen.getByRole("button", { name: "Add provider" }));
    await waitFor(() =>
      expect(p.onAddProvider).toHaveBeenCalledWith({
        name: "Cedar Hollow Pharmacy",
        kind: "pharmacy",
      }),
    );
  });
});

describe("SetupPrompt", () => {
  it("lists what is left, and goes away once everything is done", () => {
    const { rerender } = render(
      <SetupPrompt status={{ ...none, plan: true, model_key: true }} onOpen={() => {}} />,
    );
    expect(screen.getByText("2 of 4 done. Still to do: family, providers.")).toBeInTheDocument();
    rerender(
      <SetupPrompt
        status={{ plan: true, people: true, providers: true, model_key: true }}
        onOpen={() => {}}
      />,
    );
    expect(screen.queryByText(/Finish setting up/)).toBeNull();
  });
});
