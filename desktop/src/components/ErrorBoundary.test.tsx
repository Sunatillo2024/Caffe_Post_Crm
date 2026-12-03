import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "./ErrorBoundary";
import { t } from "../i18n";

let explode = true;

function Bomb() {
  if (explode) throw new Error("boom");
  return <div>recovered content</div>;
}

describe("ErrorBoundary", () => {
  beforeEach(() => {
    explode = true;
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows a recoverable state and re-renders after retry", () => {
    render(
      <ErrorBoundary>
        <Bomb />
      </ErrorBoundary>,
    );

    expect(screen.getByText(t("crash.title"))).toBeInTheDocument();
    expect(screen.queryByText("recovered content")).not.toBeInTheDocument();

    explode = false;
    fireEvent.click(screen.getByRole("button", { name: t("crash.retry") }));

    expect(screen.getByText("recovered content")).toBeInTheDocument();
    expect(screen.queryByText(t("crash.title"))).not.toBeInTheDocument();
  });

  it("offers a full reload action", () => {
    render(
      <ErrorBoundary>
        <Bomb />
      </ErrorBoundary>,
    );
    expect(screen.getByRole("button", { name: t("crash.reload") })).toBeInTheDocument();
  });
});
