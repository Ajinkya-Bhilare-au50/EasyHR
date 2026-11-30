import { MapPinCheck, MapPinX, MapPinOff } from "lucide-react";
import { fmtDistance } from "@/lib/geo";
import type { PunchGeo } from "@/lib/types";
import { Badge } from "../ui/badge";

/** Human-readable GPS result of an office punch, e.g. "Outside office · 2.4 km from Pune HQ". */
export function geoLabel(g: PunchGeo): string {
  const where = g.office ? ` from ${g.office}` : "";
  if (g.geoStatus === "verified") return `At office${g.office ? ` (${g.office})` : ""}`;
  if (g.geoStatus === "outside") return `Outside office${g.distanceM != null ? ` · ${fmtDistance(g.distanceM)}${where}` : ""}`;
  if (g.geoStatus === "unavailable") return "No location shared";
  return "";
}

/** Badge for a punch's GPS result; renders nothing when the punch wasn't GPS-checked. */
export function GeoStatus({ geo, compact = false }: { geo: PunchGeo; compact?: boolean }) {
  if (!geo.geoStatus) return null;
  const label = geoLabel(geo);
  if (geo.geoStatus === "verified") {
    return compact ? <MapPinCheck size={13} className="text-success" aria-label={label} /> : <Badge tone="success"><MapPinCheck size={12} /> {label}</Badge>;
  }
  const Icon = geo.geoStatus === "outside" ? MapPinX : MapPinOff;
  return compact ? <Icon size={13} className="text-warning" aria-label={label} /> : <Badge tone="warning"><Icon size={12} /> {label}</Badge>;
}
