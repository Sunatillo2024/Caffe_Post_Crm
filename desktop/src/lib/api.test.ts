import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  api,
  authApi,
  getSessionToken,
  newRequestId,
  setSessionToken,
  setUnauthorizedHandler,
} from "./api";

const fetchMock = vi.fn();

function jsonResponse(status: number, body: unknown) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

describe("api client", () => {
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    window.localStorage.clear();
    setUnauthorizedHandler(null);
  });

  afterEach(() => {
    setUnauthorizedHandler(null);
  });

  it("clears the session and notifies the app on 401", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    setSessionToken("stale-token");
    fetchMock.mockResolvedValue(
      jsonResponse(401, { detail: "Sessiya yaroqsiz", code: "UNAUTHORIZED" }),
    );

    await expect(api.health()).rejects.toBeInstanceOf(ApiError);

    expect(handler).toHaveBeenCalledTimes(1);
    expect(getSessionToken()).toBeNull();
  });

  it("does not treat a wrong PIN as an expired session", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    setSessionToken("keep-me");
    fetchMock.mockResolvedValue(jsonResponse(401, { detail: "PIN noto'g'ri", code: "INVALID_PIN" }));

    await expect(authApi.login("9999")).rejects.toMatchObject({ code: "INVALID_PIN" });

    expect(handler).not.toHaveBeenCalled();
    expect(getSessionToken()).toBe("keep-me");
  });

  it("sends the idempotency UUID and received cash, never a client change", async () => {
    fetchMock.mockResolvedValue(jsonResponse(201, { order: {}, receipt: {}, fully_paid: true }));

    await api.orders.pay(7, {
      uuid: "uuid-7",
      method_id: 2,
      amount_minor: 1000,
      received_minor: 2000,
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/orders/7/payments");
    expect(JSON.parse(String(init.body))).toEqual({
      uuid: "uuid-7",
      method_id: 2,
      amount_minor: 1000,
      received_minor: 2000,
    });
    expect(String(init.body)).not.toContain("change_minor");
  });

  it("adds the discount PIN only when provided", async () => {
    fetchMock.mockResolvedValue(jsonResponse(200, { id: 1 }));

    await api.orders.discount(3, 100, "Aksiya", "2468");
    await api.orders.discount(3, 100, "Aksiya");

    const first = JSON.parse(String((fetchMock.mock.calls[0][1] as RequestInit).body));
    const second = JSON.parse(String((fetchMock.mock.calls[1][1] as RequestInit).body));
    expect(first.pin).toBe("2468");
    expect(second).not.toHaveProperty("pin");
  });

  it("generates request ids", () => {
    const id = newRequestId();
    expect(typeof id).toBe("string");
    expect(id.length).toBeGreaterThan(8);
    expect(newRequestId()).not.toBe(id);
  });
});
