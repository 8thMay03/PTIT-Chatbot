import { useEffect, useState } from "react";

/** Theo dõi một media query; không có `matchMedia` (jsdom) thì trả `false`. */
export function useMediaQuery(query: string): boolean {
  const get = () => window.matchMedia?.(query).matches === true;
  const [matches, setMatches] = useState(get);

  useEffect(() => {
    if (!window.matchMedia) return undefined;
    const media = window.matchMedia(query);
    const update = () => setMatches(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [query]);

  return matches;
}
