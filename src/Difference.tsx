import { memo } from "react";

const splitter = new Intl.Segmenter(undefined, { granularity: "grapheme" });
function parts(s: string) {
  return Array.from(splitter.segment(s), (x) => x.segment);
}
// Longest common subsequence, limited to visible rows and Windows-sized names.
export const Difference = memo(function Difference({
  before,
  after,
}: {
  before: string;
  after: string;
}) {
  if (before === after) return after;
  if (after.length > 512) return <mark>{after}</mark>;
  const a = parts(before),
    b = parts(after);
  const dp = Array.from(
    { length: a.length + 1 },
    () => new Uint16Array(b.length + 1),
  );
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--) {
      dp[i][j] =
        a[i] === b[j]
          ? dp[i + 1][j + 1] + 1
          : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  const changed = Array<boolean>(b.length).fill(true);
  let i = 0,
    j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      changed[j] = false;
      i++;
      j++;
    } else if (dp[i + 1][j] > dp[i][j + 1]) i++;
    else j++;
  }
  // Group a replaced prefix with its separator (IMG_ → Iceland_).
  const end = b.indexOf("_");
  if (
    end > 0 &&
    a.includes("_") &&
    changed.slice(0, end).some(Boolean) &&
    changed.slice(0, end).filter(Boolean).length >= end - 1
  ) {
    changed.fill(true, 0, end + 1);
  }
  const spans = [];
  for (let from = 0; from < b.length;) {
    let to = from + 1;
    while (to < b.length && changed[to] === changed[from]) to++;
    const text = b.slice(from, to).join("");
    spans.push(changed[from] ? <mark key={from}>{text}</mark> : text);
    from = to;
  }
  return spans;
});
