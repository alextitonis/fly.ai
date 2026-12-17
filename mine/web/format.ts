import { locale } from "./i18n.ts";

/** The element with this id (2026-10-04: one helper for every compute page instead of a copy in each). */
export const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;

/** A number in the site's language (1,234.5 / 1.234,5 ...), at most `digits` decimals. */
export const num = (n: number, digits = 2): string => n.toLocaleString(locale(), { maximumFractionDigits: digits });

/**
 * Token amounts for people to read: exact below 10,000 ("2,000", "12.5"), compact above it ("13.7K", "2.5M",
 * "1.2B"), with at most three significant digits. Display only: anything sent or signed uses the exact value.
 */
export function compact(n: number): string {
  if (!Number.isFinite(n)) return "–";
  const abs = Math.abs(n);
  if (abs < 10_000) {
    const text = n.toLocaleString("en-US", { maximumFractionDigits: abs < 1 ? 4 : 2 });
    // 9,999.999 would round to "10,000": promote to "10K" like the unit boundaries below
    return Math.abs(Number(text.replace(/,/g, ""))) >= 10_000 ? `${(n / 1e3).toLocaleString("en-US", { maximumFractionDigits: 2 })}K` : text;
  }
  const units = [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]] as const;
  for (let i = 0; i < units.length; i++) {
    const [size, unit] = units[i];
    if (abs < size) continue;
    const render = (value: number, suffix: string) => {
      const digits = Math.abs(value) < 10 ? 2 : Math.abs(value) < 100 ? 1 : 0;
      return `${value.toLocaleString("en-US", { maximumFractionDigits: digits })}${suffix}`;
    };
    const text = render(n / size, unit);
    // 999,999 would round to "1,000K": promote to the next unit ("1M") instead, unless this is already the largest
    if (i > 0 && Math.abs(Number(text.slice(0, -1).replace(/,/g, ""))) >= 1000) return render(n / units[i - 1][0], units[i - 1][1]);
    return text;
  }
  return String(n);
}
