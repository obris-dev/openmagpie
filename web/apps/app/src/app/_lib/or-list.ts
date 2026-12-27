/** Words as one choice, with no comma before the last ("A", "A or B",
 * "A, B or C"), as the house style writes a list. */
export function orList(words: string[]): string {
  return words.length < 2 ? (words[0] ?? "") : `${words.slice(0, -1).join(", ")} or ${words.at(-1)}`;
}
