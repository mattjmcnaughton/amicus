import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Field, IconButton, Markdown, Segmented, inputClass } from ".";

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

it("shows a reply's bold figures, list and table as elements", () => {
  render(
    <Markdown
      text={[
        "You paid **$90.00** of it.",
        "",
        "- Harborline Counseling",
        "- Sunrise Allergy Clinic",
        "",
        "| Provider | Left |",
        "| --- | ---: |",
        "| Cobalt Vision Center | $212.30 |",
      ].join("\n")}
    />,
  );
  expect(screen.getByText("$90.00").tagName).toBe("STRONG");
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  expect(screen.getByRole("columnheader", { name: "Left" })).toBeInTheDocument();
  expect(screen.getByRole("cell", { name: "$212.30" })).toHaveStyle({ textAlign: "right" });
});

it("keeps HTML and links that are not https as the text they were written as", () => {
  const { container } = render(
    <Markdown
      text={
        "<img src=x onerror=alert(1)> [pay now](javascript:alert(1)) and [the plan](https://example.test/sbc)"
      }
    />,
  );
  expect(container.querySelector("img")).toBeNull();
  expect(container).toHaveTextContent(
    "<img src=x onerror=alert(1)> [pay now](javascript:alert(1))",
  );
  const links = screen.getAllByRole("link");
  expect(links).toHaveLength(1);
  expect(links[0]).toHaveAttribute("href", "https://example.test/sbc");
  expect(links[0]).toHaveAttribute("rel", expect.stringContaining("noopener"));
});
