/**
 * Per-run LangGraph config sent by the GUI.
 */

/**
 * Default LangGraph recursion limit (supersteps per run). Each agent turn
 * that calls tools takes about two steps (model + tools), so this allows
 * roughly 150 model calls before the run stops: plenty to scaffold and
 * fix an app, without letting a looping agent spend the API key unbounded.
 */
export const DEFAULT_RECURSION_LIMIT = 300;

/** Parse VITE_RECURSION_LIMIT; anything but a positive integer means the default. */
export function parseRecursionLimit(raw: string | undefined): number {
  if (raw === undefined || !/^\s*\d+\s*$/.test(raw)) {
    return DEFAULT_RECURSION_LIMIT;
  }
  const value = Number(raw);
  return Number.isSafeInteger(value) && value > 0 ? value : DEFAULT_RECURSION_LIMIT;
}

export const RECURSION_LIMIT = parseRecursionLimit(import.meta.env.VITE_RECURSION_LIMIT);
