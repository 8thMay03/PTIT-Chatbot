import { useState, type FormEvent } from "react";
import { BookOpen, ShieldCheck, Users } from "lucide-react";
import { motion } from "motion/react";
import { cn } from "cn";
import loginIllustration from "@/assets/login-illustration.svg";
import { CiteChip, ErrorAlert, useMotionPresets } from "@/components/app";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { errorMessage } from "../api/http";
import { auth } from "../api/student";
import type { StudentProfile } from "../api/types";

interface Props {
  onSignedIn: (user: StudentProfile | null) => void;
}

const DESKTOP_VALUES = [
  {
    icon: BookOpen,
    title: "Có nguồn trích dẫn",
    desc: "Tên văn bản, Điều, Khoản",
  },
  {
    icon: Users,
    title: "Đúng khóa, ngành",
    desc: "Theo mã sinh viên của bạn",
  },
  {
    icon: ShieldCheck,
    title: "Văn bản còn hiệu lực",
    desc: "Bỏ qua bản đã bị thay thế",
  },
] as const;

const MOBILE_VALUES = [
  {
    icon: BookOpen,
    title: "Trả lời từ văn bản chính thức",
    desc: "Kèm số hiệu Điều, Khoản để bạn đối chiếu.",
  },
  {
    icon: Users,
    title: "Đúng khóa, đúng ngành của bạn",
    desc: "Ưu tiên quy định áp dụng cho khóa và ngành theo mã sinh viên.",
  },
] as const;

// M1 (điện thoại) & W1 (web): đăng nhập bằng mã sinh viên và mật khẩu (CN01, mục 2.5.6).
export function LoginPage({ onSignedIn }: Props) {
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [invalidFields, setInvalidFields] = useState<{ code: boolean; password: boolean }>({
    code: false,
    password: false,
  });
  const [shakeKey, setShakeKey] = useState(0);
  const [busy, setBusy] = useState(false);

  const presets = useMotionPresets();
  const shakeSeq = shakeKey % 2 === 1 ? [0, -4, 4, 0] : [0, 4, -4, 0];
  const shakeAnimation = !presets.reduced && shakeKey > 0 ? { x: shakeSeq } : { x: 0 };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const trimmedCode = code.trim();
    if (!trimmedCode || !password) {
      setInvalidFields({ code: !trimmedCode, password: !password });
      setShakeKey((prev) => prev + 1);
      setError("Nhập mã sinh viên và mật khẩu.");
      return;
    }
    setBusy(true);
    setError("");
    setInvalidFields({ code: false, password: false });
    try {
      const result = await auth.studentLogin(trimmedCode, password);
      onSignedIn(result.user);
    } catch (err) {
      setInvalidFields({ code: true, password: true });
      setShakeKey((prev) => prev + 1);
      setError(errorMessage(err, "Không đăng nhập được."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="flex min-h-dvh flex-col bg-[var(--background)] text-[var(--foreground)] lg:flex-row">
      {/* W1 cột trái: giới thiệu, minh họa và 3 giá trị cốt lõi */}
      <aside className="hidden flex-1 flex-col justify-between border-r border-[var(--ui-border)] bg-[var(--secondary)] px-12 py-12 lg:flex xl:px-[72px]">
        <div className="flex items-center gap-2.5">
          <motion.span
            {...presets.pop}
            className="grid size-8 place-items-center rounded-[9px] bg-[var(--primary)] text-sm font-bold text-white shadow-[0_6px_16px_-6px_rgba(143,29,26,0.5)]"
          >
            P
          </motion.span>
          <span className="text-[15px] font-semibold leading-5 tracking-[-0.01em]">
            Trợ lý học vụ PTIT
          </span>
        </div>

        <div className="flex max-w-[520px] flex-col gap-8">
          <motion.div {...presets.riseSm} className="flex flex-col gap-3">
            <h1 className="text-[36px] font-semibold leading-[44px] tracking-[-0.025em]">
              Tra cứu quy định của Học viện trong vài giây
            </h1>
            <p className="text-[15px] leading-6 text-[var(--muted-foreground)]">
              Hỏi bằng tiếng Việt tự nhiên về quy chế đào tạo, học vụ, học phí, lịch thi và đời sống sinh viên.
              Câu trả lời luôn kèm nguồn văn bản để bạn đối chiếu.
            </p>
          </motion.div>

          <motion.figure
            {...presets.rise}
            className="relative m-0 h-[300px] overflow-hidden rounded-[16px] border border-[var(--input)] bg-[#efe9df]"
          >
            <img
              src={loginIllustration}
              alt="Minh họa: điện thoại hiển thị câu trả lời của trợ lý kèm thẻ văn bản gốc, phía sau là khuôn viên Học viện"
              className="block size-full object-cover"
            />
            <figcaption className="absolute bottom-4 left-4 flex items-center gap-2 rounded-full bg-white/90 py-1.5 pl-1.5 pr-3 shadow-[var(--v2-shadow-xs)]">
              <CiteChip id={1} active className="m-0 cursor-default" />
              <span className="text-xs font-medium text-[var(--foreground)]">
                Mỗi câu trả lời kèm Điều, Khoản của văn bản gốc
              </span>
            </figcaption>
          </motion.figure>

          <motion.div
            variants={presets.stagger(0.08)}
            initial="hidden"
            animate="show"
            className="grid grid-cols-3 gap-5"
          >
            {DESKTOP_VALUES.map(({ icon: Icon, title, desc }) => (
              <motion.div key={title} variants={presets.bentoItem} className="flex flex-col gap-2.5">
                <span className="grid size-9 place-items-center rounded-[10px] border border-[var(--ui-border)] bg-white text-[var(--muted-foreground)]">
                  <Icon className="size-4" aria-hidden="true" />
                </span>
                <div>
                  <div className="text-[13px] font-medium leading-[18px]">{title}</div>
                  <div className="mt-0.5 text-xs leading-4 text-[var(--muted-foreground)]">{desc}</div>
                </div>
              </motion.div>
            ))}
          </motion.div>
        </div>

        <p className="text-xs text-[var(--subtle-foreground)]">
          Đồ án tốt nghiệp — Học viện Công nghệ Bưu chính Viễn thông
        </p>
      </aside>

      {/* Cột form dùng chung cho M1 (điện thoại) và W1 (web) */}
      <section className="flex flex-1 flex-col justify-center px-6 pb-6 pt-14 lg:w-[560px] lg:flex-none lg:p-12">
        <div className="mx-auto flex w-full max-w-[360px] flex-1 flex-col justify-between gap-8 lg:flex-initial lg:justify-center lg:gap-6">
          <div className="flex flex-col gap-8 lg:gap-6">
            {/* Đầu trang M1 trên điện thoại */}
            <div className="flex flex-col gap-5 lg:hidden">
              <motion.div
                {...presets.pop}
                className="grid size-11 place-items-center rounded-[12px] bg-[var(--primary)] text-[18px] font-bold text-white shadow-[0_6px_16px_-6px_rgba(143,29,26,0.6)]"
              >
                P
              </motion.div>
              <div className="flex flex-col gap-2">
                <h1 className="text-[26px] font-semibold leading-[34px] tracking-[-0.02em]">
                  Trợ lý học vụ PTIT
                </h1>
                <p className="text-sm leading-[21px] text-[var(--muted-foreground)]">
                  Hỏi đáp về quy chế, học vụ, học phí, lịch thi và đời sống sinh viên. Mỗi câu trả lời đều dẫn nguồn
                  từ văn bản chính thức của Học viện.
                </p>
              </div>
            </div>

            {/* Tiêu đề form W1 trên web */}
            <div className="hidden flex-col gap-1.5 lg:flex">
              <h2 className="text-[22px] font-semibold leading-7 tracking-[-0.02em]">Đăng nhập</h2>
              <p className="text-[13px] leading-[19px] text-[var(--muted-foreground)]">
                Dùng mã sinh viên và mật khẩu tài khoản sinh viên.
              </p>
            </div>

            <motion.form {...presets.rise} onSubmit={submit} noValidate className="flex flex-col gap-4">
              <motion.div
                animate={invalidFields.code ? shakeAnimation : { x: 0 }}
                transition={{ duration: 0.35 }}
                className="flex flex-col gap-1.5"
              >
                <Label htmlFor="student-code" className="text-[13px] font-medium leading-[18px]">
                  Mã sinh viên
                </Label>
                <Input
                  id="student-code"
                  value={code}
                  onChange={(e) => {
                    setCode(e.target.value);
                    if (invalidFields.code) setInvalidFields((prev) => ({ ...prev, code: false }));
                  }}
                  placeholder="VD: B24DCCN001"
                  autoComplete="username"
                  autoCapitalize="characters"
                  aria-invalid={invalidFields.code ? "true" : undefined}
                  className={cn(
                    "h-11 rounded-[var(--v2-radius)] border-[var(--input)] bg-[var(--card)] px-3.5 text-[15px] placeholder:text-[var(--subtle-foreground)]",
                    invalidFields.code && "border-[var(--destructive)] focus-visible:ring-[var(--destructive)]/20"
                  )}
                />
              </motion.div>

              <motion.div
                animate={invalidFields.password ? shakeAnimation : { x: 0 }}
                transition={{ duration: 0.35 }}
                className="flex flex-col gap-1.5"
              >
                <Label htmlFor="student-password" className="text-[13px] font-medium leading-[18px]">
                  Mật khẩu
                </Label>
                <Input
                  id="student-password"
                  type="password"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (invalidFields.password) setInvalidFields((prev) => ({ ...prev, password: false }));
                  }}
                  placeholder="Mật khẩu tài khoản sinh viên"
                  autoComplete="current-password"
                  aria-invalid={invalidFields.password ? "true" : undefined}
                  className={cn(
                    "h-11 rounded-[var(--v2-radius)] border-[var(--input)] bg-[var(--card)] px-3.5 text-[15px] placeholder:text-[var(--subtle-foreground)]",
                    invalidFields.password && "border-[var(--destructive)] focus-visible:ring-[var(--destructive)]/20"
                  )}
                />
              </motion.div>

              {error ? (
                <motion.div {...presets.riseSm}>
                  <ErrorAlert message={error} guidance="Vui lòng kiểm tra lại thông tin đăng nhập." />
                </motion.div>
              ) : null}

              <motion.div whileTap={presets.reduced ? undefined : { scale: 0.98 }} className="mt-1">
                <Button
                  type="submit"
                  disabled={busy}
                  className="h-11 w-full rounded-[var(--v2-radius)] bg-[var(--primary)] text-sm font-medium text-[var(--primary-foreground)] hover:bg-[var(--primary-hover)]"
                >
                  {busy ? "Đang đăng nhập…" : "Đăng nhập"}
                </Button>
              </motion.div>
            </motion.form>

            {/* 2 giá trị nổi bật dưới form trên điện thoại */}
            <div className="flex flex-col gap-3 lg:hidden">
              {MOBILE_VALUES.map(({ icon: Icon, title, desc }, index) => (
                <motion.div
                  key={title}
                  {...presets.riseSm}
                  transition={
                    presets.reduced
                      ? presets.riseSm.transition
                      : { ...presets.riseSm.transition, delay: 0.16 + index * 0.08 }
                  }
                  className="flex items-start gap-3"
                >
                  <span className="grid size-8 shrink-0 place-items-center rounded-[var(--v2-radius)] bg-[var(--muted)] text-[var(--muted-foreground)]">
                    <Icon className="size-4" aria-hidden="true" />
                  </span>
                  <div>
                    <div className="text-[13px] font-medium leading-[18px]">{title}</div>
                    <div className="text-[13px] leading-[19px] text-[var(--muted-foreground)]">{desc}</div>
                  </div>
                </motion.div>
              ))}
            </div>
          </div>

          <div className="flex flex-col gap-4">
            <Separator className="hidden bg-[var(--ui-border)] lg:block" />
            <p className="text-center text-xs leading-[18px] text-[var(--subtle-foreground)] lg:text-left">
              Mở từ ứng dụng của trường thì được đăng nhập tự động.
              <span className="lg:hidden">
                <br />
                Không hỗ trợ tra cứu điểm, công nợ cá nhân.
              </span>
              <span className="hidden lg:inline">
                {" "}
                Trợ lý không tra cứu điểm, lịch thi cá nhân hay công nợ.
              </span>
            </p>
          </div>
        </div>
      </section>
    </main>
  );
}
