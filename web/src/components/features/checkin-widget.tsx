"use client";

import { Building2, Clock, House, LogIn, LogOut, MapPin, Timer } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, useApi } from "@/lib/api";
import { currentPosition } from "@/lib/geo";
import type { TodayState } from "@/lib/types";
import { cn, fmtClock, fmtDuration, fmtHours, fmtTime } from "@/lib/utils";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { Card } from "../ui/card";
import { Skeleton, useToast } from "../ui/feedback";
import { GeoStatus, geoLabel } from "./geo-status";

/** Check-in / check-out widget. One component, used on the dashboard and the attendance page. */
export function CheckInWidget({ onChange, className }: { onChange?: () => void; className?: string }) {
  const { data, setData, loading } = useApi<TodayState>("/attendance/today");
  // Which punch is running ("in-WFO", "in-WFH" or "out") and its step, for the spinner and label.
  const [busy, setBusy] = useState<{ key: string; step: "locating" | "saving" } | null>(null);
  // `now` is the server clock: local time corrected by the skew measured from the last response.
  const [now, setNow] = useState(() => Date.now());
  const skew = useRef(0);
  const toast = useToast();

  useEffect(() => {
    if (data?.serverTime) skew.current = new Date(data.serverTime).getTime() - Date.now();
  }, [data?.serverTime]);
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now() + skew.current), 1000);
    return () => clearInterval(t);
  }, []);

  if (loading && !data) {
    return (
      <Card className={cn("p-6", className)}>
        <Skeleton className="h-5 w-40" />
        <Skeleton className="mt-6 h-12 w-56" />
        <Skeleton className="mt-6 h-11 w-full" />
      </Card>
    );
  }
  if (!data) return null;

  const serverNow = now;
  // Counted like the Present rule and the Total hours column: first check-in to last check-out
  // (or to now while checked in), so breaks in between count.
  const end = data.checkedIn ? serverNow : data.lastOut ? new Date(data.lastOut).getTime() : null;
  const worked = data.firstIn && end ? Math.max(0, (end - new Date(data.firstIn).getTime()) / 1000) : 0;
  const target = data.minPresentHours * 3600;
  const pct = Math.min(100, (worked / target) * 100);
  const clock = new Date(serverNow).toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", second: "2-digit", timeZone: data.timezone });
  const dateLabel = new Date(serverNow).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", timeZone: data.timezone });

  // A check-out always closes the open session with its own location; the server enforces this too.
  const openLocation = data.openLocation ?? "WFO";

  const punch = async (punchLocation: "WFO" | "WFH") => {
    const key = data.checkedIn ? "out" : `in-${punchLocation}`;
    try {
      // Office punches send the device position when the company checks GPS. Home punches never do.
      let position = null;
      if (punchLocation === "WFO" && data.gps.enabled) {
        setBusy({ key, step: "locating" });
        position = await currentPosition();
      }
      setBusy({ key, step: "saving" });
      const next = await api<TodayState>("/attendance/punch", { method: "POST", json: { location: punchLocation, ...position } });
      setData(next);
      toast.success(next.checkedIn ? "Checked in" : "Checked out", `Recorded at ${fmtTime(next.punches[next.punches.length - 1]?.time)} (server time).`);
      onChange?.();
    } catch (e) {
      toast.error("Could not record punch", e instanceof Error ? e.message : undefined);
    } finally {
      setBusy(null);
    }
  };
  const isBusy = (key: string) => busy?.key === key;
  const label = (key: string, text: string) => (isBusy(key) && busy?.step === "locating" ? "Getting your location…" : text);

  return (
    <Card className={cn("relative overflow-hidden", className)}>
      <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-primary via-secondary to-accent" />
      <div className="p-5 sm:p-6">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="flex items-center gap-2 text-card text-ink">
              <Clock size={18} className="text-secondary" /> Attendance
            </p>
            <p className="mt-0.5 text-helper text-ink-2">{dateLabel}</p>
          </div>
          {data.checkedIn ? (
            <Badge tone="success">
              <span className="relative mr-0.5 flex size-2">
                <span className="absolute inline-flex size-full animate-ping rounded-full bg-success opacity-50" />
                <span className="relative inline-flex size-2 rounded-full bg-success" />
              </span>
              Checked in
            </Badge>
          ) : data.firstIn ? (
            <Badge tone="neutral">Checked out</Badge>
          ) : (
            <Badge tone="warning">Not checked in</Badge>
          )}
        </div>

        <div className="mt-5 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-[34px] font-semibold leading-none tracking-tight text-ink tabular">{clock}</p>
            <p className="mt-2 text-helper text-ink-2">
              Shift {fmtClock(data.shiftStart)} – {fmtClock(data.shiftEnd)}
            </p>
          </div>
          <div className="text-right">
            <p className="flex items-center justify-end gap-1.5 text-helper text-ink-2">
              <Timer size={14} /> Worked today
            </p>
            <p className="text-section text-ink tabular">{fmtDuration(worked)}</p>
          </div>
        </div>

        <div className="mt-4 h-2 overflow-hidden rounded-full bg-neutral-soft" role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100} aria-label={`Progress towards ${fmtHours(data.minPresentHours)} for Present`}>
          <div className={cn("h-full rounded-full transition-all", pct >= 100 ? "bg-success" : "bg-secondary")} style={{ width: `${pct}%` }} />
        </div>
        <p className="mt-1.5 text-helper text-ink-3">
          {pct >= 100 ? "Present hours reached for today." : `Present needs ${fmtHours(data.minPresentHours)} from first check-in to last check-out.`}
        </p>

        <div className="mt-5 grid grid-cols-2 gap-3">
          <div className="rounded-control border border-line bg-subtle px-3 py-2.5">
            <p className="flex items-center gap-1.5 text-helper text-ink-2"><LogIn size={14} /> First in</p>
            <p className="mt-0.5 text-body font-semibold text-ink tabular">{fmtTime(data.firstIn)}</p>
          </div>
          <div className="rounded-control border border-line bg-subtle px-3 py-2.5">
            <p className="flex items-center gap-1.5 text-helper text-ink-2"><LogOut size={14} /> Last out</p>
            <p className="mt-0.5 text-body font-semibold text-ink tabular">{fmtTime(data.lastOut)}</p>
          </div>
        </div>

        {data.checkedIn ? (
          // Mobile: location and button stack, both full width. sm+: one row, the button fills the rest.
          // flex-1 only from sm up: in the mobile column, flex-basis 0 would override h-11 and squash the button.
          <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-center">
            <span className="inline-flex h-10 items-center justify-center gap-1.5 rounded-control border border-line bg-subtle px-3 text-helper text-ink-2 sm:h-8">
              {openLocation === "WFH" ? <House size={14} /> : <Building2 size={14} />}
              Checked in from {openLocation === "WFH" ? "home" : "the office"}
            </span>
            <Button className="h-11 w-full sm:w-auto sm:flex-1" variant="destructive" icon={LogOut} loading={isBusy("out")} onClick={() => punch(openLocation)}>
              {label("out", "Check-out")}
            </Button>
          </div>
        ) : (
          // Side by side only when the card itself is wide enough (it is narrow in the dashboard column).
          <div className="@container mt-5">
          <div className="grid gap-3 @md:grid-cols-2">
            <Button className="h-11" icon={Building2} loading={isBusy("in-WFO")} disabled={!!busy} onClick={() => punch("WFO")}>
              {label("in-WFO", "Check-in from office")}
            </Button>
            <Button className="h-11" variant="outline" icon={House} loading={isBusy("in-WFH")} disabled={!!busy} onClick={() => punch("WFH")}>
              {label("in-WFH", "Check-in from home")}
            </Button>
          </div>
          </div>
        )}
        {(!data.checkedIn || openLocation === "WFO") && data.gps.enabled && (
          <p className="mt-2 flex items-center gap-1.5 text-helper text-ink-3">
            <MapPin size={12} />
            {data.gps.mode === "enforce" && !data.checkedIn
              ? "Checking in from the office needs your location, within range of an office."
              : data.checkedIn
                ? "Your location is shared with this punch and checked against your office."
                : "Checking in from the office shares your location to check it against your office."}
          </p>
        )}

        {data.punches.length > 0 && (
          <div className="mt-5 border-t border-line pt-4">
            <p className="mb-2 text-helper font-semibold uppercase tracking-wide text-ink-3">Today&rsquo;s punches</p>
            <ul className="flex flex-wrap gap-2">
              {data.punches.map((p, i) => (
                <li key={i} className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-2.5 py-1 text-helper text-ink-2">
                  {p.type === "in" ? <LogIn size={13} className="text-success" /> : <LogOut size={13} className="text-danger" />}
                  <span className="font-medium text-ink tabular">{fmtTime(p.time)}</span>
                  {p.location && (
                    <span className="inline-flex items-center gap-0.5" title={geoLabel(p) || undefined}>
                      <MapPin size={11} /> {p.location}
                    </span>
                  )}
                  <GeoStatus geo={p} compact />
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Card>
  );
}
