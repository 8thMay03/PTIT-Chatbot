import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle } from "lucide-react";
import { motion } from "motion/react";
import { cn } from "cn";
import { Toaster, useMotionPresets } from "@/components/app";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { adminAuth } from "../api/adminApi";
import { onUnauthorized } from "../api/client";
import { errorMessage } from "../api/http";
import { useRoute } from "./nav";
import { AdminLayout } from "./shared";
import { ConfigPage } from "./pages/ConfigPage";
import { DocumentPage } from "./pages/DocumentPage";
import { DocumentsPage } from "./pages/DocumentsPage";
import { FeedbackPage } from "./pages/FeedbackPage";
import { ReviewPage } from "./pages/ReviewPage";
import { UploadPage } from "./pages/UploadPage";

type Session = "checking" | "signed-out" | "signed-in";

export function AdminRoot() {
  const [session, setSession] = useState<Session>("checking");
  const route = useRoute();

  useEffect(() => {
    adminAuth
      .session()
      .then((data) => setSession(data.authenticated ? "signed-in" : "signed-out"))
      .catch(() => setSession("signed-out"));
    // Phiên hết hạn giữa chừng: quay lại màn đăng nhập.
    const unsubscribe = onUnauthorized(() => setSession("signed-out"));
    return () => {
      unsubscribe();
    };
  }, []);

  const logout = () => {
    void adminAuth.logout().finally(() => setSession("signed-out"));
  };

  const content = (() => {
    if (session === "checking") return <div className="app-loading" role="status" aria-label="Đang tải" />;
    if (session === "signed-out") return <AdminLogin onSignedIn={() => setSession("signed-in")} />;
    return (
      <AdminLayout route={route} onLogout={logout}>
        {route.page === "documents" ? <DocumentsPage /> : null}
        {route.page === "upload" ? <UploadPage /> : null}
        {route.page === "document" ? <DocumentPage key={route.id} id={route.id} /> : null}
        {route.page === "review" ? <ReviewPage key={route.id} id={route.id} replaces={route.replaces} /> : null}
        {route.page === "feedback" ? <FeedbackPage /> : null}
        {route.page === "config" ? <ConfigPage /> : null}
      </AdminLayout>
    );
  })();

  return (
    <>
      {content}
      <Toaster />
    </>
  );
}

/** A1: đăng nhập trang quản trị trên nền chấm, thẻ giữa (CN01, mục 2.5.6). */
export function AdminLogin({ onSignedIn }: { onSignedIn: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [shakeKey, setShakeKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const presets = useMotionPresets();

  const shakeSeq = shakeKey % 2 === 1 ? [0, -4, 4, 0] : [0, 4, -4, 0];
  const shakeAnimation = !presets.reduced && error && shakeKey > 0 ? { x: shakeSeq } : { x: 0 };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!email.trim() || !password) {
      setShakeKey((k) => k + 1);
      setError("Nhập email và mật khẩu quản trị.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await adminAuth.login(email.trim(), password);
      if (result.authenticated) onSignedIn();
    } catch (err) {
      setShakeKey((k) => k + 1);
      setError(errorMessage(err, "Không đăng nhập được."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main
      className="flex min-h-dvh flex-col items-center justify-center gap-6 bg-[var(--secondary)] px-6 py-10 text-[var(--foreground)]"
      style={{
        backgroundImage: "radial-gradient(#e2dfd9 1px, transparent 1px)",
        backgroundSize: "20px 20px",
      }}
    >
      <div className="flex items-center gap-2.5">
        <motion.span
          {...presets.pop}
          className="grid size-8 place-items-center rounded-[9px] bg-[var(--primary)] text-sm font-bold text-white"
        >
          P
        </motion.span>
        <span className="text-[15px] font-semibold leading-5 tracking-[-0.01em]">Trợ lý PTIT</span>
        <Badge variant="outline" className="h-[22px] border-[var(--ui-border)] bg-[var(--card)] px-2 text-xs font-normal text-[var(--muted-foreground)]">
          Quản trị
        </Badge>
      </div>

      <motion.div {...presets.rise} className="w-full max-w-[400px]">
        <Card className="border-[var(--ui-border)] bg-[var(--card)] p-8 shadow-[var(--v2-shadow-md)]">
          <form onSubmit={submit} noValidate className="flex flex-col gap-5">
            <div className="flex flex-col gap-1.5">
              <h1 className="text-[22px] font-semibold leading-7 tracking-[-0.02em]">Đăng nhập quản trị</h1>
              <p className="text-[13px] leading-[19px] text-[var(--muted-foreground)]">
                Quản lý tài liệu tri thức, phiên bản văn bản và phản hồi của sinh viên.
              </p>
            </div>

            <div className="flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="admin-email" className="text-[13px] font-medium leading-[18px]">
                  Email
                </Label>
                <Input
                  id="admin-email"
                  type="email"
                  placeholder="admin@ptit.edu.vn"
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    if (error) setError("");
                  }}
                  autoComplete="username"
                  required
                  className="h-9 rounded-[var(--v2-radius)] border-[var(--input)] bg-[var(--card)] text-sm"
                />
              </div>

              <motion.div
                animate={shakeAnimation}
                transition={{ duration: 0.35 }}
                className="flex flex-col gap-1.5"
              >
                <Label htmlFor="admin-password" className="text-[13px] font-medium leading-[18px]">
                  Mật khẩu
                </Label>
                <Input
                  id="admin-password"
                  type="password"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (error) setError("");
                  }}
                  autoComplete="current-password"
                  required
                  aria-invalid={error ? "true" : undefined}
                  className={cn(
                    "h-9 rounded-[var(--v2-radius)] border-[var(--input)] bg-[var(--card)] text-sm",
                    error && "border-[var(--destructive)] focus-visible:ring-[var(--destructive)]/20"
                  )}
                />
                {error ? (
                  <motion.span
                    {...presets.riseSm}
                    role="alert"
                    className="flex items-center gap-1.5 text-xs leading-4 text-[var(--destructive)]"
                  >
                    <AlertCircle className="size-3.5 shrink-0" aria-hidden="true" />
                    <span>{error}</span>
                  </motion.span>
                ) : null}
              </motion.div>
            </div>

            <motion.div whileTap={presets.reduced ? undefined : { scale: 0.98 }}>
              <Button
                type="submit"
                disabled={busy}
                className="h-10 w-full rounded-[var(--v2-radius)] bg-[var(--primary)] text-sm font-medium text-white hover:bg-[var(--primary-hover)]"
              >
                {busy ? "Đang đăng nhập…" : "Đăng nhập"}
              </Button>
            </motion.div>
          </form>
        </Card>
      </motion.div>

      <p className="text-xs leading-4 text-[var(--subtle-foreground)]">
        Chỉ dành cho quản trị viên. Sinh viên đăng nhập tại trang trò chuyện.
      </p>
    </main>
  );
}
