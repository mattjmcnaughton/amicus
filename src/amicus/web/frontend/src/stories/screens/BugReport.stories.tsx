import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { ApiError, type BugReport } from "../../features/api";
import { BugReports } from "../../features/bugReport/BugReports";
import { ReportBug } from "../../features/bugReport/ReportBug";
import { Kit } from "../../kit";
import { bugReports } from "../mocks/fixtures";

const meta = {
  title: "Admin/Report bug",
  decorators: [
    (Story) => (
      <Kit theme="light" className="min-h-dvh bg-ground p-4">
        <Story />
      </Kit>
    ),
  ],
} satisfies Meta;
export default meta;
type Story = StoryObj<typeof meta>;

const wait = () => new Promise((resolve) => setTimeout(resolve, 400));

/** The button in the shell's tools slot; Ctrl/⌘ + . opens the sheet too. */
export const Button: Story = {
  render: () => <ReportBug screen="log" onFile={wait} />,
};

export const SheetOpen: Story = {
  render: () => <ReportBug screen="log" onFile={wait} startOpen />,
};

/** Saving failed: the note stays in the field. */
export const SaveFails: Story = {
  render: () => (
    <ReportBug
      screen="chat"
      startOpen
      onFile={async () => {
        await wait();
        throw new ApiError(503, "Amicus could not save that. Try again.");
      }}
    />
  ),
};

function List({ start }: { start: BugReport[] }) {
  const [reports, setReports] = useState(start);
  return (
    <BugReports
      reports={reports}
      onStatus={async (id, status) =>
        setReports((list) => list.map((r) => (r.id === id ? { ...r, status } : r)))
      }
    />
  );
}

/** Settings › Bug reports. */
export const Reports: Story = { render: () => <List start={bugReports} /> };
export const NoReports: Story = { render: () => <List start={[]} /> };
