import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { Kit } from "../../kit";
import { ApiError } from "../api";
import { ReportBug } from "./ReportBug";

beforeAll(() => {
  // jsdom has no modal dialogs.
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
});

const renderButton = (onFile: Parameters<typeof ReportBug>[0]["onFile"]) =>
  render(
    <Kit>
      <ReportBug screen="settings" onFile={onFile} />
    </Kit>,
  );

afterEach(cleanup);

describe("ReportBug", () => {
  it("opens on Ctrl + . and files the note with the screen's diagnostics", async () => {
    const onFile = vi.fn().mockResolvedValue({});
    renderButton(onFile);
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.keyDown(window, { key: ".", ctrlKey: true });

    fireEvent.click(screen.getByLabelText("Idea"));
    fireEvent.change(screen.getByLabelText("What happened?"), {
      target: { value: "  Add a dark mode  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save report" }));

    await screen.findByText(/Report saved/);
    expect(onFile).toHaveBeenCalledOnce();
    const [kind, note, context] = onFile.mock.calls[0];
    expect([kind, note, context.screen]).toEqual(["idea", "Add a dark mode", "settings"]);
    expect(screen.getByLabelText("What happened?")).toHaveValue("");
  });

  it("keeps the note and shows why when saving fails", async () => {
    const onFile = vi.fn().mockRejectedValue(new ApiError(503, "Amicus could not save that."));
    renderButton(onFile);
    fireEvent.click(screen.getByRole("button", { name: "Report a bug" }));
    const field = screen.getByLabelText("What happened?");
    fireEvent.change(field, { target: { value: "Totals jump on refresh" } });
    fireEvent.keyDown(field, { key: "Enter", metaKey: true });

    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("could not save"));
    expect(field).toHaveValue("Totals jump on refresh");
  });
});
