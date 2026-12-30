import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, expect, it, vi } from "vitest";
import { checkinDone, checkinDue, checkinSchedule } from "../../stories/mocks/checkin";
import { ApiError } from "../api";
import { CheckinCard } from "./CheckinCard";
import { CheckinSettings } from "./CheckinSettings";
import { CheckinSheet } from "./CheckinSheet";
import { useCheckin } from "./useCheckin";

beforeAll(() => {
  // jsdom has no modal dialogs; opening is all the sheet needs.
  HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
    this.open = true;
  };
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

/** The sheet on the real hook, with fetch answering from the synthetic week. */
function LiveSheet() {
  const c = useCheckin("e1");
  return (
    <CheckinSheet
      checkin={c.checkin}
      error={c.error}
      onNoVisits={c.noVisits}
      onUndo={c.undo}
      onAddVisit={c.addVisit}
      onOpenChat={() => {}}
      onClose={() => {}}
    />
  );
}

function renderLive() {
  const fetch = vi.fn(async (_path: string, init?: RequestInit) => {
    const body =
      init?.method === "PUT" ? checkinDue.current : init?.method === "POST" ? {} : checkinDue;
    return new Response(JSON.stringify(body), { status: 200 });
  });
  vi.stubGlobal("fetch", fetch);
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <LiveSheet />
    </QueryClientProvider>,
  );
  return fetch;
}

const row = async (name: string) => screen.findByRole("listitem", { name });

it("shows each person's status as a pill and the week's progress", () => {
  render(
    <CheckinSheet
      checkin={checkinDue}
      onNoVisits={async () => {}}
      onUndo={async () => {}}
      onAddVisit={async () => {}}
      onOpenChat={() => {}}
      onClose={() => {}}
    />,
  );
  expect(screen.getByText("Week of Dec 6–12 · 1 of 3 answered")).toBeInTheDocument();
  expect(
    within(screen.getByRole("listitem", { name: "Jordan" })).getByText("Not answered"),
  ).toBeInTheDocument();
  expect(
    within(screen.getByRole("listitem", { name: "Casey" })).getByText("Not answered"),
  ).toBeInTheDocument();
  expect(
    within(screen.getByRole("listitem", { name: "Robin" })).getByText("1 visit recorded"),
  ).toBeInTheDocument();
});

it("lists missed earlier weeks once this week is done, with counts in the pills", () => {
  render(
    <CheckinSheet
      checkin={checkinDone}
      onNoVisits={async () => {}}
      onUndo={async () => {}}
      onAddVisit={async () => {}}
      onOpenChat={() => {}}
      onClose={() => {}}
    />,
  );
  expect(screen.getByText("Week of Dec 6–12 · Done")).toBeInTheDocument();
  expect(screen.getByText("2 visits recorded")).toBeInTheDocument();
  expect(screen.getByText("Earlier weeks not finished (2)")).toBeInTheDocument();
  const weeks = screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"));
  expect(weeks).toEqual(["Week of Nov 29–Dec 5", "Week of Nov 22–28"]);
});

it("answers No visits with a PUT for that person and week", async () => {
  const fetch = renderLive();
  fireEvent.click(within(await row("Jordan")).getByRole("button", { name: "No visits" }));
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(
      "/api/entities/e1/checkin/2026-12-12/people/Jordan",
      expect.objectContaining({ method: "PUT" }),
    ),
  );
});

it("posts a visit's date of service, patient and summary, then refetches the check-in", async () => {
  const fetch = renderLive();
  const jordan = await row("Jordan");
  fireEvent.click(within(jordan).getByRole("button", { name: "Had a visit" }));
  // Required: nothing is sent without a summary.
  fireEvent.click(within(jordan).getByRole("button", { name: "Save visit" }));
  expect(within(jordan).getByLabelText("Summary")).toBeInvalid();
  expect(within(jordan).getByLabelText("Date of service")).toHaveValue("2026-12-12");
  expect(within(jordan).getByLabelText("Patient")).toHaveValue("Jordan");
  fireEvent.change(within(jordan).getByLabelText("Date of service"), {
    target: { value: "2026-12-09" },
  });
  fireEvent.change(within(jordan).getByLabelText("Summary"), {
    target: { value: "Office visit at Example Parkway Pediatrics" },
  });
  fireEvent.click(within(jordan).getByRole("button", { name: "Save visit" }));
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(3));
  const [path, init] = fetch.mock.calls[1];
  expect(path).toBe("/api/entities/e1/visits");
  expect(init?.method).toBe("POST");
  expect(JSON.parse(init?.body as string)).toEqual({
    date: "2026-12-09",
    patient: "Jordan",
    summary: "Office visit at Example Parkway Pediatrics",
  });
  expect(fetch.mock.calls[2][0]).toBe("/api/entities/e1/checkin");
});

it("shows the card only while the check-in is due or overdue", () => {
  const { container, rerender } = render(
    <CheckinCard week={checkinDone.current} onOpen={() => {}} />,
  );
  expect(container).toBeEmptyDOMElement();
  rerender(<CheckinCard onOpen={() => {}} />);
  expect(container).toBeEmptyDOMElement();
  const onOpen = vi.fn();
  rerender(<CheckinCard week={checkinDue.current} onOpen={onOpen} />);
  fireEvent.click(screen.getByRole("button", { name: "Check in" }));
  expect(onOpen).toHaveBeenCalled();
});

it("shows a member the schedule without controls to change it", () => {
  render(<CheckinSettings schedule={checkinSchedule} canEdit={false} onSave={async () => {}} />);
  expect(screen.getByText("Saturday")).toBeInTheDocument();
  expect(screen.getByText("9 AM")).toBeInTheDocument();
  expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
});

it("lets the owner save a schedule and shows the server's message when it is refused", async () => {
  const onSave = vi.fn().mockRejectedValue(new ApiError(422, "Choose a time zone Amicus knows."));
  render(<CheckinSettings schedule={checkinSchedule} canEdit onSave={onSave} />);
  fireEvent.change(screen.getByLabelText("Time"), { target: { value: "18" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(onSave).toHaveBeenCalledWith({ weekday: 5, hour: 18, time_zone: "America/New_York" });
  expect(await screen.findByRole("alert")).toHaveTextContent("Choose a time zone Amicus knows.");
});
