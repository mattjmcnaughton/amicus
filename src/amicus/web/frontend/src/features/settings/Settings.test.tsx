import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ComponentProps } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { People } from "./Settings";

afterEach(cleanup);

it("adds a patient on Enter and clears the box for the next name", async () => {
  const addPerson = vi.fn(async () => {});
  render(
    <People
      people={["Jordan"]}
      actions={{ addPerson } as unknown as ComponentProps<typeof People>["actions"]}
    />,
  );
  const box = screen.getByLabelText("New patient") as HTMLInputElement;
  fireEvent.change(box, { target: { value: " Casey " } });
  // Enter in a text box submits its form; jsdom needs the submit fired on the form.
  fireEvent.submit(box);
  await waitFor(() => expect(box.value).toBe(""));
  expect(addPerson).toHaveBeenCalledWith("Casey");

  // A name already on the Entity is not added twice.
  fireEvent.change(box, { target: { value: "jordan" } });
  fireEvent.submit(box);
  expect(addPerson).toHaveBeenCalledTimes(1);
});
