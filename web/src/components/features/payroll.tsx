"use client";

import {
  Banknote, ChevronLeft, ChevronRight, FileText, Lock, Play, Plus, Printer, ReceiptIndianRupee, Save, Send, Trash2,
  UsersRound, Wallet,
} from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { cn, fmtDate, fmtMoney } from "@/lib/utils";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { Card, CardBody, CardHeader } from "../ui/card";
import { DataTable, type Column } from "../ui/data-table";
import { Modal } from "../ui/dialog";
import { Alert, EmptyState, ErrorState, Skeleton, useToast } from "../ui/feedback";
import { Field, Input, Select } from "../ui/form";
import { KpiCard, PageHeader } from "../ui/page";

type Adjustment = { name: string; kind: "earning" | "deduction"; amount: number };
type Employee = { name: string; employeeCode: string | null; designation: string | null; department: string | null; pan?: string | null; bank?: string | null; joinedOn?: string | null };

export type PayslipSummary = {
  id: string; userId: string; year: number; month: number; monthName?: string; status: "draft" | "final";
  employee: Employee; payableDays: number; lopDays: number; gross: number; totalDeductions: number; net: number;
  tds: number; adjustments: Adjustment[];
};

export type Payslip = PayslipSummary & {
  monthName: string; annualCtc: number; daysInMonth: number; finalizedAt: string | null; company?: string | null;
  dayCounts: Record<string, number>; earnings: Record<string, number>; deductions: Record<string, number>;
};

type PayrollMonth = {
  year: number; month: number; monthName: string; locked: boolean; status: "none" | "draft" | "final";
  totals: { gross: number; totalDeductions: number; net: number; tds: number }; items: PayslipSummary[];
};

const DAY_LABELS: [string, string][] = [
  ["present", "Present"], ["paidLeave", "Paid leave"], ["holidays", "Holidays"], ["weekOffs", "Week-offs"],
  ["upcoming", "Rest of month"], ["absent", "Absent"], ["unpaidLeave", "Unpaid leave"], ["notJoined", "Before joining"],
];

const money = (n: number) => fmtMoney(n);
const days = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(1));

// --------------------------------------------------------------------------- HR: run payroll

export function PayrollView() {
  const [ym, setYm] = useState(() => {
    const d = new Date();
    return { y: d.getFullYear(), m: d.getMonth() + 1 };
  });
  const shift = (n: number) => setYm(({ y, m }) => {
    const d = new Date(y, m - 1 + n, 1);
    return { y: d.getFullYear(), m: d.getMonth() + 1 };
  });
  const path = `/payroll/${ym.y}/${ym.m}`;
  const { data, error, reload, setData } = useApi<PayrollMonth>(path);
  const [busy, setBusy] = useState<"run" | "finalize" | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const toast = useToast();

  const run = async () => {
    setBusy("run");
    try {
      const r = await api<PayrollMonth & { created: number; skipped: { name: string; reason: string }[] }>(`${path}/run`, { method: "POST" });
      setData(r);
      toast.success("Payroll calculated", r.skipped.length ? `${r.skipped.length} employee(s) skipped: no salary set (${r.skipped.map((s) => s.name).join(", ")})` : undefined);
    } catch (e) {
      toast.error("Could not run payroll", e instanceof Error ? e.message : undefined);
    } finally {
      setBusy(null);
    }
  };

  const finalize = async () => {
    setBusy("finalize");
    try {
      setData(await api<PayrollMonth>(`${path}/finalize`, { method: "POST" }));
      setConfirm(false);
      toast.success("Payslips issued", "Employees have been notified.");
    } catch (e) {
      toast.error("Could not issue payslips", e instanceof Error ? e.message : undefined);
    } finally {
      setBusy(null);
    }
  };

  const columns: Column<PayslipSummary>[] = [
    {
      key: "name", header: "Employee", value: (r) => r.employee.name,
      cell: (r) => (
        <div className="min-w-0">
          <p className="truncate font-medium text-ink">{r.employee.name}</p>
          <p className="truncate text-helper text-ink-2">{[r.employee.employeeCode, r.employee.designation].filter(Boolean).join(" · ")}</p>
        </div>
      ),
    },
    { key: "payable", header: "Paid days", align: "right", value: (r) => r.payableDays, cell: (r) => <span className="tabular">{days(r.payableDays)}</span> },
    { key: "lop", header: "LOP days", align: "right", value: (r) => r.lopDays, cell: (r) => <span className={cn("tabular", r.lopDays > 0 && "font-medium text-danger")}>{days(r.lopDays)}</span> },
    { key: "gross", header: "Gross", align: "right", value: (r) => r.gross, cell: (r) => <span className="tabular">{money(r.gross)}</span> },
    { key: "deductions", header: "Deductions", align: "right", value: (r) => r.totalDeductions, cell: (r) => <span className="tabular">{money(r.totalDeductions)}</span> },
    { key: "net", header: "Net pay", align: "right", value: (r) => r.net, cell: (r) => <span className="font-semibold tabular text-ink">{money(r.net)}</span> },
    {
      key: "open", header: "", align: "right",
      cell: (r) => <Button variant="ghost" size="sm" icon={FileText} onClick={() => setOpenId(r.id)}>{r.status === "draft" ? "Review" : "View"}</Button>,
    },
  ];

  const monthName = new Date(ym.y, ym.m - 1, 1).toLocaleDateString("en-GB", { month: "long", year: "numeric" });
  const status = data?.status ?? "none";

  return (
    <>
      <PageHeader
        title="Payroll"
        description="Calculate each employee's pay from attendance and salary, review it, then issue payslips."
        actions={
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="icon-sm" icon={ChevronLeft} aria-label="Previous month" onClick={() => shift(-1)} />
            <span className="min-w-36 text-center text-body font-medium text-ink">{monthName}</span>
            <Button variant="ghost" size="icon-sm" icon={ChevronRight} aria-label="Next month" onClick={() => shift(1)} />
          </div>
        }
      />

      {error ? (
        <ErrorState message={error} onRetry={reload} />
      ) : (
        <div className="space-y-6">
          {data && !data.locked && (
            <Alert tone="warning" title="This month isn't locked yet">
              Lock attendance for {monthName} first, so nobody can change attendance or leave after pay is calculated.{" "}
              <a href="/settings?tab=payroll" className="font-medium underline">Go to Settings → Payroll lock</a>
            </Alert>
          )}

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard icon={UsersRound} title="Employees" value={data?.items.length ?? 0} loading={!data}
              description={status === "final" ? "Payslips issued" : status === "draft" ? "Draft, not issued yet" : "Payroll not run yet"} />
            <KpiCard icon={Banknote} tone="info" title="Gross pay" value={money(data?.totals.gross ?? 0)} loading={!data} />
            <KpiCard icon={ReceiptIndianRupee} tone="warning" title="Deductions" value={money(data?.totals.totalDeductions ?? 0)} loading={!data}
              description={data ? `Includes ${money(data.totals.tds)} TDS` : undefined} />
            <KpiCard icon={Wallet} tone="success" title="Net pay" value={money(data?.totals.net ?? 0)} loading={!data} />
          </div>

          <Card>
            <CardHeader
              icon={FileText}
              title={`Payslips · ${monthName}`}
              action={
                <div className="flex items-center gap-2">
                  {status === "final" && <Badge tone="success">Issued</Badge>}
                  {status === "draft" && <Badge tone="warning">Draft</Badge>}
                  {status !== "final" && (
                    <Button variant={status === "draft" ? "outline" : "primary"} size="sm" icon={Play}
                      loading={busy === "run"} disabled={!data?.locked || !!busy} onClick={run}>
                      {status === "draft" ? "Recalculate" : "Run payroll"}
                    </Button>
                  )}
                  {status === "draft" && (
                    <Button size="sm" icon={Send} disabled={!!busy} onClick={() => setConfirm(true)}>Issue payslips</Button>
                  )}
                </div>
              }
            />
            {!data ? (
              <CardBody className="space-y-2">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-10" />)}</CardBody>
            ) : status === "none" ? (
              <EmptyState icon={Lock} title="Payroll hasn't been run for this month"
                description={data.locked ? "Click Run payroll to calculate everyone's pay." : "Lock the month, then run payroll."} />
            ) : (
              <DataTable rows={data.items} columns={columns} rowKey={(r) => r.id} exportName={`Payroll ${monthName}`}
                searchPlaceholder="Search employees…" initialSort={{ key: "name", dir: "asc" }} pageSize={25} />
            )}
          </Card>
        </div>
      )}

      <Modal open={confirm} onClose={() => setConfirm(false)} size="sm" title={`Issue payslips for ${monthName}?`}
        description="Employees are notified and can see their payslips. Issued payslips can't be changed."
        footer={<>
          <Button variant="outline" onClick={() => setConfirm(false)} disabled={busy === "finalize"}>Cancel</Button>
          <Button icon={Send} loading={busy === "finalize"} onClick={finalize}>Issue {data?.items.length ?? 0} payslips</Button>
        </>}>
        <p className="text-body text-ink-2">Total net pay: <span className="font-semibold text-ink">{money(data?.totals.net ?? 0)}</span></p>
      </Modal>

      <PayslipModal id={openId} onClose={() => setOpenId(null)} onChanged={reload} />
    </>
  );
}

function PayslipModal({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged: () => void }) {
  const { data, error, reload, setData } = useApi<Payslip>(id ? `/payslips/${id}` : null);
  return (
    <Modal open={!!id} onClose={onClose} size="lg" title={data ? `${data.employee.name} · ${data.monthName} ${data.year}` : "Payslip"}>
      {error ? <ErrorState message={error} onRetry={reload} /> : !data ? <Skeleton className="h-96" /> : (
        <div className="space-y-6">
          <div className="flex justify-end">
            <Button variant="outline" size="sm" icon={Printer} onClick={() => printPayslip(data)}>Print / save PDF</Button>
          </div>
          {data.status === "draft" && (
            <EditPayslip key={data.id + data.net} slip={data} onSaved={(p) => { setData(p); onChanged(); }} />
          )}
          <PayslipDocument slip={data} />
        </div>
      )}
    </Modal>
  );
}

function EditPayslip({ slip, onSaved }: { slip: Payslip; onSaved: (p: Payslip) => void }) {
  const [rows, setRows] = useState<{ name: string; kind: "earning" | "deduction"; amount: string }[]>(
    slip.adjustments.map((a) => ({ ...a, amount: String(a.amount) })),
  );
  const [tds, setTds] = useState(String(slip.tds || ""));
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const set = (i: number, patch: Partial<(typeof rows)[number]>) => setRows((r) => r.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  const save = async () => {
    const adjustments = rows.filter((r) => r.name.trim() || r.amount).map((r) => ({ name: r.name.trim(), kind: r.kind, amount: Number(r.amount) }));
    if (adjustments.some((a) => !a.name || !(a.amount > 0))) {
      toast.error("Check the adjustments", "Each one needs a name and an amount above zero.");
      return;
    }
    setBusy(true);
    try {
      onSaved(await api<Payslip>(`/payroll/payslips/${slip.id}`, { method: "PATCH", json: { adjustments, tds: Number(tds) || 0 } }));
      toast.success("Payslip updated");
    } catch (e) {
      toast.error("Could not save", e instanceof Error ? e.message : undefined);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4 rounded-card border border-line bg-subtle p-4">
      <div>
        <p className="text-body font-medium text-ink">Adjustments for this month</p>
        <p className="text-helper text-ink-2">One-off earnings (bonus, arrears, reimbursement) or deductions (loan recovery). PF, PT and ESI are calculated automatically.</p>
      </div>
      {rows.map((r, i) => (
        <div key={i} className="grid grid-cols-[1fr_auto] gap-2 sm:grid-cols-[1fr_150px_140px_auto]">
          <Input placeholder="e.g. Diwali bonus" value={r.name} maxLength={60} onChange={(e) => set(i, { name: e.target.value })} aria-label="Adjustment name" className="col-span-2 sm:col-span-1" />
          <Select value={r.kind} onChange={(e) => set(i, { kind: e.target.value as "earning" | "deduction" })} aria-label="Type">
            <option value="earning">Earning (+)</option>
            <option value="deduction">Deduction (−)</option>
          </Select>
          <Input type="number" min={0} placeholder="Amount" value={r.amount} onChange={(e) => set(i, { amount: e.target.value })} aria-label="Amount" />
          <Button variant="ghost" size="icon" icon={Trash2} aria-label="Remove adjustment" onClick={() => setRows((x) => x.filter((_, j) => j !== i))} />
        </div>
      ))}
      <Button variant="outline" size="sm" icon={Plus} onClick={() => setRows((r) => [...r, { name: "", kind: "earning", amount: "" }])} disabled={rows.length >= 20}>
        Add adjustment
      </Button>
      <div className="flex flex-col gap-3 border-t border-line pt-4 sm:flex-row sm:items-end sm:justify-between">
        <Field label="TDS (income tax) this month" hint="Entered by HR. New payslips start with last month's TDS." className="sm:w-64">
          <Input type="number" min={0} value={tds} onChange={(e) => setTds(e.target.value)} placeholder="0" />
        </Field>
        <Button icon={Save} loading={busy} onClick={save}>Save and recalculate</Button>
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- employee: my payslips

export function PayslipsView() {
  const sp = useSearchParams();
  const router = useRouter();
  const { data, error, reload } = useApi<{ items: PayslipSummary[] }>("/payslips/me");
  const selected = sp.get("id") ?? data?.items[0]?.id ?? null;
  const slip = useApi<Payslip>(selected ? `/payslips/${selected}` : null);

  return (
    <>
      <PageHeader title="Payslips" description="Your monthly payslips, once payroll has issued them."
        actions={slip.data && <Button variant="outline" icon={Printer} onClick={() => printPayslip(slip.data!)}>Print / save PDF</Button>} />
      {error ? <ErrorState message={error} onRetry={reload} /> : !data ? <Skeleton className="h-96" /> : !data.items.length ? (
        <Card><EmptyState icon={FileText} title="No payslips yet" description="Your payslip appears here after HR issues payroll for the month." /></Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
          <Card className="h-fit">
            <ul className="divide-y divide-line">
              {data.items.map((p) => (
                <li key={p.id}>
                  <button type="button" onClick={() => router.replace(`/payslips?id=${p.id}`, { scroll: false })}
                    className={cn("flex w-full cursor-pointer items-center justify-between gap-3 px-4 py-3 text-left hover:bg-subtle", p.id === selected && "bg-secondary-soft")}>
                    <span className="text-body font-medium text-ink">{p.monthName} {p.year}</span>
                    <span className="text-helper tabular text-ink-2">{money(p.net)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
          <Card>
            <CardBody>
              {slip.error ? <ErrorState message={slip.error} onRetry={slip.reload} /> : !slip.data ? <Skeleton className="h-96" /> : <PayslipDocument slip={slip.data} />}
            </CardBody>
          </Card>
        </div>
      )}
    </>
  );
}

// --------------------------------------------------------------------------- the payslip itself

export function PayslipDocument({ slip }: { slip: Payslip }) {
  const e = slip.employee;
  const earnings = Object.entries(slip.earnings);
  const deductions = Object.entries(slip.deductions);
  const counts = DAY_LABELS.filter(([k]) => slip.dayCounts[k]);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-section text-ink">Payslip · {slip.monthName} {slip.year}</p>
          {slip.company && <p className="text-helper text-ink-2">{slip.company}</p>}
        </div>
        {slip.status === "draft" ? <Badge tone="warning">Draft</Badge> : <Badge tone="success">Issued {slip.finalizedAt ? fmtDate(slip.finalizedAt) : ""}</Badge>}
      </div>

      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-body sm:grid-cols-3">
        {([["Employee", e.name], ["Employee code", e.employeeCode], ["Designation", e.designation], ["Department", e.department],
          ["PAN", e.pan], ["Bank", e.bank], ["Annual CTC", money(slip.annualCtc)], ["Paid days", `${days(slip.payableDays)} of ${slip.daysInMonth}`],
          ["LOP days", days(slip.lopDays)]] as [string, string | null | undefined][]).filter(([, v]) => v).map(([k, v]) => (
          <div key={k} className="min-w-0">
            <dt className="text-helper text-ink-2">{k}</dt>
            <dd className="truncate font-medium text-ink">{v}</dd>
          </div>
        ))}
      </dl>

      {counts.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {counts.map(([k, label]) => (
            <Badge key={k} tone={["absent", "unpaidLeave", "notJoined"].includes(k) ? "danger" : "neutral"}>{label}: {slip.dayCounts[k]}</Badge>
          ))}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <AmountTable title="Earnings" rows={earnings} total={slip.gross} totalLabel="Gross pay" />
        <AmountTable title="Deductions" rows={deductions} total={slip.totalDeductions} totalLabel="Total deductions" />
      </div>

      <div className="flex items-center justify-between rounded-card bg-success-soft px-5 py-4">
        <span className="text-body font-medium text-success">Net pay</span>
        <span className="text-kpi tabular text-success">{money(slip.net)}</span>
      </div>
    </div>
  );
}

function AmountTable({ title, rows, total, totalLabel }: { title: string; rows: [string, number][]; total: number; totalLabel: string }) {
  return (
    <div className="rounded-card border border-line">
      <p className="border-b border-line bg-subtle px-4 py-2 text-helper font-semibold uppercase tracking-wide text-ink-2">{title}</p>
      <ul className="divide-y divide-line">
        {rows.length ? rows.map(([k, v]) => (
          <li key={k} className="flex justify-between gap-3 px-4 py-2 text-body"><span className="text-ink-2">{k}</span><span className="tabular text-ink">{money(v)}</span></li>
        )) : <li className="px-4 py-2 text-body text-ink-3">None</li>}
      </ul>
      <p className="flex justify-between gap-3 border-t border-line px-4 py-2 text-body font-semibold text-ink"><span>{totalLabel}</span><span className="tabular">{money(total)}</span></p>
    </div>
  );
}

const esc = (s: unknown) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/** Opens a plain, printable copy of the payslip; the browser's print dialog can save it as PDF. */
export function printPayslip(slip: Payslip) {
  const e = slip.employee;
  const table = (title: string, rows: [string, number][], total: number, label: string) => `
    <table><thead><tr><th colspan="2">${title}</th></tr></thead><tbody>
    ${rows.map(([k, v]) => `<tr><td>${esc(k)}</td><td class="r">${esc(money(v))}</td></tr>`).join("") || `<tr><td colspan="2">None</td></tr>`}
    </tbody><tfoot><tr><td>${label}</td><td class="r">${esc(money(total))}</td></tr></tfoot></table>`;
  const info = ([["Employee", e.name], ["Employee code", e.employeeCode], ["Designation", e.designation], ["Department", e.department],
    ["PAN", e.pan], ["Bank", e.bank], ["Paid days", `${days(slip.payableDays)} of ${slip.daysInMonth}`], ["LOP days", days(slip.lopDays)]] as [string, unknown][])
    .filter(([, v]) => v).map(([k, v]) => `<div><span>${k}</span><b>${esc(v)}</b></div>`).join("");
  const html = `<!doctype html><html><head><meta charset="utf-8"><title>Payslip ${esc(slip.monthName)} ${slip.year} - ${esc(e.name)}</title><style>
    body{font-family:Inter,system-ui,sans-serif;color:#172033;padding:32px;max-width:800px;margin:auto}
    h1{font-size:20px;margin:0}.sub{color:#64748b;margin:4px 0 24px}
    .info{display:grid;grid-template-columns:repeat(2,1fr);gap:8px 24px;margin-bottom:24px;font-size:13px}
    .info span{display:block;color:#64748b;font-size:11px}.cols{display:grid;grid-template-columns:1fr 1fr;gap:16px}
    table{border-collapse:collapse;width:100%;font-size:13px}th,td{border:1px solid #e2e8f0;padding:7px 10px;text-align:left}
    th{background:#f8fafc}.r{text-align:right}tfoot td{font-weight:600}
    .net{margin-top:20px;padding:14px 16px;border:2px solid #172033;display:flex;justify-content:space-between;font-size:16px;font-weight:700}
    .note{margin-top:24px;color:#64748b;font-size:11px}</style></head><body>
    <h1>${esc(slip.company ?? "")} · Payslip</h1><p class="sub">${esc(slip.monthName)} ${slip.year}</p>
    <div class="info">${info}</div>
    <div class="cols">${table("Earnings", Object.entries(slip.earnings), slip.gross, "Gross pay")}${table("Deductions", Object.entries(slip.deductions), slip.totalDeductions, "Total deductions")}</div>
    <div class="net"><span>Net pay</span><span>${esc(money(slip.net))}</span></div>
    <p class="note">This is a computer-generated payslip and does not need a signature.</p></body></html>`;
  const w = window.open("", "_blank", "width=900,height=800");
  if (!w) return;
  w.document.write(html);
  w.document.close();
  w.focus();
  w.print();
}
