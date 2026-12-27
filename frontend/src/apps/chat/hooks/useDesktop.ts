import { useEffect, useState } from "react";

const DESKTOP_QUERY = "(min-width: 1024px)";

export function useDesktop(embed: boolean): boolean {
  const get = () => !embed && window.matchMedia?.(DESKTOP_QUERY).matches === true;
  const [desktop, setDesktop] = useState(get);

  useEffect(() => {
    if (embed || !window.matchMedia) return undefined;
    const media = window.matchMedia(DESKTOP_QUERY);
    const update = () => setDesktop(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [embed]);

  return desktop;
}
