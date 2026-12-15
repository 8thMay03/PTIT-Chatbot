/**
 * `window.matchMedia` giả theo bề rộng màn hình: chỉ hiểu `(min-width: Npx)`. `setWidth` đổi bề rộng
 * và báo `change` cho các truy vấn đổi kết quả. `restore` gỡ bản giả (jsdom không có matchMedia).
 */
export function installViewport(initialWidth: number) {
  let width = initialWidth;
  const lists: Array<{ query: string; listeners: Set<() => void> }> = [];
  const matches = (query: string) => {
    const min = /min-width:\s*(\d+)px/.exec(query);
    return min ? width >= Number(min[1]) : false;
  };
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: (query: string) => {
      const listeners = new Set<() => void>();
      lists.push({ query, listeners });
      return {
        media: query,
        get matches() {
          return matches(query);
        },
        addEventListener: (_type: string, listener: () => void) => listeners.add(listener),
        removeEventListener: (_type: string, listener: () => void) => listeners.delete(listener),
      } as unknown as MediaQueryList;
    },
  });
  return {
    setWidth(next: number) {
      const before = lists.map((entry) => matches(entry.query));
      width = next;
      lists.forEach((entry, index) => {
        if (matches(entry.query) !== before[index]) entry.listeners.forEach((listener) => listener());
      });
    },
    restore() {
      delete (window as { matchMedia?: unknown }).matchMedia;
    },
  };
}
