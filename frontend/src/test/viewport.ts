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

/**
 * `IntersectionObserver` giả: như trình duyệt, mỗi phần tử vừa `observe` được báo trạng thái ban đầu
 * (ở microtask sau); `notifyAll` báo lại mọi phần tử, mô phỏng một lần cuộn. Phần tử có giao với
 * vùng theo dõi hay không do `isIntersecting` quyết định.
 */
export function installIntersectionObserver(isIntersecting: (element: Element) => boolean) {
  const observers = new Set<FakeIntersectionObserver>();
  const original = globalThis.IntersectionObserver;

  class FakeIntersectionObserver {
    private targets = new Set<Element>();
    private pending = new Set<Element>();
    private callback: IntersectionObserverCallback;

    constructor(callback: IntersectionObserverCallback) {
      this.callback = callback;
      observers.add(this);
    }

    observe(target: Element) {
      this.targets.add(target);
      if (this.pending.size === 0) queueMicrotask(() => this.flush());
      this.pending.add(target);
    }

    unobserve(target: Element) {
      this.targets.delete(target);
      this.pending.delete(target);
    }

    disconnect() {
      this.targets.clear();
      this.pending.clear();
      observers.delete(this);
    }

    takeRecords() {
      return [];
    }

    notify(targets: Iterable<Element>) {
      const entries = [...targets].map(
        (target) => ({ target, isIntersecting: isIntersecting(target) }) as unknown as IntersectionObserverEntry
      );
      if (entries.length) this.callback(entries, this as unknown as IntersectionObserver);
    }

    notifyAll() {
      this.notify(this.targets);
    }

    private flush() {
      const targets = [...this.pending];
      this.pending.clear();
      this.notify(targets);
    }
  }

  globalThis.IntersectionObserver = FakeIntersectionObserver as unknown as typeof IntersectionObserver;
  return {
    /** Số observer đang theo dõi (chưa `disconnect`). */
    get activeCount() {
      return observers.size;
    },
    notifyAll() {
      observers.forEach((observer) => observer.notifyAll());
    },
    restore() {
      if (original) globalThis.IntersectionObserver = original;
      else delete (globalThis as { IntersectionObserver?: unknown }).IntersectionObserver;
    },
  };
}
