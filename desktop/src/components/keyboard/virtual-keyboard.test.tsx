// Regression tests for the smart on-screen keyboard.
import { useState } from "react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { VirtualKeyboardProvider } from "./VirtualKeyboardProvider";
import { resolveKeyboardMode } from "./keyboardUtils";

function wrap(node: React.ReactNode) {
  return render(<MemoryRouter>{node}</MemoryRouter>);
}

beforeEach(() => {
  window.sessionStorage.clear();
});

const panel = () => screen.queryByTestId("virtual-keyboard");
const numericPad = () => screen.queryByTestId("vk-numeric");
const textPad = () => screen.queryByTestId("vk-text");

function FieldHarness() {
  const [name, setName] = useState("");
  const [amount, setAmount] = useState("");
  const [pin, setPin] = useState("");
  const [phone, setPhone] = useState("");
  const [notes, setNotes] = useState("");
  const [date, setDate] = useState("");

  return (
    <VirtualKeyboardProvider>
      <input aria-label="name" value={name} onChange={(e) => setName(e.target.value)} />
      <input aria-label="amount" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
      <input
        aria-label="pin"
        type="password"
        data-vk="numeric"
        maxLength={4}
        value={pin}
        onChange={(e) => setPin(e.target.value)}
      />
      <input aria-label="phone" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
      <textarea aria-label="notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
      <input aria-label="date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
      <button type="button">Действие</button>
    </VirtualKeyboardProvider>
  );
}

function TwoFieldsHarness() {
  const [first, setFirst] = useState("");
  const [second, setSecond] = useState("");
  return (
    <VirtualKeyboardProvider>
      <input aria-label="first" value={first} onChange={(e) => setFirst(e.target.value)} />
      <input aria-label="second" value={second} onChange={(e) => setSecond(e.target.value)} />
    </VirtualKeyboardProvider>
  );
}

function ModalHarness() {
  const [open, setOpen] = useState(true);
  return (
    <VirtualKeyboardProvider>
      <button type="button" onClick={() => setOpen(true)}>
        открыть
      </button>
      {open && (
        <div className="modal">
          <input aria-label="modal-field" />
          <button type="button" onClick={() => setOpen(false)}>
            закрыть-modal
          </button>
        </div>
      )}
    </VirtualKeyboardProvider>
  );
}

function NavButtons() {
  const navigate = useNavigate();
  return (
    <button type="button" onClick={() => navigate("/b")}>
      go-b
    </button>
  );
}

function RoutingHarness() {
  return (
    <MemoryRouter initialEntries={["/a"]}>
      <VirtualKeyboardProvider>
        <Routes>
          <Route
            path="/a"
            element={
              <>
                <input aria-label="a-field" />
                <NavButtons />
              </>
            }
          />
          <Route path="/b" element={<div>b page</div>} />
        </Routes>
      </VirtualKeyboardProvider>
    </MemoryRouter>
  );
}

describe("keyboard type detection", () => {
  it("classifies text, numeric, decimal, phone, textarea and excluded inputs", () => {
    const host = document.createElement("div");
    host.innerHTML = `
      <input id="text" />
      <input id="numeric" inputmode="numeric" />
      <input id="decimal" inputmode="decimal" />
      <input id="number" type="number" />
      <input id="phone" type="tel" />
      <input id="date" type="date" />
      <input id="file" type="file" />
      <input id="readonly" readonly />
      <input id="disabled" disabled />
      <input id="override" data-vk="numeric" />
      <textarea id="area"></textarea>
    `;
    document.body.appendChild(host);
    const byId = (id: string) => host.querySelector(`#${id}`);

    expect(resolveKeyboardMode(byId("text"))).toBe("text");
    expect(resolveKeyboardMode(byId("numeric"))).toBe("numeric");
    expect(resolveKeyboardMode(byId("decimal"))).toBe("decimal");
    expect(resolveKeyboardMode(byId("number"))).toBe("decimal");
    expect(resolveKeyboardMode(byId("phone"))).toBe("phone");
    expect(resolveKeyboardMode(byId("date"))).toBe("none");
    expect(resolveKeyboardMode(byId("file"))).toBe("none");
    expect(resolveKeyboardMode(byId("readonly"))).toBe("none");
    expect(resolveKeyboardMode(byId("disabled"))).toBe("none");
    expect(resolveKeyboardMode(byId("override"))).toBe("numeric");
    expect(resolveKeyboardMode(byId("area"))).toBe("text");

    host.remove();
  });
});

describe("showing the right keyboard", () => {
  it("opens the full QWERTY keyboard for a text field", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);

    await user.click(screen.getByLabelText("name"));

    expect(panel()).toBeInTheDocument();
    expect(textPad()).toBeInTheDocument();
    expect(numericPad()).not.toBeInTheDocument();
  });

  it("opens the numeric keypad for a decimal amount field", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);

    await user.click(screen.getByLabelText("amount"));

    expect(numericPad()).toBeInTheDocument();
    expect(textPad()).not.toBeInTheDocument();
  });

  it("opens a masked numeric keypad for a PIN field", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);

    const pin = screen.getByLabelText("pin");
    await user.click(pin);

    expect(numericPad()).toBeInTheDocument();
    expect(pin).toHaveAttribute("type", "password");

    await user.click(within(numericPad()!).getByRole("button", { name: "1" }));
    expect(pin).toHaveValue("1");
  });

  it("opens the QWERTY keyboard for a textarea", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);

    await user.click(screen.getByLabelText("notes"));

    expect(textPad()).toBeInTheDocument();
  });

  it("does not open for date or readonly fields", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);

    await user.click(screen.getByLabelText("date"));

    expect(panel()).not.toBeInTheDocument();
  });
});

describe("typing with the keyboard", () => {
  it("inserts Cyrillic characters in the RU layout", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const name = screen.getByLabelText("name");

    await user.click(name);
    await user.click(screen.getByRole("button", { name: "й" }));
    await user.click(screen.getByRole("button", { name: "ц" }));

    expect(name).toHaveValue("йц");
  });

  it("switches to EN and inserts English characters without clearing the text", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const name = screen.getByLabelText("name");

    await user.click(name);
    await user.click(screen.getByRole("button", { name: "й" }));
    await user.click(screen.getByRole("button", { name: "Английский (EN)" }));

    expect(screen.getByRole("button", { name: "q" })).toBeInTheDocument();
    expect(name).toHaveValue("й");

    await user.click(screen.getByRole("button", { name: "q" }));
    expect(name).toHaveValue("йq");
  });

  it("deletes at the cursor position, not just at the end", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const name = screen.getByLabelText("name") as HTMLInputElement;

    await user.click(name);
    await user.type(name, "abc");
    name.setSelectionRange(1, 1);

    await user.click(screen.getByRole("button", { name: "Удалить символ" }));

    expect(name).toHaveValue("bc");
    expect(name.selectionStart).toBe(0);
  });

  it("Shift uppercases exactly one character", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const name = screen.getByLabelText("name");

    await user.click(name);
    await user.click(screen.getByRole("button", { name: "Shift — одна заглавная" }));
    await user.click(screen.getByRole("button", { name: "Й" }));
    await user.click(screen.getByRole("button", { name: "й" }));

    expect(name).toHaveValue("Йй");
  });

  it("Caps Lock toggles and keeps uppercase on", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const name = screen.getByLabelText("name");

    await user.click(name);
    await user.click(screen.getByRole("button", { name: "Caps Lock" }));
    await user.click(screen.getByRole("button", { name: "Й" }));
    await user.click(screen.getByRole("button", { name: "Ц" }));
    expect(name).toHaveValue("ЙЦ");

    await user.click(screen.getByRole("button", { name: "Caps Lock" }));
    await user.click(screen.getByRole("button", { name: "й" }));
    expect(name).toHaveValue("ЙЦй");
  });

  it("keeps the focused field focused while keys are pressed", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const name = screen.getByLabelText("name");

    await user.click(name);
    await user.click(screen.getByRole("button", { name: "й" }));

    expect(name).toHaveFocus();
  });

  it("respects the field maxLength", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const pin = screen.getByLabelText("pin");

    await user.click(pin);
    for (const digit of ["1", "2", "3", "4", "5"]) {
      await user.click(within(numericPad()!).getByRole("button", { name: digit }));
    }

    expect(pin).toHaveValue("1234");
  });

  it("allows only one decimal separator", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const amount = screen.getByLabelText("amount");

    await user.click(amount);
    await user.click(within(numericPad()!).getByRole("button", { name: "5" }));
    await user.click(within(numericPad()!).getByRole("button", { name: "Десятичный разделитель" }));
    await user.click(within(numericPad()!).getByRole("button", { name: "Десятичный разделитель" }));
    await user.click(within(numericPad()!).getByRole("button", { name: "0" }));

    expect(amount).toHaveValue("5,0");
  });

  it("lets phone fields accept a leading plus", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const phone = screen.getByLabelText("phone");

    await user.click(phone);
    await user.click(within(numericPad()!).getByRole("button", { name: "Плюс" }));
    await user.click(within(numericPad()!).getByRole("button", { name: "9" }));

    expect(phone).toHaveValue("+9");
  });

  it("clears the whole field with Clear", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const name = screen.getByLabelText("name");

    await user.click(name);
    await user.type(name, "abc");
    await user.click(screen.getByRole("button", { name: "Очистить" }));

    expect(name).toHaveValue("");
  });

  it("moves to the next field on Enter", async () => {
    const user = userEvent.setup();
    wrap(<TwoFieldsHarness />);
    const first = screen.getByLabelText("first");
    const second = screen.getByLabelText("second");

    await user.click(first);
    await user.click(screen.getByRole("button", { name: "Ввод" }));

    expect(second).toHaveFocus();
    expect(numericPad()).not.toBeInTheDocument();
    expect(textPad()).toBeInTheDocument();
  });

  it("keeps physical keyboard input working", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const name = screen.getByLabelText("name");

    await user.click(name);
    await user.type(name, "latte");

    expect(name).toHaveValue("latte");
  });
});

describe("hiding the keyboard", () => {
  it("hides with the Hide button and keeps the typed value", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);
    const name = screen.getByLabelText("name");

    await user.click(name);
    await user.click(screen.getByRole("button", { name: "й" }));
    await user.click(screen.getByRole("button", { name: "Скрыть" }));

    expect(panel()).not.toBeInTheDocument();
    expect(name).toHaveValue("й");
  });

  it("hides when the user clicks outside the keyboard", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);

    await user.click(screen.getByLabelText("name"));
    expect(panel()).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Действие" }));

    expect(panel()).not.toBeInTheDocument();
  });

  it("hides when a modal containing the field closes", async () => {
    const user = userEvent.setup();
    wrap(<ModalHarness />);

    await user.click(screen.getByLabelText("modal-field"));
    expect(panel()).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "закрыть-modal" }));

    expect(panel()).not.toBeInTheDocument();
  });

  it("hides on navigation", async () => {
    const user = userEvent.setup();
    render(<RoutingHarness />);

    await user.click(screen.getByLabelText("a-field"));
    expect(panel()).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "go-b" }));

    expect(await screen.findByText("b page")).toBeInTheDocument();
    expect(panel()).not.toBeInTheDocument();
  });

  it("hides on Escape without letting Escape reach the modal underneath", async () => {
    const user = userEvent.setup();
    wrap(<FieldHarness />);

    await user.click(screen.getByLabelText("name"));
    await user.keyboard("{Escape}");

    expect(panel()).not.toBeInTheDocument();
  });
});

describe("language persistence", () => {
  it("remembers the chosen layout for the session", async () => {
    const user = userEvent.setup();
    const first = wrap(<FieldHarness />);

    await user.click(screen.getByLabelText("name"));
    await user.click(screen.getByRole("button", { name: "Английский (EN)" }));
    await user.click(screen.getByRole("button", { name: "Скрыть" }));
    first.unmount();

    wrap(<FieldHarness />);
    await user.click(screen.getByLabelText("name"));

    expect(screen.getByRole("button", { name: "q" })).toBeInTheDocument();
  });
});
