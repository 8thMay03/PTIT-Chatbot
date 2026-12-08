import { useEffect, useId, useState, type FormEvent, type ReactNode } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";
import { ErrorAlert } from "@/components/common";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { groups as groupsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { DatasetItem, KnowledgeGroup } from "@/api/types";
import {
  GROUP_LIMITS,
  buildCreatePayload,
  buildUpdatePayload,
  emptyGroupForm,
  serverGroupErrors,
  toGroupForm,
  validateGroupForm,
  type GroupField,
  type GroupFieldErrors,
  type GroupFormValue,
} from "./groupForm";

type LoadState = { kind: "ready" } | { kind: "loading" } | { kind: "error"; message: string };

const FIELD_ORDER: GroupField[] = ["name", "department", "contact", "description"];

/**
 * Tạo nhóm (`groupId` = null) hoặc sửa nhóm tri thức. Khi sửa, nạp `GET /datasets/{id}` lúc mở
 * để có mô tả mới nhất và chỉ gửi trường đã đổi.
 */
export function GroupFormDialog({
  open,
  groupId,
  groups,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  groupId: string | null;
  /** Danh sách nhóm hiện có: dùng để báo nhóm mặc định bị thay và nhóm bật cuối cùng. */
  groups: KnowledgeGroup[];
  onOpenChange: (open: boolean) => void;
  onSaved: (saved: DatasetItem, created: boolean) => void;
}) {
  const uid = useId();
  const editing = groupId !== null;
  const [original, setOriginal] = useState<DatasetItem | null>(null);
  const [load, setLoad] = useState<LoadState>({ kind: "ready" });
  const [form, setForm] = useState<GroupFormValue>(emptyGroupForm);
  const [errors, setErrors] = useState<GroupFieldErrors>({});
  const [general, setGeneral] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmingDisable, setConfirmingDisable] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (!open) return;
    setErrors({});
    setGeneral("");
    setConfirmingDisable(false);
    setBusy(false);
    if (groupId === null) {
      setOriginal(null);
      setForm(emptyGroupForm);
      setLoad({ kind: "ready" });
      return;
    }
    const controller = new AbortController();
    setLoad({ kind: "loading" });
    groupsApi
      .get(groupId, controller.signal)
      .then((group) => {
        setOriginal(group);
        setForm(toGroupForm(group));
        setLoad({ kind: "ready" });
      })
      .catch((err) => {
        if (!controller.signal.aborted) setLoad({ kind: "error", message: errorMessage(err) });
      });
    return () => controller.abort();
  }, [open, groupId, reloadKey]);

  const patch = (next: Partial<GroupFormValue>) => {
    setForm((prev) => ({ ...prev, ...next }));
    // Sửa trường nào thì bỏ lỗi của trường đó.
    setErrors((prev) => {
      const copy = { ...prev };
      for (const key of Object.keys(next)) delete copy[key as GroupField];
      return copy;
    });
    if ("enabled" in next) setConfirmingDisable(false);
  };

  const otherDefault = groups.find((group) => group.is_default && group.id !== groupId) ?? null;
  const lastEnabled = !groups.some((group) => group.is_enabled && group.id !== groupId);
  const disabling = editing && original !== null && original.enabled && !form.enabled;
  const disableNeedsConfirm = disabling && (Boolean(original?.is_default) || lastEnabled);

  const focusField = (field: GroupField) => document.getElementById(`${uid}-${field}`)?.focus();

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || load.kind !== "ready") return;
    const invalid = validateGroupForm(form);
    const firstInvalid = FIELD_ORDER.find((field) => invalid[field]);
    if (firstInvalid) {
      setErrors(invalid);
      setGeneral("");
      focusField(firstInvalid);
      return;
    }
    if (disableNeedsConfirm && !confirmingDisable) {
      setConfirmingDisable(true);
      return;
    }
    setBusy(true);
    setErrors({});
    setGeneral("");
    try {
      if (editing && original) {
        const payload = buildUpdatePayload(original, form);
        if (Object.keys(payload).length === 0) {
          onOpenChange(false);
          return;
        }
        onSaved(await groupsApi.update(original.id, payload), false);
      } else {
        onSaved(await groupsApi.create(buildCreatePayload(form)), true);
      }
    } catch (err) {
      const mapped = serverGroupErrors(err);
      setErrors(mapped.fields);
      setGeneral(mapped.general || (Object.keys(mapped.fields).length ? "" : errorMessage(err)));
      const field = FIELD_ORDER.find((name) => mapped.fields[name]);
      if (field) focusField(field);
      setBusy(false);
    }
  };

  const fieldProps = (field: GroupField) => ({
    id: `${uid}-${field}`,
    value: form[field],
    disabled: busy,
    "aria-invalid": errors[field] ? (true as const) : undefined,
    "aria-describedby": errors[field] ? `${uid}-${field}-error` : undefined,
  });

  return (
    <Dialog open={open} onOpenChange={(next) => !busy && onOpenChange(next)}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <form onSubmit={submit} className="grid gap-5" noValidate>
          <DialogHeader>
            <DialogTitle>{editing ? "Sửa nhóm tri thức" : "Thêm nhóm tri thức"}</DialogTitle>
            <DialogDescription>
              Phòng ban phụ trách được nêu cho sinh viên khi hệ thống không đủ căn cứ để trả lời câu hỏi thuộc nhóm này.
            </DialogDescription>
          </DialogHeader>

          {general ? <ErrorAlert message={general} guidance="" /> : null}

          {load.kind === "loading" ? (
            <p className="flex items-center gap-2 py-6 text-[13px] text-[var(--muted-foreground)]" role="status">
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              Đang tải thông tin nhóm…
            </p>
          ) : load.kind === "error" ? (
            <ErrorAlert
              message={`Không tải được thông tin nhóm. ${load.message}`}
              guidance=""
              action={
                <Button type="button" variant="outline" size="sm" onClick={() => setReloadKey((key) => key + 1)}>
                  Thử lại
                </Button>
              }
            />
          ) : (
            <div className="grid gap-4">
              <Field uid={uid} field="name" label="Tên nhóm" required error={errors.name}>
                <Input
                  {...fieldProps("name")}
                  onChange={(event) => patch({ name: event.target.value })}
                  maxLength={GROUP_LIMITS.name}
                  aria-required="true"
                  autoComplete="off"
                  placeholder="Ví dụ: Học phí"
                />
              </Field>

              <Field uid={uid} field="department" label="Phòng ban phụ trách" required error={errors.department}>
                <Input
                  {...fieldProps("department")}
                  onChange={(event) => patch({ department: event.target.value })}
                  maxLength={GROUP_LIMITS.department}
                  aria-required="true"
                  placeholder="Ví dụ: Phòng Kế hoạch – Tài chính"
                />
              </Field>

              <Field uid={uid} field="contact" label="Liên hệ" error={errors.contact}>
                <Input
                  {...fieldProps("contact")}
                  onChange={(event) => patch({ contact: event.target.value })}
                  maxLength={GROUP_LIMITS.contact}
                  placeholder="Email, số điện thoại hoặc địa chỉ phòng"
                />
              </Field>

              <Field uid={uid} field="description" label="Mô tả" error={errors.description}>
                <Textarea
                  {...fieldProps("description")}
                  onChange={(event) => patch({ description: event.target.value })}
                  maxLength={GROUP_LIMITS.description}
                  rows={3}
                  placeholder="Nhóm gồm những văn bản nào"
                />
              </Field>

              <div className="grid gap-3 rounded-[var(--v2-radius)] border border-[var(--ui-border)] p-3">
                <SwitchRow
                  id={`${uid}-enabled`}
                  label="Bật nhóm"
                  hint="Tắt nhóm thì sinh viên không nhận được câu trả lời từ tài liệu của nhóm."
                  checked={form.enabled}
                  disabled={busy}
                  onChange={(enabled) => patch({ enabled })}
                />
                <SwitchRow
                  id={`${uid}-default`}
                  label="Đặt làm nhóm mặc định"
                  hint={
                    form.isDefault && otherDefault && !original?.is_default
                      ? `Nhóm “${otherDefault.name}” sẽ thôi là nhóm mặc định.`
                      : original?.is_default && !form.isDefault
                        ? "Hệ thống sẽ không còn nhóm mặc định cho tới khi bạn chọn nhóm khác."
                        : "Khi không xác định được nhóm, sinh viên được chỉ tới phòng ban của nhóm mặc định."
                  }
                  checked={form.isDefault}
                  disabled={busy}
                  onChange={(isDefault) => patch({ isDefault })}
                />
              </div>

              {confirmingDisable ? (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-[10px] border border-[#f2dc9b] bg-[var(--ui-warning-soft)] px-3.5 py-3 text-[13px] leading-[19px]"
                >
                  <AlertTriangle className="mt-0.5 size-4 shrink-0 text-[var(--ui-warning)]" aria-hidden="true" />
                  <p className="text-[var(--foreground)]/90">
                    <span className="font-semibold text-[var(--foreground)]">
                      {original?.is_default ? "Đây là nhóm mặc định." : "Đây là nhóm đang bật cuối cùng."}
                    </span>{" "}
                    {lastEnabled
                      ? "Tắt nhóm này thì chatbot không còn tài liệu nào để trả lời sinh viên."
                      : "Tắt nhóm này thì sinh viên không được chỉ tới phòng ban dự phòng khi câu hỏi không thuộc nhóm nào."}{" "}
                    Bấm “Vẫn tắt nhóm” để xác nhận.
                  </p>
                </div>
              ) : null}
            </div>
          )}

          <DialogFooter>
            <Button variant="outline" type="button" onClick={() => onOpenChange(false)} disabled={busy}>
              Hủy
            </Button>
            <Button type="submit" disabled={busy || load.kind !== "ready"}>
              {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
              {confirmingDisable ? "Vẫn tắt nhóm" : editing ? "Lưu thay đổi" : "Tạo nhóm"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Field({
  uid,
  field,
  label,
  required = false,
  error,
  children,
}: {
  uid: string;
  field: GroupField;
  label: string;
  required?: boolean;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="grid gap-1.5">
      <Label htmlFor={`${uid}-${field}`}>
        {label}
        {required ? (
          <span className="text-destructive" aria-hidden="true">
            *
          </span>
        ) : null}
      </Label>
      {children}
      {error ? (
        <p id={`${uid}-${field}-error`} className="text-xs text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  );
}

function SwitchRow({
  id,
  label,
  hint,
  checked,
  disabled,
  onChange,
}: {
  id: string;
  label: string;
  hint: string;
  checked: boolean;
  disabled: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="grid gap-0.5">
        <Label htmlFor={id}>{label}</Label>
        <p id={`${id}-hint`} className="text-xs leading-[17px] text-[var(--muted-foreground)]">
          {hint}
        </p>
      </div>
      <Switch
        id={id}
        checked={checked}
        disabled={disabled}
        onCheckedChange={onChange}
        aria-describedby={`${id}-hint`}
        className="mt-0.5"
      />
    </div>
  );
}
