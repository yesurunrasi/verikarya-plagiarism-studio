export interface RectLike {
  left: number;
  top: number;
  bottom: number;
}

export interface PopoverPosition {
  left: number;
  top: number;
}

/**
 * Extract human-readable message from FastAPI/Pydantic error payloads
 * (both string `detail` and FastAPI 422 array `detail: [{ msg, loc }]`).
 */
export function parseApiErrorDetail(payload: unknown, httpStatus: number): string {
  const fallback = `Permintaan gagal (HTTP ${httpStatus}).`;
  if (!payload || typeof payload !== "object") {
    return fallback;
  }
  const detail = (payload as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail.trim();
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const joined = detail
      .map((item) => {
        if (item && typeof item === "object" && typeof (item as { msg?: unknown }).msg === "string") {
          return (item as { msg: string }).msg.trim();
        }
        return "";
      })
      .filter(Boolean)
      .join("; ");
    if (joined) {
      return joined;
    }
  }
  return fallback;
}

/**
 * Compute viewport-clamped anchor coordinates for the in-context match popover
 * so it never clips outside the right, left, topbar, or bottom edges.
 */
export function computePopoverPosition(
  rect: RectLike,
  viewport: { width: number; height: number },
  popoverSize: { width: number; height: number } = { width: 356, height: 260 }
): PopoverPosition {
  const { width: vw, height: vh } = viewport;
  const { width: popW, height: popH } = popoverSize;

  let left = rect.left;
  if (left + popW > vw - 16) {
    left = vw - popW - 16;
  }
  if (left < 12) {
    left = 12;
  }

  let top = rect.bottom + 10;
  if (top + popH > vh - 16) {
    top = rect.top - popH - 10;
  }
  const maxTop = Math.max(60, vh - popH - 16);
  top = Math.max(60, Math.min(maxTop, top));

  return {
    left: Math.round(left),
    top: Math.round(top),
  };
}

export interface CharSpanLike {
  doc_char_start: number;
  doc_char_end: number;
}

/**
 * Precompute prefix max-end bounds for spans sorted ascending by doc_char_start
 * so paragraph intersection queries execute in O(log S + k) without missing
 * long spans that started in earlier paragraphs.
 */
export function buildSpanSearchIndex<T extends CharSpanLike>(sortedSpans: readonly T[]): number[] {
  const prefixMaxEnd: number[] = [];
  let runningMax = -1;
  for (let i = 0; i < sortedSpans.length; i += 1) {
    if (sortedSpans[i].doc_char_end > runningMax) {
      runningMax = sortedSpans[i].doc_char_end;
    }
    prefixMaxEnd.push(runningMax);
  }
  return prefixMaxEnd;
}

/**
 * Find all spans intersecting [rangeStart, rangeEnd) in O(log S + k).
 */
export function findIntersectingSpans<T extends CharSpanLike>(
  sortedSpans: readonly T[],
  prefixMaxEnd: readonly number[],
  rangeStart: number,
  rangeEnd: number
): T[] {
  const n = sortedSpans.length;
  if (n === 0 || rangeEnd <= rangeStart) return [];

  // Lower-bound binary search for smallest i where prefixMaxEnd[i] > rangeStart
  let lo = 0;
  let hi = n;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (prefixMaxEnd[mid] <= rangeStart) {
      lo = mid + 1;
    } else {
      hi = mid;
    }
  }

  const hits: T[] = [];
  for (let i = lo; i < n && sortedSpans[i].doc_char_start < rangeEnd; i += 1) {
    if (sortedSpans[i].doc_char_end > rangeStart) {
      hits.push(sortedSpans[i]);
    }
  }
  return hits;
}

/**
 * Find all forensic flags with char_offset in [rangeStart, rangeEnd) in O(log F + k).
 */
export function findFlagsInRange<T extends { flag: { char_offset: number } }>(
  sortedFlags: readonly T[],
  rangeStart: number,
  rangeEnd: number
): T[] {
  const n = sortedFlags.length;
  if (n === 0 || rangeEnd <= rangeStart) return [];

  let lo = 0;
  let hi = n;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (sortedFlags[mid].flag.char_offset < rangeStart) {
      lo = mid + 1;
    } else {
      hi = mid;
    }
  }

  const hits: T[] = [];
  for (let i = lo; i < n && sortedFlags[i].flag.char_offset < rangeEnd; i += 1) {
    hits.push(sortedFlags[i]);
  }
  return hits;
}

export interface AiCharSpanLike {
  char_start: number;
  char_end: number;
}

/**
 * Precompute prefix max-end bounds for AI spans sorted ascending by char_start
 * so AI-mode paragraph rendering runs in O(log S + k) without nested highlights.
 */
export function buildAiSpanSearchIndex<T extends AiCharSpanLike>(
  sortedSpans: readonly T[]
): number[] {
  const prefixMaxEnd: number[] = [];
  let runningMax = -1;
  for (let i = 0; i < sortedSpans.length; i += 1) {
    if (sortedSpans[i].char_end > runningMax) {
      runningMax = sortedSpans[i].char_end;
    }
    prefixMaxEnd.push(runningMax);
  }
  return prefixMaxEnd;
}

/**
 * Find all AI writing spans intersecting [rangeStart, rangeEnd) in O(log S + k).
 */
export function findIntersectingAiSpans<T extends AiCharSpanLike>(
  sortedSpans: readonly T[],
  prefixMaxEnd: readonly number[],
  rangeStart: number,
  rangeEnd: number
): T[] {
  const n = sortedSpans.length;
  if (n === 0 || rangeEnd <= rangeStart) return [];

  let lo = 0;
  let hi = n;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (prefixMaxEnd[mid] <= rangeStart) {
      lo = mid + 1;
    } else {
      hi = mid;
    }
  }

  const hits: T[] = [];
  for (let i = lo; i < n && sortedSpans[i].char_start < rangeEnd; i += 1) {
    if (sortedSpans[i].char_end > rangeStart) {
      hits.push(sortedSpans[i]);
    }
  }
  return hits;
}
