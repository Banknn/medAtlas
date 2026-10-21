/** The item at a position, failing the test with a clear message if there is none. */
export function nth<T>(items: readonly T[], index: number): T {
  const item = items[index];
  if (item === undefined) throw new Error(`expected an item at position ${index}`);
  return item;
}
