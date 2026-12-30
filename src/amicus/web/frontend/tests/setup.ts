import "@testing-library/jest-dom/vitest";

// jsdom has no Popover API. A stand-in that keeps the open state and fires the
// toggle event lets components that use popover="auto" run in tests.
if (!("showPopover" in HTMLElement.prototype)) {
  const open = new WeakSet<HTMLElement>();
  const toggle = (el: HTMLElement, state: "open" | "closed") => {
    if (state === "open") open.add(el);
    else open.delete(el);
    el.dispatchEvent(Object.assign(new Event("toggle"), { newState: state }));
  };
  Object.assign(HTMLElement.prototype, {
    showPopover(this: HTMLElement) {
      if (!open.has(this)) toggle(this, "open");
    },
    hidePopover(this: HTMLElement) {
      if (open.has(this)) toggle(this, "closed");
    },
  });
}
