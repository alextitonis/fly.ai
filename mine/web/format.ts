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
    const digits = abs < 1 ? 4 : 2;
    // 9,999.999 rounds to "10,000" at 2 decimals: that is 10K, not an exact figure under 10,000
    if (Math.abs(Number(n.toFixed(digits))) >= 10_000) return `${n < 0 ? "-" : ""}10K`;
    return n.toLocaleString("en-US", { maximumFractionDigits: digits });
  }
  const units = [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]] as const;
  for (let i = 0; i < units.length; i++) {
    const [size, unit] = units[i];
    if (abs >= size) {
      const x = n / size;
      const digits = Math.abs(x) < 10 ? 2 : Math.abs(x) < 100 ? 1 : 0;
      // 999,999 is "1,000K" rounded at 0 decimals: promote it to the next unit ("1M")
      if (i > 0 && Math.abs(Number(x.toFixed(digits))) >= 1000)
        return `${(x / 1000).toLocaleString("en-US", { maximumFractionDigits: 2 })}${units[i - 1][1]}`;
      return `${x.toLocaleString("en-US", { maximumFractionDigits: digits })}${unit}`;
    }
  }
  return String(n);
}
