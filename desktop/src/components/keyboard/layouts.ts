// On-screen keyboard layouts. Letters are stored lowercase; Shift/Caps
// uppercase them at render/insert time so both cases come from one source.

export type KeyboardLang = "ru" | "en";

export const KEYBOARD_LANGS: KeyboardLang[] = ["ru", "en"];

export const LAYOUTS: Record<KeyboardLang, string[][]> = {
  // ЙЦУКЕН
  ru: [
    ["й", "ц", "у", "к", "е", "н", "г", "ш", "щ", "з", "х", "ъ"],
    ["ф", "ы", "в", "а", "п", "р", "о", "л", "д", "ж", "э"],
    ["я", "ч", "с", "м", "и", "т", "ь", "б", "ю", "ё"],
  ],
  en: [
    ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
    ["a", "s", "d", "f", "g", "h", "j", "k", "l"],
    ["z", "x", "c", "v", "b", "n", "m"],
  ],
};

/** Extra punctuation available on the letter rows (kept layout-independent). */
export const PUNCTUATION = [".", ",", "-"];

export function isKeyboardLang(value: unknown): value is KeyboardLang {
  return value === "ru" || value === "en";
}
