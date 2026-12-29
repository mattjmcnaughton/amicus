import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Field, IconButton, Segmented, inputClass } from ".";

afterEach(cleanup);

it("names a field's control by its label and describes it by its error, not its hint", () => {
  render(
    <Field label="Amount paid" hint="What left your pocket." error="Enter an amount.">
      {(control) => <input {...control} className={inputClass} />}
    </Field>,
  );
  const input = screen.getByLabelText("Amount paid");
  expect(input).toHaveAccessibleDescription("Enter an amount.");
  expect(input).toBeInvalid();
});

it("describes a valid field by its hint", () => {
  render(
    <Field label="Billed amount" hint="What the provider charged.">
      {(control) => <input {...control} className={inputClass} />}
    </Field>,
  );
  const input = screen.getByLabelText("Billed amount");
  expect(input).toHaveAccessibleDescription("What the provider charged.");
  expect(input).toBeValid();
});

it("reports the choice picked in a segmented control, which is a named radio group", () => {
  const onChange = vi.fn();
  render(
    <Segmented
      legend="Show"
      hideLegend
      value="all"
      onChange={onChange}
      options={[
        ["all", "All"],
        ["waiting", "Waiting"],
      ]}
    />,
  );
  expect(screen.getByRole("group", { name: "Show" })).toBeInTheDocument();
  expect(screen.getByRole("radio", { name: "All" })).toBeChecked();
  fireEvent.click(screen.getByRole("radio", { name: "Waiting" }));
  expect(onChange).toHaveBeenCalledWith("waiting");
});

it("gives an icon button its spoken label", () => {
  render(<IconButton icon="attach" label="Attach a file" />);
  expect(screen.getByRole("button", { name: "Attach a file" })).toBeInTheDocument();
});
