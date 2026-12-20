// Keep groups stable while the current word moves, including short pauses.
export function slideCaption(text: string, offset: number, limit = 68) {
  const words = Array.from(text.matchAll(/\S+/g));
  let start = 0;
  for (let i = 0; i < words.length; i++) {
    const end = words[i].index! + words[i][0].length;
    const next = words[i + 1];
    const split = !next || next.index! + next[0].length - start > limit ||
      (end - start >= limit / 2 && /[,.!?;:]$/.test(words[i][0]));
    if (!split) continue;
    if (!next || offset < next.index!) return { start, text: text.slice(start, end) };
    start = next.index!;
  }
  return { start: 0, text };
}
