"use client";

import { ChevronLeft, ChevronRight, Pencil, Save, Sunrise, Sunset, Trash2, UtensilsCrossed } from "lucide-react";
import { useState } from "react";
import { api, qs, useApi } from "@/lib/api";
import { cn, isoDate } from "@/lib/utils";
import { useAuth } from "../shell/auth";
import { Button } from "../ui/button";
import { Card, CardBody, CardHeader } from "../ui/card";
import { Modal } from "../ui/dialog";
import { EmptyState, ErrorState, Skeleton, useToast } from "../ui/feedback";
import { Field, Textarea } from "../ui/form";
import { PageHeader } from "../ui/page";

export type FoodMenu = { date: string; morning: string | null; evening: string | null };
export type FoodCalendar = { from: string; to: string; today: string; canEdit: boolean; items: FoodMenu[] };

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const MAX_LEN = 300;

const monthStart = (d: Date) => new Date(d.getFullYear(), d.getMonth(), 1);
const monthEnd = (d: Date) => new Date(d.getFullYear(), d.getMonth() + 1, 0);
const dayLabel = (iso: string, opts: Intl.DateTimeFormatOptions) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", opts);

export function FoodView() {
  const { me } = useAuth();
  const [month, setMonth] = useState(() => monthStart(new Date()));
  const { data, error, reload } = useApi<FoodCalendar>(`/food${qs({ from: isoDate(month), to: isoDate(monthEnd(month)) })}`);
  const [edit, setEdit] = useState<FoodMenu | null>(null);

  const byDate = new Map((data?.items ?? []).map((m) => [m.date, m]));
  const days = Array.from({ length: monthEnd(month).getDate() }, (_, i) => isoDate(new Date(month.getFullYear(), month.getMonth(), i + 1)));
  const open = (date: string) => data?.canEdit && setEdit(byDate.get(date) ?? { date, morning: null, evening: null });
  const monthName = month.toLocaleDateString("en-GB", { month: "long", year: "numeric" });

  return (
    <>
      <PageHeader
        title="Food calendar"
        description={`${`Morning and evening snacks${me.company ? ` at ${me.company.name}` : ""}`.replace(/\.?$/, ".")}${data?.canEdit ? " Click a day to plan or change its snacks." : ""}`}
      />
      <Card>
        <CardHeader
          icon={UtensilsCrossed}
          title={monthName}
          action={
            <div className="flex gap-1">
              <Button variant="ghost" size="icon-sm" icon={ChevronLeft} aria-label="Previous month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))} />
              <Button variant="outline" size="sm" onClick={() => setMonth(monthStart(new Date()))}>This month</Button>
              <Button variant="ghost" size="icon-sm" icon={ChevronRight} aria-label="Next month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))} />
            </div>
          }
        />
        {error ? (
          <ErrorState message={error} onRetry={reload} />
        ) : !data ? (
          <CardBody className="grid grid-cols-7 gap-2">{Array.from({ length: 35 }).map((_, i) => <Skeleton key={i} className="h-24" />)}</CardBody>
        ) : (
          <>
            <MonthGrid month={month} byDate={byDate} today={data.today} canEdit={data.canEdit} onOpen={open} />
            <DayList days={days} byDate={byDate} today={data.today} canEdit={data.canEdit} onOpen={open} />
          </>
        )}
        <div className="flex flex-wrap gap-x-5 gap-y-1.5 border-t border-line px-5 py-3 text-helper text-ink-2">
          <span className="inline-flex items-center gap-1.5"><Sunrise size={14} className="text-warning" /> Morning snacks</span>
          <span className="inline-flex items-center gap-1.5"><Sunset size={14} className="text-secondary" /> Evening snacks</span>
        </div>
      </Card>
      <EditMenu menu={edit} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); reload(); }} />
    </>
  );
}

type ViewProps = { byDate: Map<string, FoodMenu>; today: string; canEdit: boolean; onOpen: (date: string) => void };

/** Seven-column month grid with each day's snacks, from md up. */
function MonthGrid({ month, byDate, today, canEdit, onOpen }: ViewProps & { month: Date }) {
  const offset = (month.getDay() + 6) % 7; // Monday first
  const count = monthEnd(month).getDate();
  const cells: (string | null)[] = [
    ...Array.from({ length: offset }, () => null),
    ...Array.from({ length: count }, (_, i) => isoDate(new Date(month.getFullYear(), month.getMonth(), i + 1))),
  ];
  while (cells.length % 7) cells.push(null);
  return (
    <div className="hidden p-4 md:block">
      <div className="grid grid-cols-7 gap-2">
        {WEEKDAYS.map((d) => <div key={d} className="pb-1 text-center text-helper font-medium text-ink-3">{d}</div>)}
        {cells.map((iso, i) => {
          if (!iso) return <div key={i} />;
          const m = byDate.get(iso);
          const isToday = iso === today;
          const Tag = canEdit ? "button" : "div";
          return (
            <Tag
              key={iso}
              {...(canEdit ? { type: "button" as const, onClick: () => onOpen(iso), "aria-label": `Edit snacks for ${dayLabel(iso, { day: "numeric", month: "long" })}` } : {})}
              className={cn(
                "flex min-h-28 flex-col gap-1.5 rounded-control border border-line p-2 text-left",
                canEdit && "cursor-pointer transition-colors hover:border-secondary hover:bg-subtle",
                isToday && "border-secondary ring-1 ring-inset ring-secondary",
                iso < today && "opacity-60",
              )}
            >
              <span className={cn("text-helper font-semibold tabular", isToday ? "text-secondary" : "text-ink-2")}>
                {Number(iso.slice(8))}{isToday && " · Today"}
              </span>
              {m?.morning && <Snack icon="morning" text={m.morning} clamp />}
              {m?.evening && <Snack icon="evening" text={m.evening} clamp />}
            </Tag>
          );
        })}
      </div>
    </div>
  );
}

/** Day-by-day list for phones. Editors see every day; others only the days that have snacks. */
function DayList({ days, byDate, today, canEdit, onOpen }: ViewProps & { days: string[] }) {
  const shown = canEdit ? days : days.filter((d) => byDate.has(d));
  if (!shown.length) {
    return <div className="md:hidden"><EmptyState icon={UtensilsCrossed} title="No snacks planned this month" /></div>;
  }
  return (
    <ul className="md:hidden">
      {shown.map((iso) => {
        const m = byDate.get(iso);
        const isToday = iso === today;
        return (
          <li key={iso} className={cn("flex gap-3 border-b border-line px-4 py-3 last:border-0", iso < today && "opacity-60")}>
            <div className={cn("grid w-12 shrink-0 place-items-center self-start rounded-control py-1.5 text-center", isToday ? "bg-secondary text-white" : "bg-subtle text-ink-2")}>
              <span className="text-[11px] font-semibold uppercase leading-none">{dayLabel(iso, { weekday: "short" })}</span>
              <span className="text-[18px] font-bold leading-tight tabular">{Number(iso.slice(8))}</span>
            </div>
            <div className="min-w-0 flex-1 space-y-1.5">
              {m?.morning && <Snack icon="morning" text={m.morning} />}
              {m?.evening && <Snack icon="evening" text={m.evening} />}
              {!m && <p className="pt-2 text-helper text-ink-3">Not planned yet</p>}
            </div>
            {canEdit && <Button variant="ghost" size="icon-sm" icon={Pencil} aria-label={`Edit snacks for ${dayLabel(iso, { day: "numeric", month: "long" })}`} onClick={() => onOpen(iso)} />}
          </li>
        );
      })}
    </ul>
  );
}

export function Snack({ icon, text, clamp }: { icon: "morning" | "evening"; text: string; clamp?: boolean }) {
  const Icon = icon === "morning" ? Sunrise : Sunset;
  return (
    <p className="flex items-start gap-1.5 text-helper text-ink" title={text}>
      <Icon size={14} className={cn("mt-px shrink-0", icon === "morning" ? "text-warning" : "text-secondary")} aria-label={icon === "morning" ? "Morning" : "Evening"} />
      <span className={cn("min-w-0 wrap-break-word", clamp && "line-clamp-2")}>{text}</span>
    </p>
  );
}

function EditMenu({ menu, onClose, onSaved }: { menu: FoodMenu | null; onClose: () => void; onSaved: () => void }) {
  return (
    <Modal open={!!menu} onClose={onClose} size="sm" title={menu ? dayLabel(menu.date, { weekday: "long", day: "numeric", month: "long" }) : ""} description="Snacks for this day. Everyone in your company can see them.">
      {menu && <EditMenuForm key={menu.date} menu={menu} onClose={onClose} onSaved={onSaved} />}
    </Modal>
  );
}

function EditMenuForm({ menu, onClose, onSaved }: { menu: FoodMenu; onClose: () => void; onSaved: () => void }) {
  const [morning, setMorning] = useState(menu.morning ?? "");
  const [evening, setEvening] = useState(menu.evening ?? "");
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const save = async (m: string, e: string) => {
    setBusy(true);
    try {
      await api(`/food/${menu.date}`, { method: "PUT", json: { morning: m, evening: e } });
      toast.success(m.trim() || e.trim() ? "Snacks saved" : "Day cleared");
      onSaved();
    } catch (err) {
      toast.error("Could not save", err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  };
  const hadMenu = !!(menu.morning || menu.evening);
  return (
    <div className="space-y-4">
      <Field label="Morning snacks" hint={`${morning.length}/${MAX_LEN}`}>
        <Textarea value={morning} maxLength={MAX_LEN} rows={2} className="min-h-16" placeholder="e.g. Poha, masala chai, fruit" onChange={(e) => setMorning(e.target.value)} />
      </Field>
      <Field label="Evening snacks" hint={`${evening.length}/${MAX_LEN}`}>
        <Textarea value={evening} maxLength={MAX_LEN} rows={2} className="min-h-16" placeholder="e.g. Samosa, filter coffee" onChange={(e) => setEvening(e.target.value)} />
      </Field>
      <div className="flex flex-wrap justify-between gap-2 border-t border-line pt-4">
        {hadMenu ? <Button variant="ghost" icon={Trash2} className="text-danger" disabled={busy} onClick={() => save("", "")}>Clear day</Button> : <span />}
        <div className="flex gap-2">
          <Button variant="outline" onClick={onClose} disabled={busy}>Cancel</Button>
          <Button icon={Save} loading={busy} onClick={() => save(morning, evening)}>Save</Button>
        </div>
      </div>
    </div>
  );
}
