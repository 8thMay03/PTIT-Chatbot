import { useCallback, useEffect, useState } from "react";
import { auth } from "@/api/student";
import type { ShellIdentity, StudentProfile } from "@/api/types";
import { Toaster } from "@/components/common";
import { ShellLoading } from "@/apps/chat/components/ShellLoading";
import { ChatPage } from "@/apps/chat/pages/ChatPage";
import { LoginPage } from "@/apps/chat/pages/LoginPage";

const EMBED = new URLSearchParams(window.location.search).get("embed") === "1";
// Ứng dụng vỏ gửi danh tính đã ký qua postMessage (mục 2.5.6), không đặt trên URL.
const SHELL_MESSAGE = "ptit-shell-identity";
const SHELL_TIMEOUT_MS = 10_000;

type Gate = { kind: "checking" } | { kind: "shell" } | { kind: "login" } | { kind: "ready"; user: StudentProfile };

interface NativeBridge {
  ReactNativeWebView?: { postMessage: (data: string) => void };
}

function isShellIdentity(value: unknown): value is ShellIdentity {
  const item = value as ShellIdentity | null;
  return !!item && typeof item.student_code === "string" && typeof item.signature === "string" && typeof item.nonce === "string" && typeof item.timestamp === "number";
}

export function ChatRoot() {
  const [gate, setGate] = useState<Gate>({ kind: "checking" });

  const signedIn = useCallback((user: StudentProfile | null) => {
    if (user) {
      if (window.location.pathname !== "/chat") window.history.replaceState(null, "", `/chat${window.location.search}`);
      setGate({ kind: "ready", user });
    } else {
      setGate({ kind: "login" });
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    auth
      .me()
      .then((me) => {
        if (cancelled) return;
        if (me.authenticated && me.user) signedIn(me.user);
        else setGate(EMBED ? { kind: "shell" } : { kind: "login" });
      })
      .catch(() => !cancelled && setGate(EMBED ? { kind: "shell" } : { kind: "login" }));
    return () => {
      cancelled = true;
    };
  }, [signedIn]);

  useEffect(() => {
    if (gate.kind !== "shell") return undefined;
    let done = false;
    const onMessage = (event: MessageEvent) => {
      let data: unknown = event.data;
      if (typeof data === "string") {
        try {
          data = JSON.parse(data);
        } catch {
          return;
        }
      }
      const payload = data as { type?: string; identity?: unknown } | null;
      if (done || payload?.type !== SHELL_MESSAGE || !isShellIdentity(payload.identity)) return;
      done = true;
      auth
        .shell(payload.identity)
        .then((result) => signedIn(result.user))
        .catch(() => setGate({ kind: "login" }));
    };
    window.addEventListener("message", onMessage);
    // Báo ứng dụng vỏ là khung chat đã sẵn sàng nhận danh tính.
    (window as unknown as NativeBridge).ReactNativeWebView?.postMessage(JSON.stringify({ type: "ptit-chat-ready" }));
    const timer = window.setTimeout(() => {
      if (!done) setGate({ kind: "login" });
    }, SHELL_TIMEOUT_MS);
    return () => {
      window.removeEventListener("message", onMessage);
      window.clearTimeout(timer);
    };
  }, [gate.kind, signedIn]);

  const content = (() => {
    if (gate.kind === "checking") return <div className="app-loading" role="status" aria-label="Đang tải" />;
    if (gate.kind === "shell") return <ShellLoading />;
    if (gate.kind === "login") return <LoginPage onSignedIn={signedIn} />;
    return <ChatPage user={gate.user} embed={EMBED} onSignedOut={() => setGate({ kind: "login" })} />;
  })();

  return (
    <>
      {content}
      <Toaster />
    </>
  );
}
