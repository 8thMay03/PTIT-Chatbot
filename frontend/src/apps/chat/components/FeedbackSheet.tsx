import { useState, type FormEvent } from "react";
import { Drawer } from "vaul";
import { errorMessage, errorStatus } from "@/api/errors";
import { feedback as feedbackApi } from "@/api/student";
import { ErrorAlert } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";

export type FeedbackDraft = { turnKey: string; messageId: string };

/** M8: chọn không hữu ích thì nhập góp ý (UC06 b2), không bắt buộc; Vaul drawer trên điện thoại. */
export function FeedbackSheet({
  desktop,
  draft,
  onClose,
  onSent,
  onUnauthorized,
}: {
  desktop: boolean;
  draft: FeedbackDraft;
  onClose: () => void;
  onSent: () => void;
  onUnauthorized: () => void;
}) {
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await feedbackApi.submit(draft.messageId, "not_helpful", comment);
      onSent();
    } catch (err) {
      if (errorStatus(err) === 401) onUnauthorized();
      else setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const formBody = (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div className="space-y-1">
        <label htmlFor="feedback-comment" className="text-[13px] font-medium text-[var(--foreground)]">
          Góp ý
        </label>
        <Textarea
          id="feedback-comment"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          maxLength={1000}
          placeholder="VD: Thiếu thông tin cho sinh viên hệ liên thông"
          className="h-24 resize-none rounded-[var(--v2-radius)] border-[var(--input)] bg-[var(--card)] text-base leading-6 lg:text-[15px] lg:leading-[22px]"
        />
        <div className="text-right text-xs text-[var(--subtle-foreground)]">{comment.length}/1000</div>
      </div>

      {error ? <ErrorAlert message={error} /> : null}

      <div className="flex gap-2">
        <Button
          type="button"
          variant="outline"
          onClick={onClose}
          disabled={busy}
          className="h-11 flex-1 rounded-[var(--v2-radius)] border-[var(--input)] lg:h-9"
        >
          Bỏ qua
        </Button>
        <Button
          type="submit"
          disabled={busy}
          className="h-11 flex-1 rounded-[var(--v2-radius)] bg-[var(--primary)] text-white hover:bg-[var(--primary-hover)] lg:h-9"
        >
          {busy ? "Đang gửi…" : "Gửi góp ý"}
        </Button>
      </div>
    </form>
  );

  if (desktop) {
    return (
      <Dialog open={true} onOpenChange={(next) => !next && onClose()}>
        <DialogContent className="sm:max-w-[440px]">
          <DialogHeader>
            <DialogTitle className="text-[17px] font-semibold">Câu trả lời chưa hữu ích?</DialogTitle>
            <DialogDescription className="text-sm text-[var(--muted-foreground)]">
              Góp ý giúp quản trị viên bổ sung tài liệu. Không bắt buộc.
            </DialogDescription>
          </DialogHeader>
          {formBody}
        </DialogContent>
      </Dialog>
    );
  }

  return (
    <Drawer.Root open={true} onOpenChange={(next) => !next && onClose()}>
      <Drawer.Portal>
        <Drawer.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Drawer.Content
          aria-label="Góp ý câu trả lời"
          className="fixed inset-x-0 bottom-0 z-50 flex flex-col gap-4 rounded-t-[16px] bg-[var(--background)] px-5 pb-6 pt-2.5 text-[var(--foreground)] shadow-[var(--v2-shadow-lg)] outline-none"
        >
          <div className="flex justify-center">
            <Drawer.Handle className="h-1 w-10 rounded-full bg-[var(--input)]" />
          </div>
          <div>
            <Drawer.Title className="text-[17px] font-semibold leading-6 tracking-[-0.015em]">
              Câu trả lời chưa hữu ích?
            </Drawer.Title>
            <Drawer.Description className="mt-1 text-sm text-[var(--muted-foreground)]">
              Góp ý giúp quản trị viên bổ sung tài liệu. Không bắt buộc.
            </Drawer.Description>
          </div>
          {formBody}
        </Drawer.Content>
      </Drawer.Portal>
    </Drawer.Root>
  );
}
