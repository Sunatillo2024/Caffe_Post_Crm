// Pure helpers behind the virtual keyboard: which keyboard a focused field
// needs, and how to edit its value without fighting React's controlled inputs.
//
// Values are edited through the native value setter and a bubbling `input`
// event, which is what React listens for. The element is never replaced, so
// the focused node, its cursor and any surrounding form state stay intact.

export type KeyboardMode = "text" | "numeric" | "decimal" | "phone" | "none";

export type Field = HTMLInputElement | HTMLTextAreaElement;

/** input types that must never open a virtual keyboard. */
const NO_KEYBOARD_TYPES = new Set([
  "date",
  "time",
  "datetime-local",
  "month",
  "week",
  "file",
  "checkbox",
  "radio",
  "range",
  "color",
  "submit",
  "button",
  "reset",
  "image",
  "hidden",
]);

/**
 * Decide the keyboard for an element.
 *
 * Explicit `data-vk="text|numeric|decimal|phone|none"` always wins, then the
 * HTML type/inputmode, then plain text for ordinary inputs and textareas.
 */
export function resolveKeyboardMode(el: Element | null): KeyboardMode {
  if (!(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement)) return "none";

  const override = el.dataset.vk;
  if (override) {
    if (override === "none") return "none";
    if (override === "text" || override === "numeric" || override === "decimal" || override === "phone") {
      return override;
    }
    return "none";
  }

  if (el.disabled || el.readOnly) return "none";
  if (el instanceof HTMLTextAreaElement) return "text";

  const type = (el.type || "text").toLowerCase();
  if (NO_KEYBOARD_TYPES.has(type)) return "none";
  if (type === "number") return "decimal";
  if (type === "tel") return "phone";

  const inputMode = (el.getAttribute("inputmode") || "").toLowerCase();
  if (inputMode === "numeric") return "numeric";
  if (inputMode === "decimal") return "decimal";
  if (inputMode === "tel") return "phone";
  return "text";
}

function readSelection(field: Field): { start: number; end: number } {
  const value = field.value;
  const start = field.selectionStart ?? value.length;
  const end = field.selectionEnd ?? start;
  return { start: Math.min(start, value.length), end: Math.min(end, value.length) };
}

/** Write a value the way a user edit would, then place the caret. */
function commit(field: Field, value: string, caret: number): void {
  const proto = field instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
  if (setter) setter.call(field, value);
  else field.value = value;

  field.dispatchEvent(new Event("input", { bubbles: true }));

  placeCaret(field, caret);
  // A controlled parent re-renders with the new value; React can then move the
  // caret to the end, so restore it once the update has been committed.
  if (typeof requestAnimationFrame === "function") {
    requestAnimationFrame(() => {
      if (document.activeElement === field) placeCaret(field, caret);
    });
  }
}

function placeCaret(field: Field, caret: number): void {
  try {
    field.setSelectionRange(caret, caret);
  } catch {
    // Some input types do not support selection ranges; the value is still correct.
  }
}

/** Whether a key may be inserted into this field at the current cursor. */
export function canInsert(field: Field, mode: KeyboardMode, text: string): boolean {
  if (!text) return false;
  if (mode === "text") return true;

  if (mode === "numeric") return /^\d$/.test(text);

  if (mode === "phone") {
    if (text === "+") {
      const { start } = readSelection(field);
      return start === 0 && !field.value.includes("+");
    }
    return /^\d$/.test(text);
  }

  if (mode === "decimal") {
    if (/^\d$/.test(text)) return true;
    if (text === "." || text === ",") {
      // One separator only, and never as the first character.
      if (/[.,]/.test(field.value)) return false;
      const { start, end } = readSelection(field);
      const before = field.value.slice(0, start) + field.value.slice(end);
      return /\d/.test(before);
    }
    return false;
  }

  return false;
}

/** Insert text at the cursor (replacing a selection). Returns the new caret or null. */
export function insertAtCursor(field: Field, mode: KeyboardMode, text: string): number | null {
  if (!canInsert(field, mode, text)) return null;

  const { start, end } = readSelection(field);
  const value = field.value;
  const next = value.slice(0, start) + text + value.slice(end);
  if (field.maxLength > -1 && next.length > field.maxLength) return null;

  const caret = start + text.length;
  commit(field, next, caret);
  return caret;
}

/** Delete the selection, or the character before the cursor. */
export function backspaceAtCursor(field: Field): void {
  const { start, end } = readSelection(field);
  if (start !== end) {
    commit(field, field.value.slice(0, start) + field.value.slice(end), start);
    return;
  }
  if (start === 0) return;
  commit(field, field.value.slice(0, start - 1) + field.value.slice(start), start - 1);
}

/** Clear the whole field. */
export function clearField(field: Field): void {
  commit(field, "", 0);
}

/** The next keyboard-capable field inside the same modal/form, if any. */
export function nextFieldWithinScope(field: Field): Field | null {
  const scope = field.closest(".modal") ?? field.closest("form") ?? document.body;
  const fields = Array.from(scope.querySelectorAll<Field>("input, textarea")).filter(
    (candidate) => resolveKeyboardMode(candidate) !== "none",
  );
  const index = fields.indexOf(field);
  if (index < 0) return null;
  return fields[index + 1] ?? null;
}

/** Scroll the nearest scroll container so the field stays above the keyboard. */
export function revealField(field: Field | null, panelHeight: number): void {
  if (!field || typeof window === "undefined") return;
  const rect = field.getBoundingClientRect();
  const visibleBottom = window.innerHeight - panelHeight - 12;
  if (rect.bottom <= visibleBottom && rect.top >= 8) return;

  let node: HTMLElement | null = field.parentElement;
  while (node) {
    const style = window.getComputedStyle(node);
    if (/(auto|scroll)/.test(style.overflowY) && node.scrollHeight > node.clientHeight) {
      const delta = rect.bottom - visibleBottom;
      node.scrollTop += delta > 0 ? delta + 10 : rect.top - 10;
      return;
    }
    node = node.parentElement;
  }
}
