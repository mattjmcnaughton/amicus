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

it("saves a rename on Enter and closes the row", async () => {
  const renamePerson = vi.fn(async () => {});
  render(
    <People
      people={["Me", "Casey"]}
      actions={{ renamePerson } as unknown as ComponentProps<typeof People>["actions"]}
    />,
  );
  fireEvent.click(screen.getAllByRole("button", { name: "Rename" })[0]);
  const box = screen.getByLabelText("Name") as HTMLInputElement;
  expect(box.value).toBe("Me");

  // Another patient's name is refused, and the row stays open to correct it.
  fireEvent.change(box, { target: { value: "casey" } });
  fireEvent.submit(box);
  expect(renamePerson).not.toHaveBeenCalled();

  fireEvent.change(box, { target: { value: " Jordan " } });
  fireEvent.submit(box);
  await waitFor(() => expect(screen.queryByLabelText("Name")).toBeNull());
  expect(renamePerson.mock.calls).toEqual([["Me", "Jordan"]]);
});
