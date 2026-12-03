import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Toaster, ToastProvider, useToast } from "./toast";
import { t } from "../i18n";

function Pusher() {
  const { toast } = useToast();
  return (
    <div>
      <button onClick={() => toast("success", "Saqlandi")}>ok</button>
      <button onClick={() => toast("error", "Xato yuz berdi")}>err</button>
      <button
        onClick={() => {
          for (let i = 0; i < 5; i += 1) toast("success", `Xabar ${i}`);
        }}
      >
        many
      </button>
      <button
        onClick={() => {
          toast("error", "Bir xil");
          toast("error", "Bir xil");
        }}
      >
        dupe
      </button>
    </div>
  );
}

function setup() {
  render(
    <ToastProvider>
      <Pusher />
      <Toaster />
    </ToastProvider>,
  );
}

const closeButtons = () => screen.queryAllByRole("button", { name: t("toast.close") });

describe("toast manager", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.clearAllTimers();
    vi.useRealTimers();
  });

  it("shows at most three notifications and queues the rest", () => {
    setup();
    fireEvent.click(screen.getByText("many"));

    expect(screen.getAllByRole("status")).toHaveLength(3);
    expect(screen.queryByText("Xabar 3")).not.toBeInTheDocument();

    fireEvent.click(closeButtons()[0]);
    expect(screen.getAllByRole("status")).toHaveLength(3);
    expect(screen.getByText("Xabar 3")).toBeInTheDocument();
  });

  it("deduplicates identical notifications with a counter", () => {
    setup();
    fireEvent.click(screen.getByText("dupe"));

    const alerts = screen.getAllByRole("alert");
    expect(alerts).toHaveLength(1);
    expect(alerts[0]).toHaveTextContent("Bir xil");
    expect(alerts[0]).toHaveTextContent("×2");
  });

  it("auto-dismisses success after 3 s and errors after 6 s", () => {
    setup();
    fireEvent.click(screen.getByText("ok"));
    fireEvent.click(screen.getByText("err"));

    act(() => {
      vi.advanceTimersByTime(2999);
    });
    expect(screen.getByText("Saqlandi")).toBeInTheDocument();
    expect(screen.getByText("Xato yuz berdi")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(screen.queryByText("Saqlandi")).not.toBeInTheDocument();
    expect(screen.getByText("Xato yuz berdi")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(3000);
    });
    expect(screen.queryByText("Xato yuz berdi")).not.toBeInTheDocument();
  });

  it("pauses the timer while hovered and resumes on leave", () => {
    setup();
    fireEvent.click(screen.getByText("ok"));
    const toast = screen.getByText("Saqlandi").closest(".toast") as HTMLElement;

    fireEvent.mouseEnter(toast);
    act(() => {
      vi.advanceTimersByTime(10_000);
    });
    expect(screen.getByText("Saqlandi")).toBeInTheDocument();

    fireEvent.mouseLeave(toast);
    act(() => {
      vi.advanceTimersByTime(3000);
    });
    expect(screen.queryByText("Saqlandi")).not.toBeInTheDocument();
  });

  it("clears its timer on unmount", () => {
    const { unmount } = render(
      <ToastProvider>
        <Pusher />
        <Toaster />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByText("ok"));
    expect(vi.getTimerCount()).toBeGreaterThan(0);

    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("exposes success as status and errors as alerts", () => {
    setup();
    fireEvent.click(screen.getByText("ok"));
    fireEvent.click(screen.getByText("err"));
    expect(screen.getByRole("status")).toHaveTextContent("Saqlandi");
    expect(screen.getByRole("alert")).toHaveTextContent("Xato yuz berdi");
  });
});
