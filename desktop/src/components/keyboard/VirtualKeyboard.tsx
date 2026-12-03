// Presentational on-screen keyboard: full RU/EN QWERTY and a numeric keypad.
// All state and editing live in VirtualKeyboardProvider; every key here calls
// back into it, so no button is decorative.

import React from "react";
import { X } from "lucide-react";
import { t } from "../../i18n";
import { LAYOUTS, PUNCTUATION, type KeyboardLang } from "./layouts";
import type { KeyboardMode } from "./keyboardUtils";

type VisibleMode = Exclude<KeyboardMode, "none">;

export interface VirtualKeyboardProps {
  mode: VisibleMode;
  lang: KeyboardLang;
  shift: boolean;
  caps: boolean;
  onInsert: (text: string) => void;
  onBackspace: () => void;
  onClear: () => void;
  onEnter: () => void;
  onHide: () => void;
  onLang: (lang: KeyboardLang) => void;
  onShift: () => void;
  onCaps: () => void;
}

interface KeyProps {
  label: string;
  ariaLabel?: string;
  title?: string;
  onPress: () => void;
  variant?: "letter" | "action" | "primary";
  grow?: number;
  gridSpan?: number;
  active?: boolean;
}

function Key({ label, ariaLabel, title, onPress, variant = "letter", grow, gridSpan, active }: KeyProps) {
  const className = [
    "vk__key",
    variant === "action" ? "vk__key--action" : "",
    variant === "primary" ? "vk__key--primary" : "",
    active ? "vk__key--active" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <button
      type="button"
      className={className}
      style={gridSpan ? { gridColumn: `span ${gridSpan}` } : grow ? { flexGrow: grow } : undefined}
      aria-label={ariaLabel ?? label}
      aria-pressed={active === undefined ? undefined : active}
      title={title ?? ariaLabel ?? label}
      onClick={onPress}
    >
      {label}
    </button>
  );
}

const DIGITS = ["1", "2", "3", "4", "5", "6", "7", "8", "9"];

function NumericPanel({ mode, onInsert, onBackspace, onClear, onEnter }: Pick<VirtualKeyboardProps, "mode" | "onInsert" | "onBackspace" | "onClear" | "onEnter">) {
  const extraKey = mode === "decimal" ? "," : mode === "phone" ? "+" : null;

  return (
    <div className="vk__grid" data-testid="vk-numeric">
      {DIGITS.map((digit) => (
        <Key key={digit} label={digit} onPress={() => onInsert(digit)} />
      ))}
      <Key
        label="C"
        ariaLabel={t("keyboard.clear")}
        variant="action"
        onPress={onClear}
      />
      <Key label="0" onPress={() => onInsert("0")} />
      <Key
        label="⌫"
        ariaLabel={t("keyboard.backspace")}
        variant="action"
        onPress={onBackspace}
      />
      {extraKey && (
        <Key
          label={extraKey}
          ariaLabel={extraKey === "+" ? t("keyboard.plus") : t("keyboard.decimal")}
          variant="action"
          onPress={() => onInsert(extraKey)}
        />
      )}
      <Key
        label={t("keyboard.enter")}
        variant="primary"
        gridSpan={extraKey ? 2 : 3}
        onPress={onEnter}
      />
    </div>
  );
}

function QwertyPanel({ lang, shift, caps, onInsert, onBackspace, onClear, onEnter, onShift, onCaps }: Omit<VirtualKeyboardProps, "mode" | "onHide" | "onLang">) {
  const upper = shift || caps;

  return (
    <div className="vk__body" data-testid="vk-text">
      {LAYOUTS[lang].map((row, index) => (
        <div className="vk__row" key={index}>
          {row.map((letter) => {
            const char = upper ? letter.toUpperCase() : letter;
            return <Key key={letter} label={char} onPress={() => onInsert(char)} />;
          })}
        </div>
      ))}

      <div className="vk__row">
        <Key
          label="Shift"
          ariaLabel={t("keyboard.shift")}
          variant="action"
          active={shift}
          grow={1.6}
          onPress={onShift}
        />
        {PUNCTUATION.map((char) => (
          <Key
            key={char}
            label={char}
            ariaLabel={char === "-" ? t("keyboard.hyphen") : char === "." ? t("keyboard.period") : t("keyboard.comma")}
            onPress={() => onInsert(char)}
          />
        ))}
        <Key
          label="⌫"
          ariaLabel={t("keyboard.backspace")}
          variant="action"
          grow={1.6}
          onPress={onBackspace}
        />
      </div>

      <div className="vk__row">
        <Key
          label="Caps"
          ariaLabel={t("keyboard.caps")}
          variant="action"
          active={caps}
          onPress={onCaps}
        />
        <Key
          label={t("keyboard.space")}
          variant="action"
          grow={5}
          onPress={() => onInsert(" ")}
        />
        <Key
          label={t("keyboard.enter")}
          variant="primary"
          grow={2}
          onPress={onEnter}
        />
        <Key
          label="C"
          ariaLabel={t("keyboard.clear")}
          variant="action"
          onPress={onClear}
        />
      </div>
    </div>
  );
}

export const VirtualKeyboard = React.forwardRef<HTMLDivElement, VirtualKeyboardProps>(function VirtualKeyboard(
  { mode, lang, shift, caps, onInsert, onBackspace, onClear, onEnter, onHide, onLang, onShift, onCaps },
  ref,
) {
  const numeric = mode !== "text";

  return (
    <div
      ref={ref}
      className={`vk ${numeric ? "vk--numeric" : "vk--text"}`}
      data-testid="virtual-keyboard"
      role="group"
      aria-label={t("keyboard.title")}
      // Keep the focused input focused: no default focus change on any key press.
      onPointerDown={(event) => event.preventDefault()}
      onMouseDown={(event) => event.preventDefault()}
    >
      <div className="vk__head">
        <div className="vk__lang" role="group" aria-label={t("keyboard.language")}>
          <button
            type="button"
            aria-pressed={lang === "ru"}
            aria-label={t("keyboard.langRu")}
            onClick={() => onLang("ru")}
          >
            RU
          </button>
          <button
            type="button"
            aria-pressed={lang === "en"}
            aria-label={t("keyboard.langEn")}
            onClick={() => onLang("en")}
          >
            EN
          </button>
        </div>
        <span className="vk__title">{numeric ? t("keyboard.numeric") : t("keyboard.text")}</span>
        <button
          type="button"
          className="vk__hide"
          onClick={onHide}
          aria-label={t("keyboard.hide")}
        >
          <X size={14} /> {t("keyboard.hide")}
        </button>
      </div>

      {numeric ? (
        <NumericPanel
          mode={mode}
          onInsert={onInsert}
          onBackspace={onBackspace}
          onClear={onClear}
          onEnter={onEnter}
        />
      ) : (
        <QwertyPanel
          lang={lang}
          shift={shift}
          caps={caps}
          onInsert={onInsert}
          onBackspace={onBackspace}
          onClear={onClear}
          onEnter={onEnter}
          onShift={onShift}
          onCaps={onCaps}
        />
      )}
    </div>
  );
});
