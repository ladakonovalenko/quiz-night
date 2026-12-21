// Pure helpers for the quiz editor.

/** Swaps an item with its neighbour and returns the new id order (unchanged at the edges). */
export function moveId(ids: number[], index: number, direction: -1 | 1): number[] {
  const target = index + direction
  if (target < 0 || target >= ids.length) return ids
  const next = [...ids]
  ;[next[index], next[target]] = [next[target]!, next[index]!]
  return next
}

/** "Франко\n  І. Франко \n\n" -> ["Франко", "І. Франко"] */
export function parseVariants(text: string): string[] {
  return text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
}
