"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import "./curtain.css";

const SESSION_KEY = "ipl_si_curtain_seen_v1";
const REVEAL_THRESHOLD = 0.72; // Progress (0..1) where curtain finishes lifting automatically

type Phase = "hidden" | "descending" | "interactive" | "exiting";

export function CurtainIntro() {
  const [phase, setPhase] = useState<Phase>("hidden");
  const [titleVisible, setTitleVisible] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);

  const rootRef = useRef<HTMLDivElement | null>(null);
  const titleWrapRef = useRef<HTMLDivElement | null>(null);
  const skipBtnRef = useRef<HTMLButtonElement | null>(null);

  // Refs for 60fps compositor-thread spring interpolation without React re-renders
  const targetProgressRef = useRef(0);
  const currentProgressRef = useRef(0);
  const pointerAnchorYRef = useRef<number | null>(null);
  const touchStartYRef = useRef<number | null>(null);
  const touchLastYRef = useRef<number | null>(null);
  const touchLastTimeRef = useRef<number>(0);
  const rafRef = useRef<number | null>(null);
  const exitedRef = useRef(false);

  const applyTransform = useCallback((progress: number) => {
    const el = rootRef.current;
    if (!el) return;
    const clamped = Math.max(0, Math.min(1, progress));
    // Slight ease-out curve on visual drape height so lifting feels luxuriously weighted
    el.style.transform = `translate3d(0, ${-clamped * 102}%, 0)`;
    if (titleWrapRef.current) {
      titleWrapRef.current.style.transform = `translate3d(0, ${clamped * 24}px, 0)`;
      titleWrapRef.current.style.opacity = String(Math.max(0, 1 - clamped * 1.35));
    }
  }, []);

  const finishAndUnmount = useCallback(() => {
    if (exitedRef.current) return;
    exitedRef.current = true;
    try {
      sessionStorage.setItem(SESSION_KEY, "1");
    } catch {
      // Ignore storage errors in restricted browsing modes
    }
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    setPhase("exiting");
    const el = rootRef.current;
    if (el) {
      el.style.transform = reducedMotion ? "translate3d(0, 0%, 0)" : "translate3d(0, -102%, 0)";
      el.style.opacity = "0";
    }
    const delay = reducedMotion ? 280 : 820;
    window.setTimeout(() => {
      document.body.style.overflow = "";
      setPhase("hidden");
    }, delay);
  }, [reducedMotion]);

  // Client-only session check prevents any SSR/hydration mismatch
  useEffect(() => {
    if (typeof window === "undefined") return;
    const alreadySeen = (() => {
      try {
        return sessionStorage.getItem(SESSION_KEY) === "1";
      } catch {
        return false;
      }
    })();
    if (alreadySeen) return;

    const prefersReduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    setReducedMotion(prefersReduce);
    document.body.style.overflow = "hidden";

    if (prefersReduce) {
      // Skip spatial descent; display calm static ivory reveal card with instant skip/enter
      setPhase("interactive");
      setTitleVisible(true);
      return;
    }

    setPhase("descending");
    const tEnter = window.setTimeout(() => {
      setTitleVisible(true);
      setPhase("interactive");
    }, 1150);

    return () => {
      window.clearTimeout(tEnter);
      document.body.style.overflow = "";
    };
  }, []);

  // Ensure scroll lock always cleans up cleanly on unmount
  useEffect(() => {
    return () => {
      document.body.style.overflow = "";
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    };
  }, []);

  // Interactive spring-lerp loop (active only during interactive lift)
  useEffect(() => {
    if (phase !== "interactive" || reducedMotion) return;

    const step = () => {
      if (exitedRef.current) return;
      const diff = targetProgressRef.current - currentProgressRef.current;
      // Critically damped silky follow
      currentProgressRef.current += diff * 0.14;
      if (Math.abs(diff) < 0.001) {
        currentProgressRef.current = targetProgressRef.current;
      }
      applyTransform(currentProgressRef.current);

      if (currentProgressRef.current >= REVEAL_THRESHOLD || targetProgressRef.current >= 0.88) {
        finishAndUnmount();
        return;
      }
      rafRef.current = requestAnimationFrame(step);
    };

    rafRef.current = requestAnimationFrame(step);
    return () => {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, [phase, reducedMotion, applyTransform, finishAndUnmount]);

  // Desktop cursor upward reveal + mobile swipe + keyboard shortcuts
  useEffect(() => {
    if (phase !== "interactive") return;

    const onMouseMove = (e: MouseEvent) => {
      if (reducedMotion || exitedRef.current) return;
      const vh = Math.max(1, window.innerHeight);
      if (pointerAnchorYRef.current === null) {
        // Set natural anchor at the first cursor Y position (or at least 55% down viewport)
        pointerAnchorYRef.current = Math.max(e.clientY, vh * 0.55);
        return;
      }
      // If user moves lower, gently reset anchor down so lifting always responds intuitively upward
      if (e.clientY > pointerAnchorYRef.current) {
        pointerAnchorYRef.current = e.clientY;
      }
      const deltaUp = pointerAnchorYRef.current - e.clientY;
      const travel = Math.max(180, pointerAnchorYRef.current * 0.82);
      const next = Math.max(0, Math.min(1, deltaUp / travel));
      targetProgressRef.current = Math.max(targetProgressRef.current, next);
      // Reaching near the very top edge completes reveal immediately
      if (e.clientY <= vh * 0.10 && deltaUp >= 60) {
        finishAndUnmount();
      }
    };

    const onTouchStart = (e: TouchEvent) => {
      if (e.touches.length !== 1) return;
      touchStartYRef.current = e.touches[0].clientY;
      touchLastYRef.current = e.touches[0].clientY;
      touchLastTimeRef.current = performance.now();
    };

    const onTouchMove = (e: TouchEvent) => {
      if (reducedMotion || touchStartYRef.current === null || e.touches.length !== 1) return;
      const y = e.touches[0].clientY;
      const deltaUp = touchStartYRef.current - y;
      const vh = Math.max(1, window.innerHeight);
      if (deltaUp > 0) {
        targetProgressRef.current = Math.max(0, Math.min(1, deltaUp / (vh * 0.42)));
      }
      touchLastYRef.current = y;
      touchLastTimeRef.current = performance.now();
    };

    const onTouchEnd = () => {
      if (touchStartYRef.current === null || touchLastYRef.current === null) return;
      const deltaUp = touchStartYRef.current - touchLastYRef.current;
      const elapsed = Math.max(16, performance.now() - touchLastTimeRef.current);
      if (deltaUp > 90 || targetProgressRef.current >= 0.42 || (deltaUp / elapsed > 0.6)) {
        finishAndUnmount();
      } else {
        targetProgressRef.current = 0;
      }
      touchStartYRef.current = null;
      touchLastYRef.current = null;
    };

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" || e.key === "ArrowUp" || e.key === "PageUp" || e.key === " " || e.key === "Enter") {
        e.preventDefault();
        finishAndUnmount();
      }
    };

    window.addEventListener("mousemove", onMouseMove, { passive: true });
    window.addEventListener("touchstart", onTouchStart, { passive: true });
    window.addEventListener("touchmove", onTouchMove, { passive: true });
    window.addEventListener("touchend", onTouchEnd, { passive: true });
    window.addEventListener("keydown", onKeyDown);

    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("touchstart", onTouchStart);
      window.removeEventListener("touchmove", onTouchMove);
      window.removeEventListener("touchend", onTouchEnd);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [phase, reducedMotion, finishAndUnmount]);

  if (phase === "hidden") return null;

  const isExiting = phase === "exiting";
  const initialStyle: React.CSSProperties =
    phase === "descending"
      ? {}
      : isExiting
      ? {
          transform: reducedMotion ? "translate3d(0, 0%, 0)" : "translate3d(0, -102%, 0)",
          opacity: 0,
        }
      : { transform: "translate3d(0, 0%, 0)" };

  return (
    <div
      ref={rootRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby="ipl-curtain-heading"
      style={initialStyle}
      className={`ipl-curtain-root ${
        phase === "descending" ? "ipl-curtain-descend" : ""
      } ${isExiting ? "ipl-curtain-exit" : ""}`}
    >
      <div className="ipl-curtain-fabric flex flex-col items-center justify-center px-6">
        {/* Centered champagne-gold signature */}
        <div
          ref={titleWrapRef}
          className="flex flex-col items-center text-center"
          style={{
            opacity: titleVisible ? 1 : 0,
            transform: titleVisible ? "translate3d(0, 0, 0)" : "translate3d(0, 10px, 0)",
          }}
        >
          <div className={`ipl-curtain-ornament mb-6 ipl-curtain-title-in`} />
          <h1
            id="ipl-curtain-heading"
            className="ipl-curtain-title ipl-curtain-title-in text-3xl sm:text-5xl md:text-6xl leading-tight"
          >
            BY - Bhargav
          </h1>
          <div className={`ipl-curtain-ornament mt-6 ipl-curtain-title-in`} />

          <p className="ipl-curtain-hint ipl-curtain-title-in mt-8 text-[11px] sm:text-xs uppercase font-medium">
            {reducedMotion ? "Press Enter or click below to enter" : "Move cursor up or swipe up to enter"}
          </p>
        </div>

        {/* Accessible skip / enter control */}
        <button
          ref={skipBtnRef}
          type="button"
          onClick={finishAndUnmount}
          aria-label="Skip intro curtain"
          className="ipl-curtain-skip absolute bottom-8 left-1/2 -translate-x-1/2 px-5 py-2 rounded-full text-[11px] uppercase tracking-[0.2em] font-medium cursor-pointer"
        >
          Skip
        </button>

        {/* Subtle champagne bottom hem */}
        <div className="ipl-curtain-hem" />
      </div>
    </div>
  );
}
