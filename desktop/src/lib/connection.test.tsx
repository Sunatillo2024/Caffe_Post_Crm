import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";
import { ConnectionProvider, useConnection } from "./connection";

vi.mock("./api", () => ({
  api: { health: vi.fn() },
}));

const healthMock = vi.mocked(api.health);

function Status() {
  const { state, refresh, lastCheck } = useConnection();
  return (
    <div>
      <span data-testid="state">{state}</span>
      <span data-testid="checked">{lastCheck ? "yes" : "no"}</span>
      <button onClick={refresh}>refresh</button>
    </div>
  );
}

const okHealth = {
  status: "ok",
  version: "test",
  schema_version: "head",
  data_dir: "/tmp",
  time: "2026-12-02T10:00:00+06:00",
};

describe("connection provider", () => {
  beforeEach(() => {
    healthMock.mockReset();
  });

  it("reports online after a successful health check", async () => {
    healthMock.mockResolvedValue(okHealth);
    render(
      <ConnectionProvider>
        <Status />
      </ConnectionProvider>,
    );

    expect(await screen.findByText("online")).toBeInTheDocument();
    expect(screen.getByTestId("checked")).toHaveTextContent("yes");
    expect(healthMock).toHaveBeenCalledTimes(1);
  });

  it("switches to offline when health fails and recovers on refresh", async () => {
    healthMock.mockResolvedValueOnce(okHealth);
    render(
      <ConnectionProvider>
        <Status />
      </ConnectionProvider>,
    );
    expect(await screen.findByText("online")).toBeInTheDocument();

    healthMock.mockRejectedValueOnce(new Error("down"));
    fireEvent.click(screen.getByText("refresh"));
    expect(await screen.findByText("offline")).toBeInTheDocument();

    healthMock.mockResolvedValueOnce(okHealth);
    fireEvent.click(screen.getByText("refresh"));
    expect(await screen.findByText("online")).toBeInTheDocument();
  });

  it("treats a non-ok health status as offline", async () => {
    healthMock.mockResolvedValue({ ...okHealth, status: "degraded" });
    render(
      <ConnectionProvider>
        <Status />
      </ConnectionProvider>,
    );
    expect(await screen.findByText("offline")).toBeInTheDocument();
  });
});
