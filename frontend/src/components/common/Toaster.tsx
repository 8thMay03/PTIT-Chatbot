import { useEffect, useState, type CSSProperties } from "react";
import { CircleCheckIcon, InfoIcon, Loader2Icon, OctagonXIcon, TriangleAlertIcon } from "lucide-react";
import { Toaster as Sonner, type ToasterProps } from "sonner";

const DESKTOP_MEDIA = "(min-width: 1024px)";

function useDesktopToaster(): boolean {
  const read = () => (typeof window !== "undefined" && window.matchMedia?.(DESKTOP_MEDIA).matches === true);
  const [desktop, setDesktop] = useState(read);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return undefined;
    const media = window.matchMedia(DESKTOP_MEDIA);
    const update = () => setDesktop(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  return desktop;
}

/** Khung thông báo Sonner: web ở góc dưới phải, điện thoại ở trên cùng. */
export function Toaster(props: ToasterProps) {
  const desktop = useDesktopToaster();
  return (
    <Sonner
      theme="light"
      position={desktop ? "bottom-right" : "top-center"}
      closeButton
      className="toaster group"
      icons={{
        success: <CircleCheckIcon className="size-4 text-[var(--ui-success)]" />,
        info: <InfoIcon className="size-4 text-[var(--ui-info)]" />,
        warning: <TriangleAlertIcon className="size-4 text-[var(--ui-warning)]" />,
        error: <OctagonXIcon className="size-4 text-[var(--destructive)]" />,
        loading: <Loader2Icon className="size-4 animate-spin text-[var(--primary)]" />,
      }}
      style={
        {
          "--normal-bg": "var(--card)",
          "--normal-text": "var(--foreground)",
          "--normal-border": "var(--ui-border)",
          "--border-radius": "var(--v2-radius-lg)",
          fontFamily: "var(--font-v2)",
        } as CSSProperties
      }
      {...props}
    />
  );
}
