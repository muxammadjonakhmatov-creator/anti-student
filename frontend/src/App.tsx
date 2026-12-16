import { ChangeEvent, FormEvent, useEffect, useRef, useState } from "react";
import type {
  AnalysisOverview,
  Assignment,
  AssignmentCreatePayload,
  AuthResponse,
  BillingStatus,
  PaymentRequestInfo,
  User,
  AssignmentDraft,
  AssignmentFileText,
  ExtractStatus,
  GeneratedDocument,
  HealthResponse,
  HemisConnection,
  HemisSyncResponse,
  Reminder,
  ReminderList,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

function readCookie(name: string): string | null {
  const prefix = `${name}=`;
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

const STATUS_LABELS: Record<Assignment["status"], string> = {
  new: "Yangi",
  analyzing: "Tahlil qilinmoqda",
  needs_info: "Ma’lumot yetishmaydi",
  ready_for_review: "Ko‘rib chiqishga tayyor",
  ready: "Tayyor",
  draft_ready: "Qoralama tayyor",
  approved: "Tasdiqlangan",
  file_ready: "Fayl tayyor",
  submitted: "Bajarildi / Topshirildi",
};

const EXTRACT_LABELS: Record<ExtractStatus, string> = {
  pending: "Kutilmoqda",
  ready: "Matn ajratildi",
  text_not_found: "Matn topilmadi",
  limit_exceeded: "Limit oshdi",
  password_required: "Parol kerak",
  failed: "Xato",
};

function formatDeadline(isoUtc: string, timeZone = "Asia/Tashkent"): string {
  const tz = timeZone || "Asia/Tashkent";
  try {
    return new Intl.DateTimeFormat("uz-UZ", {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: tz,
    }).format(new Date(isoUtc));
  } catch {
    try {
      return new Intl.DateTimeFormat("uz-UZ", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "Asia/Tashkent",
      }).format(new Date(isoUtc));
    } catch {
      return isoUtc;
    }
  }
}

function formatRemainingTime(isoUtc: string, nowMs: number): string {
  const targetMs = new Date(isoUtc).getTime();
  if (Number.isNaN(targetMs)) {
    return "Muddat noma’lum";
  }
  const diffMs = targetMs - nowMs;
  if (diffMs <= 0) {
    return "Muddat o‘tgan";
  }
  const totalMinutes = Math.floor(diffMs / 60000);
  if (totalMinutes === 0) {
    return "Muddatga 1 daqiqadan kam qoldi";
  }
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  if (hours > 0 && minutes > 0) {
    return `Muddatga ${hours} soat ${minutes} daqiqa qoldi`;
  }
  if (hours > 0) {
    return `Muddatga ${hours} soat qoldi`;
  }
  return `Muddatga ${minutes} daqiqa qoldi`;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function App() {
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [authChecked, setAuthChecked] = useState<boolean>(false);
  const [authMode, setAuthMode] = useState<
    "login" | "register" | "verify" | "forgot" | "reset"
  >("login");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authFullName, setAuthFullName] = useState("");
  const [actionToken, setActionToken] = useState("");
  const [authMessage, setAuthMessage] = useState<string | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [authSubmitting, setAuthSubmitting] = useState<boolean>(false);
  const [csrfToken, setCsrfToken] = useState<string>("");
  const [showDeleteAccount, setShowDeleteAccount] = useState<boolean>(false);
  const [deletePassword, setDeletePassword] = useState("");
  const [deletingAccount, setDeletingAccount] = useState<boolean>(false);
  const [deleteAccountError, setDeleteAccountError] = useState<string | null>(null);

  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [unreadRemindersCount, setUnreadRemindersCount] = useState<number>(0);
  const [markingReminderId, setMarkingReminderId] = useState<string | null>(null);
  const [submittingAssignmentId, setSubmittingAssignmentId] = useState<string | null>(null);
  const [uploadingHemisDocId, setUploadingHemisDocId] = useState<string | null>(null);
  const [hemisUrl, setHemisUrl] = useState("https://student.adu.uz");
  const [hemisLogin, setHemisLogin] = useState("");
  const [hemisPassword, setHemisPassword] = useState("");
  const [hemisSkipSubmitted, setHemisSkipSubmitted] = useState(true);
  const [hemisSyncing, setHemisSyncing] = useState(false);
  const [hemisError, setHemisError] = useState<string | null>(null);
  const [hemisSuccess, setHemisSuccess] = useState<string | null>(null);
  const [hemisEnableAuto, setHemisEnableAuto] = useState(true);
  const [hemisIntervalMinutes, setHemisIntervalMinutes] = useState(60);
  const [hemisConn, setHemisConn] = useState<HemisConnection | null>(null);
  const [activeTab, setActiveTab] = useState<"tasks" | "hemis" | "create" | "reminders" | "billing" | "admin">("tasks");
  const [billingStatus, setBillingStatus] = useState<BillingStatus | null>(null);
  const [selectedPlanCode, setSelectedPlanCode] = useState<string>("monthly_pro");
  const [cardLast4, setCardLast4] = useState<string>("");
  const [billingSubmitting, setBillingSubmitting] = useState<boolean>(false);
  const [billingError, setBillingError] = useState<string | null>(null);
  const [paymentWaiting, setPaymentWaiting] = useState<PaymentRequestInfo | null>(null);
  const [copiedCard, setCopiedCard] = useState<boolean>(false);
  const [subscriptionBanner, setSubscriptionBanner] = useState<string | null>(null);
  const [adminPayments, setAdminPayments] = useState<PaymentRequestInfo[]>([]);
  const [adminLoading, setAdminLoading] = useState<boolean>(false);
  const [adminFilter, setAdminFilter] = useState<"pending" | "all">("pending");
  const [adminActionId, setAdminActionId] = useState<string | null>(null);
  const [adminError, setAdminError] = useState<string | null>(null);
  const [taskFilter, setTaskFilter] = useState<"all" | "active" | "submitted">("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [timezoneInput, setTimezoneInput] = useState<string>("Asia/Tashkent");
  const [savingTimezone, setSavingTimezone] = useState<boolean>(false);
  const [timezoneMessage, setTimezoneMessage] = useState<string | null>(null);

  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [courseName, setCourseName] = useState("");
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  const [deadlineLocal, setDeadlineLocal] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [uploadingId, setUploadingId] = useState<string | null>(null);
  const [uploadErrors, setUploadErrors] = useState<Record<string, string>>({});
  const [fullTexts, setFullTexts] = useState<Record<string, string>>({});
  const [loadingTextId, setLoadingTextId] = useState<string | null>(null);

  const [analyses, setAnalyses] = useState<Record<string, AnalysisOverview>>({});
  const [consentPromptId, setConsentPromptId] = useState<string | null>(null);
  const [analyzingId, setAnalyzingId] = useState<string | null>(null);
  const [analysisErrors, setAnalysisErrors] = useState<Record<string, string>>({});
  const [answerInputs, setAnswerInputs] = useState<Record<string, string>>({});
  const [answeringId, setAnsweringId] = useState<string | null>(null);

  const [draftsByAssignment, setDraftsByAssignment] = useState<
    Record<string, AssignmentDraft[]>
  >({});
  const [draftConsentId, setDraftConsentId] = useState<string | null>(null);
  const [generatingDraftId, setGeneratingDraftId] = useState<string | null>(null);
  const [draftErrors, setDraftErrors] = useState<Record<string, string>>({});

  const [documentsByAssignment, setDocumentsByAssignment] = useState<
    Record<string, GeneratedDocument[]>
  >({});
  const [exportingDocId, setExportingDocId] = useState<string | null>(null);
  const [docErrors, setDocErrors] = useState<Record<string, string>>({});
  const aiActionKeysRef = useRef<Record<string, string>>({});

  function getOrCreateAiActionKey(actionKey: string): string {
    if (!aiActionKeysRef.current[actionKey]) {
      const generated =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
      aiActionKeysRef.current[actionKey] = generated;
    }
    return aiActionKeysRef.current[actionKey];
  }

  function clearAiActionKey(actionKey: string): void {
    delete aiActionKeysRef.current[actionKey];
  }

  function handlePossiblePaymentRequired(res: Response, bodyDetail?: string): boolean {
    if (res.status === 402) {
      setSubscriptionBanner(
        bodyDetail || "Bu funksiyadan foydalanish uchun faol obuna talab qilinadi."
      );
      return true;
    }
    return false;
  }

  async function refreshBillingAndAdmin() {
    const bRes = await apiFetch("/api/v1/billing/status");
    if (bRes.ok) {
      const bData: BillingStatus = await bRes.json();
      setBillingStatus(bData);
      setPaymentWaiting(bData.pending_payment);
      if (bData.has_active_subscription) {
        setSubscriptionBanner(null);
      }
      if (bData.is_admin) {
        const admRes = await apiFetch("/api/v1/billing/admin/payments");
        if (admRes.ok) {
          setAdminPayments(await admRes.json());
        }
      }
    }
  }

  async function handleSubmitPayment(e: FormEvent) {
    e.preventDefault();
    setBillingError(null);
    setBillingSubmitting(true);
    try {
      const res = await apiFetch("/api/v1/billing/payment-requests", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          plan_code: selectedPlanCode,
          card_last4: cardLast4.trim(),
        }),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(body?.detail || "To‘lov so‘rovini yuborishda xatolik");
      }
      setPaymentWaiting(body as PaymentRequestInfo);
      setCardLast4("");
      await refreshBillingAndAdmin();
    } catch (err) {
      setBillingError(
        err instanceof Error ? err.message : "To‘lov so‘rovini yuborishda xatolik"
      );
    } finally {
      setBillingSubmitting(false);
    }
  }

  async function handleAdminLoadPayments() {
    setAdminLoading(true);
    setAdminError(null);
    try {
      const res = await apiFetch("/api/v1/billing/admin/payments");
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(body?.detail || "To‘lovlarni yuklab bo‘lmadi");
      }
      setAdminPayments(body as PaymentRequestInfo[]);
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Xatolik");
    } finally {
      setAdminLoading(false);
    }
  }

  async function handleAdminApprove(paymentId: string) {
    setAdminActionId(paymentId);
    setAdminError(null);
    try {
      const res = await apiFetch(`/api/v1/billing/admin/payments/${paymentId}/approve`, {
        method: "POST",
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(body?.detail || "Tasdiqlashda xatolik");
      }
      await refreshBillingAndAdmin();
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Tasdiqlashda xatolik");
    } finally {
      setAdminActionId(null);
    }
  }

  async function handleAdminReject(paymentId: string) {
    setAdminActionId(paymentId);
    setAdminError(null);
    try {
      const res = await apiFetch(`/api/v1/billing/admin/payments/${paymentId}/reject`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ admin_note: "To‘lov topilmadi" }),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(body?.detail || "Rad etishda xatolik");
      }
      await refreshBillingAndAdmin();
    } catch (err) {
      setAdminError(err instanceof Error ? err.message : "Rad etishda xatolik");
    } finally {
      setAdminActionId(null);
    }
  }

  async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
    const method = (init.method || "GET").toUpperCase();
    const headers = new Headers(init.headers || undefined);
    if (method !== "GET" && method !== "HEAD" && method !== "OPTIONS") {
      const token = readCookie("hemis_csrf") || csrfToken;
      if (token) {
        headers.set("X-CSRF-Token", token);
      }
    }
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      credentials: "include",
    });
    if (response.status === 402) {
      setSubscriptionBanner(
        "Bu funksiyadan foydalanish uchun faol obuna talab qilinadi. «Tariflar» bo‘limidan obunani faollashtiring."
      );
    }
    return response;
  }

  async function ensureCsrfToken(forceRefresh = false): Promise<string> {
    if (!forceRefresh) {
      const existing = readCookie("hemis_csrf") || csrfToken;
      if (existing) return existing;
    }
    const res = await apiFetch("/api/v1/auth/csrf");
    if (res.ok) {
      const data: { csrf_token: string } = await res.json();
      setCsrfToken(data.csrf_token);
      return data.csrf_token;
    }
    return "";
  }

  async function loadData() {
    setLoading(true);
    setError(null);
    try {
      const [healthRes, listRes, remRes, hemisRes, billingRes] = await Promise.all([
        apiFetch("/health"),
        apiFetch("/api/v1/assignments"),
        apiFetch("/api/v1/reminders"),
        apiFetch("/api/v1/hemis/connection"),
        apiFetch("/api/v1/billing/status"),
      ]);
      if (listRes.status === 401) {
        setCurrentUser(null);
        setAssignments([]);
        setReminders([]);
        setUnreadRemindersCount(0);
        return;
      }
      if (!healthRes.ok || !listRes.ok) {
        const body = await listRes.json().catch(() => null);
        throw new Error(body?.detail || `Server xatosi (${listRes.status})`);
      }
      const healthData: HealthResponse = await healthRes.json();
      const listData: Assignment[] = await listRes.json();
      setHealth(healthData);
      setAssignments(listData);

      if (remRes.ok) {
        const remData: ReminderList = await remRes.json();
        setReminders(remData.items);
        setUnreadRemindersCount(remData.unread_count);
        setNowMs(Date.now());
      }
      if (billingRes.ok) {
        const bData: BillingStatus = await billingRes.json();
        setBillingStatus(bData);
        setPaymentWaiting(bData.pending_payment);
        if (bData.has_active_subscription) {
          setSubscriptionBanner(null);
        }
        if (bData.is_admin) {
          const admRes = await apiFetch("/api/v1/billing/admin/payments");
          if (admRes.ok) {
            setAdminPayments(await admRes.json());
          }
        }
      }

      const extraPairs = await Promise.all(
        listData.map(async (item) => {
          const [aRes, dRes, docRes] = await Promise.all([
            apiFetch(`/api/v1/assignments/${item.id}/analysis`),
            apiFetch(`/api/v1/assignments/${item.id}/drafts`),
            apiFetch(`/api/v1/assignments/${item.id}/documents`),
          ]);
          const analysisData: AnalysisOverview | null = aRes.ok
            ? await aRes.json()
            : null;
          const draftsData: AssignmentDraft[] = dRes.ok ? await dRes.json() : [];
          const docsData: GeneratedDocument[] = docRes.ok ? await docRes.json() : [];
          return [item.id, analysisData, draftsData, docsData] as const;
        })
      );

      const nextAnalyses: Record<string, AnalysisOverview> = {};
      const nextDrafts: Record<string, AssignmentDraft[]> = {};
      const nextDocuments: Record<string, GeneratedDocument[]> = {};
      extraPairs.forEach(([id, aData, dData, docData]) => {
        if (aData) nextAnalyses[id] = aData;
        nextDrafts[id] = dData;
        nextDocuments[id] = docData;
      });
      setAnalyses(nextAnalyses);
      setDraftsByAssignment(nextDrafts);
      setDocumentsByAssignment(nextDocuments);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Backend bilan bog‘lanib bo‘lmadi"
      );
    } finally {
      setLoading(false);
    }
  }

  async function bootstrapAuth() {
    setLoading(true);
    try {
      const hashRaw = window.location.hash.replace(/^#/, "");
      if (hashRaw) {
        const params = new URLSearchParams(hashRaw);
        const vTok = params.get("verify_token");
        const rTok = params.get("reset_token");
        if (vTok) {
          setActionToken(vTok);
          setAuthMode("verify");
        } else if (rTok) {
          setActionToken(rTok);
          setAuthMode("reset");
        }
        if (vTok || rTok) {
          window.history.replaceState(
            null,
            "",
            window.location.pathname + window.location.search
          );
        }
      }
      await ensureCsrfToken();
      const [healthRes, meRes] = await Promise.all([
        apiFetch("/health"),
        apiFetch("/api/v1/auth/me"),
      ]);
      if (healthRes.ok) {
        const healthData: HealthResponse = await healthRes.json();
        setHealth(healthData);
      }
      if (meRes.ok) {
        const user: User = await meRes.json();
        setCurrentUser(user);
        setTimezoneInput(user.timezone || "Asia/Tashkent");
        await loadData();
      } else {
        setCurrentUser(null);
      }
    } catch {
      setCurrentUser(null);
    } finally {
      setAuthChecked(true);
      setLoading(false);
    }
  }

  useEffect(() => {
    void bootstrapAuth();
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setNowMs(Date.now());
    }, 60_000);
    return () => window.clearInterval(timer);
  }, []);

  async function handleAuthSubmit(e: FormEvent) {
    e.preventDefault();
    setAuthError(null);
    setAuthMessage(null);
    setAuthSubmitting(true);
    try {
      const csrf = await ensureCsrfToken();
      if (authMode === "login") {
        const res = await fetch(`${API_BASE}/api/v1/auth/login`, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
          credentials: "include",
          body: JSON.stringify({ email: authEmail.trim(), password: authPassword }),
        });
        if (!res.ok) {
          const errBody = await res.json().catch(() => null);
          throw new Error(errBody?.detail || "Kirishda xatolik");
        }
        const data: AuthResponse = await res.json();
        setCsrfToken(data.csrf_token);
        setCurrentUser(data.user);
        setTimezoneInput(data.user.timezone || "Asia/Tashkent");
        setAuthPassword("");
        await loadData();
      } else if (authMode === "register") {
        const res = await fetch(`${API_BASE}/api/v1/auth/register`, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
          credentials: "include",
          body: JSON.stringify({
            email: authEmail.trim(),
            password: authPassword,
            full_name: authFullName.trim() || null,
          }),
        });
        const body = await res.json().catch(() => null);
        if (!res.ok) throw new Error(body?.detail || "Ro‘yxatdan o‘tishda xatolik");
        setAuthMessage(body?.detail || "Tasdiqlash havolasi yuborildi.");
        setAuthPassword("");
        setAuthMode("verify");
      } else if (authMode === "verify") {
        const res = await fetch(`${API_BASE}/api/v1/auth/verify-email`, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
          credentials: "include",
          body: JSON.stringify({ token: actionToken.trim() }),
        });
        const body = await res.json().catch(() => null);
        if (!res.ok) throw new Error(body?.detail || "Tasdiqlashda xatolik");
        setAuthMessage(body?.detail || "E-mail tasdiqlandi.");
        setActionToken("");
        setAuthMode("login");
      } else if (authMode === "forgot") {
        const res = await fetch(`${API_BASE}/api/v1/auth/forgot-password`, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
          credentials: "include",
          body: JSON.stringify({ email: authEmail.trim() }),
        });
        const body = await res.json().catch(() => null);
        if (!res.ok) throw new Error(body?.detail || "So‘rovda xatolik");
        setAuthMessage(body?.detail || "Parolni tiklash havolasi yuborildi.");
      } else if (authMode === "reset") {
        const res = await fetch(`${API_BASE}/api/v1/auth/reset-password`, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
          credentials: "include",
          body: JSON.stringify({
            token: actionToken.trim(),
            new_password: authPassword,
          }),
        });
        const body = await res.json().catch(() => null);
        if (!res.ok) throw new Error(body?.detail || "Parolni tiklashda xatolik");
        setAuthMessage(body?.detail || "Parol yangilandi.");
        setActionToken("");
        setAuthPassword("");
        setAuthMode("login");
      }
    } catch (err) {
      setAuthError(
        err instanceof Error ? err.message : "Amalni bajarishda xatolik"
      );
    } finally {
      setAuthSubmitting(false);
    }
  }

  async function handleResendVerification() {
    setAuthError(null);
    setAuthMessage(null);
    if (!authEmail.trim()) {
      setAuthError("Qayta yuborish uchun email kiriting.");
      return;
    }
    setAuthSubmitting(true);
    try {
      const res = await apiFetch("/api/v1/auth/resend-verification", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: authEmail.trim() }),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) throw new Error(body?.detail || "Xat yuborib bo‘lmadi");
      setAuthMessage(body?.detail || "Tasdiqlash havolasi yuborildi.");
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Xatolik");
    } finally {
      setAuthSubmitting(false);
    }
  }

  async function handleMarkReminderRead(reminderId: string) {
    setMarkingReminderId(reminderId);
    try {
      const res = await apiFetch(`/api/v1/reminders/${reminderId}/read`, {
        method: "POST",
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "Eslatmani yangilab bo‘lmadi");
      }
      const updated: Reminder = await res.json();
      setReminders((prev) =>
        prev.map((r) => (r.id === updated.id ? updated : r))
      );
      setUnreadRemindersCount((prev) => Math.max(0, prev - 1));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Xatolik");
    } finally {
      setMarkingReminderId(null);
    }
  }

  async function handleMarkSubmitted(assignmentId: string) {
    setSubmittingAssignmentId(assignmentId);
    setError(null);
    try {
      const res = await apiFetch(`/api/v1/assignments/${assignmentId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: "submitted" }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "Topshiriq holatini yangilab bo‘lmadi");
      }
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Xatolik");
    } finally {
      setSubmittingAssignmentId(null);
    }
  }

  async function handleUpdateTimezone(e: FormEvent) {
    e.preventDefault();
    setSavingTimezone(true);
    setTimezoneMessage(null);
    try {
      const res = await apiFetch("/api/v1/auth/me", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ timezone: timezoneInput.trim() || "Asia/Tashkent" }),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(body?.detail || "Vaqt zonasini saqlab bo‘lmadi");
      }
      const updatedUser: User = body;
      setCurrentUser(updatedUser);
      setTimezoneInput(updatedUser.timezone || "Asia/Tashkent");
      setTimezoneMessage("Vaqt zonasi yangilandi.");
    } catch (err) {
      setTimezoneMessage(
        err instanceof Error ? err.message : "Vaqt zonasini saqlashda xatolik"
      );
    } finally {
      setSavingTimezone(false);
    }
  }

  async function handleDeleteAccount(e: FormEvent) {
    e.preventDefault();
    setDeleteAccountError(null);
    setDeletingAccount(true);
    try {
      const res = await apiFetch("/api/v1/auth/me", {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: deletePassword }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "Akkauntni o‘chirib bo‘lmadi");
      }
      setCurrentUser(null);
      setAssignments([]);
      setReminders([]);
      setUnreadRemindersCount(0);
      setAnalyses({});
      setDraftsByAssignment({});
      setDocumentsByAssignment({});
      setDeletePassword("");
      setShowDeleteAccount(false);
      setCsrfToken("");
      await ensureCsrfToken(true);
    } catch (err) {
      setDeleteAccountError(
        err instanceof Error ? err.message : "Akkauntni o‘chirishda xatolik"
      );
    } finally {
      setDeletingAccount(false);
    }
  }

  async function handleLogout() {
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } finally {
      setCurrentUser(null);
      setAssignments([]);
      setReminders([]);
      setUnreadRemindersCount(0);
      setAnalyses({});
      setDraftsByAssignment({});
      setDocumentsByAssignment({});
      setCsrfToken("");
      await ensureCsrfToken(true);
    }
  }

  async function handleHemisSync(e?: FormEvent, useSaved = false) {
    if (e) e.preventDefault();
    setHemisError(null);
    setHemisSuccess(null);
    setHemisSyncing(true);
    try {
      const res = await apiFetch("/api/v1/hemis/sync", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(
          useSaved
            ? {
                skip_submitted: hemisConn?.skip_submitted ?? hemisSkipSubmitted,
              }
            : {
                base_url: hemisUrl,
                login: hemisLogin,
                password: hemisPassword,
                skip_submitted: hemisSkipSubmitted,
                enable_auto_sync: hemisEnableAuto,
                sync_interval_minutes: hemisIntervalMinutes,
              }
        ),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        await loadData();
        throw new Error(err.detail || "HEMIS bilan sinxronizatsiyada xato yuz berdi");
      }
      const data: HemisSyncResponse = await res.json();
      setHemisPassword("");
      await loadData();
      setHemisSuccess(
        `Yuklandi: ${data.created_count} ta yangi, ${data.updated_count} ta yangilandi, ${data.files_imported_count} ta fayl (semestr: ${data.semesters_checked.join(", ") || "-"}).`
      );
    } catch (err) {
      setHemisError(
        err instanceof Error ? err.message : "HEMIS bilan ulanishda xato yuz berdi"
      );
    } finally {
      setHemisSyncing(false);
    }
  }

  async function handleToggleHemisAuto(enabled: boolean, intervalMinutes?: number) {
    setHemisError(null);
    try {
      const res = await apiFetch("/api/v1/hemis/connection", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          auto_sync_enabled: enabled,
          sync_interval_minutes: intervalMinutes ?? hemisConn?.sync_interval_minutes ?? 60,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Sozlamani saqlashda xato");
      }
      const updated: HemisConnection = await res.json();
      setHemisConn(updated);
    } catch (err) {
      setHemisError(err instanceof Error ? err.message : "Xato yuz berdi");
    }
  }

  async function handleUploadDocToHemis(assignmentId: string, docId: string) {
    setHemisError(null);
    setHemisSuccess(null);
    setUploadingHemisDocId(docId);
    try {
      const res = await apiFetch(`/api/v1/hemis/assignments/${assignmentId}/upload`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ document_id: docId }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "HEMIS’ga yuklashda xato yuz berdi");
      }
      const data = await res.json();
      await loadData();
      setHemisSuccess(data.detail || "Hujjat HEMIS’ga muvaffaqiyatli yuklandi.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "HEMIS’ga yuklashda xato yuz berdi");
    } finally {
      setUploadingHemisDocId(null);
    }
  }

  async function handleDisconnectHemis() {
    setHemisError(null);
    setHemisSuccess(null);
    const res = await apiFetch("/api/v1/hemis/connection", { method: "DELETE" });
    if (res.ok) {
      setHemisConn({ connected: false, base_url: null, hemis_login: null, auto_sync_enabled: false, sync_interval_minutes: 60, skip_submitted: true, sync_status: null, last_error: null, last_synced_at: null, next_sync_at: null });
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);

    if (!courseName.trim() || !title.trim() || !deadlineLocal) {
      setFormError("Fan, topshiriq nomi va muddatni to‘ldiring.");
      return;
    }

    const parsedDate = new Date(deadlineLocal);
    if (Number.isNaN(parsedDate.getTime())) {
      setFormError("Muddat sanasi noto‘g‘ri.");
      return;
    }

    const payload: AssignmentCreatePayload = {
      course_name: courseName.trim(),
      title: title.trim(),
      instructions: instructions.trim() ? instructions.trim() : null,
      deadline_at: parsedDate.toISOString(),
    };

    setSubmitting(true);
    try {
      const res = await apiFetch(`/api/v1/assignments`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "Topshiriqni saqlab bo‘lmadi");
      }
      setCourseName("");
      setTitle("");
      setInstructions("");
      setDeadlineLocal("");
      await loadData();
      setActiveTab("tasks");
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : "Saqlashda xatolik yuz berdi"
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete(id: string) {
    setError(null);
    try {
      const res = await apiFetch(`/api/v1/assignments/${id}`, {
        method: "DELETE",
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "O‘chirib bo‘lmadi");
      }
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "O‘chirishda xatolik");
    }
  }

  async function handleFileUpload(
    assignmentId: string,
    event: ChangeEvent<HTMLInputElement>
  ) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setUploadErrors((prev) => {
      const next = { ...prev };
      delete next[assignmentId];
      return next;
    });
    setUploadingId(assignmentId);

    try {
      const formData = new FormData();
      formData.append("file", file);

      const res = await apiFetch(`/api/v1/assignments/${assignmentId}/files`, {
        method: "POST",
        body: formData,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "Faylni yuklab bo‘lmadi");
      }
      await loadData();
    } catch (err) {
      setUploadErrors((prev) => ({
        ...prev,
        [assignmentId]:
          err instanceof Error ? err.message : "Fayl yuklashda xatolik",
      }));
    } finally {
      setUploadingId(null);
    }
  }

  async function handleDeleteFile(assignmentId: string, fileId: string) {
    setUploadErrors((prev) => {
      const next = { ...prev };
      delete next[assignmentId];
      return next;
    });
    try {
      const res = await apiFetch(
        `/api/v1/assignments/${assignmentId}/files/${fileId}`,
        { method: "DELETE" }
      );
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "Faylni o‘chirib bo‘lmadi");
      }
      setFullTexts((prev) => {
        const next = { ...prev };
        delete next[fileId];
        return next;
      });
      await loadData();
    } catch (err) {
      setUploadErrors((prev) => ({
        ...prev,
        [assignmentId]:
          err instanceof Error ? err.message : "Faylni o‘chirishda xatolik",
      }));
    }
  }

  async function handleLoadFullText(assignmentId: string, fileId: string) {
    if (fullTexts[fileId]) {
      setFullTexts((prev) => {
        const next = { ...prev };
        delete next[fileId];
        return next;
      });
      return;
    }

    setLoadingTextId(fileId);
    try {
      const res = await apiFetch(
        `/api/v1/assignments/${assignmentId}/files/${fileId}/text`
      );
      if (!res.ok) {
        throw new Error("To‘liq matnni yuklab bo‘lmadi");
      }
      const data: AssignmentFileText = await res.json();
      setFullTexts((prev) => ({
        ...prev,
        [fileId]: data.extracted_text || "",
      }));
    } catch (err) {
      setUploadErrors((prev) => ({
        ...prev,
        [assignmentId]:
          err instanceof Error ? err.message : "Matnni o‘qishda xatolik",
      }));
    } finally {
      setLoadingTextId(null);
    }
  }

  async function handleRunAnalysis(assignmentId: string) {
    setAnalysisErrors((prev) => {
      const next = { ...prev };
      delete next[assignmentId];
      return next;
    });
    setAnalyzingId(assignmentId);
    const actionKey = `analyze:${assignmentId}`;
    const idempotencyKey = getOrCreateAiActionKey(actionKey);
    try {
      const res = await apiFetch(`/api/v1/assignments/${assignmentId}/analyze`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": idempotencyKey,
        },
        body: JSON.stringify({ ai_consent_accepted: true }),
      });
      if (!res.ok) {
        if (res.status === 400 || res.status === 409 || res.status === 429) {
          clearAiActionKey(actionKey);
        }
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "AI tahlilida xatolik yuz berdi");
      }
      clearAiActionKey(actionKey);
      const data: AnalysisOverview = await res.json();
      setAnalyses((prev) => ({ ...prev, [assignmentId]: data }));
      setConsentPromptId(null);
      await loadData();
    } catch (err) {
      setAnalysisErrors((prev) => ({
        ...prev,
        [assignmentId]:
          err instanceof Error ? err.message : "Tahlil bajarilmadi",
      }));
    } finally {
      setAnalyzingId(null);
    }
  }

  async function handleAnswerClarification(assignmentId: string, questionId: string) {
    const answerText = (answerInputs[questionId] || "").trim();
    if (!answerText) {
      setAnalysisErrors((prev) => ({
        ...prev,
        [assignmentId]: "Javob matnini kiriting.",
      }));
      return;
    }

    setAnalysisErrors((prev) => {
      const next = { ...prev };
      delete next[assignmentId];
      return next;
    });
    setAnsweringId(questionId);
    const actionKey = `reanalyze:${assignmentId}:${questionId}`;
    const idempotencyKey = getOrCreateAiActionKey(actionKey);
    try {
      const res = await apiFetch(
        `/api/v1/assignments/${assignmentId}/clarifications/${questionId}/answer`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "Idempotency-Key": idempotencyKey,
          },
          body: JSON.stringify({ answer_text: answerText }),
        }
      );
      if (!res.ok) {
        if (res.status === 400 || res.status === 409 || res.status === 429) {
          clearAiActionKey(actionKey);
        }
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "Javobni yuborib bo‘lmadi");
      }
      clearAiActionKey(actionKey);
      const data: AnalysisOverview = await res.json();
      setAnalyses((prev) => ({ ...prev, [assignmentId]: data }));
      setAnswerInputs((prev) => {
        const next = { ...prev };
        delete next[questionId];
        return next;
      });
      await loadData();
    } catch (err) {
      setAnalysisErrors((prev) => ({
        ...prev,
        [assignmentId]:
          err instanceof Error ? err.message : "Javob yuborishda xatolik",
      }));
    } finally {
      setAnsweringId(null);
    }
  }

  async function handleGenerateDraft(assignmentId: string) {
    setDraftErrors((prev) => {
      const next = { ...prev };
      delete next[assignmentId];
      return next;
    });
    setGeneratingDraftId(assignmentId);
    const actionKey = `draft:${assignmentId}`;
    const idempotencyKey = getOrCreateAiActionKey(actionKey);
    try {
      const res = await apiFetch(`/api/v1/assignments/${assignmentId}/drafts`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": idempotencyKey,
        },
        body: JSON.stringify({ ai_consent_accepted: true }),
      });
      if (!res.ok) {
        if (res.status === 400 || res.status === 409 || res.status === 429) {
          clearAiActionKey(actionKey);
        }
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "Qoralama yaratishda xatolik yuz berdi");
      }
      clearAiActionKey(actionKey);
      setDraftConsentId(null);
      await loadData();
    } catch (err) {
      setDraftErrors((prev) => ({
        ...prev,
        [assignmentId]:
          err instanceof Error ? err.message : "Qoralama yaratilmadi",
      }));
    } finally {
      setGeneratingDraftId(null);
    }
  }

  async function handleDownloadDocx(assignmentId: string, doc: GeneratedDocument) {
    setDocErrors((prev) => {
      const next = { ...prev };
      delete next[assignmentId];
      return next;
    });
    try {
      const res = await apiFetch(
        `/api/v1/assignments/${assignmentId}/documents/${doc.id}/download`
      );
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "DOCX faylni yuklab olib bo‘lmadi");
      }
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = doc.file_name;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setDocErrors((prev) => ({
        ...prev,
        [assignmentId]:
          err instanceof Error ? err.message : "DOCX yuklab olishda xatolik",
      }));
    }
  }

  async function handleExportDocx(assignmentId: string, draftId: string) {
    setDocErrors((prev) => {
      const next = { ...prev };
      delete next[assignmentId];
      return next;
    });
    setExportingDocId(assignmentId);
    try {
      const res = await apiFetch(
        `/api/v1/assignments/${assignmentId}/drafts/${draftId}/export`,
        { method: "POST" }
      );
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || "DOCX eksport qilishda xatolik yuz berdi");
      }
      const createdDoc: GeneratedDocument = await res.json();
      await loadData();
      await handleDownloadDocx(assignmentId, createdDoc);
    } catch (err) {
      setDocErrors((prev) => ({
        ...prev,
        [assignmentId]:
          err instanceof Error ? err.message : "DOCX eksport qilinmadi",
      }));
    } finally {
      setExportingDocId(null);
    }
  }

  const userTimezone = currentUser?.timezone || "Asia/Tashkent";
  const dbConnected = health?.database.connected === true;
  const badgeText =
    health === null
      ? "Backend tekshirilmoqda..."
      : `Backend faol • DB: ${dbConnected ? health.database.engine + " ✓" : "ulanmagan"}`;

  const badgeClass = dbConnected
    ? "health-badge health-badge--ok"
    : "health-badge health-badge--offline";

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar__inner">
          <div>
            <h1 className="brand">HEMIS Yordamchi</h1>
            <p className="subtitle">Topshiriqlar, tahlil va AI qoralama</p>
          </div>
          <div className="consent-actions">
            <span className={badgeClass}>{badgeText}</span>
            {currentUser && (
              <button
                type="button"
                className="btn-secondary btn-sm"
                onClick={() => void handleLogout()}
              >
                Chiqish ({currentUser.full_name || currentUser.email})
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="container">
        {!authChecked ? (
          <div className="empty-box">Sessiya tekshirilmoqda...</div>
        ) : !currentUser ? (
          <section className="form-card">
            <h2>
              {authMode === "login"
                ? "Tizimga kirish"
                : authMode === "register"
                  ? "Ro‘yxatdan o‘tish"
                  : authMode === "verify"
                    ? "E-mailni tasdiqlash"
                    : authMode === "forgot"
                      ? "Parolni tiklash so‘rovi"
                      : "Yangi parol o‘rnatish"}
            </h2>
            <form className="assignment-form" onSubmit={(e) => void handleAuthSubmit(e)}>
              {authMode === "register" && (
                <label>
                  Ism-familiya (ixtiyoriy)
                  <input
                    type="text"
                    placeholder="Masalan: Alisher Valiyev"
                    value={authFullName}
                    onChange={(e) => setAuthFullName(e.target.value)}
                  />
                </label>
              )}
              {(authMode === "login" ||
                authMode === "register" ||
                authMode === "forgot") && (
                <label>
                  Email *
                  <input
                    type="email"
                    placeholder="talaba@example.uz"
                    value={authEmail}
                    onChange={(e) => setAuthEmail(e.target.value)}
                    required
                  />
                </label>
              )}
              {(authMode === "verify" || authMode === "reset") && (
                <label>
                  Tasdiqlash / Tiklash kodi (token) *
                  <input
                    type="text"
                    placeholder="Havoladagi token"
                    value={actionToken}
                    onChange={(e) => setActionToken(e.target.value)}
                    required
                  />
                </label>
              )}
              {(authMode === "login" ||
                authMode === "register" ||
                authMode === "reset") && (
                <label>
                  {authMode === "reset" ? "Yangi parol *" : "Parol *"}
                  <input
                    type="password"
                    placeholder="Kamida 8 ta belgi (harf va raqam)"
                    value={authPassword}
                    onChange={(e) => setAuthPassword(e.target.value)}
                    required
                  />
                </label>
              )}
              {authMessage && <p className="muted">{authMessage}</p>}
              {authError && <p className="error-box">{authError}</p>}
              <div className="consent-actions">
                <button className="btn-primary" type="submit" disabled={authSubmitting}>
                  {authSubmitting
                    ? "Kutilmoqda..."
                    : authMode === "login"
                      ? "Kirish"
                      : authMode === "register"
                        ? "Ro‘yxatdan o‘tish"
                        : authMode === "verify"
                          ? "Tasdiqlash"
                          : authMode === "forgot"
                            ? "Havola yuborish"
                            : "Parolni yangilash"}
                </button>
                {authMode === "verify" && (
                  <button
                    type="button"
                    className="btn-secondary"
                    disabled={authSubmitting}
                    onClick={() => void handleResendVerification()}
                  >
                    Xatni qayta yuborish
                  </button>
                )}
                {authMode !== "login" && (
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={() => {
                      setAuthError(null);
                      setAuthMessage(null);
                      setAuthMode("login");
                    }}
                  >
                    Kirishga qaytish
                  </button>
                )}
                {authMode === "login" && (
                  <>
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={() => {
                        setAuthError(null);
                        setAuthMessage(null);
                        setAuthMode("register");
                      }}
                    >
                      Ro‘yxatdan o‘tish
                    </button>
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={() => {
                        setAuthError(null);
                        setAuthMessage(null);
                        setAuthMode("forgot");
                      }}
                    >
                      Parolni unutdingizmi?
                    </button>
                  </>
                )}
              </div>
            </form>
          </section>
        ) : (
          <>
        <nav className="nav-tabs" aria-label="Asosiy bo‘limlar">
          <button
            type="button"
            className={`nav-tab ${activeTab === "tasks" ? "nav-tab--active" : ""}`}
            onClick={() => setActiveTab("tasks")}
          >
            Topshiriqlar <span className="nav-pill-count">{assignments.length}</span>
          </button>
          <button
            type="button"
            className={`nav-tab ${activeTab === "hemis" ? "nav-tab--active" : ""}`}
            onClick={() => setActiveTab("hemis")}
          >
            HEMIS ulash
            {hemisConn?.connected && hemisConn.sync_status === "active" && hemisConn.auto_sync_enabled && (
              <span className="status-dot status-dot--ok" title="Avto-yangilash faol" />
            )}
            {hemisConn?.sync_status === "token_expired" && (
              <span className="status-dot status-dot--warn" title="Qayta ulanish kerak" />
            )}
          </button>
          <button
            type="button"
            className={`nav-tab ${activeTab === "create" ? "nav-tab--active" : ""}`}
            onClick={() => setActiveTab("create")}
          >
            + Yangi topshiriq
          </button>
          <button
            type="button"
            className={`nav-tab ${activeTab === "reminders" ? "nav-tab--active" : ""}`}
            onClick={() => setActiveTab("reminders")}
          >
            Eslatmalar
            {unreadRemindersCount > 0 && (
              <span className="nav-pill-count">{unreadRemindersCount}</span>
            )}
          </button>
          <button
            type="button"
            className={`nav-tab ${activeTab === "billing" ? "nav-tab--active" : ""}`}
            onClick={() => setActiveTab("billing")}
          >
            Tariflar
            {billingStatus?.has_active_subscription ? (
              <span className="status-dot status-dot--ok" title="Obuna faol" />
            ) : (
              <span className="status-dot status-dot--warn" title="Obuna faol emas" />
            )}
          </button>
          {billingStatus?.is_admin && (
            <button
              type="button"
              className={`nav-tab ${activeTab === "admin" ? "nav-tab--active" : ""}`}
              onClick={() => {
                setActiveTab("admin");
                void handleAdminLoadPayments();
              }}
            >
              Admin
              {adminPayments.filter((p) => p.status === "pending").length > 0 && (
                <span className="nav-pill-count">
                  {adminPayments.filter((p) => p.status === "pending").length}
                </span>
              )}
            </button>
          )}
        </nav>

        {subscriptionBanner && activeTab !== "billing" && (
          <div className="error-box" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px", marginBottom: "16px", flexWrap: "wrap" }}>
            <span>{subscriptionBanner}</span>
            <button
              type="button"
              className="btn-primary btn-sm"
              onClick={() => setActiveTab("billing")}
            >
              Tariflar bo‘limiga o‘tish
            </button>
          </div>
        )}


        {activeTab === "billing" && (
          <section className="form-card">
            <h2>Tariflar va obuna</h2>

            {billingStatus?.has_active_subscription && billingStatus.subscription ? (
              <div className="info-box" style={{ marginBottom: "16px" }}>
                <strong>Faol tarif:</strong> {billingStatus.subscription.plan_name}{" "}
                <span className="badge badge--ready" style={{ marginLeft: "8px" }}>Faol</span>
                <div className="muted small" style={{ marginTop: "4px" }}>
                  Amal qilish muddati: {formatDeadline(billingStatus.subscription.expires_at, userTimezone)} gacha
                </div>
              </div>
            ) : (
              <p className="hint-text">
                AI tahlil, qoralama yaratish, DOCX eksport va HEMIS sinxronizatsiyadan foydalanish uchun tariflardan birini tanlang.
              </p>
            )}

            {paymentWaiting ? (
              <div className="info-box" style={{ padding: "20px", borderRadius: "12px" }}>
                <h3 style={{ marginTop: 0 }}>To‘lovingiz tasdiqlanishini kuting</h3>
                <p>
                  So‘rovingiz qabul qilindi. Admin to‘lovni tekshirib tasdiqlaganidan so‘ng tarifingiz faollashadi va emailingizga{" "}
                  <strong>«Siz tarifga ulandingiz»</strong> xabari yuboriladi.
                </p>
                <div className="muted small" style={{ marginBottom: "16px", lineHeight: 1.7 }}>
                  <div><strong>Ariza kodi:</strong> {paymentWaiting.reference_code}</div>
                  <div><strong>Tarif:</strong> {paymentWaiting.plan_name}</div>
                  <div><strong>Summa:</strong> {paymentWaiting.amount_uzs.toLocaleString("uz-UZ")} so‘m</div>
                  <div><strong>Kartaning oxirgi 4 raqami:</strong> **** {paymentWaiting.card_last4}</div>
                </div>
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => setActiveTab("tasks")}
                >
                  Asosiy sahifaga qaytish
                </button>
              </div>
            ) : (
              <form className="assignment-form" onSubmit={handleSubmitPayment}>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "12px", marginBottom: "16px" }}>
                  {(billingStatus?.plans || []).map((plan) => {
                    const selected = selectedPlanCode === plan.code;
                    return (
                      <button
                        key={plan.code}
                        type="button"
                        onClick={() => setSelectedPlanCode(plan.code)}
                        style={{
                          textAlign: "left",
                          padding: "16px",
                          borderRadius: "12px",
                          border: selected ? "2px solid var(--accent, #2563eb)" : "1px solid var(--border, #d1d5db)",
                          background: selected ? "rgba(37, 99, 235, 0.06)" : "transparent",
                          cursor: "pointer",
                        }}
                      >
                        <div style={{ fontWeight: 700, fontSize: "1.05rem" }}>{plan.name}</div>
                        <div style={{ fontSize: "1.25rem", fontWeight: 800, margin: "6px 0" }}>
                          {plan.amount_uzs.toLocaleString("uz-UZ")} so‘m
                        </div>
                        <div className="muted small">{plan.description}</div>
                      </button>
                    );
                  })}
                </div>

                {billingStatus && (
                  <div className="info-box" style={{ marginBottom: "16px" }}>
                    <div style={{ fontWeight: 600, marginBottom: "6px" }}>To‘lov uchun karta ma’lumotlari:</div>
                    <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
                      <code style={{ fontSize: "1.1rem", fontWeight: 700 }}>{billingStatus.payment_card_number}</code>
                      <button
                        type="button"
                        className="btn-secondary btn-sm"
                        onClick={() => {
                          void navigator.clipboard?.writeText(billingStatus.payment_card_number.replace(/\s+/g, ""));
                          setCopiedCard(true);
                          window.setTimeout(() => setCopiedCard(false), 2000);
                        }}
                      >
                        {copiedCard ? "Nusxalandi" : "Nusxalash"}
                      </button>
                    </div>
                    <div className="muted small" style={{ marginTop: "6px" }}>
                      Karta egasi: <strong>{billingStatus.payment_card_holder}</strong>
                    </div>
                    <div className="muted small" style={{ marginTop: "4px" }}>
                      {billingStatus.payment_note}
                    </div>
                  </div>
                )}

                <div className="form-row">
                  <label htmlFor="card-last4">To‘lov qilgan kartangizning oxirgi 4 raqami</label>
                  <input
                    id="card-last4"
                    type="text"
                    inputMode="numeric"
                    maxLength={4}
                    required
                    placeholder="Masalan: 4821"
                    value={cardLast4}
                    onChange={(e) => setCardLast4(e.target.value.replace(/\D/g, "").slice(0, 4))}
                  />
                </div>

                {billingError && <p className="error-box">{billingError}</p>}

                <div className="form-actions">
                  <button
                    type="submit"
                    className="btn-primary"
                    disabled={billingSubmitting || cardLast4.length !== 4}
                  >
                    {billingSubmitting ? "Yuborilmoqda..." : "To‘lov qildim"}
                  </button>
                </div>
              </form>
            )}
          </section>
        )}

        {activeTab === "admin" && billingStatus?.is_admin && (
          <section className="form-card">
            <div className="files-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
              <h2>Admin — To‘lovlarni tasdiqlash</h2>
              <div style={{ display: "flex", gap: "8px" }}>
                <button
                  type="button"
                  className={adminFilter === "pending" ? "btn-primary btn-sm" : "btn-secondary btn-sm"}
                  onClick={() => setAdminFilter("pending")}
                >
                  Kutilayotganlar
                </button>
                <button
                  type="button"
                  className={adminFilter === "all" ? "btn-primary btn-sm" : "btn-secondary btn-sm"}
                  onClick={() => setAdminFilter("all")}
                >
                  Barchasi
                </button>
                <button
                  type="button"
                  className="btn-secondary btn-sm"
                  disabled={adminLoading}
                  onClick={() => void handleAdminLoadPayments()}
                >
                  {adminLoading ? "Yuklanmoqda..." : "Yangilash"}
                </button>
              </div>
            </div>

            {adminError && <p className="error-box">{adminError}</p>}

            {(() => {
              const visiblePayments = adminFilter === "pending"
                ? adminPayments.filter((item) => item.status === "pending")
                : adminPayments;
              if (visiblePayments.length === 0) {
                return <p className="muted small">Ko‘rsatish uchun to‘lov so‘rovlari yo‘q.</p>;
              }
              return (
                <ul className="files-list">
                  {visiblePayments.map((pay) => (
                    <li key={pay.id} className="file-item-block">
                      <div className="file-item-row" style={{ alignItems: "flex-start", gap: "12px", flexWrap: "wrap" }}>
                        <div>
                          <strong>
                            {pay.reference_code} • {pay.amount_uzs.toLocaleString("uz-UZ")} so‘m ({pay.plan_name})
                          </strong>
                          <div className="muted small">
                            Foydalanuvchi: {pay.user_full_name || "Noma’lum"} ({pay.user_email || "—"})
                          </div>
                          <div className="muted small">
                            Karta: **** {pay.card_last4 || "????"} • Sana: {formatDeadline(pay.created_at, userTimezone)}
                          </div>
                        </div>
                        <div className="file-actions" style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                          <span
                            className={`badge ${
                              pay.status === "approved"
                                ? "badge--ready"
                                : pay.status === "rejected"
                                ? "badge--needs_info"
                                : "badge--analyzing"
                            }`}
                          >
                            {pay.status === "approved"
                              ? "Tasdiqlangan"
                              : pay.status === "rejected"
                              ? "Rad etilgan"
                              : "Kutilmoqda"}
                          </span>
                          {pay.status === "pending" && (
                            <>
                              <button
                                type="button"
                                className="btn-primary btn-sm"
                                disabled={adminActionId === pay.id}
                                onClick={() => void handleAdminApprove(pay.id)}
                              >
                                {adminActionId === pay.id ? "..." : "Tasdiqlash"}
                              </button>
                              <button
                                type="button"
                                className="btn-secondary btn-sm"
                                disabled={adminActionId === pay.id}
                                onClick={() => void handleAdminReject(pay.id)}
                              >
                                Rad etish
                              </button>
                            </>
                          )}
                        </div>
                      </div>
                    </li>
                  ))}
                </ul>
              );
            })()}
          </section>
        )}

        {activeTab === "reminders" && (
        <section className="form-card">
          <div className="files-header">
            <h2>
              Muddat eslatmalari{" "}
              {unreadRemindersCount > 0 && (
                <span className="badge badge--needs_info">
                  {unreadRemindersCount} ta o‘qilmagan
                </span>
              )}
            </h2>
          </div>
          {reminders.length === 0 ? (
            <p className="muted small">Hozircha faol eslatmalar yo‘q.</p>
          ) : (
            <ul className="files-list">
              {reminders.map((rem) => (
                <li key={rem.id} className="file-item-block">
                  <div className="file-item-row">
                    <div>
                      <strong>
                        {rem.course_name} — {rem.assignment_title}
                      </strong>
                      <div className="muted small">
                        {formatRemainingTime(rem.deadline_snapshot_at, nowMs)}{" "}
                        • Muddat: {formatDeadline(rem.deadline_snapshot_at, userTimezone)}
                      </div>
                    </div>
                    <div className="file-actions">
                      <span
                        className={`badge ${
                          rem.status === "triggered"
                            ? "badge--needs_info"
                            : "badge--ready"
                        }`}
                      >
                        {rem.status === "triggered" ? "Yangi" : "O‘qilgan"}
                      </span>
                      {rem.status === "triggered" && (
                        <button
                          type="button"
                          className="btn-secondary btn-sm"
                          disabled={markingReminderId === rem.id}
                          onClick={() => void handleMarkReminderRead(rem.id)}
                        >
                          {markingReminderId === rem.id ? "Saqlanmoqda..." : "O‘qildi"}
                        </button>
                      )}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
        )}

        {activeTab === "hemis" && (
        <section className="form-card">
          <h2>HEMIS bilan sinxronizatsiya</h2>
          {hemisConn?.connected && hemisConn.sync_status === "active" ? (
            <div className="assignment-form">
              <p className="hint-text">
                Ulangan: <strong>{hemisConn.hemis_login}</strong> ({hemisConn.base_url})
                {hemisConn.last_synced_at
                  ? ` • Oxirgi yangilanish: ${formatDeadline(hemisConn.last_synced_at)}`
                  : ""}
              </p>
              <div className="form-row">
                <label className="checkbox-inline" style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                  <input
                    type="checkbox"
                    checked={hemisConn.auto_sync_enabled}
                    onChange={(e) => void handleToggleHemisAuto(e.target.checked)}
                  />
                  Fonda avtomatik yangilab turish
                </label>
                <label>
                  Yangilash oralig‘i
                  <select
                    value={hemisConn.sync_interval_minutes}
                    onChange={(e) =>
                      void handleToggleHemisAuto(
                        hemisConn.auto_sync_enabled,
                        Number(e.target.value)
                      )
                    }
                  >
                    <option value={30}>Har 30 daqiqada</option>
                    <option value={60}>Har 1 soatda</option>
                    <option value={180}>Har 3 soatda</option>
                    <option value={360}>Har 6 soatda</option>
                  </select>
                </label>
              </div>
              {hemisError && <p className="error-box">{hemisError}</p>}
              {hemisSuccess && (
                <p className="hint-text" style={{ color: "#15803d", fontWeight: 600 }}>
                  {hemisSuccess}
                </p>
              )}
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                <button
                  className="btn-primary"
                  type="button"
                  disabled={hemisSyncing}
                  onClick={() => void handleHemisSync(undefined, true)}
                >
                  {hemisSyncing ? "Yangilanmoqda..." : "Hozir yangilash (qo‘lda)"}
                </button>
                <button
                  className="btn-secondary"
                  type="button"
                  onClick={() => void handleDisconnectHemis()}
                >
                  HEMIS’ni uzish
                </button>
              </div>
            </div>
          ) : (
            <form className="assignment-form" onSubmit={(e) => void handleHemisSync(e, false)}>
              <p className="hint-text">
                Topshiriqlar, muddatlar va PDF/DOCX fayllarni qo‘lda ham, fonda avtomatik ham yangilab boradi. Parolingiz bazada saqlanmaydi (faqat shifrlangan sessiya tokeni saqlanadi).
              </p>
              {hemisConn?.sync_status === "token_expired" && (
                <p className="error-box">
                  {hemisConn.last_error || "HEMIS sessiyasi tugadi. Qayta ulaning."}
                </p>
              )}
              <div className="form-row">
                <label>
                  HEMIS portali *
                  <input
                    type="url"
                    placeholder="https://student.adu.uz"
                    value={hemisUrl}
                    onChange={(e) => setHemisUrl(e.target.value)}
                    required
                  />
                </label>
                <label>
                  HEMIS login (talaba ID) *
                  <input
                    type="text"
                    placeholder="Masalan: 301261104114"
                    value={hemisLogin}
                    onChange={(e) => setHemisLogin(e.target.value)}
                    required
                  />
                </label>
              </div>

              <div className="form-row">
                <label>
                  HEMIS parol *
                  <input
                    type="password"
                    placeholder="HEMIS parolingiz"
                    value={hemisPassword}
                    onChange={(e) => setHemisPassword(e.target.value)}
                    required
                  />
                </label>
                <label>
                  Avto-yangilash oralig‘i
                  <select
                    value={hemisIntervalMinutes}
                    onChange={(e) => setHemisIntervalMinutes(Number(e.target.value))}
                  >
                    <option value={30}>Har 30 daqiqada</option>
                    <option value={60}>Har 1 soatda</option>
                    <option value={180}>Har 3 soatda</option>
                    <option value={360}>Har 6 soatda</option>
                  </select>
                </label>
              </div>

              <div className="form-row">
                <label className="checkbox-inline" style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                  <input
                    type="checkbox"
                    checked={hemisEnableAuto}
                    onChange={(e) => setHemisEnableAuto(e.target.checked)}
                  />
                  Fonda avtomatik yangilab turishni yoqish
                </label>
                <label className="checkbox-inline" style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                  <input
                    type="checkbox"
                    checked={hemisSkipSubmitted}
                    onChange={(e) => setHemisSkipSubmitted(e.target.checked)}
                  />
                  Allaqachon topshirilgan vazifalarni o‘tkazib yuborish
                </label>
              </div>

              {hemisError && <p className="error-box">{hemisError}</p>}
              {hemisSuccess && (
                <p className="hint-text" style={{ color: "#15803d", fontWeight: 600 }}>
                  {hemisSuccess}
                </p>
              )}

              <button className="btn-primary" type="submit" disabled={hemisSyncing}>
                {hemisSyncing ? "Yuklanmoqda..." : "HEMIS’dan yuklash"}
              </button>
            </form>
          )}
        </section>
        )}

        {activeTab === "create" && (
        <section className="form-card">
          <h2>Topshiriq qo‘shish</h2>
          <form className="assignment-form" onSubmit={(e) => void handleSubmit(e)}>
            <div className="form-row">
              <label>
                Fan nomi *
                <input
                  type="text"
                  placeholder="Masalan: Oliy matematika"
                  value={courseName}
                  onChange={(e) => setCourseName(e.target.value)}
                  required
                />
              </label>
              <label>
                Muddat *
                <input
                  type="datetime-local"
                  value={deadlineLocal}
                  onChange={(e) => setDeadlineLocal(e.target.value)}
                  required
                />
              </label>
            </div>

            <label>
              Topshiriq nomi *
              <input
                type="text"
                placeholder="Masalan: 2-amaliy ish"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />
            </label>

            <label>
              Izoh / ko‘rsatma
              <textarea
                rows={2}
                placeholder="Qo‘shimcha shartlar yoki variant (ixtiyoriy)"
                value={instructions}
                onChange={(e) => setInstructions(e.target.value)}
              />
            </label>

            {formError && <p className="error-box">{formError}</p>}

            <button className="btn-primary" type="submit" disabled={submitting}>
              {submitting ? "Saqlanmoqda..." : "Saqlash"}
            </button>
          </form>
        </section>
        )}

        {activeTab === "tasks" && (() => {
          const activeCount = assignments.filter((a) => a.status !== "submitted").length;
          const soonCount = assignments.filter((a) => {
            if (a.status === "submitted") return false;
            const diff = new Date(a.deadline_at).getTime() - nowMs;
            return diff > 0 && diff <= 48 * 3600 * 1000;
          }).length;
          const submittedCount = assignments.filter((a) => a.status === "submitted").length;
          const q = searchQuery.trim().toLowerCase();
          const filteredAssignments = assignments.filter((a) => {
            if (taskFilter === "active" && a.status === "submitted") return false;
            if (taskFilter === "submitted" && a.status !== "submitted") return false;
            if (q) {
              const hay = `${a.course_name} ${a.title} ${a.instructions || ""}`.toLowerCase();
              if (!hay.includes(q)) return false;
            }
            return true;
          });

          return (
          <>
        <div className="stats-row">
          <div className="stat-card">
            <div className="stat-card__label">Faol topshiriqlar</div>
            <div className="stat-card__value">{activeCount}</div>
          </div>
          <div className="stat-card">
            <div className="stat-card__label">Yaqin muddat (48 soat)</div>
            <div className="stat-card__value">{soonCount}</div>
          </div>
          <div className="stat-card">
            <div className="stat-card__label">Topshirilgan</div>
            <div className="stat-card__value">{submittedCount}</div>
          </div>
        </div>

        <section className="banner">
          <div>
            <h2>Topshiriqlar ro‘yxati</h2>
            <p className="muted">Barcha topshiriqlar muddat bo‘yicha tartiblanadi.</p>
          </div>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            {hemisConn?.connected && hemisConn.sync_status === "active" && (
              <button
                className="btn-primary btn-sm"
                type="button"
                onClick={() => void handleHemisSync(undefined, true)}
                disabled={hemisSyncing}
              >
                {hemisSyncing ? "HEMIS yangilanmoqda..." : "HEMIS’dan yangilash"}
              </button>
            )}
            <button
              className="btn-secondary btn-sm"
              type="button"
              onClick={() => void loadData()}
              disabled={loading}
            >
              {loading ? "Yuklanmoqda..." : "Yangilash"}
            </button>
          </div>
        </section>

        <div className="filter-bar">
          <div className="filter-pills">
            <button
              type="button"
              className={`filter-pill ${taskFilter === "all" ? "filter-pill--active" : ""}`}
              onClick={() => setTaskFilter("all")}
            >
              Barchasi ({assignments.length})
            </button>
            <button
              type="button"
              className={`filter-pill ${taskFilter === "active" ? "filter-pill--active" : ""}`}
              onClick={() => setTaskFilter("active")}
            >
              Faol ({activeCount})
            </button>
            <button
              type="button"
              className={`filter-pill ${taskFilter === "submitted" ? "filter-pill--active" : ""}`}
              onClick={() => setTaskFilter("submitted")}
            >
              Topshirilgan ({submittedCount})
            </button>
          </div>
          <input
            type="search"
            className="search-input"
            placeholder="Fan yoki topshiriq qidirish..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
        </div>

        {hemisSuccess && (
          <p className="hint-text" style={{ color: "#15803d", fontWeight: 600, marginBottom: "12px" }}>
            {hemisSuccess}
          </p>
        )}
        {error && <p className="error-box">{error}</p>}

        {!loading && !error && filteredAssignments.length === 0 ? (
          <div className="empty-box">
            {assignments.length === 0
              ? "Hozircha topshiriqlar yo‘q. «HEMIS ulash» yoki «+ Yangi topshiriq» orqali qo‘shing."
              : "Qidiruv yoki filtr bo‘yicha topshiriq topilmadi."}
          </div>
        ) : (
          <section className="grid" aria-live="polite">
            {filteredAssignments.map((item) => {
              const overview = analyses[item.id];
              const latest = overview?.latest_analysis;
              const openQuestions =
                overview?.clarifications.filter((c) => c.status === "open") || [];
              const drafts = draftsByAssignment[item.id] || [];
              const latestDraft = drafts[0] || null;
              const documents = documentsByAssignment[item.id] || [];
              const canGenerateDraft =
                item.status === "ready_for_review" ||
                item.status === "draft_ready" ||
                item.status === "file_ready";

              return (
                <article key={item.id} className="card">
                  <div className="card__top">
                    <span className="course">{item.course_name}</span>
                    <span className={`badge badge--${item.status}`}>
                      {STATUS_LABELS[item.status]}
                    </span>
                  </div>
                  <h3 className="card__title">{item.title}</h3>
                  <div className="meta">
                    Muddat: <strong>{formatDeadline(item.deadline_at, userTimezone)}</strong>
                  </div>
                  {item.instructions && <p className="instructions">{item.instructions}</p>}

                  <div className="files-section">
                    <div className="files-header">
                      <span>Biriktirilgan fayllar ({item.files?.length || 0})</span>
                      <label className="upload-btn">
                        {uploadingId === item.id ? "Yuklanmoqda..." : "PDF/DOCX biriktirish"}
                        <input
                          type="file"
                          accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                          disabled={uploadingId === item.id}
                          onChange={(e) => void handleFileUpload(item.id, e)}
                          hidden
                        />
                      </label>
                    </div>

                    {uploadErrors[item.id] && (
                      <p className="error-box">{uploadErrors[item.id]}</p>
                    )}

                    {item.files && item.files.length > 0 ? (
                      <ul className="files-list">
                        {item.files.map((f) => (
                          <li key={f.id} className="file-item-block">
                            <div className="file-item-row">
                              <span className="file-name" title={f.original_name}>
                                {f.original_name} ({formatBytes(f.size_bytes)}
                                {f.page_count !== null ? ` • ${f.page_count} sahifa` : ""})
                              </span>
                              <div className="file-actions">
                                <span className={`extract-badge extract--${f.extract_status}`}>
                                  {EXTRACT_LABELS[f.extract_status]}
                                </span>
                                <button
                                  type="button"
                                  className="btn-danger-link"
                                  onClick={() => void handleDeleteFile(item.id, f.id)}
                                >
                                  O‘chirish
                                </button>
                              </div>
                            </div>

                            {f.extract_error && (
                              <p className="extract-warn">{f.extract_error}</p>
                            )}

                            {f.text_preview && (
                              <details className="preview-details">
                                <summary>Matn preview</summary>
                                <pre className="preview-text">
                                  {fullTexts[f.id] ?? f.text_preview}
                                </pre>
                                <button
                                  type="button"
                                  className="btn-link"
                                  disabled={loadingTextId === f.id}
                                  onClick={() => void handleLoadFullText(item.id, f.id)}
                                >
                                  {loadingTextId === f.id
                                    ? "Yuklanmoqda..."
                                    : fullTexts[f.id]
                                      ? "Qisqa ko‘rinishga qaytish"
                                      : "To‘liq matnni ko‘rish"}
                                </button>
                              </details>
                            )}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="muted small">Hozircha fayl biriktirilmagan.</p>
                    )}
                  </div>

                  <div className="analysis-section">
                    <div className="files-header">
                      <span>AI talab tahlili</span>
                      <button
                        type="button"
                        className="upload-btn"
                        disabled={analyzingId === item.id}
                        onClick={() =>
                          setConsentPromptId(consentPromptId === item.id ? null : item.id)
                        }
                      >
                        {analyzingId === item.id ? "Tahlil qilinmoqda..." : "Tahlil qilish"}
                      </button>
                    </div>

                    {consentPromptId === item.id && (
                      <div className="consent-box">
                        <p>
                          <strong>Rozilik:</strong> Tahlil uchun faqat topshiriq izohi, biriktirilgan faylning ajratilgan matni va javoblaringiz yuboriladi. HEMIS login-paroli yoki shaxsiy ma’lumotlar yuborilmaydi.
                        </p>
                        <div className="consent-actions">
                          <button
                            type="button"
                            className="btn-primary btn-sm"
                            disabled={analyzingId === item.id}
                            onClick={() => void handleRunAnalysis(item.id)}
                          >
                            Roziman, tahlilni boshlash
                          </button>
                          <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() => setConsentPromptId(null)}
                          >
                            Bekor qilish
                          </button>
                        </div>
                      </div>
                    )}

                    {analysisErrors[item.id] && (
                      <p className="error-box">{analysisErrors[item.id]}</p>
                    )}

                    {latest && (
                      <div className="analysis-box">
                        <div className="meta">
                          Turi: <strong>{latest.task_type}</strong> • Ishonch:{" "}
                          <strong>{Math.round(latest.confidence * 100)}%</strong> •{" "}
                          <span>({latest.provider}/{latest.model_name})</span>
                        </div>
                        <ul className="req-list">
                          {latest.requirements_json.map((req, idx) => (
                            <li key={idx}>{req}</li>
                          ))}
                        </ul>
                        {overview?.usage_summary && (
                          <div className="muted small">
                            Taxminiy sarf (rasmiy billing emas): {overview.usage_summary.total_input_tokens} in /{" "}
                            {overview.usage_summary.total_output_tokens} out token • ~\$
                            {overview.usage_summary.total_estimated_cost_usd.toFixed(4)}
                          </div>
                        )}
                      </div>
                    )}

                    {openQuestions.length > 0 && (
                      <div className="clarifications-box">
                        {openQuestions.map((q) => (
                          <div key={q.id} className="clarification-item">
                            <p className="clarification-q">{q.question_text}</p>
                            <div className="clarification-form">
                              <input
                                type="text"
                                placeholder="Javobingizni yozing..."
                                value={answerInputs[q.id] || ""}
                                onChange={(e) => {
                                  clearAiActionKey(`reanalyze:${item.id}:${q.id}`);
                                  setAnswerInputs((prev) => ({
                                    ...prev,
                                    [q.id]: e.target.value,
                                  }));
                                }}
                              />
                              <button
                                type="button"
                                className="btn-primary btn-sm"
                                disabled={answeringId === q.id}
                                onClick={() =>
                                  void handleAnswerClarification(item.id, q.id)
                                }
                              >
                                {answeringId === q.id ? "Yuborilmoqda..." : "Yuborish"}
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="analysis-section">
                    <div className="files-header">
                      <span>Qoralama ({drafts.length} ta versiya)</span>
                      <button
                        type="button"
                        className="upload-btn"
                        disabled={!canGenerateDraft || generatingDraftId === item.id}
                        onClick={() =>
                          setDraftConsentId(draftConsentId === item.id ? null : item.id)
                        }
                      >
                        {generatingDraftId === item.id
                          ? "Qoralama yaratilmoqda..."
                          : latestDraft
                            ? "Qayta yaratish"
                            : "Qoralama yaratish"}
                      </button>
                    </div>

                    {!canGenerateDraft && (
                      <p className="muted small">
                        Qoralama yaratish uchun avval tahlil “Ko‘rib chiqishga tayyor” holatida bo‘lishi kerak.
                      </p>
                    )}

                    {draftConsentId === item.id && (
                      <div className="consent-box">
                        <p>
                          <strong>Rozilik:</strong> Qoralama yaratish uchun faqat topshiriq izohi, fayl matni va bergan javoblaringiz yuboriladi.
                        </p>
                        <div className="consent-actions">
                          <button
                            type="button"
                            className="btn-primary btn-sm"
                            disabled={generatingDraftId === item.id}
                            onClick={() => void handleGenerateDraft(item.id)}
                          >
                            Roziman, qoralama yaratish
                          </button>
                          <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() => setDraftConsentId(null)}
                          >
                            Bekor qilish
                          </button>
                        </div>
                      </div>
                    )}

                    {draftErrors[item.id] && (
                      <p className="error-box">{draftErrors[item.id]}</p>
                    )}

                    {latestDraft && (
                      <>
                        <details className="preview-details">
                          <summary>
                            v{latestDraft.version}: {latestDraft.title}
                          </summary>
                          {latestDraft.unverified_sources_note && (
                            <p className="extract-warn">
                              {latestDraft.unverified_sources_note}
                            </p>
                          )}
                          <pre className="preview-text">{latestDraft.content_markdown}</pre>
                        </details>
                        <div className="files-header">
                          <span>Eksport ({documents.length} ta DOCX)</span>
                          <button
                            type="button"
                            className="btn-primary btn-sm"
                            disabled={exportingDocId === item.id}
                            onClick={() =>
                              void handleExportDocx(item.id, latestDraft.id)
                            }
                          >
                            {exportingDocId === item.id
                              ? "DOCX tayyorlanmoqda..."
                              : "DOCX yuklab olish"}
                          </button>
                        </div>
                      </>
                    )}

                    {docErrors[item.id] && (
                      <p className="error-box">{docErrors[item.id]}</p>
                    )}

                    {documents.length > 0 && (
                      <ul className="files-list">
                        {documents.map((doc) => (
                          <li key={doc.id} className="file-item-block">
                            <div className="file-item">
                              <span className="file-name">
                                v{doc.draft_version} • {doc.file_name} (
                                {formatBytes(doc.size_bytes)})
                              </span>
                              <button
                                type="button"
                                className="btn-secondary btn-sm"
                                onClick={() => void handleDownloadDocx(item.id, doc)}
                              >
                                DOCX yuklab olish
                              </button>
                              {item.external_source === "hemis" && item.status !== "submitted" && (
                                <button
                                  type="button"
                                  className="btn-primary btn-sm"
                                  disabled={uploadingHemisDocId === doc.id}
                                  onClick={() => void handleUploadDocToHemis(item.id, doc.id)}
                                >
                                  {uploadingHemisDocId === doc.id
                                    ? "Yuklanmoqda..."
                                    : "HEMIS’ga yuklash"}
                                </button>
                              )}
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <div className="card__footer">
                    {item.status !== "submitted" && (
                      <button
                        type="button"
                        className="btn-secondary btn-sm"
                        disabled={submittingAssignmentId === item.id}
                        onClick={() => void handleMarkSubmitted(item.id)}
                      >
                        {submittingAssignmentId === item.id
                          ? "Saqlanmoqda..."
                          : "Bajarildi / Topshirildi"}
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn-danger-link"
                      onClick={() => void handleDelete(item.id)}
                    >
                      Topshiriqni o‘chirish
                    </button>
                  </div>
                </article>
              );
            })}
          </section>
        )}
          </>
          );
        })()}
            <section className="form-card">
              <div className="files-header">
                <span>Hisob sozlamalari ({currentUser.email})</span>
                <button
                  type="button"
                  className="btn-danger-link"
                  onClick={() => setShowDeleteAccount((prev) => !prev)}
                >
                  {showDeleteAccount ? "Bekor qilish" : "Akkauntni o‘chirish"}
                </button>
              </div>
              <form
                className="assignment-form"
                onSubmit={(e) => void handleUpdateTimezone(e)}
              >
                <label>
                  Vaqt zonasi (IANA, standart: Asia/Tashkent)
                  <div className="clarification-form">
                    <input
                      type="text"
                      value={timezoneInput}
                      onChange={(e) => setTimezoneInput(e.target.value)}
                      placeholder="Asia/Tashkent"
                    />
                    <button
                      type="submit"
                      className="btn-secondary btn-sm"
                      disabled={savingTimezone}
                    >
                      {savingTimezone ? "Saqlanmoqda..." : "Saqlash"}
                    </button>
                  </div>
                </label>
                {timezoneMessage && <p className="muted small">{timezoneMessage}</p>}
              </form>
              {showDeleteAccount && (
                <form
                  className="assignment-form"
                  onSubmit={(e) => void handleDeleteAccount(e)}
                >
                  <p className="error-box">
                    Diqqat: akkaunt o‘chirilsa, barcha topshiriqlaringiz, yuklangan fayllar va DOCX hujjatlaringiz qaytarib bo‘lmas tarzda o‘chiriladi.
                  </p>
                  <label>
                    Tasdiqlash uchun joriy parolingizni kiriting *
                    <input
                      type="password"
                      value={deletePassword}
                      onChange={(e) => setDeletePassword(e.target.value)}
                      required
                    />
                  </label>
                  {deleteAccountError && (
                    <p className="error-box">{deleteAccountError}</p>
                  )}
                  <button
                    type="submit"
                    className="btn-danger-link"
                    disabled={deletingAccount}
                  >
                    {deletingAccount
                      ? "O‘chirilmoqda..."
                      : "Ha, akkauntimni butunlay o‘chirish"}
                  </button>
                </form>
              )}
            </section>
          </>
        )}
      </main>

      <footer className="footer">
        <p>Vite + React + TypeScript PWA • Vaqt zonasi: {userTimezone}</p>
      </footer>
    </div>
  );
}
