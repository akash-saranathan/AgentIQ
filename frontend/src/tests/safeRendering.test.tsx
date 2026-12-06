import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ChatBubble } from "../components/shared";

// Messages come from customers and from the model. They are shown as text, never as markup (Phase 13 security).
describe("safe rendering", () => {
  it("shows markup in a message as text and creates no element from it", () => {
    const hostile = `<img src=x onerror="window.__pwned=1"><script>window.__pwned=1</script><b>bold</b>`;
    const { container } = render(<ChatBubble actor="customer">{hostile}</ChatBubble>);
    expect(screen.getByText(hostile)).toBeInTheDocument();
    expect(container.querySelector("img, script, b")).toBeNull();
    expect((window as unknown as { __pwned?: number }).__pwned).toBeUndefined();
  });
});
