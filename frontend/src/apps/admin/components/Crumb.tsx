import { navigate } from "@/apps/admin/lib/nav";

export function Crumb({ items }: { items: Array<{ label: string; path?: string }> }) {
  return (
    <nav className="flex items-center gap-1.5 text-xs leading-4 text-[var(--muted-foreground)]" aria-label="Đường dẫn">
      {items.map((item, index) => (
        <span key={item.label} className="inline-flex items-center gap-1.5">
          {index > 0 ? <span className="text-[var(--subtle-foreground)]">/</span> : null}
          {item.path ? (
            <a
              href={item.path}
              className="hover:text-[var(--foreground)] hover:underline"
              onClick={(event) => {
                event.preventDefault();
                navigate(item.path as string);
              }}
            >
              {item.label}
            </a>
          ) : (
            <span className="text-[var(--foreground)]">{item.label}</span>
          )}
        </span>
      ))}
    </nav>
  );
}
