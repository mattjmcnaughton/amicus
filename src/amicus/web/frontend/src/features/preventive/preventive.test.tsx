import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Preventive } from "./Preventive";
import { SERVICES, SOURCES, ageRange, servicesFor } from "./services";

afterEach(cleanup);

const ids = (p: Parameters<typeof servicesFor>[0]) => servicesFor(p).everyone.map((s) => s.id);
const riskIds = (p: Parameters<typeof servicesFor>[0]) => servicesFor(p).ifAtRisk.map((s) => s.id);

describe("services data", () => {
  it("names a real source and a sensible age range for every service", () => {
    for (const s of SERVICES) {
      expect(SOURCES[s.group], s.id).toBeDefined();
      if (s.minAge !== undefined && s.maxAge !== undefined)
        expect(s.minAge, s.id).toBeLessThanOrEqual(s.maxAge);
    }
    expect(new Set(SERVICES.map((s) => s.id)).size).toBe(SERVICES.length);
  });
});

describe("servicesFor", () => {
  it("includes both ends of an age range and nothing past them", () => {
    expect(ids({ age: 44 })).not.toContain("colorectal");
    expect(ids({ age: 45 })).toContain("colorectal");
    expect(ids({ age: 75 })).toContain("colorectal");
    expect(ids({ age: 76 })).not.toContain("colorectal");
  });

  it("leaves out the other sex's services, and keeps them when sex is unknown", () => {
    expect(ids({ age: 50, sex: "male" })).not.toContain("mammogram");
    expect(ids({ age: 50, sex: "female" })).toContain("mammogram");
    expect(ids({ age: 50 })).toContain("mammogram");
    expect(riskIds({ age: 70, sex: "female" })).not.toContain("aaa");
    expect(riskIds({ age: 70, sex: "male" })).toContain("aaa");
  });

  it("keeps risk-based services apart from the ones for everyone", () => {
    expect(ids({ age: 60 })).not.toContain("lung");
    expect(riskIds({ age: 60 })).toContain("lung");
  });

  it("gives a child children's services, not adult screenings", () => {
    const child = ids({ age: 10 });
    expect(child).toContain("lipids_child");
    expect(child).toContain("well_child");
    expect(child).not.toContain("blood_pressure");
    expect(child).not.toContain("well_visit_adult");
  });

  it("lists everything when age and sex are unknown", () => {
    const { everyone, ifAtRisk } = servicesFor({});
    expect(everyone.length + ifAtRisk.length).toBe(SERVICES.length);
  });
});

describe("ageRange", () => {
  it("reads each kind of range", () => {
    const byId = (id: string) => SERVICES.find((s) => s.id === id) as (typeof SERVICES)[number];
    expect(ageRange(byId("colorectal"))).toBe("Ages 45 to 75");
    expect(ageRange(byId("falls"))).toBe("Ages 65 and up");
    expect(ageRange(byId("oral_health"))).toBe("Up to age 6");
    expect(ageRange(byId("newborn"))).toBe("Newborns");
  });
});

describe("Preventive", () => {
  it("filters by the age typed, and says when the age can't be read", () => {
    render(<Preventive />);
    const age = screen.getByLabelText("Age");
    fireEvent.change(age, { target: { value: "30" } });
    expect(screen.getByRole("heading", { name: "Recommended at 30" })).toBeInTheDocument();
    expect(screen.queryByText("Colorectal cancer screening")).toBeNull();
    fireEvent.change(age, { target: { value: "50" } });
    expect(screen.getByText("Colorectal cancer screening")).toBeInTheDocument();
    fireEvent.change(age, { target: { value: "fifty" } });
    expect(screen.getByText("Enter an age in whole years.")).toBeInTheDocument();
  });
});
