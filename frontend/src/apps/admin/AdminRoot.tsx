import { useEffect, useState } from "react";
import { Toaster } from "@/components/common";
import { adminAuth } from "@/api/admin";
import { onUnauthorized } from "@/api/http";
import { AdminLayout } from "@/apps/admin/layout/AdminLayout";
import { useRoute } from "@/apps/admin/lib/nav";
import { ConfigPage } from "@/apps/admin/pages/ConfigPage";
import { DocumentPage } from "@/apps/admin/pages/DocumentPage";
import { DocumentsPage } from "@/apps/admin/pages/DocumentsPage";
import { FeedbackPage } from "@/apps/admin/pages/FeedbackPage";
import { LoginPage } from "@/apps/admin/pages/LoginPage";
import { ReviewPage } from "@/apps/admin/pages/ReviewPage";
import { UploadPage } from "@/apps/admin/pages/UploadPage";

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
    if (session === "signed-out") return <LoginPage onSignedIn={() => setSession("signed-in")} />;
    return (
      <AdminLayout route={route} onLogout={logout}>
        {route.page === "documents" ? <DocumentsPage /> : null}
        {route.page === "upload" ? <UploadPage group={route.group} /> : null}
        {route.page === "document" ? <DocumentPage key={route.id} id={route.id} /> : null}
        {route.page === "review" ? <ReviewPage key={route.id} id={route.id} replaces={route.replaces} /> : null}
        {route.page === "feedback" ? <FeedbackPage /> : null}
        {route.page === "config" ? <ConfigPage tab={route.tab} /> : null}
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
