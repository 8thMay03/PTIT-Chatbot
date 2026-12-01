import { useReducedMotion, type Transition, type Variants } from "motion/react";

export const EASE_OUT = [0.2, 0.8, 0.2, 1] as const;
export const SHEET_EASE = [0.32, 0.72, 0, 1] as const;
export const BENTO_SPRING: Transition = { type: "spring", stiffness: 180, damping: 22 };

export const REDUCED_FADE = {
  initial: { opacity: 0 },
  animate: { opacity: 1 },
  exit: { opacity: 0 },
  transition: { duration: 0.08 } as Transition,
};

export const rise = {
  initial: { opacity: 0, y: 14, scale: 0.97 },
  animate: { opacity: 1, y: 0, scale: 1 },
  exit: { opacity: 0, y: 6, scale: 0.98 },
  transition: { duration: 0.75, ease: EASE_OUT } as Transition,
};

export const riseSm = {
  initial: { opacity: 0, y: 6 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: 4 },
  transition: { duration: 0.45, ease: EASE_OUT } as Transition,
};

export const fade = {
  initial: { opacity: 0 },
  animate: { opacity: 1 },
  exit: { opacity: 0 },
  transition: { duration: 0.42, ease: "easeOut" } as Transition,
};

export const panelIn = {
  initial: { opacity: 0, x: 24 },
  animate: { opacity: 1, x: 0 },
  exit: { opacity: 0, x: 24 },
  transition: { duration: 0.42, ease: EASE_OUT } as Transition,
};

export const pop = {
  initial: { opacity: 0, scale: 0.6 },
  animate: { opacity: 1, scale: 1 },
  exit: { opacity: 0, scale: 0.85 },
  transition: { duration: 0.48, ease: EASE_OUT } as Transition,
};

export function stagger(step = 0.09, delayChildren = 0): Variants {
  return {
    hidden: {},
    show: {
      transition: {
        staggerChildren: step,
        delayChildren,
      },
    },
  };
}

export const bentoItem: Variants = {
  hidden: { opacity: 0, y: 16, scale: 0.96 },
  show: { opacity: 1, y: 0, scale: 1, transition: BENTO_SPRING },
};

export const reducedBentoItem: Variants = {
  hidden: { opacity: 0 },
  show: { opacity: 1, transition: { duration: 0.08 } },
};

/** Giảm mọi chuyển động về fade 80ms khi người dùng bật prefers-reduced-motion. */
export function useMotionPresets() {
  const reduced = Boolean(useReducedMotion());
  return {
    reduced,
    rise: reduced ? REDUCED_FADE : rise,
    riseSm: reduced ? REDUCED_FADE : riseSm,
    fade: reduced ? REDUCED_FADE : fade,
    panelIn: reduced ? REDUCED_FADE : panelIn,
    pop: reduced ? REDUCED_FADE : pop,
    bentoItem: reduced ? reducedBentoItem : bentoItem,
    spring: reduced ? ({ duration: 0.08 } as Transition) : BENTO_SPRING,
    stagger: (step = 0.09, delayChildren = 0): Variants =>
      reduced ? stagger(0, 0) : stagger(step, delayChildren),
  };
}
